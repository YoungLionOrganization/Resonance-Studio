"""Compile first-party Python modules for native installation, not Python itself.

Uses Cython's Limited API and a standard CPython build toolchain. The
result is an ABI3 candidate, not a promise of compatibility with untested
interpreters. Never include source, generated C or build dependencies.
"""
import argparse
import importlib.machinery
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]
MINIMUM = (3, 10)
CYTHON_VERSION = "3.2.4"
ENTRYPOINTS = ("local_worker", "runtime_setup", "model_download")


def launcher(module, root_expression, catch=False):
    # These small entrypoints contain no inference or setup implementation.
    tail = """try:
    raise SystemExit(main())
except Exception as exc:
    print(f"Backend failed: {exc}", file=sys.stderr)
    raise SystemExit(1)
""" if catch else "raise SystemExit(main())\n"
    return f'''"""Generated native module launcher. No source fallback."""
import importlib.util
from importlib.machinery import ExtensionFileLoader
from pathlib import Path
import sys
import sysconfig

if sys.implementation.name != "cpython" or sys.version_info < {MINIMUM!r} or sysconfig.get_config_var("Py_GIL_DISABLED") or getattr(sys, "_is_gil_enabled", lambda: True)() is False:
    raise SystemExit("Unsupported CPython ABI for the compiled Resonance backend.")
sys.path.insert(0, str({root_expression}))
spec = importlib.util.find_spec({module!r})
if spec is None or not isinstance(spec.loader, ExtensionFileLoader):
    raise SystemExit("Compatible native Resonance module missing; repair installation or choose a supported Python.")
from {module} import main
''' + tail


def build(output, parallel):
    from setuptools import Distribution, Extension
    from Cython import __version__
    from Cython.Build import cythonize
    if __version__ != CYTHON_VERSION:
        raise RuntimeError(f"Install Cython=={CYTHON_VERSION} in the build environment")
    if sys.implementation.name != "cpython" or sys.version_info < MINIMUM:
        raise RuntimeError("Standard CPython 3.10+ build interpreter required")
    output = output.resolve()
    if output.exists():
        raise FileExistsError(f"Choose a new output directory: {output}")
    output.parent.mkdir(parents=True, exist_ok=True)
    backend = ROOT / "backends/ace_step"
    sources = sorted(p for p in backend.glob("*.py") if p.name != "__init__.py")
    if not set(ENTRYPOINTS) <= {p.stem for p in sources}:
        raise RuntimeError("Missing backend entrypoints")
    with tempfile.TemporaryDirectory(prefix=".resonance-compile-", dir=output.parent) as temporary:
        temp = Path(temporary)
        payload = temp / "payload"
        payload.mkdir()
        # Compile from short relative paths. Absolute generated paths can be
        # nested again by setuptools/MSVC's object naming, exceeding Win32's
        # supported path length even when the original source is short.
        for directory in ("backends/ace_step", "mcp"):
            (temp / directory).mkdir(parents=True, exist_ok=True)
        for source in sources:
            shutil.copy2(source, temp / "backends/ace_step" / source.name)
        shutil.copy2(ROOT / "mcp/resonance_mcp.py", temp / "mcp/resonance_mcp.py")
        previous = Path.cwd()
        try:
            os.chdir(temp)
            # Do not ship Unix compiler debug information in release payloads.
            flags = [] if os.name == "nt" else ["-g0"]
            extensions = [Extension(f"backends.ace_step.{p.stem}", [f"backends/ace_step/{p.name}"],
                                    define_macros=[("Py_LIMITED_API", "0x030A0000")],
                                    extra_compile_args=flags, py_limited_api=True) for p in sources]
            extensions.append(Extension("mcp.resonance_mcp", ["mcp/resonance_mcp.py"],
                                        define_macros=[("Py_LIMITED_API", "0x030A0000")],
                                        extra_compile_args=flags, py_limited_api=True))
            modules = cythonize(extensions, build_dir="gen", nthreads=parallel,
                                compiler_directives={"language_level":3,"annotation_typing":False,
                                                     "infer_types":False,"binding":True,"embedsignature":True})
            dist = Distribution({"name": "resonance-native-backend", "ext_modules": modules})
            command = dist.get_command_obj("build_ext")
            command.build_lib = "payload"
            command.build_temp = "obj"
            command.parallel = parallel
            dist.run_command("build_ext")
        finally:
            os.chdir(previous)
        path = payload / "backends/ace_step"
        (payload / "backends/__init__.py").write_text("", encoding="utf-8")
        (path / "__init__.py").write_text("", encoding="utf-8")
        for name in ENTRYPOINTS:
            (path / (name + ".py")).write_text(
                launcher("backends.ace_step." + name, "Path(__file__).resolve().parents[2]", name != "local_worker"),
                encoding="utf-8")
        mcp = payload / "mcp"
        binaries = [p for p in mcp.glob("resonance_mcp.*")
                    if p.name.endswith((".abi3.so", ".pyd"))]
        if len(binaries) != 1:
            raise RuntimeError("MCP native module missing")
        (mcp / "__init__.py").write_text("", encoding="utf-8")
        (mcp / "resonance_mcp.py").write_text(
            launcher("mcp.resonance_mcp", "Path(__file__).resolve().parent.parent"), encoding="utf-8")
        for source in sources:
            binaries = [p for p in path.glob(source.stem + ".*")
                        if p.name.endswith((".abi3.so", ".pyd"))]
            if len(binaries) != 1:
                raise RuntimeError(f"Expected one native module for {source.stem}")
        # Smoke the actual native worker; no ACE weights or PyTorch needed.
        verify(payload)
        (payload / "compiled-backend.json").write_text(json.dumps({
            "compiler": "Cython", "version": CYTHON_VERSION, "abi": "cp310-abi3",
            "modules": [p.stem for p in sources], "builder": sys.version.split()[0]
        }, indent=2), encoding="utf-8")
        payload.rename(output)
    print("Native backend:", output)


