# ARCHITECTURE.md

Status: **Stage 1.4.** Shared helpers, provider adapters and smoke tests are implemented. Production
stages are **designed here but not yet implemented** (Stage 2). Sections marked *planned* describe
intended behaviour, not existing code.

## 1. Shape

```
storyboard.json ──validate (schema/)──► script ► narration ► keyframes ► shots ► music ► assemble
      (contract)                            │         │           │          │       │        │
                                            └── outputs/<stage>/… + per-stage manifest.json ───┘
                     every provider attempt / local op / cache hit ──► runs.jsonl
```

| Layer | Path | Status |
|---|---|---|
| Config, secrets, allowlist | `pipeline/common/config.py` | implemented |
| Structured log | `pipeline/common/runlog.py` | implemented |
| Quota ledger (from runs.jsonl) | `pipeline/common/quota.py` | implemented |
| Bounded retries | `pipeline/common/retry.py` | implemented |
| Media validation, atomic writes, FFmpeg | `pipeline/common/media.py` | implemented |
| Cache keys | `pipeline/common/cache.py` | narration key implemented; others planned |
| Gemini adapter (text, TTS via Interactions API) | `pipeline/providers/gemini.py` | implemented |
| Cloudflare FLUX.2 klein adapter | `pipeline/providers/cloudflare.py` | implemented |
| Smoke tests | `scripts/smoke_test.py` | implemented |
| Schema + semantic validation | `schema/storyboard.schema.json`, `pipeline/storyboard.py` | implemented |
| Stage manifests (atomic, artifact last) | `pipeline/common/manifest.py` | implemented |
| script / narration / timing / radio cut stages | `pipeline/stages/` | implemented |
| CLI | `main.py` (validate, script, narration [--shot], timing, radio-cut) | implemented |
| keyframes / shots / assemble stages, `film` command | `pipeline/stages/`, `main.py film` | implemented; earlier exports used empty-room stand-ins |
| Colab music runner + log merge | `colab/run_music.py`, `pipeline/merge_colab.py` | implemented (Wan: not used; FFmpeg fallback) |

## 2. Contracts
- `storyboard.json` holds everything that determines output: shot IDs, durations, narration (Amharic
  and English), image and motion prompts, seeds, the style block, reference IDs, music cues, model
  choices and a `reason` per shot. It is validated against `schema/storyboard.schema.json` (JSON Schema
  2020-12) before every run.
- Each stage reads the storyboard plus upstream manifests and writes only `outputs/<stage>/` (or
  `private/generated/<stage>/` for review candidates) plus its own `manifest.json`.

## 3. Logging (implemented)
One JSON line per event in `runs.jsonl`, with `call_type` set to one of:
- `model_call`: a generation request; **every attempt**, including failures
- `metadata_call`: a free lookup
- `local_ffmpeg`: a deterministic, non-AI operation
- `cache_hit`: no request made

Fields: `ts, run_id, stage, provider, model, operation, params (sanitized), seed, attempt,
max_attempts, counts_against_quota, latency_s, status, http_status, provider_request_id, usage,
actual_cost_usd, list_price_usd_estimate, pricing_assumptions, gpu_minutes, error_category,
error_message, output_path (repo-relative), output_sha256, notes`. Unknown values are `null`.
Secrets, auth headers, binary data and absolute personal paths are stripped before writing.

## 4. Failure handling (implemented)
- **No SDK-level retries.** Gemini uses `HttpRetryOptions(attempts=1)`; without it the Interactions
  client makes 5 attempts. Each adapter call is exactly one request.
- `call_with_retries`: at most `MAX_ATTEMPTS` (3) total attempts, with exponential backoff and full
  jitter, honouring `Retry-After`. TTS is capped at 2 attempts.
- Errors that are never retried: `auth`, `invalid_request`, `unsupported_model`, `quota_daily`.
  Retried: `rate_limit`, `server`, `timeout`, `network`.
- Budget guard before each TTS attempt: refuse if today's ledger count has reached `TTS_RPD_LIMIT`,
  and wait so attempts are at least `TTS_MIN_INTERVAL_SECONDS` (21 s) apart.
