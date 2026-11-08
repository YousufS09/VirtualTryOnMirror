# PoC Targets

The measurable targets the PoC is tested against.

> **Decision 2026-11-08 (human):** The numbers below are accepted as **PROVISIONAL PoC targets only**. They are **hypotheses to validate through experiments**, not guaranteed performance or accuracy. No target has been measured yet. A failed target is a finding to report, not something to hide or quietly re-scope.

Status values: `PROVISIONAL` (hypothesis) → `MET` / `NOT MET` (with evidence link) · `NOT TESTED` · `REVISED` (with reason and approval) · `PROPOSED — awaiting human approval` (a new row that is not yet a target)

## Hardware
| Item | Value | Status |
|---|---|---|
| Mirror machine | **The dev laptop is the PoC machine** (human decision 2026-11-08, task A-6). Internal demos only (team and consenting testers), never members of the public (G13). Real mirror hardware for a future public deployment is out of PoC scope | Decided |
| PoC machine specification | Dev laptop (the PoC and benchmark machine): Ryzen 5 5600H (6C/12T), 8 GB RAM, AMD Radeon iGPU + RTX 3050 Laptop 4 GB, 1920×1080@60 panel, built-in HP Wide Vision HD camera. Details: [evidence/2026-11-08-dev-machine](../../evidence/2026-11-08-dev-machine/README.md) | Recorded 2026-11-08 |
| GPU | **NVIDIA RTX 3050 Laptop 4 GB, may be used freely** (human decision 2026-11-08, overrides the earlier "not assumed" rule). CPU-only results are not required for the PoC; record which device each benchmark used | Decided |
| Camera | Single RGB, ≥ 720p30 (dev-machine webcam capabilities NOT TESTED) | PROVISIONAL |
| Display | Portrait mirror display, resolution TBD | Open |
| Network | Not required for customer-data processing; customer data must never leave the machine | Constraint |

## Experience targets
| Metric | Proposed target | How measured | Status |
|---|---|---|---|
| Render frame rate (mirror view) | ≥ 30 FPS display; overlay update ≥ 15 Hz on the PoC machine (GPU allowed; record the device) | Browser performance trace on the PoC machine | PROVISIONAL |
| Glass-to-glass latency (movement → overlay) | ≤ 150 ms p95 | High-speed capture or timestamped LED test | PROVISIONAL |
| Perception latency (per frame; CPU or GPU, record which) | ≤ 50 ms p95 | Benchmark harness on fixtures | PROVISIONAL |
| Overlay alignment | ≤ 15 px mean reprojection error at 720p | Landmark reprojection test | PROVISIONAL |
| Session start to first try-on | ≤ 5 s | E2E test timing | PROVISIONAL |

## Accuracy targets (estimates until validated)
| Metric | Proposed target | Ground truth | Status |
|---|---|---|---|
| Height | ≤ 3 cm MAE | Stadiometer / tape, consented participants | PROVISIONAL |
| Chest / waist / hip girth | ≤ 5 cm MAE, reported with uncertainty | Tape measurement protocol | PROVISIONAL |
| Size recommendation | Matches the participant's self-reported best-fit size in ≥ 70 % of cases | Participant study | PROVISIONAL |

> Ground truth follows **"measure, compare, discard"** (human decision 2026-11-08, [ADR-0008](decisions/0008-no-storage-of-peoples-data.md); [consent protocol](privacy/ground-truth-consent-protocol.md), DRAFT): a consenting tester's tape measurements and self-reported size are compared live in memory, and only anonymous error numbers (for example "waist: +2.1 cm", "size: match") are kept. No images, names, linkable codes or body data are stored.

> Single-camera measurements are **estimates**. The numbers above are hypotheses to test, not commitments. Centimetre-level accuracy is not assumed.

## Asset & fitting targets
| Metric | Proposed target | Status |
|---|---|---|
| Garment GLB | ≤ 50k triangles, ≤ 2 × 2048² textures | PROVISIONAL |
| Jewellery GLB | ≤ 20k triangles | PROVISIONAL |
| Asset dimension error vs catalogue | ≤ 2 % | PROVISIONAL |
| Garment–body penetration | ≤ 5 mm max on fixture bodies | PROVISIONAL |
| Fitting + physics frame cost (CPU or GPU, record which) | ≤ 8 ms p95 | PROVISIONAL |

## Privacy & security targets

