"""Publish this repository to a Hugging Face Docker Space.

Run by the `deploy` job in .github/workflows/ci.yml after every green push to
main. Needs HF_TOKEN (a write token) and HF_SPACE_ID ("user/space-name").
Creates the Space on first run, then mirrors only what the Docker build needs,
plus a Space README carrying the metadata Hugging Face requires.

Run it locally the same way:  HF_TOKEN=... HF_SPACE_ID=user/name python scripts/deploy_space.py
"""
from __future__ import annotations

import os
import shutil
import tempfile
from pathlib import Path

from huggingface_hub import HfApi

REPO_ROOT = Path(__file__).resolve().parent.parent
GITHUB_URL = "https://github.com/Ronitjaiswal1/return-evidence-integrity-engine"

SPACE_README = f"""---
title: Return Evidence Integrity Engine
emoji: 🧾
colorFrom: blue
colorTo: indigo
sdk: docker
app_port: 7860
pinned: false
license: mit
short_description: Risk-scores the photo sent with an e-commerce return claim
---

# Return Evidence Integrity Engine

Checks the photo a customer sends with a return claim: five evidence-integrity
signals feed a transparent risk aggregator that gives an Evidence Integrity
Score, a LOW/MEDIUM/HIGH tier and a recommended action. Click a demo scenario
to run the real pipeline.

Source code, tests and documentation: {GITHUB_URL}

Uploads are kept in a temporary, per-browser workspace and are wiped whenever
the Space restarts. Please upload only demo images.
"""

# Only what the Dockerfile needs.
INCLUDE = ["Dockerfile", ".dockerignore", "LICENSE", "backend", "frontend"]
EXCLUDE_DIRS = {".venv", "venv", "node_modules", "dist", "coverage", "__pycache__", ".pytest_cache"}
# Runtime data under backend/data/ (regenerated at startup) -- but NOT the
# source package backend/app/catalog/, hence matched by parent directory.
EXCLUDE_DATA_DIRS = {"evidence", "catalog"}
EXCLUDE_SUFFIXES = {".db", ".pyc"}


def _ignore(directory: str, names: list[str]) -> set[str]:
    in_data_dir = Path(directory).name == "data"
    return {
        n for n in names
        if n in EXCLUDE_DIRS
        or (in_data_dir and n in EXCLUDE_DATA_DIRS)
        or Path(n).suffix in EXCLUDE_SUFFIXES
        or n == ".env"
    }


def main() -> None:
    token = os.environ["HF_TOKEN"]
    space_id = os.environ["HF_SPACE_ID"]
    api = HfApi(token=token)

    api.create_repo(space_id, repo_type="space", space_sdk="docker", exist_ok=True)

    with tempfile.TemporaryDirectory() as tmp:
        stage = Path(tmp)
        for name in INCLUDE:
            src = REPO_ROOT / name
            if src.is_dir():
                shutil.copytree(src, stage / name, ignore=_ignore)
            elif src.exists():
                shutil.copy2(src, stage / name)
        (stage / "README.md").write_text(SPACE_README, encoding="utf-8")

        commit_sha = os.environ.get("GITHUB_SHA", "local")[:7]
        api.upload_folder(
            repo_id=space_id,
            repo_type="space",
            folder_path=stage,
            commit_message=f"Deploy {commit_sha} from GitHub",
            delete_patterns=["*"],  # mirror: remove files no longer in the repo
        )

    print(f"Deployed to https://huggingface.co/spaces/{space_id}")


if __name__ == "__main__":
    main()
