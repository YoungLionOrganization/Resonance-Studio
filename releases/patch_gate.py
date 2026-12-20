"""Additional provenance checks for protected maintenance signing and publication."""
import json
import os
from pathlib import Path
import re
import subprocess


def verify(commit, main, maintenance, tag, runs):
    if not re.fullmatch(r"v0\.1\.[1-9][0-9]*", tag):
        raise ValueError("Expected a stable maintenance patch")
    if commit != main or commit != maintenance:
        raise ValueError("Candidate must be the current maintenance and main commit")
    if not any(r["head_sha"] == commit and r["head_branch"] == "main"
               and r["event"] == "push" and r["conclusion"] == "success" for r in runs):
        raise ValueError("Missing successful main push CI for this exact commit")


def main():
    commit = os.environ["CANDIDATE_COMMIT"]
    if commit != os.environ["GITHUB_SHA"]:
        raise ValueError("Dispatch the trusted policy from the candidate commit on main")
    repo = os.environ["GITHUB_REPOSITORY"]

    def api(endpoint):
        return json.loads(subprocess.check_output(["gh", "api", f"repos/{repo}/{endpoint}"]))

    tag = json.loads(Path("releases/release.json").read_text())["tag"]
    runs = api(f"actions/workflows/ci.yml/runs?head_sha={commit}&branch=main&event=push")
    verify(commit, api("commits/main")["sha"], api("commits/maintenance%2F0.1")["sha"],
           tag, runs["workflow_runs"])


if __name__ == "__main__":
    main()
