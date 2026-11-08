# Privacy Requirements — Virtual Try-On Mirror PoC

- **Status**: Proposed (Phase A, task A-4). Awaiting human approval at the Phase A exit gate. Legal questions (LQ-nn, § 4) need human/legal review before any public demo.
- **Date**: 2026-11-08 · **Owner**: Privacy Engineer
- **Data elements**: [data-inventory.md](data-inventory.md) (D01–D31, stores DS1–DS15) · **Study protocol**: [ground-truth-consent-protocol.md](ground-truth-consent-protocol.md) (DRAFT)
- **Traceability**: implements the REQUIRED privacy rows of [poc-targets.md](../poc-targets.md#privacy--security-targets) and the A-4 hooks in [overview.md § 8 and § 11](../overview.md#11-security--privacy-boundaries--to-be-completed-by-a-3--a-4) and the [Session API](../../../contracts/session-api.openapi.yaml). Contract references follow session-api 0.3.0 and stream-envelope 0.2.0 ([ADR-0006](../decisions/0006-contract-changes-v0-3.md), Proposed until the Phase A gate). *Update 2026-11-08 (A-10)*: PRIV-17, PRIV-18, PRIV-20 and PRIV-21 now follow session-api 0.4.0, stream-envelope 0.3.0 and session-common 0.1.0 ([ADR-0007](../decisions/0007-session-lifecycle-and-stream-v0-4.md), Accepted). *Update 2026-11-08 (A-11/A-12)*: contracts are now session-api 0.5.0, stream-envelope 0.4.0 and session-common 0.2.0 ([ADR-0008](../decisions/0008-no-storage-of-peoples-data.md)).
- **Binding human decisions (2026-11-08)**: (1) **people's data is never stored anywhere** (frames, landmarks, masks, meshes, measurements, fit state): temporary and session-only, never written to disk, logs, evidence, browser storage or any study store, never reused, not even locally or for consenting testers ([ADR-0008](../decisions/0008-no-storage-of-peoples-data.md)); debug capture is removed and PRIV-29 is rewritten as "no feature exists that saves images or other data of people"; (2) the PoC machine is the dev laptop and PoC demos are **internal only** (team and consenting testers); requirements that say "before any public demo" apply to a future public deployment; (3) MediaPipe's anonymous usage metrics are allowed (G36, PRIV-03); (4) the G39 telemetry controls are PoC-must (PRIV-03).

> **Honesty note.** Nothing here is implemented or tested. Every "Verify" line is a **planned** verification; until it is executed with evidence the requirement's status is **NOT TESTED**. This is a GDPR-grade engineering baseline for a jurisdiction that is **not yet confirmed**. It is not legal advice.

## 1. Conventions

**Priority**
- **PoC-must**: required before the Phase C exit gate (walking skeleton) unless the requirement says "before any public demo".
- **PoC-should**: expected in the PoC; a gap must be recorded as an open issue at the gate, not silently dropped.
- **Commercial-later**: required before any commercial or unattended deployment; not blocking for the PoC.

**Verification methods**: `Unit` (pytest / Vitest), `Contract` (C-0 schema tests), `E2E` (Playwright against the real service with a fixture video source), `Static` (lint/grep in CI), `Inspection` (documented review with a checklist), `Config audit` (scripted check of OS/browser settings on the mirror machine), `Egress` (packet capture, PRIV-34), `Canary` (a session run with a unique marker value, e.g. `userHeightCm = 173.21` and a marker product id, followed by a search of logs, browser profile, `%TEMP%` and the service directory for the marker).

**Owners** are the project agents in `.claude/agents/`. "Human" means the project owner or operator; "Legal" means the human's legal adviser.

## 2. Requirements index

| ID | Requirement | Priority | Owner |
|---|---|---|---|
| [PRIV-01](#priv-01--no-external-transmission) | No customer-derived data leaves the machine | PoC-must | Backend Architect, Frontend Developer |
| [PRIV-02](#priv-02--runs-with-the-network-disabled) | Runtime works with the network disabled | PoC-must | Backend Architect, Frontend Developer |
| [PRIV-03](#priv-03--telemetry-and-crash-upload-off) | Browser, library and OS telemetry/crash upload off; G39 runtime controls; G36 MediaPipe-metrics exception | PoC-must (browser, libraries); Commercial-later (full OS) | Security Architect |
| [PRIV-04](#priv-04--no-identification-or-profiling-inference) | No identification, re-identification or demographic/emotion inference | PoC-must | Human Perception Engineer |
| [PRIV-05](#priv-05--no-face-model-limited-face-keypoints) | No face model; face-adjacent keypoints limited | PoC-must | Human Perception Engineer |
| [PRIV-06](#priv-06--process-downscaled-frames-only) | Process downscaled frames only | PoC-must | Frontend Developer, Human Perception Engineer |
| [PRIV-07](#priv-07--bystander-minimisation) | Bystanders reduced to detection boxes | PoC-must | Human Perception Engineer |
| [PRIV-08](#priv-08--purpose-gated-perception) | Hands/segmentation only when needed | PoC-should | Human Perception Engineer |
| [PRIV-09](#priv-09--privacy-review-of-new-data) | Privacy review for new fields, stores and flows | PoC-must | Software Architect, Privacy Engineer |
| [PRIV-10](#priv-10--session-starts-only-on-explicit-user-action) | Session starts only on explicit user action | PoC-must | Frontend Developer |
| [PRIV-11](#priv-11--attract-mode-does-no-processing) | Attract/idle mode does no processing | PoC-must | Frontend Developer, XR Immersive Developer |
| [PRIV-12](#priv-12--notice-before-start-enforced-by-noticeversion) | Notice before start, enforced by `noticeVersion` | PoC-must | Frontend Developer, Backend Architect |
| [PRIV-13](#priv-13--in-store-signage) | In-store signage | PoC-must before any public demo | Human |
| [PRIV-14](#priv-14--processing-indicator-and-always-available-end) | Processing indicator and always-available End | PoC-must | Frontend Developer |
| [PRIV-15](#priv-15--discreet-display-and-person-change-handling) | Numbers hidden by default; person-change handling | PoC-must | Frontend Developer |
| [PRIV-16](#priv-16--children-and-vulnerable-users) | Children and vulnerable users | PoC-must before any public demo (staffing rule); Commercial-later (policy) | Human, Legal |
| [PRIV-17](#priv-17--retention-schedule-enforced-by-timers) | Retention schedule enforced by timers | PoC-must | Backend Architect, Frontend Developer |
| [PRIV-18](#priv-18--one-purge-path-for-every-end-trigger) | One purge path for every end trigger | PoC-must | Backend Architect |
| [PRIV-19](#priv-19--bounded-in-session-history) | Bounded in-session history | PoC-must | Backend Architect, Human Perception, Body Reconstruction |
| [PRIV-20](#priv-20--browser-clears-its-own-copies) | Browser clears its own copies | PoC-must | Frontend Developer, XR Immersive, Fitting & Physics |
| [PRIV-21](#priv-21--deletion-receipt-semantics) | Deletion receipt semantics | PoC-must | Backend Architect |
| [PRIV-22](#priv-22--crash-restart-and-power-loss) | Crash, restart and power-loss behaviour | PoC-must | Backend Architect, Frontend Developer |
| [PRIV-23](#priv-23--best-effort-overwrite-and-honest-deletion-claims) | Best-effort overwrite; honest deletion claims | PoC-should | Backend Architect, Frontend Developer |
| [PRIV-24](#priv-24--no-persistent-browser-storage-or-recording-apis) | No persistent browser storage or recording APIs | PoC-must | Frontend Developer |
| [PRIV-25](#priv-25--no-store-caching-and-content-security-policy) | `no-store` on `/sessions/**`; CSP | PoC-must | Backend Architect, Security Architect |
| [PRIV-26](#priv-26--kiosk-browser-profile) | Kiosk browser profile: no autofill, no session restore | PoC-must; Commercial-later (ephemeral profile) | Security Architect, Frontend Developer |
| [PRIV-27](#priv-27--logging-allow-list) | Logging allow-list; never payloads | PoC-must | Backend Architect, Frontend Developer |
| [PRIV-28](#priv-28--log-retention-and-location) | Log retention and location | PoC-must | Backend Architect |
| [PRIV-29](#priv-29--no-feature-saves-data-of-people) | **No feature exists that saves images or other data of people** (replaces debug capture controls, ADR-0008) | PoC-must | Backend Architect, Frontend Developer, Security Architect |
| [PRIV-30](#priv-30--evidence-and-fixture-rules) | Evidence and fixture rules: synthetic or licensed data only | PoC-must | Evidence Collector, Test Automation Engineer |
| [PRIV-31](#priv-31--ground-truth-collection-only-under-an-approved-protocol) | Ground-truth checks only under an approved "measure, compare, discard" protocol | PoC-must | Human, Body Reconstruction & Measurement Engineer |
| [PRIV-32](#priv-32--crash-dumps-and-hibernation) | Crash dumps and hibernation off | PoC-must before any public demo | Security Architect, Human |
| [PRIV-33](#priv-33--page-file-and-disk-encryption) | Page file clearing and disk encryption | PoC-should; Commercial-later (must) | Security Architect, Human |
| [PRIV-34](#priv-34--egress-verification) | Egress verification in Phase E | PoC-must | Privacy Engineer, Evidence Collector |
| [PRIV-35](#priv-35--data-subject-rights-in-a-session-only-design) | Data subject rights in a session-only design | PoC-must | Privacy Engineer, Frontend Developer |
| [PRIV-36](#priv-36--dpia-and-legal-review-before-public-exposure) | DPIA and legal review before public exposure | PoC-must before any public demo | Privacy Engineer, Human, Legal |
| [PRIV-37](#priv-37--automated-privacy-regression-checks) | Automated privacy regression checks in CI | PoC-should; Commercial-later (must) | Test Automation Engineer |

## 3. Requirements

### A. No external transmission

#### PRIV-01 — No external transmission
- **Priority**: PoC-must (hard constraint, poc-targets REQUIRED row).
- **Requirement**: No customer-derived data (D01–D19) is sent off the machine by any process, in any form, including to AI/cloud APIs, CDNs, crash reporters, update services or remote support tools. The frontend loads every script, style, font, model and asset from the service's own origin. The service makes no outbound network connections at runtime. Product assets use same-origin `/assets/<file>` only (already schema-enforced).
- **Verify**: `Static`: CI check that the service's runtime dependency set contains no HTTP client used outside tests, and that the frontend bundle references no absolute external URLs. `E2E`: assert the page's Resource Timing entries are all same-origin. `Egress` (PRIV-34). CSP blocks any external fetch (PRIV-25).
- **Owner**: Backend Architect (service), Frontend Developer (bundle). Verified by Privacy Engineer in Phase E.

#### PRIV-02 — Runs with the network disabled
- **Priority**: PoC-must.
- **Requirement**: Service start, model warm-up, session start/end and try-on all work with every network adapter disabled. No model, weight or font is fetched at runtime; everything is present locally before the service starts.
- **Verify**: `E2E` run with the network adapters disabled (or outbound blocked by firewall for the service and browser executables) on the mirror machine; session completes and `/health` is `ok`.
- **Owner**: Backend Architect, Frontend Developer.

#### PRIV-03 — Telemetry and crash upload off
- **Priority**: PoC-must for the kiosk browser and project libraries; Commercial-later for full OS telemetry minimisation.
- **Requirement**: The kiosk browser runs with usage/metrics reporting, crash upload, spell-check service, translation, search suggestions, safe-browsing lookups and sync disabled by enterprise policy. Each Phase B library is checked for runtime network behaviour (telemetry, auto-download) before adoption, and the result is recorded in the technology register. Windows Error Reporting upload is disabled for the service and browser processes.
- **Runtime telemetry controls** (gate item G39, approved 2026-11-08; PoC-must; also [SEC-38](../threat-model.md#71-poc-must)):
  1. **ONNX Runtime**: telemetry is disabled at service start-up, before any model is loaded or any session exists, through the API's disable-telemetry call (Python `onnxruntime.disable_telemetry_events()`; the exact name is confirmed against the pinned version in B-1). `ORT_DISABLE_TELEMETRY=1` is also set, but it is not enough on its own: on Windows the official builds log through TraceLogging/**ETW**, which that variable does not switch off, and a minimal initialisation event may still be emitted. ETW events leave the machine only through the Windows diagnostic-data pipeline, which Home cannot turn below "Required", so they are covered by the OS settings, the disconnected sessions (SEC-18) and the egress test (PRIV-34). Whether the PyPI wheel counts as an "official build" is not documented; treat it as one.
  2. **Hugging Face Hub**: `HF_HUB_OFFLINE=1` is set for the service and every offline tool (TripoSR, dino-vitb16 and any other Hub model); weights are pre-provisioned and hash-checked (SEC-20). No runtime download.
  3. **rembg**: used only offline, with an explicitly pinned, permissively licensed, pre-provisioned model (for example `u2net` or `isnet-general-use`, Apache-2.0; never the default `bria-rmbg`, which is non-commercial), with checksum verification left on (`MODEL_CHECKSUM_DISABLED` never set), and **never** with a cloud backend (`withoutbg`, `atlascloud`) or a remote-model option.
  4. **OpenTelemetry**: no OpenTelemetry SDK or exporter is installed. FastAPI's `opentelemetry-api` dependency alone is allowed (API only).
  5. **npm**: the project `.npmrc` sets `ignore-scripts=true` and `update-notifier=false`; this is a **C-1 requirement** (reviewed install-script exceptions only, SEC-19).
- **G36 exception: MediaPipe usage metrics** (human decision 2026-11-08). MediaPipe's **anonymous usage metrics** (documented as SDK usage, inference counts, hardware metrics, app id and host system; input frames are documented as never sent) are **allowed**, because they contain no people's data. **People's data never leaves the machine**: PRIV-01 has no exception. Conditions: (a) MediaPipe's terms make the deployer responsible for obtaining users' informed consent for Google's processing of these metrics, so this is part of the legal review (LQ-16, task-board item PD-1) and the **internal-tester notice says so** (PRIV-12); (b) sessions with real people still run with the network disconnected (SEC-18, G11), so no metrics are sent during them; (c) B-1 records which MediaPipe endpoints are contacted, and the E-2 egress test (PRIV-34) shows that nothing derived from people leaves the machine; (d) the A-7 claim that the metrics include "general characteristics of processed media" was **not** found on the privacy notice at the 2026-11-08 spot check; if B-1 shows the metrics carry anything derived from frames beyond aggregate counts, this exception lapses and the human decides again.
- **Verify**: `Config audit` of the applied browser policies (`edge://policy` or `chrome://policy` export) and WER settings. `Inspection` of each library adoption ADR. `Static` (C-1): the service start-up calls the ONNX Runtime disable function before the first session is created; the service and tool launch environments set `HF_HUB_OFFLINE=1`; the lock files contain no `opentelemetry-sdk` or `opentelemetry-exporter-*`; `.npmrc` contains `ignore-scripts=true` and `update-notifier=false`; rembg configuration names a pinned permissive model and no cloud backend. `Egress` attributes any remaining OS traffic and records MediaPipe endpoints (B-1, E-2).
- **Owner**: Security Architect (policy set, A-3), specialists for their libraries.

### B. Data minimisation

#### PRIV-04 — No identification or profiling inference
- **Priority**: PoC-must.
- **Requirement**: The system does not identify, verify or recognise people, and does not re-identify a person across sessions. It computes no face embeddings, person re-identification features, gait signatures, or inferences of age, gender, ethnicity, emotion, health or attractiveness. `trackId` is a within-session tracker index that resets every session. Any proposal to add such a capability is out of scope for the PoC and needs a new DPIA and legal review.
- **Verify**: `Inspection` of the perception and reconstruction model lists against the technology register. `Contract`: no contract field exists for identity or demographic attributes (C-0 checks that schemas do not gain such fields without PRIV-09 review). `Unit`: `trackId` starts at 0 in each new session.
- **Owner**: Human Perception Engineer; Body Reconstruction & Measurement Engineer.

#### PRIV-05 — No face model, limited face keypoints
- **Priority**: PoC-must.
- **Requirement**: No face-detection, face-mesh or face-landmarker model runs at runtime (the technology register lists MediaPipe Face Landmarker as a candidate; it is not permitted without a privacy review under PRIV-09). The only face-adjacent data are the keypoints built into the pose model (nose, eyes, ears, mouth), used for head orientation and earring/necklace anchoring. No face crop, face image or face keypoint is persisted (no exception: PRIV-29).
- **Verify**: `Inspection` of the B-1 ADR and the service's model manifest. `Unit`: the perception stage's model list at start-up matches an allow-list.
- **Owner**: Human Perception Engineer.

#### PRIV-06 — Process downscaled frames only
- **Priority**: PoC-must.
- **Requirement**: Only a downscaled copy (long edge ≤ 640 px unless the B-1 ADR justifies more, and never the full capture resolution if that is higher) is read back and passed to perception. Full-resolution frames never leave the browser's display path. `GRAY8`/`RGB8` packing is preferred where accuracy allows (B-6).
- **Verify**: `Unit` (service): frames whose `width`/`height` exceed the configured `processWidth`/`processHeight` are rejected with `frame_dropped{invalid}`. `E2E`: `hello_ack.processWidth` ≤ cap.
- **Owner**: Frontend Developer (capture), Human Perception Engineer (sets the size).

#### PRIV-07 — Bystander minimisation
- **Priority**: PoC-must.
- **Requirement**: Only the primary person (the one who started the session) receives landmarks, hands, segmentation, body model, mesh and measurements. For every non-primary person, `PerceptionFrame.persons[]` carries only `trackId`, `bbox` and `confidence`; pose, hands and segmentation are omitted and are not computed where the model allows it. Where a segmentation model cannot exclude bystanders, the mask is cropped to the primary person's bounding region and the limitation is recorded in the B-1 ADR.
- **Verify**: `Contract`/`Unit` (C-0): for every fixture with several people, non-primary persons have no `pose2d`, `pose3d`, `hands` or `segmentation`. Fixture: synthetic two-person clip.
- **Owner**: Human Perception Engineer.

#### PRIV-08 — Purpose-gated perception
- **Priority**: PoC-should.
- **Requirement**: Hand landmarks run only while a hand-worn product (ring, bracelet, watch) is selected. Segmentation runs only while a product needs occlusion. Measurements are computed only after the user has chosen a product with a size chart or asked for a size.
- **Verify**: `Unit`: with a necklace-only selection, `persons[].hands` is absent and the hands model is not invoked (call counter on the mock/live source).
- **Owner**: Human Perception Engineer; Body Reconstruction & Measurement Engineer (measurement trigger).

#### PRIV-09 — Privacy review of new data
- **Priority**: PoC-must (process).
- **Requirement**: Adding a customer-derived contract field, a data store, a persisted file, a log field, an export (e.g. QR code or email of results), analytics, a third-party library with network access, or remote access to the machine requires Privacy Engineer review and an update to [data-inventory.md](data-inventory.md) before the change merges. The contract-change flow in [orchestration.md](../../agents/orchestration.md) includes this review.
- **Verify**: `Inspection` at each phase gate: the inventory matches the contracts and stores in the code (Reality Checker).
- **Owner**: Software Architect (flow), Privacy Engineer (review).

### C. Session start, notice and display

#### PRIV-10 — Session starts only on explicit user action
- **Priority**: PoC-must. **Confirms the architect's proposal.**
- **Requirement**: `POST /sessions` is sent only from a user's tap on the Start control after the notice (PRIV-12) is on screen. Presence detection, a timer or the operator UI never starts a customer session. Frames sent without an active session are dropped (`frame_dropped{session_not_active}`), as the contract already states.
- **Verify**: `E2E`: with a person present in the fixture video and no tap for 60 s, the service receives no `POST /sessions` and no frames (service request counter, WS connection count 0). `Unit` (service): frames on a non-active session are dropped and not processed.
- **Owner**: Frontend Developer; Backend Architect (service guard).

#### PRIV-11 — Attract mode does no processing
- **Priority**: PoC-must. **Confirms the architect's proposal and amends it** (two additions: no browser-side processing either, and a configurable camera display mode).
- **Requirement**: In Idle/attract mode:
  1. no frame is read back (no `copyTo`, `getImageData`, `readPixels`, `createImageBitmap` of camera frames), no frame is uploaded, and no perception runs anywhere, including in a browser worker (relevant if B-1 moves perception into the browser);
  2. no ring buffer (D02) and no recording exist;
  3. the camera display is controlled by an operator setting `attractCamera` with values `off` (static attract content, camera stopped), `live` (plain mirror video, display only), or `blurred` (display-only, strongly blurred). **Proposed PoC default: `live`** for staffed demos with signage (PRIV-13), because the plain mirror is the design's fallback floor. Whether `live` is acceptable for unstaffed or public deployments is a legal question (LQ-05); if legal review says no, the default becomes `off`.
- **Verify**: `E2E`: in Idle for 60 s with a person in the fixture video, instrumented readback/perception counters stay at 0, and no WS connection exists. `Unit` (frontend): the capture module refuses readback when the session state is not `created`/`calibrating`/`active`.
- **Owner**: Frontend Developer, XR Immersive Developer (backdrop).

#### PRIV-12 — Notice before start, enforced by `noticeVersion`
- **Priority**: PoC-must.
- **Requirement**: Before Start is enabled, the screen shows a short first-layer notice, readable in ≤ 15 s, covering: what the camera does (estimates body pose, shape and measurements to fit products), that nothing is saved or sent anywhere, that everything is deleted when the session ends or after a short idle time, that the session can be ended at any time, who is responsible (controller name, placeholder until LQ-01 is answered), and where to read more (second layer on screen; signage). Start is a separate, deliberate action (no pre-ticked state, no "by standing here you agree"). `POST /sessions` carries the `noticeVersion` the user saw (required in `CreateSessionRequest`, session-api 0.3.0); the service rejects a missing or unknown version with `400`, whose `Error` body names the field (`noticeVersion`) but never its value. The service logs `noticeVersion` in the session-created event, which shows which notice applied without storing personal data. The notice text is versioned in the repository and approved by the human (and Legal before public demos). The design works whether Legal chooses consent or legitimate interests as the basis (LQ-04): if consent, Start is the consent action and End is withdrawal. **Internal-tester notice** (the PoC has no public sessions, human decision 2026-11-08): the notice shown to team members and consenting testers also says that nothing of them is saved, not even for testing (PRIV-29), and that MediaPipe sends anonymous usage metrics (no images or body data) to Google when the machine is online, while sessions run offline (G36, PRIV-03).
- **Verify**: `Unit` (service): `POST /sessions` without a valid `noticeVersion` returns 400. `E2E`: Start is disabled until the notice is rendered; the second layer opens and closes. `Inspection`: notice copy approved and versioned.
- **Owner**: Frontend Developer (UX), Backend Architect (validation), Privacy Engineer (notice content), Human (approval).

#### PRIV-13 — In-store signage
- **Priority**: PoC-must before any public demo.
- **Requirement**: A sign at the approach to the mirror, visible before a person enters the camera's field of view, states: that a camera is in use at the mirror; that it is a virtual try-on and not recording or surveillance; that in attract mode the camera only shows a live mirror image (if `attractCamera = live`); that body shape and measurements are estimated only after Start; that nothing is stored or sent off the device and everything is deleted at the end; the controller's identity and contact; and where the full notice is (the second layer on screen, and a printed or web notice). Wording and placement follow the local video/camera signage rules once the jurisdiction is known (LQ-05, LQ-12). Store staff working within the camera's view are informed separately (LQ-14).
- **Verify**: `Inspection` (photo of the installed sign, no people in it, stored in evidence) and Legal sign-off.
- **Owner**: Human (store), Privacy Engineer (draft wording).

#### PRIV-14 — Processing indicator and always-available End
- **Priority**: PoC-must.
- **Requirement**: While a session is active, a persistent on-screen indicator shows that body analysis is running. An "End & delete" control is visible on every screen and works with one tap. There is no recording mode and therefore no recording indicator (removed 2026-11-08 with debug capture, ADR-0008; PRIV-29).
- **Verify**: `E2E`: indicator and End control present in every session state; one tap triggers `DELETE` and the UI returns to Idle.
- **Owner**: Frontend Developer.

#### PRIV-15 — Discreet display and person-change handling
- **Priority**: PoC-must.
- **Requirement**:
  1. Numeric measurements (D13) are hidden by default; the size recommendation (D16) is shown as a size label. The user can tap "Show my measurements" to reveal numbers, which hide again when the user leaves that screen.
  2. Because the system does not re-identify people (PRIV-04), it cannot tell whether a returning person is the same one. If the primary track is `lost` for more than 10 s, measurements, size recommendation and body overlays are hidden and the screen asks "Continue your session?" with Continue and End. No tap within 20 s ends the session (`idle_timeout`).
  3. The size recommendation is advisory, shown with its basis and uncertainty wording, never as a guaranteed fit. It has no legal or similarly significant effect (relevant to automated-decision rules).
- **Verify**: `E2E`: measurement values are not in the DOM until "Show" is tapped. `E2E` with a fixture clip where the person leaves for 12 s: personal results hidden, prompt shown; session ends 20 s later without a tap.
- **Owner**: Frontend Developer.

#### PRIV-16 — Children and vulnerable users
- **Priority**: PoC-must before any public demo (staffing rule); Commercial-later (formal policy).
- **Requirement**: PoC public demos are staffed. The notice says the try-on is intended for adults, or children with a parent or guardian present. The system makes no attempt to estimate age (PRIV-04). Accessibility: the notice is readable at the kiosk distance, has a non-visual alternative (staff explanation), and End is reachable from a seated position. Formal age policy and any parental-consent rule are decided by Legal for the jurisdiction (LQ-06).
- **Verify**: `Inspection` of the demo runbook and notice.
- **Owner**: Human, Legal; Frontend Developer (accessibility).

### D. Retention and deletion

#### PRIV-17 — Retention schedule enforced by timers
- **Priority**: PoC-must.
- **Requirement**: The following limits are implemented as code-enforced timers or bounds, configurable only downward without a Privacy Engineer review. The Session API's `expiresAt` and `maxEndsAt` reflect them. The **service owns the end timers R1–R6** ([ADR-0007](../decisions/0007-session-lifecycle-and-stream-v0-4.md)): the browser reports touches and prompt answers in stream `heartbeat` messages and shows countdowns, prompts and the R5 warning from the service's `session_state` message; a prompt's 20 s runs from the moment the service raises it, whether or not the browser displays it.

| # | Item | Proposed value | Action when reached | Receipt reason |
|---|---|---|---|---|
| R1 | Start timeout: session `created` without an accepted stream `hello` (a socket that sends no `hello` within 2 s is closed; R1 keeps running) | 30 s | Purge | `start_timeout` (`EndReason`, session-common 0.2.0) |
| R2 | No primary person detected (any state after `created`), including time in which no frames arrive (e.g. camera lost) | 30 s continuous; on-screen countdown from 20 s | Purge | `idle_timeout` |
| R3 | No touch interaction (reported by the browser in stream heartbeats) while a person is present | 180 s, then "Still trying on?" prompt for 20 s | Purge if no response | `idle_timeout` |
| R4 | Primary track lost (PRIV-15) | 10 s hides personal results; 20 s more without a tap | Purge | `idle_timeout` |
| R5 | Absolute maximum session duration | 15 min; warning at 14 min | Purge; a new session needs a new Start | `max_duration` |
| R6 | Stream lost: after `hello_ack`, in any state, the WebSocket closed or no message of any type from the peer for 3 s (both sides send a `heartbeat` at least every 1 s, so a pause in frames alone is not a loss) | Service: purge ≤ 1 s after detection (no session resume in the PoC). Browser: clear ≤ 1 s after detection (3 s without any service message, or a close) | Purge | `stream_lost` (`EndReason`, session-common 0.2.0) |
| R7 | Uploaded frame in the service (D03, DS4) | Until perception completes; hard cap 500 ms | Drop (`stale`) | n/a |
| R8 | Perception and per-frame body history (D04–D08, D10) | Rolling ≤ 2 s | Evict | n/a |
| R9 | Warm-loop observation window (D09) | Rolling ≤ 10 s of observations; aggregates for the session | Evict | n/a |
| R10 | Service purge completion | ≤ 1 s from trigger | n/a | n/a |
| R11 | Browser clear completion | ≤ 1 s from `session_ended`, the DELETE response, any 401 from a `/sessions/**` route, any WebSocket close, R6, or page unload | n/a | n/a |
| R12 | Operational logs (D20) | 14 days rolling, ≤ 100 MB total | Delete oldest | n/a |
| R13 | *Removed by human decision 2026-11-08 (ADR-0008)*: formerly debug capture (D22). Nothing of people is captured | n/a | n/a | n/a |
| R14 | *Removed (ADR-0008)*: formerly ground-truth imagery (D27). No images are taken or kept | n/a | n/a | n/a |
| R15 | Ground-truth tape measurements and the system's estimate in a "measure, compare, discard" session (D28) | Memory only, until the comparison is computed, at most the session (R5) | Discard with the session purge; only the anonymous error numbers are kept, which are not people's data | n/a |
| R16 | *Removed (ADR-0008)*: formerly the participant key (D26). No participant code linkable to a person exists | n/a | n/a | n/a |
| R17 | Withdrawal by a tester | During the session: End discards everything. Afterwards nothing linkable to the tester exists, so there is nothing to delete | End | n/a |

- **Verify**: `Unit` (service, with an injectable clock) for R1–R10, including R6 with heartbeats but no frames (no purge before R2) and with no messages at all (purge after 3 s), and R3/R4 driven only by heartbeat facts; `Unit` (frontend) for R11; `E2E` timing runs for R2, R4, R5 with fixture clips (shortened timers allowed in test config, with one run at production values); `Inspection` of the consent protocol for R15 and R17.
- **Owner**: Backend Architect (service timers), Frontend Developer (UI timers, R11), Privacy Engineer (values).

#### PRIV-18 — One purge path for every end trigger
- **Priority**: PoC-must (poc-targets REQUIRED row).
- **Requirement**: All end triggers (user End, R1–R6, operator, service shutdown) call one purge function that: stops accepting frames; deletes DS4–DS7 contents for the session (frames in flight, perception and body history, aggregates, shape parameters, `res:` resources, measurements, `userHeightCm`, selection and overrides); invalidates the `sessionId` and its `sessionToken` (the bearer credential that `POST /sessions` returns once and that every `/sessions/{sessionId}/**` request and the stream subprotocol must carry); sends `session_ended` if the stream is open; closes the stream; logs one `session_purged` event (allow-listed fields only); and returns or records the receipt (PRIV-21). The purge is idempotent and completes within R10. After purge, the service counts the session's remaining objects in each store and the count must be 0; the result is part of the receipt. Service shutdown (SIGINT/SIGTERM/console close) runs the purge before exit.
- **Alignment with [ADR-0007](../decisions/0007-session-lifecycle-and-stream-v0-4.md)** (decisions 3–4; same intent, more precise):
  - The purge builds **exactly one receipt** per session. It is returned in the `DELETE` 200 body and sent as `session_ended.payload.receipt` whenever the stream is open; when it can reach nobody (`stream_lost`, or no stream) it is only recorded in the `session_purged` event. "Returns or records" above means all of these.
  - From the start of the purge, the session's token is refused (401) on every route except `DELETE`; a `DELETE` that arrives while the purge runs waits for it and gets 200 with **that** purge's receipt and its real reason. After the purge, every request including a repeated `DELETE` gets 401.
  - In-flight work is cancelled by **session generation**: the purge advances the generation, workers discard and zero any result of an older generation instead of publishing it, and the purge waits up to 800 ms for in-flight work to drain. The stores and the count include the warm-loop child process; if it does not acknowledge in time it is terminated. The receipt's `verified` is `true` only if the drain completed and every count was 0.
  - On Windows, "service shutdown" means the launcher sends `CTRL_BREAK_EVENT` to the service's process group and waits before any hard kill; a hard kill runs no purge and loses the RAM data (PRIV-22).
- **Verify**: `Unit`: each trigger leads to the same purge and to exactly one receipt; with the stream open, `session_ended` carries the same receipt the `DELETE` returns; a `DELETE` racing a timer purge returns 200 with that purge's receipt (e.g. reason `idle_timeout`) and a later `DELETE` returns 401; a worker result finished after the purge is not published; post-purge store counts are 0; with the old token, `GET` on the session and its resources returns 401, a repeated DELETE returns 401, and a stream upgrade is refused; the 401 body and headers are identical to those for a never-issued `sessionId` (no existence oracle). `E2E`: end via each UI path; the receipt arrives; the service's `/health.activeSession` is false. *Pending human gate item G25.*
- **Note (Privacy Engineer position on ADR-0006 C3)**: agreed. The intent of this requirement is that nothing is retrievable after purge; a uniform 401 meets it and is stricter, because a distinct not-found answer would let anyone with network access to the service learn which session ids exist or existed, i.e. that someone used the mirror at a given time.
- **Owner**: Backend Architect.

#### PRIV-19 — Bounded in-session history
- **Priority**: PoC-must.
- **Requirement**: Every in-session buffer has a fixed upper bound in time or count (R7–R9): no unbounded list, queue or cache of customer-derived data. The warm loop keeps landmark observations, never frames or masks. Changing a window length needs a Privacy Engineer review (PRIV-09).
- **Verify**: `Unit`: after 5 minutes of synthetic frames at 30 Hz, buffer sizes stay within their bounds; memory of the session store is flat (B-8 style measurement).
- **Owner**: Backend Architect; Human Perception Engineer (filter); Body Reconstruction & Measurement Engineer (warm loop).

#### PRIV-20 — Browser clears its own copies
- **Priority**: PoC-must.
- **Requirement**: The browser clears session data independently of the service receipt, on `session_ended`, on the DELETE response, on **any 401 from a `/sessions/**` route** (the session has ended, for example a retried `DELETE` after a lost response), on **any WebSocket close** (including the expected close after its own `DELETE`), on stream loss (R6: 3 s without any service message), on `pagehide`/reload, and on any frontend error that leaves the session. Clearing is idempotent. Clearing covers: fit state and physics worker buffers; cached body mesh (`geometry.dispose()`); mask textures; readback and upload buffers (zero-filled); ring buffer frames (`close()`); measurement and size values in state and the DOM; the height input; the selection; any blob URLs (`revokeObjectURL`). The UI returns to Idle and shows nothing from the previous session. The browser never relies on the service's receipt to decide whether to clear.
- **Verify**: `E2E`: after End, a test-build-only hook (`window.__vtomTest.sessionSnapshot()`, excluded from production builds) reports empty state, and the DOM contains no measurement or size text. `E2E` with the service killed mid-session: the browser clears within R11. `Unit` (frontend, against `InProcessMirrorService`): a 401 on a session route and a stream close each clear the state.
- **Owner**: Frontend Developer; XR Immersive Developer (textures, geometry, ring buffer); Fitting & Physics Engineer (worker buffers).

#### PRIV-21 — Deletion receipt semantics
- **Priority**: PoC-must.
- **Requirement**: The `DeletionReceipt` is a statement by the `mirror-service` about its own memory only (`scope: mirror-service`), as the contract already says. It must be **accurate**:
  1. `categories` lists only categories the service actually held and deleted, from `DeletionCategory` (`frames`, `landmarks`, `masks`, `meshes`, `body_shape`, `measurements`, `user_inputs`, `session_state`, `resources`; unique items). It must not list `logs`, because logs contain no customer-derived data and are not deleted at session end (`logs` is not in the enum since session-api 0.3.0).
  2. *Removed by human decision 2026-11-08 ([ADR-0008](../decisions/0008-no-storage-of-peoples-data.md))*: the receipt has **no** `retained` field (formerly the list of what debug capture kept in DS9). Since session-common 0.2.0 a receipt containing `retained` is invalid, because no feature keeps any of a session's data.
  3. The required `verified` field carries the post-purge check result: `true` only when all store counts were 0 (since ADR-0007 also only when in-flight work drained within the purge's 800 ms deadline; the counts include the warm-loop child process).
  4. `reason` comes from the shared `EndReason` enum (`user_ended`, `start_timeout`, `idle_timeout`, `max_duration`, `stream_lost`, `operator`, `service_shutdown`), the same values as the stream's `session_ended` reason. Since ADR-0007, `EndReason`, `DeletionCategory` and `DeletionReceipt` are defined once in `session-common.schema.json` (0.2.0 since ADR-0008, which removed `RetainedCategory`) and used by both the `DELETE` response and `session_ended`, which carries the whole receipt. A client can only send `user_ended`; every other reason is set by the service, which owns the timers.
  5. The receipt is not persisted by the service; the `session_purged` log event records `sessionId`, reason, categories and `verified` only.
  6. The browser's own clearing (PRIV-20) is not covered by the receipt. The customer-facing message is "Your session has ended and your data has been deleted from this mirror", shown only after both the receipt (or R6/crash handling) and the browser clear have completed. Since ADR-0007 the receipt reaches the browser from the `DELETE` response or from `session_ended`, whichever ended the session; when no receipt can reach it (R6, a service crash, or a 401 showing the session had already ended), the R6/crash handling above applies. *Open for the Privacy Engineer*: the wording when the receipt says `verified: false`.
  7. The receipt does not cover OS-level remanence (D23); documentation must not claim otherwise (PRIV-23).
- **Verify**: `Contract` (C-0): receipt examples validate, and a receipt containing `retained` or `logs` is rejected ([v0.5 evidence](../../../evidence/2026-11-08-contracts-v0.5/README.md)); `Unit`: the service never builds a receipt with `retained` or `logs`.
- **Owner**: Backend Architect; Software Architect (contract change, applied in session-api 0.3.0 by ADR-0006; definitions moved to session-common 0.1.0 and delivery in `session_ended` added by ADR-0007; `retained` removed in session-common 0.2.0 by ADR-0008).

#### PRIV-22 — Crash, restart and power loss
- **Priority**: PoC-must.
- **Requirement**:
  - **Service crash**: RAM-held session data is lost with the process; no receipt is possible. On restart the service starts with no session state (no persistence, no resume). There is no capture or study store to sweep, because nothing of people is ever written (PRIV-29). The browser detects the loss (R6), clears its state and shows the plain mirror; a new session needs a new Start.
  - **Browser crash or reload**: the service detects the stream loss (R6) and purges. The reloaded page starts in Idle with nothing restored (PRIV-26 disables session restore).
  - **Power loss**: RAM is lost. Possible residue is limited to DS10 (page file fragments); see PRIV-32/33. Nothing of people exists on disk by design (PRIV-29).
  - **OS crash dumps**: governed by PRIV-32.
- **Verify**: `E2E`: kill the service process mid-session, then restart; no session exists, and the browser shows Idle within R11. `E2E`: reload the browser mid-session; the service purges with `stream_lost`. `Static`/`E2E`: the PRIV-29 no-write-path checks also cover a service restart (no files of people before or after).
- **Owner**: Backend Architect, Frontend Developer.

#### PRIV-23 — Best-effort overwrite and honest deletion claims
- **Priority**: PoC-should.
- **Requirement**: Large customer-derived buffers (frames, masks, mesh vertex arrays) are allocated from reusable pools and zero-filled on release or at purge (NumPy `fill(0)`, typed-array `fill(0)`). Documentation and UI state deletion precisely: "deleted from the application's memory"; neither Python nor JavaScript can guarantee that freed memory or paged-out copies are overwritten. This limit is recorded in the DPIA (PRIV-36).
- **Verify**: `Unit`: pooled buffers are zero after purge. `Inspection` of customer-facing text.
- **Owner**: Backend Architect, Frontend Developer.

### E. Browser storage and caching

#### PRIV-24 — No persistent browser storage or recording APIs
- **Priority**: PoC-must.
- **Requirement**: The production frontend does not use `localStorage`, `sessionStorage`, IndexedDB, the Cache API, OPFS / File System Access, cookies or service workers for any customer-derived data. It does not register a service worker at all in the PoC. It does not use `MediaRecorder`, `canvas.toBlob`/`toDataURL`, `captureStream`, downloads or clipboard writes on camera frames or derived data (this is the browser half of PRIV-29). Non-customer preferences (e.g. operator display settings) may use `localStorage` only via one reviewed module.
- **Verify**: `Static`: lint rule / grep in CI that fails on these APIs outside the reviewed module. `E2E`: after a session, the page's storage (`navigator.storage.estimate()`, IndexedDB database list, `localStorage.length`, Cache API keys, service worker registrations) is empty of session data. `Canary` scan of the browser profile directory.
- **Owner**: Frontend Developer.

#### PRIV-25 — `no-store` caching and Content Security Policy
- **Priority**: PoC-must.
- **Requirement**: Every response under `/sessions/**` (including `POST /sessions`, `GET /sessions/{id}`, `PUT /selection`, `DELETE`, resources and error responses) carries `Cache-Control: no-store`, as session-api 0.3.0 specifies. The service sends a Content Security Policy that only permits same-origin connections, so a frontend bug or injected script cannot send data elsewhere. Proposed baseline, to be finalised with A-3: `default-src 'self'; connect-src 'self' ws://127.0.0.1:<port>; script-src 'self' 'wasm-unsafe-eval'; worker-src 'self' blob:; img-src 'self' blob: data:; media-src 'self' blob: mediastream:; style-src 'self'; font-src 'self'; frame-ancestors 'none'; form-action 'none'; base-uri 'none'`, plus `Referrer-Policy: no-referrer`.
- **Verify**: `Unit` (service): header tests on every route. `E2E`: a test-only attempt to `fetch` an external URL is blocked and reported as a CSP violation.
- **Owner**: Backend Architect; Security Architect (CSP content).

#### PRIV-26 — Kiosk browser profile
- **Priority**: PoC-must; Commercial-later: ephemeral profile wiped at every boot.
- **Requirement**: The kiosk browser runs with a dedicated profile used for nothing else, with policies: autofill (addresses, forms) off, password manager off, session restore off ("open a specific page" on start-up), browser history saving off, download prompts disabled, and disk logging off (no `--enable-logging` in production). The height input uses `autocomplete="off"` and is not inside a `<form>` that Chromium could restore; an on-screen numeric keypad is preferred. The profile directory is cleared at kiosk start in the PoC.
- **Verify**: `Config audit` (exported policy list). `Canary` scan of the profile directory after a session with the canary height.
- **Owner**: Security Architect (policy set, with A-3), Frontend Developer (input handling).

### F. Logging

#### PRIV-27 — Logging allow-list
- **Priority**: PoC-must.
- **Requirement**: All service and frontend logging goes through a structured logger that writes **only** allow-listed fields; unknown fields are dropped (not stringified).
  - **Allowed**: wall-clock time (to the second), level, component, event name; `sessionId`; session state and transitions; end reason; `noticeVersion`; message `type`, `seq`, `frameId`; byte lengths, blob `shape`/`dtype`; durations and `timings`; `frame_dropped.reason`; `stage_status` `stage`/`status`/`kind`/`reason`/`tier`; person-count bucket (0 / 1 / 2+); `trackingState`; mesh `version`, vertex/face counts; measurement names and count (no values); `scale.metric`/`scale.method`; contract versions; model/implementation names; error `code`; HTTP method, route **template** (not the raw path with query) and status; counts and booleans such as `verified`.
  - **Never**: pixel data or blobs; landmarks, bboxes, joint positions, rotations, colliders; masks; mesh data; measurement values or uncertainties; `userHeightCm`; size labels, `sizeConfidence`, `sizeOverrides`; selected `productIds`; `sessionToken` or any credential, including the `Authorization` header and the stream's `Sec-WebSocket-Protocol` offer that carries `vtm.auth.<token>`; request or response bodies; exception locals; `repr()` of payload objects.
  - **Validation errors**: the framework's default validation error handler echoes request input (FastAPI's 422 response includes an `input` field). The service replaces it with a handler that returns and logs only the error `code` and field path, never input values. The contract's `Error` body is closed (`code`, a fixed generic `message` per code, optional `field` path), so a body with an `input` member is not contract-valid. `Error.message` and `stage_status.detail` never contain customer-derived values.
  - **Exceptions**: logged with type, module and line; the message is passed through the same scrubber; no locals.
  - **Browser console**: production builds log at `warn` and above, through the same allow-list.
- **Verify**: `Unit`: logger drops a non-allow-listed field; the 422 handler does not echo input. `Canary`: after an E2E session with canary values, the log directory contains none of them. `Static` (PRIV-37): PII-in-log scanner over test-run logs.
- **Owner**: Backend Architect (service), Frontend Developer (browser).

#### PRIV-28 — Log retention and location
- **Priority**: PoC-must.
- **Requirement**: Logs are written to a local directory outside the repository (and outside any cloud-synced folder such as OneDrive), rotated daily, kept for 14 days and capped at 100 MB in total (R12). Logs are not copied off the machine; if the Phase E report needs log excerpts, they are taken from fixture-driven runs.
- **Verify**: `Unit`: rotation deletes files older than 14 days and enforces the size cap. `Inspection`: log path configuration.
- **Owner**: Backend Architect.

### G. No storage of people's data, evidence and fixtures

#### PRIV-29 — No feature saves data of people
- **Priority**: PoC-must (binding human decision 2026-11-08, [ADR-0008](../decisions/0008-no-storage-of-peoples-data.md); replaces "Debug capture controls").
- **Requirement**: **No feature exists that saves images or other data of people.** People's data (frames, landmarks, masks, meshes, body shape, measurements, user inputs, fit state, and anything derived from them that describes a person) is temporary and session-only: it is held in memory for the session and never written to disk, logs, evidence, fixtures, browser storage, a study store or any other store, and never reused after the session, not even locally and not even for consenting testers.
  1. **No debug capture, no recording mode.** There is no operator switch, start-up flag, configuration option, environment variable, API field or build flag that saves people's data. `CreateSessionRequest` rejects `debugCapture` (400); `Session` and `SessionCreated` have no `debugCapture` (session-api 0.5.0); `DeletionReceipt` has no `retained` field (session-common 0.2.0). There is no "recording" indicator, because there is nothing to indicate (PRIV-14).
  2. **No write path.** The session path in the service and the frontend contains no file, database, pickle, image or video writer, browser-storage, recording, download or export call (PRIV-24 lists the browser APIs). The only writer the service has is the allow-listed, non-personal log (PRIV-27).
  3. **Diagnosis without copies.** Failures seen with a real person are diagnosed from allow-listed logs and live observation, and reproduced with synthetic or licensed fixtures; never from a saved copy of the person.
  4. **No capture by other means.** Operators, developers and AI agents never screenshot, screen-record, photograph or otherwise copy the display or the camera while a real person is in a session (procedural; SEC-06, threat T-43). Playwright traces, screenshots and videos run only with fixture sources (PRIV-30).
  5. **No reuse.** No people's data is used for AI training, evaluation sets, fixtures or evidence.
- **Verify**: `Static` (CI from C-1, owner Security Architect for the rules): a code and configuration scan of `backend/` and `frontend/` fails on file, database, pickle, `np.save`, image or video writer (`cv2.imwrite`, `VideoWriter`, `PIL.Image.save`), browser-storage and recording APIs reachable from the session path, outside a reviewed allow-list of non-personal writers (the log writer), and on any setting, flag or field named like capture, record, dump or `debugCapture`. `Contract` (C-0): `debugCapture` in a create request is rejected and is invalid in `Session` and `SessionCreated`; a receipt with `retained` is invalid ([v0.5 evidence](../../../evidence/2026-11-08-contracts-v0.5/README.md)). `E2E` **no-write-path test**: a full fixture session through every end trigger, plus a service restart, leaves the service directory, the log directory (except allow-listed log lines), `%TEMP%`, the browser profile and the repository unchanged (file list and hash diff before and after), and browser storage empty; the `Canary` scan finds no canary.
- **Owner**: Backend Architect, Frontend Developer; Security Architect (scan rules, SEC-06); Privacy Engineer (review).
- *History*: until 2026-11-08 this requirement was "Debug capture controls" (operator-only capture to DS9, 7-day retention, a recording indicator and the receipt field `retained`); superseded and removed by ADR-0008.

#### PRIV-30 — Evidence and fixture rules
- **Priority**: PoC-must.
- **Requirement**:
  1. **Only synthetic or licensed data** is used for tests, benchmarks, fixtures and evidence (human decision 2026-11-08, ADR-0008). "Licensed" means a third-party dataset used under its licence and recorded in the technology register with its provenance.
  2. **No data of a real person captured by this project** (images, video, landmarks, masks, meshes, measurements, or anything derived from them) is committed to git, placed in `evidence/` or `tests/fixtures/`, or kept anywhere else, not even of consenting testers and not by hash reference. There is no study store (DS13 removed).
  3. Playwright traces, screenshots and videos are recorded only for runs whose capture source is a fixture (`hello.capture.source != live`). E2E configuration fails a run that has tracing on with a live camera.
  4. Each fixture folder's `PROVENANCE.md` states whether the content is synthetic (with the generator or script) or licensed (with source, licence and register row).
  5. *Removed 2026-11-08 (ADR-0008)*: derived artefacts from participants are no longer allowed.
  6. Benchmarks with a live camera on team members or testers record only aggregate, non-personal numbers (latency, frame rate, counts); no capture, traces or screenshots, and nothing persisted of the person (PRIV-29).
- **Verify**: `Static` (PRIV-37): CI rejects image/video files in `tests/fixtures/` and `evidence/` that are not listed in a `PROVENANCE.md` as synthetic or licensed. `Inspection` at each gate (Evidence Collector, Reality Checker).
- **Owner**: Evidence Collector, Test Automation Engineer.

#### PRIV-31 — Ground-truth collection only under an approved protocol
- **Priority**: PoC-must.
- **Requirement** (rewritten 2026-11-08, ADR-0008): no ground-truth session with a real person runs until the [ground-truth consent protocol](ground-truth-consent-protocol.md) ("measure, compare, discard") is approved by the human and reviewed by Legal (and an ethics committee if a research institution is involved), and the approval is recorded on the task board with date and approver (PD-3). In such a session the tester's tape measurements are entered, compared live in memory with the system's estimates, and discarded with the session; **only anonymous error numbers** (for example "waist: +2.1 cm") are kept, with no images, names, participant codes linkable to people, or body data. No participant imagery or recording is ever collected, and there is no study store (DS13 removed).
- **Verify**: `Inspection`: task-board approval entry exists before the first accuracy evidence folder; the accuracy evidence contains only anonymous error numbers (no absolute measurements, images, names or codes). `Unit`: the comparison module outputs only signed differences per measurement name and never writes its inputs.
- **Owner**: Human (approval); Body Reconstruction & Measurement Engineer (study lead); Privacy Engineer (protocol).

### H. OS-level remanence

#### PRIV-32 — Crash dumps and hibernation
- **Priority**: PoC-must before any public demo (on the mirror machine); recommended on the dev machine.
- **Requirement**: On the machine used for customer sessions:
  - hibernation is off (`powercfg /hibernate off`), so `hiberfil.sys` does not hold RAM contents; fast start-up is off for the same reason;
  - Windows Error Reporting does not write full or heap user-mode dumps for the service's Python executable, the kiosk browser or its GPU process (WER `LocalDumps` set to dump type none or mini-without-heap, or `DontShowUI` + disabled for these executables); WER upload is disabled (PRIV-03);
  - kernel crash dump is set to small memory dump or none;
  - Chromium crash reporting is disabled by policy, and the profile's crash report folder is checked to be empty after a forced renderer crash (whether Chromium writes local minidumps with reporting disabled is to be verified, not assumed);
  - GPU driver crash/telemetry dump options (AMD, NVIDIA) are disabled where the driver offers them.
- **Verify**: `Config audit` script (read-only queries of `powercfg`, registry keys and browser policy), stored in evidence. `E2E`: force a renderer crash with a fixture source; check the dump folders.
- **Owner**: Security Architect (specification, with A-3); Human/operator (applies the settings on the mirror machine, A-6).

#### PRIV-33 — Page file and disk encryption
- **Priority**: PoC-should; Commercial-later: must.
- **Requirement**:
  - Memory headroom is kept so customer data is not paged (overview § 5 budget); B-8 measures it.
  - The page file is cleared at shutdown (`ClearPageFileAtShutdown = 1`). This does not help on power loss, which is why encryption is the main control.
  - The system disk, and any volume holding DS8, is encrypted (BitLocker or Windows device encryption); DS9 and DS13 no longer exist (ADR-0008). **Note**: the PoC machine (the dev laptop) runs Windows 11 Home, which has no BitLocker management; device encryption depends on hardware support (not checked). The mirror machine choice (A-6) should consider this.
  - Commercial-later: evaluate pinning sensitive buffers in RAM (e.g. a native frame pool using `VirtualLock`) if a DPIA requires it.
- **Verify**: `Config audit` (`manage-bde -status` or device-encryption status, page-file registry key). B-8 evidence for paging under load.
- **Owner**: Security Architect; Human (machine configuration); Performance Benchmarker (B-8).

### I. Verification of no egress

#### PRIV-34 — Egress verification
- **Priority**: PoC-must (Phase E deliverable; poc-targets REQUIRED row "verified by egress monitoring").
- **Requirement**: Phase E produces evidence that no customer-derived data left the machine, by:
  1. **Packet capture** on all non-loopback interfaces with the built-in Windows `pktmon` (no install; converted with `pktmon etl2pcap`) during ≥ 10 complete sessions covering every end trigger, with a fixture video source and, separately, one live-camera session with a consenting team member.
  2. **Process attribution**: sampling `Get-NetTCPConnection` / `Get-NetUDPEndpoint` for the service and browser PIDs during the run; the expected result is loopback only.
  3. **Blocking control**: Windows Firewall outbound block rules for the service's Python executable and the kiosk browser (loopback still works). Show that the session runs normally with the rules on (PRIV-02).
  4. **Residual traffic inventory**: every non-loopback packet in the capture is attributed to a process (OS update, telemetry, time sync) and listed in the evidence; for the PoC demo machine, these are disabled or blocked where possible during demos.
  5. **Canary**: the canary values are searched for in the plaintext portions of the capture, in logs, the browser profile and `%TEMP%` (expected: not found).
  6. **MediaPipe metrics (G36)**: B-1 records which MediaPipe endpoints are contacted; in E-2 any MediaPipe traffic seen in a connected fixture run is listed in the inventory and must carry nothing derived from people (no canary, no frame-sized payloads).
- **Pass criterion**: zero non-loopback packets from the service or browser processes; no canary found; residual OS traffic inventoried and none of it is attributable to the application.
- **Verify**: `Egress` evidence folder `evidence/<date>-egress-verification/` with the capture summary (not the raw capture if it contains anything sensitive), commands, exit codes and analysis script.
- **Owner**: Privacy Engineer (test design and analysis), Evidence Collector (execution and storage), Security Architect (firewall rules).

### J. Rights and governance

#### PRIV-35 — Data subject rights in a session-only design
- **Priority**: PoC-must (design aspects); the controller's request-handling process is Commercial-later.
- **Requirement**: Because customer data exists only during the session and there are no accounts:
  - **Information**: first-layer notice, second layer on screen, signage (PRIV-12, PRIV-13).
  - **Access**: during the session the person can see their size recommendation and, on request, their measurements (PRIV-15). Nothing exists afterwards to give access to.
  - **Rectification**: the person can enter their height and override the size (`sizeOverrides`).
  - **Erasure and withdrawal**: End & delete at any time (PRIV-14); automatic deletion (PRIV-17/18).
  - **Objection**: not starting a session; the attract mode does no processing (PRIV-11).
  - **Automated decisions**: the size recommendation is advisory with no legal or similarly significant effect (PRIV-15).
  - **Portability**: not applicable in the PoC; any export feature (e.g. QR code) is a new flow under PRIV-09.
  - **Requests after the session**: the controller's answer is that nothing is held. This is true only if logs stay non-linkable (PRIV-27) and no feature saves people's data (PRIV-29). The notice gives a contact for questions.
  - **Ground-truth testers**: only anonymous error numbers are kept, which cannot be linked to them, so after the session there is nothing to access or erase; during the session they can stop at any time (consent protocol).
- **Verify**: `Inspection` against this list at the Phase E gate; E2E tests of PRIV-14/15.
- **Owner**: Privacy Engineer; Frontend Developer; Human (controller contact).

#### PRIV-36 — DPIA and legal review before public exposure
- **Priority**: PoC-must before any demo with members of the public.
- **Requirement**: Before any member of the public uses the mirror: the jurisdiction and controller are confirmed (LQ-01); Legal has answered or explicitly accepted the open questions in § 4; a Data Protection Impact Assessment (or local equivalent) is completed, because the processing uses novel technology in a publicly accessible place and may involve biometric or health-adjacent data; the notice and signage are approved. Until then, sessions are limited to team members and consenting testers. (The PoC has no public demos, human decision 2026-11-08; this requirement applies to a future public deployment.)
- **Verify**: `Inspection`: DPIA document and approval recorded on the task board.
- **Owner**: Privacy Engineer (draft DPIA), Human, Legal.

#### PRIV-37 — Automated privacy regression checks
- **Priority**: PoC-should (from Phase C); Commercial-later: must.
- **Requirement**: CI runs: the storage/recording API lint (PRIV-24); the external-URL check (PRIV-01); a PII-in-log scanner over test-run logs (patterns for numeric arrays, landmark-like JSON, base64 blobs, canary values); a fixture-provenance check (PRIV-30); a contract diff that flags any new or changed field in customer-derived schemas for Privacy Engineer review (PRIV-09).
- **Verify**: CI job definitions and a deliberately failing example per check, stored in evidence.
- **Owner**: Test Automation Engineer; Privacy Engineer (rules).

## 4. Open legal and human questions

**Legal review needed** (none of these is answered here):
| ID | Question | Affects |
|---|---|---|
| LQ-01 | Which jurisdiction(s) and which legal entity is the controller for demos (retailer, vendor, both)? Is a processor agreement needed? | All; notice; signage |
| LQ-02 | Are body landmarks, hand landmarks, face-adjacent keypoints, segmentation masks or the body mesh "biometric data"? Under the GDPR (Art 4(14), Art 9) biometric data is special-category only when processed to uniquely identify someone, which this design forbids. The EU AI Act's definition (Art 3(34)) has no identification element, and its recitals describe virtual try-on filters on marketplaces as an ancillary feature outside "biometric categorisation" (our reading; to be confirmed). Some US state laws (e.g. Illinois BIPA "hand or face geometry", Texas, Washington) and CCPA/CPRA "biometric information" may apply regardless of purpose | Lawful basis, consent form, DPIA |
| LQ-03 | Can body measurements or shape count as, or allow inference of, health data (pregnancy, weight-related conditions, disability)? | D13, D28; Art 9 |
| LQ-04 | Lawful basis for customer sessions: consent (is the Start tap after the notice valid consent; is a versioned notice plus non-personal counts enough to demonstrate it?) or legitimate interests? | PRIV-12 |
| LQ-05 | Is display-only live mirror video of passers-by in attract mode acceptable, and what signage is required (local video/CCTV rules for publicly accessible areas)? | PRIV-11, PRIV-13 |
| LQ-06 | Rules for children: minimum age, guardian presence or consent | PRIV-16 |
| LQ-07 | EU AI Act classification (not emotion recognition, not prohibited biometric categorisation if the ancillary-feature reading holds) and any transparency duty (Art 50) | Notice |
| LQ-08 | Is a DPIA mandatory for the PoC demo (likely, given novel technology in a public place)? | PRIV-36 |
| LQ-09 | Are logs with `sessionId` and second-resolution timestamps personal data when combined with store CCTV? Should timestamps be coarsened? | PRIV-27 |
| LQ-10 | Study: is ethics review needed; is consent from employees freely given; incentives; retention period for consent records; does the publication of aggregates meet the anonymisation standard? | Consent protocol |
| LQ-11 | Product photos showing human models: are model releases sufficient for digitisation and display? | D30 |
| LQ-12 | Language and accessibility requirements for notices and signs | PRIV-12, PRIV-13 |
| LQ-13 | Does deletion from application memory (with page-file and freed-memory residue mitigated but not eliminated) meet erasure obligations? | PRIV-23, PRIV-33 |
| LQ-14 | Store staff in the camera's view: workplace camera rules, works-council or employee notice requirements | PRIV-13 |
| LQ-15 | Commercial: remote support or monitoring access to the machine, log export, vendor access | PRIV-09 |
| LQ-16 | MediaPipe's terms require the deployer to obtain users' informed consent for Google's processing of its usage metrics (G36). What form does that consent take for internal testers now and for a future public deployment, and is the internal-tester notice enough? (added to task-board item PD-1) | PRIV-03, PRIV-12 |

**Human decisions needed**:
| ID | Decision | Proposal |
|---|---|---|
| H-01 | Attract mode camera default (`off` / `live` / `blurred`) | `live` for staffed PoC demos with signage; `off` if LQ-05 is negative |
| H-02 | Retention values R1–R17 | As proposed in PRIV-17 |
| H-03 | Debug capture never used with members of the public | *Superseded 2026-11-08*: debug capture removed entirely; no feature saves people's data (PRIV-29, ADR-0008) |
| H-04 | Numeric measurements hidden by default | Yes (PRIV-15) |
| H-05 | DS13 location for study data | *Superseded 2026-11-08*: no study store; only anonymous error numbers are kept (ADR-0008, PRIV-31) |
| H-06 | Mirror machine OS edition and disk encryption (A-6) | Prefer an edition with BitLocker (Pro/Enterprise/IoT Enterprise) |
| H-07 | Kiosk browser product (Edge vs Chrome vs Chromium) with respect to telemetry policy (with A-3) | Whichever supports the PRIV-03/26 policy set fully |

## 5. Change log
- 2026-11-08: A-11/A-12, Privacy Engineer and Security Architect, applying the binding human decisions of 2026-11-08 ([ADR-0008](../decisions/0008-no-storage-of-peoples-data.md)). **PRIV-29** rewritten as "no feature exists that saves images or other data of people", verified by a code/config scan and a no-write-path test (was: operator-only debug capture). **PRIV-14**: recording indicator removed. **PRIV-21**: `retained` removed (session-common 0.2.0). **PRIV-17**: R13, R14, R16 removed; R15 and R17 rewritten for "measure, compare, discard". **PRIV-22**: no capture sweep. **PRIV-30**: synthetic or licensed data only; no project-captured data of real people anywhere. **PRIV-31**: "measure, compare, discard"; only anonymous error numbers kept. **PRIV-33**: DS9/DS13 removed. **PRIV-35**: testers. **PRIV-03**: G39 runtime telemetry controls (ONNX Runtime with the ETW note, `HF_HUB_OFFLINE=1`, rembg pinned and no cloud backends, no OpenTelemetry SDK, `.npmrc`) and the G36 MediaPipe-metrics exception (people's data never; consent to PD-1 as LQ-16; tester notice in PRIV-12). **PRIV-34**: MediaPipe endpoints. **PRIV-36**: PoC demos internal only. H-03 and H-05 superseded. Every change is stricter or a consistency fix; no requirement was weakened.
- 2026-11-08: first version (A-4), Privacy Engineer.
- 2026-11-08: A-9 wording alignment with session-api 0.3.0 / stream-envelope 0.2.0 and ADR-0006, Privacy Engineer: the earlier stream-token name replaced by `sessionToken` (PRIV-18, PRIV-27); PRIV-18 verification expects 401 for ended or unknown sessions (agreed, pending gate item G25); receipt categories, `retained`, `verified` and `EndReason` stated as adopted (PRIV-17, PRIV-21); `no-store` scope (PRIV-25); closed `Error` body (PRIV-12, PRIV-27); `debugCapture` removed from the request and read-only on `Session`, public-demo / store-mode setting (PRIV-14, PRIV-29); stores DS1–DS15. No requirement intent changed.
- 2026-11-08: aligned to ADR-0007 by the Software Architect under A-10; Privacy Engineer to review. PRIV-17: the service owns the end timers R1–R6, the browser reports touches and prompt answers in heartbeats and shows `session_state`; R1 counts until an accepted `hello`; R2 explicitly counts time without frames (camera lost now ends by R2 at 30 s, as the overview already described, instead of by the old R6 wording at 3 s); R6 redefined as 3 s without any peer message after `hello_ack`, or a close (heartbeats every 1 s both ways); R11 gains the 401 and WebSocket-close triggers; `EndReason` referenced to session-common 0.1.0; verification extended. PRIV-18: one receipt per purge, returned by `DELETE`, sent in `session_ended`, recorded otherwise; `DELETE` racing a purge; purge cancellation by session generation with an 800 ms drain; honest `verified`; Windows shutdown. PRIV-20: clearing on any 401 and any WebSocket close. PRIV-21: `verified` also requires the drain; shared definitions; receipt delivery for item 6, with the `verified: false` wording left open. Values R1–R17 are unchanged. **Not applied**: the A-8 proposal to reword R7 as "500 ms in the waiting slot; a frame being processed is released when the call returns", because it would relax the R7 hard cap; ADR-0007 instead requires detecting and reporting any breach, and the Privacy Engineer decides whether R7 needs new wording.
