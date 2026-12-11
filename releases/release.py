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
import zipfile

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
    return {
        "bomFormat": "CycloneDX",
        "specVersion": "1.5",
        "version": 1,
        "metadata": {
            "component": {
                "type": "application",
                "name": meta["name"],
                "version": meta["version"],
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
            {
                "type": "library",
                "name": "ACE-Step-1.5",
                "version": ace_revision,
            },
            {
                "type": "framework",
                "name": "Qt6",
                "version": "6.x",
            },
        ],
    }


def verify_installer(evidence: dict, item: dict, *, meta: dict, commit: str, ace_revision: str) -> None:
    name = item["name"]
    platform, arch = {
        ".run": ("linux", "x86_64"),
        ".exe": ("win32", "AMD64"),
        ".dmg": ("darwin", "arm64"),
    }[Path(name).suffix]
    expected = {"filename": name, "version": meta["version"], "commit": commit,
                "ace_revision": ace_revision, "flavor": "setup", "backend_mode": "compiled",
                "sha256": item["sha256"], "size_bytes": item["size"], "platform": platform, "arch": arch}
    require(isinstance(evidence, dict), f"Invalid installer manifest: {name}")
    for key, value in expected.items():
        require(evidence.get(key) == value, f"Installer manifest {key} mismatch: {name}")
    compiled = evidence.get("compiled_backend")
    require(isinstance(compiled, dict) and compiled.get("abi") == "cp310-abi3",
            f"Installer ABI mismatch: {name}")
    require(compiled.get("compiler") == "Cython" and
            re.fullmatch(r"[0-9]+(?:\.[0-9]+){2}", str(compiled.get("version"))),
            f"Installer compiler evidence missing or invalid: {name}")
    require(0 < item["size"] < 200 * 1048576, f"Installer size budget exceeded: {name}")


def installer_evidence(path: Path, item: dict, *, meta: dict, commit: str, ace_revision: str) -> dict:
    sidecar = path.with_name(path.name + ".manifest.json")
    checksum = path.with_name(path.name + ".sha256")
    require(sidecar.is_file() and not sidecar.is_symlink(), f"Missing installer manifest: {path.name}")
    require(checksum.is_file() and not checksum.is_symlink(), f"Missing installer checksum: {path.name}")
    evidence = json.loads(sidecar.read_text(encoding="utf-8"))
    verify_installer(evidence, item, meta=meta, commit=commit, ace_revision=ace_revision)
    require(checksum.read_text(encoding="utf-8").strip() == f"{item['sha256']}  {path.name}",
            f"Installer sidecar checksum mismatch: {path.name}")
    return evidence


def source_release_notes(path: Path, *, meta: dict, commit: str) -> bytes:
    prefix = f"{meta['name']}-{meta['tag']}/"
    with zipfile.ZipFile(path) as archive:
        require(archive.comment == commit.encode("ascii"), "Source archive commit mismatch")
        for name in (prefix + "CMakeLists.txt", prefix + "releases/" + meta["notes"]):
            require(archive.namelist().count(name) == 1, f"Missing or duplicate source archive member: {name}")
            require(archive.getinfo(name).file_size <= 1024 * 1024, f"Source archive member too large: {name}")
        cmake = archive.read(prefix + "CMakeLists.txt").decode("utf-8")
        match = re.search(r"project\(\s*YoungLionResonanceStudio\s+VERSION\s+([^\s)]+)", cmake)
        require(match is not None and match.group(1) == meta["version"], "Source archive CMake version mismatch")
        notes = archive.read(prefix + "releases/" + meta["notes"])
        require(bool(notes.decode("utf-8").strip()), "Source archive release notes are empty")
        return notes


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
    require(incoming.is_dir() and not incoming.is_symlink(), f"Incoming artifact directory missing or unsafe: {incoming}")
    require(bool(SHA_RE.fullmatch(ace_revision)), "Invalid ACE revision")
    require(not output.is_symlink() and (not output.exists() or (output.is_dir() and not any(output.iterdir()))),
            "Candidate output must be a new or empty directory")
    installer_names = {name for name in allowed if name.endswith((".run", ".exe", ".dmg"))}
    sidecars = {name + suffix for name in installer_names for suffix in (".sha256", ".manifest.json")}
    discovered = {}
    discovered_sidecars = {}
    for candidate in sorted(incoming.rglob("*")):
        if require_all:
            require(not candidate.is_symlink(), f"Unexpected artifact symlink: {candidate.name}")
            if candidate.is_dir():
                continue
            require(candidate.is_file() and (candidate.name in allowed or candidate.name in sidecars),
                    f"Unexpected incoming artifact: {candidate.name}")
            if candidate.name in sidecars:
                require(candidate.name not in discovered_sidecars, f"Duplicate installer sidecar: {candidate.name}")
                discovered_sidecars[candidate.name] = candidate
        if candidate.name in allowed and candidate.is_file() and not candidate.is_symlink():
            require(candidate.name not in discovered, f"Duplicate asset discovered: {candidate.name}")
            discovered[candidate.name] = candidate
    require(bool(discovered), "No allowlisted assets found in incoming directory")
    if require_all:
        missing = sorted(allowed - set(discovered))
        require(not missing, f"Missing required release assets: {missing}")
        require(set(discovered_sidecars) == sidecars, "Missing installer sidecars")

    assets = []
    checksum_lines = []
    for name in sorted(discovered):
        src = discovered[name]
        size = src.stat().st_size
        require(size > 0, f"Empty asset: {name}")
        digest = sha256_file(src)
        item = {"name": name, "size": size, "sha256": digest}
        if require_all and name in installer_names:
            item["installer"] = installer_evidence(src, item, meta=meta, commit=commit, ace_revision=ace_revision)
        if require_all and name.endswith("-source.zip"):
            source_release_notes(src, meta=meta, commit=commit)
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
    output.mkdir(parents=True, exist_ok=True)
    for name, source in discovered.items():
        shutil.copy2(source, output / name)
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


def preflight(candidate_dir: Path, *, meta: dict, allowed: set[str], mode: str, actor: str = "", expected_commit: str | None = None, require_all: bool = False) -> dict:
    require(mode in ("validate", "publish"), f"Unsupported mode: {mode}")
    require(candidate_dir.is_dir() and not candidate_dir.is_symlink(), "Candidate directory missing or unsafe")
    manifest_path = candidate_dir / MANIFEST
    checksums_path = candidate_dir / CHECKSUMS
    sbom_path = candidate_dir / SBOM
    for path in (manifest_path, checksums_path, sbom_path):
        require(path.is_file() and not path.is_symlink(), f"Missing or unsafe {path.name}")

    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    require(manifest.get("name") == meta["name"] and manifest.get("product") == meta.get("product", meta["name"]),
            "Manifest product mismatch")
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
    expected_files = names | {MANIFEST, CHECKSUMS, SBOM}
    for path in candidate_dir.iterdir():
        require(path.is_file() and not path.is_symlink() and
                (path.name in expected_files or path.name == SIGNATURE),
                f"Unexpected candidate entry: {path.name}")
    if mode == "publish":
        publishers = meta.get("publishers", [])
        require(bool(publishers), "Publication blocked: publishers list in release.json is empty (v0.1.0 is unreleased)")
        require(actor in publishers, f"Publication blocked: actor {actor!r} is not in authorized publishers")
        require(expected_commit is not None, "Publication blocked: expected commit required")
    if require_all or mode == "publish":
        require(names == allowed, f"Missing required release assets: {sorted(allowed - names)}")
        for item in assets:
            name = item["name"]
            if name.endswith((".run", ".exe", ".dmg")):
                verify_installer(item.get("installer"), item, meta=meta, commit=manifest["commit"],
                                 ace_revision=manifest["ace_revision"])
            if name.endswith("-source.zip"):
                source_release_notes(candidate_dir / name, meta=meta, commit=manifest["commit"])
    if mode == "publish":
        verify_signature(candidate_dir)
    return manifest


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
            args.incoming.absolute(),
            args.output.absolute(),
            meta=meta,
            allowed=allowed,
            commit=commit,
            ace_revision=args.ace_revision,
            require_all=args.require_all,
        )
        print(f"Collected candidate manifest: {manifest_path}")
        return 0

    actor = os.environ.get("GITHUB_ACTOR", "")
    manifest = preflight(
        args.candidate.absolute(),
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
    cmd = ["gh", "release", "create", meta["tag"], "--target", manifest["commit"], "--title", meta["title"], "--notes-file", str(notes)]
    if meta["prerelease"]:
        cmd.append("--prerelease")
    cmd.extend(str(args.candidate.resolve() / item["name"]) for item in manifest["assets"])
    cmd.extend(str(args.candidate.resolve() / extra) for extra in (MANIFEST, CHECKSUMS, SBOM, SIGNATURE))
    run_command(*cmd)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
