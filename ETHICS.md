# Ethics, privacy, licences and AI disclosure

The final cast is entirely fictional. The project changed scope on 26 November 2026; personal inputs and their local review derivatives were removed. The mother, father, son (27) and daughters (29 and 19) are Ethiopian/Habesha characters designed from text. Only synthetic cast and environment images condition production frames. No real person is depicted or voiced.

## 4. Voice
No voice cloning. Narration uses the stock Gemini TTS voice **Charon**. No real person's voice is
recorded, sampled or imitated.

## 5. Licences of models and outputs

| Component | Model / tool | Licence / terms | Project use |
|---|---|---|---|
| Keyframes | FLUX.2 klein 4B via Cloudflare | Apache 2.0 weights | Fictional images generated through Workers AI. [BFL model card](https://huggingface.co/black-forest-labs/FLUX.2-klein-4B) |
| Narration | Gemini Flash TTS, stock Charon; Flash-Lite comparison | Gemini API terms | Google disclaims ownership of generated content. The script is human-authored; text-generation probes failed. [Provider terms](https://ai.google.dev/gemini-api/terms) |
| Score | ACE-Step 1.5 on Colab | MIT model licence | Original generated instrumental selected by the creator; the storyboard pins its digest. [Publisher model card](https://huggingface.co/ACE-Step/Ace-Step1.5) |
| Motion trials | Lightricks LTX Video 0.9, pinned revision 8984fa25007f376c1a299016d0957a37a2f797bb | Lightricks RAIL-M. Both transformer shards date to the original December 11, 2024 conversion; the 0.9.1 checkpoint arrived December 19. | Section 6 leaves output responsibility with the user and applies the licence restrictions to output use. No weights ship. [Pinned licence](https://huggingface.co/Lightricks/LTX-Video/blob/8984fa25007f376c1a299016d0957a37a2f797bb/ltx-video-2b-v0.9.license.txt) · [Shard history](https://huggingface.co/api/models/Lightricks/LTX-Video/tree/8984fa25007f376c1a299016d0957a37a2f797bb/transformer?expand=true) |
| Assembly | FFmpeg 9.1 (gyan.dev full build) | LGPL/GPL (build includes GPL components such as libx264) | Not affected; tool only |
| Subtitles / end card | Windows Arial | Windows system-font terms | Burned-in text is permitted. Font binaries are excluded. Assembly requests installed Arial; fallback resolution depends on the machine. [Microsoft font FAQ](https://learn.microsoft.com/en-us/typography/fonts/font-faq) |
| Sound effects and radio-cut pad | Local FFmpeg synthesis | Project-authored signals | Assembly constructs clicks, hum, match and room tone from oscillators and seeded noise. The radio-cut placeholder uses synthesized tones. No external samples are required. |

Not used: Nano Banana, Omni Flash and Lyria (paid; zero quota). No living artist is named in prompts.
Styles are described by their qualities.

## 6. AI disclosure and provenance
- A visible **3 s end card**: "Made with AI" plus the credit line. Part of the film deliverable.
- The platform's AI-content label is **switched on** when posting (YouTube, TikTok, Meta).
- Watermarks and provenance metadata (SynthID, C2PA) are left intact. Assembly does not strip them on
  purpose. *(Re-encoding may still drop file-level metadata. This will be checked and documented.)*
- The public post identifies the family as fictional and the portrayal as AI-generated.
- The repository README states which assets are AI-generated.

## 7. Release checklist (all must be ticked before posting)
- [ ] End card present in both exports
- [ ] Platform AI label switched on
