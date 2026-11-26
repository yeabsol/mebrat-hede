"""Provider smoke tests for Heritage Studio.

Usage (PowerShell, from the repo root):
    .\\.venv\\Scripts\\python.exe scripts\\smoke_test.py --list
    .\\.venv\\Scripts\\python.exe scripts\\smoke_test.py preflight
    .\\.venv\\Scripts\\python.exe scripts\\smoke_test.py all
    .\\.venv\\Scripts\\python.exe scripts\\smoke_test.py tts-primary --force   # re-run despite a saved pass

Each test makes at most one successful generation request. A test that already
passed (manifest present and output hash unchanged) is skipped and logged as a
cache hit, so re-running this script does not spend quota.
"""
from __future__ import annotations

import argparse
import io
import json
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from PIL import Image, ImageDraw  # noqa: E402

from pipeline.common import media, quota  # noqa: E402
from pipeline.common.cache import canonical_hash, narration_cache_key  # noqa: E402
from pipeline.common.config import (  # noqa: E402
    REPO_ROOT, ConfigError, Settings, assert_model_allowed, credential_status,
    load_settings, resolve_executable,
)
from pipeline.common.retry import ProviderError, call_with_retries  # noqa: E402
from pipeline.common.runlog import (  # noqa: E402
    CACHE_HIT, LOCAL_FFMPEG, METADATA_CALL, MODEL_CALL, log_record, new_run_id,
    rel_path, sha256_file, sha256_text,
)
from pipeline.providers import cloudflare, gemini  # noqa: E402

OUT = REPO_ROOT / "outputs" / "smoke_tests"

# ---- Fixed smoke-test inputs (approved by the developer for Stage 1.4) ----
TEXT_PROMPT = "Return only this exact sentence: Heritage Studio is ready."
TEXT_EXPECTED = "Heritage Studio is ready."

SHOT7_TEXT = "የሚቀልጠውን ሻማ እያየሁ አንድ ነገር ተረዳሁ። ለካ አንዳንዴ መብራቱ ሲጠፋ ነው... እርስ በርሳችን በደንብ የምንተያየው።"
SHOT7_EN = ("Watching the melting candle, I realized something. Sometimes, it is only when "
            "the lights go out... that we truly see each other.")
SHOT7_STYLE = ("Speak in natural Amharic as a young Ethiopian man reflecting on a meaningful family "
               "memory. Use a warm, intimate and reflective storytelling tone, natural Ethiopian "
               "pronunciation, gentle pacing and an emotionally meaningful pause before the final "
               "phrase. Avoid exaggerated acting. Do not read the style instructions aloud.")

IMG_A_PROMPT = ("A cinematic photograph of a single lit white wax candle on a small white porcelain "
                "saucer on a wooden coffee table, warm amber candlelight, dark background, realistic "
                "photography, subtle film grain, no people, no text.")
IMG_B_PROMPT = ("Preserve the same candle, saucer, wooden table and photographic composition. "
                "Add a clear glass of water beside the candle.")
IMG_SIZE = 512
IMG_SEED = 42
REF_SIZE = 496  # docs: reference inputs must be smaller than 512x512

# Prices from the Gemini API pricing page (checked 2026-11-25). TTS rows were read from a
# page summary, not verbatim text: treat as unverified list-price assumptions.
GEMINI_PRICES = {
    "gemini-3.8-flash": {"input": 0.75, "output": 3.75, "note": "USD per 1M tokens, paid tier, verbatim"},
    "gemini-3.8-flash-tts": {"input": 0.50, "audio_output": 9.00, "note": "USD per 1M tokens, paid tier, UNVERIFIED"},
    "gemini-3.8-flash-lite-tts": {"input": 0.50, "audio_output": 6.00, "note": "USD per 1M tokens, paid tier, UNVERIFIED"},
}


