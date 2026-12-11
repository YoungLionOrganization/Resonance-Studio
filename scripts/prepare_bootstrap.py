"""Build-time preparation of a hash-pinned standalone uv executable.

Only the native uv executable and license files are shipped, not Python,
uvx, a wheelhouse, or an interpreter. No downloads at application startup.
"""
import argparse
import hashlib
import json
import os
from pathlib import Path, PurePosixPath
import re
import subprocess
import sys
import tempfile
import zipfile

ROOT = Path(__file__).resolve().parents[1]
LOCK = ROOT / "packaging/uv-bootstrap.lock"
VERSION = "0.9.18"


def extract_verified_wheel(wheel, output, *, hashes, executable):
    wheel = Path(wheel)
    if hashlib.sha256(wheel.read_bytes()).hexdigest() not in hashes:
        raise ValueError("Unapproved uv wheel digest")
    with zipfile.ZipFile(wheel) as archive:
        members = archive.namelist()
        binaries = [name for name in members if name.endswith(".data/scripts/" + executable)]
        licenses = [name for name in members if ".dist-info/licenses/" in name and not name.endswith("/")]
        if len(binaries) != 1 or not licenses:
            raise ValueError("Unexpected uv wheel layout or missing licenses")
        output.mkdir(parents=True, exist_ok=False)
        native = output / executable
        native.write_bytes(archive.read(binaries[0]))
        native.chmod(0o755)
        license_dir = output / "licenses"
        license_dir.mkdir()
        for i, name in enumerate(licenses):
            (license_dir / (str(i) + "-" + PurePosixPath(name).name)).write_bytes(archive.read(name))
        (output / "bootstrap.json").write_text(json.dumps({
            "name": "uv", "version": VERSION, "wheel": wheel.name,
            "wheel_sha256": hashlib.sha256(wheel.read_bytes()).hexdigest(),
            "executable_sha256": hashlib.sha256(native.read_bytes()).hexdigest()
        }, indent=2), encoding="utf-8")
    return native


def prepare(output):
    output = Path(output).resolve()
    if output.exists():
        raise FileExistsError(output)
    hashes = set(re.findall(r"--hash=sha256:([0-9a-f]{64})", LOCK.read_text(encoding="utf-8")))
    with tempfile.TemporaryDirectory(prefix="resonance-uv-") as temp:
        env = {k: v for k, v in os.environ.items() if not k.startswith("PIP_")}
        env["PIP_CONFIG_FILE"] = os.devnull
        subprocess.run([sys.executable, "-m", "pip", "download", "--no-deps",
                        "--only-binary=:all:", "--require-hashes", "--index-url",
                        "https://pypi.org/simple", "-r", str(LOCK), "--dest", temp],
                       check=True, env=env, timeout=180)
        wheels = list(Path(temp).glob("uv-*.whl"))
        if len(wheels) != 1:
            raise RuntimeError("Expected exactly one native uv wheel")
        native = extract_verified_wheel(wheels[0], output, hashes=hashes,
                                        executable="uv.exe" if os.name == "nt" else "uv")
        version = subprocess.check_output([str(native), "--version"], text=True, timeout=15).strip()
        if not version.startswith("uv " + VERSION + " ") and version != "uv " + VERSION:
            raise RuntimeError("Unexpected uv executable version: " + version)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", required=True, type=Path)
    prepare(parser.parse_args().output)
