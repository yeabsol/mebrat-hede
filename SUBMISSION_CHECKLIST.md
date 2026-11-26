# Heritage Short submission checklist

Audited against the original assignment PDF on 26 November 2026. Both forms are due **23:59 East Africa Time**. The creator reviewed nine completed LTX candidates and selected approved fictional stills with FFmpeg camera motion for the final film.

## Assignment 1 · codebase and report

| Criterion | Points | Status and evidence |
|---|---:|---|
| Engineering and reproducibility | 20 | Verified locally and in an isolated release directory. Eight-shot `storyboard.json`, `schema/storyboard.schema.json`, stage scripts, tests, caching and retry controls exist. All 446 nonblank local `runs.jsonl` records parsed. Isolated release-directory `main.py film --approved` reproduced both MP4s offline (0 `model_call`s; repeat run hit cache for all 16 shots, script, mix and both exports). Offline tests (`pytest -q`): 30/30 pass in both the main workspace and the isolated release directory. |
| Documentation | 10 | Core files present. README covers setup, commands and cost. ARCHITECTURE covers stage contracts, caching and failure handling. Reconcile the private review/batch path with the reproducible public workflow. |
| Design and audience | 10 | Partial. DESIGN records the audience, emotional intent, reasons for all eight shots and radio-cut responses from three people. P3 requested more atmosphere. DESIGN first calls this planned and later records its implementation in the mix. Test 2 records three creator-supplied responses and the measured subtitle candidate. Dating intent before generation also needs evidence. |
| Experimentation | 10 | Partial. E1–E10 document ten executed entries. E1 listening and E6 creator review still have open judgments. E9 tests loading feasibility; E10 measures blackout contrast. The subtitle fix stays under E5. The 65-frame retry failed the match-flame continuity check. |
| Troubleshooting | 10 | Documented. FAILURES records quota, audio and execution problems. The first LTX reset has an unknown cause. The later quantized trial ran on T4 but was visually rejected. These are separate outcomes. |
| Measurement | 5 | Partial. COSTS records TTS quota observations, CPU assembly times and a narration list-price estimate. The dated ledger reconciliation covers 55 Cloudflare, 17 Gemini and two ACE-Step calls. LTX peak memory and latency remain unknown pending terminal records. |
| Consent, labels and licences | 5 | Partial. ETHICS specifies fictional characters, stock synthetic voice and AI disclosure. ETHICS now identifies the LTX RAIL-M terms, FLUX and ACE-Step licences, Gemini terms, Windows Arial and synthesized effects. End cards and platform settings still need final playback/publication checks. A real person shown or voiced without documented consent costs all film points. |
| Report — reflection | 10 | Missing separate report. Explain what was made, for whom, what viewers said, what changed and the hardest problem and its resolution. Cite DESIGN, the storyboard and failure evidence. |
| Report — practices | 10 | Missing. Compare one suggested practice that beat the creator’s instinct and one that did not. Give evidence for each. |
| Report — curiosity | 10 | Missing. Explain a beyond-floor experiment, its insight and what to build next. The technically successful, visually rejected match strike is usable evidence. Avoid assigning its outcome to any single setting. |

## Assignment 2 · manual review

| Criterion | Points | Status and evidence |
|---|---:|---|
| Film | 50 | Rendered and decoded both final MP4s from the approved frames. Both measure 86.417 s, H.264/AAC at 24 fps, −15.3 LUFS and −1.3 dBTP. Sampled both lighting switches, burned subtitle placement and end card. Creator approved both complete films. Both subtitle improvements are approved and implemented. Hosted links remain open. |
| Walkthrough | 30 | Missing submission link. Record at most five minutes. Explain architecture and one hard decision. On screen, edit one keyframe prompt or narration line in the storyboard, rerun, and show the one changed shot regenerating alongside cache hits. Pausing during execution and showing logs is allowed. Use a demonstration copy. |
| Public post | 20 | Missing submission evidence. Creator writes the story, why it matters personally and one lesson learned. Switch on the platform AI label. The form accepts a screenshot if the creator declines to post; the full-credit criterion specifies a public post. |

