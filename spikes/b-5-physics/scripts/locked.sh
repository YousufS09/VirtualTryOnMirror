#!/usr/bin/env bash
# Run a command under the repository .bench-lock (spikes/README.md), with a 10 s system-CPU
# baseline before it (up to 3 tries while > 30 %, then run anyway and flag it) and a 2 s CPU sampler while it runs.
# Usage (from the repository root, Git Bash):
#   bash spikes/b-5-physics/scripts/locked.sh <log-dir> <label> <command...>
# Writes <log-dir>/<label>.log (command output + exit code) and <log-dir>/<label>.cpu.csv.
set -u
LOGDIR="$1"; LABEL="$2"; shift 2
ROOT="$(cd "$(dirname "$0")/../../.." && pwd)"
mkdir -p "$LOGDIR"
LOG="$LOGDIR/$LABEL.log"
CPU="$LOGDIR/$LABEL.cpu.csv"
COUNTER='\Processor(_Total)\% Processor Time'
: > "$LOG"
tries=0
while true; do
  tries=$((tries+1))
  until mkdir "$ROOT/.bench-lock" 2>/dev/null; do sleep 15; done
  echo "B-5 $LABEL $(date -Iseconds)" > "$ROOT/.bench-lock/owner"
  base=$(typeperf "$COUNTER" -si 1 -sc 10 2>/dev/null | grep '^"[0-9]' | awk -F'","' '{gsub(/"/,"",$2); s+=$2; n++} END {if (n) printf "%.1f", s/n; else print "NaN"}')
  echo "lock taken $(date -Iseconds); 10 s system CPU baseline (typeperf _Total, mean of 10 x 1 s): ${base} %" >> "$LOG"
  if awk -v b="$base" 'BEGIN {exit !(b != "NaN" && b <= 30)}'; then echo "baseline OK (<= 30 %)" >> "$LOG"; break; fi
  if [ "$tries" -ge 3 ]; then echo "FLAG: baseline still above 30 % after $tries tries: running anyway; numbers taken under background load" >> "$LOG"; break; fi
  echo "baseline above 30 %: releasing the lock and retrying in 60 s" >> "$LOG"
  rm -rf "$ROOT/.bench-lock"
  sleep 60
done
typeperf "$COUNTER" -si 2 > "$CPU" 2>/dev/null &
SAMPLER=$!
echo "\$ $*" >> "$LOG"
"$@" >> "$LOG" 2>&1
code=$?
WINPID=$(cat /proc/$SAMPLER/winpid 2>/dev/null); kill "$SAMPLER" 2>/dev/null; [ -n "$WINPID" ] && taskkill //F //PID "$WINPID" >/dev/null 2>&1
echo "exit code: $code" >> "$LOG"
rm -rf "$ROOT/.bench-lock"
echo "lock released $(date -Iseconds)" >> "$LOG"
exit $code
