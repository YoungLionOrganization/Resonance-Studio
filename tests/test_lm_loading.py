from types import SimpleNamespace
import pytest
from backends.ace_step.lm_loading import low_memory_lm


class Parameter:
    is_meta=False
    dtype="bf16"
    def is_floating_point(self): return True
    def numel(self): return 4
    def element_size(self): return 2


def test_scoped_lm_loader(tmp_path):
    (tmp_path/"model.safetensors").touch()
    calls,events=[],[]
    model=SimpleNamespace(parameters=lambda:[Parameter()])
    def load(path,**kwargs):
        calls.append(kwargs)
        return model
    original=SimpleNamespace(from_pretrained=load)
    module=SimpleNamespace(AutoModelForCausalLM=original)
    with low_memory_lm(None,tmp_path,"bf16",lambda event,**data:events.append(data),module=module):
        assert module.AutoModelForCausalLM.from_pretrained(str(tmp_path),trust_remote_code=True) is model
    assert module.AutoModelForCausalLM is original
    assert calls[0]==dict(trust_remote_code=True,torch_dtype="bf16",low_cpu_mem_usage=True,use_safetensors=True,local_files_only=True)
    assert events[0]["weight_bytes"]==8


def test_adapter_restores_on_missing_hook(tmp_path):
    (tmp_path/"model.safetensors").touch()
    original=SimpleNamespace(from_pretrained=lambda *args:None)
    module=SimpleNamespace(AutoModelForCausalLM=original)
    with pytest.raises(RuntimeError,match="not invoked"):
        with low_memory_lm(None,tmp_path,"bf16",lambda *a,**kw:None,module=module):
            pass
    assert module.AutoModelForCausalLM is original


def test_wrong_checkpoint_rejected(tmp_path):
    (tmp_path/"model.safetensors").touch()
    original=SimpleNamespace(from_pretrained=lambda *args:None)
    module=SimpleNamespace(AutoModelForCausalLM=original)
    with pytest.raises(RuntimeError,match="unexpected checkpoint"):
        with low_memory_lm(None,tmp_path,"bf16",lambda *a,**kw:None,module=module):
            module.AutoModelForCausalLM.from_pretrained(tmp_path/"other")
    assert module.AutoModelForCausalLM is original


def test_direct_gpu_loader_requires_exact_device(tmp_path):
    (tmp_path/"model.safetensors").touch()
    calls,events=[],[]
    p=Parameter()
    p.device="cuda:0"
    model=SimpleNamespace(parameters=lambda:[p])
    def load(path,**kwargs):
        calls.append(kwargs)
        return model
    original=SimpleNamespace(from_pretrained=load)
    module=SimpleNamespace(AutoModelForCausalLM=original)
    with low_memory_lm(None,tmp_path,"bf16",lambda event,**data:events.append(data),module=module,device="cuda:0"):
        module.AutoModelForCausalLM.from_pretrained(tmp_path)
    assert calls[0]["device_map"]=={"":"cuda:0"}
    assert events[0]["mode"]=="direct_gpu_bf16"
    p.device="cpu"
    with pytest.raises(RuntimeError,match="not fully resident"):
        with low_memory_lm(None,tmp_path,"bf16",lambda *a,**kw:None,module=module,device="cuda:0"):
            module.AutoModelForCausalLM.from_pretrained(tmp_path)
    assert module.AutoModelForCausalLM is original
