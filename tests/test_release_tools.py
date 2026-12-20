import hashlib
import json
from pathlib import Path
import pytest

from releases import release as rel


def test_load_metadata_validates_repo_files():
    meta, notes, allowed = rel.load_metadata()
    assert meta["name"] == "younglion-resonance-studio"
    assert meta["version"] == "0.1.1"
    assert meta["tag"] == "v0.1.1"
    assert meta["publishers"] == ["Cavanshirpro"]
    assert notes.is_file()
    assert "YoungLion-Resonance-Studio-0.1.1-Linux-x86_64-setup.run" in allowed
    assert "younglion-resonance-studio-v0.1.1-source.zip" in allowed


def test_collect_and_preflight_support_sha256_commits_and_sbom(tmp_path):
    meta, _, allowed = rel.load_metadata()
    incoming = tmp_path / "incoming"
    nested = incoming / "linux-artifact"
    nested.mkdir(parents=True)
    asset = nested / "YoungLion-Resonance-Studio-0.1.1-Linux-x86_64-setup.run"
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
    meta["publishers"] = []
    incoming = tmp_path / "in"
    incoming.mkdir()
    (incoming / "younglion-resonance-studio-v0.1.1-source.zip").write_bytes(b"zip")
    out = tmp_path / "cand"
    rel.collect(incoming, out, meta=meta, allowed=allowed, commit="a" * 40)

    with pytest.raises(ValueError, match="publishers list"):
        rel.preflight(out, meta=meta, allowed=allowed, mode="publish", actor="Cavanshirpro")


def full_candidate(tmp_path):
    meta, _, allowed = rel.load_metadata()
    incoming = tmp_path / "incoming"
    incoming.mkdir()
    from scripts import build_installer as bi
    for name in allowed:
        asset = incoming / name
        asset.write_bytes(name.encode())
        if name.endswith((".run", ".exe", ".dmg")):
            bi.write_installer_metadata(asset, version=meta["version"], commit="b"*64,
                ace_revision="f36ff660abc7b03aba2d88524f42638e2826793b", flavor="setup",
                backend_mode="compiled", compiled_info={"abi": "cp310-abi3"})
            # Synthetic fixture represents different native runners.
            sidecar = asset.with_name(asset.name + ".manifest.json")
            evidence = json.loads(sidecar.read_text())
            evidence["platform"], evidence["arch"] = {
                ".run": ("linux", "x86_64"), ".exe": ("win32", "AMD64"),
                ".dmg": ("darwin", "arm64")
            }[asset.suffix]
            sidecar.write_text(json.dumps(evidence))
            report = {"schema":1,"installer":name,"commit":evidence["commit"],
                      "platform":evidence["platform"],"arch":evidence["arch"],
                      "size_bytes":evidence["size_bytes"],"sha256":evidence["sha256"],
                      "studio_probe":"installed-gui-cli-status",
                      "cli_sha256_before":"1"*64,"cli_sha256_after":"2"*64,
                      "upgrade_kind":"distinct-cli-payload","managed_python":"Python 3.12.10",
                      "cases":[{"name":n,"status":"PASS"} for n in sorted(rel.QUALIFICATION_CASES)]}
            asset.with_name(name+".qualification.json").write_text(json.dumps(report))
    out = tmp_path / "candidate"
    rel.collect(incoming, out, meta=meta, allowed=allowed, commit="b"*64, require_all=True)
    return meta, allowed, out


def test_complete_candidate_and_unsigned_publish_rejection(tmp_path, monkeypatch):
    meta, allowed, out = full_candidate(tmp_path)
    rel.preflight(out, meta=meta, allowed=allowed, mode="validate", expected_commit="b"*64, require_all=True)
    meta["publishers"] = ["reviewer"]
    monkeypatch.setattr(rel, "TRUSTED_KEYRING", tmp_path / "absent.gpg")
    with pytest.raises(ValueError, match="expected commit required"):
        rel.preflight(out, meta=meta, allowed=allowed, mode="publish", actor="reviewer")
    with pytest.raises(ValueError, match="keyring missing"):
        rel.preflight(out, meta=meta, allowed=allowed, mode="publish", actor="reviewer", expected_commit="b"*64)


