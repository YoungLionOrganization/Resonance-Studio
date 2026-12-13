"""Architecture and roadmap reference contracts (no Qt or inference required)."""
import importlib.util
from pathlib import Path
import re
import subprocess
import sys

import pytest

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts" / "sync_roadmap_refs.py"
spec = importlib.util.spec_from_file_location("roadmap_refs", SCRIPT)
sync = importlib.util.module_from_spec(spec)
spec.loader.exec_module(sync)

ARCH = "# Architecture\n\n## 1.0 Parent\n\nContract\n\n### 1.1 Child\n\nAcceptance\n"
ROAD = (
    "[the shared architecture preamble](ARCHITECTURE.md#L1-L1)\n"
    "- [ ] 1.0 Parent — [Architecture L1–L1](ARCHITECTURE.md#L1-L1)\n"
    "  - [ ] 1.1 Child — [Architecture L1–L1](ARCHITECTURE.md#L1-L1)\n"
)


def test_repository_references_are_current():
    result = subprocess.run([sys.executable, str(SCRIPT), "--check"],
                            capture_output=True, text=True)
    assert result.returncode == 0, result.stderr


def test_cli_repairs_stale_repository_ranges(tmp_path):
    script = tmp_path / "scripts" / SCRIPT.name
    script.parent.mkdir()
    script.write_bytes(SCRIPT.read_bytes())
    (tmp_path / "ARCHITECTURE.md").write_bytes((ROOT / "ARCHITECTURE.md").read_bytes())
    roadmap = tmp_path / "ROADMAP.md"
    current = (ROOT / "ROADMAP.md").read_text(encoding="utf-8")
    stale = re.sub(r"(ARCHITECTURE\.md#L\d+-L)\d+", r"\g<1>0", current)
    assert stale != current
    roadmap.write_text(stale, encoding="utf-8")
    command = [sys.executable, str(script)]
    subprocess.run(command, check=True)
    subprocess.run([*command, "--check"], check=True)
    assert roadmap.read_text(encoding="utf-8") == current


def test_sync_exact_ranges_and_idempotence():
    output, count = sync.synchronize(ARCH, ROAD)
    assert count == 2
    assert "ARCHITECTURE.md#L1-L2" in output
    assert "ARCHITECTURE.md#L3-L5" in output
    assert "ARCHITECTURE.md#L7-L9" in output
    assert sync.synchronize(ARCH, output) == (output, 2)


@pytest.mark.parametrize("road, error", [
    (ROAD.replace("- [ ] 1.0", "- [x] 1.0"), "parent checkbox"),
    (ROAD.replace("- [ ] 1.1", "- [x] 1.1"), "parent checkbox"),
    (ROAD.replace("1.1 Child", "1.2 Child"), "unknown or duplicate"),
    (ROAD + ROAD.splitlines()[-1] + "\n", "unknown or duplicate"),
    ("\n".join(ROAD.splitlines()[:-1]) + "\n", "missing roadmap IDs"),
    (ROAD.split("\n", 1)[1], "shared architecture preamble"),
])
def test_reject_invalid_roadmap(road, error):
    with pytest.raises(ValueError, match=error):
        sync.synchronize(ARCH, road)


def test_reject_duplicate_architecture_id():
    with pytest.raises(ValueError, match="duplicate architecture ID"):
        sync.synchronize(ARCH + "\n### 1.1 Again\n", ROAD)
