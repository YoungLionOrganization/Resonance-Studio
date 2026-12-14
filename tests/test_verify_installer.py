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


@pytest.mark.parametrize("running", [True, False])
def test_installed_studio_probe_uses_real_session_and_reaps_child(tmp_path, monkeypatch, running):
    from unittest.mock import Mock
    from scripts import verify_installer as verify

    child = Mock()
    child.poll.return_value = None
    launch = Mock(return_value=child)
    monkeypatch.setattr(verify.subprocess, "Popen", launch)
    state = {"pending": 0, "active_job_id": "", "worker_running": running}
    probe = Mock(side_effect=[verify.subprocess.CompletedProcess([], 3),
                              verify.subprocess.CompletedProcess([], 0, json.dumps({"result": state}))])
    monkeypatch.setattr(verify.subprocess, "run", probe)
    args = (tmp_path, {}, tmp_path / "studio.log", 5)
    if running:
        with pytest.raises(RuntimeError, match="session state"):
            verify.check_studio(*args)
    else:
        verify.check_studio(*args)
    assert launch.call_args.args[0][1:] == ["--automation"]
    assert probe.call_args.args[0][-1] == "status"
    child.terminate.assert_called_once()
    child.wait.assert_called_once()
