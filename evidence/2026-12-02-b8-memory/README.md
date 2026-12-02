# Evidence: B-8 memory, service side (2026-12-02)

Script: [measure_service_memory.py](measure_service_memory.py). Real MediaPipe Pose Landmarker (full), CPU delegate (GPU not used), 300 frames on the public-domain fixture `tests/fixtures/nasa_chari_full_length.jpg` at 960 px wide, plus the per-frame JPEG encode. Laptop on **battery** (Win32_Battery status 1).

Command: `cd backend && .venv/Scripts/python.exe -W ignore ../evidence/2026-12-02-b8-memory/measure_service_memory.py` → exit 0. Summary: [memory-summary.json](memory-summary.json).

| Point | Working set | Peak working set | Private |
|---|---|---|---|
| After imports | 36.3 MB | 36.3 MB | 442.9 MB |
| After model load | 163.3 MB | 163.3 MB | 557.2 MB |
| After 300 frames | 151.9 MB | 194.1 MB | 575.6 MB |

Per frame (perception + JPEG encode): p50 57.4 ms, p95 82.5 ms (n = 300, battery). B-1 measured p95 41.0 ms for perception alone on mains; these numbers are not comparable.

Against the [overview § 5](../../docs/architecture/overview.md) budget: `mirror-service` 1.4 GB. Measured private memory 576 MB, so within budget for the perception path. Reconstruction (Open3D, Anny) is not in the running app and is not measured.

Finding: the overview says models load at service start; the Phase C app loads the model when a session starts (`app.py`). This adds model-load time and a memory step at each session start.

NOT TESTED: browser memory (no browser automation here), whole-system memory, GPU path, mains power, real camera.
