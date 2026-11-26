# EXPERIMENTS.md: hypothesis → change → result

Format: each experiment states a hypothesis, the single change being tested, the evidence (run IDs
from `runs.jsonl`, file hashes), the result, and the decision. Subjective judgements are recorded
only after the developer, or real listeners, have actually reviewed the output. Target: at least 10
real experiments by submission.

---

## E1: Gemini 3.8 Flash TTS vs Flash-Lite TTS for Amharic narration (status: objective data in, listening review PENDING)

- **Hypothesis:** the full Flash TTS model will pronounce Amharic more naturally and handle the
  pause before the final phrase better than Flash-Lite. Flash-Lite will be close enough to serve as a
  fallback.
- **Held constant:** the text (Shot 7, Amharic, 77 characters / 15 words), voice `Charon`, the style instruction
  (word for word below), `speech_metadata` annotation, default WAV output, `store=False`, and one
  attempt each.
- **Changed:** the model only.
- **Style instruction:** "Speak in natural Amharic as a young Ethiopian man reflecting on a meaningful
  family memory. Use a warm, intimate and reflective storytelling tone, natural Ethiopian
  pronunciation, gentle pacing and an emotionally meaningful pause before the final phrase. Avoid
  exaggerated acting. Do not read the style instructions aloud."

| Measure (objective) | gemini-3.8-flash-tts | gemini-3.8-flash-lite-tts |
|---|---|---|
| Run ID | 20261125T172118Z-16247c | 20261125T172133Z-3f6829 |
| Attempts | 1 | 1 |
| Latency (s) | 3.971 | 3.397 |
| Audio duration (s) | 8.06 | 8.82 |
| Format | WAV, 24 kHz, mono, 16-bit | WAV, 24 kHz, mono, 16-bit |
| Tokens in / audio out | 50 / 202 | 50 / 221 |
| SHA-256 | 6be28873…ae65f0 | e794e342…eadf3 |
| File | `outputs/smoke_tests/tts/shot07_gemini-3-8-flash-tts_charon.wav` | `outputs/smoke_tests/tts/shot07_gemini-3-8-flash-lite-tts_charon.wav` |

- **Observations so far (objective only):** both models accepted Amharic text and returned valid audio
  on the first try. Flash-Lite's take is 0.76 s (9%) longer. Both are under the provisional 10 s for
  Shot 7, which leaves about 1.2–1.9 s for the music to breathe.
- **Creator listening review (2026-11-25, the director, a native Amharic speaker):**
  - Flash TTS: "pronunciation and delivery are excellent."
  - Flash-Lite TTS: **mispronounces the final word** (የምንተያየው).
- **Result:** the hypothesis holds. Flash-Lite is *not* good enough even as a fallback for this line.
- **Decision:** Flash TTS + Charon is approved for all production narration. Flash-Lite is rejected
  for production. The approved Shot 7 take was reused as production narration with no new request (its
  hash and cache key were verified). A native-speaker check of the other 7 lines is still pending.

## E2: Can FLUX.2 klein 4B edit an image while preserving its composition? (status: done, smoke-level evidence)

- **Hypothesis:** given Test A's image as `input_image_0` and an instruction to preserve everything and
  add one object, klein 4B will keep the candle, saucer and table nearly unchanged. This matters for
  keeping the room consistent across shots.
- **Held constant:** model, 512×512 output, seed 42, provider-default steps.
- **Changed:** added a reference image (Test A resized to 496×496 PNG) and an edit prompt.
- **Evidence:**
  - Test A: run 20261125T171842Z-235db1, `candle_t2i_512.jpg`, sha256 7cf801ea…a8cdf.
  - Test B: same run, `candle_edit_glass_512.jpg`, sha256 015ea325…ed50.
  - Mean absolute greyscale difference (0–255) between A and B, measured with Pillow:

    | Region | Difference |
    |---|---|
    | Whole image | 6.63 |
    | Left 0–370 px (candle and saucer, no glass) | **4.36** |
    | Right 380–512 px (where the glass appeared) | 12.96 |

