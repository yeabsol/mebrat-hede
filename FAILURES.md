# FAILURES.md: what broke, what we tried, what fixed it

Each entry is a real event, with evidence in `runs.jsonl`, the code or the developer's own record.
Newest entries go at the bottom.

---

## F1: Kaggle did not expose a GPU (platform blocker)
- **When:** before Stage 1 (developer's own test).
- **What happened:** running `nvidia-smi` in a Kaggle notebook returned no GPU information.
- **What we tried:** Google Colab. It allocated an **NVIDIA Tesla T4 with 15,360 MiB VRAM**.
- **Resolution:** Colab is now the primary GPU platform. The assignment lists it as the backup.
- **Root cause:** unknown. Possibly phone verification or the accelerator setting, but this was not
  confirmed.
- **Impact:** Colab sessions time out and quotas are not published, so GPU jobs must save outputs
  incrementally (ARCHITECTURE.md §Colab).

## F2: FFmpeg availability seen differently by Claude Code and Codex
- **What happened:** in Stage 1, Claude Code (Git Bash) found `ffmpeg` and `ffprobe` 9.1 on PATH
  (`ffmpeg version 9.1-full_build-www.gyan.dev`). The independent Codex review reported a
  discrepancy about FFmpeg availability. *(Developer: paste Codex's exact observation here; it was
  not available to Claude Code.)* The most likely cause is a different PATH in each agent's shell:
  the WinGet install adds a user-level PATH entry that a sandboxed shell may not inherit.
- **Independent check:** the developer verified both executables in a separate PowerShell session,
  along with the filters `loudnorm`, `sidechaincompress`, `ass`, `drawtext`, `subtitles` and `zoompan`.
- **Resolution:** explicit `FFMPEG_PATH` and `FFPROBE_PATH` in `.env`, with the WinGet absolute paths.
  `.env.example` keeps portable defaults (`ffmpeg`, `ffprobe` resolved from PATH). The smoke-test
  preflight resolves both and checks the `libx264` and `aac` encoders. Result: found, with both
  encoders present.

## F3: My own wrong claim about hidden SDK retries (caught before any API call)
- **What happened:** after Stage 1, I wrote in COSTS.md that google-genai "makes a single attempt by
  default". That is true for `models.generate_content`. But the official TTS docs now use
  `client.interactions.create`, a separately generated client whose default is **5 attempts (4 retries
  on 408/409/429/5xx)**. One failing TTS line could silently have used up to 5 of the 10 daily requests.
- **How it was found:** I read the installed SDK source (`google/genai/_gaos/google_genai.py`:
  `_translate_retry_config`; the default comes from `_api_client._RETRY_ATTEMPTS = 5`). I then checked
  at runtime with no network call: default client `max_retries=4`, with `HttpRetryOptions(attempts=1)`
  `max_retries=0`.
- **Fix:** `pipeline/providers/gemini.py: make_client` always sets `attempts=1`. Preflight prints
  `interactions_sdk_retries: 0`, and `test_gemini_client_has_no_hidden_retries` guards it.
- **Lesson:** verify retry behaviour per API surface, not per SDK.

## F4: Gemini 3.8 Flash text returned HTTP 503, which my adapter first mis-classified
- **When:** 2026-11-25, 17:18–17:21 UTC (runs `20261125T171842Z-235db1`, `20261125T171955Z-2955fd`).
- **What happened:** `interactions.create` on `gemini-3.8-flash` returned
  `503 service_unavailable: "gemini-3.8-flash is currently experiencing high demand"`.
  - The first attempt was logged as `error_category: unknown` and **was not retried**. The Interactions
    client raises its own `InternalServerError` (from `google.genai._interactions_errors`), which my
    error mapper did not recognise.
- **Fix:** the mapper now handles `APIStatusError`, `APITimeoutError` and `APIConnectionError` from that
  module. A regression test was added
  (`test_interactions_503_is_classified_as_retryable_server_error`).
- **Second run:** correctly classified as `server` and retried up to `MAX_ATTEMPTS=3`. The gaps between
  attempts were about 30 s. My jittered backoff would wait at most 2–4 s, so the server's
  `Retry-After` was honoured. All 3 attempts got 503.
- **Third run** (`20261125T172601Z-adf05f`, about 5 min later): 3 more attempts, all 503.
- **Status: unresolved (provider capacity).** In total, **7 attempts** reached the server across
  17:18–17:27 UTC, all 503. I stopped there to avoid using up an unknown text quota. The model ID itself
  is valid: `models.get` succeeded in preflight. We did **not** switch to Gemini 4 Hydrogen, because that
  needs the developer's explicit approval. The text model is not needed until the script and
  translation work in Stage 2, since the storyboard narration already exists in the brief.

## F5: FFmpeg Ken Burns output was full-range `yuvj420p`, not `yuv420p`
- **When:** 2026-11-25 17:19 UTC. The first `ffmpeg-kenburns` run failed the automatic check
  `pix_fmt_yuv420p`.
- **Cause:** the FLUX output is a JPEG, which is full-range YUV. `format=yuv420p` kept the full-range
  flag, so libx264 encoded `yuvj420p`. Some phone and web players show that with wrong contrast or refuse it.
- **Fix:** added `scale=out_range=tv` before `format=yuv420p`. On the rerun all 7 checks passed:
  1280×720, 3.0 s, 24 fps, h264 High, yuv420p, AAC 48 kHz stereo, decodes without errors.
- **Lesson:** the final assembly stage needs the same range conversion for every JPEG keyframe.

## F6: Cloudflare FLUX.2 klein 4B page does not document its request fields
- **What happened:** the klein-4B model page only says the input is `multipart`. It lists no field
  names, sizes, steps or examples.
- **Workaround:** used the field names from Cloudflare's FLUX.2 [dev] changelog and blog: `prompt`,
  `width`, `height`, `seed`, and `input_image_0..3`, with references "smaller than 512x512".
- **Verified:** both klein requests succeeded first time (HTTP 200, JSON with base64 JPEG). The
  reference was resized to 496×496 to respect the limit. Not tested yet: steps and guidance (left at
  the provider default), and multiple reference images.

## F8: Radio cut came out 2.8 LU quieter than the −14 LUFS target
- **When:** 2026-11-25, first radio-cut render.
- **What happened:** single-pass `loudnorm=I=-14` produced −16.8 LUFS. Narration with long silent
  gaps, and music that starts only at Shot 3, is a hard case for the dynamic single-pass mode.
- **Fix:** measure with `ebur128`, then apply one capped linear gain (+2.8 dB). Result: −14.0 LUFS,
  −1.5 dBTP. Logged as EXPERIMENTS E4.

## F9: Film runs 9.2 s longer than planned after measuring narration
- **What happened:** Amharic TTS is slower than the planning rule of thumb. Shots 02–05 had to grow
  (E3), taking the total to 84.2 s against a 75 s target.
- **Handling:** speech is never truncated, and timing follows the voice. The total is still within 60–90 s.
  This is flagged for the audience test.

## F7: Independent Codex review: findings accepted before provider testing
The review was read-only and relayed by the developer, who reported that it confirmed the planning
baseline and the local Python 3.14 environment are sound. Corrections the developer asked for, and
what was done:

| Finding | Action | Verification |
|---|---|---|
| CLAUDE.md lacked submission mechanics (two forms, tenx attachments, login-free links, screenshot alternative), the radio-cut definition, approval of attributed words, the ≥5-person blind test, split dependencies, clean-clone and private-input limits | Added to CLAUDE.md §2, §4, §6, §9 | File review |
| No guidance file for Codex | Created `AGENTS.md` (Codex = independent reviewer) | File exists |
| `MAX_RETRIES` was ambiguous | Replaced by `MAX_ATTEMPTS=3` (total attempts). The old key is removed from `.env` and `.env.example`; config warns if it reappears | `load_settings` |
| Cost controls not explicit | Added `ALLOW_PAID_MODELS=false`, `REQUEST_TIMEOUT_SECONDS=120`, `TTS_RPM_LIMIT`, `TTS_RPD_LIMIT`, and a model allowlist | unit test `test_paid_and_unknown_models_are_refused` |
| Review assets needed isolation | Kept review candidates in git-ignored storage | File review |
| Python 3.14 environment | Kept. No incompatibility found: 16/16 offline tests pass, and all provider SDK calls work | pytest, smoke tests |

## F10: English subtitles not visible in the radio cut
- **What happened:** the creator reported that the radio cut had no subtitles. They were muxed as a soft
  `mov_text` track, which many players (including the default Windows player) hide unless the viewer
  turns them on.
- **Fix:** subtitles are now **burned in** using a shared style module (`pipeline/common/subtitles.py`):
  bottom-centre, white Arial with a black outline, margins as a safe area, ≤2 lines. The same module
  will be reused for the 9:16 and 16:9 exports. The SRT is passed as a relative path with FFmpeg run
  from the repo root, which avoids Windows drive-colon escaping. The soft track was dropped to avoid
  showing the subtitles twice.
- **Verified:** frames extracted at 0:03, 0:09 and 1:04 show the expected cues, legible and in sync.
  There were no API calls, and narration, music and timing are unchanged (86.4 s, −14.0 LUFS).

## F11: ACE-Step 1.5 would not install on Colab's default Python 3.13
- **What happened:** ACE-Step 1.5 supports Python 3.11–3.12. Colab's default runtime Python (3.13) was incompatible.
- **Fix (developer, on Colab):** installed with **uv** on **Python 3.12** (recorded: 3.12.16, `colab/python-version.txt`).
  Environment frozen in `colab/requirements-colab.txt`; ACE-Step commit in `colab/acestep_revision.txt`.

## F12: Matplotlib backend error during the ACE-Step run on Colab
- **What happened:** the Colab inline matplotlib backend was incompatible with the run outside the notebook kernel.
- **Fix:** set `MPLBACKEND=Agg` (non-interactive backend). The run then succeeded.

## F13: Colab log discrepancies (configured vs actual) and a merge de-duplication bug
- **Discrepancies in run_music.py v1:**
  - It logged the **requested seed (1975)**, but ACE-Step used a different random seed per output
    (1204711363; 2505305646; 3083114455).
  - It logged the **configured** LM (`acestep-5Hz-lm-0.6B`), and nothing in the evidence shows which LM
    actually ran.
- **Handling:**
  - The raw `colab_runs.jsonl` files are kept unchanged as evidence.
  - The merged runs.jsonl records carry `seed` = the actual output seeds,
    `params.requested_seed`, `params.lm_configured`, and `params.lm_actual = "not recorded"`.
  - run_music.py v2 now logs the actual seeds and the loaded LM.
- **Merge bug:** the first `merge-colab` run stored the de-duplication hash inside `notes`, which the
  log sanitizer truncates at 600 characters, so a second merge re-added one record. Fix: the hash
  moved to `provider_request_id = "colab:<sha256>"`. I removed the 3 merged lines written by the buggy
  version (all tagged `run_id: colab-*`, written minutes earlier) and re-merged.
  **Verified:** the second merge reported `added 0, skipped 2`.

## F14: End card failed: FFmpeg drawtext found no fontconfig configuration
- **What happened:** `drawtext=font=Arial` failed with "Fontconfig error: Cannot load default config file".
  libass subtitles had worked because they don't depend on it.
- **Tried:** `fontfile=C\:/Windows/Fonts/arial.ttf`. It failed because the filtergraph parses the escaping twice.
- **Fix:** pass the font file **relative to the repo** (FFmpeg runs with cwd = repo), which avoids the
  drive colon. Fall back to `font=Arial` on systems with fontconfig.

## F15: Final mix lands at −15.3 LUFS, not −14
- **What happened:** loudnorm gave −15.2 LUFS with a −1.5 dBTP peak. The measured-gain correction is capped by
  the true-peak ceiling, so no gain could be added. The exports measure −15.3 LUFS / −1.3 dBTP after AAC.
- **Status:** accepted for the near-final cut (platforms normalise playback). Possible fix: add a
  transparent limiter (`alimiter`) before the gain step, then re-measure.

## Fictional-only scope change
The final cast is entirely fictional. The project changed scope on 26 November 2026; personal inputs and their local review derivatives were removed. Earlier trials remain historical measurements.

## Shot 03 Colab LTX trial, 26 November 2026

The creator reported that the first FP16 trial produced no MP4. The execution log ended at `status=started`, and the runtime reset overnight. There was no terminal record, traceback or peak memory measurement. Host RAM exhaustion is a hypothesis. The revised trial records component boundaries, host and GPU memory, and the worker exit status when the supervising shell survives.

## F16: Multi-reference Shot 01 face edit dropped the phones (rejected candidate)
- **When:** 2026-11-26, run `20261126T123837Z-990478` (`cf-ray a608f3825d44d981-ADD`, `7.966 s`, `120.31` estimated neurons, `$0.00`).
- **What happened:** After the creator's 16/17 preview review requested sharper, more consistent faces in Shot 01/02, one approved FLUX.2 klein 4B edit conditioned on `shot02_power_on.png` (`input_image_0`), `fictional_cast_29be1bc0f64f.jpg` (`input_image_1`), and `shot_08.png` (`input_image_2`).
- **Defect:** All five faces matched the cast sheet and `shot_08.png` cleanly, but `shot_08.png` overrode the action/blocking from `input_image_0` so the four non-mother family members put away their phones and looked at each other.
- **Resolution:** Creator rejected the candidate and kept the existing approved opening images (`shot02_power_on.png` and `shot_02.png`) with the smooth FFmpeg slow zoom-in (`1.00 -> 1.06`) and locked `1.06` blackout framing. Rejected candidate remains excluded from the public release.