- Request timeout: `REQUEST_TIMEOUT_SECONDS` (120).
- Fallbacks *(planned)*:
  - Wan fails or is out of quota → FFmpeg Ken Burns.
  - Primary TTS exhausted → Flash-Lite TTS, recorded as a voice-consistency trade-off.
  - klein fails → FLUX.1 schnell.

## 5. Caching and selective regeneration (*planned for Stage 2*)

**Cache key per artifact** = SHA-256 of canonical JSON containing only what determines that artifact:

| Stage | Key inputs |
|---|---|
| narration (per shot) | Amharic text, TTS model, voice, style, audio format, key version *(implemented: `narration_cache_key`)* |
| reference sheet | style block, character description, **content hashes of the private reference files** (not their paths), model, seed, size |
| keyframe (per shot) | image prompt, style block, reference-sheet output hash, model, seed, size |
| moving shot (per shot) | keyframe hash, motion prompt, backend (wan or ffmpeg), backend params, **target duration** |
| music | cue sheet, caption, BPM, key, duration, seed, model and version |
| assembly | all upstream output hashes, subtitle text, timing table, mix params, export profile |

Every key also includes a **stage code version** (a constant bumped when the stage logic changes) and
the **schema version**. It does not include unrelated `.env` values, so changing `LOG_LEVEL` never
invalidates anything.

**Validation of cached artifacts:** a cache hit requires the manifest key to match, the file to exist,
its SHA-256 to match the manifest, and a cheap media check to pass (WAV header and duration, image
decode, ffprobe stream check). Anything else means regenerate.

**Atomic writes:** artifact → `*.partial` → `os.replace`, then manifest → `*.partial` →
`os.replace`. The manifest is written **last**, so a crash never leaves a manifest pointing at a
half-written file.

**Narration timing dependency (the key rule):** shot duration = max(provisional duration, measured
narration duration + padding). Changing one narration line therefore:
1. regenerates **only that shot's narration** (1 TTS request);
2. recomputes the timing table, which is local and free;
3. regenerates that shot's **moving shot only if its duration changed**. FFmpeg Ken Burns is cheap
   and local. A Wan clip is reused and trimmed or held, not regenerated;
4. re-runs **assembly** (subtitles, mix, exports), which is local and cheap;
5. leaves **images and music alone**. Music is fitted in assembly by trimming, fading or looping a
   section, so a small timing change never triggers a new ACE-Step run. Regenerating music needs an
   explicit `--force music`.

Changing one keyframe prompt regenerates that keyframe, then that shot's motion, then assembly.
CLI flags *(planned)*: `--only shot_07`, `--stage narration`, `--force`, `--dry-run` (prints what
would regenerate and the expected request count per model, without calling anything).

## 6. Colab and GPU work (*planned*)
- Pinned GPU dependencies in `colab/requirements-colab.txt`, separate from the local
  `requirements.txt`. The local machine never installs torch.
- `colab/run_music.py` (ACE-Step 1.5) and `colab/run_wan.py` (Wan 2.2 TI2V-5B, draft at 480p) are
  **executable scripts**, not hand-run notebook cells. A thin notebook clones the repo at a commit,
  mounts Drive, and runs them.
- They read `storyboard.json`, skip jobs whose cache key already has a validated output, **save each
  output immediately** (sessions time out), and append to `colab_runs.jsonl` with measured
  `latency_s`, `gpu_minutes` (wall-clock while on the GPU), GPU name and VRAM peak.
- **Log merge:** locally, `pipeline merge-colab <file>` *(planned)* validates each line, de-duplicates
  by `(run_id, operation, attempt)`, tags `origin: colab`, re-sanitizes, and appends to runs.jsonl.
  It never rewrites existing lines.
- **Provenance labels** in manifests:
  - `generated_by: pipeline`: automated, local or API
  - `generated_by: colab_runner`: our script, run manually on Colab
  - `imported`: a file brought in by hand, with its hash and how it was made
- **Wan fallback:** if Wan is unavailable, out of quota, or the clip fails review, the shots stage
  automatically uses FFmpeg Ken Burns over the approved keyframe, varying the direction between
  consecutive shots. The film never blocks on the GPU.

## 7. Generation and replay

Generate the synthetic family from the storyboard and the text-only actor descriptions. Reuse cached images and the selected score for replay. Keyframe and shot caches depend on upstream content hashes.
