# Phase B spikes

Throw-away experiment code for Phase B (technology experiments). Spike code is not production code; Phase C rebuilds what is kept under `frontend/` and `backend/`.

## Layout
One folder per task: `spikes/b-<n>-<topic>/`. Each spike has its own environment and a `README.md` with the exact commands to install, run and test it.

## Shared toolchain (project-local)
Set these in every shell before running `uv`, so that the interpreter and caches stay inside the project (both folders are git-ignored):

```bash
# Git Bash, from the project root
export UV_PYTHON_INSTALL_DIR="$PWD/.tools/python"
export UV_CACHE_DIR="$PWD/.tools/uv-cache"
uv venv --python 3.12 spikes/b-<n>-<topic>/.venv
```

```powershell
# PowerShell, from the project root
$env:UV_PYTHON_INSTALL_DIR = "$PWD\.tools\python"
$env:UV_CACHE_DIR = "$PWD\.tools\uv-cache"
```

Python 3.12.13 is installed at `.tools/python/` ([evidence](../evidence/2026-11-09-phase-b-setup/python.log)). Model files go in `spikes/<spike>/models/` (git-ignored by extension); record their SHA-256 in the technology register.

Node spikes: create an `.npmrc` with `ignore-scripts=true` and `update-notifier=false` (SEC-19) before `npm install`.

## Benchmark lock (timed runs only)
Timed benchmarks must not overlap, because they would slow each other down and give false numbers. Before a timed run, take the lock; release it afterwards:

```bash
until mkdir .bench-lock 2>/dev/null; do sleep 15; done   # take
echo "<task-id> $(date -Iseconds)" > .bench-lock/owner
# ... timed run ...
rm -rf .bench-lock                                       # release
```

**Rule change 2026-11-09**: hold the lock for any CPU/GPU-heavy work (timed runs, accuracy batches, builds, installs, browser runs), because unlocked heavy work contaminated B-1's timings. Light work (editing, reading, small unit tests) does not need it. Before each timed run, sample system CPU for 10 s; if the baseline is above 30 %, wait and retry. Record the baseline and that the run was taken under the lock in the evidence. The webcam can be opened by one program at a time, so camera runs also hold the lock.

## People's data
Live camera input may be processed, in memory only. No frame, landmark, mask, mesh or measurement of a real person is written to disk, logs or evidence ([ADR-0008](../docs/architecture/decisions/0008-no-storage-of-peoples-data.md)). Evidence records only aggregate numbers (latency, frame rate, counts).
