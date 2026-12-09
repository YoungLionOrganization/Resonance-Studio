"""Experimental, inference-only DiT block streaming.

Keep ACE's component lifecycle; intercept only its model transfer within
_load_model_context. No weights are dropped or cast. All execution is eager.
"""
from contextlib import contextmanager
import inspect
from collections import Counter
if __package__:
    from .checkpoint_backing import FrozenBlockBacking, rebind_checkpoint
    from .system_probe import trim_host_allocator
else:
    from checkpoint_backing import FrozenBlockBacking, rebind_checkpoint
    from system_probe import trim_host_allocator

MIB = 1024**2


class StreamingUnsupported(RuntimeError):
    pass


def group_end(sizes, start, budget, max_blocks):
    """Choose consecutive blocks under a byte budget (always at least one)."""
    end, used = start, 0
    while end < len(sizes) and end-start < max_blocks:
        size = sizes[end]
        if end > start and used + size > budget:
            break
        used += size
        end += 1
    return end


def decoder_blocks(model):
    # ACE v1.5 DiT decoder, not arbitrary encoder/tokenizer modules.
    from torch import nn
    decoder = getattr(model, "decoder", None)
    layers = getattr(decoder, "layers", None)
    if not isinstance(layers, nn.ModuleList) or not len(layers):
        raise StreamingUnsupported("Expected ACE DiT decoder.layers ModuleList")
    if any(not isinstance(x, nn.Module) for x in layers):
        raise StreamingUnsupported("Invalid decoder block layout")
    return decoder, list(layers)


def module_bytes(module):
    seen = set()
    total = 0
    for tensor in list(module.parameters()) + list(module.buffers()):
        if id(tensor) not in seen:
            seen.add(id(tensor))
            total += tensor.numel()*tensor.element_size()
    return total


