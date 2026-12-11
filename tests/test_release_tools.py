import hashlib
import json
import zipfile
import pytest

from releases import release as rel


def test_load_metadata_validates_repo_files():
    meta, notes, allowed = rel.load_metadata()
    assert meta["name"] == "younglion-resonance-studio"
    assert meta["version"] == "0.1.0"
    assert meta["tag"] == "v0.1.0"
    assert meta["publishers"] == []
    assert notes.is_file()
    assert "YoungLion-Resonance-Studio-0.1.0-Linux-x86_64-setup.run" in allowed
    assert "younglion-resonance-studio-v0.1.0-source.zip" in allowed


def test_collect_and_preflight_support_sha256_commits_and_sbom(tmp_path):
    meta, _, allowed = rel.load_metadata()
    incoming = tmp_path / "incoming"
    nested = incoming / "linux-artifact"
    nested.mkdir(parents=True)
    asset = nested / "YoungLion-Resonance-Studio-0.1.0-Linux-x86_64-setup.run"
    asset.write_bytes(b"setup-payload-bytes")

    out = tmp_path / "candidate"
    commit_sha256 = "e" * 64
    rel.collect(incoming, out, meta=meta, allowed=allowed, commit=commit_sha256)

    manifest = rel.preflight(out, meta=meta, allowed=allowed, mode="validate", expected_commit=commit_sha256)
    assert manifest["commit"] == commit_sha256
    assert manifest["assets"][0]["sha256"] == hashlib.sha256(b"setup-payload-bytes").hexdigest()

    sbom = json.loads((out / rel.SBOM).read_text(encoding="utf-8"))
    assert sbom["bomFormat"] == "CycloneDX"
    assert any(c["name"] == "ACE-Step-1.5" for c in sbom["components"])

    # Same-size corruption must still fail SHA-256 preflight immediately.
    (out / asset.name).write_bytes(b"X" * len(b"setup-payload-bytes"))
    with pytest.raises(ValueError, match="SHA-256 mismatch"):
        rel.preflight(out, meta=meta, allowed=allowed, mode="validate")


def test_publish_mode_blocked_when_publishers_empty(tmp_path):
    meta, _, allowed = rel.load_metadata()
    incoming = tmp_path / "in"
    incoming.mkdir()
    (incoming / "younglion-resonance-studio-v0.1.0-source.zip").write_bytes(b"zip")
    out = tmp_path / "cand"
    rel.collect(incoming, out, meta=meta, allowed=allowed, commit="a" * 40)

    with pytest.raises(ValueError, match="publishers list"):
        rel.preflight(out, meta=meta, allowed=allowed, mode="publish", actor="Cavanshirpro")


def full_candidate(tmp_path, monkeypatch):
    meta, _, allowed = rel.load_metadata()
    incoming = tmp_path / "incoming"
    incoming.mkdir()
    from scripts import build_installer as bi
    for name in allowed:
        asset = incoming / name
        if name.endswith("-source.zip"):
            prefix = f"{meta['name']}-{meta['tag']}/"
            with zipfile.ZipFile(asset, "w") as archive:
                archive.comment = b"b" * 64
                archive.writestr(prefix + "CMakeLists.txt", "project(YoungLionResonanceStudio VERSION 0.1.0 LANGUAGES CXX)")
                archive.writestr(prefix + "releases/" + meta["notes"], "Release notes")
        else:
            asset.write_bytes(name.encode())
        if name.endswith((".run", ".exe", ".dmg")):
            platform, arch = {
                ".run": ("linux", "x86_64"),
                ".exe": ("win32", "AMD64"),
                ".dmg": ("darwin", "arm64"),
            }[asset.suffix]
            with monkeypatch.context() as patches:
                patches.setattr(bi.sys, "platform", platform)
                patches.setattr(bi.platform, "machine", lambda: arch)
                bi.write_installer_metadata(asset, version=meta["version"], commit="b"*64,
                    ace_revision="f36ff660abc7b03aba2d88524f42638e2826793b", flavor="setup",
                    backend_mode="compiled", compiled_info={"abi": "cp310-abi3", "compiler": "Cython", "version": "3.2.4"})
    out = tmp_path / "candidate"
    rel.collect(incoming, out, meta=meta, allowed=allowed, commit="b"*64, require_all=True)
    return meta, allowed, out


def test_complete_candidate_and_unsigned_publish_rejection(tmp_path, monkeypatch):
    meta, allowed, out = full_candidate(tmp_path, monkeypatch)
    rel.preflight(out, meta=meta, allowed=allowed, mode="validate", expected_commit="b"*64, require_all=True)
    meta["publishers"] = ["reviewer"]
    monkeypatch.setattr(rel, "TRUSTED_KEYRING", tmp_path / "absent.gpg")
    with pytest.raises(ValueError, match="expected commit required"):
        rel.preflight(out, meta=meta, allowed=allowed, mode="publish", actor="reviewer")
    with pytest.raises(ValueError, match="keyring missing"):
        rel.preflight(out, meta=meta, allowed=allowed, mode="publish", actor="reviewer", expected_commit="b"*64)


