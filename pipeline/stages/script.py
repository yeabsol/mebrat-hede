"""Script stage: the story is human-authored (creator's brief), so no text-model call.

It extracts the narration and subtitles from storyboard.json into a readable
script and a machine-readable line list, with word/character counts used for
pacing checks. Cached by a hash of those fields.
"""
from __future__ import annotations

import json
from pathlib import Path

from ..common import manifest as mf
from ..common.cache import canonical_hash
from ..common.config import REPO_ROOT
from ..common.media import atomic_write_text
from ..common.runlog import CACHE_HIT, log_record

STAGE_VERSION = 1
OUT = REPO_ROOT / "outputs" / "script"


def run(sb: dict, run_id: str, out_dir: Path = OUT, runs_file: Path | None = None) -> dict:
    lines = [{"id": s["id"], "title": s["title"], "am": s["narration_am"], "en": s["subtitle_en"],
              "am_words": len(s["narration_am"].split()), "en_words": len(s["subtitle_en"].split()),
              "reason": s["reason"]} for s in sb["shots"]]
    key = canonical_hash({"v": STAGE_VERSION, "lines": lines, "title": sb["project"]["title_en"]})
    man_path = out_dir / "manifest.json"
    man = mf.load(man_path)
    if mf.is_valid(man["items"].get("script"), key):
        log_record(runs_file, run_id=run_id, call_type=CACHE_HIT, stage="script", operation="script",
                   status="cache_hit", counts_against_quota=False, output_path=out_dir / "script.md")
        return {"status": "cached", "lines": lines}
    out_dir.mkdir(parents=True, exist_ok=True)
    md = [f"# {sb['project']['title_en']} ({sb['project']['title_am']}): narration script",
          "", "Source: human-authored story brief. No text-generation model was used.", ""]
    for l in lines:
        md += [f"## {l['id']}: {l['title']}", f"- Amharic: {l['am']}", f"- English: {l['en']}",
               f"- Why: {l['reason']}", ""]
    atomic_write_text(out_dir / "lines.json", json.dumps(lines, ensure_ascii=False, indent=2))
    atomic_write_text(out_dir / "script.md", "\n".join(md))
    man["items"]["script"] = mf.entry_for(out_dir / "script.md", key)
    mf.save(man_path, man)
    return {"status": "written", "lines": lines}