class BlockStreamer:
    def __init__(self, model, device, *, reserve_mib=1536, max_blocks=4, budget_mib=0, emit=None, reuse_cpu=False, whole=False, cache_mib=0):
        import torch
        self.torch = torch
        self.model = model
        self.device = torch.device(device)
        if self.device.type == "cuda" and self.device.index is None:
            self.device = torch.device("cuda", torch.cuda.current_device())
        if self.device.type != "cuda":
            raise StreamingUnsupported("Streaming requires CUDA")
        self.decoder, self.blocks = decoder_blocks(model)
        if len(self.blocks) < 2:
            raise StreamingUnsupported("Streaming requires at least two decoder blocks")
        self.sizes = [module_bytes(block) for block in self.blocks]
        if not all(self.sizes):
            raise StreamingUnsupported("Empty decoder block")
        if model.training or any(p.requires_grad for p in model.parameters()):
            raise StreamingUnsupported("Streaming requires an eval, frozen model")
        # Shared parameter storage across streamed and non-streamed modules
        # is not safe for independent module moves.
        seen = {}
        for name, p in model.named_parameters(remove_duplicate=False):
            ptr = p.untyped_storage().data_ptr()
            if ptr in seen:
                raise StreamingUnsupported("Shared parameter storage: "+name)
            seen[ptr] = name
        if any(p.device.type != "cpu" for p in model.parameters()):
            raise StreamingUnsupported("Streaming requires CPU-resident initial weights")
        self.reserve = max(256, int(reserve_mib))*MIB
        self.cap = max(0, int(budget_mib))*MIB
        self.whole = whole
        self.max_blocks = len(self.blocks) if whole else max(1, min(64, len(self.blocks)-1, int(max_blocks)))
        self.emit = emit or (lambda **_: None)
        self.hooks = []
        self.active = False
        self.resident = []
        self.cached = []
        self.cache_cap = max(0, int(cache_mib))*MIB
        if self.cache_cap and (not reuse_cpu or whole):
            raise StreamingUnsupported('Layer cache requires partial checkpoint-backed streaming')
        self.cache_seen = set()
        self.cache_hits = 0
        self.cache_saved_bytes = 0
        self.cache_peak_bytes = 0
        self.cache_evictions = 0
        self.calls = Counter()
        self.forward_calls = Counter()
        self.completed_forwards = 0
        self.group_loads = 0
        self.max_resident = 0
        self.h2d_bytes = 0
        self.d2h_bytes = 0
        self.excluded = {id(x) for x in self.blocks}
        self.backings = [FrozenBlockBacking(torch, block) for block in self.blocks] if reuse_cpu else None
        self.avoided_return_bytes = 0
        self.checkpoint_backed_bytes = 0

    def check_residency(self, expected):
        expected = set(expected)
        observed = set()
        for index, block in enumerate(self.blocks):
            devices = {str(p.device) for p in block.parameters()}
            target = self.device if index in expected else self.torch.device("cpu")
            if any(p.device != target for p in block.parameters()):
                raise StreamingUnsupported(f"Unexpected decoder block {index} residency: {devices}")
            if index in expected:
                observed.add(index)
        if observed != expected:
            raise StreamingUnsupported("Decoder block residency mismatch")
        return len(observed)

    def move_static(self, module, target):
        if id(module) in self.excluded:
            return
        # Move direct parameters/buffers without recursively moving blocks.
        module._apply(lambda t: t.to(device=target), recurse=False)
        for child in module.children():
            self.move_static(child, target)

    def activate(self):
        if self.active:
            raise StreamingUnsupported("Nested streamed DiT context")
        self.active = True
        try:
            self.check_residency(())
            self.move_static(self.model, self.device)
            self.check_residency(())
            if self.whole:
                self.load_group(0, len(self.blocks))
            for index, block in enumerate(self.blocks):
                self.hooks.append(block.register_forward_pre_hook(self.prehook(index)))
                self.hooks.append(block.register_forward_hook(self.posthook(index), always_call=True))
            self.hooks.append(self.decoder.register_forward_pre_hook(self.begin_forward))
            self.hooks.append(self.decoder.register_forward_hook(self.end_forward, always_call=True))
        except BaseException:
            self.deactivate()
            raise

    def release_group(self):
        # Synchronous transfers intentionally avoid unsafe overlap with kernels.
        failure = None
        for index in self.resident:
            try:
                if self.backings is None:
                    self.blocks[index].to("cpu")
                    self.d2h_bytes += self.sizes[index]
                else:
                    saved = self.backings[index].release()
                    self.avoided_return_bytes += saved
                    self.d2h_bytes += max(0, self.sizes[index]-saved)
            except Exception as exc:
                failure = failure or exc
        self.resident.clear()
        if failure is not None:
            raise failure

    def available_budget(self):
        free, _ = self.torch.cuda.mem_get_info(self.device)
        cache = max(0, self.torch.cuda.memory_reserved(self.device) -
                    self.torch.cuda.memory_allocated(self.device))
        budget = max(0, free + cache - self.reserve)
        # Weight budget only limits the constrained block-stream fallback.
        if self.cap and not self.whole:
            budget = min(budget, max(0, self.cap-sum(self.sizes[i] for i in self.cached)))
        return budget

    def release_cache(self, *, pressure=True):
        if not self.cached:
            return
        failure = None
        try:
            self.release_group()
        except Exception as exc:
            failure = exc
        self.resident, self.cached = self.cached, []
        self.cache_seen.clear()
        if pressure:
            self.cache_evictions += 1
        try:
            self.release_group()
        except Exception as exc:
            failure = failure or exc
        if failure is not None:
            raise failure

    def prepare_cache(self):
        # Reserve room for a normal streaming group as well as activations.
        # Never retain weights across component contexts or jobs.
        if not self.cache_cap:
            return
        transient = sum(sorted(self.sizes, reverse=True)[:self.max_blocks])
        if self.cached and self.available_budget() < transient:
            self.release_cache()
        if self.cached:
            return
        budget = min(self.cache_cap, max(0, self.available_budget()-transient))
        end, used = 0, 0
        while end < max(0, len(self.blocks)-self.max_blocks-1) and used+self.sizes[end] <= budget:
            used += self.sizes[end]
            end += 1
        if end:
            self.load_group(0, end)
            self.cached, self.resident = self.resident, []
            self.cache_peak_bytes = max(self.cache_peak_bytes, used)

    def load_group(self, index, required_end=None):
        budget = self.available_budget()
        required = sum(self.sizes[index:required_end]) if required_end is not None else self.sizes[index]
        if required > budget and self.cached:
            self.release_cache()
            budget = self.available_budget()
        if required > budget:
            raise RuntimeError("CUDA out of memory: decoder weights exceed available activation-safe budget")
        end = required_end if required_end is not None else group_end(self.sizes, index, budget, self.max_blocks)
        for i in range(index, end):
            self.resident.append(i)
            if self.backings is None:
                self.blocks[i].to(self.device)
            else:
                self.backings[i].load(self.device)
            self.h2d_bytes += self.sizes[i]
        self.group_loads += 1
        self.max_resident = max(self.max_resident, self.check_residency(self.cached+self.resident))

    def prehook(self, index):
        def before(module, args):
            if not self.active or self.torch.is_grad_enabled():
                raise StreamingUnsupported("Streamed forward requires no_grad/inference_mode")
            if index in self.cached:
                if index in self.cache_seen:
                    self.cache_hits += 1
                    self.cache_saved_bytes += self.sizes[index]
                self.cache_seen.add(index)
            elif index not in self.resident:
                self.release_group()
                self.load_group(index)
            if any(p.device != self.device for p in module.parameters()):
                raise RuntimeError("Streamed block was not resident on CUDA")
            self.calls[index] += 1
            self.forward_calls[index] += 1
        return before

    def posthook(self, index):
        def after(module, args, output):
            # Release after the last block of each loaded group; outputs remain on GPU.
            if not self.whole and self.resident and index == self.resident[-1]:
                self.release_group()
        return after

    def begin_forward(self, module, args):
        if not self.whole:
            self.release_group()
        self.prepare_cache()
        self.forward_calls.clear()

    def end_forward(self, module, args, output):
        if not self.whole:
            self.release_group()
        if output is not None:
            if any(self.forward_calls[i] != 1 for i in range(len(self.blocks))):
                raise StreamingUnsupported("Decoder forward did not execute every block exactly once")
            self.completed_forwards += 1

    def require_progress(self, before):
        resident_ok = self.max_resident == len(self.blocks) if self.whole else 0 < self.max_resident < len(self.blocks)
        if self.completed_forwards <= before or not resident_ok:
            raise StreamingUnsupported("No complete "+("whole-component" if self.whole else "partial-residency")+" decoder forward was observed")

    def stats(self):
        return dict(blocks=len(self.blocks), executed_blocks=len(self.calls),
                    block_calls=sum(self.calls.values()), completed_forwards=self.completed_forwards, groups=self.group_loads,
                    max_resident_blocks=self.max_resident,
                    transfer_bytes=self.h2d_bytes+self.d2h_bytes,
                    h2d_bytes=self.h2d_bytes, d2h_bytes=self.d2h_bytes,
                    avoided_return_bytes=self.avoided_return_bytes, checkpoint_backed_bytes=self.checkpoint_backed_bytes, whole_component=self.whole,
                    cache_budget_bytes=self.cache_cap, cache_peak_bytes=self.cache_peak_bytes,
                    cache_hits=self.cache_hits, cache_saved_h2d_bytes=self.cache_saved_bytes,
                    cache_evictions=self.cache_evictions)

    def deactivate(self):
        for hook in self.hooks:
            hook.remove()
        self.hooks.clear()
        failure = None
        def cleanup(action):
            nonlocal failure
            try:
                action()
            except Exception as exc:
                failure = failure or exc
        try:
            cleanup(self.release_group)
            cleanup(lambda: self.release_cache(pressure=False))
            # Recover even if upstream unexpectedly moved a non-planned block.
            for block in self.blocks:
                if any(p.device.type != "cpu" for p in block.parameters()):
                    cleanup(lambda block=block: block.to("cpu"))
            cleanup(lambda: self.move_static(self.model, "cpu"))
            cleanup(lambda: self.check_residency(()))
        finally:
            self.active = False
            self.emit(**self.stats())
        if failure is not None:
            raise failure


