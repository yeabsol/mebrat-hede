# CLAUDE.md — Heritage Studio (መብራት ሄደ / When the Power Goes Out)

Guidance for Claude Code sessions in this repository. The assignment PDF in `reference/`
(git-ignored) is the authoritative source of requirements. If this file and the PDF disagree,
the PDF wins: flag the conflict, don't silently pick one.

## 1. Objective

Build a **storyboard-driven pipeline** that regenerates a 60–90 s heritage short film from
`storyboard.json` with **one documented command** from a clean clone. Graders read the
**code, text, logs and documents**. They do not open audio, video or images, so every claim
needs written evidence (logs, Markdown).

**Film scope**
- Title: *When the Power Goes Out* (መብራት ሄደ). About 75 s: 8 shots plus a 3 s AI-disclosure end card.
- Amharic narration (Gemini TTS, stock voice; **no voice cloning**). Burned-in English subtitles.
- Original Tizita-inspired instrumental score (ACE-Step 1.5), ducked under narration.
- All five family members are fictional Ethiopian/Habesha adults.
- Exports: vertical 9:16 MP4 and horizontal 16:9 MP4.

**Deadlines:** official submission is **Thu 26 Nov 2026, 23:59 EAT** (both assignments).
The developer's own target is **12:00 EAT on 26 Nov**. Priority is a complete, honest floor
first, then polish, then ceiling work.

## 2. Deliverables

**Assignment 1, codebase and report** (public GitHub repo plus report as PDF, Word or link):

| Path | Content |
|---|---|
| `README.md` | one-command run, what it does, what it costs |
| `storyboard.json` | the contract: shots, durations, prompts, seeds, references, narration, music cues, per-shot *reason* |
| `schema/` | JSON Schema; validated **before every run** |
| `pipeline/` | one script per stage: script, keyframes, shots, music, narration, assemble |
| `runs.jsonl` | one line per model call |
| `outputs/` | generated media kept for inspection (approved and non-private only) |
| `DESIGN.md` | audience, intent, 2 user tests, what changed, per-shot reasons |
| `ARCHITECTURE.md` | stages, contracts, caching, failure handling |
| `EXPERIMENTS.md` | ≥10 entries in the form hypothesis → change → result |
| `FAILURES.md` | what broke, what was tried, what fixed it |
| `COSTS.md` | measured latency, GPU minutes per stage, list-price equivalent, free-tier limits found |
| `ETHICS.md` | consent record, licences of every model and output, labelling plan |

The report must cover: what was made and for whom; what the audience taught us; the hardest
problem and how it was solved; one suggested practice that beat instinct and one that did not
(with evidence); ceiling work; what to build next. An AI interview follows the submission.

**Assignment 2, manual grade:** 9:16 MP4 link (main), plus 16:9 MP4, a walkthrough video of at
most 5 min, and the public post (AI label ON).

**Submission mechanics**
- There are **two separate submission forms**:
  - *"B2W0: AI-Content Generation - Codebase and Report"*: repo link plus report.
  - *"B2W0: AI-Content Generation - Film, Walkthrough and Post (manual grade)"*: the 9:16 MP4 link is
    the main submission. The 16:9 MP4, walkthrough and post go in as **attachments on tenx**.
- Every link must **open without a login, or be explicitly shared with the graders**.
- The post: the PDF allows *"a screenshot of it if you chose not to post"* as the attachment. The
  rubric still awards the 20 post points for a **public** post written by the developer with the AI
  label ON, so a screenshot alone risks those points. Treat posting publicly as the plan.
- The AI interview follows Assignment 1 and covers the whole project, film included.

## 3. Grading rubric → stages → evidence

