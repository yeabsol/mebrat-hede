"""Merge Colab colab_runs.jsonl files into runs.jsonl (append-only, de-duplicated).

The original Colab files are never modified (they are the raw evidence). Each merged
record carries the SHA-256 of its original line, which is the de-duplication key, plus
corrections for two known logging discrepancies in run_music.py v1:
- `seed` in the raw log is the REQUESTED seed; ACE-Step used a different random seed
  per output. Merged: params.requested_seed + seed = list of actual output seeds.
- `model` in the raw log is the CONFIGURED LM; the raw log does not prove which LM
  actually ran. Merged: params.lm_configured + params.lm_actual = "not recorded".
"""
from __future__ import annotations

import hashlib
import json
from pathlib import Path

from .common.config import REPO_ROOT
from .common.runlog import MODEL_CALL, log_record, read_records, rel_path, sha256_file


def _orig_hashes(runs_file: Path | None) -> set[str]:
    return {r["provider_request_id"][6:] for r in read_records(runs_file)
            if str(r.get("provider_request_id") or "").startswith("colab:")}


def merge(files: list[Path], runs_file: Path | None = None) -> dict:
    seen = _orig_hashes(runs_file)
    added = skipped = 0
    for f in files:
        for line in f.read_text(encoding="utf-8").splitlines():
            if not line.strip():
                continue
            h = hashlib.sha256(line.strip().encode("utf-8")).hexdigest()
            if h in seen:
                skipped += 1
                continue
            raw = json.loads(line)
            outs = []
            for o in raw.get("outputs", []):
                p = f.parent / o["path"]
                outs.append({"path": rel_path(p), "seed_actual": o.get("seed"),
                             "sha256": sha256_file(p) if p.exists() else None})
            model = raw.get("model", "")
            dit, _, lm = model.partition("/")[2].partition("+")
            params = dict(raw.get("params", {}))
            params.update(requested_seed=raw.get("seed"), lm_configured=lm or None,
                          lm_actual="not recorded by run_music.py v1", dit=dit or None)
            log_record(runs_file, ts=raw["ts"], run_id=f"colab-{raw['ts'][:19].replace(':', '')}",
                       call_type=MODEL_CALL, stage=raw.get("stage", "music"), provider=raw.get("provider"),
                       model=f"ACE-Step-1.5/{dit}" if dit else model, operation=raw.get("operation"),
                       params=params, seed=[o["seed_actual"] for o in outs], attempt=1, max_attempts=1,
                       counts_against_quota=False, latency_s=raw.get("latency_s"), status=raw.get("status"),
                       actual_cost_usd=raw.get("actual_cost_usd", 0.0), gpu_minutes=raw.get("gpu_minutes"),
                       output_path=outs[0]["path"] if outs else None,
                       output_sha256=outs[0]["sha256"] if outs else None, provider_request_id=f"colab:{h}",
                       usage={"model_load_s": raw.get("model_load_s"), "gpu": raw.get("gpu"),
                              "vram": raw.get("vram"), "outputs": outs},
                       notes=f"origin=colab; source={rel_path(f)}; seed=actual output seeds "
                             "(requested_seed in params); LM actually used not recorded")
            seen.add(h)
            added += 1
    return {"added": added, "skipped_duplicates": skipped}


def default_files() -> list[Path]:
    return sorted((REPO_ROOT / "outputs" / "music").rglob("colab_runs.jsonl"))
