"""Timing: shot durations follow the MEASURED narration, never the other way round.

duration = max(planned_duration, lead_in + narration_duration + tail), rounded up
to 0.1 s. Speech is never trimmed or sped up. The film must stay within the
project's min/max duration, otherwise this raises.
"""
from __future__ import annotations

import math

from ..common.config import REPO_ROOT

OUT = REPO_ROOT / "outputs" / "timing"


class TimingError(RuntimeError):
    pass


def compute(sb: dict, narration_items: dict) -> dict:
    lead, tail = sb["narration"]["lead_in_s"], sb["narration"]["tail_s"]
    t, rows = 0.0, []
    for s in sb["shots"]:
        item = narration_items.get(s["id"])
        if not item:
            raise TimingError(f"no narration for {s['id']}; run the narration stage first")
        nd = item["duration_s"]
        dur = max(s["planned_duration_s"], math.ceil((lead + nd + tail) * 10) / 10)
        rows.append({"id": s["id"], "start_s": round(t, 3), "duration_s": dur,
                     "planned_duration_s": s["planned_duration_s"],
                     "narration_start_s": round(t + lead, 3), "narration_duration_s": nd,
                     "extended_by_s": round(dur - s["planned_duration_s"], 3)})
        t += dur
    end = sb["end_card"]["duration_s"]
    total = round(t + end, 3)
    p = sb["project"]
    if not p["min_duration_s"] <= total <= p["max_duration_s"]:
        raise TimingError(f"total {total}s outside {p['min_duration_s']}-{p['max_duration_s']}s; "
                          "revise the storyboard (speech is never truncated)")
    return {"shots": rows, "end_card_start_s": round(t, 3), "end_card_duration_s": end, "total_s": total}
