# Heritage Studio: *When the Power Goes Out* (መብራት ሄደ)

A storyboard-driven pipeline that turns `storyboard.json` into an Amharic-narrated heritage short
film. Built for the 10 Academy TRP2 Week 0 AI-Content Generation challenge.

**Status:** final production uses approved fictional stills with gentle FFmpeg camera motion, discrete electrical switches and the original Amharic soundtrack.

## Quick start (Windows PowerShell)
```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
Copy-Item .env.example .env      # then fill GEMINI_API_KEY, CLOUDFLARE_ACCOUNT_ID, CLOUDFLARE_API_TOKEN
.\.venv\Scripts\python.exe main.py radio-cut
```
Requires FFmpeg and FFprobe, either on PATH or set as `FFMPEG_PATH` and `FFPROBE_PATH` in `.env`.

**One command for the whole film (cached; only changed inputs re-run):**
```powershell
.\.venv\Scripts\python.exe main.py film --approved
```
Outputs: `outputs/final/when_the_power_goes_out_16x9.mp4` and `..._9x16.mp4`.

## Commands
| Command | What it does |
|---|---|
| `main.py validate` | JSON Schema + semantic validation of `storyboard.json` |
| `main.py script` | Extracts the human-authored script. No API call |
| `main.py narration [--shot shot_07]` | One Gemini TTS WAV per shot. Cached; only changed shots regenerate |
| `main.py timing` | Shot durations from **measured** narration. Speech is never truncated |
| `main.py radio-cut` | All of the above, then renders `outputs/radio_cut/radio_cut.mp4` |
| `main.py keyframes` | Fictional cast, keyframes and review sheet |
| `main.py shots` | FFmpeg Ken Burns + colour grade per shot, both aspect ratios |
| `main.py assemble` | Music + SFX + narration mix, end card, burned subtitles, both exports |
| `main.py merge-colab` | Merge Colab `colab_runs.jsonl` into runs.jsonl (idempotent) |
| `scripts/smoke_test.py all` | Provider smoke tests. Already-passed tests are reused, not re-run |
| `python -m pytest -q` | Offline tests with mocked providers |

Change one narration line in `storyboard.json`, then run `main.py radio-cut`. Only that shot's TTS
request is made (visible as a single new `model_call` in `runs.jsonl`). Everything else is a
`cache_hit`.

## What it costs
Free tiers only. Actual spend so far: **$0**. The measured list-price equivalent for all narration is
about $0.016. See COSTS.md.

## Reproducing from an isolated release directory or clean clone
For an offline release rehearsal, use a fresh isolated release directory (or clean Git clone once pushed) containing the hash-listed shot and lighting-state frames in `outputs/approved/frames.json`, the eight Charon WAVs and narration manifest, and the exact ACE-Step WAV named in the storyboard. Install the documented requirements and point the sample configuration at FFmpeg/FFprobe. Run `main.py validate` and the offline tests first. With network access disabled, run `.\.venv\Scripts\python.exe main.py film --approved`. This path uses the packaged stills and the existing Ken Burns stage. The creator rejected the LTX batch for production.

Record the checkout or directory revision, tool versions, run ID, input hashes, stream probes, both 60–90 s durations, subtitle and end-card checks. Repeat the command and inspect stage cache hits. In a disposable copy, change one line and verify the ordinary generation path invalidates the affected shot. An approved-input replay should reject stale narration. An anonymous GitHub clone reproduced both approved MP4s byte for byte with blank provider credentials. The first render took 372.20 s and the repeat took 2.40 s. See SUBMISSION_CHECKLIST.md for the run IDs and verification scope.

A stranger can run validation, tests, narration and the radio cut with their own API keys. Image generation uses fictional casting descriptions, generated cast sheets and a generated room. Replay also needs the selected music and cached assets. Provider outputs can vary between runs.

## Docs
DESIGN.md (audience, intent, tests) · ARCHITECTURE.md · EXPERIMENTS.md · FAILURES.md · COSTS.md ·
ETHICS.md · CLAUDE.md / AGENTS.md (agent guidance)
