"""Final assembly: one audio mix shared by both exports, then per-aspect video.

Audio (outputs/final/mix.wav):
- narration at measured timing;
- selected ACE-Step score (hash-verified), from music.start_shot, ducked under the voice
  (sidechaincompress), softened in Shot 07, gently swelling after the last words of Shot 08,
  fading through the end card;
- subtle procedural SFX (synthesised in FFmpeg, copyright-safe): room hum (shot 01, stops at the
  power cut), electrical click (shot 02), match strike (shot 04), room tone (shot 05),
  light-switch click (shot 08). Laughter (shot 06) is NOT synthesised (would sound fake);
- loudnorm to -14 LUFS, then one measured gain correction (true peak <= -1.5 dB).
Video: shot clips + end card concatenated, English subtitles burned (shared style module).
"""
from __future__ import annotations

import json
import time
from pathlib import Path

from ..common import manifest as mf
from ..common.cache import canonical_hash
from ..common.config import REPO_ROOT, Settings, resolve_executable
from ..common.media import MediaError, atomic_write_text, decode_check, run_ffmpeg, summarize_video
from ..common.runlog import CACHE_HIT, LOCAL_FFMPEG, log_record, sha256_file
from ..common.subtitles import burn_filter, force_style
from .radio_cut import _ebur128, build_srt
from .shots import ASPECTS, FPS, aspect_dir

STAGE_VERSION = 1
OUT = REPO_ROOT / "outputs" / "final"
WRAP = {"16:9": 42, "9:16": 30}
CLICK = "0.5*exp(-80*t)*sin(2*PI*1400*t)+0.4*exp(-40*t)*sin(2*PI*90*t)"
SWITCH = "0.35*exp(-90*t)*sin(2*PI*2600*t)+0.25*exp(-50*t)*sin(2*PI*140*t)"


def _log(runs_file, run_id, op, el, ok, out=None, err=None, notes=None, params=None):
    log_record(runs_file, run_id=run_id, call_type=LOCAL_FFMPEG, stage="assemble", provider="ffmpeg",
               operation=op, latency_s=el, status="success" if ok else "error", counts_against_quota=False,
               actual_cost_usd=0.0 if ok else None, gpu_minutes=0.0 if ok else None, output_path=out,
               output_sha256=sha256_file(out) if ok and out else None, error_category=None if ok else "ffmpeg",
               error_message=err, notes=notes, params=params)