Requirement IDs: `SEC-nn` in the [threat model § 7](threat-model.md#7-security-requirements) ([ADR-0005](decisions/0005-security-baseline.md)), `PRIV-nn` in [privacy-requirements.md](privacy/privacy-requirements.md). Every verification below is planned and **NOT TESTED**. Rows citing G26 were added at the A-3/A-4 merge and approved by the human at the Phase A gate on 2026-11-08.

| Requirement | Implemented by | Verification (planned) | Status |
|---|---|---|---|
| Zero customer-derived data transmitted off-machine (verified by egress monitoring) | SEC-11, SEC-12, SEC-16, SEC-18, SEC-20, SEC-23, SEC-26; PRIV-01, PRIV-03 | **SEC-18 / PRIV-34 egress test** (Phase E, task E-2): packet capture on every non-loopback interface during scripted fixture sessions plus one consented live session, process attribution, canary search; pass = zero non-loopback packets from the service or browser | REQUIRED (hard constraint, not a hypothesis) |
| Session data (frames, landmarks, masks, meshes, measurements, fit state) deleted at session end or on timeout | SEC-05 (token invalidated), SEC-16, SEC-27; PRIV-17, PRIV-18, PRIV-20, PRIV-21 | Unit tests per end trigger with post-purge store counts; E2E for each UI path; SEC-16 canary scan | REQUIRED (retention values: [PRIV-17](privacy/privacy-requirements.md#priv-17--retention-schedule-enforced-by-timers), proposed, pending H-02) |
| **No feature exists that saves images or other data of people** (human decision 2026-11-08, [ADR-0008](decisions/0008-no-storage-of-peoples-data.md); replaces "no raw frames persisted by default; debug capture opt-in") | SEC-06, SEC-16, SEC-17; PRIV-29 | Code/config scan for file, storage and recording APIs on the session path (C-0/CI); contract tests reject `debugCapture` and a receipt with `retained`; a full fixture session writes no new files (directory diff) and no browser storage; SEC-16 canary scan | REQUIRED |
| Local services bound to loopback only | SEC-01, plus SEC-02 to SEC-05, because loopback alone does not isolate the service on a shared machine | SEC-01 to SEC-05 tests (C-0 and Phase E); `Get-NetTCPConnection -State Listen` | REQUIRED (subject to the Phase A threat model, now written) |
| No customer-derived data in logs: a session run with canary/marker values leaves none of them in logs, console captures, crash-dump folders or `%TEMP%` | SEC-17, PRIV-27, PRIV-28 | Log-formatter unit test (C-0); Phase E canary/marker scan (SEC-17, PRIV-27 `Canary`) | **REQUIRED** (approved at the Phase A gate 2026-11-08, G26) |
| No persistent browser storage of customer data (no web storage, IndexedDB, Cache API, OPFS, cookies or service workers; no autofill or session restore) | PRIV-24, PRIV-26, SEC-12, SEC-16 | Static lint in CI; E2E storage inspection; canary scan of the browser profile directory | **REQUIRED** (approved at the Phase A gate 2026-11-08, G26) |
| Purge completes ≤ 1 s after any end trigger (service and browser); idle timeout 30 s without a person; absolute maximum session 15 min | PRIV-17 (R2, R5, R10, R11), PRIV-18, PRIV-20 | Unit tests with an injectable clock; E2E timing runs (one at production values) | **REQUIRED** (approved at the Phase A gate 2026-11-08, G26) (values pending H-02) |
| The mirror works with every network adapter disabled (service start, warm-up, sessions, try-on) | PRIV-02, SEC-11, SEC-20 | E2E run with the network off on the mirror machine | **REQUIRED** (approved at the Phase A gate 2026-11-08, G26) |
| Full-disk encryption on before any session with a member of the public (*future public deployment*; PoC machine status open, G19) | SEC-15 (PoC-must), PRIV-33 (overview § 11 resolution C8) | `manage-bde -status` (admin; status lines only) in evidence | **REQUIRED** (approved at the Phase A gate 2026-11-08, G26) |
| Kiosk-escape test passes on the target machine (*future public deployment*; every shortcut, gesture, browser UI path and USB test in threat T-30/T-31) | SEC-12, SEC-13, SEC-14 | Written kiosk-escape script run on the target machine, result per item (Phase E, task E-1) | **REQUIRED** (approved at the Phase A gate 2026-11-08, G26) |
| DPIA and legal review completed, notice and signage approved, before any demo with members of the public (*future public deployment*; PoC demos are internal only) | PRIV-36, PRIV-13, PRIV-12; threat model H4 (never on the dev laptop) | Inspection: DPIA and approvals recorded on the task board | **REQUIRED** (approved at the Phase A gate 2026-11-08, G26) |
