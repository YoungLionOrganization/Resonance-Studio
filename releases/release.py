"""Validate, collect and preflight YoungLion Resonance Studio release candidates.

Supports both SHA-1 (40-hex) and SHA-256 (64-hex) Git object formats.
Never creates release tags or GitHub Releases unless explicitly invoked in
`publish` mode with `RELEASE_MODE=publish` and an authorized `publishers` entry.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile

RELEASES = Path(__file__).resolve().parent
MANIFEST = "manifest.json"
CHECKSUMS = "SHA256SUMS.txt"
SBOM = "sbom.json"
SIGNATURE = "manifest.json.sig"
TRUSTED_KEYRING = RELEASES / "trusted-release-keys.gpg"
SHA_RE = re.compile(r"(?:[0-9a-f]{40}|[0-9a-f]{64})")


def require(condition: bool, message: str) -> None:
    if not condition:
        raise ValueError(message)


def run_command(*args: str, allow_missing: bool = False) -> str | None:
    result = subprocess.run(args, check=False, text=True, capture_output=True)
    if allow_missing and result.returncode and re.search(r"\bHTTP 404\b", result.stderr):
        return None
    if result.returncode:
        raise ValueError(f"{args[0]} failed: {result.stderr.strip()}")
    return result.stdout


def load_metadata(releases_dir: Path = RELEASES):
    meta = json.loads((releases_dir / "release.json").read_text(encoding="utf-8"))
    require(re.fullmatch(r"[a-z0-9][a-z0-9-]{0,49}", meta["name"]), "Invalid package name")
    require(re.fullmatch(r"(0|[1-9][0-9]*)(\.(0|[1-9][0-9]*)){2}", meta["version"]), "Expected MAJOR.MINOR.PATCH")
    tag_pattern = r"v" + re.escape(meta["version"]) + r"(?:-[0-9A-Za-z]+(?:[.-][0-9A-Za-z]+)*)?"
    require(re.fullmatch(tag_pattern, meta["tag"]), "Tag must match release version")
    require(isinstance(meta["prerelease"], bool), "prerelease must be a boolean")
    require(meta["prerelease"] == ("-" in meta["tag"]), "Tag and prerelease flag disagree")
    require(isinstance(meta["title"], str) and meta["title"].strip(), "Release title is required")
    require(re.fullmatch(r"[A-Za-z0-9._/-]{1,80}", meta["branch"]), "Invalid branch name")

    require(meta["notes"] == f"notes/{meta['tag']}.md", "Use the versioned notes path")
    notes = releases_dir / meta["notes"]
    require(notes.is_file() and notes.read_text(encoding="utf-8").strip(), "Release notes are empty or missing")

    publishers = meta["publishers"]
    require(isinstance(publishers, list), "publishers must be a list")
    for login in publishers:
        require(isinstance(login, str) and re.fullmatch(r"[a-zA-Z0-9-]{1,39}", login), f"Invalid publisher: {login!r}")

    filenames = json.loads((releases_dir / "assets.json").read_text(encoding="utf-8"))
    require(isinstance(filenames, list) and filenames, "Asset allowlist must be a nonempty list")
    allowed = set()
    for template in filenames:
        rendered = template.format(name=meta["name"], tag=meta["tag"], version=meta["version"])
        require(re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]{0,199}", rendered), f"Unsafe asset filename: {rendered}")
        require(rendered not in allowed and rendered not in (MANIFEST, CHECKSUMS, SBOM, SIGNATURE), f"Duplicate/reserved asset: {rendered}")
        allowed.add(rendered)
    return meta, notes, allowed


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def resolve_commit(commit: str | None = None, repo_root: Path | None = None) -> str:
    if commit:
        value = commit.strip().lower()
    elif os.environ.get("GITHUB_SHA"):
        value = os.environ["GITHUB_SHA"].strip().lower()
    else:
        root = str(repo_root or RELEASES.parent)
        out = run_command("git", "-C", root, "rev-parse", "HEAD") or ""
        value = out.strip().lower()
    require(bool(SHA_RE.fullmatch(value)), f"Expected 40-hex SHA-1 or 64-hex SHA-256 commit, got: {value!r}")
    return value


def build_sbom(meta: dict, assets: list[dict], commit: str, ace_revision: str) -> dict:
    ace = {"type": "library", "name": "ACE-Step-1.5", "version": ace_revision}
    # Only this snapshot's LICENSE has been reviewed.
    if ace_revision == "dce621408bee8c31b4fcf4811682eb9359e1bc94":
        ace["licenses"] = [{"license": {"id": "MIT"}}]
    bootstraps = []
    for asset in assets:
        bootstrap = asset.get("installer", {}).get("bootstrap")
        if bootstrap:
            bootstraps.append({
                "type": "application",
                "name": bootstrap["name"],
                "version": bootstrap["version"],
                "hashes": [{"alg": "SHA-256", "content": bootstrap["executable_sha256"]}],
                "properties": [{"name": "younglion:installer", "value": asset["name"]}],
            })
    return {
        "bomFormat": "CycloneDX",
        "specVersion": "1.5",
        "version": 1,
        "metadata": {
            "component": {
                "type": "application",
                "name": meta["name"],
                "version": meta["version"],
                "licenses": [{"license": {"name": "GNU General Public License v3.0"}}],
                "properties": [
                    {"name": "younglion:commit", "value": commit},
                    {"name": "younglion:ace_revision", "value": ace_revision},
                ],
            }
        },
        "components": [
            {
                "type": "application",
                "name": item["name"],
                "version": meta["version"],
                "hashes": [{"alg": "SHA-256", "content": item["sha256"]}],
                "properties": [{"name": "size_bytes", "value": str(item["size"])}],
            }
            for item in assets
        ] + [
            ace,
            *bootstraps,
            {
                "type": "framework",
                "name": "Qt6",
                "version": "6.x",
            },
        ],
    }


def verify_installer_platform(name, evidence):
    targets = {"Linux-x86_64-setup.run": ("linux", {"x86_64", "amd64"}),
               "Windows-AMD64-setup.exe": ("win32", {"amd64", "x86_64"}),
               "Darwin-arm64-setup.dmg": ("darwin", {"arm64", "aarch64"})}
    target = next((v for suffix, v in targets.items() if name.endswith(suffix)), None)
    require(target is not None, f"Unsupported release installer target: {name}")
    require(evidence.get("platform") == target[0] and
            str(evidence.get("arch", "")).lower() in target[1],
            f"Installer platform or architecture mismatch: {name}")


QUALIFICATION_CASES = frozenset(("install", "payload", "bootstrap-python", "cli", "studio", "remove-mcp",
                                  "check-updates", "reinstall-mcp", "upgrade", "purge", "preservation"))


def verify_qualification(evidence):
    report = evidence.get("acceptance")
    require(isinstance(report, dict), "Missing native installer qualification report")
    expected = {"installer": evidence["filename"], "commit": evidence["commit"],
                "platform": evidence["platform"], "arch": evidence["arch"],
                "size_bytes": evidence["size_bytes"], "sha256": evidence["sha256"]}
    require(all(report.get(k) == v for k,v in expected.items()), "Installer qualification identity mismatch")
    require(report.get("schema") == 1 and not report.get("error"), "Installer qualification failed")
    cases = report.get("cases")
    require(isinstance(cases, list) and all(isinstance(c,dict) for c in cases), "Invalid qualification cases")
    names = [c.get("name") for c in cases]
    require(len(names) == len(set(names)) and QUALIFICATION_CASES <= set(names),
            "Missing or duplicate installer qualification cases")
    require(all(c.get("status") == "PASS" for c in cases), "Installer qualification did not pass")
    require(str(report.get("managed_python", "")).startswith("Python 3.12."),
            "Missing managed Python bootstrap evidence")
    require(report.get("studio_probe") == "installed-gui-cli-status",
            "Missing installed GUI session evidence")
    before, after = report.get("cli_sha256_before"), report.get("cli_sha256_after")
    require(report.get("upgrade_kind") == "distinct-cli-payload" and before != after and
            all(isinstance(value, str) and re.fullmatch(r"[a-f0-9]{64}", value) for value in (before, after)),
            "Missing distinct IFW upgrade payload evidence")


def installer_evidence(path, *, meta, commit, ace_revision, digest):
    sidecar = path.with_name(path.name + ".manifest.json")
    checksum = path.with_name(path.name + ".sha256")
    require(sidecar.is_file() and not sidecar.is_symlink(), f"Missing installer manifest: {path.name}")
    require(checksum.is_file() and not checksum.is_symlink(), f"Missing installer checksum: {path.name}")
    evidence = json.loads(sidecar.read_text(encoding="utf-8"))
    expected = {"filename": path.name, "version": meta["version"], "commit": commit,
                "ace_revision": ace_revision, "flavor": "setup", "backend_mode": "compiled",
                "sha256": digest, "size_bytes": path.stat().st_size}
    for key, value in expected.items():
        require(evidence.get(key) == value, f"Installer manifest {key} mismatch: {path.name}")
    verify_installer_platform(path.name, evidence)
    require(evidence.get("compiled_backend", {}).get("abi") == "cp310-abi3",
            f"Installer ABI mismatch: {path.name}")
    require(checksum.read_text(encoding="utf-8").strip() == f"{digest}  {path.name}",
            f"Installer sidecar checksum mismatch: {path.name}")
    require(path.stat().st_size <= 200 * 1048576, f"Installer size budget exceeded: {path.name}")
    report_path = path.with_name(path.name + ".qualification.json")
    require(report_path.is_file() and not report_path.is_symlink(), "Missing native installer qualification report")
    evidence["acceptance"] = json.loads(report_path.read_text(encoding="utf-8"))
    verify_qualification(evidence)
    return evidence


def collect(
    incoming: Path,
    output: Path,
    *,
    meta: dict,
    allowed: set[str],
    commit: str,
    ace_revision: str = "f36ff660abc7b03aba2d88524f42638e2826793b",
    require_all: bool = False,
) -> Path:
    require(incoming.is_dir(), f"Incoming artifact directory not found: {incoming}")
    require(not output.exists() or (output.is_dir() and not output.is_symlink() and not any(output.iterdir())),
            "Candidate output must be a new or empty directory")
    output.mkdir(parents=True, exist_ok=True)
    discovered = {}
    for candidate in sorted(incoming.rglob("*")):
        if not candidate.is_file() or candidate.is_symlink():
            continue
        if candidate.name in allowed:
            require(candidate.name not in discovered, f"Duplicate asset discovered: {candidate.name}")
            discovered[candidate.name] = candidate
    require(bool(discovered), "No allowlisted assets found in incoming directory")
    if require_all:
        missing = sorted(allowed - set(discovered))
        require(not missing, f"Missing required release assets: {missing}")

    assets = []
    checksum_lines = []
    for name in sorted(discovered):
        src = discovered[name]
        size = src.stat().st_size
        require(size > 0, f"Empty asset: {name}")
        digest = sha256_file(src)
        item = {"name": name, "size": size, "sha256": digest}
        if require_all and name.endswith((".run", ".exe", ".dmg")):
            item["installer"] = installer_evidence(src, meta=meta, commit=commit,
                                                   ace_revision=ace_revision, digest=digest)
        dest = output / name
        shutil.copy2(src, dest)
        assets.append(item)
        checksum_lines.append(f"{digest}  {name}")

    manifest = {
        "product": meta.get("product", meta["name"]),
        "name": meta["name"],
        "version": meta["version"],
        "tag": meta["tag"],
        "commit": commit,
        "ace_revision": ace_revision,
        "prerelease": meta["prerelease"],
        "status": "release-candidate-unreleased",
        "assets": assets,
    }
    (output / CHECKSUMS).write_text("\n".join(checksum_lines) + "\n", encoding="utf-8")
    sbom = build_sbom(meta, assets, commit, ace_revision)
    (output / SBOM).write_text(json.dumps(sbom, indent=2) + "\n", encoding="utf-8")
    manifest["sbom_sha256"] = sha256_file(output / SBOM)
    (output / MANIFEST).write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    return output / MANIFEST


def verify_signature(candidate_dir: Path) -> None:
    signature = candidate_dir / SIGNATURE
    require(TRUSTED_KEYRING.is_file() and not TRUSTED_KEYRING.is_symlink(),
            "Publication blocked: approved release verification keyring missing")
    require(signature.is_file() and not signature.is_symlink(),
            "Publication blocked: detached manifest signature missing")
    run_command("gpgv", "--keyring", str(TRUSTED_KEYRING.resolve()),
                str(signature), str(candidate_dir / MANIFEST))


def sign_candidate(candidate_dir: Path, *, meta: dict, allowed: set[str],
                   actor: str, expected_commit: str, fingerprint: str,
                   private_key: str, passphrase: str) -> None:
    """Sign only a complete, independently selected candidate. No publication."""
    require(actor in meta.get("publishers", []), "Signing blocked: actor is not authorized")
    require(bool(expected_commit), "Signing blocked: expected commit required")
    preflight(candidate_dir, meta=meta, allowed=allowed, mode="validate",
              expected_commit=expected_commit, require_all=True)
    require(TRUSTED_KEYRING.is_file() and not TRUSTED_KEYRING.is_symlink(),
            "Signing blocked: approved verification keyring missing")
    require(bool(re.fullmatch(r"(?:[0-9A-F]{40}|[0-9A-F]{64})", fingerprint)),
            "Signing blocked: full uppercase fingerprint required")
    require(bool(private_key.strip()), "Signing blocked: private key missing")
    signature = candidate_dir / SIGNATURE
    require(not signature.exists() and not signature.is_symlink(), "Signature already exists")
    with tempfile.TemporaryDirectory(prefix="resonance-sign-") as directory:
        home = Path(directory)
        home.chmod(0o700)
        command = ["gpg", "--homedir", str(home), "--batch", "--no-tty"]
        imported = subprocess.run(command + ["--import"], input=private_key.encode(),
                                  capture_output=True, check=False, timeout=30)
        require(imported.returncode == 0, "Signing key import failed")
        temporary_signature = home / SIGNATURE
        signed = subprocess.run(command + ["--pinentry-mode", "loopback",
                                "--passphrase-fd", "0", "--local-user", fingerprint,
                                "--output", str(temporary_signature), "--detach-sign",
                                str(candidate_dir / MANIFEST)],
                                input=(passphrase + "\n").encode(), capture_output=True,
                                check=False, timeout=60)
        require(signed.returncode == 0 and temporary_signature.is_file(), "Manifest signing failed")
        # Verify with the independently approved keyring before exposing a signature.
        run_command("gpgv", "--keyring", str(TRUSTED_KEYRING.resolve()),
                    str(temporary_signature), str(candidate_dir / MANIFEST))
        with signature.open("xb") as stream:
            stream.write(temporary_signature.read_bytes())


def preflight(candidate_dir: Path, *, meta: dict, allowed: set[str], mode: str, actor: str = "", expected_commit: str | None = None, require_all: bool = False) -> dict:
    require(mode in ("validate", "publish"), f"Unsupported mode: {mode}")
    if expected_commit is not None:
        require(bool(SHA_RE.fullmatch(expected_commit.lower())), "Invalid expected commit SHA")
    manifest_path = candidate_dir / MANIFEST
    checksums_path = candidate_dir / CHECKSUMS
    sbom_path = candidate_dir / SBOM
    for path in (manifest_path, checksums_path, sbom_path):
        require(path.is_file() and not path.is_symlink(), f"Missing or unsafe {path.name}")

    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    require(manifest.get("name") == meta["name"], "Manifest product mismatch")
    require(manifest.get("prerelease") == meta["prerelease"], "Manifest prerelease mismatch")
    require(manifest.get("status") == "release-candidate-unreleased", "Invalid candidate status")
    require(bool(SHA_RE.fullmatch(manifest.get("ace_revision", ""))), "Manifest ACE revision invalid")
    require(manifest.get("sbom_sha256") == sha256_file(sbom_path), "SBOM SHA-256 mismatch")
    require(manifest.get("version") == meta["version"], "Manifest version mismatch")
    require(manifest.get("tag") == meta["tag"], "Manifest tag mismatch")
    require(bool(SHA_RE.fullmatch(manifest.get("commit", ""))), "Manifest commit SHA invalid")
    if expected_commit:
        require(manifest["commit"] == expected_commit.lower(), "Manifest commit does not match expected commit")

    assets = manifest.get("assets", [])
    require(isinstance(assets, list) and len(assets) > 0, "Manifest contains no assets")
    checksum_map = {}
    for line in checksums_path.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        digest, _, filename = line.partition("  ")
        require(bool(re.fullmatch(r"[0-9a-f]{64}", digest)) and bool(filename), f"Malformed checksum line: {line!r}")
        require(filename in allowed and filename not in checksum_map, "Unexpected or duplicate checksum entry")
        checksum_map[filename] = digest

    names = set()
    for item in assets:
        name = item["name"]
        require(name in allowed and name not in names, f"Unexpected or duplicate asset: {name}")
        names.add(name)
        path = candidate_dir / name
        require(path.is_file() and not path.is_symlink(), f"Missing candidate asset: {name}")
        require(path.stat().st_size == item["size"], f"Size mismatch for {name}")
        actual = sha256_file(path)
        require(actual == item["sha256"], f"SHA-256 mismatch for {name}")
        require(checksum_map.get(name) == actual, f"SHA256SUMS mismatch for {name}")

    require(set(checksum_map) == names, "Checksum inventory differs from manifest")
    if mode == "publish":
        publishers = meta.get("publishers", [])
        require(bool(publishers), "Publication blocked: publishers list in release.json is empty (v0.1.0 is unreleased)")
        require(actor in publishers, f"Publication blocked: actor {actor!r} is not in authorized publishers")
        require(expected_commit is not None, "Publication blocked: expected commit required")
    if require_all or mode == "publish":
        require(names == allowed, f"Missing required release assets: {sorted(allowed - names)}")
        expected_files = names | {MANIFEST, CHECKSUMS, SBOM}
        signature = candidate_dir / SIGNATURE
        if signature.exists() or signature.is_symlink():
            require(signature.is_file() and not signature.is_symlink(), "Unsafe signature file")
            expected_files.add(SIGNATURE)
        require({p.name for p in candidate_dir.iterdir()} == expected_files,
                "Unexpected candidate directory contents")
        for item in assets:
            if item["name"].endswith((".run", ".exe", ".dmg")):
                evidence = item.get("installer", {})
                require(all(evidence.get(k) == v for k, v in {
                    "filename": item["name"], "size_bytes": item["size"], "sha256": item["sha256"],
                    "commit": manifest["commit"], "ace_revision": manifest["ace_revision"],
                    "version": meta["version"], "flavor": "setup", "backend_mode": "compiled"
                }.items()), f"Missing or inconsistent installer evidence: {item['name']}")
                verify_installer_platform(item["name"], evidence)
                verify_qualification(evidence)
                require(evidence.get("compiled_backend", {}).get("abi") == "cp310-abi3",
                        f"Installer ABI mismatch: {item['name']}")
                require(item["size"] <= 200 * 1048576, f"Installer size budget exceeded: {item['name']}")
    if mode == "publish":
        verify_signature(candidate_dir)
    return manifest


def publish_verified_draft(candidate_dir: Path, *, meta: dict, notes: Path,
                           manifest: dict, repository: str, draft_id: str = "") -> None:
    """Called only after authorization and signature verification.

    Never replace an existing tag or release. A failed upload/verification
    leaves an unpublished draft for explicit operator inspection.
    """
    require(bool(re.fullmatch(r"[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+", repository)),
            "Explicit repository is required")
    tag = meta["tag"]
    tag_ref = run_command("gh", "api", f"repos/{repository}/git/ref/tags/{tag}", allow_missing=True)
    require(tag_ref is None, "Release tag already exists; refusing to replace it")
    names = [item["name"] for item in manifest["assets"]] + [MANIFEST, CHECKSUMS, SBOM, SIGNATURE]
    expected = {name: sha256_file(candidate_dir / name) for name in names}
    if draft_id:
        require(bool(re.fullmatch(r"[1-9][0-9]*", draft_id)), "Invalid draft ID")
        draft = json.loads(run_command("gh", "api", f"repos/{repository}/releases/{draft_id}") or "{}")
        require(draft.get("id") == int(draft_id) and draft.get("draft") is True
                and draft.get("author", {}).get("login") in meta["publishers"]
                and draft.get("tag_name") == tag and draft.get("name") == meta["title"]
                and draft.get("prerelease") is meta["prerelease"]
                and draft.get("target_commitish") == manifest["commit"] and draft.get("assets") == [],
                "Expected an empty authorized draft for this exact candidate")
        cmd = ["gh", "release", "upload", tag, "--repo", repository]
    else:
        existing = run_command("gh", "api", "--paginate", f"repos/{repository}/releases?per_page=100",
                               "--jq", ".[].tag_name") or ""
        require(tag not in existing.splitlines(), "Release or draft already exists; inspect it manually")
        cmd = ["gh", "release", "create", tag, "--repo", repository, "--draft",
               "--target", manifest["commit"], "--title", meta["title"], "--notes-file", str(notes)]
        if meta["prerelease"]:
            cmd.append("--prerelease")
    cmd.extend(str(candidate_dir / name) for name in names)
    run_command(*cmd)
    try:
        details = json.loads(run_command("gh", "release", "view", tag, "--repo", repository,
                                         "--json", "isDraft,tagName,targetCommitish,assets") or "{}")
        require(details.get("isDraft") is True and details.get("tagName") == tag
                and details.get("targetCommitish") == manifest["commit"],
                "Draft release identity differs from signed candidate")
        require(sorted(a["name"] for a in details.get("assets", [])) == sorted(names),
                "Draft asset inventory mismatch")
        with tempfile.TemporaryDirectory(prefix="resonance-release-check-") as tmp:
            run_command("gh", "release", "download", tag, "--repo", repository,
                        "--pattern", "*", "--dir", tmp)
            downloaded = Path(tmp)
            require({p.name for p in downloaded.iterdir()} == set(names), "Downloaded draft inventory mismatch")
            for name, digest in expected.items():
                require(sha256_file(downloaded / name) == digest, "Uploaded draft digest mismatch: " + name)
        run_command("gh", "release", "edit", tag, "--repo", repository, "--draft=false")
    except Exception as exc:
        raise RuntimeError("Draft publication did not complete; inspect release state before retrying") from exc


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)

    p_meta = sub.add_parser("metadata")
    p_meta.add_argument("--check-branch", action="store_true")
    p_meta.add_argument("--json", action="store_true")

    p_collect = sub.add_parser("collect")
    p_collect.add_argument("incoming", type=Path)
    p_collect.add_argument("output", type=Path)
    p_collect.add_argument("--commit")
    p_collect.add_argument("--ace-revision", default="f36ff660abc7b03aba2d88524f42638e2826793b")
    p_collect.add_argument("--require-all", action="store_true")

    p_pre = sub.add_parser("preflight")
    p_pre.add_argument("candidate", type=Path)
    p_pre.add_argument("--mode", default=os.environ.get("RELEASE_MODE", "validate"))
    p_pre.add_argument("--commit")
    p_pre.add_argument("--require-all", action="store_true")

    p_sign = sub.add_parser("sign")
    p_sign.add_argument("candidate", type=Path)
    p_sign.add_argument("--commit", required=True)

    p_pub = sub.add_parser("publish")
    p_pub.add_argument("candidate", type=Path)
    p_pub.add_argument("--mode", default=os.environ.get("RELEASE_MODE", "validate"))
    p_pub.add_argument("--commit")

    args = parser.parse_args()
    meta, notes, allowed = load_metadata()

    if args.command == "metadata":
        if args.check_branch and os.environ.get("GITHUB_REF"):
            require(os.environ["GITHUB_REF"] == f"refs/heads/{meta['branch']}", "Not on configured release branch")
        if args.json:
            print(json.dumps({**meta, "assets": sorted(allowed)}, indent=2))
        else:
            print(f"name={meta['name']}")
            print(f"version={meta['version']}")
            print(f"tag={meta['tag']}")
            print(f"prefix={meta['name']}-{meta['tag']}")
        return 0

    if args.command == "collect":
        commit = resolve_commit(args.commit)
        manifest_path = collect(
            args.incoming.resolve(),
            args.output.resolve(),
            meta=meta,
            allowed=allowed,
            commit=commit,
            ace_revision=args.ace_revision,
            require_all=args.require_all,
        )
        print(f"Collected candidate manifest: {manifest_path}")
        return 0

    actor = os.environ.get("GITHUB_ACTOR", "")
    if args.command == "sign":
        sign_candidate(args.candidate.resolve(), meta=meta, allowed=allowed,
                       actor=actor, expected_commit=args.commit,
                       fingerprint=os.environ.get("RESONANCE_SIGNING_FINGERPRINT", ""),
                       private_key=os.environ.get("RESONANCE_SIGNING_PRIVATE_KEY", ""),
                       passphrase=os.environ.get("RESONANCE_SIGNING_PASSPHRASE", ""))
        print("Manifest signed and verified; no publication performed")
        return 0
    manifest = preflight(
        args.candidate.resolve(),
        meta=meta,
        allowed=allowed,
        mode=args.mode,
        actor=actor,
        expected_commit=args.commit,
        require_all=getattr(args, "require_all", False),
    )
    if args.command == "preflight":
        print(f"Preflight OK ({args.mode}) for {meta['tag']} @ {manifest['commit'][:12]}")
        return 0

    require(args.mode == "publish", "publish command requires RELEASE_MODE=publish")
    publish_verified_draft(args.candidate.resolve(), meta=meta, notes=notes, manifest=manifest,
                           repository=os.environ.get("GITHUB_REPOSITORY", ""),
                           draft_id=os.environ.get("RELEASE_DRAFT_ID", ""))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
