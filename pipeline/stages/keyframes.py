"""Keyframes stage (Cloudflare FLUX.2 klein 4B).

1. An environment reference (empty room, no people) is generated first.
2. Each non-personal shot is generated from style_block + image_prompt, optionally
   conditioned on the environment reference (input_image_0, resized < 512 px) so
   the room, palette and props stay consistent.
Square 1024x1024 masters with centred subjects: both 16:9 and 9:16 are centre crops.
Cache key = model + prompt + seed + size + reference hash + stage version.
"""
from __future__ import annotations

import io
from pathlib import Path

from PIL import Image

from ..common import manifest as mf
from ..common.cache import canonical_hash
from ..common.config import REPO_ROOT, Settings, assert_model_allowed
from ..common.media import atomic_write_bytes, detect_image_format, validate_image
from ..common.retry import ProviderError, call_with_retries
from ..common.runlog import CACHE_HIT, MODEL_CALL, log_record, sha256_file
from ..providers import cloudflare

STAGE_VERSION = 1
OUT = REPO_ROOT / "outputs" / "keyframes"
REF_SIZE = 496
COND_PREFIX = ("Use image 0 only as the reference for the room, furniture, props, colour palette and "
               "photographic style; keep them consistent. ")


class KeyframeError(RuntimeError):
    pass


def _ref_bytes(path: Path) -> bytes:
    with Image.open(path) as im:
        im = im.convert("RGB").resize((REF_SIZE, REF_SIZE), Image.LANCZOS)
        buf = io.BytesIO()
        im.save(buf, format="PNG")
        return buf.getvalue()


def _generate(item: str, prompt: str, seed: int, size: int, ref: Path | list[Path] | None, out_stem: Path,
              settings: Settings, model: str, run_id: str, runs_file: Path | None, generate=None) -> dict:
    paths = ref if isinstance(ref, list) else ([ref] if ref else [])
    est = cloudflare.estimate(size, size, [(REF_SIZE, REF_SIZE)] * len(paths))
    params = {"item": item, "prompt": prompt, "width": size, "height": size, "seed": seed,
              "reference_hashes": [sha256_file(p) for p in paths], "steps": "provider default"}
    refs = [_ref_bytes(p) for p in paths] or None
    state: dict = {}
    if generate is None:
        acct, tok = Settings.secret("CLOUDFLARE_ACCOUNT_ID"), Settings.secret("CLOUDFLARE_API_TOKEN")
        generate = lambda: cloudflare.generate_image(  # noqa: E731
            acct, tok, model, prompt, width=size, height=size, seed=seed,
            reference_images=refs, timeout_s=settings.request_timeout_s)

    def attempt(_a):
        r = generate()
        ext = {"jpeg": ".jpg", "png": ".png", "webp": ".webp"}.get(detect_image_format(r.image_bytes), ".bin")
        path = out_stem.with_suffix(ext)
        atomic_write_bytes(path, r.image_bytes)
        state["path"], state["rid"] = path, r.request_id
        return r

    def on_attempt(a, result, err, latency):
        rec = dict(run_id=run_id, call_type=MODEL_CALL, stage="keyframes", provider="cloudflare", model=model,
                   operation=item, params=params, seed=seed, attempt=a, max_attempts=settings.max_attempts,
                   latency_s=round(latency, 3))
        if err is None:
            rec.update(status="success", counts_against_quota=True, provider_request_id=state["rid"],
                       usage={"neurons_estimate": est["neurons_estimate"], "source": "estimate"},
                       actual_cost_usd=0.0, list_price_usd_estimate=est["list_price_usd_estimate"],
                       pricing_assumptions="Workers AI per-512px-tile price; within 10k free neurons/day",
                       output_path=state["path"], output_sha256=sha256_file(state["path"]))
            state["latency"] = round(latency, 3)
        else:
            rec.update(status="error", counts_against_quota=err.reached_server, http_status=err.http_status,
                       provider_request_id=err.request_id, error_category=err.category,
                       error_message=err.message)
        log_record(runs_file, **rec)

    call_with_retries(attempt, max_attempts=settings.max_attempts, on_attempt=on_attempt)
    info = validate_image(state["path"])
    return {"path": state["path"], "image": info, "latency_s": state.get("latency"),
            "neurons_estimate": est["neurons_estimate"]}


def run(sb: dict, settings: Settings, run_id: str, *, only: str | None = None, out_dir: Path = OUT,
        runs_file: Path | None = None, generate_factory=None) -> dict:
    model = settings.image_model
    assert_model_allowed(model, settings)
    man_path = out_dir / "manifest.json"
    man = mf.load(man_path)
    out_dir.mkdir(parents=True, exist_ok=True)
    report: dict[str, dict] = {}
    gen = (lambda *a: generate_factory(*a)) if generate_factory else (lambda *a: None)

    def cached_or_generate(item, prompt, seed, size, ref):
        key = canonical_hash({"v": STAGE_VERSION, "model": model, "prompt": prompt, "seed": seed,
                              "size": size, "ref_sha256": sha256_file(ref) if ref else None})
        entry = man["items"].get(item)
        if mf.is_valid(entry, key, validate_image):
            log_record(runs_file, run_id=run_id, call_type=CACHE_HIT, stage="keyframes", provider="cloudflare",
                       model=model, operation=item, status="cache_hit", counts_against_quota=False,
                       output_path=REPO_ROOT / entry["path"], output_sha256=entry["sha256"])
            report[item] = {"status": "cached", "path": entry["path"]}
            return REPO_ROOT / entry["path"]
        r = _generate(item, prompt, seed, size, ref, out_dir / item, settings, model, run_id, runs_file,
                      gen(item, prompt, seed, size, ref))
        man["items"][item] = mf.entry_for(r["path"], key, image=r["image"], seed=seed,
                                          latency_s=r["latency_s"], neurons_estimate=r["neurons_estimate"],
                                          conditioned_on=ref.name if ref else None)
        mf.save(man_path, man)
        report[item] = {"status": "generated", "path": man["items"][item]["path"], "latency_s": r["latency_s"]}
        return r["path"]

    env = sb["environment_reference"]
    try:
        env_path = cached_or_generate("env_reference", f"{sb['style_block']} {env['prompt']}",
                                      env["seed"], env["size"], None)
        for shot in sb["shots"]:
            sid = shot["id"]
            if only and sid != only:
                continue
            ref = env_path if shot.get("condition_on_environment") else None
            prompt = (COND_PREFIX if ref else "") + f"{sb['style_block']} {shot['visual']['image_prompt']} " \
                     f"Lighting: {shot['visual']['lighting']}. Shot size: {shot['visual']['shot_size']}."
            cached_or_generate(sid, prompt, shot["seed"], env["size"], ref)
    except ProviderError as e:
        mf.save(man_path, man)
        raise KeyframeError(str(e)) from None
    return report
