# B-1 perception spike: evidence

Task B-1 (Phase B, lean scope per human decision 2026-11-12). Spike code and commands: [spikes/b-1-perception/](../../spikes/b-1-perception/README.md). Decision drafted from these results: [ADR-0009](../../docs/architecture/decisions/0009-perception-stack-and-placement.md) (Proposed).

## Requirements tested
- [poc-targets.md](../../docs/architecture/poc-targets.md): "Perception latency (per frame; CPU or GPU, record which) | ≤ 50 ms p95"; "overlay update ≥ 15 Hz"; "Render … ≥ 30 FPS".
- [ADR-0001](../../docs/architecture/decisions/0001-runtime-placement.md), perception row: "**Overturn to browser** if WASM p95 ≤ Python p95 + measured transfer p95 (+10 %) **and** render stays ≥ 30 FPS with perception running in the worker", applied to "the faster measured configuration of each" (amendment 2026-11-08).
- [phase-a-gate.md](../../docs/architecture/phase-a-gate.md) G36: "B-1 records which MediaPipe endpoints are contacted".
- Coordinator 2026-11-12: peak RAM with models loaded (replaces B-8 for perception).

## Which runs count
| Batch | When | Status | Why |
|---|---|---|---|
| Run 1 ([log](fixture-benchmarks-run1-INVALID.log)) | 2026-11-09 13:4x–14:00 | **Discarded** | Harness bug: warm-up and timed loop used different timestamp clocks, so MediaPipe's time-based smoothing saw 1 ms frame spacing (fixed in `py/bench.py`; regression test `test_mediapipe_tracks_fixture_motion_with_real_frame_spacing`). Also inside the B-2 unlocked window (about 12:50–14:32). Browser rAF throttled by window occlusion. JSONs deleted |
| Run 2 ([log](fixture-benchmarks-run2-INVALID.log)) | 2026-11-09 14:23–14:41 | **Discarded** | System CPU 64–96 % from other spikes' unlocked work (coordinator ruling). JSONs deleted |
| Run 3 ([log](fixture-benchmarks-run3-INCOMPLETE.log)) | 2026-11-09 18:48–19:23 | **Discarded** | Cut off by a session stop mid-batch. JSONs deleted |
| **Run 4** ([log](fixture-benchmarks.log)) | **2026-11-12 07:51–08:08** | **Used** | Ran alone (B-2 and B-5 done). `.bench-lock` held for the whole batch, tests included (acquired 07:51:25, released 08:08:45). 2 repeats |

## Environment (run 4)
- PoC machine: Ryzen 5 5600H 6C/12T, 8 GB RAM, RTX 3050 Laptop 4 GB (driver 610.91), AMD Radeon iGPU; Windows 11 (10.0.26300).
- **Power: on battery** (`powerPlugged: false` in every Python JSON; `BatteryStatus.PowerOnline = False`; Balanced plan). This affects both paths equally, but absolute numbers are likely pessimistic. Results on mains power: **NOT TESTED**.
- **CPU baseline**: each timed run sampled system CPU for 10 s first (`quietGate` in each JSON). Range 7.2–58.0 %. Above 30 % (flagged `NOT MET`, run proceeded): `py-fixture-mp-full-r2` (58.0 %), `py-fixture-rtmo-t-r1` (33.5 %). The human's own Edge/Chrome were open.
- Python 3.12.13; mediapipe 1.2.2; onnxruntime 1.31.1 (CPUExecutionProvider); opencv-contrib-python 5.0.0.93; numpy 2.5.4; psutil 7.2.2.
- Browser: Microsoft Edge 156.0.4314.58 (installed; driven by playwright-core 1.65.0, headed, no traces/screenshots), `@mediapipe/tasks-vision` 1.2.2 self-hosted (no CDN), classic Web Worker, `crossOriginIsolated: true`. `--force_high_performance_gpu` selects the RTX 3050 (ANGLE D3D11); without it Edge used the AMD iGPU. Anti-throttling flags on.
- **GPU use** per run: column "GPU" below. MediaPipe Python GPU delegate: not available on Windows (`NotImplementedError: ValidatedGraphConfig Initialization failed. ImageCloneCalculator: GPU processing is disabled in build flags`), so every Python run is CPU.

