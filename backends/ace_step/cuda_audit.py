"""Opt-in runtime evidence for real CUDA checkpoint validation."""
from collections import Counter
if __package__:
    from .streaming import decoder_blocks
else:
    from streaming import decoder_blocks


class CudaExecutionAudit:
    def __init__(self, model, device):
        import torch
        self.torch = torch
        self.device = torch.device(device)
        if self.device.type != "cuda":
            raise RuntimeError("CUDA audit requires CUDA")
        if self.device.index is None:
            self.device = torch.device("cuda", torch.cuda.current_device())
        self.decoder, self.blocks = decoder_blocks(model)
        self.calls = Counter()
        self.forward_calls = Counter()
        self.completed = 0
        self.max_resident_blocks = 0
        self.hooks = []
        self.start = torch.cuda.Event(enable_timing=True)
        self.end = torch.cuda.Event(enable_timing=True)

    def __enter__(self):
        try:
            self.start.record(self.torch.cuda.current_stream(self.device))
            self.hooks.append(self.decoder.register_forward_pre_hook(self.begin))
            self.hooks.append(self.decoder.register_forward_hook(self.finish))
            for index, block in enumerate(self.blocks):
                self.hooks.append(block.register_forward_hook(self.check(index)))
        except BaseException:
            self.close()
            raise
        return self

    def begin(self, module, args):
        self.forward_calls.clear()

    def finish(self, module, args, output):
        if any(self.forward_calls[i] != 1 for i in range(len(self.blocks))):
            raise RuntimeError("CUDA audit: incomplete decoder forward")
        self.completed += 1

    def tensors(self, value):
        if self.torch.is_tensor(value):
            yield value
        elif isinstance(value, (tuple, list)):
            for item in value:
                yield from self.tensors(item)
        elif isinstance(value, dict):
            for item in value.values():
                yield from self.tensors(item)

    def check(self, index):
        def verify(module, args, output):
            params = list(module.parameters())
            if not params or any(p.device != self.device for p in params):
                raise RuntimeError(f"CUDA audit: block {index} weights are not on {self.device}")
            outputs = list(self.tensors(output))
            if not outputs or not any(t.is_floating_point() and t.device == self.device for t in outputs):
                raise RuntimeError(f"CUDA audit: block {index} produced no floating CUDA tensor")
            # Count actual complete block residency, not just configured mode.
            resident = sum(1 for block in self.blocks if all(p.device == self.device for p in block.parameters()))
            self.max_resident_blocks = max(self.max_resident_blocks, resident)
            self.calls[index] += 1
            self.forward_calls[index] += 1
        return verify

    def close(self):
        for hook in self.hooks:
            hook.remove()
        self.hooks.clear()

    def __exit__(self, kind, value, trace):
        self.close()
        return False

    def result(self):
        self.end.record(self.torch.cuda.current_stream(self.device))
        self.end.synchronize()
        if not self.completed or len(self.calls) != len(self.blocks):
            raise RuntimeError("CUDA audit: no complete GPU decoder forward observed")
        return dict(device=str(self.device), decoder_blocks=len(self.blocks),
                    executed_blocks=len(self.calls), completed_forwards=self.completed,
                    block_calls=sum(self.calls.values()), max_resident_blocks=self.max_resident_blocks,
                    cuda_elapsed_ms=self.start.elapsed_time(self.end))


class VaeCudaAudit:
    """Reject upstream CPU decode fallback in the explicit GPU priority mode."""
    def __init__(self, vae, device):
        import torch
        self.torch = torch
        self.vae = vae
        self.device = torch.device(device)
        if self.device.index is None:
            self.device = torch.device("cuda", torch.cuda.current_device())
        self.calls = 0
        self.original = None

    def __enter__(self):
        self.original = getattr(self.vae, "decode", None)
        if not callable(self.original):
            raise RuntimeError("GPU priority: VAE decode method unavailable")
        from functools import wraps
        @wraps(self.original)
        def decode(*args, **kwargs):
            params = list(self.vae.parameters())
            if not params or any(p.device != self.device for p in params):
                raise RuntimeError("CUDA out of memory: GPU priority rejected VAE CPU fallback")
            result = self.original(*args, **kwargs)
            self.calls += 1
            return result
        self.vae.decode = decode
        return self

    def __exit__(self, *exc):
        self.vae.decode = self.original
        return False

    def result(self):
        if not self.calls:
            raise RuntimeError("GPU priority: no CUDA VAE decode observed")
        return dict(device=str(self.device), decode_calls=self.calls)