## Privacy and release evidence

The Git index contained zero tracked files. Checked the 141 then-visible submission candidates, including binary files, against configured secret values without printing them. No exact matches surfaced. Common credential signatures and legacy personal-reference path checks returned no findings. Git ignores `.env`, `.env.bak`, `private/` and `reference/`. No private consent evidence was opened.

**Public release set verified locally.** The public release contains 84 files. Checked the release files against `.env` secret values without printing them: 0 secret hits. Output allowlist admits eight selected fictional frame copies with their manifest, two lighting-state frames (`shot02_power_on.png`, `shot08_before_return.png`), eight hash-verified Charon WAVs with their manifest, and the storyboard-pinned score (`8086e609-976a-e8d7-4654-ce72f0adaa9e.wav`). Generated archives, old movies, test media and private bundles are excluded. GitHub reports public visibility.

**Isolated release-directory replay verified.** Tested in an isolated directory (`$env:TEMP\mebrat-hede-clean-clone` — note: a file-copy reproduction of the intended public release set, not an actual Git clone) containing only the 83 public release files plus `.env` (blank API keys, `FFMPEG_PATH` and `FFPROBE_PATH` pointing to FFmpeg 9.1).
- `main.py validate`: passed (`storyboard OK: 8 shots, planned 75s`).
- `pytest -q`: 30/30 passed in both the main workspace and the isolated release directory (after making `test_approved_smoke_take_is_imported_without_request` self-contained).
- `main.py film --approved` (run `20261126T112702Z-18fcf5`): reproduced both exports with 0 external AI calls — `16x9` (`1920x1080`, `86.417s`, `-15.3 LUFS`, `-1.3 dBTP`) and `9x16` (`1080x1920`, `86.417s`, `-15.3 LUFS`, `-1.3 dBTP`).
- Repeat `main.py film --approved` (run `20261126T114528Z-449a7b`): `script: cached`, all 16 shots `cached`, mix and both exports `cache_hit` (20 `cache_hit`, 0 `model_call`).

**Prerequisites and limitations:** Isolated release-directory offline replay requires Python 3.14 (or compatible 3.12+), `requirements.txt`, FFmpeg/FFprobe 9.1 (on `PATH` or in `.env`), and Windows Arial (for burned subtitles/end card, or fontconfig fallback). Re-generating new narration or keyframes requires valid `.env` API keys and respects free-tier quotas (Gemini TTS 3 RPM / 10 RPD). Actual Git clone verification is recorded below.

## Walkthrough · five minutes maximum

1. Before recording, prepare a disposable copy of the public release. Use the existing environment, FFmpeg configuration and eight cached narration files. Keep secrets off screen. Show the baseline narration manifest or hashes.
2. In the first minute, trace storyboard → schema → stage cache → audio and picture → FFmpeg. Explain the hard decision to keep fictional stills after the nine motion trials.
3. On screen edit just Shot 08's Amharic narration in the disposable storyboard, using a meaningful creator-written alternative. Save and validate. During the future live demonstration, run `python main.py narration --max-attempts 1` from that copy with the project interpreter and available free TTS quota. This visits all eight shots. Pause the recording while waiting.
4. Show the new run ID, seven narration cache hits and one successful Shot 08 model call. Compare before/after WAV hashes, play the changed line, and end within five minutes. Show the actual outcome if the call fails. This procedure addresses the rubric's architecture, hard decision, real storyboard edit, rerun and selective regeneration criteria. Recording and successful live evidence remain outstanding. No generation call was made for this preparation.

## Remaining work in grading order

1. Clear the privacy gate, select approved film assets and review both final exports (50). Both audience tests and creator approval are recorded. Both final encodes match the approved subtitle editions.
2. Finish the separate report (30) and record the walkthrough (30). Prepare for the Assignment 1 AI interview covering pipeline design, an experiment, a failure and what changed after audience feedback. It covers the film too.
3. Use the published clean-clone evidence below. Publish the creator-written AI-labelled post (20).
4. Close the experiment-count, evidence, licence and measurement gaps above. Preserve observed failures. Report missing timings as unknown.
5. Submit both forms and test grader access signed out or by explicit sharing. Local files are identified below; hosted links are outstanding.