def _mix(sb, timing, narr, ff, out: Path) -> dict:
    rows = {r["id"]: r for r in timing["shots"]}
    total = timing["total_s"]
    m = sb["music"]
    track = REPO_ROOT / m["selected_track"]["path"]
    if sha256_file(track) != m["selected_track"]["sha256"]:
        raise MediaError("selected music track hash mismatch; refusing to use an unapproved file")
    ms = rows[m["start_shot"]]["start_s"]
    mdur = round(total - ms, 3)
    s7, s8 = rows["shot_07"], rows["shot_08"]
    s7a, s7b = s7["start_s"], s7["start_s"] + s7["duration_s"]
    swell = round(s8["narration_start_s"] + s8["narration_duration_s"] + 0.2, 3)
    vol = (f"0.9*(1-0.45*clip((t-{s7a})/1.5,0,1)*clip(({s7b}-t)/1.5,0,1))"
           f"*(1+0.45*clip((t-{swell})/2.5,0,1))")
    click_t = rows["shot_02"]["start_s"] + 0.15
    strike_t = rows["shot_04"]["start_s"] + 0.1
    switch_t = rows["shot_08"]["start_s"] + 0.1
    s5a, s5b = rows["shot_05"]["start_s"], rows["shot_05"]["start_s"] + rows["shot_05"]["duration_s"]
    n = len(sb["shots"])
    args = ["-y"]
    for s in sb["shots"]:
        args += ["-i", str(REPO_ROOT / narr[s["id"]]["path"])]
    args += ["-i", str(track),
             "-f", "lavfi", "-i", f"anoisesrc=color=brown:amplitude=0.6:seed=7:d={round(click_t, 3)}",
             "-f", "lavfi", "-i", f"anoisesrc=color=pink:amplitude=0.5:seed=11:d={round(s5b - s5a, 3)}",
             "-f", "lavfi", "-i", f"aevalsrc=exprs='{CLICK}':s=48000:d=0.3",
             "-f", "lavfi", "-i", "anoisesrc=color=white:amplitude=0.6:seed=3:d=0.45",
             "-f", "lavfi", "-i", f"aevalsrc=exprs='{SWITCH}':s=48000:d=0.25"]
    fmt = "aresample=48000,aformat=sample_fmts=fltp:channel_layouts=stereo"
    ms_ = lambda t: int(round(t * 1000))  # noqa: E731
    fc = [f"[{i}:a]{fmt},adelay=delays={ms_(rows[s['id']]['narration_start_s'])}:all=1[n{i}]"
          for i, s in enumerate(sb["shots"])]
    fc.append("".join(f"[n{i}]" for i in range(n)) +
              f"amix=inputs={n}:normalize=0:duration=longest,apad=whole_dur={total},asplit=2[narr][sc]")
    fc.append(f"[{n}:a]{fmt},atrim=0:{mdur},asetpts=PTS-STARTPTS,loudnorm=I=-27:TP=-3,{fmt},"
              f"afade=t=in:st=0:d=2.5,afade=t=out:st={round(mdur - 3.5, 3)}:d=3.5,"
              f"adelay=delays={ms_(ms)}:all=1,apad=whole_dur={total},volume='{vol}':eval=frame[mus]")
    d = m["ducking"]
    fc.append(f"[mus][sc]sidechaincompress=threshold={d['threshold']}:ratio={d['ratio']}:"
              f"attack={d['attack_ms']}:release={d['release_ms']}[duck]")
    fc.append(f"[{n + 1}:a]{fmt},lowpass=f=180,volume=0.05,afade=t=in:st=0:d=1.5,"
              f"afade=t=out:st={round(click_t - 0.06, 3)}:d=0.05[hum]")
    fc.append(f"[{n + 2}:a]{fmt},lowpass=f=700,volume=0.012,afade=t=in:st=0:d=1.5,"
              f"afade=t=out:st={round(s5b - s5a - 1.5, 3)}:d=1.5,adelay=delays={ms_(s5a)}:all=1[tone]")
    fc.append(f"[{n + 3}:a]{fmt},volume=0.6,adelay=delays={ms_(click_t)}:all=1[click]")
    fc.append(f"[{n + 4}:a]{fmt},highpass=f=1800,afade=t=in:st=0:d=0.01,afade=t=out:st=0.04:d=0.4,"
              f"volume=0.25,adelay=delays={ms_(strike_t)}:all=1[strike]")
    fc.append(f"[{n + 5}:a]{fmt},volume=0.5,adelay=delays={ms_(switch_t)}:all=1[switch]")
    fc.append("[narr][duck][hum][tone][click][strike][switch]amix=inputs=7:normalize=0:duration=first,"
              f"atrim=0:{total},loudnorm=I=-14:TP=-1.5:LRA=11,{fmt}[aout]")
    tmp = out.with_suffix(".partial.wav")
    res = run_ffmpeg(ff, args + ["-filter_complex", ";".join(fc), "-map", "[aout]",
                                 "-c:a", "pcm_s16le", "-ar", "48000", str(tmp)], timeout_s=600)
    if res.returncode != 0:
        raise MediaError(f"mix failed: {res.stderr[-600:]}")
    tmp.replace(out)
    loud = _ebur128(ff, out)
    first = dict(loud)
    gain = min(-14.0 - loud["integrated_lufs"], -1.5 - loud["true_peak_dbfs"])
    if gain > 0.2 or gain < -0.2:
        tmp = out.with_suffix(".partial.wav")
        r2 = run_ffmpeg(ff, ["-y", "-i", str(out), "-af", f"volume={gain:.2f}dB", "-c:a", "pcm_s16le", str(tmp)])
        if r2.returncode == 0:
            tmp.replace(out)
            loud = _ebur128(ff, out)
            loud["gain_applied_db"] = round(gain, 2)
    loud["first_pass"] = first
    return {"loudness": loud, "music_start_s": ms, "music_dur_s": mdur, "shot07_soften": [s7a, s7b],
            "swell_from_s": swell, "sfx_s": {"hum_end/click": click_t, "match": strike_t,
                                             "room_tone": [s5a, s5b], "switch": switch_t}}