class Ctx:
    def __init__(self, settings: Settings, force: bool):
        self.s = settings
        self.force = force
        self.run_id = new_run_id()
        self.results: dict[str, dict] = {}
        self.unavailable_models: set[str] = set()
        self._gemini_client = None

    def gemini_client(self):
        if self._gemini_client is None:
            self._gemini_client = gemini.make_client(Settings.secret("GEMINI_API_KEY"), self.s.request_timeout_s)
        return self._gemini_client


# ------------------------------------------------------------------ helpers
def report(ctx: Ctx, name: str, status: str, **details) -> None:
    ctx.results[name] = {"status": status, **details}
    print(f"\n[{status.upper()}] {name}")
    for k, v in details.items():
        print(f"    {k}: {v}")


def load_manifest(path: Path) -> dict | None:
    if not path.exists():
        return None
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError:
        return None


def reuse_if_passed(ctx: Ctx, name: str, manifest_path: Path, inputs_key: str, stage: str,
                    provider: str, model: str | None) -> dict | None:
    """Return the saved manifest if this exact test already passed and its output is intact."""
    if ctx.force:
        return None
    m = load_manifest(manifest_path)
    if not m or m.get("status") != "passed" or m.get("inputs_key") != inputs_key:
        return None
    out = REPO_ROOT / m["output_path"]
    if not out.exists() or sha256_file(out) != m.get("output_sha256"):
        return None
    log_record(run_id=ctx.run_id, call_type=CACHE_HIT, stage=stage, provider=provider, model=model,
               operation=name, status="cache_hit", counts_against_quota=False,
               output_path=out, output_sha256=m["output_sha256"],
               notes="previous successful smoke-test artifact reused; no request sent")
    report(ctx, name, "passed (reused)", output=m["output_path"],
           note="already passed earlier; no new request sent")
    return m


def logger_for(ctx: Ctx, *, stage: str, provider: str, model: str, operation: str,
               params: dict, seed=None, max_attempts: int, extra: dict | None = None):
    """Build the on_attempt callback that writes one runs.jsonl record per attempt."""
    extra = extra if extra is not None else {}

    def on_attempt(attempt, result, err: ProviderError | None, latency):
        rec = dict(run_id=ctx.run_id, call_type=MODEL_CALL, stage=stage, provider=provider,
                   model=model, operation=operation, params=params, seed=seed, attempt=attempt,
                   max_attempts=max_attempts, latency_s=round(latency, 3))
        if err is None:
            rec.update(status="success", counts_against_quota=True, **extra.get("success", {}))
            extra["last_latency"] = round(latency, 3)
            extra["attempts_used"] = attempt
        else:
            rec.update(status="error", counts_against_quota=err.reached_server,
                       http_status=err.http_status, provider_request_id=err.request_id,
                       error_category=err.category, error_message=err.message)
            extra["attempts_used"] = attempt
        extra["last_record"] = log_record(**rec)
    return on_attempt


def gemini_cost(model: str, usage: dict | None) -> tuple[float | None, str]:
    p = GEMINI_PRICES.get(model)
    if not p or not usage:
        return None, "usage not returned; list price not calculable"
    in_tok = usage.get("total_input_tokens") or 0
    out_tok = usage.get("total_output_tokens") or 0
    thought = usage.get("total_thought_tokens") or 0
    if "audio_output" in p:
        cost = in_tok * p["input"] / 1e6 + out_tok * p["audio_output"] / 1e6
    else:
        cost = in_tok * p["input"] / 1e6 + (out_tok + thought) * p["output"] / 1e6
    return round(cost, 8), (f"{p['note']}; in={in_tok} out={out_tok} thought={thought}; "
                            "actual cost 0 on free tier")