def install_streaming(handler, settings, emit):
    """Install a guarded adapter over the upstream component transfer context."""
    original = getattr(handler, "_load_model_context", None)
    transfer = getattr(handler, "_recursive_to_device", None)
    if not callable(original) or not callable(transfer):
        raise StreamingUnsupported("ACE component offload hooks unavailable")
    try:
        source = inspect.getsource(inspect.unwrap(original))
    except (OSError, TypeError) as exc:
        raise StreamingUnsupported("Cannot inspect ACE offload context") from exc
    if "_recursive_to_device" not in source:
        raise StreamingUnsupported("Unknown ACE offload implementation")
    if not getattr(handler, "offload_to_cpu", False) or not getattr(handler, "offload_dit_to_cpu", False):
        raise StreamingUnsupported("ACE component offload must be enabled")
    model = handler.model
    model.eval()
    model.requires_grad_(False)
    mapped_bytes = 0
    if settings.get("stream_checkpoint_backing"):
        _, blocks = decoder_blocks(model)
        mapped_bytes = rebind_checkpoint(model, blocks, settings["stream_checkpoint_path"])
    streamer = BlockStreamer(model, settings["device"], reserve_mib=settings.get("stream_reserve_mib", 1536),
                            max_blocks=settings.get("stream_max_blocks", 4),
                            budget_mib=settings.get("stream_budget_mib", 0), emit=emit,
                            reuse_cpu=bool(mapped_bytes), whole=bool(settings.get('backed_whole')),
                            cache_mib=settings.get('stream_cache_mib', 0))
    streamer.checkpoint_backed_bytes = mapped_bytes

    @contextmanager
    def context(name):
        if name != "model":
            with original(name):
                yield
            return
        def route(module, device, *args, **kwargs):
            if module is not model:
                return transfer(module, device, *args, **kwargs)
            target = streamer.torch.device(device)
            if target.type == "cuda":
                streamer.activate()
            elif target.type == "cpu":
                streamer.deactivate()
            else:
                raise StreamingUnsupported("Unexpected model transfer target")
            return module
        handler._recursive_to_device = route
        try:
            with original(name):
                if not streamer.active:
                    raise StreamingUnsupported("ACE did not activate streaming context")
                yield
        finally:
            handler._recursive_to_device = transfer
            if streamer.active:
                streamer.deactivate()

    handler._load_model_context = context
    return streamer
