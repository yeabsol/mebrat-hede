"""Radio cut: narration over quiet placeholder music on a black screen (first user test).

- Narration WAVs are placed at the measured timing (no trimming).
- Placeholder music is synthesised locally by FFmpeg (sine-wave pad): copyright-safe.
  It starts at music.start_shot, so shots 1-2 keep the intended silence.
- Music is ducked under the voice with sidechaincompress, then loudnorm to -14 LUFS / -1 dBTP.
- English subtitles are burned in (pipeline/common/subtitles.py) and also written as an .srt file.
"""
from __future__ import annotations

import re
import time
from pathlib import Path

from ..common import manifest as mf
from ..common.cache import canonical_hash
from ..common.config import REPO_ROOT, Settings, resolve_executable
from ..common.media import MediaError, atomic_write_text, decode_check, run_ffmpeg, summarize_video
from ..common.runlog import CACHE_HIT, LOCAL_FFMPEG, log_record
from ..common.subtitles import burn_filter, force_style

STAGE_VERSION = 4  # v4: subtitles burned in (bottom-centre, outlined); no soft track
OUT = REPO_ROOT / "outputs" / "radio_cut"
PAD_EXPR = ("(0.30*sin(2*PI*110*t)+0.22*sin(2*PI*164.81*t)+0.16*sin(2*PI*220*t)"
            "+0.10*sin(2*PI*261.63*t)+0.06*sin(2*PI*329.63*t))*(0.75+0.25*sin(2*PI*0.18*t))")


def _srt_time(t: float) -> str:
    ms = int(round(t * 1000))
    h, ms = divmod(ms, 3_600_000)
    m, ms = divmod(ms, 60_000)
    s, ms = divmod(ms, 1000)
    return f"{h:02d}:{m:02d}:{s:02d},{ms:03d}"


def _wrap(text: str, width: int = 42) -> str:
    words, lines, cur = text.split(), [], ""
    for w in words:
        if cur and len(cur) + 1 + len(w) > width:
            lines.append(cur)
            cur = w
        else:
            cur = f"{cur} {w}".strip()
    lines.append(cur)
    return "\n".join(lines)


def subtitle_cues(text: str, start: float, duration: float, max_chars: int = 84,
                  width: int = 42) -> list[tuple[float, float, str]]:
    """Split into sentence-based cues of <= 2 lines x ~42 chars, timed by character share."""
    parts = [p.strip() for p in re.split(r"(?<=[.!?])\s+", text) if p.strip()]
    chunks: list[str] = []
    for p in parts:
        if chunks and len(chunks[-1]) + 1 + len(p) <= max_chars:
            chunks[-1] += " " + p
        else:
            chunks.append(p)
    def fit(c: str) -> list[str]:
        """Split until every chunk wraps to <= 2 lines: at the comma nearest the middle,
        otherwise at the space nearest the middle."""
        if _wrap(c, width).count("\n") < 2:
            return [c]
        cuts = [i for i, ch in enumerate(c) if ch == ","] or [i - 1 for i, ch in enumerate(c) if ch == " "]
        i = min(cuts, key=lambda k: abs(k - len(c) / 2))
        return fit(c[:i + 1].strip()) + fit(c[i + 1:].strip())

    chunks = [piece for c in chunks for piece in fit(c)]
    total = sum(len(c) for c in chunks)
    cues, t = [], start
    for c in chunks:
        d = duration * len(c) / total
        cues.append((t, t + d, _wrap(c, width)))
        t += d
    return cues


def build_srt(sb: dict, timing: dict, width: int = 42, *, final=False) -> str:
    by_id = {s["id"]: s for s in sb["shots"]}
    out, i = [], 1
    for row in timing["shots"]:
        shot = by_id[row["id"]]
        segments = shot.get("subtitle_segments", [shot["subtitle_en"]])
        length = sum(map(len, segments))
        start = row["narration_start_s"]
        cues = []
        for segment in segments:
            duration = row["narration_duration_s"] * len(segment) / length
            cues.extend(subtitle_cues(segment, start, duration, 2 * width, width))
            start += duration
        if final and cues:
            a, b, txt = cues[-1]
            hold = sb.get("final_caption_holds_s", {}).get(row["id"], 0)
            cues[-1] = a, min(b + hold, row["start_s"] + row["duration_s"]), txt
        for a, b, txt in cues:
            out.append(f"{i}\n{_srt_time(a)} --> {_srt_time(b)}\n{txt}\n")
            i += 1
    return "\n".join(out)


