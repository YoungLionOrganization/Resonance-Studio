#!/usr/bin/env python3
"""Synchronize stable architecture requirement line ranges in ROADMAP.md."""
import argparse
from pathlib import Path
import re
import sys

ROOT = Path(__file__).resolve().parents[1]
HEADING = re.compile(r"^#{2,6} (\d+(?:\.\d+)+)\s+")
ITEM = re.compile(r"^(\s*- \[([ xX])\] (\d+(?:\.\d+)+) .+?)(?: — \[Architecture L\d+[–-]L\d+\]\(ARCHITECTURE\.md#L\d+-L\d+\))?$")
PREAMBLE = re.compile(r"\[the shared architecture preamble\]\(ARCHITECTURE\.md#L1-L\d+\)")


def synchronize(architecture, roadmap):
    lines = architecture.splitlines()
    headings = [(i, match.group(1)) for i, line in enumerate(lines, 1)
                if (match := HEADING.match(line))]
    if not headings:
        raise ValueError("no numbered architecture requirements")
    ranges = {}
    for index, (start, req) in enumerate(headings):
        if req in ranges:
            raise ValueError(f"duplicate architecture ID: {req}")
        end = headings[index + 1][0] - 1 if index + 1 < len(headings) else len(lines)
        while end > start and not lines[end - 1].strip():
            end -= 1
        ranges[req] = start, end

    states = {}
    output = []
    for line in roadmap.splitlines():
        match = ITEM.fullmatch(line)
        if match:
            prefix, state, req = match.groups()
            if req not in ranges or req in states:
                raise ValueError(f"unknown or duplicate roadmap ID: {req}")
            states[req] = state.lower() == "x"
            start, end = ranges[req]
            line = f"{prefix} — [Architecture L{start}–L{end}](ARCHITECTURE.md#L{start}-L{end})"
        output.append(line)
    if states.keys() != ranges.keys():
        raise ValueError(f"missing roadmap IDs: {sorted(ranges.keys() - states.keys())}")

    children = {key: [] for key in states}
    for req, checked in states.items():
        parts = req.split(".")
        if len(parts) == 2 and parts[1] == "0":
            continue
        parent = parts[0] + ".0" if len(parts) == 2 else ".".join(parts[:-1])
        if parent not in states:
            raise ValueError(f"missing parent for {req}: {parent}")
        children[parent].append(checked)
    for req, flags in children.items():
        if flags and states[req] != all(flags):
            raise ValueError(f"parent checkbox disagrees with children: {req}")

    result = "\n".join(output) + "\n"
    result, count = PREAMBLE.subn(
        f"[the shared architecture preamble](ARCHITECTURE.md#L1-L{headings[0][0]-1})", result
    )
    if count != 1:
        raise ValueError("expected exactly one shared architecture preamble link")
    return result, len(states)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    path = ROOT / "ROADMAP.md"
    try:
        old = path.read_text(encoding="utf-8")
        new, count = synchronize((ROOT / "ARCHITECTURE.md").read_text(encoding="utf-8"), old)
        if args.check and old != new:
            raise ValueError("stale roadmap references; run scripts/sync_roadmap_refs.py")
        if not args.check and old != new:
            path.write_text(new, encoding="utf-8")
        print(f"Verified {count} architecture references.")
        return 0
    except (OSError, ValueError) as exc:
        print(str(exc), file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
