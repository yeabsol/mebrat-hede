# Shot 03 ignition trial on a free Colab T4

Upload `shot03_trial_quantized.zip` to /content. Use the existing Python 3.12 environment with the pinned Shot 03 dependencies, bitsandbytes 0.46.1 and psutil. The launcher prefers /content/shot03_env/bin/python and otherwise uses python from PATH. Set SHOT03_PYTHON to select a different installed interpreter.

Mount Drive in a Python notebook cell.

```python
from google.colab import drive
drive.mount('/content/drive')
```

Run the following cell.

```bash
%%bash
set -eu
cd /content
unzip -oq shot03_trial_quantized.zip -d shot03_quantized
bash shot03_quantized/launch_shot03.sh
```

The MP4, metadata, motion_runs.jsonl, console and resource logs go to /content/drive/MyDrive/HeritageStudio/shot03-ltx. Model downloads use the runtime's Hugging Face cache. After a VM reset the last persisted sample identifies the last observed stage. A worker exit code is available when the shell survives.

The runner downloads only the pinned component directories, encodes both prompts with NF4 T5, releases the encoder, and uses the INT8 transformer and tiled FP16 VAE on CUDA. The configured trial is 384 by 384, 33 frames at 16 fps, and 30 denoising steps. Quantization happens during loading. The original encoder and transformer downloads total approximately 26.7 GB before the VAE on a cold cache. No same-revision prequantized replacement was verified. Actual peak memory and latency come from the runtime logs.

Watch at normal speed, then step through the frames. Require the match head to move against the striker, ignite once and stay alight while the hand withdraws. Reject a sliding whole image, changing fingers, a detached flame, a cut to a different hand or a static pose. Check the opening frame against the supplied still. This insert covers the last action in the spoken line; Mother's rise and reaching into the drawer need separate coverage. Fit insert onset by listening to “በጨለማው” and the ignition phrase, before the 32.2-second cut. Keep results under private review until selected. If the runtime fails, preserve the log and report the failing stage and resources.