def _font_opt() -> str:
    """drawtext font. This Windows FFmpeg build has no fontconfig config, so use the font FILE,
    given relative to the repo (FFmpeg runs with cwd=REPO_ROOT) to avoid drive-colon escaping."""
    import os
    win = Path("C:/Windows/Fonts/arial.ttf")
    if win.exists():
        try:
            return "fontfile=" + Path(os.path.relpath(win, REPO_ROOT)).as_posix()
        except ValueError:  # different drive
            pass
    return "font=Arial"


def _end_card(sb, aspect, ff, out: Path) -> None:
    w, h = ASPECTS[aspect]
    dur = sb["end_card"]["duration_s"]
    big, small = (64, 34) if aspect == "16:9" else (76, 38)
    txt_dir = out.parent
    paths = []
    for i, line in enumerate(sb["end_card"]["lines"]):
        p = txt_dir / f"end_card_line{i}.txt"
        atomic_write_text(p, line)
        paths.append(p.resolve().relative_to(REPO_ROOT).as_posix())
    y0 = f"(h/2)-{big}"
    draws = [f"drawtext={_font_opt()}:textfile={paths[0]}:fontsize={big}:fontcolor=white:x=(w-tw)/2:y={y0}"]
    if len(paths) > 1:
        draws.append(f"drawtext={_font_opt()}:textfile={paths[1]}:fontsize={small}:fontcolor=0xE8D9C4:"
                     f"x=(w-tw)/2:y=(h/2)+{small // 2}")
    vf = ",".join(draws) + f",fade=t=in:st=0:d=0.5,fade=t=out:st={dur - 0.6}:d=0.6,format=yuv420p"
    res = run_ffmpeg(ff, ["-y", "-f", "lavfi", "-i", f"color=c=0x1A120C:s={w}x{h}:r={FPS}:d={dur}", "-vf", vf,
                          "-c:v", "libx264", "-preset", "veryfast", "-crf", "18", "-pix_fmt", "yuv420p",
                          "-r", str(FPS), str(out)], cwd=REPO_ROOT)
    if res.returncode != 0:
        raise MediaError(f"end card failed: {res.stderr[-400:]}")