# ------------------------------------------------------------------ tests
def t_preflight(ctx: Ctx) -> None:
    creds = credential_status()
    details: dict = {"credentials_present": creds}
    for w in ctx.s.warnings:
        print("WARNING:", w)

    ff = resolve_executable(ctx.s.ffmpeg_path)
    fp = resolve_executable(ctx.s.ffprobe_path)
    details["ffmpeg_found"] = bool(ff)
    details["ffprobe_found"] = bool(fp)
    if ff:
        enc = media.run_ffmpeg(ff, ["-encoders"]).stdout
        details["libx264_encoder"] = " libx264 " in enc
        details["aac_encoder"] = " aac " in enc

    if creds["GEMINI_API_KEY"]:
        client = ctx.gemini_client()
        details["interactions_sdk_retries"] = gemini.sdk_retry_count(client)
        for model in (ctx.s.gemini_text_model, ctx.s.gemini_tts_model, ctx.s.gemini_tts_fallback_model):
            t0 = time.perf_counter()
            try:
                info = gemini.get_model_info(client, model)
                lat = time.perf_counter() - t0
                log_record(run_id=ctx.run_id, call_type=METADATA_CALL, stage="preflight", provider="gemini",
                           model=model, operation="models.get", attempt=1, max_attempts=1,
                           counts_against_quota=False, latency_s=round(lat, 3), status="success",
                           notes=f"display_name={info.get('display_name')}")
                details[f"model_listed:{model}"] = True
            except ProviderError as err:
                lat = time.perf_counter() - t0
                log_record(run_id=ctx.run_id, call_type=METADATA_CALL, stage="preflight", provider="gemini",
                           model=model, operation="models.get", attempt=1, max_attempts=1,
                           counts_against_quota=False, latency_s=round(lat, 3), status="error",
                           http_status=err.http_status, error_category=err.category,
                           error_message=err.message)
                details[f"model_listed:{model}"] = f"NO ({err.category}, HTTP {err.http_status})"
                if err.category in ("unsupported_model",):
                    ctx.unavailable_models.add(model)

    if creds["CLOUDFLARE_ACCOUNT_ID"] and creds["CLOUDFLARE_API_TOKEN"]:
        t0 = time.perf_counter()
        try:
            listed = cloudflare.model_listed(Settings.secret("CLOUDFLARE_ACCOUNT_ID"),
                                             Settings.secret("CLOUDFLARE_API_TOKEN"),
                                             ctx.s.image_model, ctx.s.request_timeout_s)
            status, err = "success", None
        except ProviderError as e:
            listed, status, err = None, "error", e
        log_record(run_id=ctx.run_id, call_type=METADATA_CALL, stage="preflight", provider="cloudflare",
                   model=ctx.s.image_model, operation="ai/models/search", attempt=1, max_attempts=1,
                   counts_against_quota=False, latency_s=round(time.perf_counter() - t0, 3),
                   status=status, http_status=err and err.http_status,
                   error_category=err and err.category, error_message=err and err.message,
                   notes=f"model_listed={listed}")
        details[f"model_listed:{ctx.s.image_model}"] = listed if err is None else f"lookup failed ({err.category})"

    details["tts_attempts_left_today(local ledger)"] = {
        m: quota.remaining_today(m, ctx.s.tts_rpd_limit, ctx.s.quota_reset_utc_hour)
        for m in (ctx.s.gemini_tts_model, ctx.s.gemini_tts_fallback_model)
    }
    ok = all(creds.values()) and details["ffmpeg_found"] and details["ffprobe_found"]
    report(ctx, "preflight", "passed" if ok else "failed", **details)


