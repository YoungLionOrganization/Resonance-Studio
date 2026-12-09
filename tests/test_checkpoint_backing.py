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