### Assignment 1 (100 points)
| Criterion | Pts | What earns full marks | Our evidence |
|---|---|---|---|
| Software engineering and reproducibility | 20 | stage boundaries around validated storyboard; caching; retries; no secrets; complete runs.jsonl; one command from clean clone | `pipeline/`, `schema/`, cache manifests, `runs.jsonl`, `.gitignore`, clean-clone test log |
| Documentation | 10 | README a stranger can follow; ARCHITECTURE.md with contracts, caching, failure handling | `README.md`, `ARCHITECTURE.md` |
| Design thinking and audience | 10 | audience and intent stated **before generating**; 2 tests (radio cut, near-final), each ≥3 audience members; storyboard visibly changed; every shot has a reason | `DESIGN.md`, git history of `storyboard.json`, `reason` field |
| Experimentation and iteration | 10 | ≥10 logged experiments with hypotheses; evidence; reasons | `EXPERIMENTS.md` linked to `runs.jsonl` run IDs |
| Troubleshooting and persistence | 10 | real blockers (quota, memory, consistency, language): tried, resolved or worked around | `FAILURES.md` |
| Measurement | 5 | latency and GPU minutes per stage; list-price equivalent; frontier comparison if access existed | `COSTS.md` built from `runs.jsonl` |
| Consent, labelling and licences | 5 | consent for every real person; licences checked; labelling plan | `ETHICS.md` |
| Report: reflection and audience | 10 | candid, tied to repo evidence | report |
| Report: suggested practices tested | 10 | one practice that beat instinct, one that didn't, with evidence | report, EXPERIMENTS |
| Report: curiosity beyond the floor | 10 | ceiling work that produced insight | report, repo |

### Assignment 2 (100 points)
| Criterion | Pts | What earns full marks |
|---|---|---|
| Film | 50 | 60–90 s in both ratios; clear narration; score ducked; accurate subtitles; consistent character and style; AI end card; lands for the audience |
| Walkthrough | 30 | ≤5 min; architecture plus one hard decision; change one prompt or narration line live, rerun, **only that shot regenerates** (logs count) |
| Public post | 20 | public, self-written: story, why it matters, one lesson; platform AI label ON |

**GATE:** a real person shown or voiced without a consent record in ETHICS.md means the **film scores 0**.

## 4. Mandatory, recommended, optional

**Mandatory:** 60–90 s film in 9:16 and 16:9; narration in own language; English subtitles; original
score ducked under voice; visible AI end card; `storyboard.json` as the inter-stage contract with
JSON Schema validation; 5 stages (keyframes, shots, music, narration, assembly) plus script;
runs.jsonl logging (model, params, seed, latency, cost); caching and retries; no secrets in git; one
command end to end; all listed docs; 2 user tests with ≥3 people each; fictional cast disclosure in ETHICS.md; report;
walkthrough; public post with AI label.
- **Radio cut** (the first user test) = narration over **placeholder music on a black screen**. No pictures.

**Recommended practices (we must test honestly and report which helped):** reference or character
sheet before keyframes; style block on every prompt; fixed seeds for comparisons; narration-first
timing (radio cut); line-by-line TTS files; 3 attempts before fallback; draft at 480p; 3 ACE-Step
candidates; two-pass loudnorm to −14 LUFS / −1 dBTP; sidechaincompress ducking (start: threshold
0.02, ratio 6, attack 300 ms, release 1500 ms); subtitles ≤2 lines, ~40 chars, inside the vertical safe area;
subject centred for dual aspect; text added in code, never inside generated images.

**Optional / ceiling (only after the floor is done):** Wan 2.2 I2V clips; extra language (e.g.
Tigrinya or Afaan Oromo); open vs frontier benchmark (if chosen, the PDF asks for a **blind
preference test with at least five people**, plus recorded cost and latency); CLI or MCP
packaging; LoRA consistency study; family web app; post-release audience analysis.

## 5. Architecture

```
storyboard.json ──validate(schema/)──► script ► narration ► keyframes ► shots ► music ► assemble
                                         │          │           │          │       │        │
                                         └──────────┴─ outputs/<stage>/<shot_id>/... + manifest ─┘
                                                                    every model call ► runs.jsonl
```
- **One contract:** every stage reads `storyboard.json` and writes only to its own `outputs/<stage>/`.
  Prompts, seeds, durations and model choices live in the storyboard, not hidden in code.
- **Stage-specific caching:** cache key = SHA-256 of the canonical JSON of *only the inputs that
  stage uses* (shot fields, model ID, params, seed, upstream artifact hashes). Store the key in a
  per-stage manifest. On rerun, skip shots whose key matches and whose file exists. Changing one
  shot's prompt regenerates only that shot plus its downstream dependants (and the final assembly).
  `--force` and `--only <shot_id>` flags support selective regeneration.