def t_gemini_text(ctx: Ctx) -> None:
    name, model = "gemini-text", ctx.s.gemini_text_model
    folder = OUT / "gemini_text"
    manifest_path = folder / "manifest.json"
    inputs_key = canonical_hash({"model": model, "prompt": TEXT_PROMPT})
    if reuse_if_passed(ctx, name, manifest_path, inputs_key, "smoke", "gemini", model):
        return
    try:
        assert_model_allowed(model, ctx.s)
    except ConfigError as e:
        return report(ctx, name, "blocked", reason=str(e))
    if model in ctx.unavailable_models:
        return report(ctx, name, "blocked", reason=f"{model} not available to this key (preflight)")

    client = ctx.gemini_client()
    params = {"prompt": TEXT_PROMPT, "api": "interactions.create", "store": False}
    state: dict = {}
    on_attempt = logger_for(ctx, stage="smoke", provider="gemini", model=model, operation=name,
                            params=params, max_attempts=ctx.s.max_attempts, extra=state)

    def fn(_attempt):
        r = gemini.generate_text(client, model, TEXT_PROMPT)
        cost, assumptions = gemini_cost(model, r.usage)
        state["success"] = dict(provider_request_id=r.interaction_id, usage=r.usage,
                                actual_cost_usd=0.0, list_price_usd_estimate=cost,
                                pricing_assumptions=assumptions,
                                notes=f"service_tier={r.service_tier}; status={r.status}")
        return r

    try:
        r = call_with_retries(fn, max_attempts=ctx.s.max_attempts, on_attempt=on_attempt)
    except ProviderError as err:
        return report(ctx, name, "failed", model=model, error=str(err), attempts=state.get("attempts_used"))

    text = (r.text or "").strip()
    exact = text == TEXT_EXPECTED
    folder.mkdir(parents=True, exist_ok=True)
    out = folder / "response.txt"
    media.atomic_write_text(out, text + "\n")
    m = {"test": name, "status": "passed" if exact else "failed", "inputs_key": inputs_key,
         "model": model, "prompt": TEXT_PROMPT, "response": text, "exact_match": exact,
         "interaction_id": r.interaction_id, "service_tier": r.service_tier, "usage": r.usage,
         "latency_s": state.get("last_latency"), "attempts": state.get("attempts_used"),
         "output_path": rel_path(out), "output_sha256": sha256_file(out), "run_id": ctx.run_id}
    media.atomic_write_text(manifest_path, json.dumps(m, ensure_ascii=False, indent=2))
    report(ctx, name, m["status"], model=model, response=text, exact_match=exact,
           latency_s=m["latency_s"], usage=r.usage, service_tier=r.service_tier)


