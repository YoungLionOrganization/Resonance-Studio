import hashlib
import json
from pathlib import Path

from scripts import build_installer as bi


def test_write_installer_metadata_creates_sha256_and_sanitized_manifest(tmp_path):
    package = tmp_path / "YoungLion-Resonance-Studio-0.1.0-Linux-x86_64-setup.run"
    package.write_bytes(b"installer-binary-payload")
    compiled_info = {"compiler": "Cython", "version": "3.2.4", "abi": "cp310-abi3", "modules": ["local_worker"]}

    manifest_path = bi.write_installer_metadata(
        package,
        version="0.1.0",
        commit="a" * 64,
        ace_revision="f36ff660abc7b03aba2d88524f42638e2826793b",
        flavor="setup",
        backend_mode="compiled",
        compiled_info=compiled_info,
    )

    expected_sha = hashlib.sha256(b"installer-binary-payload").hexdigest()
    sha_text = (tmp_path / (package.name + ".sha256")).read_text(encoding="utf-8")
    assert sha_text == f"{expected_sha}  {package.name}\n"

    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    assert manifest["version"] == "0.1.0"
    assert manifest["flavor"] == "setup"
    assert manifest["backend_mode"] == "compiled"
    assert manifest["sha256"] == expected_sha
    assert manifest["size_bytes"] == len(b"installer-binary-payload")
    assert manifest["qualification"] == "development-unsigned"
    assert str(tmp_path) not in json.dumps(manifest)


def test_find_ifw_packages_dir_and_generate_update_repo_manifest(tmp_path, monkeypatch):
    ifw_root = tmp_path / "ifw"
    repogen = ifw_root / "bin" / ("repogen.exe" if bi.os.name == "nt" else "repogen")
    repogen.parent.mkdir(parents=True)
    repogen.write_text("stub", encoding="utf-8")

    packages = tmp_path / "out" / "_CPack_Packages" / "Linux" / "IFW" / "pkg" / "packages"
    (packages / "xyz.younglion.resonancestudio.studio").mkdir(parents=True)
    found = bi.find_ifw_packages_dir(tmp_path / "out")
    assert found == packages

    repo_dir = tmp_path / "repo"

    def fake_run(*command, **kwargs):
        staged = Path(command[-1])
        staged.mkdir(parents=True, exist_ok=True)
        (staged / "Updates.xml").write_text("<Updates/>", encoding="utf-8")
        (staged / "component.7z").write_bytes(b"archive")

    monkeypatch.setattr(bi, "run", fake_run)
    bi.generate_update_repo(ifw_root, found, repo_dir, version="0.1.0", commit="b" * 64)
    repo_manifest = json.loads((repo_dir / "repository-manifest.json").read_text(encoding="utf-8"))
    assert "Updates.xml" in repo_manifest["files"]
    assert "component.7z" in repo_manifest["files"]


def test_native_installer_names_are_stable():
    assert bi.installer_filename("0.1.0", "setup", "win32", "AMD64").endswith("Windows-AMD64-setup.exe")
    assert bi.installer_filename("0.1.0", "setup", "linux", "x86_64").endswith("Linux-x86_64-setup.run")
    assert bi.installer_filename("0.1.0", "setup", "darwin", "arm64").endswith("Darwin-arm64-setup.dmg")


def test_staged_size_inventory(tmp_path):
    (tmp_path / "bin").mkdir()
    (tmp_path / "bin" / "studio").write_bytes(b"abcd")
    (tmp_path / "bin" / "cli").write_bytes(b"xy")
    assert bi.staged_size_inventory(tmp_path) == {"total_bytes": 6, "categories": {"bin": 6}}


def test_update_repo_never_overwrites_existing_feed(tmp_path):
    import pytest
    ifw = tmp_path / "ifw"
    tool = ifw / "bin" / ("repogen.exe" if bi.os.name == "nt" else "repogen")
    tool.parent.mkdir(parents=True)
    tool.write_text("stub")
    existing = tmp_path / "existing"
    existing.mkdir()
    marker = existing / "Updates.xml"
    marker.write_text("preserve")
    with pytest.raises(FileExistsError):
        bi.generate_update_repo(ifw, tmp_path, existing, version="0.1.0", commit="a"*64)
    assert marker.read_text() == "preserve"


