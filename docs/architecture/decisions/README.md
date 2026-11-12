# Architecture Decision Records

Significant technical decisions are recorded here as ADRs: runtime placement, transport, model and library adoption, body representation, digitisation method, physics engine and contract-breaking changes.

## Conventions
- File name: `NNNN-short-title.md` (e.g. `0001-runtime-placement.md`), numbered sequentially
- Status: `Proposed` → `Accepted` / `Rejected` → `Superseded by NNNN`
- Experiments (Phase B) link their evidence folder
- Decisions involving restricted licences, external data processing or major architectural change record the **human approval** (who, date)
- Accepted ADRs are not rewritten: later changes are added as dated **Amendment** notes, and the old text stays as history

## Index
| ADR | Title | Status |
|---|---|---|
| [0001](0001-runtime-placement.md) | Runtime placement of pipeline stages (browser vs local Python) | **Accepted** 2026-11-08 (Phase A gate); **amended** 2026-11-08 (PoC machine = dev laptop, GPU may be used). Originally Proposed (2026-11-08; human approval at the Phase A gate; perception placement provisional until B-1) |
| [0002](0002-local-transport.md) | Local transport between the browser and the mirror service | **Accepted** 2026-11-08 (Phase A gate); **partially superseded by [0007](0007-session-lifecycle-and-stream-v0-4.md)** (decisions 2, 4, 7). Originally Proposed (2026-11-08; auth/binding answered by ADR-0005; Backend Architect review pending, done in A-8) |
| [0003](0003-stack-baseline.md) | Baseline development stack (frontend and backend) | **Accepted** 2026-11-08 (Phase A gate); **amended** (Python 3.12, G37; GPU and PoC machine, A-11). Originally Proposed (2026-11-08; nothing installed; licences preliminary) |
| [0004](0004-contract-conventions-v0-2.md) | Contract conventions v0.2 (coordinate frame, clock, references) | **Accepted** 2026-11-08 (Phase A gate). Originally Proposed (2026-11-08; breaking v0.1 → v0.2 contract changes) |
| [0005](0005-security-baseline.md) | Security baseline for the mirror machine | **Accepted** 2026-11-08 (Phase A gate); **amended** 2026-11-08 (decision 1 by [0007](0007-session-lifecycle-and-stream-v0-4.md); decision 2 superseded by [0008](0008-no-storage-of-peoples-data.md); telemetry, pickle weights and PoC scope, A-11). Originally Proposed (2026-11-08; Security Architect, A-3; depends on human decisions H1–H11 in the [threat model](../threat-model.md#9-decisions-needed-from-the-human)) |
| [0006](0006-contract-changes-v0-3.md) | Contract changes v0.3 (security and privacy merge) | **Accepted** 2026-11-08 (Phase A gate); **partially superseded by [0008](0008-no-storage-of-peoples-data.md)** (items 6 and 8: `Session.debugCapture`, `retained`). Originally Proposed (2026-11-08; breaking: session-api and product-asset 0.3.0, stream-envelope 0.2.0) |
| [0007](0007-session-lifecycle-and-stream-v0-4.md) | Session lifecycle and stream protocol v0.4 (backend review) | **Accepted** 2026-11-08 (Phase A gate, item G34; task A-10; breaking: session-api 0.4.0, stream-envelope 0.3.0, new session-common 0.1.0; `maxInFlight` choice deferred to B-6 per G35); contract versions moved on by [0008](0008-no-storage-of-peoples-data.md) (`RetainedCategory` removed) |
| [0008](0008-no-storage-of-peoples-data.md) | No storage of people's data (debug capture and study retention removed) | **Accepted** 2026-11-08 (**human decision**; task A-12; breaking: session-api 0.5.0, stream-envelope 0.4.0, session-common 0.2.0; supersedes G15, G24) |
| [0009](0009-perception-stack-and-placement.md) | Perception stack and placement (MediaPipe Tasks in a browser Web Worker, GPU delegate) | **Accepted** 2026-11-12 (Phase B gate; amended: perception stays in Python) |
| [0010](0010-body-representation-and-scale-recovery.md) | Body representation (Anny parametric model, permissive) and scale recovery (user height; floor plane + camera height fallback) | **Accepted** 2026-11-12 (Phase B gate) |
| [0011](0011-physics-approach-cloth-and-chain.md) | Physics approach for cloth and jewellery chains (custom XPBD in the browser) | **Accepted** 2026-11-12 (Phase B gate) |

## Template

```markdown
# NNNN — <Title>

- **Status**: Proposed
- **Date**: YYYY-MM-DD
- **Owner**: <agent / person>
- **Approval**: <required? who/when>

## Context
What problem, which constraints (local-only, people's data never stored, licence; GPU allowed on the PoC machine), which targets in poc-targets.md.

## Options considered
| Option | Pros | Cons | Licence | Measured evidence |
|---|---|---|---|---|

## Decision
What we chose and why.

## Consequences
Trade-offs, follow-up work, contract changes, register entries.

## Evidence
evidence/<date>-<topic>/
```