def t_tts(ctx: Ctx, name: str, model: str) -> None:
    voice = ctx.s.gemini_tts_voice
    folder = OUT / "tts"
    safe = model.replace(".", "-")
    out = folder / f"shot07_{safe}_{voice.lower()}.wav"
    manifest_path = folder / f"shot07_{safe}_{voice.lower()}.manifest.json"
    key = narration_cache_key(text=SHOT7_TEXT, model=model, voice=voice, style=SHOT7_STYLE)
    if reuse_if_passed(ctx, name, manifest_path, key, "smoke", "gemini", model):
        return
    try:
        assert_model_allowed(model, ctx.s)
    except ConfigError as e:
        return report(ctx, name, "blocked", reason=str(e))
    if model in ctx.unavailable_models:
        return report(ctx, name, "blocked", reason=f"{model} not available to this key (preflight)")
    try:
        left = quota.ensure_budget(model, ctx.s.tts_rpd_limit, ctx.s.quota_reset_utc_hour)
    except quota.QuotaExhausted as e:
        return report(ctx, name, "blocked", reason=str(e))

    client = ctx.gemini_client()
    # TTS: at most one extra attempt (only for transient errors), to protect the 10 RPD budget.
    max_attempts = min(ctx.s.max_attempts, 2)
    params = {"text_sha256": sha256_text(SHOT7_TEXT), "text_chars": len(SHOT7_TEXT), "voice": voice,
              "style": SHOT7_STYLE, "response_format": "audio (default audio/wav)",
              "api": "interactions.create", "store": False, "shot_id": "shot_07"}
    state: dict = {}
    on_attempt = logger_for(ctx, stage="smoke", provider="gemini", model=model, operation=name,
                            params=params, max_attempts=max_attempts, extra=state)

    def before(_attempt):
        quota.ensure_budget(model, ctx.s.tts_rpd_limit, ctx.s.quota_reset_utc_hour)
        waited = quota.wait_for_rate_slot(model, ctx.s.tts_min_interval_s, ctx.s.quota_reset_utc_hour)
        if waited:
            print(f"    (waited {waited:.1f}s for {model} rate-limit spacing)")

    def fn(_attempt):
        r = gemini.synthesize_speech(client, model, SHOT7_TEXT, voice, SHOT7_STYLE)
        raw = r.audio_bytes
        converted = False
        if raw[:4] != b"RIFF":  # documented default is WAV; wrap raw PCM just in case
            raw = media.pcm16_to_wav(raw)
            converted = True
        media.atomic_write_bytes(out, raw)
        cost, assumptions = gemini_cost(model, r.usage)
        state["result"] = r
        state["converted"] = converted
        state["success"] = dict(provider_request_id=r.interaction_id, usage=r.usage,
                                actual_cost_usd=0.0, list_price_usd_estimate=cost,
                                pricing_assumptions=assumptions, output_path=out,
                                output_sha256=sha256_file(out),
                                notes=f"service_tier={r.service_tier}; audio_mime={r.audio_mime}; "
                                      f"pcm_wrapped={converted}")
        return r

    print(f"    {model}: local ledger shows {left} attempt(s) left today; sending 1 request...")
    try:
        r = call_with_retries(fn, max_attempts=max_attempts, on_attempt=on_attempt,
                              before_attempt=before, min_delay_s=ctx.s.tts_min_interval_s)
    except quota.QuotaExhausted as e:
        return report(ctx, name, "blocked", reason=str(e))
    except ProviderError as err:
        return report(ctx, name, "failed", model=model, error=str(err), attempts=state.get("attempts_used"))

    try:
        wav = media.validate_wav(out)
    except media.MediaError as e:
        return report(ctx, name, "failed", model=model, error=f"invalid audio: {e}")
    probe = media.ffprobe_json(resolve_executable(ctx.s.ffprobe_path), out)
    m = {
        "test": name, "status": "passed", "inputs_key": key, "narration_cache_key": key,
        "shot_id": "shot_07", "model": model, "voice": voice, "style": SHOT7_STYLE,
        "text_am": SHOT7_TEXT, "text_en": SHOT7_EN, "interaction_id": r.interaction_id,
        "service_tier": r.service_tier, "usage": r.usage, "audio_mime_returned": r.audio_mime,
        "pcm_wrapped_locally": state["converted"], "wav": wav,
        "ffprobe_codec": probe["streams"][0].get("codec_name"),
        "latency_s": state.get("last_latency"), "attempts": state.get("attempts_used"),
        "output_path": rel_path(out), "output_sha256": sha256_file(out), "run_id": ctx.run_id,
        "review": {"listening_review": "pending", "approved_for_production": False,
                   "reviewer_notes": None},
    }
    media.atomic_write_text(manifest_path, json.dumps(m, ensure_ascii=False, indent=2))
    report(ctx, name, "passed", model=model, output=m["output_path"], duration_s=wav["duration_s"],
           sample_rate_hz=wav["sample_rate_hz"], channels=wav["channels"],
           bit_depth=wav["sample_width_bytes"] * 8, latency_s=m["latency_s"], usage=r.usage,
           attempts=m["attempts"])


def _save_image(data: bytes, stem: Path) -> Path:
    fmt = media.detect_image_format(data)
    ext = {"jpeg": ".jpg", "png": ".png", "webp": ".webp"}.get(fmt, ".bin")
    path = stem.with_suffix(ext)
    media.atomic_write_bytes(path, data)
    return path


