"""Scoped adapter for ACE's PyTorch LM loader.

Only the selected local safetensors checkpoint is intercepted. No global
Transformers class modification, no precision reduction below ACE's CUDA BF16.
"""
from contextlib import contextmanager
from pathlib import Path
import inspect


@contextmanager
def low_memory_lm(handler, checkpoint, dtype, emit, *, module=None, device=None):
    checkpoint = Path(checkpoint).resolve()
    if not ((checkpoint / "model.safetensors").is_file() or
            (checkpoint / "model.safetensors.index.json").is_file()):
        raise RuntimeError("Low-memory LM requires local safetensors weights")
    module = module or inspect.getmodule(type(handler))
    original = getattr(module, "AutoModelForCausalLM", None)
    if original is None or not callable(getattr(original, "from_pretrained", None)):
        raise RuntimeError("Low-memory LM: unsupported ACE loader")
    calls = 0

    class LocalLoader:
        def from_pretrained(self, path, *args, **kwargs):
            nonlocal calls
            if Path(path).resolve() != checkpoint or calls:
                raise RuntimeError("Low-memory LM: unexpected checkpoint or repeated load")
            if kwargs.get("device_map") is not None or kwargs.get("quantization_config") is not None:
                raise RuntimeError("Low-memory LM: incompatible upstream placement/quantization")
            for key in ("dtype", "torch_dtype"):
                if key in kwargs and kwargs[key] not in (None, "auto", dtype):
                    raise RuntimeError("Low-memory LM: incompatible upstream dtype")
                kwargs.pop(key, None)
            kwargs.update(torch_dtype=dtype, low_cpu_mem_usage=True,
                          use_safetensors=True, local_files_only=True)
            if device is not None:
                kwargs['device_map'] = {'': device}
            model = original.from_pretrained(path, *args, **kwargs)
            params = list(model.parameters())
            if not params or any(p.is_meta or (p.is_floating_point() and p.dtype != dtype) for p in params):
                raise RuntimeError("Low-memory LM: loaded parameter dtype or materialization check failed")
            if device is not None and any(str(p.device) != device for p in params):
                raise RuntimeError('Direct GPU LM: weights not fully resident on requested device')
            calls += 1
            emit("lm_loader", mode="direct_gpu_bf16" if device else "direct_bf16", parameters=sum(p.numel() for p in params),
                 weight_bytes=sum(p.numel()*p.element_size() for p in params))
            return model

        def __getattr__(self, name):
            return getattr(original, name)

    module.AutoModelForCausalLM = LocalLoader()
    try:
        yield
        if calls != 1:
            raise RuntimeError("Low-memory LM: expected loader was not invoked")
    finally:
        module.AutoModelForCausalLM = original


def offloaded_cache_supported():
    """Capability check; not a claim of physical CUDA qualification."""
    try:
        from transformers import DynamicCache
        return {'config','offloading','offload_only_non_sliding'} <= set(inspect.signature(DynamicCache).parameters)
    except Exception:
        # An unavailable optional cache implementation must not break the
        # existing native-cache route.
        return False


@contextmanager
def offloaded_lm_cache(model, geometry, emit, *, factory=None):
    """Scoped lossless cache adapter for both ACE custom loops and HF generate.

    Never retain the LM or cache across the sequential DiT phase.
    Reject unknown cache/sequence contracts rather than truncating tokens,
    reducing precision or silently reverting to resident KV.
    """
    from functools import wraps
    if factory is None:
        from transformers import DynamicCache
        factory = DynamicCache
    if __package__:
        from .hardware import lm_cache_geometry
    else:
        from hardware import lm_cache_geometry
    if lm_cache_geometry(model.config.to_dict()) != geometry:
        raise RuntimeError("LM cache geometry differs from admitted checkpoint")
    parameters = list(model.parameters())
    if not parameters or any(not str(p.device).startswith('cuda') or p.is_meta
                             or (p.is_floating_point() and str(p.dtype) != 'torch.bfloat16')
                             for p in parameters):
        raise RuntimeError("Offloaded LM cache requires resident CUDA BF16 weights")
    del parameters
    original_forward, original_generate = model.forward, model.generate
    current = None
    forwards = 0

    def new_cache():
        nonlocal current
        current = factory(config=model.config,offloading=True,offload_only_non_sliding=False)
        if not getattr(current,'offloading',False) or not callable(getattr(current,'get_seq_length',None)):
            raise RuntimeError("Transformers offloaded cache contract unavailable")
        return current

    def check_ids(ids, previous=0, additional=0):
        shape = getattr(ids,'shape',())
        if len(shape)!=2 or not 0 < int(shape[0]) <= geometry['batch']:
            raise RuntimeError("Offloaded LM cache requires serial generation with at most two CFG sequences")
        if int(shape[1])+int(previous)+int(additional)>geometry['tokens']:
            raise RuntimeError("Offloaded LM cache token budget exceeded; no tokens were truncated")

    @wraps(original_forward)
    def forward(*args,**kwargs):
        nonlocal forwards
        if kwargs.get('use_cache',True) is not True:
            raise RuntimeError("Offloaded LM cache requires use_cache")
        cache = kwargs.get('past_key_values')
        if cache is None:
            cache = new_cache()
        elif cache is not current:
            raise RuntimeError("Unexpected resident LM cache")
        ids = kwargs.get('input_ids',args[0] if args else None)
        check_ids(ids,cache.get_seq_length())
        kwargs.update(past_key_values=cache,use_cache=True)
        result = original_forward(*args,**kwargs)
        if getattr(result,'past_key_values',None) is not cache:
            raise RuntimeError("LM forward did not retain the offloaded cache")
        forwards += 1
        return result

    @wraps(original_generate)
    def generate(*args,**kwargs):
        cfg = kwargs.get('generation_config') or model.generation_config
        if (kwargs.get('past_key_values') is not None or
                kwargs.get('cache_implementation',getattr(cfg,'cache_implementation',None)) not in (None,'offloaded')):
            raise RuntimeError("Conflicting LM cache options")
        for name in ('num_beams','num_return_sequences'):
            if kwargs.get(name,getattr(cfg,name,1)) != 1:
                raise RuntimeError("Unsupported offloaded LM generation expansion")
        ids = kwargs.get('input_ids',kwargs.get('inputs',args[0] if args else None))
        additional = kwargs.get('max_new_tokens',getattr(cfg,'max_new_tokens',None))
        if type(additional) is not int or additional < 0:
            raise RuntimeError("Offloaded LM generation requires a bounded max_new_tokens")
        check_ids(ids,additional=additional)
        kwargs.pop('cache_implementation',None)
        kwargs.update(past_key_values=new_cache(),use_cache=True)
        return original_generate(*args,**kwargs)

    saved = {name:model.__dict__.get(name) for name in ('forward','generate')}
    present = {name:name in model.__dict__ for name in saved}
    model.forward, model.generate = forward, generate
    try:
        yield
        if not forwards:
            raise RuntimeError("Offloaded LM cache was not exercised")
        emit('lm_cache',mode='offloaded_bf16',forwards=forwards,
             max_tokens=geometry['tokens'],max_batch=geometry['batch'])
    finally:
        for name in saved:
            if present[name]:
                setattr(model,name,saved[name])
            else:
                delattr(model,name)
        current = None