- **Result:** composition preserved. Visual check: same candle, flame, saucer, wood grain and dark
  background, with a clear glass of water added at the right. The unedited region changed about 3×
  less than the edited region. The non-zero difference there is consistent with JPEG re-encoding and
  slight regeneration. This was not separated further.
- **Decision:** reference-conditioned editing is viable for keeping the environment consistent (Shots
  4, 5, 7). It is **not yet evidence for face identity**: this experiment tested room continuity.
- **Caveat:** n = 1, single seed. A smoke-level observation, not a benchmark.

## E3: Provisional shot durations vs measured narration (status: done)

- **Hypothesis:** the brief's provisional durations (75 s total) will fit the narration once a 0.6 s
  lead-in and 0.9 s tail are added.
- **Change:** shot duration = max(planned, lead-in + measured TTS duration + tail). No speech
  trimming or speed-up.
- **Evidence:** run `20261125T174243Z-ac5a52`; `outputs/timing/timing.json`.

| Shot | Narration (s) | Planned (s) | Final (s) |
|---|---|---|---|
| 01 | 8.47 | 10 | 10.0 |
| 02 | 9.63 | 7 | **11.2** |
| 03 | 7.28 | 8 | **8.8** |
| 04 | 8.96 | 8 | **10.5** |
| 05 | 8.12 | 8 | **9.7** |
| 06 | 6.97 | 10 | 10.0 |
| 07 | 8.06 | 10 | 10.0 |
| 08 | 6.01 | 11 | 11.0 |

- **Result:** the hypothesis is **rejected**. Total narration is 63.50 s, and the film grows to
  **84.2 s** (81.2 s + 3 s end card), 9.2 s over target but inside the 60–90 s limit. Shot 02 is the
  biggest miss: its 9.63 s line was planned for 7 s. Amharic TTS here averages about 1.6 words/s
  (104 words / 63.5 s), below the brief's 2–2.5 words/s rule of thumb, which is for English.
- **Decision:** keep 84.2 s for the radio-cut test. If the audience finds it slow, trimming *text*
  (not audio) in shots 02 and 04 is the lever.

## E4: Single-pass loudnorm vs measured gain correction (status: done)

- **Hypothesis:** `loudnorm=I=-14:TP=-1.5` in one pass will land near −14 LUFS.
- **Evidence:** the first render measured **−16.8 LUFS integrated, −4.4 dBTP**, using FFmpeg `ebur128`.
- **Change:** one extra pass applying a linear gain = min(−14 − I, −1.5 − TP) = **+2.8 dB**
  (audio only; video and subtitles copied).
- **Result:** **−14.0 LUFS, −1.5 dBTP**. The target was met with no limiter pumping.
- **Decision:** keep this correction in assembly. Consider true two-pass `loudnorm` (linear mode)
  for the final mix and compare.

## E5: Shot 01 narration revision after creator review of the radio cut (status: done; listening check pending)

- **Trigger:** the creator, reviewing the radio cut, found a narration problem at 00:06–00:09 (the
  third sentence of Shot 01). This was the creator's own review, not an audience test.
- **Hypothesis:** a more concrete third sentence that shows the mother present and the family on
  screens will land better than the abstract "our minds are somewhere else", at the cost of a longer shot.
- **Change (text only):**
  - Amharic: **አእምሯችን ግን ሌላ ቦታ ነው።** replaced by
    **እማዬ ሶፋው ላይ ቁጭ ብላለች፤ እኛ ግን የራሳችን ስልክ እና ስክሪን ውስጥ ነን።**
  - English: "…We share the same room, but our minds are somewhere else." became "…We share the same
    room. My mother sits on the sofa, but we are each absorbed in our own phones and screens."
  - Model, voice (Charon) and style were unchanged.
  - The story brief and `storyboard.json` were updated together.