def _image_test(ctx: Ctx, name: str, prompt: str, stem: Path, refs: list[bytes] | None,
                ref_meta: dict | None) -> None:
    model = ctx.s.image_model
    manifest_path = stem.parent / f"{stem.name}.manifest.json"
    key = canonical_hash({"model": model, "prompt": prompt, "w": IMG_SIZE, "h": IMG_SIZE,
                          "seed": IMG_SEED, "ref": ref_meta})
    if reuse_if_passed(ctx, name, manifest_path, key, "smoke", "cloudflare", model):
        return
    try:
        assert_model_allowed(model, ctx.s)
    except ConfigError as e:
        return report(ctx, name, "blocked", reason=str(e))
    est = cloudflare.estimate(IMG_SIZE, IMG_SIZE, [(REF_SIZE, REF_SIZE)] if refs else None)
    params = {"prompt": prompt, "width": IMG_SIZE, "height": IMG_SIZE, "seed": IMG_SEED,
              "steps": "provider default (not sent)", "format": "multipart/form-data",
              "reference_images": ref_meta}
    state: dict = {}
    on_attempt = logger_for(ctx, stage="smoke", provider="cloudflare", model=model, operation=name,
                            params=params, seed=IMG_SEED, max_attempts=ctx.s.max_attempts, extra=state)
    acct, tok = Settings.secret("CLOUDFLARE_ACCOUNT_ID"), Settings.secret("CLOUDFLARE_API_TOKEN")

    def fn(_attempt):
        r = cloudflare.generate_image(acct, tok, model, prompt, width=IMG_SIZE, height=IMG_SIZE,
                                      seed=IMG_SEED, reference_images=refs,
                                      timeout_s=ctx.s.request_timeout_s)
        path = _save_image(r.image_bytes, stem)
        state["path"] = path
        state["success"] = dict(provider_request_id=r.request_id, http_status=r.http_status,
                                usage={"neurons_estimate": est["neurons_estimate"],
                                       "output_tiles": est["output_tiles"],
                                       "input_tiles": est["input_tiles"], "source": "estimate"},
                                actual_cost_usd=0.0,
                                list_price_usd_estimate=est["list_price_usd_estimate"],
                                pricing_assumptions="Workers AI pricing page 2026-11-25: $0.000287/output "
                                "512px tile, $0.000059/input tile; within 10,000 free neurons/day",
                                output_path=path, output_sha256=sha256_file(path))
        return r

    try:
        call_with_retries(fn, max_attempts=ctx.s.max_attempts, on_attempt=on_attempt)
    except ProviderError as err:
        return report(ctx, name, "failed", model=model, error=str(err), attempts=state.get("attempts_used"))
    path = state["path"]
    try:
        info = media.validate_image(path)
    except Exception as e:  # noqa: BLE001
        return report(ctx, name, "failed", error=f"image did not validate: {e}")
    m = {"test": name, "status": "passed", "inputs_key": key, "model": model, "prompt": prompt,
         "width_requested": IMG_SIZE, "height_requested": IMG_SIZE, "seed": IMG_SEED,
         "reference": ref_meta, "image": info, "estimate": est,
         "latency_s": state.get("last_latency"), "attempts": state.get("attempts_used"),
         "output_path": rel_path(path), "output_sha256": sha256_file(path), "run_id": ctx.run_id,
         "review": {"visual_review": "pending"}}
    media.atomic_write_text(manifest_path, json.dumps(m, ensure_ascii=False, indent=2))
    report(ctx, name, "passed", output=m["output_path"], image=info, latency_s=m["latency_s"],
           attempts=m["attempts"], neurons_estimate=est["neurons_estimate"])


def _find_image_a() -> Path | None:
    m = load_manifest(OUT / "images" / "candle_t2i_512.manifest.json")
    if m and m.get("status") == "passed" and (REPO_ROOT / m["output_path"]).exists():
        return REPO_ROOT / m["output_path"]
    return None


def t_image_t2i(ctx: Ctx) -> None:
    _image_test(ctx, "image-t2i", IMG_A_PROMPT, OUT / "images" / "candle_t2i_512", None, None)


