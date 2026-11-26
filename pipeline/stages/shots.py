"""Moving shots: FFmpeg Ken Burns over each keyframe, per aspect ratio (the documented fallback).

- Wan 2.2 clips are optional; none exist yet, so motion.preferred == "wan" falls back to FFmpeg
  automatically (logged).
- Lighting arc in code: a colour grade per shot (`visual.grade`: cold / dark / candle / room).
Square 1024 masters are centre-cropped to 16:9 or 9:16, upscaled 2x for smooth zoompan.
"""
from __future__ import annotations

import time
from pathlib import Path

from ..common import manifest as mf
from ..common.cache import canonical_hash
from ..common.config import REPO_ROOT, Settings, resolve_executable
from ..common.media import MediaError, run_ffmpeg, summarize_video
from ..common.runlog import CACHE_HIT, LOCAL_FFMPEG, log_record, sha256_file

STAGE_VERSION = 1
OUT = REPO_ROOT / "outputs" / "shots"
ASPECTS = {"16:9": (1920, 1080), "9:16": (1080, 1920)}
FPS = 24
CENTER = "x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)'"
MOTION = {
    "push_in":   "z='1+0.08*on/{n}':" + CENTER,
    "pull_back": "z='1.08-0.08*on/{n}':" + CENTER,
    "hold":      "z='1+0.025*on/{n}':" + CENTER,
    "darken":    "z='1+0.04*on/{n}':" + CENTER,
    "brighten":  "z='1.06-0.06*on/{n}':" + CENTER,
    "pan_right": "z='1.08':x='(iw-iw/zoom)*on/{n}':y='ih/2-(ih/zoom/2)'",
    "pan_left":  "z='1.08':x='(iw-iw/zoom)*(1-on/{n})':y='ih/2-(ih/zoom/2)'",
}
GRADE = {
    "cold":   "colorbalance=rs=-0.08:bs=0.15:bm=0.08,eq=brightness=-0.06:saturation=0.75,vignette=PI/4",
    "dark":   "colorbalance=bs=0.12,eq=brightness='-0.04-0.30*min(t/3,1)':saturation=0.6:eval=frame,vignette=PI/3.5",
    "candle": "colorbalance=rs=0.14:rm=0.06:bs=-0.12:bm=-0.05,eq=brightness=-0.14:gamma=0.85:saturation=1.05,vignette=PI/3.2",
    "room":   "colorbalance=rs=0.05:bs=-0.03,eq=brightness='-0.18+0.18*min(t/1.5,1)':eval=frame,vignette=PI/5",
}


def aspect_dir(aspect: str) -> str:
    return aspect.replace(":", "x")


def source_for(sb: dict, shot: dict, kf_items: dict) -> tuple[Path, str]:
    e = kf_items.get(shot["id"])
    if e and (REPO_ROOT / e["path"]).exists():
        return REPO_ROOT / e["path"], "keyframe"
    raise MediaError(f"{shot['id']}: no keyframe available; run `main.py keyframes`")


def filter_for(aspect: str, motion: str, grade: str, frames: int) -> str:
    w, h = ASPECTS[aspect]
    crop = "crop=iw:iw*9/16" if aspect == "16:9" else "crop=ih*9/16:ih"
    zp = MOTION[motion].format(n=frames)
    return (f"{crop},scale={w * 2}:{h * 2}:flags=lanczos,zoompan={zp}:d={frames}:s={w}x{h}:fps={FPS},"
            f"{GRADE[grade]},noise=alls=5:allf=t,scale=out_range=tv,format=yuv420p")


def visual_durations(sb: dict, timing: dict) -> dict[str, float]:
    """Per-shot visual durations, preserving total timeline while syncing visual cuts to cues."""
    dur = {r["id"]: r["duration_s"] for r in timing["shots"]}
    gc = sb.get("gathering_continuity")
    if gc:
        from_id, to_id = gc["from_shot"], gc["to_shot"]
        if from_id in dur and to_id in dur:
            cut_dur = round(sb["narration"]["lead_in_s"] + gc["offset_in_narration_s"], 1)
            delta = round(dur[from_id] - cut_dur, 1)
            if cut_dur > 0 and dur[to_id] + delta > 0:
                dur[from_id] = cut_dur
                dur[to_id] = round(dur[to_id] + delta, 1)
    return dur


