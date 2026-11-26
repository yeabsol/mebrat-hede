"""Heritage Studio CLI.

PowerShell (repo root):
    .\\.venv\\Scripts\\python.exe main.py validate
    .\\.venv\\Scripts\\python.exe main.py script
    .\\.venv\\Scripts\\python.exe main.py narration [--shot shot_07]
    .\\.venv\\Scripts\\python.exe main.py radio-cut          # validates, narrates (cached), times, renders
"""
from __future__ import annotations

import argparse
import json
import sys

from pipeline import storyboard
from pipeline.common import manifest as mf
from pipeline.common.config import ConfigError, REPO_ROOT, load_settings
from pipeline.common.media import MediaError, atomic_write_text
from pipeline.common.runlog import new_run_id, sha256_file
from pipeline import merge_colab
from pipeline.stages import assemble, keyframes, narration, radio_cut, script, shots, timing


def _validate() -> dict:
    sb = storyboard.load()
    for w in storyboard.validate(sb):
        print("warning:", w)
    print(f"storyboard OK: {len(sb['shots'])} shots, planned "
          f"{sum(s['planned_duration_s'] for s in sb['shots']) + sb['end_card']['duration_s']}s")
    return sb


def _timing(sb: dict) -> tuple[dict, dict]:
    items = mf.load(narration.OUT / "manifest.json")["items"]
    t = timing.compute(sb, items)
    timing.OUT.mkdir(parents=True, exist_ok=True)
    atomic_write_text(timing.OUT / "timing.json", json.dumps(t, indent=2))
    for r in t["shots"]:
        print(f"  {r['id']}: narration {r['narration_duration_s']:5.2f}s  shot {r['duration_s']:5.1f}s"
              f"  (planned {r['planned_duration_s']}s, +{r['extended_by_s']}s)")
    print(f"  end card {t['end_card_duration_s']}s -> total {t['total_s']}s")
    return t, items


def main(argv=None) -> int:
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except AttributeError:
        pass
    ap = argparse.ArgumentParser(prog="main.py", description="Heritage Studio pipeline")
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("validate", help="schema + semantic validation of storyboard.json")
    sub.add_parser("script", help="extract the authored narration script (no API call)")
    p = sub.add_parser("narration", help="generate/reuse narration WAVs (cached per shot)")
    p.add_argument("--shot", help="only this shot, e.g. shot_07")
    p.add_argument("--max-attempts", type=int, help="cap TTS attempts per line (1 = no retry)")
    sub.add_parser("timing", help="compute shot timings from measured narration")
    k = sub.add_parser("keyframes", help="fictional cast and storyboard keyframes")
    k.add_argument("--shot", help="only this shot")
    sub.add_parser("radio-cut", help="validate, script, narration, timing, then render the radio cut")
    sub.add_parser("merge-colab", help="merge outputs/music/**/colab_runs.jsonl into runs.jsonl (dedup)")
    sub.add_parser("shots", help="FFmpeg moving shots for both aspect ratios")
    sub.add_parser("assemble", help="mix + both final exports")
    film = sub.add_parser("film", help="validate, script, narration, timing, shots, assemble")
    film.add_argument("--approved", action="store_true", help="replay packaged frames and narration offline")
    a = ap.parse_args(argv)
    run_id = new_run_id()
    try:
        sb = _validate()
        if a.cmd == "validate":
            return 0
        settings = load_settings()
        if a.cmd == "merge-colab":
            print(merge_colab.merge(merge_colab.default_files()))
            return 0
        if a.cmd in ("script", "radio-cut", "film"):
            print("script:", script.run(sb, run_id)["status"])
        approved = getattr(a, "approved", False)
        if approved:
            kf = mf.load(REPO_ROOT / "outputs/approved/frames.json")["items"]
            audio = mf.load(narration.OUT / "manifest.json")["items"]
            for shot in sb["shots"]:
                sid = shot["id"]
                frame = kf.get(sid, {})
                path = REPO_ROOT / frame.get("path", "")
                if not path.is_file() or sha256_file(path) != frame.get("sha256"):
                    raise MediaError(f"Missing or changed approved frame for {sid}")
                if not mf.is_valid(audio.get(sid), narration.shot_key(sb, shot)):
                    raise MediaError(f"Missing or stale approved narration for {sid}")
        if a.cmd in ("narration", "radio-cut", "film") and not approved:
            rep = narration.run(sb, settings, run_id, only=getattr(a, "shot", None),
                                max_attempts=getattr(a, "max_attempts", None))
            for sid, r in rep.items():
                print(f"narration {sid}: {r['status']} ({r.get('duration_s')}s)")
        if a.cmd in ("timing", "radio-cut", "shots", "assemble", "film"):
            t, items = _timing(sb)
        if a.cmd == "keyframes":
            from pipeline.visual_review import run as generate_review
            generate_review(a.shot)
            return 0
        if a.cmd in ("shots", "assemble", "film"):
            from pipeline.visual_review import OUT, run as generate_review
            if not approved:
                if a.cmd == "film":
                    generate_review()
                kf = mf.load(OUT / "review_frames.json")["items"]
            for item, r in shots.run(sb, settings, run_id, t, kf, approved=approved).items():
                print(f"shots {item}: {r}")
        if a.cmd in ("assemble", "film"):
            sh = mf.load(shots.OUT / "manifest.json")["items"]
            rep = assemble.run(sb, settings, run_id, t, items, sh)
            print("mix loudness:", rep["mix"].get("loudness"))
            for ad in ("16x9", "9x16"):
                r = rep[ad]
                print(f"export {ad}: {r['path']} {r['probe']['width']}x{r['probe']['height']} "
                      f"{r['probe']['duration_s']}s loudness {r['loudness']}")
        if a.cmd == "radio-cut":
            r = radio_cut.run(sb, settings, run_id, t, items)
            print(f"radio cut: {r['status']} -> {r['path']} ({r['duration_s']}s, loudness {r.get('loudness')})")
        return 0
    except (storyboard.StoryboardError, ConfigError, narration.NarrationError,
            timing.TimingError, MediaError, keyframes.KeyframeError) as e:
        print("ERROR:", e)
        return 1


if __name__ == "__main__":
    sys.exit(main())