def _ebur128(ffmpeg: str, path: Path) -> dict:
    res = run_ffmpeg(ffmpeg, ["-nostats", "-i", str(path), "-map", "0:a", "-af", "ebur128=peak=true",
                              "-f", "null", "-"])
    tail = res.stderr[res.stderr.rfind("Summary:"):]
    i = re.search(r"I:\s+(-?[\d.]+) LUFS", tail)
    pk = re.search(r"Peak:\s+(-?[\d.]+) dBFS", tail)
    return {"integrated_lufs": float(i.group(1)) if i else None,
            "true_peak_dbfs": float(pk.group(1)) if pk else None}


def run(sb: dict, settings: Settings, run_id: str, timing: dict, narration_items: dict,
        out_dir: Path = OUT, runs_file: Path | None = None) -> dict:
    ff, fp = resolve_executable(settings.ffmpeg_path), resolve_executable(settings.ffprobe_path)
    if not ff or not fp:
        raise MediaError("FFmpeg/FFprobe not found (check FFMPEG_PATH / FFPROBE_PATH)")
    m = sb["music"]
    shots = timing["shots"]
    music_start = next(r["start_s"] for r in shots if r["id"] == m["start_shot"])
    total = timing["total_s"]
    music_dur = round(total - music_start, 3)
    srt = build_srt(sb, timing)
    key = canonical_hash({"v": STAGE_VERSION, "timing": timing, "srt": srt, "pad": PAD_EXPR,
                          "placeholder": m["placeholder"], "ducking": m["ducking"], "subs": force_style("16:9"),
                          "narration": {s["id"]: narration_items[s["id"]]["sha256"] for s in sb["shots"]}})
    out = out_dir / "radio_cut.mp4"
    man_path = out_dir / "manifest.json"
    man = mf.load(man_path)
    if mf.is_valid(man["items"].get("radio_cut"), key, lambda p: summarize_video(fp, p)):
        log_record(runs_file, run_id=run_id, call_type=CACHE_HIT, stage="radio_cut", provider="ffmpeg",
                   operation="radio_cut", status="cache_hit", counts_against_quota=False, output_path=out)
        return {"status": "cached", **man["items"]["radio_cut"]}

    out_dir.mkdir(parents=True, exist_ok=True)
    srt_path = out_dir / "subtitles_en.srt"
    atomic_write_text(srt_path, srt)

    args = ["-y"]
    for s in sb["shots"]:
        args += ["-i", str(REPO_ROOT / narration_items[s["id"]]["path"])]
    n = len(sb["shots"])
    args += ["-f", "lavfi", "-i", f"aevalsrc=exprs='{PAD_EXPR}':s=24000:d={music_dur}",
             "-f", "lavfi", "-i", f"color=c=black:s=1280x720:r=24:d={total}",
             "-i", str(srt_path)]
    d = m["ducking"]
    fc = [f"[{i}:a]aresample=24000,adelay=delays={int(r['narration_start_s'] * 1000)}:all=1[n{i}]"
          for i, r in enumerate(shots)]
    fc.append("".join(f"[n{i}]" for i in range(n)) +
              f"amix=inputs={n}:normalize=0:duration=longest,apad=whole_dur={total},asplit=2[narr][sc]")
    fc.append(f"[{n}:a]volume={m['placeholder']['volume']},lowpass=f=1800,"
              f"afade=t=in:st=0:d=3,afade=t=out:st={max(music_dur - 4, 0)}:d=4,"
              f"adelay=delays={int(music_start * 1000)}:all=1,apad=whole_dur={total}[mus]")
    fc.append(f"[mus][sc]sidechaincompress=threshold={d['threshold']}:ratio={d['ratio']}:"
              f"attack={d['attack_ms']}:release={d['release_ms']}[duck]")
    fc.append("[narr][duck]amix=inputs=2:normalize=0,loudnorm=I=-14:TP=-1.5:LRA=11,"
              "aresample=48000,aformat=channel_layouts=stereo[aout]")
    tmp = out.with_suffix(".partial.mp4")
    srt_rel = srt_path.resolve().relative_to(REPO_ROOT).as_posix()
    fc.append(f"[{n + 1}:v]{burn_filter(srt_rel, '16:9')},format=yuv420p[vout]")
    args += ["-filter_complex", ";".join(fc),
             "-map", "[vout]", "-map", "[aout]",
             "-c:v", "libx264", "-preset", "veryfast", "-tune", "stillimage", "-crf", "28",
             "-pix_fmt", "yuv420p", "-r", "24", "-c:a", "aac", "-b:a", "160k",
             "-t", str(total), "-movflags", "+faststart", str(tmp)]
    t0 = time.perf_counter()
    res = run_ffmpeg(ff, args, timeout_s=600, cwd=REPO_ROOT)
    elapsed = round(time.perf_counter() - t0, 3)
    if res.returncode != 0:
        log_record(runs_file, run_id=run_id, call_type=LOCAL_FFMPEG, stage="radio_cut", provider="ffmpeg",
                   operation="radio_cut", latency_s=elapsed, status="error", error_category="ffmpeg",
                   error_message=res.stderr[-600:], counts_against_quota=False)
        raise MediaError(f"radio cut encode failed: {res.stderr[-600:]}")
    tmp.replace(out)
    loud = _ebur128(ff, out)
    first_pass = dict(loud)
    # Single-pass loudnorm undershoots on speech with long pauses (measured -16.8 LUFS in the
    # first render). Apply one measured linear gain toward -14 LUFS, capped so true peak <= -1.5 dB.
    if loud["integrated_lufs"] is not None and loud["true_peak_dbfs"] is not None:
        gain = min(-14.0 - loud["integrated_lufs"], -1.5 - loud["true_peak_dbfs"])
        if gain > 0.2:
            tmp2 = out.with_suffix(".partial.mp4")
            res2 = run_ffmpeg(ff, ["-y", "-i", str(out), "-map", "0", "-c:v", "copy", "-c:s", "copy",
                                   "-af", f"volume={gain:.2f}dB", "-c:a", "aac", "-b:a", "160k",
                                   "-movflags", "+faststart", str(tmp2)])
            if res2.returncode == 0:
                tmp2.replace(out)
                loud = _ebur128(ff, out)
                loud["gain_applied_db"] = round(gain, 2)
    loud["first_pass"] = first_pass
    elapsed = round(time.perf_counter() - t0, 3)
    probe = summarize_video(fp, out)
    ok, derr = decode_check(ff, out)
    if not ok:
        raise MediaError(f"radio cut does not decode cleanly: {derr}")
    entry = mf.entry_for(out, key, duration_s=probe["duration_s"], probe=probe, loudness=loud,
                         music_start_s=music_start, srt=str(srt_path.relative_to(REPO_ROOT).as_posix()))
    log_record(runs_file, run_id=run_id, call_type=LOCAL_FFMPEG, stage="radio_cut", provider="ffmpeg",
               operation="radio_cut", latency_s=elapsed, status="success", counts_against_quota=False,
               actual_cost_usd=0.0, gpu_minutes=0.0, output_path=out, output_sha256=entry["sha256"],
               params={"music": "synth pad (local)", "music_start_s": music_start, "ducking": d,
                       "loudnorm": "I=-14 TP=-1.5 LRA=11 single-pass"},
               notes=f"duration={probe['duration_s']} loudness={loud}")
    man["items"]["radio_cut"] = entry
    mf.save(man_path, man)
    return {"status": "rendered", **entry, "encode_s": elapsed}