def verify(payload):
    worker = payload / "backends/ace_step/local_worker.py"
    run = subprocess.run([sys.executable, "-E", "-s", "-B", "-u", str(worker)],
                         input=b'{"op":"shutdown"}\n', capture_output=True, timeout=30)
    if run.returncode or json.loads(run.stdout.splitlines()[0]) != {"event": "ready", "protocol_version": 1}:
        raise RuntimeError("Compiled worker handshake failed: " + run.stderr.decode("utf-8", "replace"))
    for name in ("runtime_setup", "model_download"):
        subprocess.run([sys.executable, "-E", "-s", "-B", str(worker.with_name(name + ".py")), "--help"],
                       check=True, timeout=30)
    bridge = payload / "mcp/resonance_mcp.py"
    request = b'{"jsonrpc":"2.0","id":1,"method":"initialize","params":{"protocolVersion":"2025-03-26","capabilities":{},"clientInfo":{"name":"smoke","version":"1"}}}\n'
    run = subprocess.run([sys.executable, "-E", "-s", "-B", str(bridge)], input=request,
                         capture_output=True, timeout=30, check=True)
    if json.loads(run.stdout.splitlines()[0]).get("id") != 1:
        raise RuntimeError("Compiled MCP handshake failed")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--parallel", type=int, default=2)
    parser.add_argument("--verify-only", action="store_true")
    parser.add_argument("--contract-tests", action="store_true", help="Exercise native modules using isolated existing regression tests")
    args = parser.parse_args()
    if args.parallel < 1:
        parser.error("--parallel must be positive")
    if args.verify_only:
        verify(args.output.resolve())
    else:
        build(args.output, args.parallel)
    if args.contract_tests:
        # The test directory and working directory must both be outside the
        # source tree, otherwise pytest may silently import the source modules.
        with tempfile.TemporaryDirectory(prefix="resonance-native-tests-") as temporary:
            root = Path(temporary)
            shutil.copytree(args.output.resolve(), root / "payload")
            isolated = root / "payload"
            tests = isolated / "tests"
            tests.mkdir()
            for name in ("test_worker_protocol.py", "test_model_download.py",
                         "test_runtime_setup.py", "test_mcp_bridge.py"):
                shutil.copyfile(ROOT / "tests" / name, tests / name)
            env = dict(os.environ)
            env.pop("PYTHONPATH", None)
            env.pop("PYTHONHOME", None)
            env["PYTHONDONTWRITEBYTECODE"] = "1"
            subprocess.run([sys.executable, "-E", "-s", "-B", "-m", "pytest", "-q", "tests"],
                           cwd=isolated, env=env, check=True, timeout=180)


if __name__ == "__main__":
    main()
