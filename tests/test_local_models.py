"""Offline inventory tests use tiny non-model bytes and no network calls."""
import hashlib
import json
import subprocess
import sys
from pathlib import Path

import pytest

from backends.ace_step import audio_tasks, model_download


def test_local_verifier_cli(tmp_path):
    data = b'fixture'
    name = audio_tasks.DEMUCS
    (tmp_path / (name + '.safetensors')).write_bytes(data)
    command = [sys.executable, '-E', '-s', '-B', str(Path(model_download.__file__)),
               '--repo', str(tmp_path), '--model', name, '--verify-local', str(tmp_path),
               '--sha256']
    check = subprocess.run(command + [hashlib.sha256(data).hexdigest()], capture_output=True, timeout=20)
    assert check.returncode == 0
    assert json.loads(check.stdout) == dict(model=name, capability='separate', device='cpu',
                                            ram_gib=4, files=1, bytes=len(data))
    assert not (tmp_path / 'analysis-models').exists()
    failed = subprocess.run(command + ['0'*64], capture_output=True, timeout=20)
    assert failed.returncode and not failed.stdout and str(tmp_path).encode() not in failed.stderr


def test_voice_inventory_requires_permission(tmp_path):
    for name in ('voice.onnx', 'content.onnx'):
        (tmp_path / name).write_bytes(b'fixture')
    files = {name: hashlib.sha256(b'fixture').hexdigest() for name in ('voice.onnx', 'content.onnx')}
    manifest = json.dumps(files).encode()
    (tmp_path / 'rvc.json').write_bytes(manifest)
    pin = hashlib.sha256(manifest).hexdigest()
    with pytest.raises(ValueError):
        model_download.inspect_local('RVC', tmp_path, pin, False)
    assert model_download.inspect_local('RVC', tmp_path, pin, True)['files'] == 2
    with pytest.raises(ValueError):
        model_download.inspect_local('RVC', tmp_path, '0'*64, True)


@pytest.mark.parametrize('name', sorted(audio_tasks.ADAPTERS))
def test_missing_local_assets_fail(tmp_path, name):
    with pytest.raises((ValueError, OSError)):
        model_download.inspect_local(name, tmp_path, '0'*64, True)
