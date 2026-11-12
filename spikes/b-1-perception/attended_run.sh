#!/usr/bin/env bash
# B-1 ATTENDED live-camera runs. Each needs ONE consenting person in front of the webcam.
# Frames are processed in memory only; only aggregate numbers are written to
# evidence/2026-11-09-b1-perception/ (ADR-0008). No video, screenshots, traces or landmarks are saved.
# Each run takes .bench-lock itself, samples a 10 s CPU baseline (recorded; flagged above 30 %),
# shows a 5 s countdown, then runs 60 s: first 20 s STAND STILL, then MOVE NATURALLY.
#
# From the repository root in Git Bash, one command per run (about 1.5 minutes each):
#   bash spikes/b-1-perception/attended_run.sh 1   # Python: MediaPipe pose full + hands + segmentation (CPU)
#   bash spikes/b-1-perception/attended_run.sh 2   # Browser: tasks-vision in a Worker, GPU delegate on the RTX 3050, same tasks
#   bash spikes/b-1-perception/attended_run.sh 3   # Python: alternative model RTMO-t (ONNX Runtime CPU), body only
set -u
cd "$(dirname "$0")/../.."
ROOT=$PWD
EV=$ROOT/evidence/2026-11-09-b1-perception
PY=$ROOT/spikes/b-1-perception/.venv/Scripts/python.exe
B=$ROOT/spikes/b-1-perception/py/bench.py
N=${1:-}
case "$N" in
  1) LABEL=py-live-mp-full-stack; CMD=("$PY" "$B" --label "$LABEL" --pipeline mp --pose full --hands --seg selfie_segmenter --source live --duration 60) ;;
  2) LABEL=web-live; CMD=(node run-bench.mjs --label "$LABEL" --source live --duration 60 --high-perf-gpu --configs "GPU:full+hands+seg") ;;
  3) LABEL=py-live-rtmo-t; CMD=("$PY" "$B" --label "$LABEL" --pipeline rtmo --rtmo t --source live --duration 60) ;;
  *) echo "usage: bash spikes/b-1-perception/attended_run.sh 1|2|3"; exit 64 ;;
esac
ONLINE=$(powershell -NoProfile -Command "(Get-CimInstance -Namespace root/wmi -ClassName BatteryStatus -ErrorAction SilentlyContinue | Select-Object -First 1).PowerOnline" 2>/dev/null | tr -d '\r')
if [ "$ONLINE" != "True" ]; then
  echo "WARNING: the laptop is on BATTERY (PowerOnline=$ONLINE). Plug in the charger: battery mode slowed B-1 timings about 1.5x."
  echo "Continuing in 10 s anyway (Ctrl+C to stop)."; sleep 10
fi
cat <<'EOF'
========================================================================
B-1 attended run: stand 2-3 m from the camera, whole body (at least head
to knees) in view. After the countdown: 20 s STAND STILL facing the
camera, arms relaxed; then MOVE NATURALLY (turn, raise arms, step side
to side) until the run ends (60 s). Nothing but aggregate numbers is saved.
========================================================================
EOF
LOG=$EV/attended-run-$N.log
echo "\$ ${CMD[*]}" | tee "$LOG"
if [ "$N" = 2 ]; then cd "$ROOT/spikes/b-1-perception/web"; fi
"${CMD[@]}" 2>&1 | grep -v -E "^(W|I)0000 |inference_feedback_manager|landmark_projection_calculator|^All log messages before absl" | tee -a "$LOG"
echo "exit=${PIPESTATUS[0]}" | tee -a "$LOG"
