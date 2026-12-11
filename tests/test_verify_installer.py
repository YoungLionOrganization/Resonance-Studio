import hashlib
import json
import platform
import sys
import pytest
from scripts.verify_installer import verify_local_repo


def test_local_update_repo_integrity_and_target(tmp_path):
    (tmp_path / "Updates.xml").write_bytes(b"<Updates/>")
    manifest = {"platform":sys.platform,"arch":platform.machine(),
        "files":{"Updates.xml":{"size_bytes":10,"sha256":hashlib.sha256(b"<Updates/>").hexdigest()}}}
    path = tmp_path / "repository-manifest.json"
    path.write_text(json.dumps(manifest))
    assert verify_local_repo(tmp_path) == manifest
    (tmp_path / "extra").write_text("unexpected")
    with pytest.raises(ValueError,match="inventory"):
        verify_local_repo(tmp_path)