def test_incomplete_candidate_and_duplicate_entries_rejected(tmp_path):
    meta, allowed, out = full_candidate(tmp_path)
    path = out / rel.MANIFEST
    manifest = json.loads(path.read_text())
    removed = manifest["assets"].pop()
    path.write_text(json.dumps(manifest))
    checksums = out / rel.CHECKSUMS
    checksums.write_text("\n".join(line for line in checksums.read_text().splitlines() if not line.endswith("  "+removed["name"])))
    with pytest.raises(ValueError, match="Missing required release assets"):
        rel.preflight(out, meta=meta, allowed=allowed, mode="validate", require_all=True)
    manifest["assets"].append(manifest["assets"][0])
    path.write_text(json.dumps(manifest))
    with pytest.raises(ValueError, match="duplicate asset"):
        rel.preflight(out, meta=meta, allowed=allowed, mode="validate")


def test_sbom_tampering_and_wrong_commit_rejected(tmp_path):
    meta, allowed, out = full_candidate(tmp_path)
    with pytest.raises(ValueError, match="expected commit"):
        rel.preflight(out, meta=meta, allowed=allowed, mode="validate", expected_commit="c"*64)
    (out / rel.SBOM).write_text("{}")
    with pytest.raises(ValueError, match="SBOM SHA-256 mismatch"):
        rel.preflight(out, meta=meta, allowed=allowed, mode="validate")


def test_collector_rejects_stale_installer_sidecar(tmp_path):
    meta, allowed, out = full_candidate(tmp_path)
    incoming = tmp_path / "incoming"
    sidecar = next(incoming.glob("*.manifest.json"))
    evidence = json.loads(sidecar.read_text())
    evidence["commit"] = "c" * 64
    sidecar.write_text(json.dumps(evidence))
    with pytest.raises(ValueError, match="Installer manifest commit mismatch"):
        rel.collect(incoming, tmp_path / "new", meta=meta, allowed=allowed,
                    commit="b"*64, require_all=True)


def test_candidate_identity_independent_of_publisher_policy(tmp_path, monkeypatch):
    meta, allowed, out = full_candidate(tmp_path)
    # Authorization is policy from the trusted checkout, not a new build.
    meta["publishers"] = ["reviewer"]
    monkeypatch.setattr(rel, "verify_signature", lambda *_: None)
    assert rel.preflight(out, meta=meta, allowed=allowed, mode="publish",
                         actor="reviewer", expected_commit="b"*64)["commit"] == "b"*64
    with pytest.raises(ValueError, match="Unexpected candidate directory"):
        (out / "unlisted.txt").write_text("unexpected")
        rel.preflight(out, meta=meta, allowed=allowed, mode="publish",
                      actor="reviewer", expected_commit="b"*64)


def test_real_manifest_signature_and_tampering(tmp_path, monkeypatch):
    import shutil
    import subprocess
    # The protected production signing job runs on Ubuntu. Keep a genuine
    # cryptographic integration test on that host; other platforms exercise
    # all format, authorization, integrity and negative preflight tests.
    import sys
    if sys.platform != "linux":
        pytest.skip("Real GnuPG integration is qualified on the Linux signing host")
    if not shutil.which("gpg") or not shutil.which("gpgv"):
        pytest.fail("GnuPG tools required on Linux signing test host")
    meta, allowed, out = full_candidate(tmp_path)
    meta["publishers"] = ["reviewer"]
    home = tmp_path / "test-gnupg"
    home.mkdir(mode=0o700)
    cmd = ["gpg", "--homedir", str(home), "--batch", "--no-tty"]
    subprocess.run(cmd + ["--pinentry-mode", "loopback", "--passphrase", "",
                          "--quick-generate-key", "Test only <test@example.invalid>",
                          "ed25519", "sign", "1d"], check=True, capture_output=True)
    listing = subprocess.check_output(cmd + ["--with-colons", "--list-secret-keys"], text=True)
    fingerprint = next(line.split(":")[9] for line in listing.splitlines() if line.startswith("fpr:"))
    private = subprocess.check_output(cmd + ["--armor", "--export-secret-keys", fingerprint], text=True)
    keyring = tmp_path / "test-only.gpg"
    keyring.write_bytes(subprocess.check_output(cmd + ["--export", fingerprint]))
    monkeypatch.setattr(rel, "TRUSTED_KEYRING", keyring)
    with pytest.raises(ValueError, match="not authorized"):
        rel.sign_candidate(out, meta=meta, allowed=allowed, actor="other",
                           expected_commit="b"*64, fingerprint=fingerprint,
                           private_key=private, passphrase="")
    rel.sign_candidate(out, meta=meta, allowed=allowed, actor="reviewer",
                       expected_commit="b"*64, fingerprint=fingerprint,
                       private_key=private, passphrase="")
    rel.preflight(out, meta=meta, allowed=allowed, mode="publish",
                  actor="reviewer", expected_commit="b"*64)
    manifest = out / rel.MANIFEST
    manifest.write_text(manifest.read_text() + "\n")
    with pytest.raises(ValueError, match="gpgv failed"):
        rel.preflight(out, meta=meta, allowed=allowed, mode="publish",
                      actor="reviewer", expected_commit="b"*64)


