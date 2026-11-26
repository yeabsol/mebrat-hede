"""Append-only structured log of every model call and local media operation (runs.jsonl).

Each line is one JSON object. Records are sanitized before writing:
- secrets (if they ever appear in an error message) are redacted,
- absolute paths are made repo-relative or home-relative,
- long strings are truncated, and binary data is never logged.
"""
from __future__ import annotations

import datetime as dt
import hashlib
import json
import os
import re
import uuid
from pathlib import Path
from typing import Any

from .config import REPO_ROOT, SECRET_KEYS

RUNS_FILE = REPO_ROOT / "runs.jsonl"

# call_type values
MODEL_CALL = "model_call"          # a generation request sent to an AI provider
METADATA_CALL = "metadata_call"    # free lookup (e.g. model info); no generation
LOCAL_FFMPEG = "local_ffmpeg"      # deterministic local media operation, not AI
CACHE_HIT = "cache_hit"            # no request sent; existing artifact reused

_SENSITIVE_PARAM_KEYS = {"api_key", "authorization", "token", "headers", "key"}
_MAX_STR = 600


def new_run_id() -> str:
    stamp = dt.datetime.now(dt.timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    return f"{stamp}-{uuid.uuid4().hex[:6]}"


def utc_now() -> str:
    return dt.datetime.now(dt.timezone.utc).isoformat(timespec="milliseconds")


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 16), b""):
            h.update(chunk)
    return h.hexdigest()


def sha256_text(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def rel_path(path: Path | str | None) -> str | None:
    """Repo-relative path with forward slashes; never an absolute user path."""
    if path is None:
        return None
    p = Path(path)
    try:
        return p.resolve().relative_to(REPO_ROOT).as_posix()
    except ValueError:
        return p.name  # outside the repo: keep only the file name


def sanitize_text(text: str) -> str:
    if not text:
        return text
    for name in SECRET_KEYS:
        value = os.getenv(name, "").strip()
        if len(value) >= 6:
            text = text.replace(value, f"<{name}:redacted>")
    text = re.sub(r"(?i)(bearer\s+)[A-Za-z0-9._\-]+", r"\1<redacted>", text)
    text = re.sub(r"(?i)(key=)[A-Za-z0-9._\-]+", r"\1<redacted>", text)
    text = text.replace(str(REPO_ROOT), ".").replace(str(REPO_ROOT).replace("\\", "/"), ".")
    home = str(Path.home())
    text = text.replace(home, "~").replace(home.replace("\\", "/"), "~")
    if len(text) > _MAX_STR:
        text = text[:_MAX_STR] + "...[truncated]"
    return text


def sanitize(value: Any) -> Any:
    if isinstance(value, dict):
        return {
            k: ("<redacted>" if str(k).lower() in _SENSITIVE_PARAM_KEYS else sanitize(v))
            for k, v in value.items()
        }
    if isinstance(value, (list, tuple)):
        return [sanitize(v) for v in value]
    if isinstance(value, bytes):
        return f"<{len(value)} bytes omitted>"
    if isinstance(value, Path):
        return rel_path(value)
    if isinstance(value, str):
        return sanitize_text(value)
    return value


RECORD_FIELDS = (
    "ts", "run_id", "call_type", "stage", "provider", "model", "operation", "params",
    "seed", "attempt", "max_attempts", "counts_against_quota", "latency_s", "status",
    "http_status", "provider_request_id", "usage", "actual_cost_usd",
    "list_price_usd_estimate", "pricing_assumptions", "gpu_minutes", "error_category",
    "error_message", "output_path", "output_sha256", "notes",
)


def log_record(runs_file: Path | None = None, **fields: Any) -> dict:
    """Write one sanitized record. Unknown measurements are stored as null."""
    unknown = set(fields) - set(RECORD_FIELDS)
    if unknown:
        raise ValueError(f"unknown runs.jsonl fields: {sorted(unknown)}")
    record = {k: None for k in RECORD_FIELDS}
    record["ts"] = utc_now()
    record.update(sanitize(fields))
    target = runs_file or RUNS_FILE
    with open(target, "a", encoding="utf-8", newline="\n") as f:
        f.write(json.dumps(record, ensure_ascii=False) + "\n")
    return record


def read_records(runs_file: Path | None = None) -> list[dict]:
    target = runs_file or RUNS_FILE
    if not target.exists():
        return []
    out = []
    with open(target, encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if line:
                try:
                    out.append(json.loads(line))
                except json.JSONDecodeError:
                    continue  # tolerate a damaged line rather than crash the budget guard
    return out
