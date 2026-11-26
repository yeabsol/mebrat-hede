"""Validate generated media files and run FFmpeg/FFprobe safely.

FFmpeg is always called with an argument list (never a shell string), which
avoids quoting problems with Windows paths and spaces.
"""
from __future__ import annotations

import io
import json
import os
import subprocess
import wave
from pathlib import Path

from PIL import Image


class MediaError(RuntimeError):
    pass


def atomic_write_bytes(path: Path, data: bytes) -> None:
    """Write to a temp file then rename, so a crash never leaves a half-written artifact."""
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".partial")
    with open(tmp, "wb") as f:
        f.write(data)
        f.flush()
        os.fsync(f.fileno())
    os.replace(tmp, path)


def atomic_write_text(path: Path, text: str) -> None:
    atomic_write_bytes(path, text.encode("utf-8"))


def pcm16_to_wav(pcm: bytes, sample_rate: int = 24000, channels: int = 1) -> bytes:
    buf = io.BytesIO()
    with wave.open(buf, "wb") as w:
        w.setnchannels(channels)
        w.setsampwidth(2)
        w.setframerate(sample_rate)
        w.writeframes(pcm)
    return buf.getvalue()


def validate_wav(path: Path) -> dict:
    if path.read_bytes()[:4] != b"RIFF":
        raise MediaError(f"{path.name}: not a RIFF/WAV file")
    with wave.open(str(path), "rb") as w:
        frames, rate = w.getnframes(), w.getframerate()
        info = {
            "format": "wav",
            "channels": w.getnchannels(),
            "sample_width_bytes": w.getsampwidth(),
            "sample_rate_hz": rate,
            "frames": frames,
            "duration_s": round(frames / rate, 3) if rate else None,
        }
    if not info["frames"] or not info["duration_s"]:
        raise MediaError(f"{path.name}: WAV has no audio frames")
    return info


def detect_image_format(data: bytes) -> str:
    with Image.open(io.BytesIO(data)) as im:
        return (im.format or "").lower()


def validate_image(path: Path) -> dict:
    with Image.open(path) as im:
        im.verify()  # structural check
    with Image.open(path) as im:  # re-open: verify() invalidates the object
        im.load()                # full decode
        return {"format": (im.format or "").lower(), "width": im.width,
                "height": im.height, "mode": im.mode}


def run_ffmpeg(ffmpeg: str, args: list[str], timeout_s: int = 300,
               cwd: Path | None = None) -> subprocess.CompletedProcess:
    cmd = [ffmpeg, "-hide_banner", "-nostdin", *args]
    return subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8",
                          errors="replace", timeout=timeout_s, cwd=cwd)


def ffprobe_json(ffprobe: str, path: Path) -> dict:
    cmd = [ffprobe, "-v", "error", "-print_format", "json", "-show_format", "-show_streams", str(path)]
    res = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=60)
    if res.returncode != 0:
        raise MediaError(f"ffprobe failed: {res.stderr.strip()[:300]}")
    return json.loads(res.stdout)


def summarize_video(ffprobe: str, path: Path) -> dict:
    info = ffprobe_json(ffprobe, path)
    v = next((s for s in info["streams"] if s.get("codec_type") == "video"), None)
    a = next((s for s in info["streams"] if s.get("codec_type") == "audio"), None)
    num, den = (v or {}).get("r_frame_rate", "0/1").split("/")
    return {
        "container": info["format"].get("format_name"),
        "duration_s": round(float(info["format"].get("duration", 0)), 3),
        "video_codec": v and v.get("codec_name"),
        "video_profile": v and v.get("profile"),
        "pix_fmt": v and v.get("pix_fmt"),
        "width": v and v.get("width"),
        "height": v and v.get("height"),
        "fps": round(int(num) / int(den), 3) if v and int(den) else None,
        "video_frames": v and v.get("nb_frames"),
        "audio_codec": a and a.get("codec_name"),
        "audio_sample_rate_hz": a and int(a.get("sample_rate", 0)),
        "audio_channels": a and a.get("channels"),
    }


def decode_check(ffmpeg: str, path: Path) -> tuple[bool, str]:
    """Fully decode the file to a null sink; any error output means a problem."""
    res = run_ffmpeg(ffmpeg, ["-v", "error", "-i", str(path), "-f", "null", "-"])
    errors = res.stderr.strip()
    return (res.returncode == 0 and not errors), errors[:300]
