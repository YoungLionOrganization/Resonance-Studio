"""ACE batch-local reuse of deterministic semantic-code latents."""
from functools import wraps


def install_batch_code_cache(handler, decode, prepare, emit, *, limit_bytes=16*1024**2):
    """Return wrappers; never retain tensors outside a single prepare_batch call.

    Keep the original decoder as the source of truth. A private copy prevents
    caller mutation from affecting a later hint. No training/gradient reuse.
    """
    cache = None
    used = 0
    @wraps(decode)
    def decode_codes(code_str, *args, **kwargs):
        nonlocal used
        if cache is None or not isinstance(code_str,str) or not code_str or args or kwargs:
            return decode(code_str,*args,**kwargs)
        import torch
        key = (code_str, str(handler.device), str(handler.dtype))
        if not torch.is_grad_enabled() and key in cache:
            emit('audio_code_cache', hit=True, bytes=cache[key].numel()*cache[key].element_size())
            return cache[key].clone()
        result = decode(code_str)
        if (not isinstance(result,torch.Tensor) or result.requires_grad or torch.is_grad_enabled()
                or result.ndim != 3):
            return result
        size = result.numel()*result.element_size()
        if key not in cache and len(cache)<16 and 0<size<=limit_bytes-used:
            cache[key] = result.detach().clone()
            used += size
            emit('audio_code_cache',hit=False,bytes=size)
        return result

    @wraps(prepare)
    def prepare_batch(*args,**kwargs):
        nonlocal cache,used
        if cache is not None:  # nested preparation shares only this batch
            return prepare(*args,**kwargs)
        cache,used={},0
        try:
            return prepare(*args,**kwargs)
        finally:
            cache,used=None,0
    return decode_codes,prepare_batch
