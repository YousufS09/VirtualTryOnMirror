# 0009 — Perception stack and placement (MediaPipe Tasks in a browser Web Worker, GPU delegate)

- **Status**: Accepted 2026-11-12 (human approval at the Phase B gate; as amended by the 2026-11-12 addendum: perception stays in the local Python service, MediaPipe Python CPU)
- **Date**: 2026-11-12
- **Owner**: Human Perception Engineer (task B-1)
- **Approval**: Required. It overturns the perception placement of [ADR-0001](0001-runtime-placement.md) (a service boundary) and adopts MediaPipe, whose terms row is **Restricted** (G36). Final confirmation waits for the attended live-camera runs.

## Context
ADR-0001 placed perception in the local Python service at low–medium confidence and left the choice to B-1. Its rule: overturn to the browser if WASM p95 ≤ Python p95 + transfer p95 (+10 %) and render stays ≥ 30 FPS, compared on the faster measured configuration of each path (amendment 2026-11-08: GPU allowed on the PoC laptop). Targets ([poc-targets.md](../poc-targets.md)): perception ≤ 50 ms p95 (CPU or GPU, record which), overlay ≥ 15 Hz, render ≥ 30 FPS. People's data is never stored ([ADR-0008](0008-no-storage-of-peoples-data.md)). G36 accepts MediaPipe's anonymous usage metrics, but B-1 must record the endpoints.

The workload measured is the one the mirror needs per frame: pose (BlazePose GHUM full, 33 landmarks), hands (2 × 21 landmarks) and a person mask (selfie segmenter). Lean Phase B scope (human decision 2026-11-12): only what decides placement and whether MediaPipe is good enough.

## Options considered
All numbers: [evidence/2026-11-09-b1-perception](../../../evidence/2026-11-09-b1-perception/README.md), run 4 (2026-11-12, alone on the machine, `.bench-lock` held, 2 repeats, laptop **on battery**), fixture input, worse repeat quoted.

| Option | Pros | Cons | Licence | Measured evidence (full stack p95 / throughput) |
|---|---|---|---|---|
| **A. MediaPipe Python 1.2.2 in `mirror-service`, CPU** (ADR-0001 baseline) | Next to body reconstruction; headless pytest; 275–290 MB peak working set; pose alone 31–38 ms p95 | **No GPU delegate on Windows** (`GPU processing is disabled in build flags`); full stack **95.4 ms** p95 (68.4 ms other repeat): misses 50 ms; 10.7–13.7 fps: misses 15 Hz; raw frames must cross to the service (readback + upload, B-6); Clearcut telemetry to Google front ends | Apache-2.0 code and model cards; MediaPipe ToS (Restricted, G36) | 95.4 ms / 10.7 fps |
| **B. `@mediapipe/tasks-vision` 1.2.2 in a Web Worker, GPU delegate (RTX 3050)** | Full stack **42.9 ms** p95 (39.5 ms other repeat), 28–29 fps; pose alone 14 ms; main-thread rAF proxy stays 59–60 fps; frames never leave the browser process (no upload, no service frame queue); same landmarks and fixture jitter (2.1 px, 0 lag) as Python | Needs `--force_high_performance_gpu` (default iGPU: 96.7 ms); browser working set 936–956 MB (includes the browser); shares the 4 GB GPU with WebGL rendering (184 MB measured); landmarks must go to Python for body posing (one small hop); posts metrics to `odml.pa.googleapis.com` unless blocked by CSP | Same as A | 42.9 ms / 28.2 fps |
| C. `@mediapipe/tasks-vision` in a Worker, CPU (WASM) delegate | No GPU dependency | Full stack **157 ms** p95, 7.6 fps: far outside the targets | Same as A | 157.0 ms / 7.6 fps |
| D. RTMO-t (mmpose, body7, 416 px) via ONNX Runtime CPU (permissive alternative) | Apache-2.0 code; no vendor telemetry beyond ORT's (disabled at start-up) | Body only (COCO-17: no hands, no mask, no foot/hand keypoints); 47.8–58.9 ms p95 for the body alone; uses ~6 cores (596–606 % of one core); frame-to-frame jitter 2.6 px vs 0.7 px for MediaPipe (no temporal filter); training data (body7) includes datasets whose terms are not stated (AI Challenger, PoseTrack18) | Apache-2.0 (mmpose LICENSE); weight data provenance **unclear** | 58.9 ms / 14.1 fps (body only) |

