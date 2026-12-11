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
import re
import subprocess
import sys
import sysconfig

MODULES = ("torch", "torchaudio", "transformers", "safetensors", "huggingface_hub",
           "soundfile", "numpy", "accelerate", "diffusers", "scipy",
           "einops", "einx", "loguru", "numba", "yaml",
           "vector_quantize_pytorch", "xxhash", "psutil", "tqdm", "packaging", "google.protobuf")
OPTIONAL_MODULES = ("torchcodec", "sentencepiece")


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


def source_python_requirement(source, version=None):
    """Inspect the selected ACE project's declared Python range without imports.

    ACE currently uses simple comma-separated numeric bounds. For unfamiliar
    specifiers, defer to the packaging library when available, otherwise fail
    closed rather than install packages into an unqualified interpreter.
    """
    config = Path(source) / "pyproject.toml"
    if not config.is_file():
        return "", True
    project = re.search(r"(?ms)^\[project\][ \t]*\r?$(.*?)(?=^\[|\Z)",
                        config.read_text(encoding="utf-8"))
    match = re.search(r'''(?m)^[ \t]*requires-python[ \t]*=[ \t]*["']([^"']+)["']''',
                      project.group(1) if project else "")
    if not match:
        return "", True
    requirement = match.group(1).strip()
    version = tuple(version or sys.version_info[:3])
    for bound in requirement.split(","):
        part = re.fullmatch(r"(>=|<=|==|!=|>|<)\s*([0-9]+(?:\.[0-9]+){1,2})", bound.strip())
        if not part:
            try:
                from packaging.specifiers import SpecifierSet
                return requirement, SpecifierSet(requirement).contains(".".join(map(str,version)))
            except (ImportError, ValueError):
                return requirement, False
        op, raw = part.groups()
        rhs = tuple(map(int, raw.split(".")))
        lhs = version
        width = max(len(lhs),len(rhs))
        lhs += (0,)*(width-len(lhs))
        rhs += (0,)*(width-len(rhs))
        if not {"<":lhs<rhs,"<=":lhs<=rhs,">":lhs>rhs,">=":lhs>=rhs,
                "==":lhs==rhs,"!=":lhs!=rhs}[op]:
            return requirement, False
    return requirement, True


