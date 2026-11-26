"""Per-stage manifests: the record that makes caching and selective regeneration work.

A manifest maps item ids (e.g. shot ids) to {cache_key, path, sha256, ...}. It is
written atomically and only AFTER the artifact it describes, so a crash can never
leave a manifest pointing at a half-written file.
"""
from __future__ import annotations

import json
from pathlib import Path
from typing import Callable

from .config import REPO_ROOT
from .media import atomic_write_text
from .runlog import rel_path, sha256_file


def load(path: Path) -> dict:
    if not path.exists():
        return {"items": {}}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError:
        return {"items": {}}  # damaged manifest = everything regenerates (safe default)
    data.setdefault("items", {})
    return data


def save(path: Path, data: dict) -> None:
    atomic_write_text(path, json.dumps(data, ensure_ascii=False, indent=2))


def _store_path(path: Path) -> str:
    """Repo-relative inside the repo; absolute only for out-of-repo paths (tests' tmp dirs)."""
    try:
        path.resolve().relative_to(REPO_ROOT)
        return rel_path(path)
    except ValueError:
        return path.resolve().as_posix()


def entry_for(path: Path, cache_key: str, **extra) -> dict:
    return {"cache_key": cache_key, "path": _store_path(path), "sha256": sha256_file(path), **extra}


def is_valid(entry: dict | None, cache_key: str, validator: Callable[[Path], object] | None = None,
             root: Path = REPO_ROOT) -> bool:
    """Cache hit only if key matches, file exists, hash matches and the media check passes."""
    if not entry or entry.get("cache_key") != cache_key:
        return False
    p = root / entry["path"]
    if not p.exists() or sha256_file(p) != entry.get("sha256"):
        return False
    if validator:
        try:
            validator(p)
        except Exception:  # noqa: BLE001
            return False
    return True
