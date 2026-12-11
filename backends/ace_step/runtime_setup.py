"""Inspect an existing Python runtime or provision a private environment.

Never modifies the selected interpreter, system site-packages or another
virtual environment. No network activity in probe mode. Installation requires
an explicitly chosen accelerator and a new writable environment directory.
"""
import argparse
from contextlib import redirect_stdout
import importlib
import importlib.metadata
import json
import os
from pathlib import Path
import subprocess
import sys

MODULES = ("torch", "torchaudio", "transformers", "safetensors", "huggingface_hub",
           "soundfile", "numpy", "accelerate", "diffusers", "scipy",
           "einops", "einx", "loguru", "numba", "yaml", "sentencepiece",
           "vector_quantize_pytorch", "xxhash", "torchcodec", "psutil", "tqdm")


def probe(source, variant, importer=importlib.import_module):
    report = {"python": sys.version.split()[0], "executable": sys.executable,
              "versions": {}, "problems": [], "cuda": False}
    if sys.version_info < (3, 10):
        report["problems"].append("Python 3.10+ required")
        return report
    source = Path(source).resolve()
    if not (source / "acestep").is_dir():
        report["problems"].append("ACE source not found")
        return report
    sys.path.insert(0, str(source))
    try:
        for name in MODULES + ("acestep.handler", "acestep.inference", "acestep.llm_inference"):
            try:
                module = importer(name)
                report["versions"][name] = str(getattr(module, "__version__", "available"))
                if name == "torch":
                    report["cuda"] = bool(module.cuda.is_available() and not getattr(module.version, "hip", None))
                if name.startswith("acestep.") and not Path(module.__file__).resolve().is_relative_to(source):
                    raise RuntimeError("ACE import resolved outside selected source")
            except Exception as exc:
                report["problems"].append(f"{name}: {type(exc).__name__}: {exc}")
        if variant == "cu128" and not report["cuda"]:
            report["problems"].append("NVIDIA CUDA is unavailable in this interpreter")
        torch = report["versions"].get("torch", "").split("+")[0]
        audio = report["versions"].get("torchaudio", "").split("+")[0]
        if torch and audio and torch != audio:
            report["problems"].append("PyTorch and TorchAudio versions differ")
    finally:
        sys.path.remove(str(source))
    return report


def run_checked(command, **kwargs):
    print(">", subprocess.list2cmdline([str(p) for p in command]), flush=True)
    return subprocess.run([str(p) for p in command], check=True, **kwargs)


def install(target, source, variant, requirements):
    target = Path(target).absolute()
    if target.exists() or target.is_symlink():
        raise FileExistsError("Choose a new environment directory; existing runtime is not modified")
    target.parent.mkdir(parents=True, exist_ok=True)
    # A private venv may reuse compatible packages from the base interpreter.
    # pip writes only inside the new environment; a venv cannot be relocated.
    run_checked([sys.executable, "-E", "-s", "-m", "venv", "--system-site-packages", target])
    python = target / ("Scripts/python.exe" if os.name == "nt" else "bin/python")
    env = {k: v for k, v in os.environ.items() if not k.startswith("PIP_")
           and k not in ("PYTHONHOME", "PYTHONPATH")}
    env["PIP_CONFIG_FILE"] = os.devnull
    env["PYTHONNOUSERSITE"] = "1"
    def pip(*args):
        run_checked([python, "-E", "-s", "-m", "pip", *args], env=env)
    # Prefer installed compatible packages. Only if the inherited environment
    # fails the probe, resolve a known top-level version set in the private venv.
    check = subprocess.run([str(python), "-E", "-s", str(Path(__file__).resolve()),
                            "--ace-source", str(source), "--variant", variant],
                           env=env, check=False)
    if check.returncode == 0:
        return
    if variant == "cu128":
        pip("install", "--only-binary=:all:", "--index-url",
            "https://download.pytorch.org/whl/cu128", "torch==2.10.0+cu128", "torchaudio==2.10.0+cu128")
    elif variant == "cpu" and sys.platform != "darwin":
        pip("install", "--only-binary=:all:", "--index-url",
            "https://download.pytorch.org/whl/cpu", "torch==2.10.0", "torchaudio==2.10.0")
    pip("install", "--only-binary=:all:", "--index-url", "https://pypi.org/simple",
        "-r", str(requirements))
    run_checked([python, "-E", "-s", Path(__file__).resolve(), "--ace-source", source,
                 "--variant", variant], env=env)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--ace-source", required=True, type=Path)
    parser.add_argument("--variant", choices=("existing", "cpu", "cu128"), default="existing")
    parser.add_argument("--install", type=Path)
    parser.add_argument("--requirements", type=Path)
    args = parser.parse_args()
    if args.install:
        if args.variant == "existing" or not args.requirements or not args.requirements.is_file():
            parser.error("Installation requires a CPU/CUDA variant and a requirements file")
        if args.variant == "cu128" and sys.platform == "darwin":
            parser.error("CUDA installation is unsupported on macOS")
        if sys.version_info < (3, 10):
            parser.error("Python 3.10+ required")
        install(args.install, args.ace_source.resolve(), args.variant, args.requirements.resolve())
        return 0
    os.environ["HF_HUB_OFFLINE"] = "1"
    os.environ["TRANSFORMERS_OFFLINE"] = "1"
    with redirect_stdout(sys.stderr):
        report = probe(args.ace_source, args.variant)
    print(json.dumps(report, ensure_ascii=False, indent=2), flush=True)
    return 0 if not report["problems"] else 1


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except Exception as exc:
        print(f"Runtime setup failed: {exc}", file=sys.stderr, flush=True)
        raise SystemExit(1)
