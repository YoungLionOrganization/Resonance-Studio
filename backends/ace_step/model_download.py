"""Explicit, resumable downloads from official model repositories.

No inference or remote code execution occurs here. A pinned Hub revision is
downloaded to a private staging directory and checked before publication.
Existing checkpoints (including incomplete ones) are never overwritten.
"""
import argparse
from contextlib import contextmanager
import errno
import hashlib
import json
import os
from pathlib import Path, PurePosixPath
import re
import shutil
import sys
import threading
import time

if __package__:
    from .speech_models import PINS as SPEECH
    from .clip_models import CLIPS
else:
    from speech_models import PINS as SPEECH
    from clip_models import CLIPS

PINS = {**SPEECH, **CLIPS}

CORE = ("vae", "Qwen3-Embedding-0.6B", "acestep-v15-turbo")
UNIFIED = frozenset((*CORE, "acestep-5Hz-lm-1.7B"))
SEPARATE = frozenset((
    "acestep-v15-turbo-shift1", "acestep-v15-turbo-shift3",
    "acestep-v15-turbo-continuous", "acestep-v15-sft", "acestep-v15-base",
    "acestep-v15-xl-turbo", "acestep-v15-xl-sft", "acestep-v15-xl-base",
    "acestep-5Hz-lm-0.6B", "acestep-5Hz-lm-4B",
))


def source(model):
    if model in PINS:
        return PINS[model]["id"], ""
    if model in UNIFIED:
        return "ACE-Step/Ace-Step1.5", model + "/"
    if model in SEPARATE:
        return "ACE-Step/" + model, ""
    raise ValueError("Unknown official model: " + model)