- **Provider adapters:** `pipeline/providers/` holds thin adapters (gemini_text, gemini_tts,
  cloudflare_image, colab job I/O, ffmpeg). Stages call adapters, never raw SDKs, so models can be
  swapped through `.env` or the storyboard.
- **Bounded retries:** `tenacity`, at most `MAX_RETRIES` (3) with exponential backoff, only on
  transient errors (429, 5xx, timeouts). Don't retry 4xx auth or validation errors. After exhaustion,
  use the documented fallback (see §8) and record it in runs.jsonl and FAILURES.md.
- **runs.jsonl:** one JSON line per model call, appended: `ts, run_id, stage, shot_id, provider,
  model, params, seed, prompt_hash, input_hashes, output_path, status, attempt, latency_s,
  gpu_seconds, cost_usd, list_price_usd, cache_hit, error`. Never log secrets or base64 media.
  Cache hits are logged too, with `cache_hit: true` and no call.

## 6. Engineering rules

- Python CLI. Single entry point (e.g. `python -m pipeline run`) and a `make film` equivalent that
  works on Windows (document the PowerShell command in README).
- Validate the storyboard with `jsonschema` (Draft 2020-12) before every run. Fail fast with clear messages.
- Tests with `pytest`: schema validation, cache-key stability, "only changed shot regenerates",
  runs.jsonl format, FFmpeg command construction. Tests must not call paid or external APIs (mock adapters).
- **Clean-clone reproducibility:** before submission, clone into a temp dir, create the venv, add
  `.env`, run the one command, and record the result honestly.
- Production uses synthetic characters and a generated room.
- **Dependencies are split:** `requirements.txt` holds local, CPU-only, pinned packages.
  `colab/requirements-colab.txt` (Stage 2) holds pinned GPU packages for ACE-Step and Wan. GPU
  packages are never installed locally.
- Shared helpers live in `pipeline/common/` (config, runlog, quota, retry, media, cache).
  Provider adapters live in `pipeline/providers/`. Smoke tests: `scripts/smoke_test.py`.
- Commit small and often, **but only after the developer approves**. Never push without approval.

## 7. Windows / PowerShell conventions

- Call the venv interpreter directly: `.\.venv\Scripts\python.exe -m ...` (avoid `Activate.ps1`
  execution-policy issues). PowerShell 5.1 has no `&&`; use `; if ($?) { ... }`.
- Use `pathlib` everywhere; open text files with `encoding="utf-8"` (Amharic text). Write
  `requirements.txt` as UTF-8 without BOM.
- FFmpeg filter paths on Windows (e.g. `subtitles=`) need escaped colons and forward slashes. Build
  FFmpeg args as lists via `subprocess.run([...])`, never shell strings.
- FFmpeg is installed (9.1, verified filters: loudnorm, sidechaincompress, ass, drawtext,
  subtitles, zoompan). **Do not reinstall.** Read `FFMPEG_PATH` and `FFPROBE_PATH` from `.env`
  (defaults `ffmpeg` and `ffprobe` on PATH). H.264 (libx264) and AAC encoding are verified in the smoke test.
- Burned-in subtitles need a font with the glyphs required. English subs are fine with defaults;
  any Ethiopic on-screen text needs an Ethiopic font (e.g. Nyala or Noto Sans Ethiopic).

## 8. GPU, Colab and fallbacks

- Kaggle phone or GPU verification failed, so **Google Colab (T4, 15 GiB)** is the GPU platform.
  Record this deviation in FAILURES.md.
- Colab notebooks live in `colab/` and are thin: pull the repo, read `storyboard.json`, run only
  uncached jobs, **save outputs incrementally** (sessions time out), and write a JSON log of each job
  (latency, GPU seconds, seed, params) that is merged into runs.jsonl locally.
