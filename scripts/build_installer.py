"""Build and verify one native offline IFW installer. Run on the target OS.

Requires Qt >= 6.7, Qt IFW, a C++23 toolchain, a qualified relocatable
Python prefix, and an existing ACE-Step Git checkout. No upload or tag.
"""
import argparse
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
import zipfile

ROOT = Path(__file__).resolve().parents[1]


def run(*command, **kwargs):
    command = [str(c) for c in command]
    print(">", subprocess.list2cmdline(command), flush=True)
    return subprocess.run(command, check=True, **kwargs)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--python-prefix", required=True, type=Path)
    parser.add_argument("--ace-repo", required=True, type=Path)
    parser.add_argument("--ace-revision", default="f36ff660abc7b03aba2d88524f42638e2826793b")
    parser.add_argument("--ifw-root", required=True, type=Path)
    parser.add_argument("--build-dir", type=Path, default=Path("build-installer"))
    parser.add_argument("--parallel", type=int, default=2)
    args = parser.parse_args()
    if not re.fullmatch(r"[0-9a-fA-F]{40}|[0-9a-fA-F]{64}", args.ace_revision):
        parser.error("--ace-revision must be an immutable full commit hash")
    if args.parallel < 1:
        parser.error("--parallel must be positive")
    prefix = args.python_prefix.expanduser().resolve()
    repo = args.ace_repo.expanduser().resolve()
    ifw = args.ifw_root.expanduser().resolve()
    build = args.build_dir.expanduser().resolve()
    python_rel = Path("python.exe") if os.name == "nt" else Path("bin/python3")
    if not (prefix / python_rel).is_file() or (prefix / "pyvenv.cfg").exists():
        parser.error("A relocatable native Python prefix is required, not a venv")
    executable = "binarycreator.exe" if os.name == "nt" else "binarycreator"
    if not (ifw / "bin" / executable).is_file():
        parser.error("Qt Installer Framework binarycreator not found")
    build.mkdir(parents=True, exist_ok=True)
    # git archive excludes local secrets, models, .git and untracked files.
    # The exact ACE source snapshot remains reproducible.
    with tempfile.TemporaryDirectory(prefix="resonance installer ", dir=build) as tmp:
        temporary = Path(tmp)
        archive = temporary / "ace.zip"
        run("git", "-C", repo, "archive", "--format=zip", "-o", archive, args.ace_revision)
        seed = temporary / "ace-source"
        with zipfile.ZipFile(archive) as zipped:
            zipped.extractall(seed)
        (seed / ".resonance-ace-revision").write_text(args.ace_revision + "\n", encoding="utf-8")
        run("cmake", "-S", ROOT, "-B", build, "-DCMAKE_BUILD_TYPE=Release",
            "-DBUILD_TESTING=ON", "-DRESONANCE_INSTALLER=ON",
            f"-DRESONANCE_PYTHON_PREFIX={prefix}", f"-DRESONANCE_ACE_SOURCE={seed}",
            f"-DCPACK_IFW_ROOT={ifw}")
        run("cmake", "--build", build, "--config", "Release", "--parallel", args.parallel)
        run("ctest", "--test-dir", build, "-C", "Release", "--output-on-failure")
        # Install into a path with spaces/Unicode, never into the source prefix.
        stage = temporary / "staged kurulum ə"
        run("cmake", "--install", build, "--config", "Release", "--prefix", stage)
        data = (stage / "resonance-studio.app/Contents/Resources" if sys.platform == "darwin"
                else stage / "share/resonance-studio")
        installed_prefix = data / "runtime/python"
        run(installed_prefix / python_rel, "-E", "-s", data / "runtime/check_runtime.py",
            "--expected-prefix", installed_prefix, "--ace-source", data / "runtime/ace-source",
            "--worker", data / "backends/ace_step/local_worker.py")
        # Exercise the staged native binaries with the packaged Qt deployment.
        native_dir = (stage / "resonance-studio.app/Contents/MacOS" if sys.platform == "darwin" else stage / "bin")
        exe = ".exe" if os.name == "nt" else ""
        environment = dict(os.environ, QT_QPA_PLATFORM="offscreen")
        for name in ("QT_PLUGIN_PATH", "QT_QPA_PLATFORM_PLUGIN_PATH", "LD_LIBRARY_PATH", "DYLD_LIBRARY_PATH"):
            environment.pop(name, None)
        run(native_dir / ("resonance-cli" + exe), "--help", env=environment, timeout=30)
        run(native_dir / ("resonance-studio" + exe), "--smoke-test", "--automation-generate",
            "--automation-control", "--automation-results", "--cli-smoke-test",
            native_dir / ("resonance-cli" + exe), env=environment, timeout=60)
        # The installer itself contains no test-only command-line hooks.
        run("cmake", "-S", ROOT, "-B", build, "-DBUILD_TESTING=OFF")
        run("cmake", "--build", build, "--config", "Release", "--parallel", args.parallel)
        out = build / "installers"
        out.mkdir(exist_ok=True)
        run("cpack", "--config", build / "CPackConfig.cmake", "-C", "Release", "-G", "IFW", "-B", out)
        print("Installer output:", out)
        print("Verify installation, repair and uninstall on a clean target machine before distribution.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
