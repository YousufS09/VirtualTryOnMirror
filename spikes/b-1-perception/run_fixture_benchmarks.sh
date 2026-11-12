#!/usr/bin/env bash
# B-1 (lean scope, human decision 2026-11-12): tests plus the timed fixture runs that decide ADR-0009,
# repeated REPEATS times (default 2). No camera, no person.
# Lock rule (coordinator 2026-11-09): .bench-lock is held for ANY CPU/GPU-heavy work, so this script
# takes it ONCE for the whole batch and releases it on exit; children see B1_LOCK_HELD=1.
# Quiet gate (coordinator 2026-11-12): each timed run samples system CPU for 10 s first and records it;
# above 30 % the run still proceeds and is FLAGGED (the human's own browsers keep the baseline near 40 %).
# Run from the repository root in Git Bash:  bash spikes/b-1-perception/run_fixture_benchmarks.sh
set -u
cd "$(dirname "$0")/../.."
ROOT=$PWD
EV=$ROOT/evidence/2026-11-09-b1-perception
PY=$ROOT/spikes/b-1-perception/.venv/Scripts/python.exe
B=$ROOT/spikes/b-1-perception/py/bench.py
LOG=$EV/fixture-benchmarks.log
mkdir -p "$EV"
: > "$LOG"

until mkdir "$ROOT/.bench-lock" 2>/dev/null; do echo "[lock] waiting ..."; sleep 15; done
echo "B-1 $(date -Iseconds) fixture batch" > "$ROOT/.bench-lock/owner"
trap 'rm -rf "$ROOT/.bench-lock"; echo "[lock] released $(date -Iseconds)" | tee -a "$LOG"' EXIT
echo "[lock] acquired $(date -Iseconds)" | tee -a "$LOG"
export B1_LOCK_HELD=1

run() {  # run <command...>; logs the command, its output and its exit code
  echo "\$ $*" | tee -a "$LOG"
  "$@" 2>&1 | grep -v -E "^(W|I)0000 |inference_feedback_manager|landmark_projection_calculator|^All log messages before absl" | tee -a "$LOG"
  echo "exit=${PIPESTATUS[0]}" | tee -a "$LOG"
}

# --- correctness tests (untimed, CPU-heavy, so inside the lock) ---
(cd "$ROOT/spikes/b-1-perception/py" && run "$PY" -m pytest -q -rs -p no:cacheprovider test_spike.py)

D=${DURATION:-30}
run $PY $B --label py-fixture-mp-gpu-attempt --pipeline mp --pose full --delegate gpu --duration 5
for R in $(seq 1 "${REPEATS:-2}"); do
  # Python path: MediaPipe Tasks on CPU (the GPU delegate does not exist on Windows, see gpu-attempt)
  run $PY $B --label py-fixture-mp-full-r$R       --pipeline mp --pose full --duration "$D"
  run $PY $B --label py-fixture-mp-full-stack-r$R --pipeline mp --pose full --hands --seg selfie_segmenter --duration "$D"
  # Alternative (already working): RTMO-t via ONNX Runtime CPU
  run $PY $B --label py-fixture-rtmo-t-r$R        --pipeline rtmo --rtmo t --duration "$D"
  # Browser path: tasks-vision in a Web Worker, installed Edge, RTX 3050 forced
  (cd "$ROOT/spikes/b-1-perception/web" && run node run-bench.mjs --label web-fixture-dgpu-r$R --source fixture --duration "$D" --high-perf-gpu \
    --configs "CPU:full,CPU:full+hands+seg,GPU:full,GPU:full+hands+seg")
done
# Browser default GPU choice (AMD iGPU), once
(cd "$ROOT/spikes/b-1-perception/web" && run node run-bench.mjs --label web-fixture-igpu --source fixture --duration "$D" --configs "GPU:full+hands+seg")
# Network observation for G36 (Python): 120 s, sampling continues 20 s after the tasks close
run $PY $B --label py-fixture-mp-network-120s --pipeline mp --pose full --hands --seg selfie_segmenter --duration 120 --linger 20
run $PY "$ROOT/spikes/b-1-perception/py/summarize.py"
echo "done" | tee -a "$LOG"