def t_image_edit(ctx: Ctx) -> None:
    src = _find_image_a()
    if src is None:
        return report(ctx, "image-edit", "blocked", reason="Test A image not available")
    with Image.open(src) as im:
        ref = im.convert("RGB").resize((REF_SIZE, REF_SIZE), Image.LANCZOS)
    buf = io.BytesIO()
    ref.save(buf, format="PNG")
    ref_bytes = buf.getvalue()
    ref_meta = {"source": rel_path(src), "source_sha256": sha256_file(src),
                "resized_to": [REF_SIZE, REF_SIZE], "sent_as": "input_image_0 (PNG)",
                "sent_sha256": __import__("hashlib").sha256(ref_bytes).hexdigest()}
    _image_test(ctx, "image-edit", IMG_B_PROMPT, OUT / "images" / "candle_edit_glass_512",
                [ref_bytes], ref_meta)


def _synthetic_image(path: Path) -> Path:
    im = Image.new("RGB", (IMG_SIZE, IMG_SIZE), (20, 12, 6))
    d = ImageDraw.Draw(im)
    for r in range(200, 0, -10):
        c = int(255 * (1 - r / 200))
        d.ellipse([256 - r, 256 - r, 256 + r, 256 + r], fill=(c, int(c * 0.6), int(c * 0.2)))
    im.save(path)
    return path


def t_ffmpeg(ctx: Ctx) -> None:
    name = "ffmpeg-kenburns"
    ff, fp = resolve_executable(ctx.s.ffmpeg_path), resolve_executable(ctx.s.ffprobe_path)
    if not ff or not fp:
        return report(ctx, name, "blocked", reason="FFMPEG_PATH / FFPROBE_PATH not resolvable")
    folder = OUT / "video"
    folder.mkdir(parents=True, exist_ok=True)
    src = _find_image_a()
    source_kind = "cloudflare candle (Test A)"
    if src is None:
        src = _synthetic_image(folder / "synthetic_source.png")
        source_kind = "local synthetic image (Cloudflare output unavailable)"
    out = folder / "kenburns_3s_1280x720.mp4"
    vf = ("scale=2560:2560:flags=lanczos,crop=2560:1440,"
          "zoompan=z='1+0.05*on/72':x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':d=72:s=1280x720:fps=24,"
          "scale=out_range=tv,format=yuv420p")  # JPEG sources are full-range (yuvj420p)
    tmp = out.with_suffix(".partial.mp4")
    args = ["-y", "-i", str(src),
            "-f", "lavfi", "-i", "sine=frequency=220:sample_rate=48000:duration=3",
            "-filter_complex", f"[0:v]{vf}[v];[1:a]volume=0.05,aformat=channel_layouts=stereo[a]",
            "-map", "[v]", "-map", "[a]", "-t", "3",
            "-c:v", "libx264", "-preset", "medium", "-crf", "20", "-pix_fmt", "yuv420p", "-r", "24",
            "-c:a", "aac", "-b:a", "128k", "-movflags", "+faststart", str(tmp)]
    t0 = time.perf_counter()
    res = media.run_ffmpeg(ff, args)
    elapsed = round(time.perf_counter() - t0, 3)
    if res.returncode != 0:
        log_record(run_id=ctx.run_id, call_type=LOCAL_FFMPEG, stage="smoke", provider="ffmpeg",
                   operation=name, latency_s=elapsed, status="error", error_category="ffmpeg",
                   error_message=res.stderr[-500:], counts_against_quota=False)
        return report(ctx, name, "failed", error=res.stderr[-500:])
    tmp.replace(out)
    info = media.summarize_video(fp, out)
    decodable, decode_err = media.decode_check(ff, out)
    checks = {
        "resolution_1280x720": (info["width"], info["height"]) == (1280, 720),
        "duration_~3s": abs(info["duration_s"] - 3.0) <= 0.1,
        "fps_24": info["fps"] == 24.0,
        "video_h264": info["video_codec"] == "h264",
        "pix_fmt_yuv420p": info["pix_fmt"] == "yuv420p",
        "audio_aac": info["audio_codec"] == "aac",
        "decodable": decodable,
    }
    status = "passed" if all(checks.values()) else "failed"
    log_record(run_id=ctx.run_id, call_type=LOCAL_FFMPEG, stage="smoke", provider="ffmpeg",
               model=None, operation=name, counts_against_quota=False,
               params={"source": source_kind, "filter": vf, "video": "libx264 crf20 yuv420p 24fps",
                       "audio": "aac 128k, 220 Hz sine at 5% volume"},
               latency_s=elapsed, status="success" if status == "passed" else "error",
               actual_cost_usd=0.0, gpu_minutes=0.0, output_path=out, output_sha256=sha256_file(out),
               notes=json.dumps({"probe": info, "checks": checks}))
    m = {"test": name, "status": status, "source": source_kind, "source_path": rel_path(src),
         "probe": info, "checks": checks, "decode_errors": decode_err or None,
         "encode_seconds": elapsed, "output_path": rel_path(out), "output_sha256": sha256_file(out),
         "run_id": ctx.run_id, "review": {"playback_review": "pending"}}
    media.atomic_write_text(folder / "kenburns_3s_1280x720.manifest.json", json.dumps(m, indent=2))
    report(ctx, name, status, output=m["output_path"], source=source_kind, probe=info, checks=checks,
           encode_seconds=elapsed)


