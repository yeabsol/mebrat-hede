# DESIGN.md: audience, intent and user tests

Written **before any film imagery is generated**. Smoke tests so far used only a non-personal candle
and the Shot 7 narration line. Source: the developer's story brief (`reference/story_brief.md`,
kept private).

## 1. The film
- **Title:** *When the Power Goes Out* (መብራት ሄደ, "the electricity went").
- **Logline:** an evening power cut silences the TV and the Wi-Fi in an Addis Ababa living room. A
  mother lights a single white candle, and a family that had been absorbed in separate screens
  rediscovers conversation, laughter and togetherness.
- **Form:** 8 shots plus a 3 s AI-disclosure end card. About 75 s (60–90 s allowed). Amharic narration
  from the creator's perspective, burned-in English subtitles, an original Tizita-inspired instrumental
  score, and both 9:16 and 16:9 versions.

## 2. Audience
- Ethiopian families, and Ethiopian young adults.
- The Ethiopian diaspora, for whom *mebrat hede* is a shared memory of home.
- Anyone who recognises everyday electricity outages.
- **Primary viewing context:** a phone, vertical, scrolling a social feed (TikTok, Instagram Reels,
  YouTube Shorts, Telegram or Facebook shares in family groups). Sound is often on, but subtitles
  must carry the story for silent viewing and for non-Amharic speakers.

**Define statement:** *How might we help Ethiopian families, at home and abroad, recognise that the
moments when the screens go dark can be the moments they see each other again?*

## 3. Personal and cultural meaning
- *Mebrat hede* is said in almost every Ethiopian home. It is a small, shared frustration that every
  viewer has lived through, which makes the opening instantly recognisable.
- The candle, the kolo bowl, the *sini* coffee cups and the mother's unhurried calm are familiar
  domestic details, not exotic ones. The film should feel like *our* living room.
- The mother is a fictional Ethiopian woman. Her calm is the emotional centre of the film. The narrator
  is the creator, a young adult looking back. The film is an act of gratitude, not a lecture about
  technology.
- **Tizita**, the Ethiopian musical mode and feeling of nostalgic longing, shapes the score. It is the
  sound of remembering.

## 4. Emotional intent
The audience moves from **recognition** ("that's my house") and **mild frustration** (the "ኡፍ!") to
**warmth**, **nostalgia** and **gratitude**. At the end they should feel that losing the electricity
gave something back, and perhaps put their own phone face-down for a while.

Central line (Shot 7, to keep through revisions): *"Sometimes, it is only when the lights go out…
that we truly see each other."*

## 5. Shot plan: narrative purpose (the reason for every shot)

| # | Title | Dur. (provisional) | Why this shot exists | Visual / camera | Motion plan |
|---|---|---|---|---|---|
| 1 | Separate Quiet | 10 s | Shows the family together physically but apart mentally | Wide living room at evening, cold blue screen light; mother on the sofa; slow push-in | FFmpeg push-in |
| 2 | Mebrat Hede | 7 s | Interrupts the routine; the recognisable moment | TV dies, router dark, one phone still lit; cut to darkness | FFmpeg programmatic darkening |
| 3 | The Spark | 8 s | First sign of hope and warmth | Macro close-up of a woman's hand striking a match; orange flame, thin smoke | Wan I2V if feasible, else FFmpeg zoom |
| 4 | The Candle | 8 s | Makes the mother the emotional centre | Mother beside a white candle on a porcelain saucer, warm light on her face; medium close-up push-in | Wan I2V, else FFmpeg push-in |
| 5 | Phones Face-Down | 8 s | The family's voluntary choice to disconnect | Table: two phones face-down, kolo, sini cups, candlelight; slow pan | FFmpeg pan |
| 6 | Shadows on the Wall | 10 s | The warmth and joy of real conversation | Mother smiling, family shadows on a cream wall; others shown from behind or obscured | Wan I2V if identity holds, else FFmpeg |
| 7 | Quiet Realization | 10 s | Delivers the film's message | Close-up of melting wax; flame reflected in a glass of water; minimal movement | Subtle flame (Wan) or FFmpeg gentle zoom |
| 8 | Mebrat Meta | 11 s | The transformation survives the light's return | Same framing as Shot 1, overhead light back, phones still face-down; slow pull-back | FFmpeg lighting change + pull-back |
| End | AI disclosure | 3 s | Honesty with the audience; required deliverable | "Made with AI" / "Story, pipeline & direction by Yeabsira Solomon"; dark warm background | Static, rendered in code |