## Fixtures (no real people's data captured by the project)
Two US Government works, public domain (NASA / Robert Markowitz, via Wikimedia Commons), SHA-256 in [fixture-sha256.txt](fixture-sha256.txt): `nasa_meir_full_length.jpg` (main) and `nasa_chari_full_length.jpg`. The photo is moved by a known synthetic similarity transform on a 1280×720 canvas at a 30 fps timestamp clock. Images are not copied here. Models: SHA-256 in [model-sha256.txt](model-sha256.txt), all re-verified with `sha256sum -c` (16 × OK) on 2026-11-09.

## Commands and exit codes
| Command | Exit | Output |
|---|---|---|
| `spikes/b-1-perception/.venv/Scripts/python.exe spikes/b-1-perception/py/camera_smoke.py` (under lock) | 0 | [camera-smoke.json](camera-smoke.json): camera opens, MSMF, 1280×720, 60/60 frames, 24.7 fps read rate incl. start-up. No image data kept |
| `bash spikes/b-1-perception/run_fixture_benchmarks.sh` | 0 | [fixture-benchmarks.log](fixture-benchmarks.log): 13 sub-commands, 12 × `exit=0`, 1 × `exit=3` (the expected GPU-delegate INIT_FAILED record) |
| … inside it: `pytest -q test_spike.py` | 0 | 17 passed, 1 skipped (MediaPipe GPU delegate unavailable on Windows) |
| … `py/summarize.py` | 0 | [summary.json](summary.json) (overturn rule + endpoint list) |

## Results (run 4; latency = per-frame processing in the producing process, ms)
Workload "full stack" = Pose Landmarker full + Hand Landmarker (2 hands) + selfie segmenter (mask read back to CPU), VIDEO mode, one frame in flight.

| Run | Baseline CPU % | GPU | p50 | p95 | Throughput fps | CPU % of one core | Peak RAM MB | rAF fps (proxy) | Fixture jitter px (median joint) | Fixture lag |
|---|---|---|---|---|---|---|---|---|---|---|
| Python MP pose full r1 / r2 | 19.3 / 58.0 ⚑ | no | 19.8 / 20.9 | 38.1 / 31.2 | 22.6 / 22.2 | 148 / 150 | 222 / 223 | n/a | 2.10 / 2.11 | 0 |
| **Python MP full stack r1 / r2** | 23.0 / 7.2 | no | 61.7 / 50.3 | **95.4 / 68.4** | 10.7 / 13.2 | 130 / 131 | **275 / 281** | n/a | 2.11 / 2.12 | 0 |
| Python MP full stack 120 s (network run) | 8.3 | no | 50.2 | 67.3 | 13.7 | 131 | 290 | n/a | 2.12 | 0 |
| Browser CPU (WASM) pose full r1 / r2 | 20.4 / 17.9 | no | 46.4 / 48.3 | 67.9 / 68.2 | 19.7 / 19.2 | 121 / 117 | 741 / 735 | 51.8 / 49.4 | 2.12 / 2.12 | 0 |
| Browser CPU (WASM) full stack r1 / r2 | 12.2 / 10.6 | no | 119.5 / 126.5 | 152.9 / 157.0 | 7.9 / 7.6 | 91 / 106 | 857 / 859 | 1 ✱ / 60 | 2.11 / 2.12 | 0 |
| Browser GPU pose full r1 / r2 | 9.6 / 8.4 | RTX 3050 | 10.8 / 10.9 | 14.6 / 14.0 | 85.9 / 86.4 | 136 / 140 | 762 / 741 | 60 / 60 | 2.11 / 2.11 | 0 |
| **Browser GPU full stack r1 / r2** | 19.5 / 13.5 | RTX 3050 | 32.3 / 32.1 | **42.9 / 39.5** | 28.2 / 29.4 | 140 / 143 | **936 / 956** | 59.3 / 60 | 2.10 / 2.10 | 0 |
| Browser GPU full stack, default GPU | 29.3 | AMD iGPU | 74.5 | 96.7 | 12.7 | 73 | 922 | 59.9 | 2.07 | 0 |
| Alternative RTMO-t (ONNX Runtime CPU) r1 / r2, body only | 33.5 ⚑ / 9.5 | no | 40.7 / 36.7 | 58.9 / 47.8 | 14.1 / 15.5 | 596 / 606 | 205 / 205 | n/a | 1.91 / 1.90 | 0 |

