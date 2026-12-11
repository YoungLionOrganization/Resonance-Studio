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
import platform
import subprocess
import sys
import sysconfig
import tempfile

MODULES = ("torch", "torchaudio", "transformers", "safetensors", "huggingface_hub",
           "soundfile", "numpy", "accelerate", "diffusers", "scipy",
           "einops", "einx", "loguru", "numba", "yaml",
           "vector_quantize_pytorch", "xxhash", "psutil", "tqdm")
OPTIONAL_MODULES = ("torchcodec",)


def _probe_accelerators(torch_module):
    caps = {"cpu": True, "cuda": False, "rocm": False, "mps": False, "xpu": False}
    if torch_module is None:
        return caps
    version = getattr(torch_module, "version", None)
    hip_ver = getattr(version, "hip", None)
    try:
        cuda_avail = bool(torch_module.cuda.is_available())
    except Exception:
        cuda_avail = False
    caps["rocm"] = cuda_avail and bool(hip_ver)
    caps["cuda"] = cuda_avail and not bool(hip_ver)
    try:
        mps_backend = getattr(getattr(torch_module, "backends", None), "mps", None)
        caps["mps"] = bool(mps_backend is not None and mps_backend.is_available())
    except Exception:
        pass
    try:
        xpu = getattr(torch_module, "xpu", None)
        caps["xpu"] = bool(xpu is not None and xpu.is_available())
    except Exception:
        pass
    return caps


def probe(source, variant, importer=importlib.import_module):
    abi_ok = (
        sys.implementation.name == "cpython"
        and sys.version_info >= (3, 10)
        and not sysconfig.get_config_var("Py_GIL_DISABLED")
    )
    report = {
        "python": sys.version.split()[0],
        "executable": sys.executable,
        "platform": sys.platform,
        "arch": platform.machine(),
        "abi_compatible": abi_ok,
        "accelerators": _probe_accelerators(None),
        "versions": {},
        "distributions": {},
        "problems": [],
        "warnings": [],
        "cuda": False,
    }
    if not abi_ok:
        report["problems"].append("Standard CPython 3.10+ with GIL enabled is required")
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
                distribution = {"yaml":"pyyaml"}.get(name, name.replace("_", "-"))
                if not name.startswith("acestep."):
                    try:
                        report["distributions"][distribution] = importlib.metadata.version(distribution)
                    except importlib.metadata.PackageNotFoundError:
                        pass
                if name == "torch":
                    acc = _probe_accelerators(module)
                    report["accelerators"] = acc
                    report["cuda"] = acc["cuda"]
                if name.startswith("acestep.") and not Path(module.__file__).resolve().is_relative_to(source):
                    raise RuntimeError("ACE import resolved outside selected source")
            except Exception as exc:
                report["versions"].pop(name, None)
                report["distributions"].pop({"yaml":"pyyaml"}.get(name, name.replace("_", "-")), None)
                report["problems"].append(f"{name}: {type(exc).__name__}: {exc}")
        for name in OPTIONAL_MODULES:
            try:
                module = importer(name)
                report["versions"][name] = str(getattr(module, "__version__", "available"))
                try:
                    report["distributions"][name.replace("_", "-")] = importlib.metadata.version(name.replace("_", "-"))
                except importlib.metadata.PackageNotFoundError:
                    pass
            except Exception as exc:
                report["warnings"].append(f"{name} (optional, soundfile fallback active): {type(exc).__name__}: {exc}")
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


def dependency_plan(report, requirements, variant):
    """Keep working inherited packages; use tested pins for missing ones.

    Pin healthy inherited distributions as constraints to avoid replacement.
    A resolver conflict is a failure, not authorization to downgrade.
    """
    existing = report.get("distributions", {})
    torch = existing.get("torch", "")
    audio = existing.get("torchaudio", "")
    reuse_torch = bool(torch and audio and torch.split("+")[0] == audio.split("+")[0]
                       and (variant != "cu128" or report.get("cuda")))
    wanted, preserved = [], []
    for line in requirements.splitlines():
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        name, separator, version = line.partition("==")
        if not separator or not name or not version:
            raise ValueError("Expected exact top-level requirement pins")
        if name in existing and (name not in ("torch", "torchaudio") or reuse_torch):
            preserved.append(f"{name}=={existing[name]}")
        else:
            wanted.append(line)
    return reuse_torch, wanted, preserved


def environment_python(target):
    return target / ("Scripts/python.exe" if os.name == "nt" else "bin/python")


def probe_environment(python, source, variant, report_path):
    check = subprocess.run([str(python), "-E", "-s", "-B", str(Path(__file__).with_name("runtime_setup.py").resolve()),
                            "--ace-source", str(source), "--variant", variant,
                            "--report", str(report_path)], capture_output=True, timeout=90)
    if not report_path.is_file():
        raise RuntimeError("Cannot determine which inherited dependencies are safe to reuse: "
                           + check.stderr.decode("utf-8", "replace").strip())
    return json.loads(report_path.read_text(encoding="utf-8"))


def planned_environment(source, variant):
    # Nested venvs inherit from CPython's base site, not the parent venv's site.
    # Probe precisely what the new private environment can see, without pip or downloads.
    with tempfile.TemporaryDirectory(prefix="resonance-runtime-plan-") as temporary:
        root = Path(temporary)
        target = root / "environment"
        subprocess.run([sys.executable, "-E", "-s", "-m", "venv", "--without-pip",
                        "--system-site-packages", str(target)], check=True, capture_output=True, timeout=30)
        return probe_environment(environment_python(target), source, variant, root / "probe.json")


