"""Burned-in subtitle styling shared by the radio cut and both final exports.

libass scales SRT styles to a 288-pixel-high script, so FontSize/Margin values are
in that unit (about 2.5x on 720p). Bottom-centre (Alignment=2), white text with a
black outline. The vertical profile keeps text higher, above platform UI (safe area).
The SRT path must be relative to the FFmpeg working directory (REPO_ROOT), which
avoids Windows drive-letter colon escaping in the filter string.
"""
from __future__ import annotations

PROFILES = {
    "16:9": {"FontSize": 16, "MarginV": 20, "MarginL": 40, "MarginR": 40},
    "9:16": {"FontSize": 9, "MarginV": 60, "MarginL": 18, "MarginR": 18},  # provisional; verify on frames
}

BASE = {"FontName": "Arial", "PrimaryColour": "&H00FFFFFF", "OutlineColour": "&H00000000",
        "BorderStyle": 1, "Outline": 1.6, "Shadow": 0, "Alignment": 2, "WrapStyle": 0}


def force_style(aspect: str, *, final=False) -> str:
    style = {**BASE, **PROFILES[aspect]}
    if final:
        style["FontSize"] = {"16:9":16.5, "9:16":9.6}[aspect]
    return ",".join(f"{k}={v}" for k, v in style.items())


def burn_filter(srt_rel_path: str, aspect: str, *, final=False) -> str:
    """FFmpeg filter that burns `srt_rel_path` (forward slashes, relative to cwd)."""
    return f"subtitles=filename={srt_rel_path}:charenc=UTF-8:force_style='{force_style(aspect, final=final)}'"
