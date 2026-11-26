# COSTS.md: measured cost, latency and quota

Every figure in §3–§4 comes from `runs.jsonl`. Anything not measured is labelled *estimate*,
*unverified* or *pending*. **Actual spend so far: $0.00.** No billing is attached to any provider,
per the developer.

## 1. Observed free-tier limits

**Google AI Studio rate-limit dashboard** (recorded by the developer, 2026-11-25). The dashboard
shows limits and historical peak usage, not remaining quota.

| Model (dashboard name) | RPM | TPM | RPD | Pipeline use |
|---|---|---|---|---|
| Gemini 3.8 Flash TTS | 3 | 10,000 | 10 | primary narration |
| Gemini 3.8 Flash-Lite TTS | 3 | 10,000 | 10 | narration comparison / fallback |
| Gemini 4 Hydrogen | 5 | 250,000 | 20 | not used; possible text fallback **only with explicit approval** |
| Gemini Nano Banana 2.1 | 0 | – | 0 | frontier image: no access |
| Gemini Omni 1.2 Flash | 0 | – | 0 | frontier video: no access |
| Lyria 3 Pro | 0 | – | 0 | frontier music: no access |
| Gemini 3.8 Flash (text) | ? | ? | ? | **still unconfirmed**: every attempt so far returned 503 (§3) |

**Cloudflare Workers AI** (pricing page, checked 2026-11-25): 10,000 free neurons per day, reset at
00:00 UTC (03:00 EAT). Beyond that, the Workers Free plan *fails* requests rather than charging.
FLUX.2 klein 4B costs 26.05 neurons per 512×512 output tile and 5.37 per input tile.

**Colab T4:** quota not yet measured.

**Gemini daily reset:** about **11:00 EAT** (midnight US Pacific). The pipeline does not rely on the
2026-11-26 reset, because it falls about 1 h before the developer's 12:00 EAT target.

## 2. Historical Gemini TTS budget (2026-11-25 11:00 EAT → 2026-11-26 11:00 EAT)

| Use | Flash TTS (primary) | Flash-Lite TTS |
|---|---|---|
| Smoke test, Shot 7 line (**used, succeeded first attempt**) | 1 | 1 |
| Remaining production lines (shots 1–6, 8) | 7 | 0 (fallback only) |
| Spare for revisions after user test 1 | 2 | 9 |
| **Total** | 10 | 10 |

Local ledger after the smoke tests: Flash TTS 9 left, Flash-Lite TTS 9 left. The ledger only sees
calls made through this pipeline. Calls made in AI Studio would not appear, so it may under-count.
The budget assumes the full daily allowance was available when the window began.

If the developer approves the Shot 7 primary take, it becomes production narration through the
shared `narration_cache_key` (`pipeline/common/cache.py`), with no second request, as long as text,
model, voice, style and format are unchanged.
Key: `7d773bb7bdf7bc9535ba838881283170ea56fde1d6ad40a7de597f38edc15527`.

## 3. Measured smoke-test calls (Stage 1.4, 2026-11-25, all from runs.jsonl)

| Test | Model | Attempts | Outcome | Latency (s) | Usage | List-price equivalent (USD) | Actual cost |
|---|---|---|---|---|---|---|---|
| Text | gemini-3.8-flash | 7 (1 + 3 + 3, over 3 runs) | **failed: HTTP 503 "high demand" every time** | 0.82–2.05 per attempt | none returned | n/a | $0 |
| TTS, Shot 7 | gemini-3.8-flash-tts | 1 | passed | 3.971 | 50 text in / 202 audio out tokens | 0.001843 *(unverified price)* | $0 |
| TTS, Shot 7 | gemini-3.8-flash-lite-tts | 1 | passed | 3.397 | 50 text in / 221 audio out tokens | 0.001351 *(unverified price)* | $0 |
| Image A, text-to-image 512² | flux-2-klein-4b | 1 | passed | 8.947 | about 26.05 neurons *(estimate)* | 0.000287 *(estimate)* | $0 |
| Image B, edit with 496² reference | flux-2-klein-4b | 1 | passed | 14.491 | about 31.42 neurons *(estimate)* | 0.000346 *(estimate)* | $0 |
| Ken Burns 3 s 1280×720 (local) | FFmpeg 9.1 libx264/aac | – | 1 failed check (pix_fmt), then passed | 2.570 / 2.231 encode | CPU only | $0 | $0 |

Metadata lookups (model existence checks, no generation): 8 Gemini `models.get` calls, 0.21–1.13 s
each, and 2 Cloudflare model-catalog searches, 0.32–0.71 s each. These are logged as
`metadata_call` and not counted against generation quotas.

**Pricing assumptions**
- Gemini 3.8 Flash text, paid tier: $0.75 in / $3.75 out per 1M tokens. Copied word for word from
  the pricing page.
- TTS paid-tier prices: Flash $0.50 text in / $9.00 audio out, and Flash-Lite $0.50 / $6.00, per 1M
  tokens. These were read from a page summary, not the page text, so verify them before quoting.
