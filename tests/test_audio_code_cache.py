"""Batch-local code reuse contract without actual checkpoint dependencies."""
import sys
from types import SimpleNamespace
from backends.ace_step.audio_code_cache import install_batch_code_cache


class Tensor:
    requires_grad=False
    ndim=3
    def __init__(self,value):self.value=value
    def numel(self):return 4
    def element_size(self):return 2
    def detach(self):return self
    def clone(self):return Tensor(self.value)


def test_batch_cache_reuses_only_identical_codes_and_clears_on_exit(monkeypatch):
    monkeypatch.setitem(sys.modules,'torch',SimpleNamespace(Tensor=Tensor,is_grad_enabled=lambda:False))
    h=SimpleNamespace(device='cuda',dtype='bf16')
    calls,events=[],[]
    def decode(code):
        calls.append(code)
        return Tensor(code)
    def prepare():
        first=h.decode('a')
        first.value='modified'
        return h.decode('a').value,h.decode('b').value
    h.decode,h.prepare=install_batch_code_cache(h,decode,prepare,lambda event,**data:events.append(data))
    assert h.prepare()==('a','b')
    assert calls==['a','b']
    assert h.prepare()==('a','b')
    assert calls==['a','b','a','b']
    assert sum(e['hit'] for e in events)==2
    h.decode('a')
    assert calls[-1]=='a' and len(calls)==5


def test_cache_budget_and_exception_cleanup(monkeypatch):
    import pytest
    monkeypatch.setitem(sys.modules,'torch',SimpleNamespace(Tensor=Tensor,is_grad_enabled=lambda:False))
    h=SimpleNamespace(device='cuda',dtype='bf16')
    calls=[]
    def decode(code):
        calls.append(code)
        return Tensor(code)
    def prepare(fail):
        h.decode('a')
        h.decode('a')
        if fail:raise ValueError('failed')
    h.decode,h.prepare=install_batch_code_cache(h,decode,prepare,lambda *a,**kw:None,limit_bytes=8)
    with pytest.raises(ValueError):h.prepare(True)
    h.prepare(False)
    assert calls==['a','a']
    h.decode,h.prepare=install_batch_code_cache(h,decode,prepare,lambda *a,**kw:None,limit_bytes=7)
    h.prepare(False)
    assert calls==['a']*4
