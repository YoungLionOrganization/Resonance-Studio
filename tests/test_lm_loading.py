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


def cache_fixture():
    from backends.ace_step.hardware import lm_cache_geometry
    config=dict(model_type='qwen3',num_hidden_layers=28,num_attention_heads=16,
                num_key_value_heads=8,hidden_size=2048,head_dim=128,
                max_position_embeddings=40960)
    class Cache:
        def __init__(self,config,offloading,offload_only_non_sliding):
            assert offloading and not offload_only_non_sliding
            self.offloading=True
            self.length=0
        def get_seq_length(self): return self.length
    class Model:
        def __init__(self):
            self.config=SimpleNamespace(to_dict=lambda:config)
            self.generation_config=SimpleNamespace(num_beams=1,num_return_sequences=1)
            self.parameter=Parameter()
            self.parameter.device='cuda:0'
            self.parameter.dtype='torch.bfloat16'
        def parameters(self): return [self.parameter]
        def forward(self,input_ids,**kwargs):
            cache=kwargs.get('past_key_values')
            if cache is not None: cache.length+=input_ids.shape[1]
            return SimpleNamespace(past_key_values=cache)
        def generate(self,input_ids,**kwargs):
            return self.forward(input_ids,past_key_values=kwargs['past_key_values'])
    return Model(),Cache,lm_cache_geometry(config)


def test_offloaded_cache_custom_and_standard_paths_restore_methods():
    from backends.ace_step.lm_loading import offloaded_lm_cache
    model,factory,geometry=cache_fixture()
    ids=SimpleNamespace(shape=(2,100))
    events=[]
    with offloaded_lm_cache(model,geometry,lambda e,**d:events.append((e,d)),factory=factory):
        first=model.forward(ids,use_cache=True).past_key_values
        assert first.offloading and first.length==100
        assert model.forward(SimpleNamespace(shape=(2,1)),past_key_values=first,use_cache=True).past_key_values is first
        result=model.generate(input_ids=ids,max_new_tokens=1300)
        assert result.past_key_values is not first
        assert result.past_key_values.offloading
    assert 'forward' not in model.__dict__ and 'generate' not in model.__dict__
    assert events==[('lm_cache',dict(mode='offloaded_bf16',forwards=3,max_tokens=4096,max_batch=2))]


def test_offloaded_cache_rejects_oversize_and_restores_on_failure():
    from backends.ace_step.lm_loading import offloaded_lm_cache
    model,factory,geometry=cache_fixture()
    with pytest.raises(RuntimeError,match='token budget exceeded'):
        with offloaded_lm_cache(model,geometry,lambda *a,**k:None,factory=factory):
            model.generate(input_ids=SimpleNamespace(shape=(2,3000)),max_new_tokens=1300)
    assert 'forward' not in model.__dict__
    with pytest.raises(RuntimeError,match='Unexpected resident LM cache'):
        with offloaded_lm_cache(model,geometry,lambda *a,**k:None,factory=factory):
            model.forward(SimpleNamespace(shape=(1,10)),past_key_values=object())
    assert 'generate' not in model.__dict__
    model.parameter.device='cpu'
    with pytest.raises(RuntimeError,match='resident CUDA BF16'):
        with offloaded_lm_cache(model,geometry,lambda *a,**k:None,factory=factory):
            pass
