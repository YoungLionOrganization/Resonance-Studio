import hashlib

import pytest


@pytest.mark.parametrize("model", ["stable-audio-open-1.0", "Qwen3-TTS-12Hz-1.7B-CustomVoice", "VoxCPM2"])
def test_pinned_clip_install(tmp_path, monkeypatch, model):
    from pathlib import Path
    from types import SimpleNamespace
    from backends.ace_step import model_download as manager
    from backends.ace_step.clip_models import CLIPS

    pin = CLIPS[model]
    assert manager.source(model) == (pin["id"], "")
    files = {name: name.encode() for name in pin["files"]}
    digests = {name: hashlib.sha256(data).hexdigest() for name, data in files.items()}
    monkeypatch.setitem(manager.PINS, model, dict(pin, files=digests))

    def metadata(repo, **kwargs):
        assert repo == pin["id"] and kwargs["revision"] == pin["revision"]
        return SimpleNamespace(sha=pin["revision"], siblings=[
            SimpleNamespace(rfilename=k, size=len(v), lfs={"sha256": digests[k]})
            for k, v in files.items()] + [SimpleNamespace(rfilename="extra.py")])

    def fetch(**kwargs):
        assert set(kwargs["allow_patterns"]) == set(files)
        for name, data in files.items():
            dest = Path(kwargs["local_dir"]) / name
            dest.parent.mkdir(parents=True, exist_ok=True)
            dest.write_bytes(data)

    def unexpected(**kwargs):
        fetch(**kwargs)
        (Path(kwargs["local_dir"]) / "extra.py").write_bytes(b"fixture")

    with pytest.raises(RuntimeError, match="Unexpected adapter staging entry"):
        manager.download(tmp_path / "stale", model, SimpleNamespace(model_info=metadata), unexpected)
    assert not (tmp_path / "stale" / model).exists()
    target = manager.download(tmp_path, model, SimpleNamespace(model_info=metadata), fetch)
    assert all((target / k).read_bytes() == v for k, v in files.items())
    assert not (target / "extra.py").exists()
