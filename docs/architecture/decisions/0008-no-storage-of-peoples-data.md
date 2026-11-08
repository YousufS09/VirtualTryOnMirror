# 0008 — No storage of people's data (debug capture and study retention removed)

- **Status**: Accepted (2026-11-08, **human decision**, recorded in [phase-a-gate.md](../phase-a-gate.md#decision-record-2026-11-08): "It should not be stored anywhere; that was what we decided.")
- **Date**: 2026-11-08
- **Owner**: Privacy Engineer and Security Architect (task A-12)
- **Approval**: Given by the human on 2026-11-08 (binding). CLAUDE.md rule 7 requires an ADR for the breaking contract changes below. This ADR **supersedes** gate items G15 (debug capture only with consented testers) and G24 (study data storage location), and the parts of [ADR-0005](0005-security-baseline.md) decision 2, [ADR-0006](0006-contract-changes-v0-3.md) items 6 and 8 (and conflict resolutions C2, C6) and [ADR-0007](0007-session-lifecycle-and-stream-v0-4.md) decision 3.5 that defined debug capture, `Session.debugCapture`, `RetainedCategory` and `DeletionReceipt.retained`. Those ADRs carry amendment notes; their history is kept.

## Context
Phase A designed a **debug capture** feature: an operator start-up flag that let the mirror service keep a minimised capture (landmarks and timings by default; frames, masks or meshes if the profile named them) of fixtures or consented participants in a store DS9 for 7 days, shown by a read-only `Session.debugCapture` flag and a "Recording for testing" indicator, and listed in the deletion receipt's `retained` field. The ground-truth consent protocol also planned a study store (DS13) for consented participants' images, body data and measurements for up to 90 days.

The human decided that **people's data is never stored anywhere**. People's data means frames, landmarks, masks, meshes, measurements and fit state, and anything derived from them that could describe a person. It is temporary and session-only: it is never written to disk, logs, evidence, browser storage or any study store, and never reused after the session, not even locally and not even for consenting testers. No AI training uses people's data.

Constraints: local-only (PRIV-01), [poc-targets.md](../poc-targets.md) privacy rows (zero customer-derived data off the machine; session data deleted at session end; no raw frames persisted). The PoC machine is the dev laptop and demos are internal only (same decision record), so the people concerned are the team and consenting testers.

## Options considered
| Option | Pros | Cons | Licence | Measured evidence |
|---|---|---|---|---|
| Keep debug capture, operator-only, consented testers only (G15 as approved) | Easier debugging of perception failures on real people | Contradicts the human decision; stores people's data; needs retention, ACLs, sweep, receipt field, indicator | n/a | none |
| Keep the API flag but disable the feature by configuration | Small contract diff | A dormant write path can be re-enabled by mistake; the contract still advertises it | n/a | none |
| **Remove the feature and every trace of it from the contracts and documents; require by test that no write path exists** | Matches the decision; smallest attack surface; the receipt can never imply that something was kept | Real-person failures must be debugged from live observation, anonymous counters, or synthetic and licensed fixtures that reproduce them | n/a | Schema checks only ([evidence](../../../evidence/2026-11-08-contracts-v0.5/README.md)) |

Accuracy checks against ground truth:
| Option | Pros | Cons |
|---|---|---|
| Study store with images and body data (v0 consent protocol) | Re-analysis possible later | Contradicts the decision |
| **"Measure, compare, discard"**: the tester's tape measurements are entered in a consented session, compared live in memory, and only anonymous error numbers (for example "waist: +2.1 cm") are kept | No people's data stored; still gives the accuracy evidence the PoC needs | No re-analysis with a newer algorithm; the comparison must be planned before the session |

## Decision
1. **Debug capture is removed entirely.** There is no operator switch, no `debugCapture` flag, no "recording" indicator, no DS9 store and no retention sweep for it. **No feature exists that saves images or other data of people** ([PRIV-29](../privacy/privacy-requirements.md#priv-29--no-feature-saves-data-of-people), [SEC-06](../threat-model.md#71-poc-must)). This is verified by a code/config scan and a test that no write path exists, not by a promise.
2. **Contract changes** (breaking; consumer sign-off with C-0):
   - **session-common 0.1.0 → 0.2.0**: `RetainedCategory` removed; `DeletionReceipt.retained` removed (no longer required or allowed). `verified` stays.
   - **session-api 0.4.0 → 0.5.0**: `SessionCommon.debugCapture` removed from `Session` and `SessionCreated` (closed objects, so a response containing it is invalid); the `RetainedCategory` alias removed; `CreateSessionRequest` still rejects `debugCapture` (400) through `additionalProperties: false`.
   - **stream-envelope 0.3.0 → 0.4.0**: its URN references now point to session-common 0.2.0, so the `session_ended` receipt can no longer carry `retained`. Framing and messages are otherwise unchanged.
3. **Ground-truth checks follow "measure, compare, discard"** ([consent protocol](../privacy/ground-truth-consent-protocol.md), DRAFT, needs human approval before use). Only anonymous error numbers are kept: no images, names, participant codes linkable to people, or body data. The study store DS13 is removed.
4. **Fixtures and evidence never contain real people's data**; only synthetic or licensed data ([tests/fixtures/README.md](../../../tests/fixtures/README.md), [evidence/README.md](../../../evidence/README.md), PRIV-30).
5. Operators, developers and agents never capture a session by other means (screenshots, screen recording, phone photos of the display); this is procedural, because the app cannot prevent it (SEC-06, T-43).

## Consequences
- **Easier**: no retention clock, sweep, ACL'd directory or encrypted study volume to build and test; the receipt can only say what was deleted and whether that was `verified`; the attack surface of T-11 and T-20 is gone; G15 and G24 need no further decision.
- **Harder**: failures seen with a real tester cannot be replayed later. They must be reproduced with synthetic or licensed fixtures, or diagnosed from the allow-listed, non-personal logs (PRIV-27) and live observation during the session. Accuracy re-analysis with a newer algorithm needs a new consented session.
- **Contract versions after this ADR**: session-api 0.5.0, stream-envelope 0.4.0, session-common 0.2.0; product-asset 0.3.0; perception-frame, body-model, measurements, fit-state 0.2.0; camera-calibration 0.1.0.
- **Documents updated (A-12)**: [contracts/README.md](../../../contracts/README.md), [overview](../overview.md), [privacy requirements](../privacy/privacy-requirements.md) (PRIV-14, PRIV-21, PRIV-29, PRIV-30, PRIV-31 and references), [data inventory](../privacy/data-inventory.md) (D22, DS9, DS13), [consent protocol](../privacy/ground-truth-consent-protocol.md), [threat model](../threat-model.md) (SEC-06, T-11, T-20, H6), amendment notes in ADR-0005, ADR-0006 and ADR-0007.
- **Follow-up**:
  - C-0: contract tests for v0.5 (seed: the [v0.5 checker](../../../evidence/2026-11-08-contracts-v0.5/README.md)).
  - C-1/C-2/C-5: the PRIV-29 verification: a static scan of `backend/` and `frontend/` for file, storage and recording APIs on the session path, plus a test that a full fixture session leaves no new files (directory diff) and no browser-storage entries.
  - Orchestrator: `evidence/2026-11-08-phase-a-review/phase_a_review.py` still asserts that `DeletionReceipt` has `retained`; that check now fails by design.
- **Reversibility**: re-introducing any storage of people's data needs a new human decision and a new ADR. The contract change itself is cheap while no code exists.

## Evidence
[evidence/2026-11-08-contracts-v0.5/](../../../evidence/2026-11-08-contracts-v0.5/README.md): schema meta-validation, OpenAPI parse, and valid/invalid synthetic examples, including rejection of a receipt with `retained` and of a `Session`, `SessionCreated` or `CreateSessionRequest` with `debugCapture`. These show what the schemas accept and reject, not that any implementation follows them (none exists).