def test_collector_rejects_wrong_native_target(tmp_path):
    meta, allowed, out = full_candidate(tmp_path)
    incoming = tmp_path / "incoming"
    sidecar = next(incoming.glob("*.run.manifest.json"))
    evidence = json.loads(sidecar.read_text())
    evidence["arch"] = "arm64"
    sidecar.write_text(json.dumps(evidence))
    with pytest.raises(ValueError, match="platform or architecture mismatch"):
        rel.collect(incoming, tmp_path / "wrong", meta=meta, allowed=allowed,
                    commit="b"*64, require_all=True)


def test_publish_draft_rejects_existing_tag(tmp_path, monkeypatch):
    meta, _, out = full_candidate(tmp_path)
    calls = []
    def fake(*args, **kwargs):
        calls.append(args)
        return "{}"
    monkeypatch.setattr(rel, "run_command", fake)
    with pytest.raises(ValueError, match="tag already exists"):
        rel.publish_verified_draft(out, meta=meta, notes=tmp_path/"notes",
            manifest=json.loads((out/rel.MANIFEST).read_text()), repository="Owner/Repo")
    assert len(calls) == 1


def test_publish_draft_checks_downloaded_bytes_before_activation(tmp_path, monkeypatch):
    import shutil
    meta, _, out = full_candidate(tmp_path)
    (out / rel.SIGNATURE).write_bytes(b"signature fixture")
    manifest = json.loads((out / rel.MANIFEST).read_text())
    names = [item["name"] for item in manifest["assets"]] + [rel.MANIFEST, rel.CHECKSUMS, rel.SBOM, rel.SIGNATURE]
    calls = []
    def fake(*args, **kwargs):
        calls.append(args)
        if args[:2] == ("gh", "api"):
            return None if "/git/ref/" in args[-1] else ""
        if args[2] == "view":
            return json.dumps({"isDraft":True,"tagName":meta["tag"],
                "targetCommitish":manifest["commit"],"assets":[{"name":n} for n in names]})
        if args[2] == "download":
            destination = Path(args[args.index("--dir")+1])
            for name in names:
                shutil.copyfile(out / name, destination / name)
            (destination / rel.MANIFEST).write_text("corrupt")
        return ""
    monkeypatch.setattr(rel, "run_command", fake)
    with pytest.raises(RuntimeError, match="inspect release state"):
        rel.publish_verified_draft(out, meta=meta, notes=tmp_path/"notes",
            manifest=manifest, repository="Owner/Repo")
    assert any(call[:3] == ("gh","release","create") and "--draft" in call for call in calls)
    assert not any(call[:3] == ("gh","release","edit") for call in calls)


def test_release_rejects_failed_native_installer_qualification(tmp_path):
    meta, allowed, out = full_candidate(tmp_path)
    path = next((tmp_path/"incoming").glob("*.qualification.json"))
    report = json.loads(path.read_text())
    report["cases"][0]["status"] = "FAIL"
    path.write_text(json.dumps(report))
    with pytest.raises(ValueError,match="qualification did not pass"):
        rel.collect(tmp_path/"incoming",tmp_path/"bad",meta=meta,allowed=allowed,
                    commit="b"*64,require_all=True)


