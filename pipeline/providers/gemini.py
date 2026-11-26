"""Gemini adapter (text + TTS) using the Interactions API of google-genai.

Important, verified in the installed google-genai 3.6.1 source:
the Interactions client defaults to 5 attempts (4 hidden retries on 408/409/429/5xx)
when HttpOptions.retry_options is unset. We set HttpRetryOptions(attempts=1) so
each call is exactly one request and our own logged retry loop is in control.

Privacy: `store=False` asks the API not to store the interaction for later retrieval.
"""
from __future__ import annotations

import base64
import json
from dataclasses import dataclass
from typing import Any

from google import genai
from google.genai import types
from google.genai import errors as genai_errors

from ..common.retry import ProviderError, classify_http, parse_retry_after
from ..common.runlog import sanitize_text

try:
    from google.genai._gaos.errors import GenAiError, NoResponseError
except ImportError:  # pragma: no cover - SDK layout changed
    GenAiError = NoResponseError = None  # type: ignore

# The Interactions client raises its own error family (found when a real 503 was
# mis-classified as "unknown" during the Stage 1.4 smoke test; see FAILURES.md).
try:
    from google.genai import _interactions_errors as ix_errors
except ImportError:  # pragma: no cover
    ix_errors = None  # type: ignore

try:
    import httpx
except ImportError:  # pragma: no cover
    import httpx2 as httpx  # type: ignore


@dataclass
class GeminiResult:
    interaction_id: str | None
    status: str | None
    service_tier: str | None
    usage: dict | None
    text: str | None = None
    audio_bytes: bytes | None = None
    audio_mime: str | None = None


def make_client(api_key: str, timeout_s: int) -> genai.Client:
    http_options = types.HttpOptions(
        api_version="v1beta",
        timeout=timeout_s * 1000,  # milliseconds
        retry_options=types.HttpRetryOptions(attempts=1),  # no hidden SDK retries
    )
    return genai.Client(api_key=api_key, http_options=http_options)


def sdk_retry_count(client: genai.Client) -> int | None:
    """How many automatic retries the Interactions client would make (expect 0)."""
    try:
        return client.interactions.sdk_configuration.retry_config.max_retries
    except AttributeError:
        return None


def _to_provider_error(exc: Exception) -> ProviderError:
    if ix_errors is not None and isinstance(exc, ix_errors.APIStatusError):
        body = exc.body if isinstance(exc.body, str) else json.dumps(exc.body, default=str)
        headers = getattr(exc.response, "headers", None) or {}
        return ProviderError(
            category=classify_http(exc.status_code, body),
            message=sanitize_text(f"HTTP {exc.status_code}: {body}"),
            http_status=exc.status_code,
            retry_after_s=parse_retry_after(headers.get("retry-after")),
            request_id=headers.get("x-request-id"),
        )
    if ix_errors is not None and isinstance(exc, ix_errors.APITimeoutError):
        return ProviderError("timeout", "request timed out")  # may have reached server: counted
    if ix_errors is not None and isinstance(exc, ix_errors.APIConnectionError):
        return ProviderError("network", sanitize_text(str(exc)), reached_server=False)
    if GenAiError is not None and isinstance(exc, GenAiError):
        body = exc.body or ""
        retry_after = parse_retry_after(exc.headers.get("retry-after")) if exc.headers else None
        return ProviderError(
            category=classify_http(exc.status_code, body),
            message=sanitize_text(f"HTTP {exc.status_code}: {body or exc.message}"),
            http_status=exc.status_code,
            retry_after_s=retry_after,
            request_id=(exc.headers.get("x-request-id") if exc.headers else None),
        )
    if isinstance(exc, genai_errors.APIError):
        body = str(exc)
        return ProviderError(category=classify_http(exc.code, body),
                             message=sanitize_text(body), http_status=exc.code)
    if isinstance(exc, httpx.TimeoutException):
        # The server may have processed it, so it is counted against quota.
        return ProviderError("timeout", sanitize_text(str(exc) or "request timed out"))
    if isinstance(exc, httpx.ConnectError):
        return ProviderError("network", sanitize_text(str(exc)), reached_server=False)
    if NoResponseError is not None and isinstance(exc, NoResponseError):
        return ProviderError("network", sanitize_text(str(exc)))
    return ProviderError("unknown", sanitize_text(f"{type(exc).__name__}: {exc}"))


def _usage(interaction: Any) -> dict | None:
    u = getattr(interaction, "usage", None)
    if u is None:
        return None
    try:
        return u.model_dump(exclude_none=True)
    except AttributeError:
        return dict(u) if isinstance(u, dict) else {"raw": str(u)}


def get_model_info(client: genai.Client, model: str) -> dict:
    """Free metadata lookup: confirms the model ID exists for this key. No generation."""
    try:
        m = client.models.get(model=model)
    except Exception as exc:  # noqa: BLE001 - normalized below
        raise _to_provider_error(exc) from None
    return {
        "name": getattr(m, "name", None),
        "display_name": getattr(m, "display_name", None),
        "input_token_limit": getattr(m, "input_token_limit", None),
        "output_token_limit": getattr(m, "output_token_limit", None),
    }


def generate_text(client: genai.Client, model: str, prompt: str) -> GeminiResult:
    try:
        it = client.interactions.create(
            model=model,
            input=[{"type": "user_input", "content": [{"type": "text", "text": prompt}]}],
            store=False,
        )
    except Exception as exc:  # noqa: BLE001
        raise _to_provider_error(exc) from None
    return GeminiResult(
        interaction_id=getattr(it, "id", None), status=str(getattr(it, "status", None)),
        service_tier=getattr(it, "service_tier", None), usage=_usage(it),
        text=getattr(it, "output_text", None),
    )


def synthesize_speech(client: genai.Client, model: str, text: str, voice: str,
                      style: str) -> GeminiResult:
    """One TTS request. `text` is spoken verbatim; `style` goes in speech_metadata
    so it steers delivery without being read aloud (per the official docs)."""
    content = {
        "type": "text",
        "text": text,
        "annotations": [{"type": "speech_metadata", "style": style}],
    }
    try:
        it = client.interactions.create(
            model=model,
            input=[{"type": "user_input", "content": [content]}],
            response_format={"type": "audio"},
            generation_config={"speech_config": [{"voice": voice}]},
            store=False,
        )
    except Exception as exc:  # noqa: BLE001
        raise _to_provider_error(exc) from None
    audio = getattr(it, "output_audio", None)
    data = getattr(audio, "data", None) if audio is not None else None
    if not data:
        raise ProviderError("empty_response", "interaction returned no audio",
                            request_id=getattr(it, "id", None))
    return GeminiResult(
        interaction_id=getattr(it, "id", None), status=str(getattr(it, "status", None)),
        service_tier=getattr(it, "service_tier", None), usage=_usage(it),
        audio_bytes=base64.b64decode(data), audio_mime=getattr(audio, "mime_type", None),
    )