- ACE-Step 1.5 → 3 instrumental candidates (tempo and key in metadata, not caption), then pick one and record why.
- Wan 2.2 TI2V-5B is **optional**: draft at 480p, short clips, motion and camera only in the prompt.
- **Fallback for every moving shot:** FFmpeg Ken Burns (`zoompan`) over the approved keyframe,
  varied direction between consecutive shots. A failed Wan run never blocks the film.
- Narration fallback: `GEMINI_TTS_FALLBACK_MODEL`. Image fallback: FLUX.1 schnell on Cloudflare.

## 8a. Gemini quota discipline (see COSTS.md for the full budget)

- Observed limits: Flash TTS and Flash-Lite TTS are each **3 RPM / 10 RPD**. Frontier image, video
  and music have **zero quota**. The text-model quota is unconfirmed. Do not rely on the next daily
  reset (about 11:00 EAT).
- Primary TTS budget for today's window: 1 smoke-test call (which doubles as Shot 7 production
  narration if approved), 7 remaining production lines, 2 spare. Lock the narration text before
  production calls. Budget state comes from `runs.jsonl` (see COSTS.md).
- Gemini client: `HttpOptions(retry_options=HttpRetryOptions(attempts=1))` is **mandatory**. The
  Interactions API client (`client.interactions.create`, used for TTS and text) otherwise defaults to
  **5 attempts (4 hidden retries on 408/409/429/5xx)**, verified in google-genai 3.6.1. Our
  `call_with_retries` owns retries, and every attempt is logged to runs.jsonl and counted.
- Config: `MAX_ATTEMPTS` is the total number of attempts, including the first (the old `MAX_RETRIES`
  is removed). `ALLOW_PAID_MODELS=false`. Only allowlisted models
  (`pipeline/common/config.py: APPROVED_MODELS`) can be called.
- TTS style goes in the `speech_metadata` annotation, never in the spoken `text`.
  Use `store=False`.
- TTS runs sequentially, at least 21 s apart per model. A budget guard refuses calls beyond `TTS_RPD_LIMIT`.
  Daily-quota 429 → stop the stage. RPM 429 → wait, then at most one more attempt.
- Never re-run a smoke test that already succeeded. Its output is preserved and reused.

## 9. Ethics, privacy, licensing

- Use only generated cast sheets. Review candidates stay under git-ignored storage.
- No voice cloning. Use a stock Gemini voice only.
- Keep private family details out of prompts sent to free endpoints that may train on inputs.
- Describe styles by qualities, never by naming living artists.
- Licences to record: FLUX.2 klein 4B (Apache 2.0), Wan 2.2 (Apache 2.0), ACE-Step 1.5 (MIT,
  outputs commercially usable), Gemini API terms, Cloudflare terms. Verify each, don't assume.
- Keep SynthID or C2PA provenance intact (don't strip metadata). AI end card ≥3 s. Platform AI label ON.

## 10. Honesty and spending rules (non-negotiable)

- **Never fabricate** measurements, latencies, costs, user feedback, experiment results, test
  outcomes or successful runs. If something wasn't executed, say so. Every number in COSTS.md or
  EXPERIMENTS.md must trace back to runs.jsonl or a recorded observation.
- DESIGN.md feedback only comes from real people the developer reports. Claude may draft the
  template, never the quotes.
- **Zero additional spend.** Never enable billing or call paid-only models. `GEMINI_IMAGE_MODEL`,
  `GEMINI_VIDEO_MODEL` and `GEMINI_MUSIC_MODEL` (frontier) are **never invoked without explicit,
  per-call developer approval**. Check free quotas before batch jobs.
- Verify model availability through smoke tests; don't assume a documented model ID works with this key.
- Never print, log or commit `.env` contents or API keys.

## 11. Agents

- **Claude Code** is the primary implementation agent.
- **OpenAI Codex** is the independent read-only reviewer (see `AGENTS.md`) unless the developer
  assigns it something else. Record review findings and the corrections accepted in FAILURES.md.

## 12. Working with the developer

- The developer must be able to defend every choice in the AI interview. When making an important
  technical decision, **explain briefly: what, why, the alternative rejected, and the trade-off.**
- Prefer simple, beginner-readable code over clever abstractions.
- Stop at stage boundaries for approval: story → radio cut → stills → clips → edit.
