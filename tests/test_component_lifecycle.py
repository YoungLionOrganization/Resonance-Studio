"""Independent lifecycle contract tests; no ACE installation or GPU required."""
import gc
import inspect
from contextlib import contextmanager
from types import SimpleNamespace
import pytest
from backends.ace_step.component_lifecycle import ComponentLifecycle, ComponentHandle, release_lm_before_dit

class Module:
    def __init__(self,name):
        self.name=name
        self.device='cpu'
        self.weight=SimpleWeight()
    def parameters(self):
        return iter([self.weight])
    def buffers(self):
        return iter([])
    def __call__(self,value):return (self.name,value)

class SimpleWeight:pass

class Handler:
    device='cuda'
    dtype='bf16'
    def __init__(self):
        self.model=self.vae=self.text_encoder=None
        self.config=SimpleNamespace(model_type='fake')
        self.silence_latent=self
        self.loads=[]
    def to(self,*args,**kwargs):return self
    def _load_main_model_from_checkpoint(self,model_checkpoint_path):return self.load('model')
    def _load_vae_model(self,checkpoint_dir):return self.load('vae')
    def _load_text_encoder_and_tokenizer(self,checkpoint_dir):return self.load('text_encoder')
    def load(self,name):
        self.loads.append(name)
        setattr(self,name,Module(name))
        return name
    def initialize(self):
        self._load_main_model_from_checkpoint('test')
        self._load_vae_model('test')
        self._load_text_encoder_and_tokenizer('test')
    def _recursive_to_device(self,obj,device,dtype):
        obj.device=device
    def _get_vae_dtype(self):return self.dtype
    @contextmanager
    def _load_model_context(self,name):
        obj=getattr(self,name)
        obj.device='cuda'
        try:yield
        finally:obj.device='cpu'
    def generate_music(self,caption):return caption

def make(mode):
    handler=Handler()
    events=[]
    guards=[]
    m=ComponentLifecycle(handler,mode,{'device':'cuda'},'test',
        lambda *args:guards.append(args),lambda event,**data:events.append(data),
        bootstrap=lambda name,*_:name,cleanup=gc.collect)
    with m.initialization():handler.initialize()
    m.install()
    return handler,m,events,guards

def test_lazy_defers_and_retains_offloaded_components():
    h,m,events,guards=make('lazy')
    assert not h.loads
    assert h.model.config.model_type=='fake'
    assert isinstance(h.vae,ComponentHandle)
    for _ in range(2):
        with h._load_model_context('vae'):
            assert h.vae.device=='cuda'
            assert h.vae(3)==('vae',3)
    assert h.loads==['vae']
    assert m.modules['vae'].device=='cpu'
    assert guards.count(('vae','load'))==1
    assert not any(e['state']=='released' for e in events)
    m.close()
    assert h.vae is None

@pytest.mark.parametrize('mode',['unloading','unloading_lazy'])
def test_release_then_reload(mode):
    h,m,events,guards=make(mode)
    assert len(h.loads)==(3 if mode=='unloading' else 0)
    with h._load_model_context('model'):
        assert h.model.device=='cuda'
    assert not m.modules
    with h._load_model_context('text_encoder'):
        assert h.text_encoder.device=='cuda'
    with h._load_model_context('vae'):
        assert h.vae.device=='cuda'
    assert not m.modules
    assert {'model','vae','text_encoder'} <= {e['component'] for e in events if e['state']=='released'}
    assert h.loads.count('vae')==(2 if mode=='unloading' else 1)
    m.close()

def test_escaped_tensor_reference_is_not_reported_released():
    h,m,events,_=make('unloading_lazy')
    with h._load_model_context('vae'):
        weight=h.vae.weight
    assert weight is not None
    assert any(e['state']=='release_pending' for e in events)
    assert not any(e['state']=='released' for e in events)
    with pytest.raises(RuntimeError,match='outstanding reference'):
        with h._load_model_context('model'):
            pytest.fail('must not load over retained weights')
    assert h.loads==['vae']
    with pytest.raises(RuntimeError,match='outstanding reference'):
        m.require_generation((0,0))
    del weight
    m.verify_releases()
    assert any(e['state']=='released' for e in events)
    m.close()