- **Execution:** run `20261125T180327Z-b113ff`. Exactly **1** Flash TTS request (`--max-attempts 1`),
  succeeded, latency 9.93 s, 268 audio tokens. The other 7 shots were cache hits.
- **Results:**

| | v1 (original) | v2 (revised) |
|---|---|---|
| Shot 01 narration (s) | 8.47 | **10.70** |
| Shot 01 length (s) | 10.0 | **12.2** |
| Film total incl. 3 s end card (s) | 84.2 | **86.4** (within 60–90) |
| Loudness after correction | −14.0 LUFS / −1.5 dBTP | −14.0 LUFS / −1.6 dBTP |
| Audio | `outputs/narration/archive/shot_01_v1.wav` (sha256 b0dc2670…) | `outputs/narration/shot_01.wav` (sha256 6efefce4…) |

- **Side fix:** the longer English line wrapped to 3 subtitle lines. The splitter now breaks
  over-long cues at the comma nearest the middle, so every cue is ≤ 2 lines × 42 characters. A test was added.
- **Pending:** the creator listens to the v2 take; audience test 1.

## E6: Environment-reference conditioning for non-personal keyframes (status: done; creator visual review pending)

- **Hypothesis:** conditioning every non-personal shot on one empty-room reference (FLUX.2 klein 4B,
  `input_image_0`) keeps the room, furniture and props consistent across shots.
- **Setup:** `env_reference` at 1024², seed 2001. Shots 02, 05 and 07 conditioned on it; shot 03 not.
  Style block plus the per-shot prompt; per-shot seeds 102–108. Run `20261125T190943Z-00a98b`.
- **Result v1:**
  - Consistency **worked for wide shots**: the same sofa, table, TV, wall and rug appear in env, 02 and 05.
  - But conditioning on a *wide* reference **overrode the shot size**. Shot 07 came out as a wide room
    shot instead of a wax close-up, and a partial human figure appeared in 05 and 07.
  - Darkness and candlelight were **not achieved**. Every frame is evenly lit.
- **Change v2** (run `20261125T191100Z-ce1595`): shot 07 conditioning switched **off**, and the prompts for
  shots 03 and 07 rewritten with "extreme close-up / macro", "complete darkness" and "no people".
- **Result v2:**
  - Shot 07 is now a true close-up of melting wax with the glass of water, and no people.
  - Shot 03 is a closer hand with a lit match.
  - Both backgrounds are **still lit**. The style block's "living room, cream walls" pulls toward a
    daylit room.
- **Decision:**
  - Use environment conditioning only for wide or medium shots. Close-ups go unconditioned.
  - Create the lighting arc (cold screen light, darkness, then amber candlelight) with an **FFmpeg
    colour grade and vignette** in the shots and assembly stages. That is cheaper and deterministic,
    rather than more generations.
  - The v1 images are kept in `outputs/keyframes/archive_v1/`.
- **Cost:** 7 images, about 746 neurons *(estimate)*, $0 actual.
## E7: ACE-Step 1.5 score candidates and selection (status: done)

- **Hypothesis:** a caption that names style, mood, instruments and texture (with tempo and key in
  metadata, not the caption) produces a usable Tizita-inspired instrumental that leaves room for the voice.
- **Setup:** ACE-Step 1.5 turbo DiT, LM backend `pt`, on a Colab T4. Caption, 70 BPM, A minor,
  instrumental and 67 s duration all come from `storyboard.json`. 3 candidates over 2 sessions
  (1 + 2). Merged records are in runs.jsonl (`run_id colab-…`).

