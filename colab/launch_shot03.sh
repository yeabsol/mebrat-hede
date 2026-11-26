#!/usr/bin/env bash
set -eu
cd "$(dirname "$0")"
drive=/content/drive/MyDrive
test -d "$drive" || { echo "Mount Google Drive at /content/drive first."; exit 2; }
out="$drive/HeritageStudio/shot03-ltx"
mkdir -p "$out"
python_bin=${SHOT03_PYTHON:-/content/shot03_env/bin/python}
if [[ ! -x "$python_bin" && -z "${SHOT03_PYTHON:-}" ]]; then python_bin=$(command -v python); fi
run=$(date -u +%Y%m%dT%H%M%SZ)-$$
console="$out/$run-console.log"
resources="$out/$run-resources.log"
export PYTHONUNBUFFERED=1 HF_ENABLE_PARALLEL_LOADING=false
"$python_bin" -u -X faulthandler run_motion.py --shot shot_03 --image shot_03.jpg --out "$out" > >(tee -a "$console") 2>&1 &
worker=$!
(
    while kill -0 "$worker" 2>/dev/null; do
        date -u +%FT%TZ
        awk '/^(VmRSS|VmHWM):/' "/proc/$worker/status" 2>/dev/null || true
        awk '/^(MemAvailable|SwapFree):/' /proc/meminfo
        nvidia-smi --query-gpu=memory.used,memory.free --format=csv,noheader || true
        sleep 10
    done
) >> "$resources" 2>&1 &
monitor=$!
status=0
wait "$worker" || status=$?
kill "$monitor" 2>/dev/null || true
printf '%s worker_exit=%d\n' "$(date -u +%FT%TZ)" "$status" | tee -a "$console"
exit "$status"