def test_prepare_qualification_packages_preserves_original(tmp_path):
    source = tmp_path/"original"
    for name in ("studio","runtime","mcp"):
        p=source/("xyz.younglion.resonancestudio."+name)/"meta/package.xml"
        p.parent.mkdir(parents=True)
        p.write_text("<Package><Version>0.1.0</Version></Package>")
    name = "resonance-cli.exe" if bi.os.name == "nt" else "resonance-cli"
    cli = Path("xyz.younglion.resonancestudio.studio/data/bin") / name
    (source / cli).parent.mkdir(parents=True)
    (source / cli).write_bytes(b"original")
    replacement = tmp_path / "replacement"
    replacement.write_bytes(b"new")
    target=tmp_path/"fixture"
    assert bi.prepare_qualification_packages(source,target,"0.1.0")=="0.1.1"
    assert bi.stage_upgrade_cli(target, replacement) == hashlib.sha256(b"new").hexdigest()
    assert (source / cli).read_bytes() == b"original"
    assert (target / cli).read_bytes() == b"new"
    assert all("0.1.0" in p.read_text() for p in source.rglob("package.xml"))
    assert all("0.1.1" in p.read_text() for p in target.rglob("package.xml"))


def test_native_qualification_platform_plugin():
    assert bi.qualification_qpa("darwin") == "cocoa"
    assert bi.qualification_qpa("win32") == "windows"
    assert bi.qualification_qpa("linux") == "offscreen"


def test_command_logging_handles_non_utf8_console(monkeypatch):
    import io
    stream = io.TextIOWrapper(io.BytesIO(), encoding="cp1252")
    monkeypatch.setattr(bi.sys, "stdout", stream)
    received = []
    monkeypatch.setattr(bi.subprocess, "run", lambda cmd, **kw: received.append(cmd))
    bi.run("cmake", "--prefix", "kurulum ə")
    assert received == [["cmake", "--prefix", "kurulum ə"]]
    stream.flush()
    assert b"kurulum " in stream.buffer.getvalue()


def test_production_notices_must_match_sources(tmp_path):
    import pytest
    data = tmp_path / "data"
    seed = tmp_path / "ace"
    bootstrap = tmp_path / "bootstrap"
    seed.mkdir()
    (bootstrap / "licenses").mkdir(parents=True)
    (seed / "LICENSE").write_bytes(b"ACE notice")
    (bootstrap / "licenses/0-LICENSE").write_bytes(b"uv notice")
    expected = {"LICENSE": (bi.ROOT / "LICENSE").read_bytes(),
                "runtime/ace-source/LICENSE": b"ACE notice",
                "runtime/bootstrap/licenses/0-LICENSE": b"uv notice"}
    for name, content in expected.items():
        target = data / name
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(content)
    bi.verify_notices(data, seed, bootstrap)
    for name, content in expected.items():
        target = data / name
        target.write_bytes(b"changed")
        with pytest.raises(RuntimeError, match="notice"):
            bi.verify_notices(data, seed, bootstrap)
        target.write_bytes(content)
    (data / "runtime/bootstrap/licenses/0-LICENSE").unlink()
    with pytest.raises(RuntimeError, match="notice"):
        bi.verify_notices(data, seed, bootstrap)
    bi.verify_notices(data, seed, None)


def test_ifw_qt683_uses_qualified_macos_sdk():
    from pathlib import Path
    workflow = (Path(__file__).parents[1] / '.github/workflows/installer.yml').read_text()
    if "QT_VERSION: '6.8.3'" in workflow:
        assert 'windows-2022, macos-15]' in workflow
        assert 'MACOSX_DEPLOYMENT_TARGET=15.0' in workflow