def test_incomplete_candidate_and_duplicate_entries_rejected(tmp_path, monkeypatch):
    meta, allowed, out = full_candidate(tmp_path, monkeypatch)
    path = out / rel.MANIFEST
    manifest = json.loads(path.read_text())
    removed = manifest["assets"].pop()
    path.write_text(json.dumps(manifest))
    (out / removed["name"]).unlink()
    checksums = out / rel.CHECKSUMS
    checksums.write_text("\n".join(line for line in checksums.read_text().splitlines() if not line.endswith("  "+removed["name"])))
    with pytest.raises(ValueError, match="Missing required release assets"):
        rel.preflight(out, meta=meta, allowed=allowed, mode="validate", require_all=True)
    manifest["assets"].append(manifest["assets"][0])
    path.write_text(json.dumps(manifest))
    with pytest.raises(ValueError, match="duplicate asset"):
        rel.preflight(out, meta=meta, allowed=allowed, mode="validate")


def test_sbom_tampering_and_wrong_commit_rejected(tmp_path, monkeypatch):
    meta, allowed, out = full_candidate(tmp_path, monkeypatch)
    with pytest.raises(ValueError, match="expected commit"):
        rel.preflight(out, meta=meta, allowed=allowed, mode="validate", expected_commit="c"*64)
    (out / rel.SBOM).write_text("{}")
    with pytest.raises(ValueError, match="SBOM SHA-256 mismatch"):
        rel.preflight(out, meta=meta, allowed=allowed, mode="validate")


def test_collector_rejects_stale_installer_sidecar(tmp_path, monkeypatch):
    meta, allowed, out = full_candidate(tmp_path, monkeypatch)
    incoming = tmp_path / "incoming"
    sidecar = next(incoming.glob("*.manifest.json"))
    evidence = json.loads(sidecar.read_text())
    evidence["commit"] = "c" * 64
    sidecar.write_text(json.dumps(evidence))
    with pytest.raises(ValueError, match="Installer manifest commit mismatch"):
        rel.collect(incoming, tmp_path / "new", meta=meta, allowed=allowed,
                    commit="b"*64, require_all=True)


def test_preflight_rejects_unlisted_candidate_file(tmp_path, monkeypatch):
    meta, allowed, out = full_candidate(tmp_path, monkeypatch)
    (out / "unlisted.txt").touch()
    with pytest.raises(ValueError, match="Unexpected candidate entry"):
        rel.preflight(out, meta=meta, allowed=allowed, mode="validate", require_all=True)


def test_collector_rejects_inconsistent_installer_architecture(tmp_path, monkeypatch):
    meta, allowed, _ = full_candidate(tmp_path, monkeypatch)
    incoming = tmp_path / "incoming"
    sidecar = next(incoming.glob("*.dmg.manifest.json"))
    evidence = json.loads(sidecar.read_text())
    evidence["arch"] = "x86_64"
    sidecar.write_text(json.dumps(evidence))
    out = tmp_path / "invalid"
    with pytest.raises(ValueError, match="Installer manifest arch mismatch"):
        rel.collect(incoming, out, meta=meta, allowed=allowed, commit="b"*64, require_all=True)
    assert not out.exists()


def test_collector_rejects_stale_source_archive(tmp_path, monkeypatch):
    meta, allowed, _ = full_candidate(tmp_path, monkeypatch)
    incoming = tmp_path / "incoming"
    with zipfile.ZipFile(next(incoming.glob("*.zip")), "a") as archive:
        archive.comment = b"a" * 64
    with pytest.raises(ValueError, match="Source archive commit mismatch"):
        rel.collect(incoming, tmp_path / "stale", meta=meta, allowed=allowed, commit="b"*64, require_all=True)


def test_workflow_provenance_requires_same_repository_branch_and_commit():
    from releases.provenance import WORKFLOW, candidate_artifact_id

    commit = "d" * 64
    workflow = {"path": WORKFLOW, "id": 15}
    run = {"id": 500, "workflow_id": 15, "path": WORKFLOW, "repository": {"id": 20},
           "head_repository": {"id": 20}, "status": "completed", "conclusion": "success",
           "event": "workflow_dispatch", "head_branch": "main", "head_sha": commit}
    artifact = {"id": 550, "name": "release-candidate", "expired": False}
    arguments = {"workflow": workflow, "listing": {"total_count": 1, "artifacts": [artifact]},
                 "repository_id": 20, "branch": "main", "commit": commit, "run_id": 500}
    assert candidate_artifact_id(run=run, **arguments) == 550

    for wrong_fields, message in [
        ({"workflow_id": 23}, "release workflow"),
        ({"head_repository": {"id": 21}}, "repository mismatch"),
        ({"head_branch": "feature"}, "branch or commit mismatch"),
        ({"head_sha": "f" * 64}, "branch or commit mismatch"),
        ({"event": "push"}, "complete successfully"),
    ]:
        with pytest.raises(ValueError, match=message):
            candidate_artifact_id(run={**run, **wrong_fields}, **arguments)

    arguments["listing"] = {"total_count": 2, "artifacts": [artifact, artifact]}
    with pytest.raises(ValueError, match="one candidate artifact"):
        candidate_artifact_id(run=run, **arguments)