| Candidate | Actual seed | Duration | Format | SHA-256 |
|---|---|---|---|---|
| `music/8086e609-….wav` | 1204711363 | 67.0 s | PCM 16-bit, 48 kHz, stereo | a3d29a86… |
| `music_additional/df5efa30-….wav` | 2505305646 | 67.0 s | PCM 16-bit, 48 kHz, stereo | 9feeb6e5… |
| `music_additional/e6a2ca14-….wav` | 3083114455 | 67.0 s | PCM 16-bit, 48 kHz, stereo | 6a1cf5f8… |

- **Result:** all 3 generated successfully, with generation taking 9.2 s and 13.3 s per session on the T4.
- **Decision:** the creator listened to all three and **selected `8086e609-976a-e8d7-4654-ce72f0adaa9e.wav`**,
  approved for production on 2026-11-25. It is pinned by hash in `storyboard.json` (`music.selected_track`),
  and assembly refuses any file whose hash does not match. *(No per-candidate listening notes were recorded,
  so no subjective comparison is claimed here.)*
- **Caveat:** the requested seed 1975 was not honoured; see FAILURES F13.

---

## E8 · Shot 03 match motion and visual acceptance

The creator reviewed the 33-frame, 16 FPS trial at 384×384 with 30 denoising steps and storyboard seed 103. Generation succeeded on the T4. The clip shows genuine object motion against a consistent background.

**Production decision — rejected.** The hands barely moved. The match ignited almost immediately, without a convincing drag along the striker, and the flame was predominantly blue. The hand did not clearly withdraw the burning match, and the flame went out before the clip ended. Keep this MP4 with its original Colab trial records as experiment evidence.

The queued retry uses the same starting image and quantized loader, 65 frames, seed 3103 and the creator's shorter prompt. The creator rejected the retry because the flame failed to stay on the matchstick.

## E9 · Can the T4 finish the same 33-frame trial with staged loading?

**Hypothesis.** Reducing the simultaneously resident weights could let the T4 finish. The first runner loaded FP16 components with sequential offload. Its log stopped at startup and the creator found no MP4 after the reset. The retry encoded the same prompt using NF4 T5, released T5, then loaded the INT8 transformer and tiled FP16 VAE. The creator reviewed the resulting MP4. Retain this loader for the batch. Peak memory, the first failure's cause and the contribution of each change are unknown. Evidence comes from the two trial bundles, `colab/run_motion.py`, FAILURES and the creator's playback. E8 evaluates the motion; this comparison evaluates completion.

## E10 · Can the blackout preserve the phone screens?

**Hypothesis.** A locked pair of lighting states would make the outage legible while keeping the family stationary. The creator observed that the earlier scene opened in darkness. The revised preview uses a powered frame followed at the 12.35-second click by a registered dark frame, with separate masks for the practical lights and phones. The stored Shot 02 frames measure 95.0 before and 17.5 after in mean Pillow grayscale intensity (0–255). The review identified four illuminated phones and an empty-handed mother. Keep the registered switch. Evidence: VISUAL_REVIEW, the Shot 02 preview, its two source frames and the mix manifest. The brightness measurement describes the images; audience comprehension remains unmeasured.

**Subtitle cross-check.** The baseline radio SRT contains 17 cues; the vertical film SRT contains 24. Each file has at most two text lines per cue. E5 already records the three-line overflow and the splitter fix. Keep this as supporting evidence for E5. The two cuts include other edits, and there is no measured viewer preference between their layouts.

**Batch result and production decision.** Quantized LTX generated nine candidates on the free T4. The creator reviewed all nine. Shot 01 blurred toward the end, the Shot 03 retry lost the flame from the matchstick, Shot 05 blurred and lost the kolo, and Shot 08 blurred during character movement. Increasing Shot 03 from 33 to 65 frames did not deliver an acceptable ignition. Prompt and seed also changed. Given the deadline and remaining quota, the creator selected subtle FFmpeg camera motion over the approved fictional stills for all eight shots. The film contains no generated character animation.

## E11 · Targeted Shot 01 multi-reference face consistency edit (status: done; candidate rejected)

