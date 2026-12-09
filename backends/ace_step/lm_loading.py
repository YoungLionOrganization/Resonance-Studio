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
