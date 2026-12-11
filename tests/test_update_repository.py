import hashlib
import json
import xml.etree.ElementTree as ET

import pytest

from scripts.verify_update_repository import (
    COMPONENT_PREFIX, COMPONENTS, MANIFEST, PRODUCT, verify_repository,
)

VERSION = "0.1.0"
COMMIT = "b" * 64
ACE = "a" * 40
IDENTITY = dict(version=VERSION, commit=COMMIT, ace_revision=ACE, platform="linux", arch="x86_64")
DATA_ARCHIVE = f"{COMPONENT_PREFIX}mcp/{VERSION}content.7z"


def add_archive(root, relative, content):
    archive = root / relative
    archive.parent.mkdir(parents=True, exist_ok=True)
    archive.write_bytes(content)
    return hashlib.sha1(content, usedforsecurity=False).hexdigest()


def refresh_manifest(root):
    path = root / MANIFEST
    identity = json.loads(path.read_text(encoding="utf-8")) if path.exists() else {
        **IDENTITY, "product": PRODUCT, "flavor": "setup",
        "qualification": "development-unsigned", "backend_mode": "compiled",
    }
    inventory = {}
    for entry in root.rglob("*"):
        if entry.is_file() and entry != path:
            payload = entry.read_bytes()
            inventory[entry.relative_to(root).as_posix()] = {
                "size_bytes": len(payload), "sha256": hashlib.sha256(payload).hexdigest()
            }
    identity["files"] = inventory
    path.write_text(json.dumps(identity), encoding="utf-8")


@pytest.fixture
def repository(tmp_path):
    metadata = "2026-12-11-1445_meta.7z"
    updates = ET.Element("Updates")
    ET.SubElement(updates, "Checksum").text = "true"
    ET.SubElement(updates, "MetadataName").text = metadata
    ET.SubElement(updates, "SHA1").text = add_archive(tmp_path, metadata, b"metadata")
    for name, dependencies in COMPONENTS.items():
        package = ET.SubElement(updates, "PackageUpdate")
        ET.SubElement(package, "Name").text = name
        ET.SubElement(package, "Version").text = VERSION
        ET.SubElement(package, "Dependencies").text = ",".join(sorted(dependencies))
        ET.SubElement(package, "ForcedInstallation").text = str(name != COMPONENT_PREFIX + "mcp").lower()
        ET.SubElement(package, "DownloadableArchives").text = "content.7z"
        ET.SubElement(package, "SHA1").text = add_archive(
            tmp_path, f"{name}/{VERSION}meta.7z", name.encode()
        )
        archive = f"{name}/{VERSION}content.7z"
        checksum = add_archive(tmp_path, archive, b"payload")
        (tmp_path / f"{archive}.sha1").write_text(checksum, encoding="ascii")
    ET.ElementTree(updates).write(tmp_path / "Updates.xml", encoding="utf-8")
    refresh_manifest(tmp_path)
    return tmp_path


def test_verify_repository_checks_platform_and_commit(repository):
    assert verify_repository(repository, **IDENTITY) == 11
    with pytest.raises(ValueError, match="platform"):
        verify_repository(repository, **{**IDENTITY, "platform": "darwin"})
    with pytest.raises(ValueError, match="architecture"):
        verify_repository(repository, **{**IDENTITY, "arch": "arm64"})
    with pytest.raises(ValueError, match="commit"):
        verify_repository(repository, **{**IDENTITY, "commit": "c" * 64})


def test_verify_repository_requires_referenced_archives(repository):
    (repository / DATA_ARCHIVE).unlink()
    refresh_manifest(repository)
    with pytest.raises(ValueError, match="inventory"):
        verify_repository(repository, **IDENTITY)


def test_verify_repository_rejects_extra_manifested_archive(repository):
    (repository / "unused.7z").write_bytes(b"payload")
    refresh_manifest(repository)
    with pytest.raises(ValueError, match="inventory"):
        verify_repository(repository, **IDENTITY)


def test_verify_repository_checks_sha256_and_ifw_sha1(repository):
    (repository / DATA_ARCHIVE).write_bytes(b"changed")
    with pytest.raises(ValueError, match="SHA-256"):
        verify_repository(repository, **IDENTITY)
    refresh_manifest(repository)
    with pytest.raises(ValueError, match="Qt IFW SHA-1"):
        verify_repository(repository, **IDENTITY)


def test_verify_repository_checks_component_dependency_graph(repository):
    updates_path = repository / "Updates.xml"
    updates = ET.parse(updates_path)
    updates.find("PackageUpdate/Dependencies").text = COMPONENT_PREFIX + "mcp"
    updates.write(updates_path, encoding="utf-8")
    refresh_manifest(repository)
    with pytest.raises(ValueError, match="dependencies"):
        verify_repository(repository, **IDENTITY)
