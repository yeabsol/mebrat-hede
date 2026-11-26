"""Cache keys shared by the smoke test and the future production stages.

A cache key is the SHA-256 of the canonical JSON of exactly the inputs that
determine an artifact. If the key matches and the file still validates, the
artifact is reused and no request is sent.

`narration_cache_key` is deliberately used by BOTH the smoke test and (in
Stage 2) the narration stage: an approved Shot 7 smoke-test WAV can then be
reused as production narration without a second API request, provided the
text, model, voice, style and output format are identical.
"""
from __future__ import annotations

import hashlib
import json

NARRATION_KEY_VERSION = 1


def canonical_hash(obj: dict) -> str:
    blob = json.dumps(obj, sort_keys=True, ensure_ascii=False, separators=(",", ":"))
    return hashlib.sha256(blob.encode("utf-8")).hexdigest()


def narration_cache_key(*, text: str, model: str, voice: str, style: str,
                        audio_mime: str = "audio/wav", sample_rate_hz: int = 24000) -> str:
    return canonical_hash({
        "kind": "narration",
        "key_version": NARRATION_KEY_VERSION,
        "text": text.strip(),
        "model": model,
        "voice": voice,
        "style": style.strip(),
        "audio_mime": audio_mime,
        "sample_rate_hz": sample_rate_hz,
    })