def run(sb: dict, settings: Settings, run_id: str, timing: dict, narr: dict, shot_items: dict, *,
        aspects=("16:9", "9:16"), out_dir: Path = OUT, runs_file: Path | None = None) -> dict:
    ff, fp = resolve_executable(settings.ffmpeg_path), resolve_executable(settings.ffprobe_path)
    out_dir.mkdir(parents=True, exist_ok=True)
    man_path = out_dir / "manifest.json"
    man = mf.load(man_path)
    report = {}

    mix = out_dir / "mix.wav"
    mix_key = canonical_hash({"v": STAGE_VERSION, "timing": timing, "music": sb["music"],
                              "narr": {k: v["sha256"] for k, v in narr.items()}, "click": CLICK, "switch": SWITCH,
                              "strike_shot": "shot_04"})
    if mf.is_valid(man["items"].get("mix"), mix_key):
        log_record(runs_file, run_id=run_id, call_type=CACHE_HIT, stage="assemble", provider="ffmpeg",
                   operation="mix", status="cache_hit", counts_against_quota=False, output_path=mix)
        report["mix"] = man["items"]["mix"]
    else:
        t0 = time.perf_counter()
        info = _mix(sb, timing, narr, ff, mix)
        el = round(time.perf_counter() - t0, 3)
        man["items"]["mix"] = mf.entry_for(mix, mix_key, **info)
        mf.save(man_path, man)
        _log(runs_file, run_id, "mix", el, True, mix, notes=json.dumps(info))
        report["mix"] = man["items"]["mix"]

    for aspect in aspects:
        ad = aspect_dir(aspect)
        final = out_dir / f"when_the_power_goes_out_{ad}.mp4"
        srt = out_dir / f"subtitles_en_{ad}.srt"
        srt_text = build_srt(sb, timing, WRAP[aspect], final=True)
        clips = [shot_items[f"{ad}/{s['id']}"] for s in sb["shots"]]
        key = canonical_hash({"v": STAGE_VERSION, "mix": man["items"]["mix"]["sha256"], "srt": srt_text,
                              "style": force_style(aspect, final=True), "clips": [c["sha256"] for c in clips],
                              "end_card": sb["end_card"]})
        if mf.is_valid(man["items"].get(ad), key):
            log_record(runs_file, run_id=run_id, call_type=CACHE_HIT, stage="assemble", provider="ffmpeg",
                       operation=ad, status="cache_hit", counts_against_quota=False, output_path=final)
            report[ad] = man["items"][ad]
            continue
        t0 = time.perf_counter()
        atomic_write_text(srt, srt_text)
        card = out_dir / f"end_card_{ad}.mp4"
        _end_card(sb, aspect, ff, card)
        lst = out_dir / f"concat_{ad}.txt"
        rel = lambda p: Path("..", "..", p).as_posix() if not Path(p).is_absolute() else Path(p).as_posix()  # noqa: E731
        atomic_write_text(lst, "".join(f"file '{rel(c['path'])}'\n" for c in clips) + f"file '{card.name}'\n")
        tmp = final.with_suffix(".partial.mp4")
        srt_rel = srt.resolve().relative_to(REPO_ROOT).as_posix()
        res = run_ffmpeg(ff, ["-y", "-f", "concat", "-safe", "0", "-i", str(lst), "-i", str(mix),
                              "-filter_complex", f"[0:v]{burn_filter(srt_rel, aspect, final=True)},format=yuv420p[v]",
                              "-map", "[v]", "-map", "1:a", "-c:v", "libx264", "-preset", "veryfast", "-crf", "20",
                              "-pix_fmt", "yuv420p", "-r", str(FPS), "-c:a", "aac", "-b:a", "192k",
                              "-t", str(timing["total_s"]), "-movflags", "+faststart", str(tmp)],
                         timeout_s=1800, cwd=REPO_ROOT)
        el = round(time.perf_counter() - t0, 3)
        if res.returncode != 0:
            _log(runs_file, run_id, ad, el, False, err=res.stderr[-500:])
            raise MediaError(f"{ad} export failed: {res.stderr[-500:]}")
        tmp.replace(final)
        probe = summarize_video(fp, final)
        ok, derr = decode_check(ff, final)
        loud = _ebur128(ff, final)
        p = sb["project"]
        if not ok or not p["min_duration_s"] <= probe["duration_s"] <= p["max_duration_s"]:
            raise MediaError(f"{ad}: validation failed (decodable={ok}, duration={probe['duration_s']}) {derr}")
        man["items"][ad] = mf.entry_for(final, key, probe=probe, loudness=loud, encode_s=el)
        mf.save(man_path, man)
        _log(runs_file, run_id, ad, el, True, final, notes=json.dumps({"probe": probe, "loudness": loud}),
             params={"aspect": aspect, "subtitle_wrap": WRAP[aspect]})
        report[ad] = man["items"][ad]
    return report
