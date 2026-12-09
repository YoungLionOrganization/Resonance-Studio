"""Experimental selective ACE audio-code decoder loading.

Uses the checkpoint's own Python classes and original decode helper; never
materializes the diffusion model. Only local unquantized Turbo BF16 is
qualified for this experiment. No automatic activation.
"""
from contextlib import nullcontext
from copy import deepcopy
import importlib
import json
from math import prod
from pathlib import Path
from types import SimpleNamespace
import weakref

PREFIXES = ('tokenizer.quantizer.', 'detokenizer.')
DTYPE_BYTES = {'F64':8,'F32':4,'F16':2,'BF16':2,'I64':8,'I32':4,
               'I16':2,'I8':1,'U8':1,'BOOL':1}


def selected_key(key):
    return key.startswith(PREFIXES)


def indexed_shards(root):
    """Read only the selected checkpoint index entries, reject escaping paths."""
    root=Path(root).resolve()
    index=root/'model.safetensors.index.json'
    single=root/'model.safetensors'
    if index.is_file() and single.is_file():
        raise RuntimeError('Audio codec: ambiguous single and sharded checkpoint')
    if not index.is_file():
        if not single.is_file():
            raise RuntimeError('Audio codec: local safetensors required')
        return {single:None}
    mapping=json.loads(index.read_text(encoding='utf-8'))['weight_map']
    shards={}
    for key,filename in mapping.items():
        if not selected_key(key):
            continue
        path=(root/filename).resolve()
        if not path.is_relative_to(root) or path.suffix!='.safetensors' or not path.is_file():
            raise RuntimeError('Audio codec: invalid checkpoint shard')
        shards.setdefault(path,set()).add(key)
    if not shards:
        raise RuntimeError('Audio codec: no selected checkpoint tensors')
    return shards


def tensor_manifest(root, opener=None):
    """Inspect safetensors headers only; calculate selected on-disk bytes."""
    if opener is None:
        from safetensors import safe_open as opener
    entries={}
    size=0
    for path,expected in indexed_shards(root).items():
        with opener(str(path),framework='pt',device='cpu') as handle:
            available={key for key in handle.keys() if selected_key(key)}
            if expected is not None:
                if not expected <= available:
                    raise RuntimeError('Audio codec: index/shard mismatch')
                available=expected
            for key in sorted(available):
                if key in entries:
                    raise RuntimeError('Audio codec: duplicate tensor '+key)
                view=handle.get_slice(key)
                dtype=view.get_dtype()
                if dtype not in DTYPE_BYTES:
                    raise RuntimeError('Audio codec: unsupported tensor dtype '+dtype)
                size+=prod(view.get_shape())*DTYPE_BYTES[dtype]
                entries[key]=path
    if not any(k.startswith('detokenizer.') for k in entries):
        raise RuntimeError('Audio codec: detokenizer weights missing')
    return entries,size


def load_selected(module, prefix, entries, opener=None):
    """Exact key/shape validation; no initialized random weights may survive."""
    if opener is None:
        from safetensors import safe_open as opener
    expected=module.state_dict()
    keys={key[len(prefix):] for key in entries if key.startswith(prefix)}
    if keys!=set(expected):
        raise RuntimeError('Audio codec: state mismatch for '+prefix+
                           ' missing='+str(sorted(set(expected)-keys)[:8])+
                           ' extra='+str(sorted(keys-set(expected))[:8]))
    by_file={}
    for key,path in entries.items():
        if key.startswith(prefix):
            by_file.setdefault(path,[]).append(key)
    for path,group in by_file.items():
        with opener(str(path),framework='pt',device='cpu') as handle:
            for key in group:
                name=key[len(prefix):]
                src=handle.get_tensor(key)
                dst=expected[name]
                if src.shape!=dst.shape or src.is_floating_point()!=dst.is_floating_point() or (not src.is_floating_point() and src.dtype!=dst.dtype):
                    raise RuntimeError('Audio codec: incompatible tensor '+key)
                dst.copy_(src)
    return module


def construct_quantizer(factory, config, dtype):
    """Match native from_pretrained's construction dtype for derived FSQ buffers.

    The worker serializes requests. PyTorch's default dtype is process-global;
    restrict the override to the constructor and restore it even on failure.
    """
    import torch
    previous = torch.get_default_dtype()
    try:
        torch.set_default_dtype(dtype)
        return factory(dim=config.fsq_dim, levels=config.fsq_input_levels,
                       num_quantizers=config.fsq_input_num_quantizers)
    finally:
        torch.set_default_dtype(previous)


