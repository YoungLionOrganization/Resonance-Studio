import hashlib
import wave

import pytest

from backends.ace_step.audio_tasks import DEMUCS, execute, transcript, verify
from backends.ace_step.local_worker import Runtime


def test_model_pins(tmp_path):
    file = tmp_path / 'config.json'
    file.write_bytes(b'{}')
    verify(tmp_path, {file.name: hashlib.sha1(b'blob 2\x00{}').hexdigest()})
    verify(tmp_path, {file.name: hashlib.sha256(b'{}').hexdigest()})
    with pytest.raises(ValueError):
        verify(tmp_path, {file.name: '0' * 64})


def test_subtitles(tmp_path):
    transcript(tmp_path, 'Söz', [{'timestamp': (61.51, 63), 'text': 'Söz'}], 80)
    assert '00:01:01,510 --> 00:01:03,000' in (tmp_path/'transcript.srt').read_text()
    assert (tmp_path/'transcript.vtt').read_text().startswith('WEBVTT\n\n1\n00:01:01.510')


@pytest.mark.parametrize('bounds', [(1, None), (2, 1), (0, 100), (0, 0.0001)])
def test_invalid_times_only_export_text(tmp_path, bounds):
    transcript(tmp_path, 'Söz', [{'timestamp': bounds, 'text': 'Söz'}], 60)
    assert list(tmp_path.iterdir()) == [tmp_path / 'transcript.txt']


@pytest.mark.parametrize('model', [DEMUCS, 'whisper-large-v3-turbo', 'Qwen3-ASR-1.7B'])
def test_missing_checkpoint_before_import(tmp_path, model):
    audio = tmp_path / 'private-name.wav'
    with wave.open(str(audio), 'wb') as f:
        f.setparams((1, 2, 44100, 44100, 'NONE', ''))
        f.writeframes(bytes(88200))
    request = dict(op='audio_task', id='test', output=str(tmp_path),
                   params=dict(model=model, source=str(audio), directory=str(tmp_path), sha256='0'*64))
    with pytest.raises(ValueError, match='Incomplete'):
        execute(request, None)
    with pytest.raises(RuntimeError) as error:
        Runtime(lambda *a, **kw: None).handle(request)
    assert str(tmp_path) not in str(error.value)
    assert not (tmp_path / 'test').exists()


def test_analysis_report_rejects_duplicate_stems(tmp_path):
    from scripts.verify_analysis import inspect_output, STEMS
    source = tmp_path/'input.wav'
    for index, path in enumerate([source] + [tmp_path/(name+'.wav') for name in STEMS]):
        with wave.open(str(path), 'wb') as f:
            f.setparams((1, 2, 44100, 44100, 'NONE', ''))
            f.writeframes(bytes([index, 0])*44100)
    assert inspect_output(source, tmp_path, DEMUCS)['distinct_stems'] == 4
    (tmp_path/'bass.wav').write_bytes((tmp_path/'other.wav').read_bytes())
    with pytest.raises(ValueError, match='Duplicate'):
        inspect_output(source, tmp_path, DEMUCS)