def torch_install(variant):
    if variant not in ("cpu", "cu128") or sys.platform == "darwin":
        return None, []
    suffix = "+cu128" if variant == "cu128" else ""
    return f"https://download.pytorch.org/whl/{variant}", [f"torch==2.10.0{suffix}", f"torchaudio==2.10.0{suffix}"]


def install(target, source, variant, requirements):
    target = Path(target).absolute()
    if target.exists() or target.is_symlink():
        raise FileExistsError("Choose a new environment directory; existing runtime is not modified")
    target.parent.mkdir(parents=True, exist_ok=True)
    # A private venv may reuse compatible packages from the base interpreter.
    # pip writes only inside the new environment; a venv cannot be relocated.
    run_checked([sys.executable, "-E", "-s", "-m", "venv", "--system-site-packages", target])
    python = environment_python(target)
    env = {k: v for k, v in os.environ.items() if not k.startswith("PIP_")
           and k not in ("PYTHONHOME", "PYTHONPATH")}
    env["PIP_CONFIG_FILE"] = os.devnull
    env["PYTHONNOUSERSITE"] = "1"
    def pip(*args):
        run_checked([python, "-E", "-s", "-m", "pip", *args], env=env)
    # Prefer installed compatible packages. Only if the inherited environment
    # fails the probe, resolve a known top-level version set in the private venv.
    report = probe_environment(python, source, variant, target / "resonance-probe.json")
    if not report["problems"]:
        return
    reuse_torch, wanted, preserved = dependency_plan(report, requirements.read_text(encoding="utf-8"), variant)
    print("Reuse:", ", ".join(preserved), flush=True)
    print("Install:", ", ".join(wanted), flush=True)
    constraints = target / "resonance-preserve.txt"
    constraints.write_text("\n".join(preserved) + "\n", encoding="utf-8")
    index, wheels = torch_install(variant)
    if not reuse_torch and index:
        pip("install", "--only-binary=:all:", "--index-url", index, *wheels)
        wanted = [line for line in wanted if not line.startswith(("torch==", "torchaudio=="))]
    if wanted:
        missing = target / "resonance-missing.txt"
        missing.write_text("\n".join(wanted) + "\n", encoding="utf-8")
        pip("install", "--only-binary=:all:", "--index-url", "https://pypi.org/simple",
            "-c", str(constraints), "-r", str(missing))
    run_checked([python, "-E", "-s", Path(__file__).with_name("runtime_setup.py").resolve(), "--ace-source", source,
                 "--variant", variant], env=env)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--ace-source", required=True, type=Path)
    parser.add_argument("--variant", choices=("existing", "cpu", "cu128"), default="existing")
    parser.add_argument("--install", type=Path)
    parser.add_argument("--plan", action="store_true", help="Output a dry-run dependency reuse/install plan")
    parser.add_argument("--requirements", type=Path)
    parser.add_argument("--report", type=Path)
    args = parser.parse_args()
    if args.plan and args.install:
        parser.error("Choose either --plan or --install")
    if args.install:
        if args.variant == "existing" or not args.requirements or not args.requirements.is_file():
            parser.error("Installation requires a CPU/CUDA variant and a requirements file")
        if args.variant == "cu128" and sys.platform == "darwin":
            parser.error("CUDA installation is unsupported on macOS")
        if sys.version_info < (3, 10):
            parser.error("Python 3.10+ required")
        install(args.install, args.ace_source.resolve(), args.variant, args.requirements.resolve())
        return 0
    if args.plan and (not args.requirements or not args.requirements.is_file()):
        parser.error("--plan requires a valid --requirements file")
    os.environ["HF_HUB_OFFLINE"] = "1"
    os.environ["TRANSFORMERS_OFFLINE"] = "1"
    with redirect_stdout(sys.stderr):
        report = probe(args.ace_source, args.variant)
    if args.plan:
        inherited = planned_environment(args.ace_source, args.variant) if report["problems"] and args.variant != "existing" else report
        reuse_torch, wanted, preserved = dependency_plan(
            inherited, args.requirements.read_text(encoding="utf-8"), args.variant
        )
        indexes = {"dependencies": "https://pypi.org/simple"}
        index, wheels = torch_install(args.variant)
        if not reuse_torch and index:
            indexes["torch"] = index
            wanted = wheels + [p for p in wanted if not p.startswith(("torch==", "torchaudio=="))]
        if not report["problems"]:
            wanted = []
        plan_payload = {
            "variant": args.variant,
            "ready": not report["problems"],
            "reuse_torch": reuse_torch,
            "preserved": preserved,
            "wanted": wanted,
            "requires_network": bool(wanted),
            "indexes": indexes,
            "probe": report,
        }
        if args.report:
            args.report.write_text(json.dumps(plan_payload, ensure_ascii=False), encoding="utf-8")
        print(json.dumps(plan_payload, ensure_ascii=False, indent=2), flush=True)
        return 0
    if args.report:
        args.report.write_text(json.dumps(report, ensure_ascii=False), encoding="utf-8")
    print(json.dumps(report, ensure_ascii=False, indent=2), flush=True)
    return 0 if not report["problems"] else 1


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except Exception as exc:
        print(f"Runtime setup failed: {exc}", file=sys.stderr, flush=True)
        raise SystemExit(1)
