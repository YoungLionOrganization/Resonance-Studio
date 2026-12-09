import json
from types import SimpleNamespace
from pathlib import Path
import pytest
from backends.ace_step.audio_codec import indexed_shards, tensor_manifest


def test_selects_only_codec_shards(tmp_path):
    for name in ('codec.safetensors','decoder.safetensors'):
        (tmp_path/name).touch()
    (tmp_path/'model.safetensors.index.json').write_text(json.dumps({'weight_map':{
        'tokenizer.quantizer.proj.weight':'codec.safetensors',
        'detokenizer.weight':'codec.safetensors',
        'decoder.layers.0.weight':'decoder.safetensors'}}),encoding='utf-8')
    assert indexed_shards(tmp_path)=={tmp_path/'codec.safetensors':{'tokenizer.quantizer.proj.weight','detokenizer.weight'}}
    opened=[]
    class Header:
        def __enter__(self): return self
        def __exit__(self,*exc): pass
        def keys(self):return ['detokenizer.weight','tokenizer.quantizer.proj.weight','decoder.other']
        def get_slice(self,key):return SimpleNamespace(get_dtype=lambda:'BF16',get_shape=lambda:[2,3])
        def get_tensor(self,key):pytest.fail('manifest must not read weights')
    def opener(path,**kwargs):
        opened.append(Path(path))
        return Header()
    entries,size=tensor_manifest(tmp_path,opener)
    assert set(entries)=={'detokenizer.weight','tokenizer.quantizer.proj.weight'}
    assert size==24 and opened==[tmp_path/'codec.safetensors']


def test_rejects_escaping_shard(tmp_path):
    root=tmp_path/'model'
    root.mkdir()
    (tmp_path/'outside.safetensors').touch()
    (root/'model.safetensors.index.json').write_text(json.dumps({'weight_map':{'detokenizer.weight':'../outside.safetensors'}}),encoding='utf-8')
    with pytest.raises(RuntimeError,match='invalid checkpoint shard'):
        indexed_shards(root)


def test_selected_weight_copy_strict_with_real_tiny_tensors(tmp_path):
    torch=pytest.importorskip('torch')
    safe=pytest.importorskip('safetensors.torch')
    from backends.ace_step.audio_codec import load_selected
    module=torch.nn.Linear(2,3)
    path=tmp_path/'model.safetensors'
    safe.save_file({'detokenizer.weight':torch.ones(3,2),'detokenizer.bias':torch.zeros(3),
                    'decoder.weight':torch.randn(4,4)},str(path))
    entries,_=tensor_manifest(tmp_path)
    with torch.no_grad():
        load_selected(module,'detokenizer.',entries)
    assert torch.equal(module.weight,torch.ones(3,2))
    with pytest.raises(RuntimeError,match='state mismatch'):
        load_selected(torch.nn.Linear(2,3,bias=False),'detokenizer.',entries)


def test_codec_fingerprint_detects_nonpersistent_buffers_and_weight_changes():
    torch=pytest.importorskip('torch')
    from backends.ace_step.audio_codec import codec_fingerprint, compare_codec_fingerprints
    from copy import deepcopy
    q=torch.nn.Linear(2,3).to(dtype=torch.bfloat16)
    d=torch.nn.Linear(3,2).to(dtype=torch.bfloat16)
    d.register_buffer('rotary',torch.tensor([1.,2.]),persistent=False)
    q2,d2=deepcopy(q),deepcopy(d)
    first=codec_fingerprint(q,d)
    assert compare_codec_fingerprints(first,codec_fingerprint(q2,d2))['difference_count']==0
    with torch.no_grad():
        d2.rotary[0]=0
        q2.weight[0,0]+=1
    diff=compare_codec_fingerprints(first,codec_fingerprint(q2,d2))
    assert diff['difference_count']==2
    assert {item['key'] for item in diff['differences']}=={
        'quantizer:parameter:weight','detokenizer:buffer:rotary'}


def test_quantizer_construction_uses_native_dtype_and_restores_default():
    torch=pytest.importorskip('torch')
    from backends.ace_step.audio_codec import construct_quantizer
    config=SimpleNamespace(fsq_dim=8,fsq_input_levels=[8,5],fsq_input_num_quantizers=1)
    original=torch.get_default_dtype()
    def factory(**kwargs):
        assert kwargs==dict(dim=8,levels=[8,5],num_quantizers=1)
        assert torch.get_default_dtype()==torch.bfloat16
        return torch.arange(8)/7*2-1
    actual=construct_quantizer(factory,config,torch.bfloat16)
    assert actual.dtype==torch.bfloat16
    assert torch.get_default_dtype()==original
    def broken(**kwargs):
        assert torch.get_default_dtype()==torch.bfloat16
        raise RuntimeError('constructor failure')
    with pytest.raises(RuntimeError,match='constructor failure'):
        construct_quantizer(broken,config,torch.bfloat16)
    assert torch.get_default_dtype()==original
