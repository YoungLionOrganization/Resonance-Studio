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


@pytest.fixture
def pending_source_update(tmp_path):
    seed = tmp_path / "seed"
    (seed / "acestep").mkdir(parents=True)
    (seed / "acestep" / "handler.py").write_text("old source")
    (seed / ".resonance-ace-revision").write_text("1" * 40)
    target = prepare_source(seed, tmp_path / "runtime" / "ace")
    (target / "checkpoints").mkdir()
    (target / "checkpoints" / "weights").write_bytes(b"keep")
    (seed / "acestep" / "handler.py").write_text("new source")
    (seed / ".resonance-ace-revision").write_text("2" * 40)
    (seed / "new.txt").write_text("new-only source")
    return seed, target


class InterruptedMigration(BaseException):
    pass


@pytest.mark.parametrize("fail_after", (False, True))
def test_rollback_rename_failure_retains_restored_files(pending_source_update, monkeypatch, fail_after):
    seed, target = pending_source_update
    backup = target.parent / ".resonance-ace-backup"
    rename = Path.rename

    def interrupt_install(path, dest):
        result = rename(path, dest)
        if dest == target / "new.txt":
            raise InterruptedMigration()
        return result

    with monkeypatch.context() as fault:
        fault.setattr(Path, "rename", interrupt_install)
        with pytest.raises(InterruptedMigration):
            prepare_source(seed, target)

    def interrupt_restore(path, dest):
        if path == backup / "acestep":
            if fail_after:
                rename(path, dest)
            raise PermissionError("synthetic restore interruption")
        return rename(path, dest)

    with monkeypatch.context() as fault:
        fault.setattr(Path, "rename", interrupt_restore)
        with pytest.raises(PermissionError, match="synthetic restore interruption"):
            md._recover_source_migration(target)

    md._recover_source_migration(target)
    md._recover_source_migration(target)
    assert (target / "acestep" / "handler.py").read_text() == "old source"
    assert (target / ".resonance-ace-revision").read_text() == "1" * 40
    assert not (target / "new.txt").exists()
    assert (target / "checkpoints" / "weights").read_bytes() == b"keep"


def test_recovery_resumes_cleanup_without_replaying_rollback(pending_source_update, monkeypatch):
    seed, target = pending_source_update
    stage = target.parent / ".resonance-ace-stage"
    rename = Path.rename
    rmtree = md.shutil.rmtree

    def interrupt_install(path, dest):
        result = rename(path, dest)
        if dest == target / "new.txt":
            raise InterruptedMigration()
        return result

    def interrupt_cleanup(path, *args, **kwargs):
        result = rmtree(path, *args, **kwargs)
        if path == stage:
            raise OSError(errno.ENOSPC, "synthetic cleanup failure")
        return result

    with monkeypatch.context() as fault:
        fault.setattr(Path, "rename", interrupt_install)
        with pytest.raises(InterruptedMigration):
            prepare_source(seed, target)
    with monkeypatch.context() as fault:
        fault.setattr(md.shutil, "rmtree", interrupt_cleanup)
        with pytest.raises(OSError, match="synthetic cleanup failure"):
            md._recover_source_migration(target)

    assert (target / "acestep" / "handler.py").read_text() == "old source"
    assert not (target / "new.txt").exists()
    (target / "new.txt").write_text("unrelated user data")
    md._recover_source_migration(target)
    assert (target / "new.txt").read_text() == "unrelated user data"


@pytest.mark.parametrize("state", ["staging", "backing_up", "installing", "committed"])
def test_failed_journal_replacement_recovers_previous_source(pending_source_update, monkeypatch, state):
    seed, target = pending_source_update
    replace = os.replace

    def interrupt_write(src, dest):
        if dest.name == ".resonance-ace-migration.json":
            if json.loads(src.read_text())["state"] == state:
                raise OSError(errno.ENOSPC, "synthetic journal failure")
        return replace(src, dest)

    with monkeypatch.context() as fault:
        fault.setattr(os, "replace", interrupt_write)
        with pytest.raises(OSError, match="synthetic journal failure"):
            prepare_source(seed, target)

    assert (target / "acestep" / "handler.py").read_text() == "old source"
    assert (target / "checkpoints" / "weights").read_bytes() == b"keep"
    assert not list(target.parent.glob(".resonance-ace-migration.json*"))
    prepare_source(seed, target)
    assert (target / "acestep" / "handler.py").read_text() == "new source"


@pytest.mark.parametrize("state", ["staging", "committed"])
def test_recovery_keeps_unexpected_backup_contents(pending_source_update, state):
    _, target = pending_source_update
    backup = target.parent / ".resonance-ace-backup"
    stage = target.parent / ".resonance-ace-stage"
    backup.mkdir()
    (backup / "unknown.txt").write_text("keep")
    journal = target.parent / ".resonance-ace-migration.json"
    journal.write_text(json.dumps({
        "state": state,
        "target": str(target),
        "stage": str(stage),
        "backup": str(backup),
        "from_rev": "1" * 40,
        "to_rev": "2" * 40,
        "old_names": [".resonance-ace-revision", "acestep"],
        "staged_names": [".resonance-ace-revision", "acestep"],
    }))

    with pytest.raises(RuntimeError, match="Unexpected ACE backup contents"):
        md._recover_source_migration(target)
    assert journal.exists()
    assert (backup / "unknown.txt").read_text() == "keep"


def test_prepare_source_preserves_dangling_git_link(pending_source_update):
    seed, target = pending_source_update
    git_marker = target / ".git"
    try:
        git_marker.symlink_to(target.parent / "unavailable-worktree-metadata")
    except OSError as error:
        pytest.skip(f"File links unavailable: {error}")

    with pytest.raises(FileExistsError, match="Existing ACE repository"):
        prepare_source(seed, target)
    assert git_marker.is_symlink()
    assert (target / "acestep" / "handler.py").read_text() == "old source"


@pytest.mark.skipif(os.name != "nt", reason="NTFS directory junctions require Windows")
def test_prepare_source_preserves_linked_windows_runtime(pending_source_update):
    import subprocess

    seed, target = pending_source_update
    junction = target.parent / "runtime-junction"
    subprocess.run(["cmd", "/d", "/c", "mklink", "/J", str(junction), str(target)], check=True)
    try:
        with pytest.raises(RuntimeError, match="Unsafe ACE migration target"):
            prepare_source(seed, junction)
        assert (target / "acestep" / "handler.py").read_text() == "old source"
    finally:
        if junction.is_dir():
            junction.rmdir()


def test_recovery_rejects_non_directory_transaction_workspace(pending_source_update):
    _, target = pending_source_update
    backup = target.parent / ".resonance-ace-backup"
    stage = target.parent / ".resonance-ace-stage"
    stage.write_text("unknown data")
    journal = target.parent / ".resonance-ace-migration.json"
    journal.write_text(json.dumps({
        "state": "staging",
        "target": str(target),
        "stage": str(stage),
        "backup": str(backup),
    }))

    with pytest.raises(RuntimeError, match="Unsafe ACE migration paths"):
        md._recover_source_migration(target)
    assert journal.exists()
    assert stage.read_text() == "unknown data"
