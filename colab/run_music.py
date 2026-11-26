"""ACE-Step 1.5 score generation on Google Colab (T4). Stage 6 runner. NOT YET RUN.

API usage follows the ACE-Step 1.5 docs (docs/en/INFERENCE.md, read 2026-11-25):
AceStepHandler + LLMHandler + generate_music(GenerationParams, GenerationConfig).
Unverified on a T4: precision handling, the vLLM backend and the instrumental flag.
Record what actually happens in FAILURES.md.

Usage (Colab cell, after installing ACE-Step; see colab/README.md):
    !python run_music.py --storyboard storyboard.json --timing timing.json \
        --out /content/drive/MyDrive/heritage/music --candidates 3
Writes candidate audio files plus colab_runs.jsonl (latency, GPU minutes, seed, params).
Saves each batch immediately, so a session timeout loses nothing already finished.
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import subprocess
import time
from pathlib import Path


def gpu_info() -> dict:
    try:
        out = subprocess.run(["nvidia-smi", "--query-gpu=name,memory.total", "--format=csv,noheader"],
                             capture_output=True, text=True, timeout=20).stdout.strip()
        name, mem = [x.strip() for x in out.split(",")]
        return {"gpu": name, "vram": mem}
    except Exception:  # noqa: BLE001
        return {"gpu": None, "vram": None}


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--storyboard", required=True)
    ap.add_argument("--timing", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--candidates", type=int, default=3)
    ap.add_argument("--acestep-root", default="/content/ACE-Step-1.5")
    ap.add_argument("--dit", default="acestep-v15-turbo")
    ap.add_argument("--lm", default="acestep-5Hz-lm-0.6B")
    ap.add_argument("--lm-backend", default="pt", help="'pt' is safest on T4; 'vllm' per docs for 12-16 GB")
    ap.add_argument("--pad-s", type=float, default=4.0, help="extra seconds for fades/trim in assembly")
    a = ap.parse_args()

    sb = json.loads(Path(a.storyboard).read_text(encoding="utf-8"))
    tm = json.loads(Path(a.timing).read_text(encoding="utf-8"))
    m = sb["music"]
    start = next(r["start_s"] for r in tm["shots"] if r["id"] == m["start_shot"])
    duration = round(tm["total_s"] - start + a.pad_s)
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    log = out / "colab_runs.jsonl"

    from acestep.handler import AceStepHandler
    from acestep.inference import GenerationConfig, GenerationParams, generate_music
    from acestep.llm_inference import LLMHandler

    commit = subprocess.run(["git", "-C", a.acestep_root, "rev-parse", "HEAD"],
                            capture_output=True, text=True).stdout.strip() or None
    t_load = time.perf_counter()
    dit = AceStepHandler()
    dit.initialize_service(project_root=a.acestep_root, config_path=a.dit, device="cuda")
    lm = LLMHandler()
    lm.initialize(checkpoint_dir=f"{a.acestep_root}/checkpoints", lm_model_path=a.lm,
                  backend=a.lm_backend, device="cuda")
    load_s = round(time.perf_counter() - t_load, 2)

    params = GenerationParams(caption=m["caption"], lyrics="[Instrumental]", instrumental=m["instrumental"],
                              bpm=m["bpm"], keyscale=m["key"], duration=duration, seed=m.get("seed", -1))
    config = GenerationConfig(batch_size=a.candidates, audio_format="wav")
    t0 = time.perf_counter()
    result = generate_music(dit, lm, params, config, save_dir=str(out))
    gen_s = round(time.perf_counter() - t0, 2)

    rec = {"ts": dt.datetime.now(dt.timezone.utc).isoformat(), "origin": "colab", "call_type": "model_call",
           "stage": "music", "provider": "ace_step_local", "model": f"ACE-Step-1.5/{a.dit}+{a.lm}",
           "operation": "score_candidates",
           # v2 logging: v1 wrote the REQUESTED seed and the CONFIGURED LM only (see FAILURES.md).
           "requested_seed": m.get("seed"),
           "seed": [x.get("params", {}).get("seed") for x in getattr(result, "audios", [])],
           "lm_configured": a.lm,
           "lm_loaded": next((str(getattr(lm, k)) for k in ("lm_model_path", "model_path", "model_name")
                              if getattr(lm, k, None)), "not exposed by LLMHandler"),
           "params": {"caption": m["caption"], "bpm": m["bpm"], "key": m["key"], "duration_s": duration,
                      "instrumental": m["instrumental"], "candidates": a.candidates,
                      "lm_backend": a.lm_backend, "acestep_commit": commit},
           "latency_s": gen_s, "model_load_s": load_s, "gpu_minutes": round((gen_s + load_s) / 60, 3),
           "status": "success" if getattr(result, "success", False) else "error",
           "outputs": [{"path": Path(x["path"]).name, "seed": x.get("params", {}).get("seed")}
                       for x in getattr(result, "audios", [])],
           "actual_cost_usd": 0.0, **gpu_info()}
    with open(log, "a", encoding="utf-8") as f:
        f.write(json.dumps(rec, ensure_ascii=False) + "\n")
    print(json.dumps(rec, indent=2, ensure_ascii=False))
    return 0 if rec["status"] == "success" else 1


if __name__ == "__main__":
    raise SystemExit(main())