ADR-0001 rule with these numbers: threshold = (95.4 + 7 ms transfer **budget**, not measured) × 1.10 = 112.6 ms; browser 42.9 ms ≤ 112.6 ms, and the rAF proxy is ≥ 30 fps, so **the rule says overturn to the browser**. The result holds with zero transfer cost and with the better Python repeat (threshold 82.9 ms). Battery mode slows both paths. A mains-power rerun could narrow the gap. Even so, the browser full stack (42.9 ms p95) is faster than the sum of Python's pose and hands stage p95s alone (25.3 + 30.7 ms, r2).

## Decision (proposed)
1. **Perception runs in the browser**: `@mediapipe/tasks-vision` in a dedicated Web Worker, **GPU delegate**, with the high-performance GPU selected (kiosk launch flag `--force_high_performance_gpu` or the Windows per-app graphics preference). WASM, `.task` and `.tflite` files are self-hosted with hashes; no CDN.
2. **Stack**: Pose Landmarker **full** (lite and heavy are optional settings), Hand Landmarker (2 hands), Image Segmenter with `selfie_segmenter` (the person mask). Face Landmarker stays blocked (PRIV-05). VIDEO running mode with capture timestamps from one clock (B-1 found that mixed clocks break MediaPipe's built-in smoothing).
3. **MediaPipe is good enough for the PoC on fixtures**: 0 dropouts, both hands found on every frame, about 2.1 px median-joint jitter on a 640 px-tall figure with no measurable smoothing lag. **Confirmation on a real person is pending** (attended runs; this ADR stays Proposed until then).
4. **Fallbacks**: the CPU WASM delegate is not a usable fallback (157 ms). If a GPU-less mirror is ever needed, re-run B-1 there; the Python CPU path (full stack 50–62 ms p50, 68–95 ms p95 on battery) is the better CPU fallback. RTMO is not adopted (body only, more jitter, data provenance unclear).
5. **Telemetry**: the page CSP `connect-src 'self'` (PRIV-25) blocks `odml.pa.googleapis.com`. G36 accepts the metrics, but blocking costs nothing and matches G11 (network off in sessions). The Python wheel stays out of the hot loop.

## Consequences
- **ADR-0001 amendment needed** (perception row): placement becomes Browser. Per ADR-0001 "Reversibility", there is no contract change: a browser `PerceptionSource` emits the same `PerceptionFrame` in-process. The `frame` upload in the hot loop goes away. B-6 then measures the **landmarks + mask** hop to the service (≈ 1–5 KB JSON + 37 KB mask), not a frame upload.
- **Body posing (B-2)**: ADR-0001 says to re-evaluate per-frame posing in TypeScript once perception moves. Owner: Body Reconstruction engineer and Software Architect.
- **Privacy gain**: raw frames never cross a process boundary, so the service's frame queue (a data store in the threat model) no longer exists. Threat model and privacy owners should update DS/flow entries.
- **GPU sharing**: perception (about 35 % GPU utilisation, 184 MB) and Three.js share the RTX 3050. B-4 must measure render FPS with this worker running. The render condition here is only a 2D-canvas proxy.
- **Contract notes (proposals, no change made)**: (a) `PerceptionFrame.timings` keys `pose`, `hands`, `segmentation`, `total` as measured here; (b) MediaPipe handedness assumes a mirrored image, so on the unmirrored capture frame the producer must swap labels to anatomical sides; (c) the GPU segmenter mask is read back to CPU (`getAsFloat32Array`, included in the timings); a later optimisation could keep it as a WebGL texture if the renderer shares the context.
- **Register**: MediaPipe rows updated with versions, model hashes and observed network behaviour; RTMO rows added as Spike (not adopted).

## Evidence
[evidence/2026-11-09-b1-perception/](../../../evidence/2026-11-09-b1-perception/README.md), spike [spikes/b-1-perception/](../../../spikes/b-1-perception/README.md). Live-camera confirmation: NOT TESTED — BLOCKED: awaiting the attended runs (`bash spikes/b-1-perception/attended_run.sh 1|2|3`).

## Addendum 2026-11-12: attended live runs change the recommendation
Live-camera results ([evidence](../../../evidence/2026-11-09-b1-perception/README.md#attended-live-runs-2026-11-12-orchestrator-with-the-human-present-on-mains-power)): Python MediaPipe CPU full stack **41.0 ms p95** (meets the 50 ms target); browser Worker full stack **70.8 ms p95** on the AMD iGPU (misses it). The browser could not open the webcam when forced onto the RTX 3050 with `--force_high_performance_gpu`.

Consequence: the "move perception to the browser" recommendation above depends on the browser using the RTX 3050 **with** a live camera, which is not shown. Until it is (for example via the Windows per-app graphics preference for Edge, NOT TESTED), **keep perception in the local Python service as ADR-0001 says**. The ADR-0001 overturn rule is not met on live data. This ADR stays Proposed; the human decides at the Phase B gate.