⚑ baseline above 30 % (flagged). ✱ rAF ran at a steady 1.0 s interval while the page stayed `visible`: the compositor was not presenting (unattended laptop: display sleep or minimised window). The render proxy is only meaningful on the attended run.

Stage breakdown, full stack r2 (p50 / p95 ms). Python CPU: pose 18.3 / 25.3, hands 22.5 / 30.7, segmentation 7.7 / 10.9, BGR→RGB 1.6 / 2.5. Browser GPU: pose 11.2 / 14.2, hands 14.1 / 17.6, segmentation 6.8 / 9.5; `createImageBitmap` 0.12 / 0.22; worker messaging 0.24 / 3.6. Browser CPU: pose 47.8 / 62.4, hands 61.5 / 80.4, segmentation 16.9 / 21.2.

Other aggregates:
- **Peak RAM with models loaded**: Python process peak working set 275–290 MB (full stack). Browser, all processes of the spike profile, max sampled working set 936–956 MB with the GPU full stack (renderer incl. worker 411 MB, GPU process 221 MB, browser 151 MB, utility 101 MB); private bytes 852 MB. The browser figure includes the browser itself, not only perception. Dedicated GPU memory (nvidia-smi, whole GPU) max 184 MB during the GPU full stack; GPU utilisation mean 35 %.
- **Model init**: Python 7.6 s for the full stack (r2); browser worker 1.0 s (GPU) / 1.7 s (CPU) after page load.
- **Fixture quality** (synthetic motion; not accuracy on real people): no dropouts (0 no-person frames, 0 % low-confidence core joints) on either fixture in any path; hands 2/2 on every frame (main fixture); fixture jitter about 2.1 px median joint for MediaPipe in both paths, at 0 frames lag; RTMO-t 1.9 px but frame-to-frame acceleration jitter 2.6 px vs 0.65–0.80 px for MediaPipe (RTMO has no temporal filter).

## ADR-0001 overturn rule (from summary.json)
Same workload (full stack), the **worse** p95 of the two repeats per configuration, then the faster configuration of each path:
- Python fastest: MP CPU full stack, p95 **95.4 ms** (r1; r2 68.4 ms). Browser fastest: tasks-vision GPU delegate on the RTX 3050, p95 **42.9 ms** (r1; r2 39.5 ms).
- Transfer p95 is **not measured** (B-6 owns it). The overview § 4 budget (lines 2 + 3 = 7 ms) stands in: threshold = (95.4 + 7) × 1.10 = **112.6 ms**. 42.9 ≤ 112.6, so the latency condition is **met**. The browser p95 is below the Python p95 even with zero transfer cost (the break-even transfer would be −56 ms). Using the better Python repeat (68.4 ms) instead gives a threshold of 82.9 ms; the verdict is unchanged.
- Render condition: main-thread rAF proxy 59.3–60 fps while the GPU full stack ran in the worker, so **met on the proxy**. It is a 2D-canvas draw, not the Three.js renderer (B-4), and it is not yet confirmed with the display on and a person in view (attended run 2).
- **Result: overturn to browser (perception in a Web Worker, tasks-vision GPU delegate)**, provisional on the attended run.

Against the target "≤ 50 ms p95": browser GPU full stack **MET on fixtures** (39.5–42.9 ms). Python CPU full stack **NOT MET** (67.3–95.4 ms, on battery). Browser CPU (WASM) full stack **NOT MET** (153–157 ms). Pose alone: Python CPU 31–38 ms MET, browser GPU 14–15 ms MET, browser CPU (WASM) 68 ms NOT MET.

