import hashlib
import json
import wave

import pytest


def bundle(folder):
    files = {name: hashlib.sha256((folder/name).read_bytes()).hexdigest()
             for name in ('voice.onnx', 'content.onnx', 'index.npy') if (folder/name).exists()}
    manifest = json.dumps(files).encode()
    (folder/'rvc.json').write_bytes(manifest)
    return dict(model='RVC', directory=str(folder), authorized=True, pitch=0, index_percent=0,
                manifest_sha256=hashlib.sha256(manifest).hexdigest())


def test_consent_and_pins(tmp_path):
    from backends.ace_step import rvc
    for name in ('voice.onnx', 'content.onnx'):
        (tmp_path/name).write_bytes(b'fixture')
    params = bundle(tmp_path)
    assert set(rvc.checkpoints(params)) == {'voice.onnx', 'content.onnx'}
    for change in (dict(authorized=1), dict(pitch=25), dict(index_percent=-1),
                   dict(index_percent=1), dict(manifest_sha256='0'*64)):
        with pytest.raises(ValueError):
            rvc.checkpoints(dict(params, **change))


def test_local_graph_pipeline(tmp_path):
    np = pytest.importorskip('numpy')
    pytest.importorskip('scipy')
    pytest.importorskip('onnxruntime')
    pytest.importorskip('onnx')
    from onnx import helper as h, TensorProto as t
    from backends.ace_step.audio_tasks import execute
    from backends.ace_step import rvc

    def graph(name, inputs, output, values):
        tensor = h.make_tensor('data', t.FLOAT, values.shape, values.ravel())
        node = h.make_node('Constant', [], [output], value=tensor)
        model = h.make_model(h.make_graph([node], name, inputs,
                             [h.make_tensor_value_info(output, t.FLOAT, values.shape)]),
                             opset_imports=[h.make_opsetid('', 13)], ir_version=8)
        (tmp_path/name).write_bytes(model.SerializeToString())

    graph('content.onnx', [h.make_tensor_value_info('wav', t.FLOAT, [1, 1, 16000])],
          'features', np.zeros((1, 50, 768), dtype=np.float32))
    inputs = [('phone', t.FLOAT, [1, 100, 768]), ('phone_lengths', t.INT64, [1]),
              ('pitch', t.INT64, [1, 100]), ('pitchf', t.FLOAT, [1, 100]),
              ('ds', t.INT64, [1]), ('rnd', t.FLOAT, [1, 192, 100])]
    graph('voice.onnx', [h.make_tensor_value_info(*args) for args in inputs], 'audio',
          np.full((1, 1, 40000), 0.125, dtype=np.float32))
    source = tmp_path/'vocals.wav'
    tone = np.sin(np.arange(48000)*220*2*np.pi/48000)
    with wave.open(str(source), 'wb') as f:
        f.setparams((2, 2, 48000, 48000, 'NONE', ''))
        f.writeframes(np.repeat((tone*4000).astype('<i2'), 2).tobytes())
    assert 430 < np.median(rvc.pitch_track(tone[::3], 100, 12)) < 450
    np.save(tmp_path/'index.npy', np.ones((8, 768), dtype=np.float32))
    params = dict(bundle(tmp_path), source=str(source), index_percent=40)
    params['source_sha256'] = hashlib.sha256(source.read_bytes()).hexdigest()
    with pytest.raises(ValueError, match='source changed'):
        execute(dict(id='stale', params=dict(params, source_sha256='0'*64), output=str(tmp_path)), lambda *a, **kw: None)
    assert not (tmp_path/'stale').exists()
    result = execute(dict(id='converted', params=params, output=str(tmp_path)), lambda *a, **kw: None)
    assert result[0]['metas']['output_sha256'] == hashlib.sha256((tmp_path/'converted'/'converted.wav').read_bytes()).hexdigest()
    with wave.open(result[0]['path'], 'rb') as f:
        assert (f.getnchannels(), f.getframerate(), f.getnframes()) == (2, 48000, 48000)
        assert abs(int(np.frombuffer(f.readframes(48000), '<i2')[4000])-4096) < 10