- Cloudflare neuron counts are estimated from the published per-tile price, because the API response
  does not report usage. How partial tiles are counted is undocumented, so the estimate rounds up.
- TTS returned no `interaction.id` with `store=False`, so `provider_request_id` is null for those
  calls. Cloudflare's `cf-ray` header is logged as the request ID.

## 4. Per-stage production measurements (from runs.jsonl)

| Stage | Model / tool | Requests | Latency (s) | GPU min | Actual cost | List-price equivalent (USD) |
|---|---|---|---|---|---|---|
| script | none (human-authored) | 0 | – | 0 | $0 | 0 |
| narration (run `20261125T174243Z-ac5a52`) | gemini-3.8-flash-tts / Charon | **7** (all first attempt) + shot 07 imported from the smoke test | median 4.56, range 4.17–4.88 | 0 | $0 | 0.012652 *(unverified TTS price)*; 1,389 audio tokens |
| radio cut | FFmpeg 9.1 (local) | 0 | encode + loudness pass logged in runs.jsonl | 0 | $0 | 0 |

**Keyframes (non-personal):** 7 Cloudflare FLUX.2 klein requests (5 in v1, 2 in v2), all succeeded on the
first attempt. Latency 5.4–13.5 s. About 746 neurons in total *(estimate)*, 7% of the free daily
allocation. List-price equivalent $0.0082. Actual cost $0. GPU minutes 0 (hosted).

**Music (ACE-Step 1.5, Colab T4, merged from colab_runs.jsonl):** 3 candidates in 2 sessions.
Generation took 9.22 s and 13.31 s. Model load took 120.59 s and 29.77 s. **2.881 GPU minutes** in total.
Actual cost $0. A list-price equivalent is not calculable: the model ran on our own hosted notebook, not a priced API.

**Local FFmpeg (CPU):** 16 moving-shot clips took 660.7 s in total. The audio mix took 13.0 s. The 16:9 export
took 147.1 s and the 9:16 export 138.2 s. Cost $0.

**Primary TTS quota:** 1 attempt left in the current window (1 smoke test + 7 production + 1 Shot 01 revision (E5)
used, all from the local ledger). Flash-Lite: 9 left, but rejected for production. Any narration
revision after user test 1 beyond 2 lines must wait for the next reset (~11:00 EAT, 2026-11-26).

## Ledger reconciliation · 26 November

Across 447+ records (447 before final export), filtering on `call_type=model_call` gives the following cumulative totals. Earlier stage examples overlap these totals. Latency sums include failed calls and exclude cache hits, metadata lookups, model loading and local FFmpeg.

| Provider | Success / error | Sum of logged latency | Logged list-price estimates |
|---|---:|---:|---:|
| Cloudflare FLUX | 56 / 0 | 569.518 s | $0.066224 |
| Gemini text and speech | 10 / 7 | 57.764 s | $0.018290 |
| ACE-Step on Colab | 2 / 0 | 22.530 s | No priced API equivalent |

Note: the 56th Cloudflare FLUX call (`run_id 20261126T123837Z-990478`, `seed 101`, `1024x1024`, 3 `496x496` reference inputs, `7.966 s`, `120.31` estimated neurons, `$0.00` actual, `$0.001325` list-price estimate) was a creator-approved Shot 01 face-consistency candidate whose output was subsequently rejected and excluded from the final film.

Actual spending reported by the creator is $0. Hosted GPU utilisation is unknown. For the successful LTX experiment the creator reported a Tesla T4 runtime with 15 GB VRAM and 12 GiB system RAM. Those are capacities. The NF4 T5 / INT8 transformer used FP16 computation, tiled VAE, 384×384, 30 steps and 33 frames at 16 FPS. No local terminal LTX record was available for measured latency, GPU minutes or peak resident memory. The first FP16 attempt has no terminal measurement either. The creator confirmed nine batch candidates were generated on the free T4. Their measured latency, peak memory and GPU minutes are unavailable locally and are excluded from these totals.

## 5. Quota-driven engineering decisions

1. **No hidden SDK retries.** The Interactions client in google-genai 3.6.1 defaults to 5 attempts
   (4 automatic retries, including on 429). We set `HttpRetryOptions(attempts=1)`, which preflight
   confirmed as `interactions_sdk_retries: 0`, and a unit test guards it.
2. **Every attempt is logged and counted.** The budget is derived from runs.jsonl, so it persists
   across executions. An attempt counts if it reached the server (including 5xx and timeouts).
3. **TTS spacing:** requests run one at a time, at least 21 s apart per model, and at most 2 attempts
   per line (only for transient errors).
4. **Stop conditions:** a daily-quota 429, auth errors, unsupported models and invalid requests are
   never retried.
5. **Idempotent smoke tests:** a test that already passed is skipped and logged as `cache_hit`, unless
   `--force` is passed.
6. **Allowlist:** only four models can be called automatically, and frontier models are hard-blocked.