def construct_codec(handler, checkpoint, entries):
    import torch
    from transformers.dynamic_module_utils import get_class_from_dynamic_module
    config=deepcopy(handler.config)
    # This matches the current native BF16 CUDA loader's non-flash path.
    # Qualification must compare against the native helper on the local revision.
    config._attn_implementation='sdpa'
    if (getattr(config,'encoder_hidden_size',None) or config.hidden_size)!=config.hidden_size:
        raise RuntimeError('Audio codec: separate encoder dimensions not qualified')
    class_ref=getattr(config,'auto_map',{}).get('AutoModel')
    if not isinstance(class_ref,str) or '--' in class_ref:
        raise RuntimeError('Audio codec: local checkpoint AutoModel class required')
    model_class=get_class_from_dynamic_module(class_ref,str(checkpoint),local_files_only=True)
    if model_class.__name__!='AceStepConditionGenerationModel':
        raise RuntimeError('Audio codec: unknown native model class')
    native=importlib.import_module(model_class.__module__)
    # Constructors run on CPU so non-persistent FSQ/rotary buffers are initialized
    # normally. Restore RNG state; no full model or decoder constructor is called.
    with torch.random.fork_rng(devices=[]), torch.device('cpu'), torch.no_grad():
        quantizer=construct_quantizer(native.ResidualFSQ,config,handler.dtype)
        detokenizer=native.AudioTokenDetokenizer(config)
        load_selected(quantizer,'tokenizer.quantizer.',entries)
        load_selected(detokenizer,'detokenizer.',entries)
        quantizer.eval().requires_grad_(False)
        detokenizer.eval().requires_grad_(False)
    return quantizer,detokenizer


def codec_fingerprint(quantizer, detokenizer):
    """Verification-only value fingerprints; retain no tensor/module references."""
    import hashlib
    import torch
    signatures = {}
    attention = {}
    for name, module in (('quantizer', quantizer), ('detokenizer', detokenizer)):
        attention[name] = sorted({str(getattr(child.config, '_attn_implementation', None))
                                  for child in module.modules() if hasattr(child, 'config')})
        for kind, tensors in (('parameter', module.named_parameters()),
                              ('buffer', module.named_buffers())):
            for key, tensor in tensors:
                raw = tensor.detach().reshape(-1).contiguous().view(torch.uint8).cpu()
                signatures[f'{name}:{kind}:{key}'] = {
                    'shape': list(tensor.shape), 'dtype': str(tensor.dtype),
                    'device': str(tensor.device),
                    'sha256': hashlib.sha256(memoryview(raw.numpy())).hexdigest(),
                }
    return {'tensors': signatures, 'attention': attention}


def compare_codec_fingerprints(native, split):
    left, right = native['tensors'], split['tensors']
    differences = []
    for key in sorted(left.keys() | right.keys()):
        if left.get(key) != right.get(key):
            differences.append({'key': key, 'native': left.get(key), 'split': right.get(key)})
    return {'native_attention': native['attention'], 'split_attention': split['attention'],
            'native_tensors': len(left), 'split_tensors': len(right),
            'difference_count': len(differences), 'differences': differences}


def decode_selected(handler, original, checkpoint, code_str, guard, cleanup, emit, fingerprint=None):
    """Invoke the original upstream conversion using only its required submodels."""
    import torch
    if not isinstance(code_str,str) or not handler._parse_audio_code_string(code_str):
        return None
    if Path(checkpoint).name!='acestep-v15-turbo' or handler.dtype!=torch.bfloat16 or not str(handler.device).startswith('cuda'):
        raise RuntimeError('Audio codec: split path requires local Turbo BF16 CUDA')
    entries,size=tensor_manifest(checkpoint)
    gib=size/1024**3
    guard('audio_codec','load',gib)
    quantizer,detokenizer=construct_codec(handler,checkpoint,entries)
    guard('audio_codec','execute',gib)
    quantizer.to(device=handler.device,dtype=handler.dtype)
    detokenizer.to(device=handler.device,dtype=handler.dtype)
    if fingerprint is not None:
        fingerprint(codec_fingerprint(quantizer, detokenizer))
    # Preserve native parsing, indices, dtype conversion and return semantics.
    # A restricted facade fails if a different upstream helper needs extra state.
    def model_context(name):
        if name!='model':
            raise RuntimeError('Audio codec: unexpected upstream context '+name)
        return nullcontext()
    facade=SimpleNamespace(model=SimpleNamespace(tokenizer=SimpleNamespace(quantizer=quantizer),
                           detokenizer=detokenizer),device=handler.device,dtype=handler.dtype,
                           _parse_audio_code_string=handler._parse_audio_code_string,
                           _load_model_context=model_context)
    refs=[weakref.ref(obj) for obj in (quantizer,detokenizer)]
    for obj in (quantizer,detokenizer):
        refs.extend(weakref.ref(p) for p in obj.parameters())
        refs.extend(weakref.ref(p) for p in obj.buffers())
    del obj
    with torch.inference_mode():
        result=original.__func__(facade,code_str)
    target=torch.device(handler.device)
    if target.index is None:
        target=torch.device('cuda',torch.cuda.current_device())
    if (not isinstance(result,torch.Tensor) or result.ndim!=3
            or result.device!=target or result.dtype!=handler.dtype):
        raise RuntimeError('Audio codec: unexpected native result')
    del facade,quantizer,detokenizer
    cleanup()
    if any(ref() is not None for ref in refs):
        raise RuntimeError('Audio codec: outstanding weights prevent release')
    emit('audio_codec',mode='split',checkpoint_bytes=size,tensors=len(entries),
         decoder_materialized=False,state='released')
    return result
