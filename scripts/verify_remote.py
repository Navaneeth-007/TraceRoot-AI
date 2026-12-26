"""CI read-only GitHub integration against this exact public commit."""

import os

import httpx

from apps.api.diagnosis import TITLES
from apps.api.proof import inputs
from scripts.remediate import REPO, compare_sources

if __name__ == "__main__":
    head = os.environ["GITHUB_SHA"]
    files = {file for case in TITLES for file in inputs(case)}
    with httpx.Client(
        base_url=f"https://api.github.com/repos/{REPO}",
        headers={"Authorization": "Bearer " + os.environ["GITHUB_TOKEN"]},
        timeout=15,
        trust_env=False,
    ) as gh:
        compare_sources(gh, head, files)
        print("GitHub fixture and verifier contents match", head)
