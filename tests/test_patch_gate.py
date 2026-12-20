import pytest
from releases.patch_gate import verify


def test_exact_maintenance_and_ci_required():
    sha = "a"*64
    successful = dict(head_sha=sha, head_branch="main", event="push", conclusion="success")
    verify(sha, sha, sha, "v0.1.1", [successful])
    for tag in ("v0.2.0", "v0.1.0", "v0.1.1-rc", "v0.1.01"):
        with pytest.raises(ValueError):
            verify(sha, sha, sha, tag, [successful])
    for ref in (("b"*64, sha), (sha,"b"*64)):
        with pytest.raises(ValueError):
            verify(sha, *ref, "v0.1.1", [successful])
    for change in (dict(head_sha="b"*64), dict(head_branch="feature/audio-editing"),
                   dict(event="pull_request"), dict(conclusion="failure"), dict(conclusion=None)):
        with pytest.raises(ValueError):
            verify(sha, sha, sha, "v0.1.1", [successful | change])