def probe(source, variant, importer=importlib.import_module):
    abi_ok = (
        sys.implementation.name == "cpython"
        and sys.version_info >= (3, 10)
        and not sysconfig.get_config_var("Py_GIL_DISABLED")
        and getattr(sys, "_is_gil_enabled", lambda: True)() is not False
    )
    report = {
        "python": sys.version.split()[0],
        "executable": sys.executable,
        "platform": sys.platform,
        "arch": platform.machine(),
        "abi_compatible": abi_ok,
        "free_threaded": bool(sysconfig.get_config_var("Py_GIL_DISABLED")),
        "source_python_requirement": "",
        "source_python_compatible": False,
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
    requirement, compatible = source_python_requirement(source)
    report["source_python_requirement"] = requirement
    report["source_python_compatible"] = compatible
    if not compatible:
        report["problems"].append("ACE source requires Python " + requirement +
                                  "; select a compatible existing interpreter")
        return report
    sys.path.insert(0, str(source))
    try:
        for name in MODULES + ("acestep.handler", "acestep.inference", "acestep.llm_inference"):
            try:
                module = importer(name)
                report["versions"][name] = str(getattr(module, "__version__", "available"))
                distribution = {"yaml":"pyyaml", "google.protobuf":"protobuf"}.get(name, name.replace("_", "-"))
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
                report["distributions"].pop({"yaml":"pyyaml", "google.protobuf":"protobuf"}.get(name, name.replace("_", "-")), None)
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
                report["warnings"].append(f"{name} (optional): {type(exc).__name__}: {exc}")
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
        if name in OPTIONAL_MODULES and name not in existing:
            continue  # Optional imports are not a mandatory download.
        if name in existing and (name not in ("torch", "torchaudio") or reuse_torch):
            preserved.append(f"{name}=={existing[name]}")
        else:
            wanted.append(line)
    return reuse_torch, wanted, preserved


def local_site_packages(prefix, paths, active_paths):
    """Only reuse existing, active package roots within the selected prefix."""
    prefix = Path(prefix).resolve()
    active = {Path(p).resolve() for p in active_paths if p}
    result = []
    for path in paths:
        root = Path(path).resolve()
        if root.is_dir() and root.is_relative_to(prefix) and root in active and root not in result:
            text = str(root)
            if "\n" in text or "\r" in text or text.startswith(("import ", "import\t")):
                raise ValueError("Unsafe package root")
            result.append(root)
    return result


def create_managed_environment(target, env):
    # Preserve the original venv's packages as an explicit read-only import
    # overlay. A venv created from a venv otherwise inherits only the base
    # interpreter's system site-packages, not the selected environment.
    roots = local_site_packages(sys.prefix,
                                [sysconfig.get_path("purelib"), sysconfig.get_path("platlib")],
                                sys.path) if sys.prefix != sys.base_prefix else []
    run_checked([sys.executable, "-E", "-s", "-B", "-m", "venv",
                 "--system-site-packages", target], env=env)
    python = target / ("Scripts/python.exe" if os.name == "nt" else "bin/python")
    code = ("import json,sys,sysconfig,platform,pip;"
            "print(json.dumps(dict(prefix=sys.prefix,base=sys.base_prefix,"
            "version=list(sys.version_info[:3]),arch=platform.machine(),"
            "site=sysconfig.get_path('purelib'),pip=pip.__file__)))")
    result = subprocess.run([str(python), "-E", "-s", "-B", "-c", code],
                            env=env, capture_output=True, text=True, check=True, timeout=30)
    info = json.loads(result.stdout)
    require_local = (Path(info["prefix"]).resolve() == target.resolve()
                     and Path(info["base"]).resolve() == Path(sys.base_prefix).resolve()
                     and tuple(info["version"]) == tuple(sys.version_info[:3])
                     and info["arch"] == platform.machine()
                     and Path(info["site"]).resolve().is_relative_to(target.resolve())
                     and Path(info["pip"]).resolve().is_relative_to(target.resolve()))
    if not require_local:
        raise RuntimeError("Managed environment interpreter or pip isolation check failed")
    site = Path(info["site"])
    # Data-only .pth entries; never execute the external environment's .pth
    # files. This is a reference, not a copy or a filesystem security sandbox.
    if roots:
        (site / "resonance-external-packages.pth").write_text(
            "\n".join(str(p) for p in roots) + "\n", encoding="utf-8")
    print("External package roots (referenced, not copied):", ", ".join(map(str, roots)), flush=True)
    return python


def install(target, source, variant, requirements):
    target = Path(target).absolute()
    if target.exists() or target.is_symlink():
        raise FileExistsError("Choose a new environment directory; existing runtime is not modified")
    target.parent.mkdir(parents=True, exist_ok=True)
    env = {k: v for k, v in os.environ.items() if not k.startswith("PIP_")
           and k not in ("PYTHONHOME", "PYTHONPATH")}
    env["PIP_CONFIG_FILE"] = os.devnull
    env["PYTHONNOUSERSITE"] = "1"
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    python = create_managed_environment(target, env)
    def pip(*args):
        run_checked([python, "-E", "-s", "-B", "-m", "pip", *args], env=env)
    # Prefer installed compatible packages. Only if the inherited environment
    # fails the probe, resolve a known top-level version set in the private venv.
    report_path = target / "resonance-probe.json"
    check = subprocess.run([str(python), "-E", "-s", "-B", str(Path(__file__).with_name("runtime_setup.py").resolve()),
                            "--ace-source", str(source), "--variant", variant,
                            "--report", str(report_path)], env=env, check=False, timeout=90)
    if not report_path.is_file():
        raise RuntimeError("Cannot determine which inherited dependencies are safe to reuse")
    report = json.loads(report_path.read_text(encoding="utf-8"))
    if check.returncode == 0:
        return
    reuse_torch, wanted, preserved = dependency_plan(report, requirements.read_text(encoding="utf-8"), variant)
    print("Reuse:", ", ".join(preserved), flush=True)
    print("Install:", ", ".join(wanted), flush=True)
    constraints = target / "resonance-preserve.txt"
    constraints.write_text("\n".join(preserved) + "\n", encoding="utf-8")
    if not reuse_torch and variant == "cu128":
        pip("install", "--only-binary=:all:", "--index-url",
            "https://download.pytorch.org/whl/cu128", "torch==2.10.0+cu128", "torchaudio==2.10.0+cu128")
    elif not reuse_torch and variant == "cpu" and sys.platform != "darwin":
        pip("install", "--only-binary=:all:", "--index-url",
            "https://download.pytorch.org/whl/cpu", "torch==2.10.0", "torchaudio==2.10.0")
    if not reuse_torch and sys.platform != "darwin":
        wanted = [line for line in wanted if not line.startswith(("torch==", "torchaudio=="))]
    if wanted:
        missing = target / "resonance-missing.txt"
        missing.write_text("\n".join(wanted) + "\n", encoding="utf-8")
        pip("install", "--only-binary=:all:", "--index-url", "https://pypi.org/simple",
            "-c", str(constraints), "-r", str(missing))
    run_checked([python, "-E", "-s", "-B", Path(__file__).with_name("runtime_setup.py").resolve(), "--ace-source", source,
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
        if (sys.implementation.name != "cpython" or sys.version_info < (3, 10)
                or sysconfig.get_config_var("Py_GIL_DISABLED")):
            parser.error("Standard CPython 3.10+ required")
        requirement, compatible = source_python_requirement(args.ace_source)
        if not compatible:
            parser.error("Selected ACE source requires Python " + requirement)
        install(args.install, args.ace_source.resolve(), args.variant, args.requirements.resolve())
        return 0
    if args.plan and (not args.requirements or not args.requirements.is_file()):
        parser.error("--plan requires a valid --requirements file")
    os.environ["HF_HUB_OFFLINE"] = "1"
    os.environ["TRANSFORMERS_OFFLINE"] = "1"
    with redirect_stdout(sys.stderr):
        report = probe(args.ace_source, args.variant)
    if args.plan:
        reuse_torch, wanted, preserved = dependency_plan(
            report, args.requirements.read_text(encoding="utf-8"), args.variant
        )
        plan_payload = {
            "variant": args.variant,
            "ready": not report["problems"],
            "reuse_torch": reuse_torch,
            "preserved": preserved,
            "wanted": wanted,
            "requires_network": bool(report["problems"]) and (bool(wanted) or (not reuse_torch and args.variant in ("cpu", "cu128"))),
            "download_size_bytes": None,  # resolver/network metadata not queried by offline probe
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
