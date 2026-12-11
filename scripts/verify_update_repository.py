"""Verify an unsigned platform-specific Qt IFW setup repository."""

import argparse
import hashlib
import json
from pathlib import Path
import re
import stat
import xml.etree.ElementTree as ET

PRODUCT = "YoungLion Resonance Studio"
COMPONENT_PREFIX = "xyz.younglion.resonancestudio."
COMPONENTS = {
    COMPONENT_PREFIX + "studio": set(),
    COMPONENT_PREFIX + "runtime": {COMPONENT_PREFIX + "studio"},
    COMPONENT_PREFIX + "mcp": {COMPONENT_PREFIX + "studio", COMPONENT_PREFIX + "runtime"},
}
MANIFEST = "repository-manifest.json"
ARCH_NAMES = {"amd64": "x86_64", "aarch64": "arm64"}
MAX_METADATA_BYTES = 1024 * 1024


def canonical_arch(value):
    value = value.lower()
    return ARCH_NAMES.get(value, value)


def read_metadata(path):
    with path.open("rb") as stream:
        content = stream.read(MAX_METADATA_BYTES + 1)
    if len(content) > MAX_METADATA_BYTES:
        raise ValueError(f"IFW metadata exceeds size limit: {path.name}")
    return content


def unique_object(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError(f"Duplicate repository manifest key: {key}")
        result[key] = value
    return result


def is_link(info):
    return stat.S_ISLNK(info.st_mode) or bool(
        getattr(info, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT
    )


def inventory(root):
    if is_link(root.lstat()) or not root.is_dir():
        raise ValueError("Expected a regular repository directory")
    files = {}
    for entry in sorted(root.rglob("*")):
        info = entry.lstat()
        if is_link(info) or not (stat.S_ISREG(info.st_mode) or stat.S_ISDIR(info.st_mode)):
            raise ValueError(f"Unsupported repository entry: {entry.relative_to(root)}")
        if stat.S_ISREG(info.st_mode):
            files[entry.relative_to(root).as_posix()] = info.st_size
    return files


def archive_sha1(xml, tag, *, context):
    digest = xml.findtext(tag, "").strip()
    if not re.fullmatch(r"[0-9a-f]{40}", digest):
        raise ValueError(f"Missing or invalid Qt IFW checksum for {context}")
    return digest


def update_archives(root, version, files):
    updates = ET.fromstring(read_metadata(root / "Updates.xml"))
    if updates.tag != "Updates" or updates.findtext("Checksum") != "true":
        raise ValueError("Expected Qt IFW update metadata with checksums enabled")
    if any(entry.tag not in {"ApplicationName", "ApplicationVersion", "Checksum",
                             "PackageUpdate", "SHA1", "MetadataName"} for entry in updates):
        raise ValueError("Unexpected root entry in Qt IFW update metadata")
    metadata = updates.findtext("MetadataName", "")
    if not re.fullmatch(r"[0-9]{4}(?:-[0-9]{2}){2}-[0-9]{4}_meta\.7z", metadata):
        raise ValueError("Missing or invalid unified Qt IFW metadata archive")
    archives = {metadata: archive_sha1(updates, "SHA1", context=metadata)}
    seen = set()
    for package in updates.findall("PackageUpdate"):
        name = package.findtext("Name", "")
        if name not in COMPONENTS or name in seen:
            raise ValueError(f"Unexpected or duplicate IFW component: {name}")
        seen.add(name)
        if package.findtext("Version") != version:
            raise ValueError(f"Unexpected IFW component version: {name}")
        dependencies = {item.strip() for item in package.findtext("Dependencies", "").split(",")
                        if item.strip()}
        if dependencies != COMPONENTS[name]:
            raise ValueError(f"Unexpected IFW component dependencies: {name}")
        if (package.findtext("ForcedInstallation", "false") == "true") != (name != COMPONENT_PREFIX + "mcp"):
            raise ValueError(f"Unexpected IFW component installation policy: {name}")
        meta = f"{name}/{version}meta.7z"
        archives[meta] = archive_sha1(package, "SHA1", context=meta)
        for archive in map(str.strip, package.findtext("DownloadableArchives", "").split(",")):
            if not re.fullmatch(r"[A-Za-z0-9_.-]+\.7z", archive) or archive == "meta.7z":
                raise ValueError(f"Unexpected IFW data archive name for {name}: {archive}")
            relative = f"{name}/{version}{archive}"
            sidecar = f"{relative}.sha1"
            if relative in archives or sidecar not in files:
                raise ValueError(f"Missing checksum or duplicate IFW archive: {relative}")
            checksum = read_metadata(root / sidecar).decode("ascii").strip()
            if not re.fullmatch(r"[0-9a-f]{40}", checksum):
                raise ValueError(f"Invalid Qt IFW SHA-1 sidecar: {sidecar}")
            archives[relative] = checksum
    if seen != COMPONENTS.keys():
        raise ValueError("Missing one or more required IFW setup components")
    return archives


def verify_repository(root, *, version, commit, ace_revision, platform, arch):
    if not re.fullmatch(r"[0-9]+\.[0-9]+\.[0-9]+", version):
        raise ValueError("Expected a full numeric IFW component version")
    for revision in (commit, ace_revision):
        if not re.fullmatch(r"(?:[a-f0-9]{40}|[a-f0-9]{64})", revision):
            raise ValueError("Expected an immutable full Git commit")
    files = inventory(root)
    manifest = json.loads(read_metadata(root / MANIFEST), object_pairs_hook=unique_object)
    expected = {
        "product": PRODUCT,
        "version": version,
        "commit": commit,
        "ace_revision": ace_revision,
        "platform": platform,
        "flavor": "setup",
        "backend_mode": "compiled",
        "qualification": "development-unsigned",
    }
    for key, value in expected.items():
        if manifest.get(key) != value:
            raise ValueError(f"Unexpected repository {key}: {manifest.get(key)}")
    if canonical_arch(manifest.get("arch", "")) != canonical_arch(arch):
        raise ValueError("Unexpected repository architecture")
    del files[MANIFEST]
    archives = update_archives(root, version, files)
    archive_sidecars = {f"{name}.sha1" for name in archives if "/" in name
                        and not name.endswith(f"/{version}meta.7z")}
    expected_paths = set(archives) | archive_sidecars | {"Updates.xml"}
    if set(files) != expected_paths or set(manifest["files"]) != expected_paths:
        raise ValueError("Unexpected or incomplete IFW archive inventory")
    for relative, size in files.items():
        checksum = hashlib.sha256()
        ifw_checksum = hashlib.sha1(usedforsecurity=False) if relative in archives else None
        with (root / relative).open("rb") as stream:
            for chunk in iter(lambda: stream.read(1024 * 1024), b""):
                checksum.update(chunk)
                if ifw_checksum is not None:
                    ifw_checksum.update(chunk)
        if manifest["files"][relative] != {"size_bytes": size, "sha256": checksum.hexdigest()}:
            raise ValueError(f"Repository SHA-256 or size mismatch: {relative}")
        if ifw_checksum is not None and ifw_checksum.hexdigest() != archives[relative]:
            raise ValueError(f"Qt IFW SHA-1 mismatch: {relative}")
    return len(files)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    parser.add_argument("--version", required=True)
    parser.add_argument("--commit", required=True)
    parser.add_argument("--ace-revision", required=True)
    parser.add_argument("--platform", choices=("linux", "win32", "darwin"), required=True)
    parser.add_argument("--arch", required=True)
    args = parser.parse_args()
    try:
        verified = verify_repository(**vars(args))
    except (OSError, ValueError, ET.ParseError, KeyError, AttributeError, TypeError) as exc:
        parser.exit(1, f"Update repository verification failed: {exc}\n")
    print(f"Verified {verified} Qt IFW repository files for {args.platform}/{args.arch} at {args.commit}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
