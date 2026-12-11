import errno
import hashlib
import json
import os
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


def test_prepare_source_keeps_checkpoints_stationary_and_recovers_from_interrupted_swap(tmp_path):
    seed=tmp_path/"seed"
    (seed/"acestep").mkdir(parents=True)
    (seed/"acestep"/"handler.py").write_text("v1")
    (seed/".resonance-ace-revision").write_text("1"*40+"\n",encoding="utf-8")
    target=tmp_path/"user"/"ace"
    prepare_source(seed,target)
    checkpoints=target/"checkpoints"
    (checkpoints/"acestep-v15-turbo").mkdir(parents=True)
    weights=checkpoints/"acestep-v15-turbo"/"model.safetensors"
    weights.write_bytes(b"kept")
    checkpoints_ino=os.stat(checkpoints).st_ino

    # Simulate an interrupted update mid-swap: old code moved to backup, partial new file present, checkpoints intact.
    backup=target.parent/".resonance-ace-backup"
    stage=target.parent/".resonance-ace-stage"
    backup.mkdir()
    (stage/"acestep").mkdir(parents=True)
    (stage/"acestep"/"handler.py").write_text("v_half")
    (target/"acestep").rename(backup/"acestep")
    (target/".resonance-ace-revision").rename(backup/".resonance-ace-revision")
    (target/"partial_new.txt").write_text("partial")
    (target.parent/".resonance-ace-migration.json").write_text(json.dumps({
        "state":"installing",
        "old_names":["acestep",".resonance-ace-revision"],
        "target":str(target),
        "stage":str(stage),
        "backup":str(backup),
        "from_rev":"1"*40,
        "to_rev":"2"*40,
        "staged_names":["acestep",".resonance-ace-revision","partial_new.txt"],
    }),encoding="utf-8")

    (seed/"acestep"/"handler.py").write_text("v2")
    (seed/".resonance-ace-revision").write_text("2"*40+"\n",encoding="utf-8")
    prepare_source(seed,target)
    assert os.stat(checkpoints).st_ino==checkpoints_ino
    assert weights.read_bytes()==b"kept"
    assert (target/"acestep"/"handler.py").read_text()=="v2"
    assert not (target/"partial_new.txt").exists()
    assert not (target.parent/".resonance-ace-migration.json").exists()
    assert not backup.exists() and not stage.exists()


@pytest.mark.parametrize("exc_factory",[
    lambda: PermissionError("denied"),
    lambda: OSError(errno.ENOSPC,"No space left on device"),
])
def test_permanent_filesystem_errors_are_not_retried(exc_factory):
    attempts={"count":0}
    sleeps=[]
    def failing(**kwargs):
        attempts["count"]+=1
        raise exc_factory()
    with pytest.raises(OSError):
        md.download_with_retry(failing,retries=3,sleep=sleeps.append)
    assert attempts["count"]==1 and sleeps==[]


def test_staged_bytes_does_not_double_count_completed_and_incomplete_blobs(tmp_path):
    entries=[N(rfilename="a.safetensors",size=100),N(rfilename="b.safetensors",size=50)]
    (tmp_path/"a.safetensors").write_bytes(b"x"*100)
    (tmp_path/"b.safetensors").write_bytes(b"y"*10)
    cache=tmp_path/".cache"/"huggingface"/"download"
    cache.mkdir(parents=True)
    # 200 bytes of stale/active .incomplete blobs must be capped by the 40 missing bytes.
    (cache/"stale.incomplete").write_bytes(b"z"*200)
    assert md._staged_bytes(tmp_path,entries)==150
    (tmp_path/"b.safetensors").write_bytes(b"y"*50)
    assert md._staged_bytes(tmp_path,entries)==150


@pytest.mark.parametrize("failure_at", range(1, 7))
def test_migration_interrupted_at_each_rename(tmp_path, monkeypatch, failure_at):
    seed = tmp_path / "seed"
    (seed / "acestep").mkdir(parents=True)
    (seed / "acestep" / "handler.py").write_text("old")
    (seed / ".resonance-ace-revision").write_text("1" * 40)
    (seed / "old.txt").write_text("old-only")
    target = tmp_path / "user" / "ace"
    prepare_source(seed, target)
    (target / "checkpoints").mkdir()
    (target / "checkpoints" / "weights").write_bytes(b"keep")
    inode = (target / "checkpoints").stat().st_ino
    (seed / "acestep" / "handler.py").write_text("new")
    (seed / ".resonance-ace-revision").write_text("2" * 40)
    (seed / "old.txt").unlink()
    (seed / "new.txt").write_text("new-only")
    original = Path.rename
    moves = 0

    class Interrupted(BaseException):
        pass

    def interrupted(path, dest):
        nonlocal moves
        moves += 1
        result = original(path, dest)
        if moves == failure_at:
            raise Interrupted()
        return result

    monkeypatch.setattr(Path, "rename", interrupted)
    with pytest.raises(Interrupted):
        prepare_source(seed, target)
    monkeypatch.setattr(Path, "rename", original)
    md._recover_source_migration(target)
    md._recover_source_migration(target)
    assert (target / "acestep" / "handler.py").read_text() == "old"
    assert (target / "old.txt").read_text() == "old-only"
    assert (target / ".resonance-ace-revision").read_text() == "1" * 40
    assert not (target / "new.txt").exists()
    assert (target / "checkpoints").stat().st_ino == inode
    assert (target / "checkpoints" / "weights").read_bytes() == b"keep"
    prepare_source(seed, target)
    assert (target / "new.txt").read_text() == "new-only"


def test_corrupt_migration_journal_preserves_backup(tmp_path):
    target = tmp_path / "ace"
    target.mkdir()
    backup = tmp_path / ".resonance-ace-backup"
    backup.mkdir()
    (backup / "old").write_text("keep")
    journal = tmp_path / ".resonance-ace-migration.json"
    journal.write_text("{")
    with pytest.raises(ValueError):
        md._recover_source_migration(target)
    assert journal.exists() and (backup / "old").read_text() == "keep"


def test_corrupt_stage_is_redownloaded(tmp_path):
    model = "acestep-v15-turbo"
    api, snapshot = hub_fixture(model)
    stage = tmp_path / ".resonance-downloads" / (model + "-" + "a"*40) / model
    stage.mkdir(parents=True)
    bad = stage / "model.safetensors"
    bad.write_bytes(b"wrong!!")
    def resumed(**kwargs):
        assert not bad.exists()
        return snapshot(**kwargs)
    target = download(tmp_path, model, api, resumed, progress_interval=0)
    assert (target / "model.safetensors").read_bytes() == b"weights"


def test_git_blob_verification(tmp_path):
    data = b"{}"
    path = tmp_path / "config.json"
    path.write_bytes(data)
    blob = hashlib.sha1(b"blob 2" + bytes([0]) + data).hexdigest()
    md.verify_downloaded_file(path, N(rfilename="config.json", size=2, lfs=None, blob_id=blob))
    path.write_bytes(b"[]")
    with pytest.raises(RuntimeError, match="Git blob checksum mismatch"):
        md.verify_downloaded_file(path, N(rfilename="config.json", size=2, lfs=None, blob_id=blob))


def test_staged_parent_symlink_rejected(tmp_path):
    stage = tmp_path / "stage"
    stage.mkdir()
    outside = tmp_path / "outside"
    outside.mkdir()
    try:
        (stage / "model").symlink_to(outside, target_is_directory=True)
    except OSError:
        pytest.skip("Directory symlink unavailable")
    with pytest.raises(RuntimeError, match="Unsafe staged path"):
        md.safe_staged_path(stage, "model/config.json")
