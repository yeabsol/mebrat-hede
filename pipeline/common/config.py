"""Load settings from .env without ever printing secret values.

Design choice: one small dataclass instead of scattered os.getenv calls, so every
module sees the same validated values and secrets live in exactly one place.
"""
from __future__ import annotations

import os
import shutil
from dataclasses import dataclass, field
from pathlib import Path

from dotenv import load_dotenv

REPO_ROOT = Path(__file__).resolve().parents[2]

SECRET_KEYS = ("GEMINI_API_KEY", "CLOUDFLARE_ACCOUNT_ID", "CLOUDFLARE_API_TOKEN")

# Models that may be called automatically. Anything else is refused.
# "basis" records WHY we believe the call is free, so the decision is auditable.
APPROVED_MODELS: dict[str, dict] = {
    "gemini-3.8-flash": {
        "provider": "gemini",
        "basis": "Gemini API pricing page lists a 'Free of charge' free tier (checked 2026-11-25); "
                 "project has no billing (paid-only models show zero quota on dashboard).",
    },
    "gemini-3.8-flash-tts": {
        "provider": "gemini",
        "basis": "Free tier listed on pricing page; dashboard shows free-tier limits 3 RPM / 10 RPD.",
    },
    "gemini-3.8-flash-lite-tts": {
        "provider": "gemini",
        "basis": "Free tier listed on pricing page; dashboard shows free-tier limits 3 RPM / 10 RPD.",
    },
    "@cf/black-forest-labs/flux-2-klein-4b": {
        "provider": "cloudflare",
        "basis": "Within Workers AI free allocation of 10,000 neurons/day (about 26 neurons per "
                 "512x512 output tile); requests beyond the allocation fail on Workers Free.",
    },
}

# Frontier models: never called unless ALLOW_PAID_MODELS=true AND the caller passes
# an explicit per-call approval. The smoke test never does either.
PAID_MODELS = {
    "gemini-nano-banana-2.1", "gemini-omni-1.2-flash", "lyria-3.5", "lyria-3-pro",
}


class ConfigError(RuntimeError):
    """Raised for missing or invalid configuration (never contains secret values)."""


def _bool(value: str | None, default: bool = False) -> bool:
    if value is None or value.strip() == "":
        return default
    return value.strip().lower() in {"1", "true", "yes", "on"}


def _int(name: str, default: int) -> int:
    raw = os.getenv(name, "").strip()
    if not raw:
        return default
    try:
        return int(raw)
    except ValueError as exc:
        raise ConfigError(f"{name} must be an integer") from exc


@dataclass(frozen=True)
class Settings:
    gemini_text_model: str
    gemini_tts_model: str
    gemini_tts_fallback_model: str
    gemini_tts_voice: str
    image_model: str
    ffmpeg_path: str
    ffprobe_path: str
    allow_paid_models: bool
    max_attempts: int
    request_timeout_s: int
    tts_rpm_limit: int
    tts_rpd_limit: int
    tts_min_interval_s: int
    quota_reset_utc_hour: int
    warnings: tuple[str, ...] = field(default_factory=tuple)

    # Secrets are read on demand and never stored in the dataclass repr.
    @staticmethod
    def secret(name: str) -> str:
        if name not in SECRET_KEYS:
            raise ConfigError(f"{name} is not a known secret")
        value = os.getenv(name, "").strip()
        if not value:
            raise ConfigError(f"{name} is missing or empty in .env")
        return value


def load_settings(env_file: Path | None = None) -> Settings:
    load_dotenv(env_file or REPO_ROOT / ".env", override=False)
    warnings: list[str] = []
    if os.getenv("MAX_RETRIES") and not os.getenv("MAX_ATTEMPTS"):
        warnings.append("MAX_RETRIES is obsolete; set MAX_ATTEMPTS (total attempts). Using 3.")
    max_attempts = _int("MAX_ATTEMPTS", 3)
    if not 1 <= max_attempts <= 5:
        raise ConfigError("MAX_ATTEMPTS must be between 1 and 5")
    return Settings(
        gemini_text_model=os.getenv("GEMINI_TEXT_MODEL", "gemini-3.8-flash"),
        gemini_tts_model=os.getenv("GEMINI_TTS_MODEL", "gemini-3.8-flash-tts"),
        gemini_tts_fallback_model=os.getenv("GEMINI_TTS_FALLBACK_MODEL", "gemini-3.8-flash-lite-tts"),
        gemini_tts_voice=os.getenv("GEMINI_TTS_VOICE", "Charon"),
        image_model=os.getenv("IMAGE_MODEL", "@cf/black-forest-labs/flux-2-klein-4b"),
        ffmpeg_path=os.getenv("FFMPEG_PATH", "").strip() or "ffmpeg",
        ffprobe_path=os.getenv("FFPROBE_PATH", "").strip() or "ffprobe",
        allow_paid_models=_bool(os.getenv("ALLOW_PAID_MODELS"), False),
        max_attempts=max_attempts,
        request_timeout_s=_int("REQUEST_TIMEOUT_SECONDS", 120),
        tts_rpm_limit=_int("TTS_RPM_LIMIT", 3),
        tts_rpd_limit=_int("TTS_RPD_LIMIT", 10),
        tts_min_interval_s=_int("TTS_MIN_INTERVAL_SECONDS", 21),
        quota_reset_utc_hour=_int("QUOTA_RESET_UTC_HOUR", 8),
        warnings=tuple(warnings),
    )


def credential_status() -> dict[str, bool]:
    """Report which secrets are present, as booleans only."""
    return {name: bool(os.getenv(name, "").strip()) for name in SECRET_KEYS}


def assert_model_allowed(model: str, settings: Settings) -> dict:
    """Refuse any model that is not explicitly allowlisted as free."""
    if model in PAID_MODELS:
        raise ConfigError(f"{model} is a paid frontier model; automatic calls are disabled")
    if model not in APPROVED_MODELS:
        raise ConfigError(
            f"{model} is not in the approved free-model allowlist; billing status unverified, refusing"
        )
    return APPROVED_MODELS[model]


def resolve_executable(path_or_name: str) -> str | None:
    """Return a usable executable path, or None if it cannot be found."""
    p = Path(path_or_name)
    if p.is_file():
        return str(p)
    return shutil.which(path_or_name)
