# Architecture Overview — Virtual Try-On Mirror PoC

- **Status**: Proposed (Phase A, task A-1). Awaiting human approval at the Phase A exit gate.
- **Date**: 2026-11-08 · **Owner**: Software Architect
- **Decisions**: [ADR-0001 runtime placement](decisions/0001-runtime-placement.md) · [ADR-0002 local transport](decisions/0002-local-transport.md) · [ADR-0003 stack baseline](decisions/0003-stack-baseline.md) · [ADR-0004 contract conventions](decisions/0004-contract-conventions-v0-2.md) · [ADR-0005 security baseline](decisions/0005-security-baseline.md) · [ADR-0006 contract changes v0.3](decisions/0006-contract-changes-v0-3.md) · [ADR-0007 session lifecycle and stream v0.4](decisions/0007-session-lifecycle-and-stream-v0-4.md) · [ADR-0008 no storage of people's data](decisions/0008-no-storage-of-peoples-data.md)
- **Contracts**: [contracts/README.md](../../contracts/README.md) (v0.5 set, ADR-0008: session-api 0.5.0, stream-envelope 0.4.0, session-common 0.2.0; product-asset 0.3.0; others unchanged)
- **Security and privacy**: [threat model](threat-model.md) (A-3) · [privacy requirements](privacy/privacy-requirements.md), [data inventory](privacy/data-inventory.md), [ground-truth consent protocol](privacy/ground-truth-consent-protocol.md) (A-4). § 11 summarises how they attach to this architecture.

> **Amendments (human decisions, 2026-11-08; A-11/A-12).** (1) **People's data is never stored** ([ADR-0008](decisions/0008-no-storage-of-peoples-data.md)): frames, landmarks, masks, meshes, measurements and fit state are temporary and session-only, never written to disk, logs, evidence, browser storage or any study store, never reused. Debug capture, its store DS9 and the study store DS13 are removed. (2) **The PoC machine is the dev laptop** (Ryzen 5 5600H, 8 GB RAM, RTX 3050 Laptop 4 GB); PoC demos are **internal only** (team and consenting testers), never the public. Items needed only for sessions with the public are labelled *future public deployment*. (3) **The GPU may be used freely**; CPU-only execution is optional, not required. Every benchmark records whether it used the GPU. Risk: a future GPU-less mirror would need re-benchmarking.

> **Honesty note.** Nothing in this document has been measured. Latency and memory figures are **budgets** (allocations that Phase B experiments must confirm or overturn), not measurements. The targets in [poc-targets.md](poc-targets.md) are provisional hypotheses. Assumptions are labelled **(A)**.

## 1. System context

```mermaid
flowchart LR
    customer([Customer in front of the mirror])
    operator([Store operator / developer])
    subgraph machine["Mirror machine (PoC: the dev laptop; GPU may be used)"]
        system["Virtual Try-On Mirror<br/>browser frontend + local Python mirror-service"]
    end
    camera[[USB / built-in RGB camera]]
    display[[Portrait display]]
    catalogue[(Product source images<br/>+ size charts, rights-cleared)]
    camera -- frames --> system
    system -- mirrored video + overlays --> display
    customer -. is seen by .-> camera
    customer -. watches / touches .-> display
    operator -- calibrates, digitises products, starts kiosk --> system
    catalogue -- offline import --> system
    internet((Internet)):::forbidden
    system -. "NO customer-derived data, ever" .- internet
    classDef forbidden stroke-dasharray: 5 5
```

The system has no runtime dependency on the network. Customer-derived data (frames, landmarks, masks, meshes, measurements, fit state) is produced, used and deleted on this one machine.

## 2. Containers and processes

```mermaid
flowchart TB
    cam[[Camera device]]
    subgraph browser["Process group 1: Kiosk browser (Chromium-family), origin http://127.0.0.1:8765"]
        direction TB
        main["Main thread<br/>UI shell · Capture (getUserMedia + rVFC) · frameId/timestamp<br/>Frame grab + downscale · Stream client<br/>Fitting (size select, attach, skin) · Three.js render + mirror composite"]
        physw["Physics worker (optional, per B-5)<br/>PBD/XPBD or WASM engine"]
        perfw["(Alternative per B-1) Perception worker<br/>MediaPipe Tasks Vision WASM"]
        main <--> physw
        main -.-> perfw
    end
    subgraph svc["Process 2: mirror-service (Python 3.11, one process, 127.0.0.1 only)"]
        direction TB
        api["HTTP control plane (Session API)<br/>+ WebSocket data plane (stream envelope)"]
        sess["Session manager<br/>single active session · timeouts · purge"]
        perc["Perception stage<br/>(PerceptionSource: live | fixture | mock)"]
        body["Body reconstruction<br/>hot: per-frame pose · warm: shape/scale"]
        meas["Measurement (warm loop)"]
        res[("Session resource store<br/>RAM only")]
        static["Static: frontend build · /assets GLBs · /calibration"]
        api --> sess
        api --> perc --> body --> meas
        body --> res
        sess --> res
    end
    subgraph offline["Process 3 (offline, never during sessions): Python CLI tools"]
        dig["digitise: product images → GLB + ProductAsset"]
        cal["calibrate: checkerboard → CameraCalibration"]
    end
    files[("Local files<br/>catalogue/*.json · assets/*.glb · calibration/*.json")]
    cam --> main
    main <-- "loopback WS: frame ↑ · perception_frame/body_model ↓" --> api
    main <-- "loopback HTTP: sessions, selection, measurements, resources, products" --> api
    dig --> files
    cal --> files
    files --> static
```

| # | Process | Responsibilities | Language | Owner agents |
|---|---|---|---|---|
| 1 | Kiosk browser | Camera capture, display, UI, upload to perception, fitting, physics, Three.js rendering, mirroring | TypeScript | Frontend Developer, XR Immersive, Fitting & Physics |
| 2 | `mirror-service` | Session API + stream, session lifecycle and purge, perception, body reconstruction, measurement, resource store, static/catalogue/calibration serving | Python | Backend Architect, Human Perception, Body Reconstruction & Measurement |
| 3 | Offline tools | Product digitisation pipeline; camera calibration | Python (+ Blender CLI etc. per B-3) | Product Digitisation, XR Immersive (calibration) |

**Concurrency inside `mirror-service`** ([ADR-0007](decisions/0007-session-lifecycle-and-stream-v0-4.md) decision 9, amending "one process" above): the asyncio event loop does I/O, framing, header checks and timers only; the hot loop (perception plus per-frame body pose) runs in **one worker thread**; the warm loop (shape/scale, measurement) runs in a **separate child process** (spawn) that receives landmarks only over a pipe. The purge reaches both (§ 8), and the deletion receipt's `mirror-service` scope means this process tree. Reason: Python-level code in a second thread delayed the worker-to-loop handoff by 15.6 ms p50 / 50.7 ms p95 in the A-8 stress measurement.

## 3. Loops

The design separates work by how often it must run. This separation is the main latency lever.

| Loop | Rate | Stages | Path |
|---|---|---|---|
| **Display loop** | Display refresh (60 Hz on the dev panel), ≥ 30 FPS target | Backdrop video, physics sub-steps, render | Browser only |
| **Hot loop** (per processed frame) | Self-paced by the service (CPU or GPU), ≥ 15 Hz target | Capture → upload → perception → per-frame body pose → down → fitting → render | Browser ↔ service |
| **Warm loop** | ≈ 1–5 Hz, or on demand | Body shape/scale estimation (aggregated over frames), measurements, size selection when measurements change | Service, with results to the browser |
| **Offline** | Per product / per camera install | Digitisation, calibration | CLI tools; outputs are files |

## 4. Per-frame data flow and latency budget

```mermaid
sequenceDiagram
    autonumber
    participant Cam as Camera
    participant B as Browser main thread
    participant S as mirror-service
    participant P as Perception
    participant R as Body (pose)
    Cam->>B: video frame (rVFC) → frameId=N, timestampMs=t
    B->>B: downscale + readback (unmirrored RGBA)
    B->>S: WS binary "frame" {frameId N, t, blob msg:px}  [only if in-flight < maxInFlight]
    S->>P: newest frame (older waiting frame → frame_dropped)
    P-->>S: PerceptionFrame N (+ mask blob)
    S-->>B: WS "perception_frame" N (mask msg:mask)
    S->>R: PerceptionFrame N
    R-->>S: BodyModel N (skeleton, colliders, mesh res: ref + version)
    S-->>B: WS "body_model" N
    B->>B: fitting + physics → FitState N (in-process)
    B->>B: render overlays + mirror composite (next vsync)
    Note over B: glass-to-glass N = photon at display − photon at sensor
```

**Latency budget** for the provisional **150 ms p95 glass-to-glass** target (movement → overlay). Each line is an allocation for the p95 contribution of that step. Summing p95s is a conservative upper bound (real p95 of the sum is usually lower), which is deliberate while nothing is measured.

| # | Step | Where | Budget (ms) | Basis / risk | Verified by |
|---|---|---|---|---|---|
| 1 | Sensor exposure + readout, USB, driver, browser delivery of the frame to JS | camera → browser | **35** | (A) Laptop/USB webcams often have tens of ms of internal latency; **highest-risk line** | B-7 (video-only glass-to-glass baseline) |
| 2 | Downscale + GPU→CPU readback of the upload copy | browser | **4** | (A) Depends on readback API and upload size | B-6 |
| 3 | WS send + receive + `np.frombuffer` | loopback | **3** | (A) ~0.9 MB per frame at 640×360 RGBA | B-6 |
| 4 | Wait in service (one processing + one waiting slot) | service | **5** | ≈ 0 when serialised (`maxInFlight` 1); up to one camera interval (33 ms at 30 fps) when pipelined (`maxInFlight` 2). See the budget note below (ADR-0007 decision 5) | B-6 |
| 5 | Perception (pose + hands + segmentation + temporal filter), CPU or GPU | service | **50** | Matches the provisional perception target. The filter's *effective lag* counts here | B-1 |
| 6 | Per-frame body pose update (hot part of reconstruction) | service | **8** | Skeleton + colliders only; shape is warm-loop | B-2 |
| 7 | Serialise + send `perception_frame` and `body_model` + parse | loopback → browser | **3** | Small JSON + ~37 KB mask | B-6 |
| 8 | Fitting + physics | browser | **8** | Matches the provisional fitting + physics target | B-5 |
| 9 | Render (scene + occlusion + composite), CPU+GPU | browser | **10** | (A) Originally an integrated GPU; the PoC machine has an RTX 3050 Laptop GPU (decision 3), shared with any GPU perception | B-4 |
| 10 | Wait for vsync + compositor + panel response | browser → display | **24** | ≤ 16.7 ms vsync wait at 60 Hz + (A) ≈ 7 ms compositor/panel | B-7 |
| | **Total** | | **150** | | end-to-end LED/high-speed capture (Phase D/E) |

Implications:
- **GPU** (human decision 2026-11-08): steps 5, 6 and 9, the warm loop and the offline tools may use the GPU; CPU-only execution is optional. The budget lines are unchanged. Every Phase B benchmark records whether the GPU was used (and which execution provider), and GPU perception plus WebGL rendering share one 4 GB GPU, which B-1/B-4 must measure together. A future GPU-less mirror would need these benchmarks repeated.
- **Perception rate**: with step 5 at ~50 ms, the hot loop runs at ~20 Hz, above the 15 Hz overlay target. At p95 the margin is small, so the degradation ladder (§ 9) drops hands, then segmentation, before missing 15 Hz. *This holds only when frames are pipelined; see the next note.*
- **Budget note on `maxInFlight`** ([ADR-0007](decisions/0007-session-lifecycle-and-stream-v0-4.md) decision 5, from the A-8 review; a **simulation** with the step times above, not a measurement). With `maxInFlight` 1 the hot loop is serialised: rate ≈ 1 / (perception + round trip + readback + wait for the next camera frame) ≈ **14.3 Hz**, below the 15 Hz target, with capture → result p95 ≈ 68 ms. With `maxInFlight` 2 it reaches ≈ **20 Hz**, but the second frame waits a whole perception cycle in the service, so line 4 becomes up to one camera interval and capture → result p95 ≈ 103 ms, about 38 ms over what lines 2–5 and 7 allow. Line 4 at 5 ms and "~20 Hz" therefore cannot both hold. Sending every frame with newest-wins also gives ≈ 20 Hz (p95 ≈ 94 ms) but costs ≈ 12 % of the main thread for readback. **B-6 measures all three policies** and the choice follows the 15 Hz target; until then `maxInFlight` stays **1** (gate item G35). The schema allows 1–2.
- **Warm loop is off the critical path**: shape estimation and measurement (~1 s acceptable) must never block the hot loop. They run in their own child process (§ 2, ADR-0007 decision 9) and publish new `mesh.version` / `measurements_updated` when ready.
- **Display policy** (B-4): in *low-latency* mode the backdrop shows camera latency only (steps 1, 9, 10 ≈ 70 ms), and the overlay lags the video by roughly steps 2–8. In *synchronised* mode the backdrop is delayed to match the overlay frame, using a ring buffer of ≤ 6 frames (≈ 22 MB at 720p RGBA). The budget above applies to the overlay in both modes.
- **If step 1 measures far above 35 ms**, the 150 ms target is likely unreachable with this camera. That is a finding to report (poc-targets.md rule), not something to hide by shrinking other lines.

<a id="5-memory-budget-interim-machine-8-gb-73-gb-visible"></a>

## 5. Memory budget (PoC machine = dev laptop, 8 GB, 7.3 GB visible; plus 4 GB dedicated GPU memory)

| Consumer | Budget | Notes / assumptions |
|---|---|---|
| Windows 11 + drivers + background services | **2.8 GB** | (A) Typical idle usage; a kiosk image with fewer services would free more. Measure on the target |
| Kiosk browser (all processes: browser, GPU, renderer, workers) | **1.3 GB** | (A) JS heap + Three.js scene + GLB/textures within the asset budgets + video buffers (+ ≤ 22 MB ring buffer) + WASM physics |
| `mirror-service` | **1.4 GB** | (A) Interpreter + web stack ~0.1 GB; NumPy/OpenCV ~0.15 GB; perception runtime + models ~0.3–0.5 GB; reconstruction (+ Open3D, lazily imported only if the warm loop needs it) ~0.3–0.5 GB; warm-loop child process interpreter + NumPy ~0.1–0.2 GB (ADR-0007, to measure in B-8); session data (≤ 2 frames, masks, mesh resources) < 0.05 GB |
| **Headroom** | **1.8 GB** (~25 %) | Avoid paging. A paged-out heap can put customer-derived data in the page file (see § 11) |
| **Total** | **7.3 GB** | |

Rules:
- Offline tools (especially TripoSR, per B-3) **never run while a session can start**. They run with the service stopped and the browser closed, so roughly 4.5 GB is available to them.
- One active session at a time (enforced by `POST /sessions` → 409), so session memory does not multiply.
- Models load at service start (warm-up), not at session start. This keeps the ≤ 5 s session-start target and avoids a mid-session memory spike.
- If a stage uses the GPU (decision 3), its runtime context (CUDA or DirectML, plus provider libraries) costs host RAM as well as GPU memory **(A)**; it counts in the `mirror-service` line, and B-8 measures it together with dedicated GPU memory, which the browser's WebGL also uses.
- B-8 measures the real peak working set of each process. If the total exceeds 6.5 GB (90 %), options in order are: lazy/subprocess Open3D for measurement only; smaller perception models; lower capture resolution; drop the physics worker.

## 6. Process boundaries

| Boundary | Mechanism | What crosses | Rules |
|---|---|---|---|
| Camera → browser | `getUserMedia` | All camera frames | The browser is the sole camera owner. Python never opens the camera at runtime (the calibration tool does, offline, with no customer present) |
| Browser ↔ mirror-service | Loopback HTTP + one WebSocket per session (ADR-0002) | Up: downscaled raw frames. Down: perception frames + masks, body models, measurements, status. HTTP: control, resources, catalogue | 127.0.0.1 bind with fail-closed start-up; same origin; exact Host and Origin checks; `sessionToken` on every session route and the stream upgrade ([ADR-0005](decisions/0005-security-baseline.md), SEC-01 to SEC-05); `no-store` on session responses; bounded in-flight and stream size limits (SEC-07); logging allow-list, no payloads (PRIV-27, SEC-17) |
| mirror-service ↔ files | Read-only at runtime, except allow-listed logs (14 days, no people's data) | Catalogue, GLBs, calibration (not customer data) | People's data is **never** written to disk; no feature exists that saves images or other data of people, and there is no debug capture (ADR-0008, SEC-06, PRIV-29). Assets served by allowlist lookup with hash checks (SEC-09) |
| Offline tools ↔ files | Batch read/write | Product images (untrusted inputs), GLBs, calibration | Separate process and account, service stopped, network off; input allowlist, pixel limits, GLB-only output through the validator gate (SEC-21); pickle weights only offline and hash-checked (SEC-20) |

Within the browser, stage modules (capture, fitting, physics, rendering) communicate through contract-shaped objects, so any stage can be swapped for a mock. Within `mirror-service`, stages run in a worker pipeline behind interfaces (`PerceptionSource`, `BodyReconstructor`, `MeasurementEstimator`). They must not import the web framework (ADR-0003).

## 7. Offline product pipeline vs the real-time loop

| | Offline product pipeline | Real-time loop |
|---|---|---|
| Input | Rights-cleared product images + catalogue dimensions + size charts | Live camera frames of a customer |
| Data class | Not customer data (may be commercially confidential) | Customer-derived, session-scoped |
| Process | `digitise` CLI: ingest → preprocess → reconstruct (TripoSR / alternative per category) → clean → scale → anchor → export → validate → catalogue | Browser + `mirror-service` |
| Output | `catalogue/*.json` (ProductAsset 0.3.0, `approval.status`) + `assets/*.glb` (binary GLB only) | Overlays on screen; nothing persisted |
| Hand-off | The service serves only `approval.status = approved` entries via `GET /products` and `GET /assets/{file}` | |
| GPU | May be used (human decision 2026-11-08); B-3 records whether it did | May be used freely in the PoC; CPU-only optional; benchmarks record GPU use |
| Timing | Minutes per product acceptable | Budgets in § 4 |

The product pipeline and the real-time loop share **only** the `product-asset` contract and the files it describes.

## 8. Session lifecycle

```mermaid
stateDiagram-v2
    [*] --> Idle
    Idle: Idle / attract (no readback, no upload, no perception anywhere,<br/>camera display per attractCamera = off / live / blurred;<br/>first-layer notice on screen before Start is enabled)
    Idle --> created: user taps Start (explicit action)<br/>GET /health versions match, then POST /sessions with noticeVersion
    created --> created: WS open but no hello within 2 s, close 4408<br/>(session stays created, R1 keeps running)
    created --> calibrating: WS upgrade (token via subprotocol), hello within 2 s,<br/>hello_ack then session_state
    calibrating: calibrating — reference pose, warm loop<br/>estimates shape/scale (not camera calibration)
    calibrating --> active: shape estimate ready or skipped (session_state)
    active --> active: PUT selection · warm-loop updates · heartbeat both ways at least every 1 s<br/>· session_state on every change
    active --> prompt: service sets pending after primary track lost 10 s (R4)<br/>or 180 s without a touch reported in heartbeats (R3)
    prompt: prompt — session_state.pending, service state stays active<br/>(Continue your session? / Still trying on?)
    prompt --> active: Continue tapped, reported as promptAnswered in a heartbeat
    prompt --> ending: deadline 20 s reached (idle_timeout) · DELETE (user_ended)
    created --> ending: 30 s without an accepted hello (start_timeout) · DELETE
    calibrating --> ending: no person 30 s (idle_timeout) · R6 (stream_lost) · DELETE · operator
    active --> ending: DELETE (user_ended) · no person 30 s, also while no frames arrive (idle_timeout)<br/>· 15 min (max_duration) · R6 = WS closed or 3 s without any client message (stream_lost)<br/>· operator · service shutdown
    ending: ending (service-internal, never returned) — token refused except DELETE, which waits;<br/>generation advanced, stores cleared, drain up to 800 ms, counts, ONE receipt (≤ 1 s)
    ending --> ended: session_ended carrying the receipt if the stream is open, close 1000<br/>· the same receipt to the user's DELETE or to a DELETE that waited
    ended --> Idle: browser clears fit state, buffers, caches, DOM, UI (≤ 1 s) on session_ended,<br/>DELETE 200, any 401, any WS close, 3 s without a service message, pagehide
```

Values below are the retention schedule of [PRIV-17](privacy/privacy-requirements.md#priv-17--retention-schedule-enforced-by-timers) (R1–R11), approved at the Phase A gate (G22). They are timers to implement and test, not measurements. Message-level rules are in [ADR-0007](decisions/0007-session-lifecycle-and-stream-v0-4.md) and the [stream envelope](../../contracts/stream-envelope.schema.json) 0.4.0.

- **Liveness and timers** (ADR-0007 decisions 1–2): after `hello_ack` both sides send a `heartbeat` at least every 1 s, independently of frames. The **service owns every end timer (R1–R6)**. The browser reports facts in its heartbeats (`interaction`: a touch since the last heartbeat; `prompt`: the prompt that was on screen; `promptAnswered`: Continue tapped) and renders state, countdowns, prompts and the 14-minute warning from the service's `session_state` message (`state`, `expiresAt`, `maxEndsAt`, `pending`, `deadline`). The browser runs no end timer of its own except the R6 loss detector (3 s without any service message).

- **Attract / Idle** ([PRIV-11](privacy/privacy-requirements.md#priv-11--attract-mode-does-no-processing), amending the original design): no frame is read back, uploaded or processed anywhere, **including browser workers** (relevant if B-1 moves perception into the browser); no ring buffer and no recording. The camera display follows the operator setting `attractCamera`: `off` (camera stopped, static content), `live` (plain mirror video, display only) or `blurred`. Proposed default `live` for staffed demos with signage; `off` if legal review says live video of passers-by is not acceptable (H-01, LQ-05).
- **Start** ([PRIV-10](privacy/privacy-requirements.md#priv-10--session-starts-only-on-explicit-user-action), [PRIV-12](privacy/privacy-requirements.md#priv-12--notice-before-start-enforced-by-noticeversion)): only a tap on Start after the first-layer notice is on screen. `POST /sessions` carries the `noticeVersion` shown; a missing or unknown version is rejected. Presence detection, timers and the operator UI never start a session. No frame reaches the service without an active session (`frame_dropped{session_not_active}`). The response carries the `sessionToken` once; the browser keeps it in memory only (ADR-0005).
- **During the session**: the service owns the authoritative session state. The browser holds derived copies (fit state, displayed measurements, cached mesh resources). A processing indicator and a one-tap "End & delete" control are always visible. There is no recording mode and no recording indicator, because no feature saves data of people (PRIV-29, ADR-0008). Numeric measurements are hidden until the user asks (PRIV-15).
- **Person change** ([PRIV-15](privacy/privacy-requirements.md#priv-15--discreet-display-and-person-change-handling)): the system does not re-identify people, so if the primary track is lost for more than 10 s the service sets `session_state.pending = prompt_continue_session`; the browser hides measurements, size advice and body overlays no later than on receipt (it may hide earlier from `trackingState`) and asks "Continue your session?". No Continue within 20 s ends the session (`idle_timeout`). The same prompt pattern ("Still trying on?", `prompt_still_trying_on`) follows 180 s without a reported touch while a person is present. The deadline runs from the moment the service sets `pending`, so a hung browser cannot extend the session. Prompts are `pending` values; the service state stays `active`.
- **End triggers and receipt reasons**: user End, a `DELETE` with no body or `{"reason": "user_ended"}`, the only reason a client can send (`user_ended`); start timeout, 30 s in `created` without an accepted stream `hello` (`start_timeout`; a socket that sends no `hello` within 2 s is closed with 4408 and the session stays `created`); no primary person for 30 s, counting time in which no frames arrive, or a prompt unanswered for 20 s (`idle_timeout`); 15 min absolute maximum with a warning at 14 min (`max_duration`); stream lost (R6), i.e. after `hello_ack` the WebSocket closed or no message of any type from the client for 3 s, with no resume (`stream_lost`); operator; service shutdown (the launcher sends `CTRL_BREAK_EVENT`, then a hard kill after a timeout). All triggers run the same purge ([PRIV-18](privacy/privacy-requirements.md#priv-18--one-purge-path-for-every-end-trigger)).
- **Purge** (ADR-0007 decisions 3–4): within 1 s the service marks the session `ending` and refuses its token on every route except `DELETE` (401), stops accepting frames, advances the **session generation** so late worker results are discarded, deletes frames in flight, perception and body history, aggregates, shape parameters, resources, measurements, `userHeightCm`, selection, overrides and reported interaction facts in both service processes, waits up to **800 ms** for in-flight work to drain (terminating the warm-loop process if it does not acknowledge), counts what is left, and builds **one** `DeletionReceipt` (scope `mirror-service`, i.e. the service's process tree) that lists only what it deleted, never `logs`, and reports `verified` = drain completed **and** all counts 0 ([PRIV-21](privacy/privacy-requirements.md#priv-21--deletion-receipt-semantics)). That receipt is sent in `session_ended` if the stream is open, returned to the user's `DELETE`, and returned to any `DELETE` that arrived during the purge (which therefore sees the real reason). After the purge every request gets 401. The browser clears its own state within 1 s of `session_ended`, the DELETE response, **any 401 from a `/sessions/**` route, any WebSocket close**, 3 s without a service message, or page unload, independently of the receipt ([PRIV-20](privacy/privacy-requirements.md#priv-20--browser-clears-its-own-copies)). The customer message "deleted from this mirror" appears only after both.
- **Crash** ([PRIV-22](privacy/privacy-requirements.md#priv-22--crash-restart-and-power-loss)): if the service dies, its RAM-only session data dies with it. No receipt is possible; the browser detects the loss (R6), clears its state and shows the plain mirror. On restart the service holds no session; there is nothing of people on disk to sweep, because nothing of people is ever written (ADR-0008). **Crash-dump question (answered by A-3/A-4)**: yes, OS-level copies can capture session memory: Windows Error Reporting per-process dumps of `python.exe` or the browser, browser crash minidumps, kernel dumps, GPU driver dumps, the page file and the hibernation file (all DS10). Mitigations: WER local dumps and upload off for the kiosk processes, browser crash reporting off, kernel dump at most "small", hibernation and fast start-up off ([SEC-16](threat-model.md#71-poc-must), [PRIV-32](privacy/privacy-requirements.md#priv-32--crash-dumps-and-hibernation)), and full-disk encryption before any public session (SEC-15, PRIV-33; see § 11 C8). The deletion receipt does not cover these copies, and documents must not claim it does (PRIV-21, PRIV-23). Residual risks R5 and R8 in the threat model remain.

## 9. Failure modes and degradation

| Condition | Detection | Behaviour | Customer sees |
|---|---|---|---|
| No camera / permission denied | `getUserMedia` rejects; no tracks | No session can start; retry with backoff; `/health` unaffected | "Mirror unavailable" screen (no crash) |
| Camera lost mid-session | Track `ended` / no rVFC callbacks for > 1 s | Stop uploads; **heartbeats continue**, so R6 does not fire; the session continues until R2 (no primary person for 30 s, counting time without frames; `session_state` shows the countdown) or until the camera returns. On reconnect, `frame.captureWidth/Height` are authoritative; a changed resolution → re-fetch calibration, process size stays as in `hello_ack`, client letterboxes or pads (ADR-0007, BA-21) | Frozen/blank backdrop message, then the no-person countdown |
| Capture resolution ≠ calibration | `getSettings()` vs `GET /calibration` 404 | Nominal intrinsics; `calibrationId = null`; measurements limited per scale rules | "Uncalibrated" operator badge; reduced alignment |
| No person | `persons = []` | `stage_status{no_person}`; products hidden (`visible=false`); idle timer runs | Plain mirror + prompt to step in |
| Multiple persons | > 1 person | Keep the primary track (largest/most central, held through brief occlusion); `stage_status{multiple_persons}` | Overlays on one person only |
| Partial body / too close / too far | Landmark visibility, bbox size | Hide items whose anchors are not visible; status reason | Positioning hint |
| Perception over budget | `timings`, frame_dropped rate | Ladder: pose+hands+seg → pose+seg → pose only → lower upload resolution; `stage_status{over_budget, tier}` | Lower overlay quality (no hand jewellery / occlusion) |
| Physics over budget / unstable (NaN, explosion) | Frame time, NaN checks | Drop tier: simulated → skinned_corrected → skinned → rigid; reset sim state | Stiffer garments |
| Tracking lost briefly | No fresh body for > N frames | `trackingState` coasting → lost; fade out items | Items fade |
| Backend down at start | `/health` fails | Browser runs plain mirror and retries; operator alert | "Try-on unavailable", mirror still works |
| Backend crash / WS drop mid-session | WS close, or 3 s without any message from the peer, heartbeats included (R6, both sides) | Service purges with `stream_lost`; browser clears its session state within 1 s; no resume: a new session needs a new Start (PRIV-17 R6, PRIV-22) | Plain mirror, then Start again |
| Service slow or stalled (first inference, AV scan, paging) | No `perception_frame` for a while, but service heartbeats still arrive | Nothing ends: heartbeats keep both sides alive; frames wait under `maxInFlight`; `stage_status{over_budget}` if it persists. A stalled event loop also stops heartbeats and ends as R6 after 3 s | Overlay freezes, then recovers or the session ends |
| Browser page hung | Service: 3 s without a client heartbeat (R6). WebSocket pings alone do not detect it | Service purges with `stream_lost` | Plain mirror after reload |
| Socket opened but no `hello` | 2 s hello deadline | `error{hello_timeout}`, close 4408; the session stays `created` and ends by R1 (`start_timeout`) unless a new upgrade sends `hello` | "Try-on unavailable" or a retry |
| Contract version mismatch | Frontend: `GET /health` `contracts` before `POST /sessions`. Stream: `hello` major.minor check | No session is created. If it still happens on the stream: `error{contract_version_mismatch}`, close 4002; the session ends by R1 | "Try-on unavailable"; logged for operator |
| Purge cannot drain in time | In-flight work of the old generation still running after 800 ms | Late results discarded by generation check; warm-loop process terminated and respawned; receipt `verified: false` | Session ended as usual |
| Asset load failure | GLB fetch/parse error | Item `visible=false`; others continue | Product unavailable |
| WebGL context lost | `webglcontextlost` | Restore context, reload resources; plain video meanwhile | Brief flicker |
| Memory pressure | Process working set monitoring | Same ladder as over-budget; refuse new session if critically low | Reduced quality |

Rule: the **plain mirror (video only) is the floor**. Every failure above degrades towards it rather than to a crash or an error dialog.

## 10. Mocks for the Phase C walking skeleton

Every stage has a labelled mock behind the same interface. The kind is visible in `source.kind`, in `GET /health` and in `hello_ack`, so the Reality Checker can list MOCKED stages from the running system.

| Stage | Mock | Plug point | `source.kind` | Notes |
|---|---|---|---|---|
| Camera capture | `FixtureVideoCapture` (synthetic or licensed video file as the `<video>` source; never a recording of a real tester, ADR-0008); Playwright fake media stream for E2E | Frontend capture module (config/URL flag) | `fixture` (in `hello.capture.source`) | Same frameId/timestamp path as live |
| Perception | `MockPerceptionSource` (replays fixture PerceptionFrames by frame index) and `FixturePerceptionSource` | `PerceptionSource` interface in `mirror-service`; selected by service config | `mock` / `fixture` | Still consumes uploaded frames, so the transport is exercised |
| Body reconstruction | `MockBodyReconstructor` (proxy capsules from landmarks, fixed shape, non-metric) | `BodyReconstructor` interface | `mock` | Emits `mesh = null` or a fixed `res:` mesh |
| Measurement | `MockMeasurementEstimator` (canned values, `estimate_unvalidated`) | `MeasurementEstimator` interface | `mock` | Must never be shown as real |
| Product digitisation | Placeholder primitive GLBs (box/torus) with `placeholder: true`, `provenance.method: placeholder` | Catalogue folder | n/a (asset flags) | Generated by a script, no downloads |
| Fitting | `MockFitter` (rigid attach to one joint) | Frontend fitting module | `mock` | |
| Physics | None (tier "rigid") | Frontend physics module | n/a | |
| Whole service | `InProcessMirrorService` (TS fake implementing the HTTP + stream contracts) | Frontend service client | `mock` | Lets frontend work proceed without Python; also used in Vitest. Must implement the same token, 401, subprotocol and `no-store` behaviour as the service (ADR-0005, ADR-0006), and the ADR-0007 protocol: heartbeat, `session_state`, service-owned timers, the purge race, close codes and the check order. Parity is shown by replaying the C-0 transcripts against both |
| Whole frontend | Python stream test client (sends fixture frames) | pytest | `fixture` | Backend contract tests without a browser |

<a id="11-security--privacy-boundaries--to-be-completed-by-a-3--a-4"></a>

## 11. Security & privacy boundaries

> **Status.** The A-3 and A-4 hooks in this section are now answered by the [threat model](threat-model.md) with [ADR-0005](decisions/0005-security-baseline.md) (Security Architect) and by the [privacy requirements](privacy/privacy-requirements.md), [data inventory](privacy/data-inventory.md) and [consent protocol](privacy/ground-truth-consent-protocol.md) (Privacy Engineer). Everything is **Proposed** and **NOT TESTED**: no code exists, and every control is a requirement with a planned verification. This section is the architect's index; analysis, controls and retention values live in those documents. The threat model sets *how a store is protected and tested*; the privacy documents set *how long data lives there and why*.

**Trust boundaries** (TB1–TB7 from the v0.2 overview; TB8–TB11 added by the threat model)
| ID | Boundary | Main controls (requirement IDs) | Owner |
|---|---|---|---|
| TB1 | Camera device → browser | Browser is the only runtime camera client; camera exclusivity, expected device only (SEC-24); no processing in attract mode (PRIV-11) | A-3, A-4 |
| TB2 | Browser ↔ `mirror-service` over loopback HTTP/WS | 127.0.0.1 only, fail-closed start-up, exact Host and Origin checks, `sessionToken` on every session route and the stream, stream limits, generic errors (SEC-01 to SEC-08; ADR-0005; contracts per ADR-0006) | A-3 |
| TB3 | `mirror-service` ↔ local filesystem (catalogue, GLBs, calibration, logs) | Read-only at runtime except allow-listed logs; no write path for people's data exists (PRIV-29, SEC-06, ADR-0008); allowlist asset serving with hash checks (SEC-09); file ACLs (SEC-22); no disk writes on the session path (SEC-16); log allow-list (PRIV-27, SEC-17) | A-3, A-4 |
| TB4 | Offline tools ↔ untrusted product files (images, GLBs, archives) | Input allowlist, size and pixel limits, re-encode, no supplier `.blend`, archive path checks, separate account, network off (SEC-21) | A-3 |
| TB5 | Kiosk user ↔ browser/OS (touch screen, kiosk escape, devtools, USB ports) | Kiosk browser policies (SEC-12), OS lockdown (SEC-13), enclosure and USB storage off (SEC-14); kiosk-escape test | A-3 |
| TB6 | Machine → network (egress: OS/browser/package telemetry, updates, CDN) | Disconnected during customer sessions (SEC-18, H2); self-contained bundle (SEC-11); telemetry and crash upload off (SEC-12, PRIV-03); runs with the network off (PRIV-02); egress verification (SEC-18, PRIV-34) | A-3, A-4 |
| TB7 | Operator/developer access (debug mode, evidence capture, logs) and update channels | No debug capture or recording feature exists, and operators never capture a session by other means (SEC-06, PRIV-29, ADR-0008); no remote access in the PoC (SEC-23); update discipline (SEC-28); evidence and fixture rules (PRIV-30, SEC-26) | A-3, A-4 |
| TB8 | Software supply chain → machine (npm, PyPI, model hubs, build output, deployment copy) | Lockfiles with hashes, install scripts off, register before install (SEC-19); safe weight formats, pickle never at runtime (SEC-20) | A-3 |
| TB9 | Catalogue publication → runtime parsers (offline output becomes input to the browser's GLB/texture/WASM decoders and to file serving) | GLB-only validator gate (SEC-21), hash checks in service and browser (SEC-09, SEC-22), product-asset 0.3.0 | A-3 |
| TB10 | Other local principals ↔ mirror resources (processes and accounts reaching the port, camera, screen, files, memory) | Session token (SEC-05), ACLs (SEC-22), dedicated kiosk account and minimal image (SEC-13), camera exclusivity (SEC-24); same-user code is residual risk R1 | A-3 |
| TB11 | Network → machine (inbound: store LAN/Wi-Fi, Bluetooth, listening services) | Loopback-only bind (SEC-01), disconnected sessions (SEC-18), unneeded listeners removed (SEC-13) | A-3 |

**Data stores** (customer-derived unless stated). Numbering decision: DS12–DS14 follow the data inventory, and the threat model's screen store, first proposed as "DS12", is **DS15**; both documents were updated to match (see C9).
| ID | Store | Contents | Lifetime by design (proposed, PRIV-17) | Controls | Owner |
|---|---|---|---|---|---|
| DS1 | Browser memory: video elements, optional synchronised-mode ring buffer (≤ 6 frames), readback buffers | Raw frames | Rolling; no ring buffer in attract mode; cleared ≤ 1 s after session end (R11) | PRIV-11, PRIV-20, PRIV-24 | A-4 |
| DS2 | Browser memory: fit state, cached body mesh resources, displayed measurements, height input | Derived data | Session; cleared ≤ 1 s after an end signal (R11) | PRIV-20 | A-4 |
| DS3 | Browser HTTP cache | **No** customer data: `no-store` on every `/sessions/**` response; GLBs and catalogue cacheable (not customer data) | n/a | SEC-10, PRIV-25 | A-3, A-4 |
| DS4 | Service memory: frames in flight (≤ 2 held: one processing + one waiting, plus the message being received; ADR-0007) | Raw downscaled frames | Until perception completes; hard cap 500 ms (R7) | PRIV-06, PRIV-19 | A-4 |
| DS5 | Service memory: session state, perception/body history for filtering, warm-loop aggregation window | Landmarks, masks, poses, selection | History rolling ≤ 2 s (R8); warm-loop observations ≤ 10 s, aggregates for the session (R9); purge ≤ 1 s (R10) | PRIV-18, PRIV-19 | A-4 |
| DS6 | Service memory: session resource store (`res:`) | Body meshes, shape parameters | Session; purge ≤ 1 s | PRIV-18 | A-4 |
| DS7 | Service memory: measurements, `userHeightCm` | Personal measurement estimates | Session; purge ≤ 1 s | PRIV-18 | A-4 |
| DS8 | Logs (service; browser console is not persisted) | Allow-listed fields only: no payloads, values, tokens or raw paths | **14 days rolling, ≤ 100 MB total** (R12); outside the repository and synced folders; readable only by the service account and administrators | PRIV-27, PRIV-28, SEC-17, SEC-22 | A-4 (retention), A-3 (protection) |
| DS9 | *Removed by human decision 2026-11-08 ([ADR-0008](decisions/0008-no-storage-of-peoples-data.md))*: formerly the debug capture directory. No feature stores people's data; the ID is not reused | None | n/a | PRIV-29, SEC-06 (no write path exists) | A-4, A-3 |
| DS10 | OS-level spill: page file, hibernation file, crash dumps (WER per-process dumps of the service and browser, browser crash minidumps, kernel dumps, GPU driver dumps), **temp files and library caches** (`%TEMP%`, library intermediates, GPU/shader caches), **Volume Shadow Copies, File History and search-index copies** of deleted files. The browser profile is its own store, DS12 | Any of DS1–DS8 if memory is paged or dumped | Outside app control; mitigated, not eliminated | SEC-15, SEC-16, SEC-20, SEC-26, PRIV-23, PRIV-32, PRIV-33 (threats T-19, T-20, T-44) | A-3, A-4 |
| DS11 | `evidence/` and `tests/fixtures/` in the repository | Synthetic or licensed data only; never real people's data, not even of consenting testers (ADR-0008) | Repository policy | PRIV-30, SEC-26 | A-4 |
| DS12 | Browser profile persistent stores: autofill, form and session-restore files, IndexedDB, localStorage, sessionStorage, Cache API, OPFS, service workers, cookies | **None permitted** for customer data | Profile cleared at kiosk start in the PoC; ephemeral profile later | PRIV-24, PRIV-26, SEC-12, SEC-16 | A-4, A-3 |
| DS13 | *Removed by human decision 2026-11-08 ([ADR-0008](decisions/0008-no-storage-of-peoples-data.md))*: formerly the ground-truth study store. Accuracy checks are "measure, compare, discard": only anonymous error numbers (e.g. "waist: +2.1 cm") are kept, which are not people's data | None | n/a | PRIV-31, consent protocol | A-4 |
| DS14 | Offline catalogue source images (product photos before digitisation). **Not customer data** | Product photos, possibly showing human models (LQ-11); untrusted input (A8) | Persistent | SEC-21, LQ-11 | A-3 (parsing), A-4 (models' images) |
| DS15 | Screen content and captures of it: live mirrored video and overlays on the display; any screenshot, Game Bar recording, Recall snapshot, remote-support view | Customer images and derived data | Live only; no capture path allowed | SEC-12 (screen capture denied), SEC-13 (Game Bar, Recall off), SEC-14, SEC-23; numbers hidden by default (PRIV-15); threat T-43 | A-3, A-4 |
| — | Catalogue, GLBs, calibration files | **Not customer data** (calibration images must not contain people) | Persistent | SEC-21, SEC-22 (integrity) | A-3 |

The data inventory does not yet list DS15 as a store for data elements; adding it is a follow-up for the Privacy Engineer (PRIV-09).

**Resolutions where the A-3 and A-4 documents differ** (contract conflicts C1–C7 are in [ADR-0006](decisions/0006-contract-changes-v0-3.md#conflict-resolutions-between-the-two-reports); the stricter option was taken each time)
| # | Topic | Resolution |
|---|---|---|
| C8 | Full-disk encryption: SEC-15 PoC-must before any public session; PRIV-33 PoC-should | **PoC-must before any session with a member of the public** (proposed poc-targets row). Clearing the page file at shutdown stays PoC-should (PRIV-33) |
| C9 | Store numbering: the threat model used DS12 for screen content; the data inventory used DS12–DS14 for browser profile, study store and product photos | Inventory numbering kept (it is referenced by the consent protocol and the privacy requirements); screen content renumbered **DS15** in the threat model. Only those references changed |
| C10 | Browser profile: the threat model widens DS10 to include it; the inventory gives it its own store | Own store **DS12** (it has its own requirements, PRIV-24/26); DS10 is widened with temp files, library caches and shadow copies, and points to DS12 |
| C11 | CSP: SEC-10 (`default-src 'none'`, `worker-src 'self'`) vs PRIV-25 draft (`default-src 'self'`, `worker-src 'self' blob:`, `media-src … mediastream:`) | **SEC-10 is the baseline** (stricter; PRIV-25 itself says "to be finalised with A-3"). Additions such as `blob:` workers or `mediastream:` only if C-1/B-1 show they are needed, recorded in evidence, never an external host |
| C12 | Session ids in logs: SEC-17 forbids session ids in paths; PRIV-27 allows `sessionId` | `sessionId` only as a structured log field; access logs off or route templates only; never a raw path, never the token |
| C13 | Same human decision asked twice | One decision each: OS edition H1 = H-06 (task A-6); kiosk browser H3 = H-07 (task C-3); debug capture with the public H6 = H-03 (recommendation in both: never; superseded 2026-11-08: debug capture removed entirely, ADR-0008) |
| C14 | Egress test: SEC-18 and PRIV-34 describe the same Phase E test | One deliverable (task E-2): PRIV-34's procedure and pass criterion, with SEC-18's coverage of every non-loopback interface (Wi-Fi, Ethernet, Bluetooth) and firewall rules from the Security Architect |

**Former open items, now answered (Proposed)**
| Open item in the v0.2 overview | Answer |
|---|---|
| Consent/notice before `POST /sessions` | First-layer notice, explicit Start, `noticeVersion` in the request (PRIV-10, PRIV-12); signage (PRIV-13); legal basis open (LQ-04) |
| Idle-timeout and maximum-duration values | PRIV-17 R1–R6: 30 s start timeout, 30 s without a person, 180 s without touch + 20 s prompt, track lost 10 s + 20 s prompt, 15 min maximum, stream lost after 3 s silence; purge ≤ 1 s (H-02) |
| May attract mode run perception? | No, nowhere, including browser workers; camera display per `attractCamera` (PRIV-11; H-01, LQ-05) |
| Stream authentication | `sessionToken` via subprotocol on the upgrade and bearer on HTTP (SEC-05, ADR-0005; contracts ADR-0006) |
| Kiosk browser telemetry | Enterprise policy set (SEC-12, PRIV-03, PRIV-26); browser choice H3 |
| Crash-dump and page-file policy | SEC-15, SEC-16, PRIV-32, PRIV-33; see § 8 Crash |
| Debug-capture controls and retention | *Superseded 2026-11-08 ([ADR-0008](decisions/0008-no-storage-of-peoples-data.md))*: debug capture removed entirely; no feature saves images or other data of people (PRIV-29, SEC-06); `Session.debugCapture` removed in session-api 0.5.0 |

**Still open for the human** (not decided here): threat model H1–H11 (including acceptance of residual risks R1–R9), privacy H-01–H-07, and legal questions LQ-01–LQ-15. Public demos are outside the PoC (internal demos only, human decision 2026-11-08); a **future public deployment** additionally needs the DPIA and legal review (PRIV-36), signage (PRIV-13) and the public-deployment controls verified on a dedicated, hardened machine (threat model H4).

## 12. Assumptions and open questions

| # | Assumption / question | Impact if wrong | Resolved by |
|---|---|---|---|
| Q1 | Native Python perception (CPU or GPU) is faster than WASM perception by more than the transfer cost | Move perception to the browser (contained change) | B-1, B-6 |
| Q2 | Webcam + display latency fits in ~60 ms (steps 1 and 10) | 150 ms target may be unreachable with this camera | B-7 |
| Q3 | Inference libraries release the GIL so perception and reconstruction can overlap in one process | Split perception into a child process | B-1, B-6. *Partly answered by ADR-0007 decision 9*: the warm loop is a child process from the start; the hot loop stays in one worker thread unless B-6 shows its Python glue still delays results |
| Q4 | Windows webcams are not reliably shareable between processes, hence a browser-only camera owner | None, since the design doesn't rely on sharing | n/a |
| Q5 | The mirror machine will be a Windows PC with a Chromium-family browser; for sessions with the public, Windows 11 Pro or higher (threat model H1 = privacy H-06) | Kiosk and camera stack changes; Home lacks Assigned Access and BitLocker management | A-6 (human). *Answered 2026-11-08*: the PoC machine is the dev laptop (Windows 11 Home), internal demos only; Pro or higher only for a future public deployment |
| Q6 | One active session at a time is acceptable for the PoC | Session manager redesign | Human at the Phase A gate |
| Q7 | The 8 GB memory split holds | Degradation options in § 5 | B-8 |
| Q8 | Low-latency vs synchronised display mode | Perceived overlay lag vs video lag | B-4, human |

## 13. Related documents
- [poc-targets.md](poc-targets.md) — provisional targets
- [technology-register.md](technology-register.md) — licences
- [decisions/](decisions/README.md) — ADR index
- [threat-model.md](threat-model.md) and [ADR-0005](decisions/0005-security-baseline.md) — security (A-3)
- [privacy/privacy-requirements.md](privacy/privacy-requirements.md), [privacy/data-inventory.md](privacy/data-inventory.md), [privacy/ground-truth-consent-protocol.md](privacy/ground-truth-consent-protocol.md) — privacy (A-4)
- [../agents/task-board.md](../agents/task-board.md) — follow-up tasks (B-6, B-7, B-8, A-7, C-0 to C-5, E-1, E-2 and the pre-public-demo items)
