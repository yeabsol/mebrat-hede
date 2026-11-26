"""Cloudflare Workers AI adapter for FLUX.2 klein (multipart/form-data).

Request format (from Cloudflare's FLUX.2 docs/changelog; the klein-4B model page
only states that input is multipart): form fields `prompt`, `width`, `height`,
`seed`, optional `steps`/`guidance`, and reference images as files named
`input_image_0` .. `input_image_3`, each smaller than 512x512.
Response: JSON whose result holds `image` as a base64 string.
"""
from __future__ import annotations

import base64
from dataclasses import dataclass

import requests

from ..common.retry import ProviderError, classify_http, parse_retry_after
from ..common.runlog import sanitize_text

API = "https://api.cloudflare.com/client/v4/accounts/{account}/ai/run/{model}"
SEARCH = "https://api.cloudflare.com/client/v4/accounts/{account}/ai/models/search"

# Pricing from developers.cloudflare.com/workers-ai/platform/pricing (checked 2026-11-25)
NEURONS_PER_OUTPUT_TILE = 26.05
NEURONS_PER_INPUT_TILE = 5.37
USD_PER_OUTPUT_TILE = 0.000287
USD_PER_INPUT_TILE = 0.000059
FREE_NEURONS_PER_DAY = 10_000


@dataclass
class ImageResult:
    image_bytes: bytes
    request_id: str | None
    http_status: int


def tiles(width: int, height: int) -> int:
    """512x512 tiles covering an image (ceil in each dimension; Cloudflare does not
    document how partial tiles are counted, so this is a conservative estimate)."""
    return -(-width // 512) * -(-height // 512)


def estimate(width: int, height: int, ref_sizes: list[tuple[int, int]] | None = None) -> dict:
    out_t = tiles(width, height)
    in_t = sum(tiles(w, h) for w, h in (ref_sizes or []))
    return {
        "output_tiles": out_t,
        "input_tiles": in_t,
        "neurons_estimate": round(out_t * NEURONS_PER_OUTPUT_TILE + in_t * NEURONS_PER_INPUT_TILE, 2),
        "list_price_usd_estimate": round(out_t * USD_PER_OUTPUT_TILE + in_t * USD_PER_INPUT_TILE, 6),
    }


def _error_from_response(resp: requests.Response) -> ProviderError:
    body = resp.text[:2000]
    return ProviderError(
        category=classify_http(resp.status_code, body),
        message=sanitize_text(f"HTTP {resp.status_code}: {body}"),
        http_status=resp.status_code,
        retry_after_s=parse_retry_after(resp.headers.get("retry-after")),
        request_id=resp.headers.get("cf-ray"),
    )


def model_listed(account_id: str, token: str, model: str, timeout_s: int) -> bool:
    """Free metadata lookup: is the model in this account's Workers AI catalog?"""
    try:
        resp = requests.get(SEARCH.format(account=account_id),
                            headers={"Authorization": f"Bearer {token}"},
                            params={"search": model.rsplit("/", 1)[-1]}, timeout=timeout_s)
    except requests.RequestException as exc:
        raise ProviderError("network", sanitize_text(type(exc).__name__), reached_server=False) from None
    if resp.status_code != 200:
        raise _error_from_response(resp)
    return any(m.get("name") == model for m in resp.json().get("result", []))


def generate_image(account_id: str, token: str, model: str, prompt: str, *,
                   width: int, height: int, seed: int | None = None,
                   reference_images: list[bytes] | None = None,
                   timeout_s: int = 120) -> ImageResult:
    fields: dict = {
        "prompt": (None, prompt),
        "width": (None, str(width)),
        "height": (None, str(height)),
    }
    if seed is not None:
        fields["seed"] = (None, str(seed))
    for i, img in enumerate(reference_images or []):
        fields[f"input_image_{i}"] = (f"input_image_{i}.png", img, "image/png")
    try:
        resp = requests.post(API.format(account=account_id, model=model),
                             headers={"Authorization": f"Bearer {token}"},
                             files=fields, timeout=timeout_s)
    except requests.Timeout:
        raise ProviderError("timeout", "request timed out") from None
    except requests.ConnectionError as exc:
        raise ProviderError("network", sanitize_text(type(exc).__name__), reached_server=False) from None
    if resp.status_code != 200:
        raise _error_from_response(resp)
    try:
        payload = resp.json()
    except ValueError:
        raise ProviderError("bad_response", "response was not JSON",
                            http_status=resp.status_code, request_id=resp.headers.get("cf-ray")) from None
    result = payload.get("result", payload) if isinstance(payload, dict) else {}
    b64 = result.get("image") if isinstance(result, dict) else None
    if not b64:
        raise ProviderError("bad_response", sanitize_text(f"no image in response; keys={list(result)[:5]}"),
                            http_status=resp.status_code, request_id=resp.headers.get("cf-ray"))
    return ImageResult(base64.b64decode(b64), resp.headers.get("cf-ray"), resp.status_code)
