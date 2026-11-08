# A-8 backend review: supporting experiments

- **Task**: A-8, Backend Architect review of ADR-0002 and the Session API 0.3.0 / stream envelope 0.2.0 contracts. Review: [docs/architecture/reviews/a-8-backend-review.md](../../docs/architecture/reviews/a-8-backend-review.md).
- **Machine**: interim dev machine ([2026-11-08-dev-machine](../2026-11-08-dev-machine/README.md)): Ryzen 5 5600H, 8 GB, Windows 11 Home 10.0.26300. Mains or battery and power plan were **not recorded** for this run, so treat the timings as indicative only.
- **Software**: Python 3.11.4 with the pre-installed jsonschema 4.21.1, referencing and PyYAML. **Nothing installed or downloaded.** FastAPI, Starlette, Uvicorn and `websockets` are not installed, so nothing here tests them.
- **Data**: synthetic only (made-up ids, random landmark values, zero-filled or random pixel buffers). No customer data, no camera, no network.
- **Mocked components**: none. No producer or consumer code exists. Section 5 is a **simulation model**, not a measurement of any system.

## Command

From the repository root (Git Bash):
```bash
python -I -W ignore::DeprecationWarning evidence/2026-11-08-a8-backend-review/a8_experiments.py . > evidence/2026-11-08-a8-backend-review/a8-experiments.log 2>&1
```
Exit code 0. Output: [a8-experiments.log](a8-experiments.log). Script: [a8_experiments.py](a8_experiments.py).

## Results (from the log)

| # | What | Result |
|---|---|---|
| 1 | Schema gap probes: 14 synthetic instances, each checked against the review's claim about whether the v0.3 contracts accept it | All 14 behaved as the review claims (`UNEXPECTED count: 0`). The contracts **accept**: `hello_ack` without `processWidth`/`processHeight`; `hello` with an empty `contracts` map; `maxInFlight` 4; envelope `sessionId` `"s1"`; a stream `error` with a free-form code and a value-echoing message; a `[0,0,4]` frame blob; payload width ≠ blob width; a `float32` blob at byte offset 3; a `Selection` with 10 000 product ids. They **reject**: a `heartbeat` or `session_state` message type, and `session_ended` with receipt fields |
| 2 | Python-side per-message cost (best of 5) | Frame decode (magic, length, `json.loads` of a 328 B header, bounds check, zero-copy view) **5.1 µs**. 921 600 B copy **47 µs**. `perception_frame` header (33+33 pose, 2×21×2 hand landmarks): **17 260 B**, `json.dumps` **0.31 ms**, `json.loads` **0.19 ms**. `body_model` header 3 483 B, `json.dumps` **0.065 ms**. jsonschema validation with a pre-built validator: frame **0.35 ms**, body_model **1.8 ms**, perception_frame **6.5 ms** |
| 3 | Pure-Python unmasking of one 921 600 B client frame | Per-byte loop **73.6 ms** (86.5 ms in the first run); big-integer XOR **2.5 ms**. A C implementation was not tested |
| 4 | Clocks and asyncio on Python 3.11.4 / Windows | `time.monotonic` = `GetTickCount64`, resolution **15.625 ms** (observed steps 15–16 ms); `perf_counter` = QPC, 100 ns. Default loop `ProactorEventLoop`. `asyncio.sleep(0.002)` overshoots by **p50 13.6 ms**. Worker-thread → loop handoff (`call_soon_threadsafe`): **0.07 ms p50** when idle or when the background thread runs GIL-releasing `hashlib`; **15.6 ms p50 / 50.7 ms p95 / 79 ms max** when a background thread runs a pure-Python loop (first run: 31.6 / 63.5 / 94 ms) |
| 5 | SIMULATION: camera 30/60 fps, readback 4 ms, upload 3 ms, perception N(50, 5) ms, downlink 3 ms, one worker, one newest-wins waiting slot | 30 fps: `maxInFlight 1` → **14.3 Hz**, capture→result p95 **68 ms**; `maxInFlight 2` → **20 Hz**, p95 **103 ms**, **0 stale drops**; send every frame → 20 Hz, p95 94 ms, 10 stale drops/s. 60 fps: 14.8 Hz / 68 ms; 20 Hz / 106 ms; 20 Hz / 80 ms |

The script was run twice; the second run is the saved log. The numbers that differ between the two runs (unmask loop, GIL-contended handoff) are quoted with both values above.

## Limits (NOT TESTED)

- Nothing about FastAPI, Starlette, Uvicorn or `websockets` was executed. Statements about them in the review are based on documentation and are marked NOT TESTED there.
- Section 4's contended-handoff case starts a new thread for each sample, which needs the GIL too. It is a stress case that shows the effect. It does not predict the real hot loop, which B-6 must measure with the real libraries.
- Section 5 is a deterministic model with assumed step times taken from overview § 4 budget lines. It shows the structure of the trade-off and does not measure the system.
- No ECMAScript or browser behaviour was run (for example, the `Float32Array` alignment rule is quoted from the ECMAScript specification, not executed).
