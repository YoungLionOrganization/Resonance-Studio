import hashlib
import json
from pathlib import Path
from types import SimpleNamespace as N

import pytest
from backends.ace_step import model_download as md
from backends.ace_step.model_download import download, prepare_source, source


def hub_fixture(model, corrupt=False):
    repo,prefix=source(model)
    data={prefix+"config.json":b"{}",prefix+"model.safetensors":b"weights"}
    siblings=[N(rfilename=name,size=len(raw),lfs=N(sha256=hashlib.sha256(raw).hexdigest()))
              for name,raw in data.items()]
    api=N(model_info=lambda repo,files_metadata:N(sha="a"*40,siblings=siblings))
    def snapshot(**kwargs):
        assert kwargs["repo_id"]==repo and kwargs["revision"]=="a"*40
        assert set(kwargs["allow_patterns"])==set(data)
        for name,raw in data.items():
            path=Path(kwargs["local_dir"])/name
            path.parent.mkdir(parents=True,exist_ok=True)
            path.write_bytes(b"wrong!!" if corrupt and name.endswith("safetensors") else raw)
    return api,snapshot


@pytest.mark.parametrize("model",["acestep-v15-turbo","acestep-v15-sft"])
def test_publish_official_snapshot_and_never_overwrite(tmp_path,model):
    api,snapshot=hub_fixture(model)
    logs=[]
    target=download(tmp_path,model,api,snapshot,log=logs.append,progress_interval=0)
    assert (target/"model.safetensors").read_bytes()==b"weights"
    assert (target/".resonance-source.json").is_file()
    progress=[json.loads(line[len("PROGRESS "):]) for line in logs if line.startswith("PROGRESS ")]
    assert progress[0]["downloaded_bytes"]==0 and progress[-1]["percent"]==100.0
    assert progress[-1]["total_bytes"]==len(b"{}")+len(b"weights")
    with pytest.raises(FileExistsError):
        download(tmp_path,model,api,snapshot)


def test_transient_network_error_retries_and_recovers(tmp_path):
    api,snapshot=hub_fixture("acestep-v15-turbo")
    attempts={"count":0}
    sleeps=[]
    def flaky_snapshot(**kwargs):
        attempts["count"]+=1
        if attempts["count"]<3:
            raise ConnectionResetError("connection dropped")
        return snapshot(**kwargs)
    target=download(tmp_path,"acestep-v15-turbo",api,flaky_snapshot,
                    retries=3,sleep=sleeps.append,progress_interval=0)
    assert attempts["count"]==3 and sleeps==[2,4]
    assert (target/"model.safetensors").is_file()


def test_insufficient_disk_space_rejected(tmp_path,monkeypatch):
    api,snapshot=hub_fixture("acestep-v15-turbo")
    monkeypatch.setattr(md.shutil,"disk_usage",lambda *_:N(total=100,used=99,free=1))
    with pytest.raises(RuntimeError,match="Insufficient disk space"):
        download(tmp_path,"acestep-v15-turbo",api,snapshot,progress_interval=0)


def test_checksum_failure_not_published(tmp_path):
    api,snapshot=hub_fixture("acestep-v15-turbo",corrupt=True)
    with pytest.raises(RuntimeError,match="SHA-256 mismatch"):
        download(tmp_path,"acestep-v15-turbo",api,snapshot)
    assert not (tmp_path/"acestep-v15-turbo").exists()


def test_unknown_model_rejected():
    with pytest.raises(ValueError):
        source("../outside")


def test_prepare_source_preserves_existing_repository(tmp_path):
    seed=tmp_path/"seed"
    (seed/"acestep").mkdir(parents=True)
    (seed/"acestep"/"handler.py").write_text("pass")
    (seed/"checkpoints").mkdir()
    target=tmp_path/"user"/"ace"
    prepare_source(seed,target)
    assert (target/"acestep"/"handler.py").is_file()
    assert not (target/"checkpoints").exists()
    with pytest.raises(FileExistsError):
        prepare_source(seed,target)


def test_prepare_source_updates_bundled_revision_preserving_checkpoints(tmp_path):
    seed=tmp_path/"seed"
    (seed/"acestep").mkdir(parents=True)
    (seed/"acestep"/"handler.py").write_text("v1")
    (seed/"checkpoints").mkdir()
    (seed/".resonance-ace-revision").write_text("1"*40+"\n",encoding="utf-8")
    target=tmp_path/"user"/"ace"
    prepare_source(seed,target)
    (target/"checkpoints"/"acestep-v15-turbo").mkdir(parents=True)
    (target/"checkpoints"/"acestep-v15-turbo"/"model.safetensors").write_bytes(b"kept")

    (seed/"acestep"/"handler.py").write_text("v2")
    (seed/".resonance-ace-revision").write_text("2"*40+"\n",encoding="utf-8")
    prepare_source(seed,target)
    assert (target/"acestep"/"handler.py").read_text()=="v2"
    assert (target/".resonance-ace-revision").read_text().strip()=="2"*40
    assert (target/"checkpoints"/"acestep-v15-turbo"/"model.safetensors").read_bytes()==b"kept"

    # Custom Git checkouts must never be replaced even if a revision file exists.
    (target/".git").mkdir()
    (seed/".resonance-ace-revision").write_text("3"*40+"\n",encoding="utf-8")
    with pytest.raises(FileExistsError):
        prepare_source(seed,target)
