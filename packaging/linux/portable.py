"""Build a local tar.zst from the signed public Linux setup in a disposable prefix."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import tempfile

KEYRING = Path(__file__).resolve().parents[2] / "releases/trusted-release-keys.gpg"


def sha256(path):
    h = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def verify(release):
    manifest = release / "manifest.json"
    subprocess.run(["gpgv", "--keyring", KEYRING, release / "manifest.json.sig", manifest], check=True)
    data = json.loads(manifest.read_bytes())
    version = data["version"]
    if (data["name"] != "younglion-resonance-studio" or data["prerelease"]
            or not re.fullmatch(r"0\.1\.(0|[1-9][0-9]*)", version) or data["tag"] != "v"+version):
        raise ValueError("Expected a stable Resonance Studio maintenance manifest")
    name = f"YoungLion-Resonance-Studio-{version}-Linux-x86_64-setup.run"
    asset, = (x for x in data["assets"] if x["name"] == name)
    source = release / name
    if (source.stat().st_size != asset["size"] or asset["size"] > 200 * 2**20
            or sha256(source) != asset["sha256"]):
        raise ValueError("Installer size or hash mismatch")
    return source, version, asset["sha256"]


def require_player(log):
    if b"No QtMultimedia backends found" in log or b"Failed to initialize QMediaPlayer" in log:
        raise ValueError("Qt Multimedia backend unavailable. Check libXrandr and FFmpeg dependencies.")


def smoke(prefix, env):
    for plugin in ("platforms/libqxcb.so", "platforms/libqwayland-generic.so",
                   "multimedia/libffmpegmediaplugin.so", "tls/libqopensslbackend.so"):
        if not (prefix / "plugins" / plugin).is_file():
            raise ValueError(f"Missing plugin {plugin}")
    for cmd in ([prefix / "bin/resonance-cli", "--help"], [prefix / "bin/resonance-studio", "--smoke-test"]):
        result = subprocess.run(cmd, check=True, env=env, timeout=45,
                                stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)
        require_player(result.stderr)
    worker = prefix / "share/resonance-studio/backends/ace_step/local_worker.py"
    result = subprocess.run(["python3", "-I", "-B", worker], env=env, check=True,
                            input=b"", stdout=subprocess.PIPE, timeout=20)
    if json.loads(result.stdout)["event"] != "ready":
        raise ValueError("Worker failed startup")


def build(release, output):
    source, version, digest = verify(release)
    stem = f"resonance-studio-{version}-linux-x86_64"
    output.mkdir(parents=True, exist_ok=True)
    dest = output / (stem + ".tar.zst")
    if dest.exists():
        raise FileExistsError(dest)
    with tempfile.TemporaryDirectory(dir=output) as tmp:
        root = Path(tmp).resolve()
        home = root / "home"
        home.mkdir()
        env = dict(PATH=os.environ["PATH"], HOME=str(home), QT_QPA_PLATFORM="offscreen",
                   LANG="C.UTF-8", TZ="UTC")
        installer = root / "setup.run"
        shutil.copyfile(source, installer)
        if sha256(installer) != digest:
            raise ValueError("Installer changed")
        installer.chmod(0o700)
        prefix = root / "installed"
        subprocess.run([installer, "--accept-licenses", "--default-answer", "--confirm-command",
                        "--cp", root / "cache", "--root", prefix, "install",
                        *("xyz.younglion.resonancestudio."+c for c in ("studio", "runtime", "mcp"))],
                       env=env, check=True, timeout=240)
        tree = root / stem
        tree.mkdir()
        for component in ("bin", "lib", "plugins", "share", "translations"):
            (prefix / component).rename(tree / component)
        for f in tree.rglob("*"):
            if f.is_symlink() and (os.path.isabs(os.readlink(f)) or not f.resolve(strict=True).is_relative_to(tree)):
                raise ValueError("Non-relocatable link")
        archive = root / "payload.tar.zst"
        subprocess.run(["tar", "--sort=name", "--mtime=@0", "--owner=0", "--group=0",
                        "--numeric-owner", "--zstd", "-cf", archive, "-C", root, stem], check=True)
        relocated = root / "Test location"
        relocated.mkdir()
        subprocess.run(["tar", "--zstd", "-xf", archive, "-C", relocated], check=True)
        smoke(relocated / stem, env)
        os.link(archive, dest)
        print(sha256(dest), dest.name)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("release", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    build(args.release, args.output)
