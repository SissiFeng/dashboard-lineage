"""Utilities for fetching remote source files."""
from __future__ import annotations

import logging
from pathlib import Path

import requests

logger = logging.getLogger(__name__)

_GITHUB_RAW = "https://raw.githubusercontent.com/{repo}/{branch}/{path}"


def fetch_github_file(repo: str, branch: str, path: str) -> str:
    """Fetch a file from a public GitHub repo via raw content URL."""
    url = _GITHUB_RAW.format(repo=repo, branch=branch, path=path)
    logger.debug("Fetching %s", url)
    response = requests.get(url, timeout=30)
    response.raise_for_status()
    return response.text


def fetch_local_file(base_path: str, relative_path: str) -> str:
    """Read a file from the local filesystem."""
    full_path = Path(base_path) / relative_path
    return full_path.read_text(encoding="utf-8")


def fetch_file(source_config: dict[str, str], relative_path: str) -> str:
    """Dispatch to GitHub or local fetch based on source_config['type']."""
    source_type = source_config.get("type", "github")
    if source_type == "github":
        return fetch_github_file(
            repo=source_config["repo"],
            branch=source_config.get("branch", "main"),
            path=relative_path,
        )
    elif source_type == "local":
        return fetch_local_file(source_config["base_path"], relative_path)
    else:
        raise ValueError(f"Unknown source type: {source_type!r}")
