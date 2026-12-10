"""Verify a prepared native Python runtime and worker transport without loading models."""
import argparse
import importlib
import json
import os
from pathlib import Path
import subprocess
import sys


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--ace-source", type=Path, required=True)
    parser.add_argument("--worker", type=Path, required=True)
    parser.add_argument("--expected-prefix", type=Path, required=True)
    args = parser.parse_args()
    if sys.version_info < (3, 10):
        raise RuntimeError("Python 3.10 or newer required")
    prefix = args.expected_prefix.resolve()
    if not Path(sys.executable).resolve().is_relative_to(prefix) or Path(sys.prefix).resolve() != prefix:
        raise RuntimeError(f"Interpreter is not self-contained in {prefix}: {sys.executable}, {sys.prefix}")
    if not sys.flags.no_user_site:
        raise RuntimeError("Run with -s to disable user-site packages")
    source = args.ace_source.resolve()
    if not (source / "acestep").is_dir():
        raise RuntimeError("ACE source missing")
    sys.path.insert(0, str(source))
    os.environ["HF_HUB_OFFLINE"] = "1"
    os.environ["TRANSFORMERS_OFFLINE"] = "1"
    versions = {}
    for name in ("torch", "safetensors", "transformers", "huggingface_hub", "soundfile", "numpy"):
        module = importlib.import_module(name)
        if not Path(module.__file__).resolve().is_relative_to(prefix):
            raise RuntimeError(f"Dependency outside runtime prefix: {name}")
        versions[name] = getattr(module, "__version__", "unknown")
    for name in ("acestep.handler", "acestep.inference", "acestep.llm_inference"):
        module = importlib.import_module(name)
        if not Path(module.__file__).resolve().is_relative_to(source):
            raise RuntimeError(f"ACE dependency outside pinned source: {name}")
    worker = subprocess.run([sys.executable, "-E", "-s", "-u", str(args.worker.resolve())],
                            cwd=source, input=b'{"op":"shutdown"}\n',
                            capture_output=True, timeout=30, check=True)
    events = [json.loads(line) for line in worker.stdout.splitlines()]
    if not events or events[0] != {"event": "ready", "protocol_version": 1}:
        raise RuntimeError("Worker protocol mismatch")
    print(json.dumps({"python": sys.version, "dependencies": versions, "protocol_version": 1}))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
