"""Explicit, resumable downloads from official ACE-Step repositories.

No inference or remote code execution occurs here. A pinned Hub revision is
downloaded to a private staging directory and checked before publication.
Existing checkpoints (including incomplete ones) are never overwritten.
"""
import argparse
from contextlib import contextmanager
import hashlib
import json
import os
from pathlib import Path, PurePosixPath
import re
import shutil
import sys
import threading
import time

CORE = ("vae", "Qwen3-Embedding-0.6B", "acestep-v15-turbo")
UNIFIED = frozenset((*CORE, "acestep-5Hz-lm-1.7B"))
SEPARATE = frozenset((
    "acestep-v15-turbo-shift1", "acestep-v15-turbo-shift3",
    "acestep-v15-turbo-continuous", "acestep-v15-sft", "acestep-v15-base",
    "acestep-v15-xl-turbo", "acestep-v15-xl-sft", "acestep-v15-xl-base",
    "acestep-5Hz-lm-0.6B", "acestep-5Hz-lm-4B",
))


def source(model):
    if model in UNIFIED:
        return "ACE-Step/Ace-Step1.5", model + "/"
    if model in SEPARATE:
        return "ACE-Step/" + model, ""
    raise ValueError("Unknown official model: " + model)


@contextmanager
def lock_file(path):
    # OS releases the lock on cancellation/crash. Keep the lock file itself.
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
    done = 0
    for entry in entries:
        path = stage / entry.rfilename
        try:
            if path.is_file() and not path.is_symlink():
                done += min(entry.size, path.stat().st_size)
        except OSError:
            pass
    # Also include active Hugging Face Hub .incomplete files in staging cache.
    cache_dl = stage / ".cache" / "huggingface" / "download"
    if cache_dl.is_dir():
        try:
            for part in cache_dl.rglob("*.incomplete"):
                if part.is_file() and not part.is_symlink():
                    done += part.stat().st_size
        except OSError:
            pass
    total = sum(e.size for e in entries)
    return min(done, total)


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
            last_exc = exc
            if attempt >= retries:
                raise
            delay = min(2 ** attempt, 8)
            log(f"Transient download error (attempt {attempt}/{retries}): {exc}; retrying in {delay}s")
            sleep(delay)
    raise last_exc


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
        info = api.model_info(repo, files_metadata=True)
        revision = info.sha
        if not isinstance(revision, str) or not re.fullmatch(r"[0-9a-fA-F]{40}", revision):
            raise RuntimeError("Hub did not provide a commit revision")
        entries = []
        for entry in info.siblings or []:
            name = entry.rfilename
            if not name.startswith(prefix) or name.endswith("/"):
                continue
            path = PurePosixPath(name)
            if path.is_absolute() or ".." in path.parts or "\\" in name or ":" in name:
                raise RuntimeError("Unsafe remote path")
            if entry.size is None or entry.size < 0:
                raise RuntimeError("Missing remote file size: " + name)
            entries.append(entry)
        if not entries:
            raise RuntimeError("No files found for " + model)
        stage = staging / (model + "-" + revision)
        stage.mkdir(exist_ok=True)
        if stage.is_symlink():
            raise RuntimeError("Unsafe staging directory")
        total_bytes = sum(e.size for e in entries)
        needed = sum(e.size for e in entries if not (stage / e.rfilename).is_file())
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
            path = stage / entry.rfilename
            if path.is_symlink() or not path.is_file() or not path.resolve().is_relative_to(stage.resolve()):
                raise RuntimeError("Missing or unsafe downloaded file: " + entry.rfilename)
            if path.stat().st_size != entry.size:
                raise RuntimeError("File size mismatch: " + entry.rfilename)
            expected = getattr(entry.lfs, "sha256", None) if entry.lfs else None
            if expected and sha256(path) != expected:
                raise RuntimeError("SHA-256 mismatch: " + entry.rfilename)
        _emit_progress(log, model, total_bytes, total_bytes, started, initial_bytes)
        folder = stage / model if prefix else stage
        if not (folder / "config.json").is_file():
            raise RuntimeError("Model configuration missing")
        if not any(folder.glob("*.safetensors")) and not any(folder.glob("*.bin")):
            raise RuntimeError("Model weights missing")
        # The Hub cache metadata is not part of the published checkpoint.
        shutil.rmtree(folder / ".cache", ignore_errors=True)
        (folder / ".resonance-source.json").write_text(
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


def prepare_source(seed, target):
    seed, target = Path(seed).resolve(), Path(target)
    if not (seed / "acestep").is_dir():
        raise RuntimeError("Bundled ACE source missing")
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
    target.parent.mkdir(parents=True, exist_ok=True)
    # A separate directory on the same filesystem makes publication atomic.
    import tempfile
    with tempfile.TemporaryDirectory(prefix=".resonance-ace-", dir=target.parent) as tmp:
        stage = Path(tmp) / "source"
        shutil.copytree(seed, stage, ignore=shutil.ignore_patterns("__pycache__", ".git", ".venv", "checkpoints"))
        if not updating:
            if target.exists() or target.is_symlink():
                raise FileExistsError("Target appeared during setup")
            stage.rename(target)
            print(f"Prepared: {target}", flush=True)
            return target
        # Preserve checkpoints/ across bundled ACE updates.
        user_checkpoints = target / "checkpoints"
        moved_checkpoints = False
        backup = Path(tmp) / "previous"
        if user_checkpoints.exists() or user_checkpoints.is_symlink():
            user_checkpoints.rename(stage / "checkpoints")
            moved_checkpoints = True
        try:
            target.rename(backup)
            stage.rename(target)
        except Exception:
            if not target.exists() and backup.exists():
                backup.rename(target)
            if moved_checkpoints and (stage / "checkpoints").exists() and not (target / "checkpoints").exists():
                (stage / "checkpoints").rename(target / "checkpoints")
            raise
    print(f"Updated bundled ACE source ({target_rev[:8]} -> {seed_rev[:8]}): {target}", flush=True)
    return target


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repo", type=Path, required=True)
    parser.add_argument("--model")
    parser.add_argument("--core", action="store_true")
    parser.add_argument("--prepare-source", type=Path)
    args = parser.parse_args()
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
    root = args.repo / "checkpoints"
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