## Network endpoints (G36), [summary.json](summary.json)
- **MediaPipe Python 1.2.2**: `libmediapipe.dll` contains a Clearcut logger (`ClearcutLoggingClient`, `PortableClearcutUploader`). Observed TCP 443 connections from the Python process to `172.217.112.4`, `172.217.116.4`, `172.217.117.4`, first seen 45–73 s after start. These IPs are Google front ends shared by `play.googleapis.com`, `firebaselogging-pa.googleapis.com` and `mediapipe.googleapis.com` (forward-resolution match; which host was used is not determinable this way). Method: the process's own sockets sampled every 0.25 s (short connections between samples can be missed). Payload size and content: **NOT TESTED** (TLS; no packet capture, by design).
- **`@mediapipe/tasks-vision` 1.2.2**: `POST https://odml.pa.googleapis.com/v1/log`, `Content-Type: application/x-protobuf`, with an `x-goog-api-key` header and `withCredentials: false` (bundle code). Observed 19 requests of 189–194 bytes across the three browser sessions (one per task at about 60 s intervals and at task close). Recorded by Playwright routing of every non-loopback request from the page and its workers (fixture runs: allowed; live runs: aborted and recorded). A 189–194 byte body cannot carry a frame or a mask. Whether it carries other media characteristics: NOT TESTED (body not decoded).
- No other non-loopback endpoint was seen from either path. Model and WASM files were served from `127.0.0.1` (24 such requests per session), never a CDN.

## Not tested
- **Live camera with a person (jitter, dropout, render rate with the display on): NOT TESTED — BLOCKED: awaiting attended run.** Commands: `bash spikes/b-1-perception/attended_run.sh 1`, `… 2`, `… 3` (see the spike README).
- Mains-power numbers: NOT TESTED (machine was on battery).
- Transfer cost (B-6), Three.js render cost with perception (B-4), ONNX Runtime GPU providers (DirectML/CUDA need their own licence rows): NOT TESTED.

## Mocked components
None. Fixture input is synthetic motion of licensed photos (source `fixture`), never reported as live perception.

## Attended live runs (2026-11-12, orchestrator with the human present, on mains power)
Real person on the live webcam, processed in memory only; only aggregate numbers saved (ADR-0008). Chrome and Edge windows closed by the human; Teams running in the background.

| Run | Command | Exit | Path | GPU | p50 ms | p95 ms | fps |
|---|---|---|---|---|---|---|---|
| 1 | `bash spikes/b-1-perception/attended_run.sh 1` | 0 | Python MediaPipe, pose full + hands + selfie mask | no (CPU) | 36.8 | **41.0** | 22.8 |
| 2 (as scripted) | `bash spikes/b-1-perception/attended_run.sh 2` | 0 (bench exit 3) | Browser Worker, `--force_high_performance_gpu` | n/a | FAILED: `NotReadableError: Could not start video source` (twice, also with Chrome fully closed) | | |
| 2 diagnostic | `node run-bench.mjs --label diag --source live --duration 5 --still 1 --configs GPU:full --channel msedge` | 0 | Browser Worker, pose full only, 5 s, no flag | default | 20.8 | 29.5 | 44.5 | 
| 2b | `node run-bench.mjs --label web-live --source live --duration 60 --configs "GPU:full+hands+seg"` (from `web/`; log `attended-run-2b.log`) | 0 | Browser Worker, full stack, no flag | **AMD iGPU** (`ANGLE (AMD, AMD Radeon(TM) Graphics ... D3D11)`) | 51.3 | **70.8** | 18.7 |
| 3 | `bash spikes/b-1-perception/attended_run.sh 3` | 0 | Python RTMO-t (ONNX Runtime CPU), body only | no | 38.1 | **47.3** | 22.1 |

Notes:
- The diagnostic JSON was deleted after reading (pose only, 5 s, not a result). An earlier attempt of run 2b hung because the orchestrator held `.bench-lock` while `run-bench.mjs` also waits for it (deadlock); it was stopped and produced no result.
- **Finding**: on this laptop, Edge started with `--force_high_performance_gpu` cannot open the webcam. Without the flag, Edge renders on the AMD iGPU, where the full browser stack misses the 50 ms p95 target (70.8 ms). The RTX 3050 browser result (42.9 ms p95 on fixtures) is therefore **not reachable with a live camera as configured**. NOT TESTED: setting Windows per-app graphics preference (Settings > Display > Graphics) for Edge to High performance instead of the flag.
- **Live Python MediaPipe on mains (41.0 ms p95) meets the 50 ms target**, unlike the battery-powered fixture runs (95.4 ms). Fixture and live inputs differ (resolution, content), so the two are not directly comparable.
- Jitter/dropout statistics are in the JSON files listed above.
