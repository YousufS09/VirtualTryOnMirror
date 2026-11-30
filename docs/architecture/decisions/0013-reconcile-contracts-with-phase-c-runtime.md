# 0013 — Reconcile the data contracts with the Phase C runtime

- **Status**: Accepted 2026-11-30 (human choice: option A, in chat)
- **Date**: 2026-11-30
- **Owner**: Software Architect (contracts), Backend Architect (service), Test Automation Engineer (C-0)
- **Approval**: Required. Changes either the contracts (breaking, CLAUDE.md rule 7) or the runtime (architecture, CLAUDE.md rule 8). Implemented 2026-11-30 for the schema and checks; no runtime change.

## Context

Two designs now exist side by side:

1. **Contract design** (ADR-0002, ADR-0007, `contracts/stream-envelope` 0.4.0, `session-api` 0.5.0, `perception-frame` 0.2.0). The browser captures the camera and sends frames to the service. Messages use `VTM1` binary framing with a typed header, `hello`/`hello_ack` negotiation, heartbeats (≥1/s), `session_state`, and blob sections. Sessions are created with `POST /sessions` and carry a `sessionToken`. Perception output is `persons[]` with `trackId`, `frameId`, `timestampMs` and `camera_m` landmarks.
2. **Phase C runtime** (ADR-0001 as amended 2026-11-12, `backend/mirror_service`). The Python service owns the camera and runs MediaPipe. The stream is a `uint32`-length JSON header (`t`, `w`, `h`, `pose`, `world`, `mw`, `mh`, `ms`), then JPEG and mask bytes. There is one per-run token, no sessions, no `hello`, and no heartbeats. Start, end and continue are JSON control messages added in C-5.

The contract design was written before the 2026-11-12 change. Nothing was built to it. The contract tests (C-0) cannot pass against the runtime as it is.

## Options

**A. Update the contracts to the Phase C runtime (recommended by this draft).**
- Rewrite `stream-envelope` and `perception-frame` for the Python-owns-camera stream: JSON header plus binary blobs, the Phase C fields, and the control messages (`start`, `continue`, `end`; events `person_lost`, `max_warning`, `session_ended` with receipt).
- Keep the session-level ideas that still apply (token, receipt, timers R1–R6 from PRIV-17) and drop what needs a browser-capture design.
- Defer `POST /sessions`, `DELETE` and the session API until a real multi-session need appears. Mark those paths as "not in PoC".
- Pros: the contracts describe working code; C-0 can pass; least new work.
- Cons: a breaking contract change (session-api 0.5.0 → next version, stream-envelope 0.4.0 → next version). ADR-0005/0007 security text on `sessionToken` must be reconciled with ADR-0012.

**B. Implement the contracts as written (browser captures, `VTM1` framing, session API).**
- Reverses the 2026-11-12 architecture change: frames go from the browser to Python again, which the B-6 transport benchmark has not measured.
- Requires the session API, `VTM1` framing parser, `hello`/`hello_ack`, heartbeats and the full receipt flow.
- Pros: matches the written architecture and privacy text.
- Cons: largest effort; reopens a decision already approved; B-6 benchmark (frame upload cost) still open.

**C. Keep the contracts as design targets and mark the runtime as a prototype (the option 2 I described before).** Least work, but C-0 stays blocked.

## Decision needed

Choose A, B or C. This draft recommends **A**, because it keeps the approved architecture, matches the code that exists, and lets contract tests start. It needs a human decision on whether the privacy requirements' session wording (PRIV-17/18/21, which assume `DELETE` and `sessionToken`) stays as the target or is revised.

## Consequences (for A)

- New contract versions with a changelog entry; `evidence/` checks rerun.
- ADR-0002, ADR-0005, ADR-0007 and ADR-0012 gain a supersession note for the transport and session parts.
- C-0 becomes implementable: the example messages and the running stream are checked against the same schemas.
- C-5 remainder (`DELETE`, heartbeats, touch-idle) is then either dropped or re-scoped under option A.

## Evidence

Produced: [evidence/2026-11-30-contract-a-live-check](../../../evidence/2026-11-30-contract-a-live-check/README.md). Live messages validate; 9 negative cases rejected. The C-5 remainder (`DELETE`, heartbeats, touch-idle) is not in the PoC schema and is dropped for the PoC.
