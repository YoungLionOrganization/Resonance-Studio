"""Independent checkpoint lifetimes for ACE's unquantized component hooks.

The proxy is a readiness handle, not a Tensor or nn.Module. Native loaders
still construct the actual modules. A real module is installed on the
handler throughout each component context. Unsupported access fails openly.
"""
from contextlib import contextmanager, nullcontext, ExitStack
from functools import wraps
from pathlib import Path
import weakref
if __package__:
    from .checkpoint_backing import rebind_checkpoint
    from .system_probe import trim_host_allocator
    from .audio_code_cache import install_batch_code_cache
    from .audio_codec import decode_selected, codec_fingerprint, compare_codec_fingerprints
    from .streaming import BlockStreamer, decoder_blocks
    from .cuda_audit import CudaExecutionAudit, VaeCudaAudit
else:
    from checkpoint_backing import rebind_checkpoint
    from system_probe import trim_host_allocator
    from audio_code_cache import install_batch_code_cache
    from audio_codec import decode_selected, codec_fingerprint, compare_codec_fingerprints
    from streaming import BlockStreamer, decoder_blocks
    from cuda_audit import CudaExecutionAudit, VaeCudaAudit


LOADERS = {"model":"_load_main_model_from_checkpoint",
           "vae":"_load_vae_model",
           "text_encoder":"_load_text_encoder_and_tokenizer"}


class ComponentHandle:
    def __init__(self, owner, name):
        self.owner, self.name = owner, name

    def __getattr__(self, key):
        # Configuration is lightweight and needed before actual diffusion.
        if self.name == "model" and key == "config":
            return self.owner.handler.config
        return getattr(self.owner.resolve(self.name), key)

    def __call__(self, *args, **kwargs):
        return self.owner.resolve(self.name)(*args, **kwargs)