- **Hypothesis:** Conditioning Cloudflare FLUX.2 klein 4B on `shot02_power_on.png` (`input_image_0`), `fictional_cast_29be1bc0f64f.jpg` (`input_image_1`), and `shot_08.png` (`input_image_2`) will sharpen Father's and the daughters' faces and remove Father's inconsistent glasses while preserving the phone-focused poses.
- **Setup & resource usage:** Run `20261126T123837Z-990478` (`cf-ray a608f3825d44d981-ADD`), `@cf/black-forest-labs/flux-2-klein-4b`, `1024x1024`, `seed 101`, `steps=provider default`, `max_attempts=1`. Latency `7.966 s`, `120.31` estimated neurons, `$0.00` actual cost (`$0.001325` list-price estimate). Output SHA-256 `3bd812a7…039157` (kept git-ignored outside public release).
- **Result & decision:** Facial clarity and character likeness improved across all five actors and Father's glasses disappeared, **but** including `shot_08.png` pulled the four non-mother family members into `shot_08`'s phone-free conversation poses instead of looking down at glowing phones. The creator **rejected** the candidate, kept the existing approved opening frames (`shot02_power_on.png` and `shot_02.png`) with the improved FFmpeg slow zoom-in, and approved final rendering without further AI calls.

## Planned experiments (not yet run; not counted)
- **P1** Style instruction with vs without immutable traits ("young Ethiopian man"). The Gemini TTS
  docs advise against putting age and gender in `style`. Same text, model and voice. Costs 1 spare
  primary-TTS request.
- **P2** Ken Burns direction variety (push-in vs pan vs pull-back) between consecutive shots, judged by
  viewers.
- **P3** Character consistency: reference sheet + style block vs style block alone (fictional cast).
- **P4** Three ACE-Step candidates for the score, and the selection rationale.
- **P5** Wan 2.2 TI2V-5B at 480p vs FFmpeg Ken Burns for one shot: GPU minutes vs viewer preference.
- **P6** Ducking settings (threshold 0.02, ratio 6, attack 300 ms, release 1500 ms vs alternatives),
  measured in LUFS.
- **P7** Narration-first timing: provisional durations vs measured TTS durations, and the effect on total length.


## Audience Test 2 subtitle comparison · approved for production

**Hypothesis.** A modest type increase and short holds during existing pauses can improve legibility without moving a spoken cue or a picture cut. Horizontal Arial increased from 16 to 16.5 libass style units, vertical from 9 to 9.6. Bottom margins remain 20 and 60 respectively on the 288-unit subtitle canvas; side margins remain 40 and 18.

| Caption ending | Approved end | Candidate end | Extra reading time |
|---|---:|---:|---:|
| Laughter fills the room | 59.970 s | 60.320 s | 350 ms |
| We truly see each other | 71.060 s | 71.410 s | 350 ms |
| We are lost in conversation | 79.010 s | 79.510 s | 500 ms |

All three end before the next scene or end card. Short mid-sentence cues abut their successors and retain their existing timing. All cue starts and text remain unchanged. Measured final-caption reading speeds (characters per second, including spaces):

- 9x16: 1.650 → 2.150 s; 16.97 → 13.02 characters/s.
- 16x9: 1.634 → 2.134 s; 17.14 → 13.12 characters/s.

All 24 vertical and 19 horizontal cues fit within two rendered lines. At quarter resolution the minimum bottom clearance was 100 pixels vertical and 19 horizontal. Both full-length candidates reused the existing shot clips and end card, retained identical AAC stream hashes and decoded successfully. Only the subtitle composites were encoded. Production cache writes: zero. Local before/after screenshots, SRTs, render times, per-cue measurements and baseline/candidate hashes are in the ignored directory `private/audience_test2/`. The creator approved both editions. The production replay matched both reviewed encoded video and audio streams. No repeat audience measurement was collected.
