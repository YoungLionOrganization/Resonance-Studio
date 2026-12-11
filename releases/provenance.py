"""Verify GitHub's candidate workflow and artifact metadata before downloading."""

import argparse
import json
import os
from pathlib import Path
import re
import subprocess

from releases.release import SHA_RE, require

WORKFLOW = ".github/workflows/release.yml"


def candidate_artifact_id(*, workflow: dict, run: dict, listing: dict, repository_id: int,
                          branch: str, commit: str, run_id: int) -> int:
    require(workflow.get("path") == WORKFLOW and run.get("workflow_id") == workflow.get("id"),
            "Candidate run does not belong to the release workflow")
    require(run.get("id") == run_id and str(run.get("path", "")).split("@")[0] == WORKFLOW,
            "Candidate workflow path or run ID mismatch")
    require(run.get("repository", {}).get("id") == repository_id and
            (run.get("head_repository") or {}).get("id") == repository_id,
            "Candidate repository mismatch")
    require(run.get("status") == "completed" and run.get("conclusion") == "success" and
            run.get("event") == "workflow_dispatch", "Candidate workflow did not complete successfully")
    require(run.get("head_branch") == branch and run.get("head_sha") == commit,
            "Candidate branch or commit mismatch")

    artifacts = listing.get("artifacts", [])
    require(listing.get("total_count") == 1 and len(artifacts) == 1, "Expected one candidate artifact")
    artifact = artifacts[0]
    require(artifact.get("name") == "release-candidate" and artifact.get("expired") is False and
            isinstance(artifact.get("id"), int) and artifact["id"] > 0, "Candidate artifact unavailable")
    return artifact["id"]


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("workflow", type=Path)
    parser.add_argument("run", type=Path)
    parser.add_argument("artifacts", type=Path)
    args = parser.parse_args()
    ref = os.environ["GITHUB_REF"]
    require(ref.startswith("refs/heads/"), "Dispatch must use a branch")
    branch = ref.removeprefix("refs/heads/")
    commit = os.environ["CANDIDATE_COMMIT"]
    require(bool(SHA_RE.fullmatch(commit)), "Expected an exact candidate commit")
    require(re.fullmatch(r"[1-9][0-9]*", os.environ["BUILD_RUN_ID"]), "Invalid run ID")
    if os.environ["RELEASE_MODE"] == "publish":
        require(branch == "main", "Publication requires the default release branch")
    subprocess.run(["git", "merge-base", "--is-ancestor", commit, os.environ["GITHUB_SHA"]],
                   check=True)
    artifact = candidate_artifact_id(
        workflow=json.loads(args.workflow.read_text(encoding="utf-8")),
        run=json.loads(args.run.read_text(encoding="utf-8")),
        listing=json.loads(args.artifacts.read_text(encoding="utf-8")),
        repository_id=int(os.environ["GITHUB_REPOSITORY_ID"]), branch=branch,
        commit=commit, run_id=int(os.environ["BUILD_RUN_ID"]),
    )
    print(f"artifact_id={artifact}")


if __name__ == "__main__":
    main()
