# Phase A Exit Gate: Decisions for the Human

## Decision record (2026-11-08)
Answers given by the human to the orchestrator on 2026-11-08.

| Item(s) | Decision |
|---|---|
| G1–G12, G15, G17, G18, G20–G23, G25, G26, G34, G35, G37, G38, G39 | **Approve all recommendations**, as written in the tables below. ADRs 0001–0006 are now Accepted. G6 and G35 stay "decide after B-4/B-6/B-7 measurements" as recommended. G37: Python **3.12** (ADR-0003 amended). G26: the 7 new rows in poc-targets.md are REQUIRED. G34: A-10 (ADR-0007) is unblocked. |
| G36 MediaPipe | **Only customer-derived (human) data must never leave the machine.** MediaPipe's anonymous usage metrics (no frames or media) are **acceptable**. Consequences: (1) PRIV-01 is unchanged and absolute; (2) PRIV-03 gets a documented exception for MediaPipe usage metrics (A-11); (3) the Phase E egress test (E-2) must show that no customer-derived data leaves the machine, and B-1 records which MediaPipe endpoints are contacted; (4) MediaPipe's ToS requires the deployer to obtain users' informed consent for Google's processing of the metrics, so this is added to the legal review (PD-1) and the in-store notice. Note: G11 (network disconnected during customer sessions) means no metrics are sent during sessions in the store. |
| G13 | **Confirmed**: the dev laptop is for development and benchmarks only, never for sessions with members of the public. |
| G19 | **Open**: disk-encryption status unknown; the human will check later (`manage-bde -status C:`, status lines only). |
| G24 | **Superseded by ADR-0008** (no study data is stored). Originally: **Deferred** until PD-3 (study protocol approval). No study data is collected before then. |
| G14, G16 | **Owner: the human**. Details (recovery-key storage, enclosure, Bitdefender cloud features) are decided with A-6 (mirror hardware). |
| G27–G31 | **Open** for legal review (PD-1/PD-2/PD-3). They block public demos and study data only. |
| G32 agent guard | **Added** (2026-11-08): `.claude/settings.json` denies agents Read and Edit on `var/`, `captures/`, `sessions/`, `recordings/` and `evidence/**/raw/`. Runtime data must go under `var/` (now also in `.gitignore`). Limitation: these rules cover Claude Code's file tools, not shell commands (e.g. `cat`); the written rules PRIV-30 and SEC-26 still apply. The future study store (G24) is outside the repo and gets its own rule once its path is chosen. Takes effect in new sessions. |
| G33 restart | Still recommended before Phase B (also loads the agent guard and the project's 16 agents). |
| A-6 PoC hardware (follow-up, 2026-11-08) | **The dev laptop is the PoC machine.** PoC demos are **internal only** (team and consenting testers; consistent with G13). Real mirror hardware and the public-deployment items (kiosk lockdown, OS edition, physical enclosure, legal G27–G31) are needed only for a future public deployment, outside PoC scope. |
| GPU (follow-up, 2026-11-08) | **The GPU may be used freely in the PoC; CPU-only is not required.** This overrides the original "do not assume GPU" constraint, CLAUDE.md rule 2 and the agents' CPU-first rules. Risk noted: a future GPU-less mirror would need re-benchmarking. |
| **People's data: never stored (binding, 2026-11-08)** | Human decision: "It should not be stored anywhere; that was what we decided." People's data (frames, landmarks, masks, meshes, measurements, fit state) is **temporary and session-only**: never written to disk, logs, evidence, browser storage or any study store, and never reused, not even locally or for consenting testers. **Supersedes** G15 and G24 and the parts of PRIV-29, SEC-06, the data inventory (D22, DS9, DS13 study imagery) and the consent protocol that allowed debug capture or study retention. Consequences (task A-12): (1) **debug capture is removed entirely**: no operator switch, no `debugCapture` flag, no "recording" indicator, no DS9 store, no `retained` receipt field; replaced by the requirement "no feature exists that saves images of people", verified by test; (2) **accuracy checks are "measure, compare, discard"**: in a consented session the tester's tape measurements are compared live and only anonymous error numbers (e.g. "waist: +2.1 cm") are kept, with no images, names or body data. No AI training uses people's data. |
| Phase A close | **Human reviews before Phase A is marked COMPLETE** (no auto-close). After approval: **one local git commit** "Phase A complete" in the project repo; no push, no remote. |
| Phase B installs/downloads (approved for when Phase B starts) | Python packages (3.12 venv: ADR-0003 stack plus candidates, MediaPipe under the G36 rule); Node packages (install scripts disabled); perception model files (permissive licences, hashes recorded); TripoSR weights plus dino-vitb16 (load with `weights_only=True`, convert to safetensors, per G17/G38). Everything goes inside the project and is recorded in the technology register with hashes. **Phase B has not started.** |

All Phase A deliverables are **Proposed**. Phase B (experiments, which need installs and downloads) starts only after the decisions below are made. Reply per item: **Approve**, **Reject**, or **Change: …**. Items marked *(rec.)* show the agents' recommendation.

## 1. Architecture (Software Architect)
| # | Decision | Recommendation | Ref |
|---|---|---|---|
| G1 | Runtime placement: capture, fitting, physics and rendering in the browser; perception, reconstruction and measurement in one local Python service; digitisation and calibration offline. Perception's placement is to be confirmed by B-1 | Approve | [ADR-0001](decisions/0001-runtime-placement.md) |
| G2 | Transport: HTTP control plus one WebSocket per session, binary frames, newest-frame-wins, loopback only | Approve | [ADR-0002](decisions/0002-local-transport.md) |
| G3 | Stack: TypeScript/Vite/Vitest/Playwright; Python 3.11/FastAPI/pytest/uv (pip-tools as fallback) | Approve | [ADR-0003](decisions/0003-stack-baseline.md) |
| G4 | Contract conventions: OpenCV camera frame in metres; the browser assigns frame IDs; by-reference payloads | Approve | [ADR-0004](decisions/0004-contract-conventions-v0-2.md) |
| G5 | One active session at a time | Approve | overview |
| G6 | Display mode: live video with the overlay slightly behind, or video delayed to stay in sync | Decide after B-4/B-7 measurements | overview |
| G7 | The 150 ms latency target includes the camera's own latency and may need revision after B-7 | Acknowledge | poc-targets |

## 2. Security (Security Architect)
| # | Decision | Recommendation | Ref |
|---|---|---|---|
| G8 | Security baseline: loopback plus Host/Origin checks, a bearer session token, CSP, everything bundled locally, no pickle weights at runtime, disk encryption | Approve | [ADR-0005](decisions/0005-security-baseline.md) |
| G9 | Contract changes to v0.3: debug capture removed from the API, token, notice version, accurate deletion receipt, GLB only | Approve | [ADR-0006](decisions/0006-contract-changes-v0-3.md) |
| G10 | Mirror OS edition for public sessions (H1/H-06) | Windows 11 Pro or higher; Home lacks kiosk lockdown and BitLocker management | threat model H1 |
| G11 | Network during customer sessions (H2) | Disconnected | H2 |
| G12 | Kiosk browser (H3/H-07) | Edge or Chrome, only with the verified policy set | H3 |
| G13 | Dev laptop never used with members of the public (H4) | Confirm | H4 |
| G14 | Bitdefender cloud sample submission and remote features on the mirror machine | Decide | H5 |
| G15 **(superseded by ADR-0008: debug capture removed entirely)** | Debug capture: never with the public; only consented testers (H6/H-03) | Approve | H6 |
| G16 | Disk-encryption recovery key holder; physical enclosure owner | Name people | H7–H8 |
| G17 | Pickle-format weights allowed in offline tools only, hash-checked (SEC-20) | Decide | H9 |
| G18 | Accept residual risks R1–R9 | Review | threat model § 8 |
| G19 | Disk-encryption status of the dev laptop: an admin must run `manage-bde -status C:` (status lines only) | Action | H11 |

## 3. Privacy (Privacy Engineer)
| # | Decision | Recommendation | Ref |
|---|---|---|---|
| G20 | Session starts only on an explicit tap after a notice; no processing in attract mode | Approve | PRIV-10/11/12 |
| G21 | Attract-mode camera display: `off` / `live` / `blurred` (H-01) | `live` only for staffed demos, pending legal (LQ-05) | H-01 |
| G22 | Retention values: 30 s with no person, 15 min maximum, purge ≤ 1 s, logs 14 days/100 MB, debug 7 days, study imagery 90 days (H-02) | Approve | PRIV-17 |
| G23 | Numeric measurements hidden by default (H-04) | Approve | PRIV-15 |
| G24 **(superseded by ADR-0008: no study data is stored; "measure, compare, discard")** | Study data storage location and access (H-05) | Name a location outside the repo | H-05 |
| G25 | Ended or unknown session returns 401 (security) rather than 404 (privacy doc) | 401; the privacy docs then need a small update (also `streamToken` → `sessionToken`, add DS15) | ADR-0006 C3 |
| G26 | The 7 new privacy/security target rows in poc-targets.md | Approve | [poc-targets](poc-targets.md) |

## 4. Legal (needs a qualified person; not decided by agents)
| # | Question | Ref |
|---|---|---|
| G27 | Jurisdiction and data controller (LQ-01) | privacy-requirements § 4 |
| G28 | Whether landmarks, hand geometry or the body mesh count as biometric data (GDPR / EU AI Act / BIPA) (LQ-02) | |
| G29 | Lawful basis (consent vs legitimate interests); whether a DPIA is mandatory (LQ-04, LQ-08) | |
| G30 | Signage and live attract view; staff appearing in view (LQ-05, LQ-14) | |
| G31 | Ground-truth study ethics and consent protocol approval (LQ-10, PD-3) | [consent protocol](privacy/ground-truth-consent-protocol.md) |

Legal items G27–G31 block **public demos and study data collection**, not Phase B experiments on fixtures and synthetic data.

## 4b. Backend review (A-8, added 2026-11-08)
| # | Decision | Recommendation | Ref |
|---|---|---|---|
| G34 | Accept the 9 Major findings of the backend review and open **ADR-0007**: session-api 0.4.0, stream-envelope 0.3.0, a new shared `session-common.schema.json`. Covers a heartbeat both ways, service-owned end timers, one receipt per purge (also sent in `session_ended`), purge cancellation by session generation, fixed check order and status codes, a complete `hello` negotiation, 8-byte blob alignment, and an event-loop/worker-thread/warm-process concurrency model. The Privacy Engineer then aligns PRIV-17/18/20/21 wording. The 13 Minor and 5 Note items are applied where cheap | Approve (A-2 closes after this) | [A-8 review](reviews/a-8-backend-review.md) |
| G35 | Flow-control trade-off: `maxInFlight` 1 (≈ 14.3 Hz processed, under the 15 Hz target) vs 2 (20 Hz, but p95 above the latency budget). **Simulation only**; B-6 measures it | Keep 1 provisionally; decide after B-6 | A-8 BA-05 |

## 4c. Licence verification (A-7, added 2026-11-08)
Source: [technology register](technology-register.md), [evidence/2026-11-08-licence-verification](../../evidence/2026-11-08-licence-verification/README.md). 46 rows verified, 3 unverified, 7 Restricted.

| # | Decision | Recommendation | Ref |
|---|---|---|---|
| G36 | **MediaPipe sends usage metrics to Google, and its terms put user consent on us.** Orchestrator spot-check 2026-11-08 of the [ToS](https://developers.google.com/edge/mediapipe/legal/tos) (updated 2026-04-07) and the [privacy notice](https://developers.google.com/edge/mediapipe/solutions/privacy) (updated 2026-06-05): they confirm metrics are sent, that "You are responsible for obtaining informed consent from your app users", that input frames are **not** sent, and that **no opt-out is documented**. Not confirmed: the agent's claim that "general characteristics of processed media" are collected does not appear on the privacy notice. The version-pin claim (0.10.21 clean) comes from a GitHub issue and is unverified. Options: (a) pin an older version and verify by egress test, (b) build from source without telemetry, (c) accept the terms plus firewall blocking after privacy review, (d) prefer a non-MediaPipe candidate in B-1 | Decide before B-1; (a) or (d) for the PoC, always confirmed by an egress test | A-7, PRIV-01/03 |
| G37 | Python version: stay on 3.11 (pin NumPy 2.4.x / SciPy 1.17.x, which still ship 3.11 wheels) or move to 3.12 (all key packages have 3.12 Windows wheels) | Move to 3.12 (amend ADR-0003) | A-7 |
| G38 | Restricted items: SMPL/SMPL-X (non-commercial), RMBG-2.0 (rembg's default model, CC BY-NC), PyMeshLab and Blender (GPL; offline tooling only), PIFu family (unverified). TripoSR and dino-vitb16 weights are pickle-only | Do not adopt SMPL/RMBG-2.0 without a commercial licence; GPL tools offline only; pickle weights only under the G17 rule (`weights_only=True`, convert to safetensors) | A-7, H9 |
| G39 | Runtime telemetry controls: ONNX Runtime telemetry is on by default in official builds; rembg has cloud backends and downloads on first use; FastAPI pulls in `opentelemetry-api`. Proposed: add disable/pin/offline requirements to PRIV-03 / the threat model, set `HF_HUB_OFFLINE=1`, require no OpenTelemetry SDK, use `.npmrc` with `ignore-scripts=true` | Approve | A-7 |

## 5. Optional
| # | Item |
|---|---|
| G32 | Add a `.claude/settings.json` rule denying agents read access to debug-capture and participant-data folders (suggested by the Security Architect; not applied) |
| G33 | Restart Claude Code so the project's own 16 agents are registered (currently user-level or general-purpose agents run in their place) |