Final durations will follow the **measured** narration length (Shot 7's take is 8.06 s on the primary
model). Narration is never truncated or sped up to fit.

## 6. Visual direction
- Cinematic photorealism. A modest, comfortable, authentic contemporary Addis Ababa living room:
  cream textured walls, brown sofa, wooden coffee table, TV, phones, white wax candle, porcelain
  saucer, glass of water, kolo bowl, *sini* cups.
- Consistent furniture, clothing, hairstyle and room layout, locked through a reference sheet and
  style block before any keyframe.
- Natural skin texture, subtle film grain, restrained camera movement, and centre-safe compositions so
  9:16 and 16:9 crops both work.
- **Lighting arc:** shots 1–2 cold blue screen light, then darkness; shots 3–7 warm amber candlelight
  that grows more intimate; shot 8 electric light returns but the warmth stays.
- No text inside generated images. All titles and subtitles are added in code.
- The father, mother and three adult children have distinct fictional identities and consistent clothing.

## 7. Audio direction
- **Narration:** Gemini TTS, stock voice `Charon` (no cloning). Natural Amharic, warm and intimate,
  gentle pacing, meaningful pauses, no exaggerated acting. The final voice will be chosen after
  listening tests (EXPERIMENTS.md E1).
- **Score:** an original Tizita-inspired instrumental with krar-like plucked strings, subtle
  masenqo-like textures, minimal percussion and no vocals. It must not copy any existing song.
  - Cue plan: silent in shots 1–2 (room ambience, an electrical click, then silence); begins gently at
    shot 3; develops through shots 4–6; softens in shot 7; swells after the last words of shot 8;
    fades on the end card.
  - About 55–60 s long. Ducked under narration.
- **Mix:** voice-led. Two-pass loudnorm to about −14 LUFS with true peak ≤ −1 dBTP. Check on a phone
  speaker and on headphones.

## 8. User tests

### Test 1: radio cut (narration over placeholder music on a black screen)
**Prototype:** `outputs/radio_cut/radio_cut.mp4`. 86.4 s; Amharic narration (Gemini Flash TTS,
Charon); a locally synthesised placeholder pad that starts at Shot 3, so shots 1–2 keep their intended
silence; ducked under the voice; −14.0 LUFS; English subtitles burned in (bottom-centre, white with black outline, ≤2 lines) plus `subtitles_en.srt`.

Suggested questions:
1. What is the film about, in one sentence?
2. Where did you feel something?
3. Was any word unclear or mispronounced?
4. Did it feel too long anywhere?
5. Would you share it?

**Status: DONE, 2026-11-25.** Three participants from the target audience reviewed the radio cut
(revised Shot 01, burned-in English subtitles, 86.4 s). Baseline evidence is preserved at
`outputs/radio_cut/baseline_test1/radio_cut.mp4` (sha256 12d43aaf…).

| Participant | Story comprehension | Emotional response | Narration | Pacing | Suggested improvement |
|---|---|---|---|---|---|
| P1 | Understood the power outage and family reconnection, including the ending | Recalled childhood and family memories | Clear and natural | Voice and subtitles synchronised perfectly | None |
| P2 | Understood technology-induced distance and the importance of family connection | Interested, engaged and emotionally connected | Generally understandable and natural | Good | None |
| P3 | Understood the importance of disconnecting from devices to reconnect with family | Nostalgic, thoughtful and touched by the ending | Understandable, calm and appropriate | Easy to follow | Add more background sound or soft music to strengthen the emotional atmosphere |

**Insights:**
- All 3 understood the intended message, including the ending. The intent (§4) lands from audio and
  subtitles alone.
- 2 of 3 reported nostalgia or memory (P1, P3). That is the target emotion.
- Narration was clear or understandable for all 3, and no mispronunciation was reported. Pacing at
  86.4 s was not felt as slow.
- The only requested change is atmosphere (P3): the placeholder pad and the silence leave the sound
  feeling thin.

