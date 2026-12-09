import json
from pathlib import Path
import pytest
from backends.ace_step.config import payload, atomic_json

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

def test_atomic(tmp_path):
    p=tmp_path/'a'/'test.json';atomic_json(p,{'title':'Şarkı'});assert json.loads(p.read_text(encoding='utf-8'))['title']=='Şarkı'
