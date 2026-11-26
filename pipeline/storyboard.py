"""Load and validate storyboard.json: JSON Schema first, then semantic rules."""
from __future__ import annotations

import json
from pathlib import Path

from jsonschema import Draft202012Validator

from .common.config import REPO_ROOT

STORYBOARD = REPO_ROOT / "storyboard.json"
SCHEMA = REPO_ROOT / "schema" / "storyboard.schema.json"


class StoryboardError(ValueError):
    pass


def load(path: Path = STORYBOARD) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def schema_errors(sb: dict) -> list[str]:
    schema = json.loads(SCHEMA.read_text(encoding="utf-8"))
    v = Draft202012Validator(schema)
    return [f"{'/'.join(map(str, e.absolute_path)) or '<root>'}: {e.message}"
            for e in sorted(v.iter_errors(sb), key=lambda e: list(e.absolute_path))]


def semantic_check(sb: dict) -> tuple[list[str], list[str]]:
    """Rules JSON Schema cannot express. Returns (errors, warnings)."""
    errors, warnings = [], []
    ids = [s["id"] for s in sb["shots"]]
    expected = [f"shot_{i:02d}" for i in range(1, len(ids) + 1)]
    if ids != expected:
        errors.append(f"shot ids must be sequential {expected[0]}..{expected[-1]}, got {ids}")
    p = sb["project"]
    if not p["min_duration_s"] <= p["target_duration_s"] <= p["max_duration_s"]:
        errors.append("target_duration_s must lie within min/max")
    planned = sum(s["planned_duration_s"] for s in sb["shots"]) + sb["end_card"]["duration_s"]
    if not p["min_duration_s"] <= planned <= p["max_duration_s"]:
        errors.append(f"planned total {planned}s is outside {p['min_duration_s']}-{p['max_duration_s']}s")
    m = sb["music"]
    for ref in [m["start_shot"], *[c["shot"] for c in m["cues"]]]:
        if ref not in ids:
            errors.append(f"music references unknown shot {ref}")
    if not m["instrumental"]:
        warnings.append("music.instrumental is false: vocals may compete with narration")
    seeds = [s["seed"] for s in sb["shots"]]
    if len(set(seeds)) != len(seeds):
        warnings.append("duplicate shot seeds")
    for s in sb["shots"]:
        if "subtitle_segments" in s:
            if " ".join(s["subtitle_segments"]) != s["subtitle_en"]:
                errors.append(f"{s['id']}: subtitle segments must preserve the approved translation")
        elif len(s["subtitle_en"]) > 2 * 42 + 40:
            warnings.append(f"{s['id']}: subtitle is long ({len(s['subtitle_en'])} chars); will be split into several cues")
    return errors, warnings


def validate(sb: dict) -> list[str]:
    """Raise StoryboardError on any error; return warnings."""
    errs = schema_errors(sb)
    if errs:
        raise StoryboardError("schema: " + "; ".join(errs))
    errs, warns = semantic_check(sb)
    if errs:
        raise StoryboardError("semantic: " + "; ".join(errs))
    return warns
