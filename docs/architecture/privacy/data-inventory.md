# Data Inventory — Customer-Derived and Related Data

- **Status**: Proposed (Phase A, task A-4). Awaiting human approval at the Phase A exit gate, and legal review of the questions marked **LQ-nn**.
- **Date**: 2026-11-08 · **Owner**: Privacy Engineer
- **Companion documents**: [privacy-requirements.md](privacy-requirements.md) (testable PRIV-nn requirements and the retention schedule) · [ground-truth-consent-protocol.md](ground-truth-consent-protocol.md) (DRAFT)
- **Inputs**: [overview.md § 11](../overview.md#11-security--privacy-boundaries--to-be-completed-by-a-3--a-4) (trust boundaries TB1–TB7, data stores DS1–DS15), [threat-model.md](../threat-model.md) (DS15, T-43), [contracts/](../../../contracts/README.md) (first written against v0.2; aligned with session-api 0.3.0 and stream-envelope 0.2.0), ADRs 0001–0006 ([ADR-0006](../decisions/0006-contract-changes-v0-3.md) for the v0.3 contract changes).
- **Binding human decision (2026-11-08, [ADR-0008](../decisions/0008-no-storage-of-peoples-data.md))**: people's data is **never stored anywhere**: temporary and session-only, never written to disk, logs, evidence, browser storage or any study store, never reused, not even locally or for consenting testers. Applied here by A-12: D22 (debug captures), D26 and D27 (study identity and imagery) and the stores DS9 and DS13 are **removed**; D24, D25 and D28 are rewritten. Element and store IDs are not reused. Contracts: session-api 0.5.0, stream-envelope 0.4.0, session-common 0.2.0.

> **Honesty note.** Nothing here is implemented or tested. This is the intended design of where data lives and how long it lives there. Every "deleted" below is a requirement to be verified (see the PRIV-nn references), not an observed behaviour. This document is not legal advice. Classifications marked "risk" are engineering judgements that need legal confirmation for the deployment jurisdiction, which is **not yet confirmed**.

## 1. How to read this inventory

**Classification**
- **Personal**: relates to an identifiable person. For a camera in a shop this includes anything derived from a person's image, even without a name, because the person is physically present and can be singled out.
- **Sensitivity**: `Normal`, `Elevated` (body shape and dimensions, which people regard as intimate even if not legally special), or `SC-risk` (could be special-category or biometric data in some jurisdiction; see LQ-02, LQ-03). No element is intended to be used for identification, and none may be (PRIV-04).
- **Not personal**: no data about any person, provided the stated condition holds.

**Store IDs**: DS1–DS15 are all defined in [overview.md § 11](../overview.md#11-security--privacy-boundaries--to-be-completed-by-a-3--a-4) (status Proposed until the Phase A gate, like the rest of the architecture). DS1–DS11 come from the overview; DS12–DS14 were proposed by this inventory and adopted with this numbering; DS15 was added by the [threat model](../threat-model.md) (numbered DS15 so that DS12–DS14 keep the numbers used here; overview § 11 resolution C9). The stores this inventory introduced or depends on beyond DS11:
| ID | Store | Why it is needed |
|---|---|---|
| DS12 | Browser profile persistent stores: autofill, form/session-restore files, IndexedDB, localStorage, sessionStorage, Cache API, OPFS, service workers, cookies | Chromium can persist typed input (height) and page state to disk even when the app never asks it to |
| DS13 | *Removed by human decision 2026-11-08 (ADR-0008)*: formerly the ground-truth study store | No people's data is stored; ground-truth checks keep only anonymous error numbers (D28) |
| DS14 | Offline catalogue source images (product photos before digitisation) | Not customer data, but product photos can show human models (LQ-11) |
| DS15 | Screen content and any capture of it: the live mirrored video and overlays on the display; any screenshot, Game Bar recording, Windows Recall snapshot, remote-support screen view | The display output is itself customer-derived; any capture of it is an exfiltration and remanence path (threat T-43) |

TB2 (loopback HTTP/WS) is a transit path, not a store: data crossing it is held only in the sender's and receiver's buffers (DS1/DS2 and DS4–DS7).

**Lawful-basis references** (questions for legal review, not conclusions)
| Code | Processing | Candidate basis (GDPR-grade baseline) | Open question |
|---|---|---|---|
| LB-A | Live try-on session for a member of the public | Consent (Art 6(1)(a)) given by the informed Start tap, **or** legitimate interests (Art 6(1)(f)) for a service the person requested. If any element is special-category data (Art 9), explicit consent (Art 9(2)(a)) is the likely route. The design supports either: notice before start, opt-in action, withdrawal by End at any time | LQ-02, LQ-03, LQ-04 |
| LB-B | Operational logs and timings (no customer-derived values) | Intended to be non-personal. If logs are personal in combination with other data (e.g. store CCTV timestamps), legitimate interests (reliability, security) | LQ-09 |
| LB-C | Ground-truth "measure, compare, discard" sessions with consenting testers (no recordings, ADR-0008) | Consent, explicit if Art 9 applies; possible research provisions (Art 89) depend on jurisdiction and on who runs the study | LQ-10 |
| LB-D | Attract/idle mode live mirror view of passers-by (display only) | Legitimate interests with signage, if display-only processing is acceptable at all | LQ-05 |
| — | Not personal data | None needed | |

**Columns in the summary table**: *Disk?* = may it ever be persisted to disk. *Logs?* = may it appear in logs. "Never" is a requirement verified as stated in [privacy-requirements.md](privacy-requirements.md).

## 2. Summary table

| ID | Element | Personal | Sensitivity | Held in | Max lifetime | Disk? | Logs? |
|---|---|---|---|---|---|---|---|
| D01 | Raw camera frames, full resolution (video element / GPU textures) | Yes | SC-risk (face visible) | DS1, DS10, DS15 (displayed) | Overwritten per frame; released at session end; camera released or kept per attract mode (PRIV-11) | Never (DS10 spill only, mitigated) | Never |
| D02 | Synchronised-mode backdrop ring buffer (≤ 6 frames) | Yes | SC-risk | DS1, DS10, DS15 (displayed) | ≤ 6 frames (≈ 0.2 s) rolling; cleared at session end | Never | Never |
| D03 | Downscaled upload frames (readback buffer, WS message, service in-flight queue) | Yes | SC-risk | DS1, TB2, DS4, DS10 | Until perception of that frame completes, hard cap 500 ms | Never (no exception, PRIV-29) | Never |
| D04 | Person detections: `trackId`, `bbox`, `confidence` (incl. bystanders) | Yes | Normal | DS5, DS2 | Rolling ≤ 2 s; session | Never | Counts only (0 / 1 / 2+) |
| D05 | 2D body landmarks (`pose2d`, incl. the pose model's face keypoints) | Yes | SC-risk (body/face geometry) | DS5, DS2 | Rolling ≤ 2 s filter window; latest frame only in browser | Never | Never |
| D06 | 3D body landmarks (`pose3d`) | Yes | SC-risk | DS5, DS2 | As D05 | Never | Never |
| D07 | Hand landmarks 2D/3D | Yes | SC-risk (hand geometry; see LQ-02 on US "hand geometry" laws) | DS5, DS2 | As D05; produced only when needed (PRIV-08) | Never | Never |
| D08 | Segmentation masks | Yes | SC-risk (silhouette) | DS5, DS2 (occlusion texture) | Latest frame only (+ ≤ 2 s if the filter needs it) | Never | Never |
| D09 | Warm-loop aggregation window (per-frame body observations used for shape/scale) | Yes | Elevated | DS5 | Rolling ≤ 10 s of observations; aggregate statistics kept for the session | Never | Never |
| D10 | Per-frame skeleton and colliders (`BodyModel`) | Yes | Elevated | DS5, DS2 | Latest + ≤ 2 s history; session | Never | Never |
| D11 | Body mesh (`res:` resource; cached copy in browser) | Yes | SC-risk (3D body shape) | DS6, DS2 | Session | Never | Never (resource id and byte size only) |
| D12 | Body shape and scale parameters (shape coefficients, scale estimate) | Yes | SC-risk | DS5/DS6 | Session | Never | Never |
| D13 | Body measurement estimates (`Measurements`) | Yes | Elevated, SC-risk via health inference (LQ-03) | DS7, DS2 (displayed values), DS15 (only when revealed, PRIV-15) | Session | Never | Never (names/counts only, no values) |
| D14 | User-entered height (`userHeightCm`) | Yes | Elevated | DS7, DS2 (input element), DS12 risk | Session | Never (incl. browser autofill/session restore) | Never |
| D15 | Fit state (transforms, bones, deformed vertices, penetration metrics) | Yes (derived from body) | Elevated | DS2 | Per frame; cleared at session end | Never | Never (aggregate `simStepMs` timing allowed) |
| D16 | Size recommendation and size overrides (`sizeLabel`, `sizeConfidence`, `sizeBasis`, `sizeOverrides`) | Yes | Elevated (reveals body size) | DS2, DS5, DS15 (size label displayed) | Session | Never | Never |
| D17 | Product selection (`productIds`) and UI interaction events | Yes (behaviour within a session) | Normal | DS2, DS5 | Session | Never in PoC | Never per session (no analytics purpose defined) |
| D18 | Session identifiers and lifecycle metadata (`sessionId`, `sessionToken`, state, `createdAt`, `expiresAt`, `maxEndsAt`, end reason, `noticeVersion`; the `debugCapture` flag was removed in session-api 0.5.0) | Pseudonymous at most (random id; LQ-09) | Normal | DS5, DS2, DS8 | Session (RAM); id + lifecycle events in logs per D20 | Logs only (D20) | `sessionId`, state, reason, `noticeVersion`, durations: yes. `sessionToken`: never |
| D19 | Deletion receipt | Pseudonymous at most | Normal | DS2 (transient), DS8 (purge event) | Browser: until UI reset; log: as D20 | Logs only | Yes, as a purge event without values |
| D20 | Operational logs and timings (service + browser console) | Intended non-personal (LQ-09) | Normal | DS8 | 14 days rolling, ≤ 100 MB | Yes (log files, outside repo) | n/a |
| D21 | Stage status, health, diagnostics (`stage_status`, `/health`, tier) | No (enums only) | Normal | DS5, DS2, DS8 | Transient | Via logs | Yes (enums only) |
| D22 | *Removed by human decision 2026-11-08 (ADR-0008)*: formerly debug captures. No feature captures people's data (PRIV-29) | n/a | n/a | none | n/a | Never | Never |
| D23 | OS-level remanence copies of any of D01–D16 (page file, hibernation file, crash dumps, freed memory) | Yes | As the source | DS10 | Outside app control; mitigated per PRIV-32/33 | Possible (that is the risk) | n/a |
| D24 | Evidence captures (benchmark logs, screenshots, traces, videos) | No: synthetic or licensed sources only; never a real person captured by the project (PRIV-30) | As the content | DS11 (`evidence/`) | Repository policy | Yes (synthetic/licensed content only) | n/a |
| D25 | Test fixtures (synthetic or licensed only; no recordings of real people captured by the project) | Synthetic: No. Licensed dataset showing people: Yes, under its licence | As the content | DS11 (`tests/fixtures/`) | Synthetic: indefinite. Licensed: per licence | Yes | n/a |
| D26 | *Removed (ADR-0008)*: formerly study participant identity and participant-code key. No participant code linkable to a person exists; whether a signed consent form is needed and where it is kept outside the system is a legal question (LQ-10) | n/a | n/a | none | n/a | Never | Never |
| D27 | *Removed (ADR-0008)*: formerly captured imagery of study participants. No images are taken | n/a | n/a | none | n/a | Never | Never |
| D28 | Ground-truth "measure, compare, discard": the tester's tape measurements, stadiometer height and self-reported best-fit size (entered in the session) and the system's estimates; **output**: anonymous error numbers only (e.g. "waist: +2.1 cm", "size: match") | Inputs: Yes, during the session. Output: intended not personal, under the protocol's anonymity conditions (to confirm, LQ-10) | Inputs: Elevated, SC-risk (LQ-03) | Inputs: DS5/DS7, DS2 (memory). Output: DS11 (`evidence/`) | Inputs: the session (purged with it, R15). Output: persistent | Inputs: never. Output: yes | Never |
| D29 | Camera calibration files and calibration images | No, if no person is in view | Normal | Local files (calibration/) | Persistent | Yes | Yes |
| D30 | Product source images, GLBs, catalogue JSON, size charts | No (but see LQ-11 for human models in photos) | Normal (commercially confidential) | DS14, catalogue files, DS3 (cacheable) | Persistent | Yes | Yes |
| D31 | Camera device metadata (label, resolution, frame rate) | No (no serial numbers, per the calibration contract) | Normal | DS2, DS8, calibration files | Persistent | Yes | Yes |

**Counts** (after ADR-0008): 31 element IDs, of which D22, D26 and D27 are removed (28 active). 23 are personal or can be (D01–D19, D23, D24, D25, D28; D18/D19 are pseudonymous at most, D24/D25 are personal only when a licensed dataset shows people, and D28 only while its inputs are in memory). 2 are intended to be non-personal (D20, D21; LQ-09 asks whether log lines become personal in combination with store CCTV). 3 are not personal (D29–D31). **None of the personal elements is written to disk** except D23 (OS spill, outside app control, mitigated) and licensed content in D24/D25.
**SC-risk elements** (possible special-category or biometric data, LQ-02/LQ-03): D01, D02, D03, D05, D06, D07, D08, D11, D12, D13, D28 inputs (11). D13/D28 are flagged through health inference rather than biometrics.
**Elevated** (intimate, not obviously special-category): D09, D10, D14, D15, D16.

## 3. Element details

Each entry gives producer, purpose, lawful basis reference, location, retention, deletion trigger and method. "Session end" means any end trigger in [privacy-requirements.md PRIV-18](privacy-requirements.md#priv-18--one-purge-path-for-every-end-trigger): user End, idle timeout, maximum duration, start timeout, stream lost, operator, service shutdown.

### Live session: imagery

**D01 Raw camera frames (full resolution)**
- Producer: browser capture (`getUserMedia`), TB1. Consumer: renderer backdrop only.
- Purpose: the mirror image. Also the source of D03.
- Basis: LB-A in a session; LB-D in attract mode (LQ-05).
- Location: `<video>` element, decoder and GPU textures (DS1). Never leaves the browser process. Never read back at full resolution.
- Retention: overwritten every frame. Released at session end (UI reset). In attract mode the camera may stay open for display only (PRIV-11).
- Deletion: no copies exist beyond the decoder's frame pool; `VideoFrame` objects are `close()`d immediately after use; no `MediaRecorder`, `toBlob`, `toDataURL` or `captureStream` on customer video (PRIV-24).
- Disk: never. Logs: never.

**D02 Synchronised-mode ring buffer**
- Producer: browser renderer (only if B-4 selects synchronised display mode).
- Purpose: delay the backdrop to match overlay latency.
- Location: DS1, ≤ 6 `VideoFrame`/`ImageBitmap` objects (≈ 22 MB at 720p).
- Retention: rolling ≤ 6 frames. Allowed only during a session (PRIV-11 forbids it in attract mode).
- Deletion: each evicted frame is `close()`d; all are closed on session end.
- Disk: never. Logs: never.

**D03 Downscaled upload frames**
- Producer: browser frame grab + downscale. Consumer: perception in `mirror-service` (or a browser perception worker if B-1 overturns ADR-0001; then TB2 and DS4 are not crossed, but the same retention applies to the worker's buffer).
- Purpose: perception input. Downscaling is itself a minimisation control (PRIV-06).
- Location: browser readback buffer (DS1), WS binary message on loopback (TB2), service in-flight slots (DS4: at most one frame processing and one waiting, plus the message being received; `maxInFlight` ≤ 2; ADR-0007).
- Retention: until perception of that frame completes or it is dropped (`stale`, `busy`, `invalid`, `session_not_active`, `processing_error`). Hard cap 500 ms after receipt; a frame older than that is dropped. At a purge, a result computed from the frame after the purge started is discarded by the session-generation check and never published (ADR-0007).
- Deletion: the service drops its reference after perception and overwrites reusable buffers (PRIV-23); the browser reuses one readback buffer per in-flight slot and zero-fills it at session end.
- Disk: never (no exception, PRIV-29). Logs: never (blob id, byte length, shape and dtype are allowed).

### Live session: perception output

**D04 Person detections (`trackId`, `bbox`, `confidence`)**
- Producer: perception. Consumers: primary-person selection, positioning hints.
- Purpose: choose and keep the person being dressed; detect "no person" for idle timeout.
- Bystanders: non-primary persons are reduced to these three fields only (PRIV-07). `trackId` is a short-lived tracker index, never a cross-session identity.
- Location: DS5 (filter history), DS2 (latest `perception_frame`).
- Retention: rolling ≤ 2 s; session. Deletion: purge clears DS5; browser drops the last message.
- Disk: never. Logs: person count bucket only (0 / 1 / 2+), via `stage_status.reason`.

**D05 / D06 2D and 3D body landmarks**
- Producer: perception (pose model). Consumers: body reconstruction, renderer (alignment).
- Purpose: pose and anchor products. Face keypoints of the pose model (nose, eyes, ears, mouth) are kept only because head orientation and ear positions are needed for earrings and necklaces. **No face-mesh or face-landmarker model** (PRIV-05).
- Basis: LB-A. SC-risk: body and face-adjacent geometry (LQ-02). No identification purpose and no technical capability for it is to be built (PRIV-04).
- Location: DS5 (temporal filter, ≤ 2 s), DS2 (latest frame).
- Retention: rolling ≤ 2 s; session. Deletion: purge; browser clears on end.
- Disk: never. Logs: never (landmark counts allowed).

**D07 Hand landmarks**
- Producer: perception (hand model). Consumer: jewellery fitting (rings, bracelets, watches).
- Purpose: hand-worn product placement only. Run only when such a product is selected (PRIV-08).
- SC-risk: some US state laws name "hand geometry" as a biometric identifier regardless of purpose (LQ-02).
- Location, retention, deletion, disk, logs: as D05.

**D08 Segmentation masks**
- Producer: perception. Consumer: renderer occlusion.
- Purpose: occlusion of products by the body (e.g. arms in front of a garment).
- Note: person-segmentation models can segment bystanders. Where the model allows, the mask is restricted to the primary person's region (PRIV-07); otherwise this is a recorded limitation.
- Location: DS5 (latest, plus filter history if B-1 needs it, ≤ 2 s), DS2 (occlusion texture).
- Retention: latest frame; session. Deletion: purge; browser deletes the WebGL texture and zero-fills the upload buffer on end.
- Disk: never. Logs: never (width, height, encoding, byte length allowed).

### Live session: body and measurement

**D09 Warm-loop aggregation window**
- Producer: body reconstruction (warm loop). Purpose: robust shape/scale estimation over many frames.
- Minimisation: keeps per-frame *observations* (landmark sets, not frames or masks), at most 10 s; long-lived state is reduced to running aggregate statistics.
- Location: DS5. Retention: rolling ≤ 10 s; aggregates for the session. Deletion: purge.
- Disk: never. Logs: never (frame count allowed).
- B-2 may need a longer window. Any change goes through the Privacy Engineer and the retention schedule (PRIV-17).

**D10 Per-frame skeleton and colliders**
- Producer: body reconstruction (hot loop). Consumers: fitting/physics, renderer.
- Location: DS5, DS2. Retention: latest + ≤ 2 s; session. Deletion: purge; browser clears.
- Disk: never. Logs: never (joint count, `trackingState` enum allowed).

**D11 Body mesh**
- Producer: body reconstruction. Consumers: renderer (occluder), fitting.
- SC-risk: a 3D model of the person's body shape.
- Location: DS6 (`res:` resource in service RAM), DS2 (fetched copy, Three.js `BufferGeometry`). Served `Cache-Control: no-store` so DS3 never holds it (PRIV-25).
- Retention: session. Deletion: service purge deletes the resource (later fetches get 401, because the session token dies with the purge); browser calls `geometry.dispose()`, drops typed arrays and zero-fills them (PRIV-20).
- Disk: never. Logs: never (resource id, version, vertex/face counts, byte length allowed).

**D12 Body shape and scale parameters**
- Producer: body reconstruction (warm loop). Purpose: produce D11 and D13.
- Location: DS5/DS6. Retention: session. Deletion: purge.
- Disk: never. Logs: never (the `scale.metric` boolean and `scale.method` enum are allowed).

**D13 Body measurement estimates**
- Producer: measurement (warm loop). Consumers: size selection (browser), UI.
- Purpose: size recommendation. Displaying numbers is secondary and hidden by default (PRIV-15).
- SC-risk: girths and shape can support inferences about health, pregnancy or weight (LQ-03). Values are estimates with uncertainty, never presented as exact.
- Location: DS7, DS2 (displayed values, DOM text). Served `no-store`.
- Retention: session. Deletion: purge; browser clears state and DOM.
- Disk: never. Logs: never (measurement names, count and `status` enum allowed).

**D14 User-entered height**
- Producer: the customer (optional input). Consumer: scale recovery.
- Location: DS7, the browser input control (DS2). **DS12 risk**: Chromium autofill and session restore can persist typed form values; prevented by PRIV-26.
- Retention: session. Deletion: purge; input control reset.
- Disk: never. Logs: never. Must not be echoed in validation errors (PRIV-27).

**D15 Fit state**
- Producer: fitting/physics in the browser (never sent to the service, ADR-0001).
- Location: DS2 (`mem:` buffers, physics worker). Retention: per frame; session. Deletion: browser clears on end, including the physics worker's buffers.
- Disk: never. Logs: never (aggregate frame-cost timings allowed).

**D16 Size recommendation and overrides**
- Producer: size selection (browser) from D13 + catalogue size chart; overrides from the customer (`PUT /selection`).
- Location: DS2, DS5 (selection in service session state). Retention: session. Deletion: purge; browser clears.
- Disk: never. Logs: never (a size label reveals body size).

**D17 Product selection and interaction events**
- Location: DS2, DS5. Retention: session. Disk: never in the PoC. Logs: never per session.
- Since ADR-0007 the browser reports interaction facts to the service in stream `heartbeat` messages: `interaction` (a touch since the previous heartbeat, no position or target), `prompt` (which end prompt was on screen) and `promptAnswered` (Continue tapped). They feed the service-owned timers R3/R4 only. The service keeps only the latest values and the time of the last interaction (DS5), never a history; they are deleted by the purge (`user_inputs`) and not logged per message (only the resulting state transitions are, PRIV-27). Selection is bounded: at most 10 product ids and 10 size overrides (session-api 0.4.0).
- Any future "popular products" analytics is a new purpose and needs a privacy review (PRIV-09), and must be aggregate-only.

### Session metadata, logs and diagnostics

**D18 Session identifiers and lifecycle metadata**
- `sessionId`: random, unguessable, not derived from any customer attribute (Session API). Not linkable to a person by itself; linkable in combination with store CCTV and a wall-clock time (LQ-09).
- `sessionToken`: a bearer credential (≥ 256 bits) returned only in the `POST /sessions` response; carried as `Authorization: Bearer` on every `/sessions/{sessionId}/**` request and as the `vtm.auth.<token>` WebSocket subprotocol on the stream; never in a `GET` response, a URL or a log; invalid after purge (SEC-05, PRIV-18, PRIV-27).
- `noticeVersion` (required in `CreateSessionRequest` since session-api 0.3.0): records which notice text the customer saw before Start; supports demonstrating consent without storing personal data (PRIV-12).
- `debugCapture`: *removed* (session-api 0.5.0, ADR-0008); debug capture no longer exists, so there is no flag and no indicator (PRIV-14, PRIV-29).
- Lifecycle state sent to the browser (ADR-0007): the stream message `session_state` (`state`, `expiresAt`, `maxEndsAt`, `pending`, `deadline`); no customer-derived values. The service also keeps an internal session generation counter for the purge.
- Location: DS5, DS2; lifecycle events in DS8. Retention: RAM for the session; log events per D20.

**D19 Deletion receipt**
- Produced by the service on purge (scope `mirror-service`): `sessionId`, `deletedAt`, `reason` (`EndReason`), `categories` (never `logs`) and `verified`. There is no `retained` field (removed in session-common 0.2.0, ADR-0008: nothing of a session is kept). Not persisted by the service.
- Since ADR-0007: exactly one receipt per purge, defined in `session-common.schema.json` (0.1.0, now 0.2.0). It reaches the browser (DS2, transient) in the `DELETE` 200 body and/or in the stream message `session_ended`; with `stream_lost` or no stream it exists only as the `session_purged` log event. "mirror-service" means the service's process tree (including the warm-loop child process). Shown to nobody by default; the browser shows the customer message defined in PRIV-21 only after its own clear has also completed. Semantics in PRIV-21.

**D20 Operational logs and timings**
- Producers: `mirror-service` (application + Uvicorn access log), browser console.
- Content: allow-listed fields only (PRIV-27). No payloads, blobs, landmark/measurement/mesh values, size labels, height, tokens or request bodies.
- Location: DS8, a local log directory outside the repository. Browser console output is not persisted (the kiosk must not run with Chromium disk logging enabled).
- Retention: 14 days rolling, ≤ 100 MB total (PRIV-28). Deletion: rotation job deletes older files.

**D21 Stage status, health, diagnostics**: enums and counts only (`status`, `kind`, `reason`, `tier`). `detail` text must not contain customer-derived values (already in the contract).

### Operator, test and study data

**D22 Debug captures**: *removed by human decision 2026-11-08 ([ADR-0008](../decisions/0008-no-storage-of-peoples-data.md))*. Debug capture, its store DS9 and the receipt field that listed it no longer exist. No feature saves images or other data of people (PRIV-29).

**D23 OS-level remanence copies**
- Not a data element the app creates, but a location every RAM-held element can reach: page file (`pagefile.sys`), hibernation file (`hiberfil.sys`), Windows Error Reporting dumps, Chromium crash dumps, GPU driver dumps, and freed-but-not-overwritten memory.
- Mitigations and their limits: PRIV-23, PRIV-32, PRIV-33. On power loss RAM contents are gone, but page-file fragments on an unencrypted disk can survive (LQ-13).

**D24 Evidence captures**
- Default: produced from fixtures and synthetic data only, so not personal (PRIV-30).
- Playwright traces, screenshots and videos must come from fixture-driven runs. **No capture showing a real person captured by the project is ever made or kept**, not even with consent (ADR-0008, PRIV-29, PRIV-30). Ground-truth evidence contains only anonymous error numbers (D28).

**D25 Test fixtures**
- Synthetic or licensed only (PRIV-30). Licensed datasets that show people are used under their licence and recorded in the technology register. **No recordings of real people captured by the project**, not even with consent, and no artefacts derived from them (ADR-0008). Every folder has `PROVENANCE.md` stating synthetic (generator) or licensed (source, licence).

**D26–D28 Ground-truth data ("measure, compare, discard", rewritten 2026-11-08 by ADR-0008)**
- D26 (participant identity and code key) and D27 (participant imagery) are **removed**: no participant code linkable to a person exists and no images are taken.
- D28: in a consented session the tester's tape measurements, stadiometer height and self-reported best-fit size are entered on the mirror and compared **live in memory** with the system's estimates. Inputs and estimates are purged with the session (R15). **Only anonymous error numbers are kept** (signed difference per measurement name, e.g. "waist: +2.1 cm", and "size: match / one up / one down"), with no images, names, participant codes linkable to people, absolute body values, or timestamps finer than the day.
- Purpose: validate measurement and size-recommendation accuracy (poc-targets accuracy rows). Basis: LB-C. Procedure and anonymity conditions in the [consent protocol](ground-truth-consent-protocol.md) (DRAFT, needs human approval before use, PRIV-31).
- Withdrawal: during the session, End discards everything. Afterwards the error numbers cannot be linked to the tester, so there is nothing to delete (R17).
- "Anonymous" is a claim to prove, not a label: the protocol requires results to be pooled across testers, unordered and without session times, and Legal confirms the standard (LQ-10).

### Not personal

**D29 Camera calibration**: not personal provided calibration images contain no people (existing contract rule). If a calibration image accidentally contains a person, delete it and recapture.
**D30 Product images, GLBs, catalogue, size charts**: not customer data. Product photos showing human models are personal data of those models and need image rights/releases (LQ-11); prefer flat-lay or mannequin photography. GLBs are cacheable (DS3).
**D31 Camera device metadata**: label, resolution and frame rate only; no serial numbers.

## 4. Where each data store's contents come from

| Store | Elements | Max lifetime of customer data | Requirement |
|---|---|---|---|
| DS1 Browser memory: video, ring buffer, readback buffers | D01, D02, D03 | Rolling (≤ 6 frames); cleared at session end | PRIV-11, PRIV-20, PRIV-24 |
| DS2 Browser memory: derived data | D04–D08, D10, D11, D13–D19 | Session; cleared ≤ 1 s after an end signal | PRIV-20 |
| DS3 Browser HTTP cache | none (D30 only) | n/a: `no-store` on all `/sessions/**` | PRIV-25 |
| DS4 Service in-flight frames | D03 | ≤ 500 ms | PRIV-19 |
| DS5 Service session state and history | D04–D10, D12, D16–D18 | Rolling ≤ 2 s / ≤ 10 s; session | PRIV-18, PRIV-19 |
| DS6 Service resource store | D11, D12 | Session | PRIV-18 |
| DS7 Service measurements | D13, D14 | Session | PRIV-18 |
| DS8 Logs | D18–D21 (allow-listed fields only) | 14 days | PRIV-27, PRIV-28 |
| DS9 *Removed (ADR-0008)*: formerly debug capture | none | n/a | PRIV-29 |
| DS10 OS spill | D23 (copies of DS1–DS7) | Outside app control | PRIV-32, PRIV-33 |
| DS11 `evidence/`, `tests/fixtures/` | D24, D25 (synthetic or licensed only), D28 output (anonymous error numbers only) | Repository policy; no project-captured data of people | PRIV-30, PRIV-31 |
| DS12 Browser profile persistent stores | none permitted | n/a | PRIV-24, PRIV-26 |
| DS13 *Removed (ADR-0008)*: formerly the ground-truth study store | none | n/a | PRIV-31 |
| DS14 Product source images | D30 | Persistent | LQ-11 |
| DS15 Screen content and any capture of it | D01, D02 (mirrored video); rendered product overlays (derived from D10, D15); D13 only when revealed; D16 size label | Live only; **no capture path permitted** (screenshot, Game Bar, Recall, remote view) | PRIV-15, PRIV-24; SEC-12, SEC-13, SEC-14, SEC-23 (threat T-43) |

## 5. Data flows crossing a boundary

| Flow | Boundary | Data | Allowed? | Control |
|---|---|---|---|---|
| Camera → browser | TB1 | D01 | Yes | Browser is the only runtime camera client |
| Browser → service | TB2 | D03, D14, D16, D17, D18 | Yes, session only | No frames without an active session; `sessionToken` on every session request and the stream (SEC-05); Origin/Host checks (A-3) |
| Service → browser | TB2 | D04–D13, D18, D19, D21 | Yes, session only | `no-store`; session-scoped resources |
| Service → filesystem | TB3 | D20 (allow-listed, non-personal) only; **never** people's data | Restricted | PRIV-27, PRIV-29 |
| Anything → network | TB6 | **Nothing customer-derived, ever** | **No** | PRIV-01, PRIV-02, PRIV-03, PRIV-35 |
| Operator → debug/evidence | TB7 | D24 (synthetic or licensed only) | Restricted; no data of people | PRIV-29, PRIV-30 |
| Ground-truth session → evidence | TB7 | D28 output only (anonymous error numbers) | Consent and approved protocol only | PRIV-31, consent protocol |
| Screen → people nearby | DS15 (physical) | D01/D02 video, D13, D16 on display | Minimised | PRIV-15 (numbers hidden by default) |
| Screen → capture (screenshot, Game Bar, Recall, remote-support view) | DS15 | Anything on display | **No** | SEC-12, SEC-13, SEC-14, SEC-23; threat T-43 |

Any new flow (a new field, store, export such as a QR code to a phone, analytics, remote support access) needs a privacy review and an entry here before it is built (PRIV-09).

## 6. Change log
- 2026-11-08: A-12, Privacy Engineer, applying the binding human decision that people's data is never stored ([ADR-0008](../decisions/0008-no-storage-of-peoples-data.md)): D22, D26, D27, DS9 and DS13 removed (IDs kept as "removed"); D03, D05–D08, D10, D11 lose the "except D22" disk exception; D18 loses the `debugCapture` flag; D19 loses `retained`; D24, D25 synthetic or licensed only; D28 rewritten as "measure, compare, discard" with anonymous error numbers only; LB-C, counts, store table and flows updated. Every change is stricter.
- 2026-11-08: first version (A-4), Privacy Engineer.
- 2026-11-08: A-9 alignment with overview § 11, the threat model and session-api 0.3.0 / ADR-0006, Privacy Engineer: store note now DS1–DS15 (DS12–DS14 adopted, DS15 added with store mapping and a capture flow); DS15 added to D01, D02, D13, D16; the earlier stream-token name replaced by `sessionToken` (D18) with v0.3 semantics; `debugCapture` read-only flag and required `noticeVersion` (D18, D22); receipt fields (D19); post-purge fetches get 401 (D11); token named as a TB2 control.
- 2026-11-08: aligned to ADR-0007 by the Software Architect under A-10; Privacy Engineer to review. D03: DS4 bound is one processing plus one waiting frame (was "≤ `maxInFlight` + 1"), drop reason `processing_error`, late results discarded by session generation; the 500 ms hard cap is unchanged. D17: heartbeat interaction facts (booleans and enums, latest value only, not logged per message) and Selection bounds. D18: `session_state` message and the internal generation counter. D19: one receipt per purge, delivered by `DELETE` and `session_ended`, defined in session-common 0.1.0, scope = service process tree. No retention value changed.
