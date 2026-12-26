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


def test_pinned_speech_download(tmp_path, monkeypatch):
    from types import SimpleNamespace
    from backends.ace_step import model_download as manager
    name = 'speech-test'
    revision = 'c'*40
    blobs = {'config.json': b'{}', 'model.safetensors': b'fixture'}
    digests = {key: hashlib.sha256(value).hexdigest() for key, value in blobs.items()}
    monkeypatch.setitem(manager.PINS, name, dict(id='fixture/test', revision=revision, files=digests))
    def metadata(repo, **kw):
        assert repo == 'fixture/test' and kw['revision'] == revision
        return SimpleNamespace(sha=revision, siblings=[
            SimpleNamespace(rfilename=k, size=len(v), lfs={'sha256': digests[k]}) for k, v in blobs.items()
        ] + [SimpleNamespace(rfilename='untrusted.py')])
    def fetch(**kw):
        assert kw['revision'] == revision and set(kw['allow_patterns']) == set(blobs)
        for key, value in blobs.items():
            (tmp_path / kw['local_dir'] / key).write_bytes(value)
    target = manager.download(tmp_path, name, SimpleNamespace(model_info=metadata), fetch)
    assert (target/'model.safetensors').read_bytes() == b'fixture'
    with pytest.raises(FileExistsError):
        manager.download(tmp_path, name, None, None)


def test_cleanup_requires_pinned_archive_and_changed_output(tmp_path):
    from scripts.verify_analysis import CLEAN, inspect_output
    path = tmp_path / 'clean.wav'
    with wave.open(str(path), 'wb') as f:
        f.setparams((1, 2, 48000, 48000, 'NONE', ''))
        f.writeframes(b'\x01\0'*48000)
    (tmp_path/'DeepFilterNet3.zip').write_bytes(b'unverified')
    with pytest.raises(ValueError, match='revision mismatch'):
        execute(dict(id='test', params=dict(model=CLEAN, directory=str(tmp_path), source=str(path))), None)
    with pytest.raises(ValueError, match='Invalid output'):
        inspect_output(path, tmp_path, CLEAN)


def test_layer_boundaries_and_rights():
    from backends.ace_step.clips import validate, QWEN, EFFECT, VOX
    params = dict(start=0, end=48000, model=EFFECT, text='chimes', seed=43, level=25)
    with pytest.raises(ValueError):
        validate(params, 48000, 48000)
    validate(dict(params, licensed=True), 48000, 48000)
    with pytest.raises(ValueError):
        validate(dict(params, licensed=True, end=48001), 48000, 48000)
    with pytest.raises(ValueError):
        validate(dict(params, model=QWEN, speaker='Zenfira', authorized=True), 48000, 48000)
    for model in (QWEN, VOX):
        for denied in (None, False, 1):
            with pytest.raises(ValueError, match='authorization'):
                validate(dict(params, model=model, speaker='Ryan', authorized=denied), 48000, 48000)
        validate(dict(params, model=model, speaker='Ryan', authorized=True), 48000, 48000)


def test_cpu_adapters_cover_installed_model_catalog():
    from backends.ace_step import audio_tasks as tasks
    assert set(tasks.ADAPTERS) == {*tasks.CLIPS, *tasks.PINS, DEMUCS, tasks.CLEAN, 'RVC'}
    for model, adapter in tasks.ADAPTERS.items():
        assert callable(adapter.run) and adapter.ram_gib > 0 and adapter.device == 'cpu'
        if model not in (DEMUCS, 'RVC'):
            assert adapter.checkpoints({})


def test_staged_stems_are_complete_aligned_distinct_and_private(tmp_path):
    from backends.ace_step.audio_tasks import ADAPTERS, STEMS
    adapter = ADAPTERS[DEMUCS]

    def check():
        return adapter.outputs(tmp_path, 44100, 1, 44100, {})

    def write(name, value, count=44100):
        with wave.open(str(tmp_path / (name + '.wav')), 'wb') as stream:
            stream.setparams((1, 2, 44100, count, 'NONE', ''))
            stream.writeframes(bytes([value, 0]) * count)

    for i, stem in enumerate(STEMS):
        write(stem, i+1)
    assert check() == sorted(name + '.wav' for name in STEMS)
    hidden = tmp_path / 'private.json'
    hidden.write_text('private')
    with pytest.raises(ValueError):
        check()
    hidden.unlink()
    write('bass', 1)
    with pytest.raises(ValueError):
        check()
    write('bass', 2, 44099)
    with pytest.raises(ValueError):
        check()
    (tmp_path / 'bass.wav').unlink()
    with pytest.raises(ValueError):
        check()


def test_staged_clip_lengths_and_transcript_pairs(tmp_path):
    from backends.ace_step import audio_tasks as tasks
    for name, count in [('mix', 48000), ('layer', 12000)]:
        with wave.open(str(tmp_path / (name + '.wav')), 'wb') as stream:
            stream.setparams((2, 2, 48000, count, 'NONE', ''))
            stream.writeframes(bytes(count*4))
    check = tasks.ADAPTERS[tasks.clips.EFFECT].outputs
    assert check(tmp_path, 48000, 2, 48000, dict(start=100, end=12100)) == ['layer.wav', 'mix.wav']
    with pytest.raises(ValueError):
        check(tmp_path, 48000, 2, 48000, dict(start=100, end=12099))
    folder = tmp_path / 'text'
    folder.mkdir()
    tasks.transcript(folder, 'Test', [], 1)
    speech = tasks.ADAPTERS['whisper-large-v3-turbo'].outputs
    assert speech(folder, 44100, 1, 44100, {}) == ['transcript.txt']
    (folder/'transcript.srt').write_text('partial')
    with pytest.raises(ValueError):
        speech(folder, 44100, 1, 44100, {})


