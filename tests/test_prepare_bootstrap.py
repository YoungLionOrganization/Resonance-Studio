import hashlib
import zipfile
import pytest
from scripts.prepare_bootstrap import extract_verified_wheel


def test_extract_only_verified_native_bootstrap_and_licenses(tmp_path):
    wheel = tmp_path / "uv.whl"
    with zipfile.ZipFile(wheel, "w") as archive:
        archive.writestr("uv-0.9.18.data/scripts/uv", b"binary")
        archive.writestr("uv-0.9.18.data/scripts/uvx", b"unused")
        archive.writestr("uv-0.9.18.dist-info/licenses/LICENSE-MIT", "license")
        archive.writestr("uv/__init__.py", "unused")
    with pytest.raises(ValueError, match="Unapproved"):
        extract_verified_wheel(wheel, tmp_path / "bad", hashes=set(), executable="uv")
    target = tmp_path / "good"
    native = extract_verified_wheel(wheel, target,
        hashes={hashlib.sha256(wheel.read_bytes()).hexdigest()}, executable="uv")
    assert native.read_bytes() == b"binary"
    assert {p.name for p in target.iterdir()} == {"uv", "bootstrap.json", "licenses"}
