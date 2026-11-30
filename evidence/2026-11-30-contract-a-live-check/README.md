# Evidence: contract option A, live check (2026-11-30)

Scope: [ADR-0013](../../docs/architecture/decisions/0013-reconcile-contracts-with-phase-c-runtime.md) option A. New contract [mirror-stream.schema.json](../../contracts/mirror-stream.schema.json) 0.1.0 describes the Phase C service's wire format. This folder checks the real service code against it.

## Method

1. `capture_messages.py` runs the real `backend/mirror_service` app through Starlette's test client, with a **fake camera** (blank synthetic frames) and **fake perception** (a synthetic pose for two frames, then no person). Timers are shortened for the run (`PERSON_LOST_PROMPT_S = 0.05`, `PERSON_LOST_END_S = 60`). No webcam, no person and no real image is used. Output: [messages.json](messages.json) (synthetic values only).
2. `validate_messages.py` validates each recorded message against the right part of the schema, using the system Python 3.11 (jsonschema 4.21.1). It also checks 9 hand-written negative cases that must be rejected.

## Commands and results

| Step | Command | Result |
|---|---|---|
| Capture | `cd backend && PYTHONPATH=$(pwd) .venv/Scripts/python.exe -W ignore ../evidence/2026-11-30-contract-a-live-check/capture_messages.py ../evidence/2026-11-30-contract-a-live-check/messages.json` | exit 0; scenarios `normal`, `camera_error` |
| Validate | `"C:\Users\Mohamed Yousuf\AppData\Local\Programs\Python\Python311\python.exe" -I evidence/2026-11-30-contract-a-live-check/validate_messages.py . evidence/2026-11-30-contract-a-live-check/messages.json` | exit 0; frame_header 7, server_text 3, client_text 2 all PASS; 9 of 9 negatives REJECTED; total failures 0 ([validate.log](validate.log)) |

Message types covered live: frame headers with pose present and with pose null, `person_lost`, `continue` and `end` from the client, `session_ended` with receipt (`verified` true, reason `user_ended`), and the `error` message for a camera that cannot open.

Negative cases rejected: 32 pose landmarks; extra key in frame header; missing `ms`; old notice version; unknown client type; `session_ended` without `verified`; receipt with `logs` category; receipt with `retained`; error with empty text.

## Not covered

- `max_warning` (14 min) and `max_duration` (15 min) are not in the live run; they are tested with the fake clock in the backend tests only.
- `idle_timeout` and `start_timeout` receipts are not in the live run.
- The schema does not check binary framing (length prefixes, JPEG and mask byte counts). Covered only by the backend unit test of `pack_frame`/`unpack_frame`.
- Real camera, real perception, real browser. NOT TESTED.
- The live check uses the test client, not a real WebSocket server.
