import pytest
from backends.ace_step.config import payload

def test_payload_auto():
    p=payload({'audio_duration':0,'bpm':0},'music','',True)
    assert p['lyrics']=='[inst]' and 'bpm' not in p and 'audio_duration' not in p and p['batch_size']==1

@pytest.mark.parametrize('values',[{'task_type':'cover'},{'cfg_interval_start':.9,'cfg_interval_end':.2},{'use_random_seed':False,'seed':-1},{'timesteps':'0.1,0.9'},{'timesteps':'bad'}])
def test_validation(values):
    with pytest.raises(ValueError):payload(values,'music','',False)

def test_repaint(tmp_path):
    p=tmp_path/'src.wav';p.touch()
    assert not payload({'task_type':'repaint'},'music','',False,str(p))['thinking']
    with pytest.raises(ValueError):payload({'task_type':'repaint','repainting_start':5,'repainting_end':3},'music','',False,str(p))


@pytest.mark.parametrize("start,end", [(-1, 10), (0, -0.5), (1, 1), (2, 1),
                                       (float("nan"), 1), (0, float("inf")), ("0", 5), (False, -1), (3601, -1), (0, 3601)])
def test_invalid_repaint_rejected_before_model_loading(tmp_path, start, end):
    from backends.ace_step.local_worker import Runtime
    source = tmp_path / "source.wav"
    source.touch()
    params = dict(task_type="repaint", repainting_start=start, repainting_end=end)
    with pytest.raises(ValueError, match="repaint"):
        Runtime(lambda *args: None).handle(dict(op="generate", params=params, engine={}))
    with pytest.raises(ValueError):
        payload(params, "", "", True, str(source))
