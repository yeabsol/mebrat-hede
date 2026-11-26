"""Narration stage: one WAV per shot via Gemini TTS, cached by narration_cache_key.

Order of preference for each shot:
1. cached production file whose key, hash and WAV header all check out -> reuse;
2. an approved smoke-test take with the identical key -> import (no request);
3. otherwise one TTS request (budget-guarded, rate-spaced, logged per attempt).

Changing one shot's text/voice/style/model changes only that shot's key, so only
that shot regenerates.
"""
from __future__ import annotations

import json
import shutil
from pathlib import Path
from typing import Callable

from ..common import manifest as mf
from ..common import quota
from ..common.cache import narration_cache_key
from ..common.config import REPO_ROOT, Settings, assert_model_allowed
from ..common.media import atomic_write_bytes, pcm16_to_wav, validate_wav
from ..common.retry import ProviderError, call_with_retries
from ..common.runlog import CACHE_HIT, MODEL_CALL, log_record, rel_path, sha256_file, sha256_text

OUT = REPO_ROOT / "outputs" / "narration"
SMOKE_TTS = REPO_ROOT / "outputs" / "smoke_tests" / "tts"


class NarrationError(RuntimeError):
    pass


def shot_key(sb: dict, shot: dict) -> str:
    n = sb["narration"]
    return narration_cache_key(text=shot["narration_am"], model=n["model"], voice=n["voice"], style=n["style"])


def _approved_import(key: str, smoke_dir: Path) -> Path | None:
    """Find an approved smoke-test take with exactly this key and an intact file."""
    if not smoke_dir.exists():
        return None
    for mpath in smoke_dir.glob("*.manifest.json"):
        m = json.loads(mpath.read_text(encoding="utf-8"))
        if m.get("narration_cache_key") != key or m.get("status") != "passed":
            continue
        if not (m.get("review") or {}).get("approved_for_production"):
            continue
        src = REPO_ROOT / m["output_path"]
        if src.exists() and sha256_file(src) == m.get("output_sha256"):
            return src
    return None


def run(sb: dict, settings: Settings, run_id: str, *, only: str | None = None,
        synthesize: Callable[[str], object] | None = None, out_dir: Path = OUT,
        smoke_dir: Path = SMOKE_TTS, runs_file: Path | None = None,
        max_attempts: int | None = None) -> dict:
    n = sb["narration"]
    model, voice, style = n["model"], n["voice"], n["style"]
    shots = [s for s in sb["shots"] if only is None or s["id"] == only]
    if only and not shots:
        raise NarrationError(f"unknown shot {only}")
    man_path = out_dir / "manifest.json"
    man = mf.load(man_path)
    out_dir.mkdir(parents=True, exist_ok=True)
    report: dict[str, dict] = {}

    if synthesize is None:
        from ..providers import gemini
        client = gemini.make_client(Settings.secret("GEMINI_API_KEY"), settings.request_timeout_s)
        synthesize = lambda text: gemini.synthesize_speech(client, model, text, voice, style)  # noqa: E731

    for shot in shots:
        sid, key = shot["id"], shot_key(sb, shot)
        path = out_dir / f"{sid}.wav"
        entry = man["items"].get(sid)
        if mf.is_valid(entry, key, validate_wav):
            log_record(runs_file, run_id=run_id, call_type=CACHE_HIT, stage="narration", provider="gemini",
                       model=model, operation=sid, status="cache_hit", counts_against_quota=False,
                       output_path=path, output_sha256=entry["sha256"])
            report[sid] = {"status": "cached", "duration_s": entry["duration_s"]}
            continue

        src = _approved_import(key, smoke_dir)
        if src is not None:
            shutil.copyfile(src, path.with_suffix(".wav.partial"))
            path.with_suffix(".wav.partial").replace(path)
            info = validate_wav(path)
            man["items"][sid] = mf.entry_for(path, key, duration_s=info["duration_s"], model=model,
                                             voice=voice, origin="imported_approved_smoke_test",
                                             source=rel_path(src))
            mf.save(man_path, man)
            log_record(runs_file, run_id=run_id, call_type=CACHE_HIT, stage="narration", provider="gemini",
                       model=model, operation=sid, status="cache_hit", counts_against_quota=False,
                       output_path=path, output_sha256=man["items"][sid]["sha256"],
                       notes=f"imported creator-approved smoke-test take {rel_path(src)}; no request sent")
            report[sid] = {"status": "imported", "duration_s": info["duration_s"]}
            continue

        assert_model_allowed(model, settings)
        attempts_cap = min(settings.max_attempts, 2) if max_attempts is None else max(1, max_attempts)
        params = {"shot_id": sid, "text_sha256": sha256_text(shot["narration_am"]),
                  "text_chars": len(shot["narration_am"]), "voice": voice, "style": style,
                  "api": "interactions.create", "store": False}
        state: dict = {}

        def before(_a):
            quota.ensure_budget(model, settings.tts_rpd_limit, settings.quota_reset_utc_hour, runs_file)
            quota.wait_for_rate_slot(model, settings.tts_min_interval_s, settings.quota_reset_utc_hour, runs_file)

        def attempt(_a, text=shot["narration_am"]):
            r = synthesize(text)
            raw = r.audio_bytes if r.audio_bytes[:4] == b"RIFF" else pcm16_to_wav(r.audio_bytes)
            atomic_write_bytes(path, raw)
            state["r"] = r
            return r

        def on_attempt(a, result, err, latency):
            rec = dict(run_id=run_id, call_type=MODEL_CALL, stage="narration", provider="gemini",
                       model=model, operation=sid, params=params, attempt=a, max_attempts=attempts_cap,
                       latency_s=round(latency, 3))
            if err is None:
                usage = getattr(result, "usage", None)
                out_tok = (usage or {}).get("total_output_tokens") or 0
                in_tok = (usage or {}).get("total_input_tokens") or 0
                rec.update(status="success", counts_against_quota=True, usage=usage, actual_cost_usd=0.0,
                           list_price_usd_estimate=round(in_tok * 0.5e-6 + out_tok * 9e-6, 8),
                           pricing_assumptions="paid-tier $0.50/1M text in, $9.00/1M audio out (UNVERIFIED); free tier used",
                           provider_request_id=getattr(result, "interaction_id", None),
                           output_path=path, output_sha256=sha256_file(path))
                state["latency"] = round(latency, 3)
            else:
                rec.update(status="error", counts_against_quota=err.reached_server, http_status=err.http_status,
                           provider_request_id=err.request_id, error_category=err.category,
                           error_message=err.message)
            log_record(runs_file, **rec)

        try:
            call_with_retries(attempt, max_attempts=attempts_cap, on_attempt=on_attempt,
                              before_attempt=before, min_delay_s=settings.tts_min_interval_s)
            info = validate_wav(path)
        except (quota.QuotaExhausted, ProviderError) as e:
            mf.save(man_path, man)
            report[sid] = {"status": "failed", "error": str(e)}
            raise NarrationError(f"{sid}: {e}") from None
        man["items"][sid] = mf.entry_for(path, key, duration_s=info["duration_s"], model=model, voice=voice,
                                         origin="generated", latency_s=state.get("latency"))
        mf.save(man_path, man)
        report[sid] = {"status": "generated", "duration_s": info["duration_s"]}
    return report
