"""Run independent visual review candidates against the populated Colab model cache."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys


# Lighting switches in shots 02 and 08 already have approved timed transitions.
# Their motion candidates cover the hold after the switch.
JOBS = [
    ("shot_03", "match_retry", 65, 3103, "Static close-up camera. The unlit wooden match slides firmly along the matchbox striker. A small warm yellow-orange flame ignites on its tip. The hand pulls the burning match away from the box. The match remains steadily burning at the end."),
    ("shot_01", "scroll", 33, 101, "Locked wide shot. A thumb slowly scrolls a phone screen. The seated mother waits quietly."),
    ("shot_02", "power_off_hold", 33, 102, "Locked camera in the dark room. The four phone users pause with their screens glowing. Mother sits quietly with empty hands."),
    ("shot_04", "light_wick", 33, 104, "Locked close-up. The burning match touches the candle wick. A small yellow flame catches on the wick. The white candle stays on its saucer."),
    ("shot_05", "set_down_kolo", 33, 105, "Locked camera. The serving hand finishes lowering the white bowl of kolo to the tabletop beside the lit candle."),
    ("shot_06", "tell_story", 33, 106, "Locked camera. Mother gestures gently with one hand as she tells her story by candlelight."),
    ("shot_06", "listen", 33, 2106, "Locked camera. The listening family slowly smiles in response to Mother's story."),
    ("shot_07", "flame", 33, 107, "Static close-up. The small warm candle flame flickers gently above the same wick."),
    ("shot_08", "offer_kolo", 33, 108, "Locked wide shot in the restored room light. Father reaches toward the bowl of kolo to offer some. The bowl stays in place."),
]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--list", action="store_true")
    parser.add_argument("--out", type=Path, default=Path("/content/drive/MyDrive/HeritageStudio/motion-batch"))
    args = parser.parse_args()
    root = Path(__file__).resolve().parent
    inputs = json.loads((root/"batch_inputs.json").read_text())
    if args.list:
        for shot, action, frames, seed, _ in JOBS:
            print(f"{shot} {action}: {frames} frames, 16 FPS, seed {seed}")
        return
    args.out = args.out.resolve()
    if args.out.is_relative_to(Path("/content/drive").resolve()) and not Path("/content/drive/MyDrive").is_dir():
        parser.error("Mount Google Drive before starting the batch")
    args.out.mkdir(parents=True, exist_ok=True)
    failed = []
    env = dict(os.environ, HF_HUB_OFFLINE="1", HF_ENABLE_PARALLEL_LOADING="false", PYTHONUNBUFFERED="1")
    for shot, action, frames, seed, prompt in JOBS:
        entry = inputs[shot]
        image = root/entry["file"]
        dest = args.out/shot/action
        dest.mkdir(parents=True, exist_ok=True)
        print(f"Starting {shot}/{action}", flush=True)
        with (dest/"console.log").open("a", encoding="utf8") as log:
            if not image.is_file() or hashlib.sha256(image.read_bytes()).hexdigest() != entry["sha256"]:
                print("Approved input missing or hash mismatch", file=log)
                failed.append(action)
                continue
            cmd = [sys.executable, "-u", "-X", "faulthandler", "run_motion.py", "--shot", shot,
                   "--image", str(image), "--out", str(dest), "--frames", str(frames),
                   "--seed", str(seed), "--prompt", prompt]
            result = subprocess.run(cmd, cwd=root, env=env, stdout=log, stderr=subprocess.STDOUT)
            print(f"worker_exit={result.returncode}", file=log)
            if result.returncode:
                failed.append(action)
        print(f"{shot}/{action} exit={result.returncode}", flush=True)
    if failed:
        sys.exit("Unsuccessful candidates: " + ", ".join(failed))


if __name__ == "__main__":
    main()