**Design decision (creator, 2026-11-25):** keep the approved story, narration, pacing and subtitles
unchanged. **Accept P3's suggestion** as a **planned, audience-driven improvement (not yet implemented)**:
- Keep the intentional silence around the power outage (shots 01–02: no music; room ambience, then an
  electrical click into silence).
- Replace the placeholder pad with the original Tizita-inspired instrumental (ACE-Step 1.5) from Shot 03,
  ducked under the narration.
- Add subtle environmental sound: room ambience (shots 01, 05), a match strike (shot 03), soft family
  laughter (shot 06).
- **Evaluation:** in Test 2, ask specifically whether the sound and music strengthen the atmosphere
  compared with this baseline.

**Changes to the storyboard as a result:** none to story, narration or timing. The music and SFX plan
was added to `storyboard.json` (`music`, `audio_notes`).

### Creator preview review (2026-11-26, pre-Test 2; not Audience Test 2)

Before running Audience Test 2, the creator reviewed all four corrected scene previews (`outputs/previews/`): **16 of 17 review checks passed**.
- **Passed (16/17):** smooth slow zoom-in in Shot 01, 16:9 and 9:16 framing, seating positions, blackout transition and lighting effects, match scratch SFX moved to Shot 04 (`32.3 s`), Shot 06 transition synchronized with `"ሁላችንም ዙሪያውን እንሰበሰባለን"` (`49.40 s`), kolo continuity, and narration/subtitle synchronization.
- **Remaining issue (1/17):** faces in Shots 01 and 02 (especially Father's glasses and the daughters) were soft and inconsistent with later family keyframes. The creator approved one targeted Cloudflare FLUX.2 klein 4B edit (`run_id 20261126T123837Z-990478`, `seed 101`, `1024x1024`, `7.966 s`, `120.31` estimated neurons, `$0.00`, `cf-ray a608f3825d44d981-ADD`).
- **Candidate decision (creator, 2026-11-26):** **rejected.** Although facial sharpness and likeness improved across all five characters, conditioning on `shot_08.png` as a third reference overrode the phone-holding poses so the four non-mother family members dropped their phones and looked at each other. The creator returned to the previous approved opening stills ([shot02_power_on.png](outputs/approved/shot02_power_on.png) and [shot_02.png](outputs/approved/shot_02.png)), accepting their existing clarity/consistency limitations, and approved all 16/17 corrections for final rendering.

### Test 2 · 26 November 2026

Three viewers reviewed the near-final film. The creator supplied these responses and separately approved both complete exports.

| Viewer | Message and emotional response | Picture, audio and captions | Suggested change |
|---|---|---|---|
| P1 | Devices can distance people close to us. The outage brought the family together and recalled childhood outages, family stories and companionship. | Candle lighting and gathering matched the narration. English captions helped; some went by quickly. | Give the conversation more time to deepen the connection. |
| P2 | The family put their phones down, talked and laughed, then stayed engaged after electricity returned. Described the emotional response as “Good.” | Reported perfect alignment and clear presentation. | None. |
| P3 | Physical proximity does not guarantee emotional connection. Sad at the opening, happy and hopeful at the end. | Cold screens giving way to warm candlelight conveyed the theme. Some scenes held too long. Captions were understandable; larger mobile type would help. | Add subtle movement to make scenes more natural. |

Two viewers identified distinct caption needs: dwell time and mobile type size. The creator approved both subtitle editions. Production now uses the larger type and the three extended caption holds recorded in EXPERIMENTS. Retain the approved conversation duration: the family is visible together from 49.4 s and the last exchange already has a quiet hold. Extending the final caption gives the line more reading time within that hold. Defer new character animation. Nine T4 candidates showed blur, failed ignition or unstable props (EXPERIMENTS E8–E10). Existing camera motion remains intact. No post-change audience response has been collected.

## Final picture decision

The creator selected gentle FFmpeg camera moves across fictional stills after reviewing all nine LTX candidates. The switch to darkness and the return of power follow the original audio cues. The candle precedes the bowl of kolo, which first appears in Shot 05. The square compositions retain the family and tabletop in both aspect ratios. Acting beats such as the match strike are conveyed by the still, narration and sound effects.
