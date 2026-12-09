import inspect
import pytest
from backends.ace_step.sequential import SequentialDispatch

class Handler:
    def prepare_seeds(self, seed): return seed
    def generate_music(self, captions, seed): return (captions,seed)

def test_dispatch_preserves_signature_and_lifecycle():
    events=[]
    shell=Handler()
    actual=Handler()
    proxy=SequentialDispatch(shell,lambda:events.append('load_dit') or actual,
        lambda handler,**kwargs:events.append('dit') or handler.generate_music(**kwargs),
        lambda:True)
    assert inspect.signature(proxy.generate_music)==inspect.signature(shell.generate_music)
    assert proxy.prepare_seeds(17)==17
    assert proxy.generate_music(captions='x',seed=17)==('x',17)
    proxy.require_complete()
    assert events==['load_dit','dit']
    with pytest.raises(RuntimeError): proxy.generate_music(captions='x',seed=17)

def test_dispatch_refuses_missing_lm():
    proxy=SequentialDispatch(Handler(),lambda:pytest.fail('loaded'),lambda *a:None,lambda:False)
    with pytest.raises(RuntimeError,match='successful LM'): proxy.generate_music('x',17)
    with pytest.raises(RuntimeError,match='boundary'): proxy.require_complete()
