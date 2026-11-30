# Evidence: C-0 contract test harness (2026-11-30), partial

Task: [task-board C-0](../../docs/agents/task-board.md). Goal: check that `contracts/` schemas, their examples, and the code that sends/reads messages agree.

## Executed

| Check | Command | Result |
|---|---|---|
| Contract examples (existing v0.5 checker, run as baseline) | `"C:\Users\Mohamed Yousuf\AppData\Local\Programs\Python\Python311\python.exe" -I evidence/2026-11-08-contracts-v0.5/check_examples.py .` | exit 0; valid=63, reject=120, structural/framing checks=157, failures 0 ([contract-examples-baseline.log](contract-examples-baseline.log)) |

Notes:
- `jsonschema` is not installed in `backend/.venv` or `frontend/node_modules`. The baseline ran with the user's system Python 3.11 (jsonschema 4.21.1). No package was installed. Adding a validator to the project venv needs approval (CLAUDE.md rule 8).
- Framing section of the checker is stdlib only and tests no implementation.

## Finding: the running Phase C protocol is not the contract protocol

The Phase C stream (`backend/mirror_service/protocol.py`, `app.py`) sends: a JSON header with `t`, `w`, `h`, `pose` (33 x `[x,y,z,visibility]`), `world`, `mw`, `mh`, `ms`, then a JPEG and a mask. Framing is `uint32` lengths, not `VTM1`.

The contracts describe a different stream:
- `perception-frame.schema.json` (0.2.0) requires `contractVersion`, `sessionId`, `frameId`, `timestampMs`, `image`, `persons`, `source`, with `additionalProperties: false`. Phase C has none of these names and no `persons` array.
- `stream-envelope.schema.json` (0.4.0) defines `VTM1` framing and session messages (`hello`, `heartbeat`, `session_ended`). Phase C has none of them.
- Session routes (`/sessions/**`, `DELETE`) are in `session-api.openapi.yaml` and are not implemented.

Consequence: a contract test against the running app would fail for every message. Making C-0 a real code-to-contract test needs one of:
1. An adapter in the service that maps Phase C output to `perception-frame` 0.2.0 and `stream-envelope` 0.4.0, plus contract-compliant session messages. This is the Phase D/session-API scope.
2. A decision that Phase C is a prototype protocol, documented as such, with contract tests starting when the session API is built.

Decision needed from the human (option 1 or 2). Option 1 is larger and changes the wire format (ADR needed if it changes contract use).

## Not tested

- Any test of the running service against the contracts (none can pass without option 1 or 2).
- TypeScript validation (Ajv) of frontend messages: no Ajv installed; would need approval.
- C-0 fuzz/property tests on framing parser: no `VTM1` parser exists.
