"""Offline tests for shared helpers. No network, no real providers."""
from __future__ import annotations

import datetime as dt
import json
import wave
from pathlib import Path

import pytest
from PIL import Image

from pipeline.common import media, quota
from pipeline.common.cache import narration_cache_key
from pipeline.common.config import ConfigError, assert_model_allowed, load_settings
from pipeline.common.retry import ProviderError, call_with_retries, classify_http
from pipeline.common.runlog import MODEL_CALL, log_record, sanitize_text


# ---------------------------------------------------------------- config / allowlist
def test_paid_and_unknown_models_are_refused(monkeypatch):
    s = load_settings(env_file=Path("does-not-exist.env"))
    with pytest.raises(ConfigError):
        assert_model_allowed("gemini-nano-banana-2.1", s)
    with pytest.raises(ConfigError):
        assert_model_allowed("some-new-model", s)
    assert assert_model_allowed("gemini-3.8-flash-tts", s)["provider"] == "gemini"


# ---------------------------------------------------------------- sanitizing
def test_secret_values_are_redacted(monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", "AIzaFAKEKEY1234567890")
    out = sanitize_text("error for key AIzaFAKEKEY1234567890 and Bearer abc.def-123")
    assert "AIzaFAKEKEY1234567890" not in out
    assert "abc.def-123" not in out


def test_log_record_rejects_unknown_fields(tmp_path):
    with pytest.raises(ValueError):
        log_record(runs_file=tmp_path / "r.jsonl", not_a_field=1)


def test_log_record_fills_nulls_and_omits_bytes(tmp_path):
    f = tmp_path / "r.jsonl"
    rec = log_record(runs_file=f, call_type=MODEL_CALL, model="m", params={"img": b"\x00" * 10})
    assert rec["latency_s"] is None and rec["gpu_minutes"] is None
    assert rec["params"]["img"] == "<10 bytes omitted>"
    assert json.loads(f.read_text(encoding="utf-8").strip())["model"] == "m"


# ---------------------------------------------------------------- quota ledger
def _write(f: Path, ts: dt.datetime, model: str, counts=True, call_type=MODEL_CALL):
    with open(f, "a", encoding="utf-8") as fh:
        fh.write(json.dumps({"ts": ts.isoformat(), "call_type": call_type, "model": model,
                             "counts_against_quota": counts}) + "\n")


def test_window_start_at_reset_hour():
    now = dt.datetime(2026, 11, 26, 7, 59, tzinfo=dt.timezone.utc)
    assert quota.window_start(now, 8) == dt.datetime(2026, 11, 25, 8, tzinfo=dt.timezone.utc)
    now = dt.datetime(2026, 11, 26, 8, 0, tzinfo=dt.timezone.utc)
    assert quota.window_start(now, 8) == dt.datetime(2026, 11, 26, 8, tzinfo=dt.timezone.utc)


def test_budget_counts_only_this_model_this_window(tmp_path):
    f = tmp_path / "runs.jsonl"
    now = dt.datetime.now(dt.timezone.utc)
    for _ in range(3):
        _write(f, now, "tts-a")
    _write(f, now, "tts-b")
    _write(f, now, "tts-a", counts=False)               # never reached server
    _write(f, now, "tts-a", call_type="cache_hit")       # no request
    _write(f, now - dt.timedelta(days=2), "tts-a")       # older window
    assert quota.remaining_today("tts-a", 10, now.hour, runs_file=f) in (7,)
    for _ in range(7):
        _write(f, now, "tts-a")
    with pytest.raises(quota.QuotaExhausted):
        quota.ensure_budget("tts-a", 10, now.hour, runs_file=f)


def test_rate_slot_waits_for_min_interval(tmp_path):
    f = tmp_path / "runs.jsonl"
    _write(f, dt.datetime.now(dt.timezone.utc), "tts-a")
    slept = []
    quota.wait_for_rate_slot("tts-a", 21, 0, runs_file=f, sleep=slept.append)
    assert slept and 19 < slept[0] <= 21


# ---------------------------------------------------------------- retries
def test_classify_http():
    assert classify_http(401, "") == "auth"
    assert classify_http(429, "Quota exceeded: GenerateRequestsPerDayPerProjectPerModel-FreeTier") == "quota_daily"
    assert classify_http(429, "rate limit per minute") == "rate_limit"
    assert classify_http(503, "") == "server"
    assert classify_http(404, "") == "unsupported_model"


def test_no_retry_on_auth_or_daily_quota():
    for cat in ("auth", "quota_daily", "invalid_request", "unsupported_model"):
        calls = []

        def fn(attempt):
            calls.append(attempt)
            raise ProviderError(cat, "x")
        with pytest.raises(ProviderError):
            call_with_retries(fn, max_attempts=3, on_attempt=lambda *a: None, sleep=lambda s: None)
        assert calls == [1], cat


def test_retry_honours_retry_after_and_logs_every_attempt():
    logged, slept = [], []

    def fn(attempt):
        if attempt < 3:
            raise ProviderError("rate_limit", "slow down", http_status=429, retry_after_s=5)
        return "ok"
    out = call_with_retries(fn, max_attempts=3, on_attempt=lambda a, r, e, t: logged.append((a, e is None)),
                            sleep=slept.append, min_delay_s=0)
    assert out == "ok"
    assert logged == [(1, False), (2, False), (3, True)]
    assert slept == [5, 5]


def test_attempts_are_bounded():
    calls = []

    def fn(attempt):
        calls.append(attempt)
        raise ProviderError("server", "boom", http_status=500)
    with pytest.raises(ProviderError):
        call_with_retries(fn, max_attempts=3, on_attempt=lambda *a: None, sleep=lambda s: None)
    assert calls == [1, 2, 3]


# ---------------------------------------------------------------- media + cache
def test_wav_validation(tmp_path):
    p = tmp_path / "a.wav"
    p.write_bytes(media.pcm16_to_wav(b"\x00\x00" * 24000))
    info = media.validate_wav(p)
    assert info["sample_rate_hz"] == 24000 and info["channels"] == 1 and info["duration_s"] == 1.0
    bad = tmp_path / "b.wav"
    bad.write_bytes(b"not audio")
    with pytest.raises(media.MediaError):
        media.validate_wav(bad)


def test_image_validation(tmp_path):
    p = tmp_path / "i.png"
    Image.new("RGB", (64, 32)).save(p)
    assert media.validate_image(p)["width"] == 64


def test_narration_cache_key_is_stable_and_sensitive():
    base = dict(text="ሰላም", model="m", voice="Charon", style="warm")
    k = narration_cache_key(**base)
    assert k == narration_cache_key(**{**base, "text": " ሰላም "})   # whitespace-insensitive
    assert k != narration_cache_key(**{**base, "voice": "Kore"})
    assert k != narration_cache_key(**{**base, "style": "cold"})


def test_gemini_client_has_no_hidden_retries():
    from pipeline.providers import gemini
    client = gemini.make_client("dummy-key-not-used", 120)   # no request is sent
    assert gemini.sdk_retry_count(client) == 0


def test_interactions_503_is_classified_as_retryable_server_error():
    """Regression: a real 503 from interactions.create was mis-classified as 'unknown'."""
    from google.genai import _interactions_errors as ix
    from pipeline.providers import gemini
    try:
        import httpx
    except ImportError:
        import httpx2 as httpx
    req = httpx.Request("POST", "https://example.invalid/v1beta/interactions")
    resp = httpx.Response(503, request=req, headers={"retry-after": "7"})
    exc = ix.InternalServerError("high demand", response=resp, body={"error": {"code": "service_unavailable"}})
    err = gemini._to_provider_error(exc)
    assert err.category == "server" and err.http_status == 503 and err.retry_after_s == 7
