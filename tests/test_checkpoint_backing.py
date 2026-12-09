"""Real CPU tensor rebind tests (optional torch/safetensors in CI)."""
import pytest

torch = pytest.importorskip("torch")
pytest.importorskip("safetensors")
from safetensors.torch import save_file
from backends.ace_step.checkpoint_backing import rebind_checkpoint
from backends.ace_step.streaming import decoder_blocks


def make_model():
    from torch import nn
    model=nn.Module()
    model.decoder=nn.Module()
    model.decoder.layers=nn.ModuleList([nn.Linear(4,4),nn.Linear(4,4)])
    return model.eval().requires_grad_(False)


def test_checkpoint_rebind_exact(tmp_path):
    model=make_model()
    _,blocks=decoder_blocks(model)
    before={name:p.detach().clone() for name,p in model.named_parameters()}
    save_file(before,str(tmp_path/"model.safetensors"))
    count=rebind_checkpoint(model,blocks,tmp_path)
    assert count==sum(p.numel()*p.element_size() for p in before.values())
    for name,p in model.named_parameters():
        assert torch.equal(p,before[name]) and not p.requires_grad and p.device.type=="cpu"
    with torch.no_grad():
        x=torch.ones(1,4)
        assert torch.isfinite(blocks[0](x)).all()


def test_checkpoint_rebind_rejects_transformed_weights(tmp_path):
    model=make_model()
    _,blocks=decoder_blocks(model)
    weights={name:p.detach().clone() for name,p in model.named_parameters()}
    weights[next(iter(weights))]+=1
    save_file(weights,str(tmp_path/"model.safetensors"))
    with pytest.raises(RuntimeError,match="transformed or incompatible"):
        rebind_checkpoint(model,blocks,tmp_path)


def test_rebind_incremental_reclaim_preserves_weights(tmp_path, monkeypatch):
    from backends.ace_step import checkpoint_backing as backing
    from torch import nn
    model=nn.Module()
    model.decoder=nn.Module()
    model.decoder.layers=nn.ModuleList([nn.Linear(512,512),nn.Linear(512,512)])
    model.eval().requires_grad_(False)
    _,blocks=decoder_blocks(model)
    before={name:p.detach().clone() for name,p in model.named_parameters()}
    save_file(before,str(tmp_path/'model.safetensors'))
    calls,events=[],[]
    monkeypatch.setattr(backing,'trim_host_allocator',lambda **kw:calls.append(kw.get('collect',True)))
    monkeypatch.setattr(backing,'process_memory',lambda **kw:{'process_rss_bytes':123})
    count=backing.rebind_checkpoint(model,blocks,tmp_path,reclaim_mib=1,
                                    emit=lambda **kw:events.append(kw))
    assert calls.count(False)>=2 and calls[-1] is True
    assert events[0]['stage']=='before_rebind'
    assert events[-1]['stage']=='after_rebind'
    assert events[-1]['mapped_bytes']==count
    assert all(e['process_rss_bytes']==123 for e in events)
    assert all(torch.equal(p,before[name]) for name,p in model.named_parameters())


def test_rebind_rejects_external_alias_before_mutation(tmp_path):
    model=make_model()
    model.alias=model.decoder.layers[0].weight
    _,blocks=decoder_blocks(model)
    before=blocks[0].weight
    with pytest.raises(RuntimeError,match="shared decoder parameter"):
        rebind_checkpoint(model,blocks,tmp_path)
    assert blocks[0].weight is before and model.alias is before


def test_missing_late_weight_preserves_original_slots(tmp_path):
    model=make_model()
    _,blocks=decoder_blocks(model)
    before=dict(model.named_parameters())
    weights={name:p.detach().clone() for name,p in before.items()}
    weights.pop(next(reversed(weights)))
    save_file(weights,str(tmp_path/"model.safetensors"))
    with pytest.raises(RuntimeError,match="missing decoder weight"):
        rebind_checkpoint(model,blocks,tmp_path)
    assert all(p is before[name] for name,p in model.named_parameters())
