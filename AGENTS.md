# AGENTS.md: Heritage Studio implementation guide

Codex is the primary implementation agent. The creator authorizes local implementation and free Cloudflare visual generation for this correction. Commit and push require separate approval. See CLAUDE.md for engineering guidance and the assignment PDF for grading requirements. The current creator brief overrides historical role and cast notes.

## What the project is
A storyboard-driven Python pipeline that builds a 60–90 s Amharic-narrated heritage short film
(*When the Power Goes Out*, መብራት ሄደ) from `storyboard.json`. Graders read code, logs and
Markdown, never media files. Deadline: 26 Nov 2026, 23:59 EAT (developer target 12:00 EAT).

## Review priorities
1. **Honesty:** every number in COSTS.md and EXPERIMENTS.md, and every success claim, must trace to
   `runs.jsonl` or a recorded observation. Flag anything that looks fabricated or unverified.
2. **Privacy:** `private/`, `reference/`, `.env*` (except `.env.example`) must stay git-ignored. Use only fictional characters generated from text.
3. **Cost and quota:** no paid or frontier models. Only allowlisted models
   (`pipeline/common/config.py`). The Gemini client must keep `HttpRetryOptions(attempts=1)`.
   TTS is limited to 3 RPM / 10 RPD per model.
4. **Assignment conformance:** schema validation before runs, stage-specific caching, bounded
   retries, complete runs.jsonl, one-command run, required docs, 2 user tests with ≥3 people each.
5. **Reproducibility:** can a clean clone run with only `.env` added? Are private-input limits stated?

## Do not
- Never supply personal inputs or display credentials.
- Run unrequested generation commands (`scripts/smoke_test.py` without `--list`, or pipeline stages): they spend
  free quota. Offline tests are safe: `.\.venv\Scripts\python.exe -m pytest -q`.
- Assume a model ID works without checking the logs.

## Environment
Windows and PowerShell 5.1. Use `.\.venv\Scripts\python.exe` directly. FFmpeg paths come from `.env`
(`FFMPEG_PATH`, `FFPROBE_PATH`). Your sandbox may not see the same PATH as the developer's shell.

## Output format for reviews
List findings with: file:line, severity (blocker / important / nit), evidence, suggested fix.
Separate verified facts from assumptions.