| Form | Main submission | Additional submission |
|---|---|---|
| B2W0: AI-Content Generation - Codebase and Report | Public GitHub repository URL | Separate PDF, Word report or accessible report link. Include README, storyboard, schema, pipeline, inspectable approved outputs, runs.jsonl, DESIGN, ARCHITECTURE, EXPERIMENTS, FAILURES, COSTS and ETHICS. Code graders read written evidence. |
| B2W0: AI-Content Generation - Film, Walkthrough and Post (manual grade) | Accessible vertical MP4 link. Local candidate: `outputs/final/when_the_power_goes_out_9x16.mp4` | Attach to tenx the horizontal MP4 link (local candidate `outputs/final/when_the_power_goes_out_16x9.mp4`), walkthrough link and public post link or permitted screenshot. |

**Final verification, 26 November.** Both approved films matched the assembly manifest and decoded locally; scratch cue 32.3 s and gathering cut 49.4 s are recorded. Offline suite: 30 passed. No handover file was present at the project root. The public repository and clean-clone replay are verified below. Reflection drafted separately. Outstanding: report attachment, recorded walkthrough, AI-labelled creator post, hosted links and both tenx submissions.

## Final submission files and measurements

See PUBLIC_RELEASE_FILES.txt for the exact repository file set and WALKTHROUGH.md for the timed demonstration. Submit the MP4s separately through the manual form. The report draft exists separately and still needs a shareable file or link.

Both final streams matched the approved candidates. The 86.4 s timeline produces 86.417 s MP4s at 24 fps, H.264 and stereo AAC, −15.3 LUFS and −1.3 dBTP. The three-second AI end card is preserved. All 30 offline tests passed. Vertical encode: 28.194 s, SHA-256 4b6e85c24ad4d0df1c1dfef18fe4106514992e3c3a9ebf06b99d3331bfa0301d. Horizontal encode: 28.647 s, SHA-256 ef348a8c48e66cda9fffebb33038faafeb1c80044ef0ea3b1ea3acc7f34011e4. Final Arial style sizes are 9.6 vertical and 16.5 horizontal. Storyboard holds extend cues ending at 59.970, 71.060 and 79.010 s by 350, 350 and 500 ms. Both audience rounds had three participants. Nine generated T4 clips were reviewed. No new generation spend for promotion. See COSTS for measured and unavailable GPU metrics.

Public ledger redaction: the two historical personal-likeness request IDs were removed. Timing, outcome, failure and cost evidence is retained. This local redaction makes no claim about provider retention. The superseded Shot 01 file is excluded; the manifest selects the powered Shot 02 composition for the opening.

## Public clean-clone verification · 26 November 2026

Cloned https://github.com/yeabsol/mebrat-hede.git over HTTPS with the Git credential helper disabled. GitHub’s unauthenticated API reported public visibility. Tested release `13e4c4afcdf22b5bebd060b757cc1e1bacc5cbeb` using existing Windows Python and FFmpeg, packaged approved inputs and blank provider credentials. Storyboard validation passed. All 30 tests passed in 7.17 s.

| Approved replay | Run ID | Wall time | New ledger records |
|---|---|---:|---|
| First render | `20261126T151736Z-85d49e` | 372.20 s | 19 local FFmpeg operations |
| Repeat | `20261126T152348Z-9ad6c3` | 2.40 s | 20 cache hits |

Zero model calls across both runs. Both exports decoded, matched the final SHA-256 values above, measured 86.417 s, −15.3 LUFS and −1.3 dBTP, and reproduced the approved 1920×1080 and 1080×1920 films byte for byte. This verifies this Windows toolchain and the packaged-asset replay. Cross-platform binary identity and fresh model generation were not tested. The follow-up commit changes documentation only.