def test_adapter_failure_does_not_publish_or_change_next_job(tmp_path, monkeypatch):
    import os
    import sys
    from types import SimpleNamespace
    from backends.ace_step import audio_tasks as tasks

    source = tmp_path/'input.wav'
    with wave.open(str(source), 'wb') as f:
        f.setparams((1, 2, 44100, 44100, 'NONE', ''))
        f.writeframes(bytes(88200))
    checkpoint = tmp_path/(DEMUCS+'.safetensors')
    checkpoint.write_bytes(b'fixture')
    params = dict(model=DEMUCS, source=str(source), directory=str(tmp_path),
                  sha256=hashlib.sha256(b'fixture').hexdigest())
    request = dict(id='example', params=params, output=str(tmp_path))
    monkeypatch.delenv('HF_HUB_OFFLINE', raising=False)
    monkeypatch.setenv('TRANSFORMERS_OFFLINE', '0')
    events = []

    def convert(*args, **kwargs):
        assert os.environ['HF_HUB_OFFLINE'] == os.environ['TRANSFORMERS_OFFLINE'] == '1'
        raise RuntimeError('simulated conversion failure')

    monkeypatch.setitem(sys.modules, 'torch', SimpleNamespace(frombuffer=convert, int16=None))
    with pytest.raises(RuntimeError, match='simulated'):
        tasks.execute(request, lambda *a, **kw: events.append(kw))
    assert set(tmp_path.iterdir()) == {source, checkpoint}
    assert 'HF_HUB_OFFLINE' not in os.environ and os.environ['TRANSFORMERS_OFFLINE'] == '0'
    with pytest.raises(ValueError, match='device'):
        tasks.execute(dict(request, params=dict(params, device='cuda')), None)


@pytest.mark.parametrize('asr', ['whisper-large-v3-turbo', 'Qwen3-ASR-1.7B'])
def test_vocal_chain(tmp_path, monkeypatch, asr):
    from dataclasses import replace
    from backends.ace_step import audio_tasks as tasks

    def write(path, value):
        with wave.open(str(path), 'wb') as stream:
            stream.setparams((1, 2, 44100, 44100, 'NONE', ''))
            stream.writeframes(bytes([value, 0])*44100)

    source = tmp_path/'input.wav'
    write(source, 9)
    followup = dict(model=asr, directory=str(tmp_path))
    params = dict(model=DEMUCS, directory=str(tmp_path), source=str(source), followup=followup)
    request = dict(params=params, output=str(tmp_path), id='result')
    calls, progress = [], []

    def run(params, directory, audio, rate, stage, emit):
        calls.append((params['model'], audio[0]))
        if params['model'] == DEMUCS:
            for i, name in enumerate(tasks.STEMS, 1):
                write(stage/(name+'.wav'), i)
        elif success:
            transcript(stage, 'fixture', [], 1)

    for model in (DEMUCS, asr):
        monkeypatch.setitem(tasks.ADAPTERS, model, replace(tasks.ADAPTERS[model],
                            run=run, checkpoints=lambda p: {}))
    monkeypatch.setattr(tasks, 'pcm_tensor', lambda raw, n, channels: raw)
    admitted = []
    monkeypatch.setattr(tasks, 'admit', admitted.append)
    for invalid in [dict(followup, model=DEMUCS), dict(followup, source=str(source)), None]:
        with pytest.raises(ValueError):
            tasks.validate_paths(dict(request, params=dict(params, followup=invalid)))
    for success in (False, True):
        calls.clear()
        admitted.clear()
        progress.clear()
        if not success:
            with pytest.raises(RuntimeError):
                tasks.run_task(request, lambda event, value: progress.append(value))
            assert set(tmp_path.iterdir()) == {source}
        else:
            results = tasks.run_task(request, lambda event, value: progress.append(value))
            assert len(results) == 5
            assert (tmp_path/'result'/'transcript.txt').read_text().strip() == 'fixture'
            assert results[-1]['metas']['model'] == asr
        assert calls == [(DEMUCS, 9), (asr, 4)]
        assert admitted == [DEMUCS, asr]
        assert progress == sorted(progress)


def test_queue_adapter_memory_floors_match_worker():
    import re
    from pathlib import Path
    from backends.ace_step.audio_tasks import ADAPTERS

    source = Path(__file__).resolve().parents[1] / 'src' / 'generation_controller.cpp'
    table = source.read_text(encoding='utf-8').split('QHash<QString,int> floors{', 1)[1].split('};', 1)[0]
    floors = {key: int(value) for key, value in re.findall(r'\{"([^"]+)",\s*(\d+)\}', table)}
    assert floors == {name: adapter.ram_gib for name, adapter in ADAPTERS.items()}
