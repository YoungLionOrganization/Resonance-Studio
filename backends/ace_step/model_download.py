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


def download(root, model, api, snapshot_download, log=print):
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
        needed = sum(e.size for e in entries if not (stage / e.rfilename).is_file())
        if shutil.disk_usage(stage).free < needed:
            raise RuntimeError(f"Insufficient disk space: at least {needed} bytes required")
        log(f"{model}: {repo}@{revision}, {sum(e.size for e in entries)} bytes")
        snapshot_download(repo_id=repo, revision=revision, local_dir=str(stage),
                          allow_patterns=[e.rfilename for e in entries], max_workers=2)
        for entry in entries:
            path = stage / entry.rfilename
            if path.is_symlink() or not path.is_file() or not path.resolve().is_relative_to(stage.resolve()):
                raise RuntimeError("Missing or unsafe downloaded file: " + entry.rfilename)
            if path.stat().st_size != entry.size:
                raise RuntimeError("File size mismatch: " + entry.rfilename)
            expected = getattr(entry.lfs, "sha256", None) if entry.lfs else None
            if expected and sha256(path) != expected:
                raise RuntimeError("SHA-256 mismatch: " + entry.rfilename)
        folder = stage / model if prefix else stage
        if not (folder / "config.json").is_file():
            raise RuntimeError("Model configuration missing")
        if not any(folder.glob("*.safetensors")) and not any(folder.glob("*.bin")):
            raise RuntimeError("Model weights missing")
        # The Hub cache metadata is not part of the published checkpoint.
        shutil.rmtree(folder / ".cache", ignore_errors=True)
        (folder / ".resonance-source.json").write_text(
            json.dumps({"repository": repo, "revision": revision,
                        "files": len(entries)}, indent=2), encoding="utf-8")
        if target.exists() or target.is_symlink():
            raise FileExistsError("Target appeared during download; refusing to replace it")
        folder.rename(target)
        if prefix:
            shutil.rmtree(stage, ignore_errors=True)
        log(f"Installed: {model}")
        return target


def prepare_source(seed, target):
    seed, target = Path(seed).resolve(), Path(target)
    if not (seed / "acestep").is_dir():
        raise RuntimeError("Bundled ACE source missing")
    if target.exists() or target.is_symlink():
        raise FileExistsError("Existing ACE repository will not be overwritten")
    target.parent.mkdir(parents=True, exist_ok=True)
    # A separate directory on the same filesystem makes publication atomic.
    import tempfile
    with tempfile.TemporaryDirectory(prefix=".resonance-ace-", dir=target.parent) as tmp:
        stage = Path(tmp) / "source"
        shutil.copytree(seed, stage, ignore=shutil.ignore_patterns("__pycache__", ".git", ".venv", "checkpoints"))
        if target.exists() or target.is_symlink():
            raise FileExistsError("Target appeared during setup")
        stage.rename(target)
    print(f"Prepared: {target}", flush=True)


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