def run(sb: dict, settings: Settings, run_id: str, timing: dict, kf_items: dict, *,
        aspects=("16:9", "9:16"), out_dir: Path = OUT, runs_file: Path | None = None, approved=False) -> dict:
    ff, fp = resolve_executable(settings.ffmpeg_path), resolve_executable(settings.ffprobe_path)
    man_path = out_dir / "manifest.json"
    man = mf.load(man_path)
    dur = visual_durations(sb, timing)
    report = {}
    for aspect in aspects:
        for shot in sb["shots"]:
            sid, item = shot["id"], f"{aspect_dir(aspect)}/{shot['id']}"
            src, origin = source_for(sb, shot, kf_items)
            motion = shot["motion"].get("kenburns", "push_in")
            grade = shot["visual"].get("grade", "candle")
            frames = round(dur[sid] * FPS)
            vf = filter_for(aspect, motion, grade, frames)
            inputs = ["-i", str(src)]
            filters = ["-vf", vf]
            before = kf_items[sid].get("before") if approved else None
            if approved:
                origin, grade = "approved fictional still", "as approved"
                w,h = ASPECTS[aspect]
                side = min(w,h)
                pos = "(iw-iw/zoom)/2"
                ypos = "(ih-ih/zoom)/2"
                upscale = "scale=2160:2160"
                if sid == "shot_01":
                    # Smooth continuous slow zoom-in across all 5 family members without cropping or jitter.
                    upscale = "scale=4320:4320:flags=lanczos,unsharp=5:5:0.35:5:5:0.0"
                    zoom = f"1+0.06*on/{frames}"
                    ypos = "(ih-ih/zoom)*0.60"
                elif sid == "shot_02":
                    # Hold the end framing of shot_01 identically across both sides of the blackout.
                    upscale = "scale=4320:4320:flags=lanczos,unsharp=5:5:0.35:5:5:0.0"
                    zoom = "1.06"
                    ypos = "(ih-ih/zoom)*0.60"
                elif motion.startswith("pan_"):
                    progress = f"on/{frames}" if motion=="pan_right" else f"(1-on/{frames})"
                    pos = f"(iw-iw/zoom)*{progress}"
                    zoom = "1.025"
                else:
                    zoom = f"1.025-0.025*on/{frames}" if motion=="pull_back" else f"1+0.025*on/{frames}"
                vf = (f"{upscale},zoompan=z='{zoom}':x='{pos}':y='{ypos}':"
                      f"d=1:s={side}x{side}:fps={FPS},pad={w}:{h}:(ow-iw)/2:(oh-ih)/2:color=0x11100f,setsar=1")
                inputs = ["-loop","1","-framerate",str(FPS),"-i",str(src)]
                filters = ["-vf",vf]
                if before:
                    pre = REPO_ROOT / before["path"]
                    if sha256_file(pre) != before["sha256"]:
                        raise MediaError(f"{sid}: lighting source hash mismatch")
                    inputs += ["-loop","1","-framerate",str(FPS),"-i",str(pre)]
                    vf = f"[0:v][1:v]overlay=enable='lt(t,{before['duration_s']})',{vf}"
                    filters = ["-filter_complex",vf]
            key = canonical_hash({"v": STAGE_VERSION, "src": sha256_file(src), "vf": vf, "frames": frames})
            if before:
                key = canonical_hash([key,before])
            out = out_dir / aspect_dir(aspect) / f"{sid}.mp4"
            if mf.is_valid(man["items"].get(item), key):
                log_record(runs_file, run_id=run_id, call_type=CACHE_HIT, stage="shots", provider="ffmpeg",
                           operation=item, status="cache_hit", counts_against_quota=False, output_path=out)
                report[item] = "cached"
                continue
            out.parent.mkdir(parents=True, exist_ok=True)
            tmp = out.with_suffix(".partial.mp4")
            t0 = time.perf_counter()
            res = run_ffmpeg(ff, ["-y", *inputs, *filters, "-frames:v", str(frames), "-an",
                                  "-c:v", "libx264", "-preset", "veryfast", "-crf", "18",
                                  "-pix_fmt", "yuv420p", "-r", str(FPS), str(tmp)], timeout_s=900)
            el = round(time.perf_counter() - t0, 3)
            if res.returncode != 0:
                log_record(runs_file, run_id=run_id, call_type=LOCAL_FFMPEG, stage="shots", provider="ffmpeg",
                           operation=item, status="error", latency_s=el, error_category="ffmpeg",
                           error_message=res.stderr[-500:], counts_against_quota=False)
                raise MediaError(f"{item}: {res.stderr[-400:]}")
            tmp.replace(out)
            probe = summarize_video(fp, out)
            note = f"source={origin}"
            if not approved and shot["motion"]["preferred"] == "wan":
                note += "; wan preferred but no Wan clip available -> FFmpeg Ken Burns fallback"
            man["items"][item] = mf.entry_for(out, key, origin=origin, motion=motion, grade=grade,
                                              duration_s=probe["duration_s"])
            mf.save(man_path, man)
            log_record(runs_file, run_id=run_id, call_type=LOCAL_FFMPEG, stage="shots", provider="ffmpeg",
                       operation=item, status="success", latency_s=el, counts_against_quota=False,
                       actual_cost_usd=0.0, gpu_minutes=0.0, output_path=out,
                       output_sha256=man["items"][item]["sha256"],
                       params={"motion": motion, "grade": grade, "frames": frames, "aspect": aspect}, notes=note)
            report[item] = f"rendered ({origin}, {el}s)"
    return report
