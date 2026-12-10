"""Assemble a platform-native portable Python runtime from a trusted base.

No dependency resolution from the network. Supply a complete hash-locked
requirements file and platform-specific wheels. The installer preflight
subsequently checks actual ACE imports and relocation.
"""
import argparse
import os
from pathlib import Path
import shutil
import subprocess
import tempfile


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--base", required=True, type=Path, help="Relocatable CPython distribution including pip")
    parser.add_argument("--wheelhouse", required=True, type=Path)
    parser.add_argument("--requirements", required=True, type=Path, help="Complete pinned requirements with SHA-256 hashes")
    parser.add_argument("--output", required=True, type=Path)
    args = parser.parse_args()
    base, wheels, requirements, target = (p.expanduser().resolve() for p in
        (args.base,args.wheelhouse,args.requirements,args.output))
    rel = Path("python.exe") if os.name == "nt" else Path("bin/python3")
    if not (base / rel).is_file() or (base / "pyvenv.cfg").exists():
        parser.error("Provide a native relocatable CPython base, not a venv")
    if not wheels.is_dir() or not requirements.is_file():
        parser.error("Wheelhouse and complete hash-locked requirements are required")
    if target.exists() or target.is_symlink() or target.is_relative_to(base):
        parser.error("Choose a new output directory outside the base")
    target.parent.mkdir(parents=True,exist_ok=True)
    env = dict(os.environ)
    for key in list(env):
        if key.startswith("PIP_") or key in ("PYTHONPATH","PYTHONHOME"):
            env.pop(key)
    env["PIP_CONFIG_FILE"] = os.devnull
    env["PYTHONNOUSERSITE"] = "1"
    with tempfile.TemporaryDirectory(prefix=".resonance-python-", dir=target.parent) as tmp:
        prefix = Path(tmp) / "python"
        shutil.copytree(base, prefix, symlinks=True)
        for marker in (*prefix.glob("lib*/python*/EXTERNALLY-MANAGED"), prefix / "Lib" / "EXTERNALLY-MANAGED"):
            if marker.is_file():
                marker.unlink()
        python = prefix / rel
        def pip(*args):
            subprocess.run([str(python),"-E","-s","-m","pip",*map(str,args)],env=env,check=True)
        pip("install","--no-index","--find-links",wheels,"--require-hashes",
            "--only-binary=:all:","--no-cache-dir","-r",requirements)
        pip("check")
        shutil.copyfile(requirements,prefix/"resonance-requirements.lock")
        if target.exists() or target.is_symlink():
            raise FileExistsError("Output appeared during preparation")
        prefix.rename(target)
    print("Prepared runtime:",target)
    return 0


if __name__=="__main__":
    raise SystemExit(main())