@pytest.mark.parametrize("field, value, reason", [
    ("studio_probe", "smoke", "installed GUI"),
    ("upgrade_kind", "synthetic-component-version", "distinct IFW"),
    ("cli_sha256_after", "1" * 64, "distinct IFW"),
    ("cli_sha256_before", None, "distinct IFW"),
])
def test_collection_requires_live_gui_and_replaced_cli(tmp_path, field, value, reason):
    meta, allowed, _ = full_candidate(tmp_path)
    path = next((tmp_path / "incoming").glob("*.qualification.json"))
    report = json.loads(path.read_text())
    report[field] = value
    path.write_text(json.dumps(report))
    with pytest.raises(ValueError, match=reason):
        rel.collect(tmp_path / "incoming", tmp_path / "bad", meta=meta, allowed=allowed,
                    commit="b" * 64, require_all=True)


def test_sbom_records_licenses_and_platform_bootstrap():
    meta, _, _ = rel.load_metadata()
    ace = "dce621408bee8c31b4fcf4811682eb9359e1bc94"
    asset = {"name": "linux.run", "size": 42, "sha256": "1" * 64,
             "installer": {"bootstrap": {"name": "uv", "version": "0.9.18",
                                          "executable_sha256": "2" * 64}}}
    bom = rel.build_sbom(meta, [asset], "3" * 64, ace)
    assert bom["metadata"]["component"]["licenses"][0]["license"]["name"] == "GNU General Public License v3.0"
    components = {item["name"]: item for item in bom["components"]}
    assert components["ACE-Step-1.5"]["licenses"] == [{"license": {"id": "MIT"}}]
    assert components["uv"]["version"] == "0.9.18"
    assert components["uv"]["hashes"] == [{"alg": "SHA-256", "content": "2" * 64}]
    assert components["uv"]["properties"] == [{"name": "younglion:installer", "value": "linux.run"}]
    unknown = rel.build_sbom(meta, [], "3" * 64, "4" * 40)
    assert all("licenses" not in item for item in unknown["components"])


@pytest.mark.parametrize("change", [{}, {"draft": False}, {"assets": [{"name": "old"}]},
    {"target_commitish": "unknown"}, {"tag_name": "other"}, {"author": {"login": "other"}}])
def test_resume_only_selected_empty_draft(tmp_path, monkeypatch, change):
    import shutil
    meta, _, out = full_candidate(tmp_path)
    (out / rel.SIGNATURE).write_bytes(b"fixture")
    manifest = json.loads((out / rel.MANIFEST).read_text())
    draft = dict(id=42, draft=True, tag_name=meta["tag"], target_commitish=manifest["commit"],
                 assets=[], author={"login": meta["publishers"][0]}, prerelease=False, name=meta["title"])
    draft.update(change)
    calls = []
    def fake(*args, **kwargs):
        calls.append(args)
        if args[1] == "api":
            if "/git/ref/" in args[-1]:
                return None
            assert args[-1].endswith("/releases/42")
            return json.dumps(draft)
        if args[2] == "view":
            return json.dumps(dict(isDraft=True, tagName=meta["tag"], targetCommitish=manifest["commit"],
                                   assets=[{"name": p.name} for p in out.iterdir()]))
        if args[2] == "download":
            shutil.copytree(out, args[args.index("--dir")+1], dirs_exist_ok=True)
        return ""
    monkeypatch.setattr(rel, "run_command", fake)
    def resume():
        rel.publish_verified_draft(out, meta=meta, notes=tmp_path/"notes", manifest=manifest,
                                   repository="Owner/Repo", draft_id="42")
    if change:
        with pytest.raises(ValueError, match="draft"):
            resume()
        assert all(args[1] == "api" for args in calls)
    else:
        resume()
        assert [args[2] for args in calls if args[1] == "release"] == ["upload", "view", "download", "edit"]
        assert not any("--clobber" in args for args in calls)