class ComponentLifecycle:
    def __init__(self, handler, mode, settings, checkpoint, guard, emit, *, bootstrap=None, cleanup=None):
        if mode not in ("unloading","lazy","unloading_lazy"):
            raise ValueError("Unsupported component lifecycle: "+mode)
        self.handler, self.mode, self.settings = handler,mode,settings
        self.checkpoint,self.guard,self.emit=Path(checkpoint),guard,emit
        self.lazy=mode in ("lazy","unloading_lazy")
        self.evict_after=mode in ("unloading","unloading_lazy")
        self.bootstrap=bootstrap or self.bootstrap_native
        self.cleanup=cleanup or self.cleanup_native
        self.handles={name:ComponentHandle(self,name) for name in LOADERS}
        self.reloaders={}
        self.modules={}
        self.active=set()
        self.pending={}
        self.retired={}
        self.boundaries={}
        self.decoder_forwards=0
        self.vae_decodes=0
        self.native_context=getattr(handler,"_load_model_context",None)
        self.loaders={name:getattr(handler,method,None) for name,method in LOADERS.items()}
        if not callable(self.native_context) or not callable(getattr(handler,"_recursive_to_device",None)) or not all(map(callable,self.loaders.values())):
            raise RuntimeError("Component lifecycle unsupported: ACE independent loader/context hooks missing")

    @staticmethod
    def cleanup_native():
        import torch
        trim_host_allocator()
        if torch.cuda.is_available():
            torch.cuda.empty_cache()

    def bootstrap_native(self,name,args,kwargs):
        """Prepare only metadata/tokenizer/latent, never model weights."""
        from inspect import signature
        bound=signature(self.loaders[name]).bind(*args,**kwargs)
        bound.apply_defaults()
        opts=bound.arguments
        h=self.handler
        if name=="model":
            import torch
            from transformers import AutoConfig
            path=Path(opts["model_checkpoint_path"])
            h.config=AutoConfig.from_pretrained(str(path),trust_remote_code=True,local_files_only=True)
            h.config._attn_implementation="eager" if not opts.get("use_flash_attention") else "flash_attention_2"
            h._sync_alignment_config()
            h.silence_latent=torch.load(path/"silence_latent.pt",map_location="cpu",weights_only=True).transpose(1,2).to(dtype=h.dtype)
            return "eager"
        root=Path(opts["checkpoint_dir"])
        if name=="text_encoder":
            from transformers import AutoTokenizer
            path=root/"Qwen3-Embedding-0.6B"
            h.text_tokenizer=AutoTokenizer.from_pretrained(str(path),local_files_only=True)
        else:
            # This implementation only qualifies the official local VAE.
            if opts.get("vae_variant") not in (None,"official"):
                raise RuntimeError("Component lifecycle: custom VAE not qualified")
            path=root/"vae"
        if not path.is_dir():
            raise RuntimeError("Missing component checkpoint: "+str(path))
        return str(path)

    @contextmanager
    def initialization(self):
        h=self.handler
        def wrap(name,original):
            @wraps(original)
            def load(*args,**kwargs):
                if name in self.reloaders:
                    raise RuntimeError("Component lifecycle: repeated initialization of "+name)
                self.reloaders[name]=(original,args,dict(kwargs))
                if self.lazy:
                    result=self.bootstrap(name,args,kwargs)
                    self.emit("component_lifecycle",component=name,state="deferred",mode=self.mode)
                else:
                    self.guard(name,"load")
                    result=original(*args,**kwargs)
                    obj=getattr(h,name,None)
                    if obj is None:
                        raise RuntimeError("Component lifecycle: missing initialized "+name)
                    self.modules[name]=obj
                    self.emit("component_lifecycle",component=name,state="loaded",mode=self.mode)
                setattr(h,name,self.handles[name])
                return result
            return load
        try:
            for name,method in LOADERS.items():
                setattr(h,method,wrap(name,self.loaders[name]))
            yield
        finally:
            for name,method in LOADERS.items():
                setattr(h,method,self.loaders[name])

    def install(self):
        if set(self.reloaders)!=set(LOADERS):
            raise RuntimeError("Component lifecycle: incomplete upstream initialization hooks")
        self.handler._load_model_context=self.context
        if self.evict_after:
            # ACE may retain local quantizer/detokenizer references until
            # this helper returns, after its inner model context exits.
            name="_decode_audio_codes_to_latents"
            original=getattr(self.handler,name,None)
            if callable(original):
                self.boundaries[name]=original
                @wraps(original)
                def decode_codes(*args,**kwargs):
                    mode=self.settings.get("audio_codec","native")
                    if mode=="native":
                        result=original(*args,**kwargs)
                        self.verify_releases()
                        return result
                    if mode not in ("split","verify") or self.mode!="unloading_lazy" or self.settings.get("flash"):
                        raise RuntimeError("Audio codec: unsupported split configuration")
                    if len(args)==1 and not kwargs:
                        code=args[0]
                    elif not args and set(kwargs)=={"code_str"}:
                        code=kwargs["code_str"]
                    else:
                        raise RuntimeError("Audio codec: unsupported decode signature")
                    native_result=None
                    native_fingerprints=[]
                    split_fingerprints=[]
                    if mode=="verify":
                        current_context=self.handler._load_model_context
                        @contextmanager
                        def fingerprint_context(component):
                            with current_context(component):
                                if component=="model" and not native_fingerprints:
                                    model=self.handler.model
                                    native_fingerprints.append(codec_fingerprint(
                                        model.tokenizer.quantizer,model.detokenizer))
                                    del model
                                yield
                        self.handler._load_model_context=fingerprint_context
                        try:
                            native_result=original(*args,**kwargs)
                        finally:
                            self.handler._load_model_context=current_context
                        self.verify_releases()
                    if "model" in self.modules or "model" in self.active:
                        raise RuntimeError("Audio codec: full DiT must not be resident")
                    self.verify_releases()
                    result=decode_selected(self.handler,original,self.checkpoint,code,
                                           self.guard,self.cleanup,self.emit,
                                           fingerprint=split_fingerprints.append if mode=="verify" else None)
                    if mode=="verify":
                        import torch
                        if native_result is None or result is None:
                            if native_result is not result:
                                raise RuntimeError("Audio codec: native/split result mismatch")
                        else:
                            if len(native_fingerprints)!=1 or len(split_fingerprints)!=1:
                                raise RuntimeError("Audio codec: missing native/split fingerprint")
                            evidence=compare_codec_fingerprints(native_fingerprints[0],split_fingerprints[0])
                            self.emit("audio_codec",mode="verify",state="fingerprints",**evidence)
                            torch.testing.assert_close(result,native_result,rtol=0,atol=0)
                            self.emit("audio_codec",mode="verify",state="parity_pass",exact=True)
                        return native_result
                    return result
                setattr(self.handler,name,decode_codes)
                prepare=getattr(self.handler,"_prepare_batch",None)
                if self.mode=="unloading_lazy" and callable(prepare):
                    self.boundaries["_prepare_batch"]=prepare
                    cached,batch=install_batch_code_cache(self.handler,decode_codes,prepare,self.emit)
                    self.handler._decode_audio_codes_to_latents=cached
                    self.handler._prepare_batch=batch

    def resolve(self,name):
        # A VAE context may be entered merely to decode LM audio codes
        # with DiT, or to use the already available silence latent.
        # Do not allocate VAE weights until the native code accesses them.
        pending=self.pending.get(name)
        if pending is not None and name not in self.active:
            pending.enter_context(self.component_context(name))
        return self.materialize(name)

    def materialize(self,name):
        self.verify_releases()
        if name in self.modules:
            return self.modules[name]
        if name not in self.reloaders:
            raise RuntimeError("Component lifecycle: component not registered: "+name)
        if self.evict_after:
            for other in tuple(self.modules):
                if other!=name and other not in self.active:
                    self.evict(other)
        self.verify_releases()
        self.guard(name,"load")
        h=self.handler
        original,args,kwargs=self.reloaders[name]
        setattr(h,name,None)
        try:
            original(*args,**kwargs)
            obj=getattr(h,name,None)
            if obj is None or isinstance(obj,ComponentHandle):
                raise RuntimeError("Component lifecycle: loader did not produce "+name)
            self.modules[name]=obj
            self.emit("component_lifecycle",component=name,state="loaded",mode=self.mode)
            return obj
        finally:
            setattr(h,name,self.handles[name])

    def evict(self,name):
        if name in self.active:
            raise RuntimeError("Component lifecycle: cannot evict active "+name)
        obj=self.modules.pop(name,None)
        if obj is None:
            return
        setattr(self.handler,name,self.handles[name])
        refs=[("module",weakref.ref(obj))]
        for method in ("parameters","buffers"):
            named=getattr(obj,"named_"+method,None)
            plain=getattr(obj,method,None)
            if callable(named):
                refs.extend((method+":"+key,weakref.ref(t)) for key,t in named())
            elif callable(plain):
                refs.extend((method+":"+str(i),weakref.ref(t)) for i,t in enumerate(plain()))
        # Bound methods themselves retain the module.
        named=plain=None
        del obj
        self.retired[name]=refs
        self.verify_releases(strict=False, report_pending=True)

    def verify_releases(self, *, strict=True, report_pending=False):
        """Confirm release at a safe boundary, never load over live old weights.

        A with-block can finish before its enclosing Python function returns.
        Keep only weak references during that interval. No component reload
        or new materialization is allowed until these references disappear.
        """
        if not self.retired:
            return
        self.cleanup()
        for name,refs in tuple(self.retired.items()):
            remaining=[label for label,ref in refs if ref() is not None]
            if not remaining:
                del self.retired[name]
                self.emit("component_lifecycle",component=name,state="released",mode=self.mode)
                continue
            if strict:
                self.emit("component_lifecycle",component=name,state="release_blocked",mode=self.mode,
                          outstanding_count=len(remaining),outstanding=remaining[:12])
                raise RuntimeError("Component lifecycle: outstanding reference prevents release of "+name+
                                   " ("+str(len(remaining))+" live objects; "+", ".join(remaining[:4])+")")
            if report_pending:
                self.emit("component_lifecycle",component=name,state="release_pending",mode=self.mode,
                          outstanding_count=len(remaining),outstanding=remaining[:12])

    @contextmanager
    def execution(self,name,obj):
        """Native placement or the existing verified decoder block mechanism."""
        h=self.handler
        s=self.settings
        streamer=None
        if name=="model" and (s.get("streaming") or s.get("backed_whole")):
            obj.eval().requires_grad_(False)
            mapped=0
            if s.get("stream_checkpoint_backing"):
                _,blocks=decoder_blocks(obj)
                mapped=rebind_checkpoint(obj,blocks,self.checkpoint,
                    emit=lambda **stats:self.emit('checkpoint_rebind',**stats))
                del blocks
            streamer=BlockStreamer(obj,s["device"],reserve_mib=s.get("stream_reserve_mib",1536),
                max_blocks=s.get("stream_max_blocks",4),budget_mib=s.get("stream_budget_mib",0),
                reuse_cpu=bool(mapped),whole=bool(s.get("backed_whole")),
                cache_mib=s.get("stream_cache_mib",0),
                emit=lambda **stats:self.emit("streaming",**stats))
            streamer.checkpoint_backed_bytes=mapped
            streamer.activate()
            try:
                h.silence_latent=h.silence_latent.to(h.device).to(h.dtype)
                yield streamer
            finally:
                streamer.deactivate()
        elif self.evict_after:
            # No GPU -> RAM copy of discarded modules.
            dtype=h._get_vae_dtype() if name=="vae" else h.dtype
            h._recursive_to_device(obj,h.device,dtype)
            if name=="model":
                h.silence_latent=h.silence_latent.to(h.device).to(h.dtype)
            yield None
        else:
            with self.native_context(name):
                yield None

    @contextmanager
    def context(self,name):
        if (name=="vae" and self.mode=="unloading_lazy"
                and name not in self.active and name not in self.pending
                and name not in self.modules):
            with ExitStack() as stack:
                self.pending[name]=stack
                try:
                    yield
                finally:
                    self.pending.pop(name,None)
                    if name not in self.active:
                        self.emit("component_lifecycle",component=name,state="unused_context",mode=self.mode)
            return
        if name in self.pending and name not in self.active:
            # Re-entrant readiness scope; first actual access owns the load.
            yield
            return
        with self.component_context(name):
            yield

    @contextmanager
    def component_context(self,name):
        if name not in LOADERS:
            with self.native_context(name):
                yield
            return
        if name in self.active:
            yield
            return
        if self.evict_after:
            for other in tuple(self.modules):
                if other!=name and other not in self.active:
                    self.evict(other)
        obj=self.materialize(name)
        self.guard(name,"execute")
        self.active.add(name)
        setattr(self.handler,name,obj)
        audit=vae=streamer=None
        succeeded=False
        try:
            # Install the audit before the streamer's forward hooks.
            # Otherwise a streamed group's final block can already be back
            # on CPU when the audit observes its CUDA output.
            audit=CudaExecutionAudit(obj,self.settings["device"]) if name=="model" and self.settings.get("verify_cuda") else None
            vae=VaeCudaAudit(obj,self.settings["device"]) if name=="vae" and self.settings.get("gpu_stage") else None
            with (audit if audit else nullcontext()), (vae if vae else nullcontext()):
                with self.execution(name,obj) as streamer:
                    yield
                    if audit and audit.completed:
                        self.emit("cuda_audit",**audit.result())
                        self.decoder_forwards+=audit.completed
                    if streamer and streamer.completed_forwards:
                        streamer.require_progress(0)
                        if not audit:
                            self.decoder_forwards+=streamer.completed_forwards
                    if vae and vae.calls:
                        self.emit("vae_cuda_audit",**vae.result())
                        self.vae_decodes+=vae.calls
            succeeded=True
        finally:
            # Audit and streaming objects retain modules; drop before release.
            audit=vae=streamer=None
            setattr(self.handler,name,self.handles[name])
            self.active.remove(name)
            del obj
            if self.evict_after and succeeded:
                self.evict(name)

    def require_generation(self,before):
        if self.evict_after:
            for name in tuple(self.modules):
                self.evict(name)
            self.verify_releases()
        if (self.settings.get("verify_cuda") or self.settings.get("streaming") or self.settings.get("backed_whole")) and self.decoder_forwards<=before[0]:
            raise RuntimeError("Component lifecycle: no verified CUDA decoder forward")
        if self.settings.get("gpu_stage") and self.vae_decodes<=before[1]:
            raise RuntimeError("Component lifecycle: no verified CUDA VAE decoding")

    def close(self):
        if self.pending or self.active:
            raise RuntimeError('Component lifecycle: close while a component context is active')
        self.handler._load_model_context=self.native_context
        for name,original in self.boundaries.items():
            setattr(self.handler,name,original)
        self.boundaries.clear()
        self.modules.clear()
        for name in LOADERS:
            setattr(self.handler,name,None)
        self.reloaders.clear()
        self.handles.clear()
        self.loaders.clear()
        self.cleanup()
        self.verify_releases(strict=False)
        for name in self.retired:
            self.emit('component_lifecycle',component=name,state='release_unverified',mode=self.mode)
        self.retired.clear()


@contextmanager
def release_lm_before_dit(handler,lm,emit):
    """Release eager LM after ACE finishes its planning, not before."""
    original=handler.generate_music
    called=False
    @wraps(original)
    def generate(*args,**kwargs):
        nonlocal called
        if called:
            raise RuntimeError("Component lifecycle: repeated DiT dispatch")
        called=True
        unload=getattr(lm,"unload",None)
        if not callable(unload):
            raise RuntimeError("Component lifecycle: LM unload hook missing")
        unload()
        if getattr(lm,"llm",None) is not None or getattr(lm,"llm_initialized",False):
            raise RuntimeError("Component lifecycle: LM release not verified")
        emit("component_lifecycle",component="lm",state="released",mode="unloading")
        return original(*args,**kwargs)
    handler.generate_music=generate
    try:
        yield
    finally:
        handler.generate_music=original
