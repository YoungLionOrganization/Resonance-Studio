"""Opt-in checkpoint-backed frozen decoder weights.

Keep original CPU parameters while GPU copies execute. Only remap exact,
unchanged checkpoint tensors; never silently substitute incompatible weights.
"""
from pathlib import Path
import json
import gc

if __package__:
    from .system_probe import trim_host_allocator, process_memory
else:
    from system_probe import trim_host_allocator, process_memory


def slots(block):
    for module in block.modules():
        for key, param in module._parameters.items():
            if param is not None:
                yield module, key, param


def rebind_checkpoint(model, blocks, folder, *, reclaim_mib=512, emit=None):
    import torch
    from safetensors import safe_open
    folder = Path(folder)
    selected = {}
    for block in blocks:
        for module,key,param in slots(block):
            identity = id(param)
            previous = selected.get(identity)
            if previous is not None and (previous[0] is not module or previous[1] != key):
                raise RuntimeError("Checkpoint backing: shared decoder parameter slots")
            selected[identity] = (module,key)
    # Reject aliases outside selected blocks as well.
    for module,key,param in slots(model):
        previous = selected.get(id(param))
        if previous is not None and (previous[0] is not module or previous[1] != key):
            raise RuntimeError("Checkpoint backing: shared decoder parameter slots")
    param = None
    names = {name: selected[id(p)] for name,p in model.named_parameters() if id(p) in selected}
    if len(names) != len(selected) or not names:
        raise RuntimeError("Checkpoint backing: ambiguous decoder parameter names")
    if (folder/"model.safetensors").is_file():
        sources = {"model.safetensors": list(names)}
    else:
        mapping = json.loads((folder/"model.safetensors.index.json").read_text())["weight_map"]
        sources = {}
        for name in names:
            shard = mapping.get(name, "")
            if not shard or Path(shard).name != shard or shard in (".", ".."):
                raise RuntimeError("Checkpoint backing: missing decoder weight "+name)
            sources.setdefault(shard, []).append(name)
    # Validate shard coverage and tensor metadata before replacing any slot.
    for shard, keys in sources.items():
        with safe_open(str(folder/shard), framework="pt", device="cpu") as handle:
            available = set(handle.keys())
            for name in keys:
                if name not in available:
                    raise RuntimeError("Checkpoint backing: missing decoder weight "+name)
                module,key = names[name]
                old = module._parameters[key]
                if old.device.type != "cpu" or old.requires_grad or tuple(handle.get_slice(name).get_shape()) != tuple(old.shape):
                    raise RuntimeError("Checkpoint backing: transformed or incompatible weight "+name)
    old = None
    total = 0
    reclaimed_at = 0
    interval = max(1, int(reclaim_mib))*1024**2
    def report(stage):
        if emit is not None:
            try:
                memory = process_memory(detailed=False)
            except Exception:
                memory = {}
            emit(stage=stage, mapped_bytes=total, **memory)
    report("before_rebind")
    # A failure aborts loading; the caller discards the entire handler.
    with torch.no_grad():
        for shard, keys in sources.items():
            with safe_open(str(folder/shard), framework="pt", device="cpu") as handle:
                available = set(handle.keys())
                for name in keys:
                    module,key = names.pop(name)
                    old = module._parameters[key]
                    if name not in available:
                        raise RuntimeError("Checkpoint backing: missing decoder weight "+name)
                    mapped = handle.get_tensor(name)
                    if (old.device.type != "cpu" or old.requires_grad or mapped.dtype != old.dtype
                            or mapped.shape != old.shape or not torch.equal(mapped, old.detach())):
                        raise RuntimeError("Checkpoint backing: transformed or incompatible weight "+name)
                    module._parameters[key] = torch.nn.Parameter(mapped, requires_grad=False)
                    total += mapped.numel()*mapped.element_size()
                    del old, mapped
                    # Release freed native heap pages incrementally instead of
                    # retaining allocator slack until every shard is remapped.
                    if total-reclaimed_at >= interval:
                        trim_host_allocator(collect=False)
                        reclaimed_at = total
                        report('reclaim')
    selected.clear()
    trim_host_allocator()
    report('after_rebind')
    return total


class FrozenBlockBacking:
    def __init__(self, torch, block):
        self.torch, self.block = torch, block
        self.originals = []

    def load(self, device):
        if self.originals:
            raise RuntimeError("Checkpoint backing: already resident")
        try:
            with self.torch.inference_mode(False), self.torch.no_grad():
                for module,key,cpu in list(slots(self.block)):
                    if cpu.device.type != "cpu" or cpu.requires_grad:
                        raise RuntimeError("Checkpoint backing: expected frozen CPU weight")
                    gpu = self.torch.nn.Parameter(cpu.detach().to(device=device), requires_grad=False)
                    self.originals.append((module,key,cpu,gpu,gpu._version))
                    module._parameters[key] = gpu
                # Buffers retain the native movement semantics.
                for module in self.block.modules():
                    for key, value in module._buffers.items():
                        if value is not None:
                            module._buffers[key] = value.to(device=device)
        except BaseException:
            self.release()
            raise

    def release(self):
        modified = False
        saved = 0
        for module,key,cpu,gpu,version in self.originals:
            modified |= module._parameters.get(key) is not gpu or gpu._version != version
            module._parameters[key] = cpu
            saved += cpu.numel()*cpu.element_size()
        self.originals.clear()
        self.block.to("cpu")
        if modified:
            raise RuntimeError("Checkpoint backing: a frozen GPU weight was modified")
        return saved
