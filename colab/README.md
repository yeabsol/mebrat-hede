# Colab GPU runners

Manual Colab runs of our own scripts (`generated_by: colab_runner`). Outputs are imported into
`outputs/`, and `colab_runs.jsonl` is merged into `runs.jsonl` with
`.\.venv\Scripts\python.exe main.py merge-colab` (append-only, de-duplicated).

## Music: ACE-Step 1.5 on a T4. Completed 2026-11-25
Recorded environment:
- `colab/python-version.txt`: Python 3.12.16
- `colab/acestep_revision.txt`: ACE-Step commit `ca1e85fe…`
- `colab/requirements-colab.txt`: 141 pinned packages, including torch 2.10.0+cu128 and transformers 4.57.6

Procedure that worked:
1. Runtime → **T4 GPU**. Mount Drive.
2. Clone ACE-Step 1.5 to `/content/ACE-Step-1.5` and check out the recorded commit.
3. **Use `uv` with Python 3.12.** Colab's default Python 3.13 is not supported by ACE-Step
   (FAILURES F11). Create the environment with uv on Python 3.12 and install ACE-Step into it.
4. Run with **`MPLBACKEND=Agg`**. Colab's inline matplotlib backend breaks the run (FAILURES F12).
5. Upload `storyboard.json`, `outputs/timing/timing.json` and `colab/run_music.py`, then run, for example:
   `MPLBACKEND=Agg uv run python run_music.py --storyboard storyboard.json --timing timing.json --out <drive>/music --candidates 1`
   (`--lm-backend pt` was used).
6. Download the WAVs and `colab_runs.jsonl` to `outputs/music/candidates/<batch>/`.
   Record `pip freeze`, the Python version and the ACE-Step commit in `colab/`.

Measured (merged into runs.jsonl): 3 candidates in 2 sessions, each 67.0 s, 48 kHz stereo WAV.
Generation took 9.2 s and 13.3 s. Model load took 120.6 s (first session) and 29.8 s. Total 2.88 GPU minutes on the T4.

Note: run_music.py **v1** logged the *requested* seed (1975) and the *configured* LM, not the actual
per-output seeds or the LM actually loaded. **v2** logs `requested_seed`, the actual `seed` list,
`lm_configured` and `lm_loaded`.

## Wan 2.2 (optional)
Not run. All moving shots use the FFmpeg Ken Burns fallback (`pipeline/stages/shots.py`).