TESTS = {
    "preflight": t_preflight,
    "gemini-text": t_gemini_text,
    "image-t2i": t_image_t2i,
    "image-edit": t_image_edit,
    "ffmpeg": t_ffmpeg,
    "tts-primary": lambda ctx: t_tts(ctx, "tts-primary", ctx.s.gemini_tts_model),
    "tts-compare": lambda ctx: t_tts(ctx, "tts-compare", ctx.s.gemini_tts_fallback_model),
}
ALL_ORDER = ["preflight", "gemini-text", "image-t2i", "image-edit", "ffmpeg", "tts-primary", "tts-compare"]


def main(argv=None) -> int:
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except AttributeError:
        pass
    ap = argparse.ArgumentParser(description="Heritage Studio provider smoke tests")
    ap.add_argument("tests", nargs="*", help=f"one or more of: {', '.join(TESTS)} or 'all'")
    ap.add_argument("--list", action="store_true", help="list available tests")
    ap.add_argument("--force", action="store_true",
                    help="re-run even if the test already passed (still quota-guarded)")
    a = ap.parse_args(argv)
    if a.list or not a.tests:
        print("Available tests:", ", ".join(ALL_ORDER), "| all")
        return 0
    names = ALL_ORDER if a.tests == ["all"] else a.tests
    unknown = [n for n in names if n not in TESTS]
    if unknown:
        print("Unknown test(s):", unknown)
        return 2
    try:
        settings = load_settings()
    except ConfigError as e:
        print("Configuration error:", e)
        return 2
    ctx = Ctx(settings, a.force)
    print(f"run_id={ctx.run_id}")
    if "preflight" not in names:  # still check model availability cheaply before generation tests
        names = ["preflight", *names]
    for n in names:
        try:
            TESTS[n](ctx)
        except ConfigError as e:
            report(ctx, n, "blocked", reason=str(e))
        except Exception as e:  # noqa: BLE001 - keep going so other providers are still tested
            report(ctx, n, "failed", error=f"{type(e).__name__}: {e}")
    summary_path = OUT / f"summary_{ctx.run_id}.json"
    OUT.mkdir(parents=True, exist_ok=True)
    media.atomic_write_text(summary_path, json.dumps(ctx.results, ensure_ascii=False, indent=2, default=str))
    print("\nSummary:")
    for n, r in ctx.results.items():
        print(f"  {n:14s} {r['status']}")
    print(f"Details: {rel_path(summary_path)}; log: runs.jsonl")
    return 0 if all(r["status"].startswith("passed") for r in ctx.results.values()) else 1


if __name__ == "__main__":
    sys.exit(main())