def test_nested_context_keeps_active_components():
    h,m,_,_=make('unloading_lazy')
    with h._load_model_context('model'):
        with h._load_model_context('text_encoder'):
            assert 'model' in m.modules
        assert 'model' in m.modules
    assert not m.modules
    m.close()

def test_lm_unload_boundary_preserves_signature():
    h=Handler()
    events=[]
    lm=SimpleNamespace(llm=object(),llm_initialized=True)
    def unload():
        lm.llm=None
        lm.llm_initialized=False
    lm.unload=unload
    sig=inspect.signature(h.generate_music)
    with release_lm_before_dit(h,lm,lambda event,**data:events.append(data)):
        assert inspect.signature(h.generate_music)==sig
        assert lm.llm is not None
        assert h.generate_music('music')=='music'
        assert lm.llm is None
    assert events==[{'component':'lm','state':'released','mode':'unloading'}]
    assert inspect.signature(h.generate_music)==sig


def test_unused_vae_scope_does_not_overlap_dit():
    h,m,events,guards=make('unloading_lazy')
    with h._load_model_context('vae'):
        assert h.loads==[]
        with h._load_model_context('model'):
            assert h.model.device=='cuda'
            assert set(m.modules)=={'model'}
        assert not m.modules
    assert h.loads==['model']
    assert ('vae','load') not in guards
    assert any(e['component']=='vae' and e['state']=='unused_context' for e in events)
    m.close()

def test_vae_is_materialized_on_actual_access_after_nested_dit():
    h,m,events,_=make('unloading_lazy')
    with h._load_model_context('vae'):
        with h._load_model_context('model'):
            assert h.model.device=='cuda'
        assert not m.modules
        assert h.vae(3)==('vae',3)
        assert h.vae.device=='cuda'
        with h._load_model_context('vae'):
            assert h.vae.device=='cuda'
        assert set(m.modules)=={'vae'}
    assert not m.modules and not m.pending and not m.active
    assert h.loads==['model','vae']
    assert not any(e['state']=='unused_context' for e in events)
    m.close()


def test_local_weight_reference_released_at_native_helper_return():
    h,m,events,_=make('unloading_lazy')
    def decode(code):
        with h._load_model_context('model'):
            quantizer=h.model.weight
            result=code+1
        # The reference is deliberately alive after the inner scope.
        assert quantizer is not None
        assert 'model' in m.retired
        assert not any(e['state']=='released' for e in events)
        return result
    h._decode_audio_codes_to_latents=decode
    m.install()
    assert h._decode_audio_codes_to_latents(7)==8
    assert not m.retired
    assert [e['state'] for e in events if e['component']=='model']==['deferred','loaded','release_pending','released']
    with h._load_model_context('vae'):
        assert h.vae.device=='cuda'
    m.close()
    assert h._decode_audio_codes_to_latents is decode


def test_next_component_verifies_returned_local_references():
    h,m,events,_=make('unloading_lazy')
    def prepare():
        with h._load_model_context('model'):
            local=h.model.weight
        assert local is not None
        assert 'model' in m.retired
    prepare()
    with h._load_model_context('text_encoder'):
        assert not m.retired
        assert h.text_encoder.device=='cuda'
    assert h.loads==['model','text_encoder']
    m.close()


def test_cuda_audit_installs_before_streaming_hooks(monkeypatch):
    import backends.ace_step.component_lifecycle as lifecycle
    h,m,events,_=make('unloading_lazy')
    order=[]
    class Audit:
        completed=1
        def __init__(self,obj,device): pass
        def __enter__(self): order.append('audit_enter');return self
        def __exit__(self,*exc): order.append('audit_exit')
        def result(self): return dict(completed_forwards=1)
    @contextmanager
    def execute(name,obj):
        order.append('stream_enter')
        yield None
        order.append('stream_exit')
    monkeypatch.setattr(lifecycle,'CudaExecutionAudit',Audit)
    monkeypatch.setattr(m,'execution',execute)
    m.settings['verify_cuda']=True
    with h._load_model_context('model'):
        order.append('forward')
    assert order==['audit_enter','stream_enter','forward','stream_exit','audit_exit']
    assert m.decoder_forwards==1
    assert not m.retired
    m.close()