@contextmanager
def lock_file(path):
    # OS releases the lock on cancellation/crash. Keep the lock file itself.
    if path.is_symlink() or (path.exists() and not path.is_file()):
        raise RuntimeError("Unsafe lock file")
    with path.open("a+b") as file:
        file.seek(0, 2)
        if file.tell() == 0:
            file.write(b"0")
            file.flush()
        file.seek(0)
        if os.name == "nt":
            import msvcrt
            msvcrt.locking(file.fileno(), msvcrt.LK_NBLCK, 1)
        else:
            import fcntl
            fcntl.flock(file.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        try:
            yield
        finally:
            file.seek(0)
            if os.name == "nt":
                msvcrt.locking(file.fileno(), msvcrt.LK_UNLCK, 1)
            else:
                fcntl.flock(file.fileno(), fcntl.LOCK_UN)


def sha256(path):
    digest = hashlib.sha256()
    with path.open("rb") as file:
        for block in iter(lambda: file.read(4 * 1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def _staged_bytes(stage, entries):
    complete = 0
    missing = 0
    for entry in entries:
        path = stage / entry.rfilename
        present = 0
        try:
            if path.is_file() and not path.is_symlink():
                present = min(entry.size, path.stat().st_size)
        except OSError:
            present = 0
        complete += present
        if entry.size > present:
            missing += entry.size - present
    incomplete = 0
    if missing > 0:
        # Count active Hugging Face Hub .incomplete blobs only against remaining missing bytes
        # so completed files + stale .incomplete fragments are never double-counted.
        cache_dl = stage / ".cache" / "huggingface" / "download"
        if cache_dl.is_dir():
            try:
                for part in cache_dl.rglob("*.incomplete"):
                    if part.is_file() and not part.is_symlink():
                        incomplete += part.stat().st_size
            except OSError:
                pass
    total = sum(e.size for e in entries)
    return min(complete + min(incomplete, missing), total)


_PERMANENT_ERRNOS = frozenset(
    getattr(errno, name)
    for name in (
        "EACCES",
        "EPERM",
        "ENOSPC",
        "EROFS",
        "EEXIST",
        "EISDIR",
        "ENOTDIR",
        "ENAMETOOLONG",
        "EINVAL",
        "ENOENT",
    )
    if hasattr(errno, name)
)


def _is_transient_download_error(exc):
    if isinstance(exc, (ConnectionError, TimeoutError)):
        return True
    if isinstance(exc, (PermissionError, FileExistsError, FileNotFoundError, IsADirectoryError, NotADirectoryError)):
        return False
    if getattr(exc, "errno", None) in _PERMANENT_ERRNOS:
        return False
    return isinstance(exc, OSError)


def _emit_progress(log, model, downloaded, total, started, initial_bytes):
    elapsed = max(0.001, time.monotonic() - started)
    delta = max(0, downloaded - initial_bytes)
    speed = delta / elapsed
    remaining = max(0, total - downloaded)
    eta = round(remaining / speed, 1) if speed > 1024 else None
    percent = round(100.0 * downloaded / total, 1) if total > 0 else 100.0
    payload = {
        "event": "progress",
        "model": model,
        "downloaded_bytes": downloaded,
        "total_bytes": total,
        "percent": percent,
        "speed_mib_s": round(speed / (1024 * 1024), 2),
        "eta_seconds": eta,
    }
    log("PROGRESS " + json.dumps(payload))


def download_with_retry(snapshot_download, *, retries=3, sleep=time.sleep, log=print, **kwargs):
    last_exc = None
    for attempt in range(1, max(1, retries) + 1):
        try:
            return snapshot_download(**kwargs)
        except OSError as exc:
            if not _is_transient_download_error(exc):
                raise
            last_exc = exc
            if attempt >= retries:
                raise
            delay = min(2 ** attempt, 8)
            log(f"Transient download error (attempt {attempt}/{retries}): {exc}; retrying in {delay}s")
            sleep(delay)
    raise last_exc


def safe_staged_path(stage, name):
    path = stage / name
    # Reject symlinks in every existing component before the Hub writes.
    current = stage
    for part in PurePosixPath(name).parts:
        current = current / part
        if current.is_symlink() or getattr(current, "is_junction", lambda: False)():
            raise RuntimeError("Unsafe staged path: " + name)
    if not path.resolve().is_relative_to(stage.resolve()):
        raise RuntimeError("Unsafe staged path: " + name)
    return path


def verify_downloaded_file(path, entry):
    if not path.is_file():
        raise RuntimeError("Missing or unsafe downloaded file: " + entry.rfilename)
    if path.stat().st_size != entry.size:
        raise RuntimeError("File size mismatch: " + entry.rfilename)
    lfs = getattr(entry, "lfs", None)
    expected = (lfs.get("sha256") if isinstance(lfs, dict) else getattr(lfs, "sha256", None))
    if expected:
        if not re.fullmatch(r"[0-9a-fA-F]{64}", expected) or sha256(path) != expected.lower():
            raise RuntimeError("SHA-256 mismatch: " + entry.rfilename)
    else:
        blob = getattr(entry, "blob_id", None)
        if isinstance(blob, str) and re.fullmatch(r"[0-9a-fA-F]{40}", blob):
            digest = hashlib.sha1(usedforsecurity=False)
            digest.update(f"blob {entry.size}".encode("ascii") + bytes([0]))
            with path.open("rb") as stream:
                for block in iter(lambda: stream.read(4 * 1024 * 1024), b""):
                    digest.update(block)
            if digest.hexdigest() != blob.lower():
                raise RuntimeError("Git blob checksum mismatch: " + entry.rfilename)


def download(root, model, api, snapshot_download, log=print, *, retries=3, sleep=time.sleep, progress_interval=0.5):
    repo, prefix = source(model)
    root.mkdir(parents=True, exist_ok=True)
    target = root / model
    if target.exists() or target.is_symlink():
        raise FileExistsError(f"Checkpoint already exists; import or move it manually: {target}")
    staging = root / ".resonance-downloads"
    staging.mkdir(exist_ok=True)
    if staging.is_symlink():
        raise RuntimeError("Staging directory must not be a symlink")
    with lock_file(staging / (model + ".lock")):
        if target.exists() or target.is_symlink():
            raise FileExistsError(f"Checkpoint already exists: {target}")
        pin = PINS.get(model)
        selection = {"revision": pin["revision"]} if pin else {}
        info = api.model_info(repo, files_metadata=True, **selection)
        if pin and info.sha != pin["revision"]:
            raise RuntimeError("Unexpected adapter model revision")
        revision = info.sha
        if not isinstance(revision, str) or not re.fullmatch(r"[0-9a-fA-F]{40}", revision):
            raise RuntimeError("Hub did not provide a commit revision")
        entries = []
        seen = set()
        for entry in info.siblings or []:
            name = entry.rfilename
            if pin and name not in pin["files"]:
                continue
            if not name.startswith(prefix) or name.endswith("/"):
                continue
            path = PurePosixPath(name)
            if (path.is_absolute() or ".." in path.parts or "\\" in name or ":" in name
                    or path.as_posix() != name or any(c in name for c in "*?[]")
                    or name.casefold() in seen or any(part.startswith(".resonance-") for part in path.parts)
                    or ".cache" in path.parts):
                raise RuntimeError("Unsafe or duplicate remote path")
            seen.add(name.casefold())
            if entry.size is None or entry.size < 0:
                raise RuntimeError("Missing remote file size: " + name)
            entries.append(entry)
        if pin and {e.rfilename for e in entries} != set(pin["files"]):
            raise RuntimeError("Incomplete adapter model manifest")
        if not entries:
            raise RuntimeError("No files found for " + model)
        stage = staging / (model + "-" + revision)
        stage.mkdir(exist_ok=True)
        if stage.is_symlink():
            raise RuntimeError("Unsafe staging directory")
        total_bytes = sum(e.size for e in entries)
        needed = 0
        for entry in entries:
            path = safe_staged_path(stage, entry.rfilename)
            if path.exists():
                if not path.is_file():
                    raise RuntimeError("Unexpected staged directory: " + entry.rfilename)
                try:
                    verify_downloaded_file(path, entry)
                except RuntimeError:
                    # Only discard a corrupt unpublished file from this revision;
                    # Hub will re-download it on the next attempt.
                    path.unlink()
            if not path.exists():
                needed += entry.size
        if shutil.disk_usage(stage).free < needed:
            raise RuntimeError(f"Insufficient disk space: at least {needed} bytes required")
        log(f"{model}: {repo}@{revision}, {total_bytes} bytes")
        initial_bytes = _staged_bytes(stage, entries)
        started = time.monotonic()
        stop_event = threading.Event()
        _emit_progress(log, model, initial_bytes, total_bytes, started, initial_bytes)

        def poll():
            while not stop_event.wait(progress_interval):
                _emit_progress(log, model, _staged_bytes(stage, entries), total_bytes, started, initial_bytes)

        reporter = threading.Thread(target=poll, daemon=True) if progress_interval > 0 else None
        if reporter is not None:
            reporter.start()
        try:
            download_with_retry(
                snapshot_download,
                retries=retries,
                sleep=sleep,
                log=log,
                repo_id=repo,
                revision=revision,
                local_dir=str(stage),
                allow_patterns=[e.rfilename for e in entries],
                max_workers=2,
            )
        finally:
            stop_event.set()
            if reporter is not None:
                reporter.join(timeout=2)
        for entry in entries:
            path = safe_staged_path(stage, entry.rfilename)
            try:
                verify_downloaded_file(path, entry)
            except RuntimeError:
                if path.is_file():
                    path.unlink()
                raise
        _emit_progress(log, model, total_bytes, total_bytes, started, initial_bytes)
        if pin:
            if __package__:
                from .audio_tasks import verify
            else:
                from audio_tasks import verify
            verify(stage, pin["files"])
        folder = stage / model if prefix else stage
        # Pinned adapters may use nested weights and model_index.json. Their
        # complete, digest-verified manifest determines the required layout.
        if not pin and not (folder / "config.json").is_file():
            raise RuntimeError("Model configuration missing")
        if not pin and not any(folder.glob("*.safetensors")) and not any(folder.glob("*.bin")):
            raise RuntimeError("Model weights missing")
        # The Hub cache metadata is not part of the published checkpoint.
        shutil.rmtree(folder / ".cache", ignore_errors=True)
        if pin:
            allowed = set(pin["files"])
            for path in folder.rglob("*"):
                name = path.relative_to(folder).as_posix()
                safe_staged_path(folder, name)
                if name not in allowed and not (path.is_dir() and any(
                        f.startswith(name + "/") for f in allowed)):
                    raise RuntimeError("Unexpected adapter staging entry")
        safe_staged_path(folder, ".resonance-source.json").write_text(
            json.dumps({"repository": repo, "revision": revision,
                        "files": len(entries), "total_bytes": total_bytes}, indent=2),
            encoding="utf-8")
        if target.exists() or target.is_symlink():
            raise FileExistsError("Target appeared during download; refusing to replace it")
        folder.rename(target)
        if prefix:
            shutil.rmtree(stage, ignore_errors=True)
        log(f"Installed: {model}")
        return target


def read_ace_revision(folder):
    marker = Path(folder) / ".resonance-ace-revision"
    if not marker.is_file() or marker.is_symlink():
        return None
    try:
        return marker.read_text(encoding="utf-8").strip() or None
    except OSError:
        return None


def _remove_path(path):
    if path.is_symlink() or path.is_file():
        path.unlink()
    elif path.is_dir():
        shutil.rmtree(path)


def _write_journal(journal_path, payload):
    tmp = journal_path.with_suffix(".json.tmp")
    # Exclusive creation avoids following an unexpected symlink.
    if tmp.exists() or tmp.is_symlink():
        tmp.unlink()
    with tmp.open("x", encoding="utf-8") as stream:
        json.dump(payload, stream, indent=2)
        stream.flush()
        os.fsync(stream.fileno())
    os.replace(tmp, journal_path)


def _entry_names(values):
    if not isinstance(values, list) or any(
        not isinstance(name, str) or not name or name in (".", "..", "checkpoints")
        or "/" in name or "\\" in name or ":" in name for name in values
    ) or len(set(values)) != len(values):
        raise RuntimeError("Invalid ACE migration journal entry names")
    return set(values)


def _restore_from_backup(target, backup, new_only=()):
    # Remove only files known not to have existed in the old revision.
    # Never remove an old entry merely because it exists in the new source.
    for name in new_only:
        _remove_path(target / name)
    if backup.is_dir():
        for entry in list(backup.iterdir()):
            dest = target / entry.name
            _remove_path(dest)
            entry.rename(dest)
    # If recovery itself is interrupted, already restored entries are absent
    # from backup and will not be touched on the next recovery attempt.


def _recover_source_migration(target):
    journal_path = target.parent / ".resonance-ace-migration.json"
    stage = target.parent / ".resonance-ace-stage"
    backup = target.parent / ".resonance-ace-backup"
    if journal_path.is_symlink() or stage.is_symlink() or backup.is_symlink():
        raise RuntimeError("Unsafe ACE migration paths; manual recovery required")
    if not journal_path.is_file():
        if journal_path.exists() or stage.exists() or backup.exists():
            raise RuntimeError("Unjournaled ACE migration data; manual recovery required")
        return
    # Never discard an unreadable or foreign journal or its backup.
    record = json.loads(journal_path.read_text(encoding="utf-8"))
    if (os.path.abspath(record.get("target", "")) != str(target)
            or Path(record.get("stage", "")) != stage
            or Path(record.get("backup", "")) != backup):
        raise RuntimeError("ACE migration journal belongs to another target")
    if target.is_symlink() or not target.is_dir():
        raise RuntimeError("Unsafe ACE migration target")
    state = record.get("state")
    if state == "swapping":
        # Legacy journal did not distinguish backup/install phases. Do not
        # guess which unbacked entries were old data. Preserve all evidence.
        raise RuntimeError("Legacy ACE migration interrupted; manual recovery required")
    if state in ("backing_up", "installing"):
        old = _entry_names(record.get("old_names"))
        new = _entry_names(record.get("staged_names"))
        if backup.is_dir() and not {entry.name for entry in backup.iterdir()} <= old:
            raise RuntimeError("Unexpected ACE backup contents")
        if state == "installing":
            _restore_from_backup(target, backup, new - old)
        else:
            _restore_from_backup(target, backup)
    elif state not in ("staging", "committed"):
        raise RuntimeError("Unknown ACE migration state")
    for path in (stage, backup):
        if path.exists():
            shutil.rmtree(path)
    journal_path.unlink()


def prepare_source(seed, target):
    seed, target = Path(seed).resolve(), Path(os.path.abspath(target))
    if not (seed / "acestep").is_dir():
        raise RuntimeError("Bundled ACE source missing")
    target.parent.mkdir(parents=True, exist_ok=True)
    with lock_file(target.parent / ".resonance-ace-migration.lock"):
        return _prepare_source_locked(seed, target)


def _prepare_source_locked(seed, target):
    _recover_source_migration(target)
    seed_rev = read_ace_revision(seed)
    target_rev = read_ace_revision(target) if target.is_dir() else None
    updating = (
        target.is_dir()
        and not target.is_symlink()
        and not (target / ".git").exists()
        and seed_rev is not None
        and target_rev is not None
    )
    if target.exists() or target.is_symlink():
        if not updating:
            raise FileExistsError("Existing ACE repository will not be overwritten")
        if seed_rev == target_rev:
            print(f"Already up to date ({target_rev[:8]}): {target}", flush=True)
            return target
    if not updating:
        import tempfile
        with tempfile.TemporaryDirectory(prefix=".resonance-ace-", dir=target.parent) as tmp:
            stage = Path(tmp) / "source"
            shutil.copytree(seed, stage, ignore=shutil.ignore_patterns("__pycache__", ".git", ".venv", "checkpoints"))
            if target.exists() or target.is_symlink():
                raise FileExistsError("Target appeared during setup")
            stage.rename(target)
        print(f"Prepared: {target}", flush=True)
        return target

    # Record both sets before any move, then distinguish backup from install.
    # Checkpoints are never part of the transaction.
    stage = target.parent / ".resonance-ace-stage"
    backup = target.parent / ".resonance-ace-backup"
    journal_path = target.parent / ".resonance-ace-migration.json"
    record = {
        "state": "staging", "target": str(target),
        "stage": str(stage), "backup": str(backup),
        "from_rev": target_rev, "to_rev": seed_rev,
    }
    _write_journal(journal_path, record)
    try:
        shutil.copytree(seed, stage, ignore=shutil.ignore_patterns("__pycache__", ".git", ".venv", "checkpoints"))
        old_names = sorted(entry.name for entry in target.iterdir() if entry.name != "checkpoints")
        staged_names = sorted(entry.name for entry in stage.iterdir() if entry.name != "checkpoints")
        _entry_names(old_names)
        _entry_names(staged_names)
        backup.mkdir()
        record.update(state="backing_up", old_names=old_names, staged_names=staged_names)
        _write_journal(journal_path, record)
        for name in old_names:
            (target / name).rename(backup / name)
        record["state"] = "installing"
        _write_journal(journal_path, record)
        for name in staged_names:
            (stage / name).rename(target / name)
        record["state"] = "committed"
        _write_journal(journal_path, record)
    except Exception:
        _recover_source_migration(target)
        raise
    _recover_source_migration(target)
    print(f"Updated bundled ACE source ({target_rev[:8]} -> {seed_rev[:8]}): {target}", flush=True)
    return target


def inspect_local(model, directory, digest, authorized):
    """Check the worker's required assets without importing any model runtime."""
    if __package__:
        from .audio_tasks import ADAPTERS, verify
    else:
        from audio_tasks import ADAPTERS, verify
    if model not in ADAPTERS or not directory.is_absolute() or not directory.is_dir():
        raise ValueError("Choose a local adapter directory")
    adapter = ADAPTERS[model]
    params = dict(model=model, directory=str(directory), sha256=digest,
                  manifest_sha256=digest, authorized=authorized, pitch=0, index_percent=0)
    if model == 'RVC':
        safe_staged_path(directory, 'rvc.json')
        if (directory / 'index.npy').exists():
            params['index_percent'] = 100
    files = adapter.checkpoints(params)
    paths = [safe_staged_path(directory, name) for name in files]
    verify(directory, files)
    return dict(model=model, capability=adapter.capability, device=adapter.device,
                ram_gib=adapter.ram_gib, files=len(files), bytes=sum(p.stat().st_size for p in paths))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repo", type=Path, required=True)
    parser.add_argument("--model")
    parser.add_argument("--core", action="store_true")
    parser.add_argument("--prepare-source", type=Path)
    parser.add_argument("--verify-local", type=Path)
    parser.add_argument("--sha256", default="")
    parser.add_argument("--authorized-voice", action="store_true")
    args = parser.parse_args()
    if args.verify_local is not None:
        if not args.model or args.core or args.prepare_source:
            parser.error("Local verification requires exactly one adapter")
        try:
            report = inspect_local(args.model, args.verify_local, args.sha256, args.authorized_voice)
        except (OSError, ValueError, RuntimeError, TypeError):
            print("Local adapter verification failed", file=sys.stderr)
            return 1
        print(json.dumps(report))
        return 0
    if args.sha256 or args.authorized_voice:
        parser.error("Verification options require --verify-local")
    if sum((bool(args.model), args.core, bool(args.prepare_source))) != 1:
        parser.error("Choose exactly one of --model, --core or --prepare-source")
    if args.prepare_source:
        prepare_source(args.prepare_source, args.repo)
        return 0
    if not (args.repo / "acestep").is_dir():
        parser.error("Choose or prepare a valid ACE-Step repository first")
    # Downloads are intentionally separate from the offline inference worker.
    os.environ.pop("HF_HUB_OFFLINE", None)
    os.environ.pop("TRANSFORMERS_OFFLINE", None)
    from huggingface_hub import HfApi, snapshot_download
    root = args.repo / ("analysis-models" if args.model in PINS else "checkpoints")
    for model in CORE if args.core else (args.model,):
        if args.core and (root / model).is_dir():
            print(f"Already present (not modified): {model}", flush=True)
            continue
        download(root, model, HfApi(endpoint="https://huggingface.co"),
                 lambda **kw: snapshot_download(endpoint="https://huggingface.co", **kw),
                 log=lambda message: print(message, flush=True))
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except Exception as exc:
        print(f"Download/setup failed: {exc}", file=sys.stderr, flush=True)
        raise SystemExit(1)
