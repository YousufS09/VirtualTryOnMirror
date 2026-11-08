# 0001 — Runtime placement of pipeline stages (browser vs local Python)

- **Status**: Accepted (2026-11-08, human approval at the Phase A gate: "Approve all recommendations"; see [phase-a-gate.md](../phase-a-gate.md#decision-record-2026-11-08))
- **Date**: 2026-11-08
- **Owner**: Software Architect (task A-1)
- **Amendment 2026-11-08 (human decisions recorded in [phase-a-gate.md](../phase-a-gate.md#decision-record-2026-11-08); added by A-11; the text below is kept as history)**: (1) **The PoC machine is the dev laptop** (Ryzen 5 5600H, 8 GB RAM, RTX 3050 Laptop 4 GB) and PoC demos are **internal only** (team and consenting testers). "Interim machine" below means this PoC machine; a different mirror machine matters only for a future public deployment. (2) **The GPU may be used freely**: "CPU-only must work" and the "on CPU" qualifiers in the context and targets below are no longer requirements. CPU-only execution is optional, and every benchmark records whether it used the GPU. The B-1 head-to-head therefore compares the Python path (CPU or GPU execution) with `@mediapipe/tasks-vision` (WASM CPU or its GPU delegate) as measured on this machine, and its overturn rule is applied to the faster measured configuration of each. Risk noted by the human: a future GPU-less mirror would need re-benchmarking. (3) People's data is never stored ([ADR-0008](0008-no-storage-of-peoples-data.md)), so "never persisting them" under Consequences is absolute.
- **Approval**: Required, because this sets service boundaries. The human approves at the Phase A exit gate. Several stage placements are explicitly **provisional until a Phase B experiment** (see "Confirm / overturn").

## Context
One mirror machine runs a browser frontend plus local Python services, with a single RGB camera. Constraints: customer-derived data stays on the machine; CPU-only must work (the interim dev machine has an RTX 3050, the mirror may not); the machine is not finalised; the interim machine has **8 GB RAM** (7.3 GB visible) and a Ryzen 5 5600H (6C/12T). Relevant provisional targets ([poc-targets.md](../poc-targets.md)): glass-to-glass ≤ 150 ms p95, perception ≤ 50 ms p95 on CPU, overlay ≥ 15 Hz on CPU, render ≥ 30 FPS, fitting + physics ≤ 8 ms p95, session start ≤ 5 s.

Forces that apply to every stage:
- **The display needs the camera video in the browser** with the lowest possible latency. Whoever owns the camera device must get the frames to the display. Webcams on Windows are often single-client, so two processes opening the same camera is not a dependable design. This is an **assumption**, not tested here.
- **Frame transfer cost**: a 640×360 RGBA frame is 921,600 bytes (≈ 27.6 MB/s at 30 Hz). That is small for loopback bandwidth, but each transfer adds a GPU-readback in the browser, a copy, and a parse on the receiver. Landmarks are tiny (≈ 1–5 KB JSON); a 256×144 uint8 mask is 36,864 bytes.
- **Language gravity**: Open3D, SciPy and the measurement/reconstruction tooling the specialists need are Python. Three.js, the physics candidates (Rapier WASM, cannon-es, Ammo.js, custom PBD in TS) and the renderer are JavaScript.
- **Per-frame vs per-session work**: body *pose* changes every frame, but body *shape*, *scale* and *measurements* change slowly and can be estimated at low rate over many frames. Separating these is the main lever on latency (see the [overview](../overview.md#3-loops)).
- **Testability**: Python stages are easy to test headless with pytest on fixtures. Browser stages need Vitest (pure logic) plus a real browser (Playwright) for WebGL/WASM/camera.

## Options considered
Three whole-system options were compared for the per-frame ("hot") loop:

| Option | Pros | Cons | Licence | Measured evidence |
|---|---|---|---|---|
| **P: Python-centric hot loop.** Browser captures and displays; uploads a downscaled frame per perception cycle; Python runs perception and per-frame body posing; browser runs fitting, physics and rendering | Native CPU inference (MediaPipe/ONNX Runtime with native SIMD and threads) is likely faster than WASM. Perception and reconstruction share one process, with no landmark hop. Rendering never competes with perception on the browser main thread. Alternative models (ONNX) are easy to try. Headless pytest on fixtures | Raw frames cross a process boundary (an extra trust boundary and data store). Frame readback + upload cost per cycle. Mask must come back to the browser for occlusion. Two runtimes to operate | MediaPipe Apache-2.0 (prelim.) | none |
| **B: Browser-centric hot loop.** Perception (MediaPipe Tasks Vision WASM in a Worker) and per-frame posing in the browser; Python only for warm-loop shape/measurement and offline tools | No raw frames leave the browser process; zero hot-loop IPC; video, landmarks and render share one clock | WASM CPU inference is likely slower than native (unmeasured); contends with rendering for the same cores; MediaPipe WASM threading needs cross-origin isolation (to verify); fewer alternative models; per-frame body posing would be written in TS while the body engineer's tooling is Python (split ownership); harder headless tests | `@mediapipe/tasks-vision` Apache-2.0 (prelim.) | none |
| **H: Hybrid.** Perception in the browser, landmarks + mask sent to Python for posing, body sent back | Frames stay in the browser; reconstruction stays in Python | Two hot-loop hops (landmarks up, body down) and still pays WASM perception cost; most complex synchronisation | as above | none |

Other placements rejected outright:
- **Python owns the camera and streams video to the browser for display.** Every displayed frame would need encode, transfer, decode and texture upload. That adds latency and CPU cost to the backdrop and breaks `requestVideoFrameCallback` alignment.
- **Browser ↔ Python shared memory.** The browser sandbox does not expose OS shared memory to a page.
- **Cloud or remote inference.** Forbidden by the local-only rule.

## Decision
Adopt **Option P** as the baseline for Phase C, keep the perception interface placement-neutral, and let **B-1** decide perception placement on measured data.

| Stage | Placement | Loop | Confidence | Rationale | Confirm / overturn by |
|---|---|---|---|---|---|
| Camera capture | **Browser**: `getUserMedia` + `requestVideoFrameCallback`, assigns `frameId`/`timestampMs` | hot | High | The display needs it there; single camera owner; capture time and display share the browser clock | B-4 (capture settings, rVFC metadata), B-7 (video-only glass-to-glass) |
| Human perception | **Local Python service** (MediaPipe Python on CPU, ONNX Runtime alternative) behind a `PerceptionSource` interface; browser uploads a downscaled, unmirrored raw frame | hot | **Low–medium** | Native CPU inference is expected to be faster than WASM, keeps cores free for rendering, and sits next to reconstruction. Expected only; not measured | **B-1** benchmarks Python CPU vs `@mediapipe/tasks-vision` WASM-CPU in a Web Worker, on the same fixtures and machine. B-6 measures upload cost. **Overturn to browser** if WASM p95 ≤ Python p95 + measured transfer p95 (+10 %) **and** render stays ≥ 30 FPS with perception running in the worker |
| Body reconstruction | **Local Python service**, split into a per-frame *pose* update (hot, ≤ 8 ms budget) and a *shape/scale* estimate (warm, ≈ 1–5 Hz, aggregated) | hot + warm | Medium | Open3D/SciPy/NumPy are Python; the body engineer owns one codebase. Per-frame output is small (skeleton + colliders); the mesh goes by reference only when `mesh.version` changes | **B-2**: if per-frame posing on CPU fits ≤ 8 ms p95, confirmed. If perception moves to the browser (B-1), re-evaluate moving per-frame posing to TS (Option B) to avoid the extra hop |
| Physical measurement | **Local Python service**, warm loop only (never per frame) | warm | High | Heavy geometry (slicing, girths) and uncertainty propagation; latency-insensitive; Python tooling | B-2 (runtime per estimate, should be ≤ 1 s) |
| Product digitisation | **Offline Python CLI tool**, separate process, **never run during customer sessions** on the 8 GB machine; outputs catalogue JSON + GLBs to a local folder the service serves | offline | High | Batch, GPU-optional, memory-heavy (TripoSR); not customer data | B-3 (per-category quality, CPU runtime and peak RAM) |
| Camera calibration | **Offline Python CLI tool** (OpenCV checkerboard/ChArUco), writes a `CameraCalibration` file; the service serves it | offline | High | Done once per camera, resolution and mount; OpenCV is Python | B-4 (reprojection error; whether nominal-FOV fallback is acceptable) |
| Product fitting | **Browser** (TypeScript): size selection (pure function of `Measurements` + size chart), jewellery attachment, skinning/binding, interpenetration correction | hot (+ size selection on measurement change) | Medium | It must run at render rate, next to Three.js `SkinnedMesh` and bone matrices. Per-frame deformed vertices would otherwise cross IPC (≈ 300 KB/frame for a 25k-vertex garment). Bodies arrive as skeleton + colliders | **B-5**: if fitting needs heavy geometry (e.g. SDF of the body mesh) that is too slow in TS/WASM within 8 ms, move binding pre-computation to Python (warm loop) and keep per-frame skinning in the browser |
| Physics simulation | **Browser** (TS/WASM: custom PBD/XPBD, Rapier, cannon-es or Ammo.js per B-5), in a dedicated Web Worker if its cost threatens 30 FPS | hot | Medium | Steps at display rate with interpolated body pose; avoids per-frame vertex IPC | **B-5** (frame cost per tier on CPU, stability under noisy input) |
| Rendering | **Browser**, Three.js only (no fitting or physics in Three.js) | display rate | Fixed | Given | B-4 |

**Process boundaries that follow from this.** Details are in the [overview](../overview.md#6-process-boundaries).
1. Browser (kiosk Chromium-family browser; choice open, see ADR-0003): UI shell, capture, upload, fitting, physics, rendering.
2. `mirror-service` (one Python process): HTTP/WS server, session manager, perception, body reconstruction, measurement, session resource store, catalogue/static serving.
3. Offline tools (Python CLIs, not running during sessions): `digitise`, `calibrate`.

Inside `mirror-service`, perception and reconstruction run in a worker thread pipeline (the inference libraries are expected to release the GIL in native code; this is an **assumption** to measure in B-1/B-6). If GIL contention is measured, perception moves to a child process fed through `multiprocessing.shared_memory`. That change is internal and doesn't affect the browser contract.

## Consequences
- **Easier**: The heavy CPU stages are testable headless with pytest. Swapping perception models is one Python interface. Per-frame network payloads are small after the frame upload. The renderer receives everything in one coordinate frame and one clock domain.
- **Harder / given up**:
  - raw frames do cross a process boundary (loopback). This adds a trust boundary and a data store (the service's frame queue) for A-3/A-4. It is mitigated by holding at most `maxInFlight` frames in memory, never persisting them, latest-wins dropping, and same-origin + token checks (ADR-0002).
  - each perception cycle pays a browser readback + upload (budgeted at 7 ms; unmeasured).
  - two languages and two test stacks.
  - the occlusion mask makes a round trip.
- **Reversibility**: the frontend talks to perception only through the stream contract (`frame` up, `perception_frame` down). A browser `PerceptionSource` can emit the same `PerceptionFrame` in-process. Moving perception to the browser after B-1 is therefore a contained change: frontend module + service config, with no contract change. This is the main reason the decision is acceptable at low confidence.
- **Contracts**: FitState becomes browser-internal (still schema-governed). The DeletionReceipt no longer claims `fit_state`. BodyModel carries per-frame skeleton/colliders with a versioned by-reference mesh. A calibration contract was added (see [contracts/README.md](../../../contracts/README.md) changelog and ADR-0004).
- **Follow-ups**: B-1 must include the head-to-head comparison above; new tasks B-6 (transport cost), B-7 (video-only glass-to-glass baseline) and B-8 (memory footprint) are on the task board.

## Evidence
None yet. This decision is based on reasoning, not measurement. Confirmation comes from the Phase B evidence folders for B-1, B-2, B-4, B-5, B-6, B-7 and B-8.
