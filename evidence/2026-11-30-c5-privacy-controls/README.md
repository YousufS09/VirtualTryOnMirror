# Evidence: C-5 privacy controls, walkthrough subset (2026-11-30)

Scope: the Phase C single-session app (`/ws` stream), not the full session API. Requirements: [privacy-requirements.md](../../docs/architecture/privacy/privacy-requirements.md) PRIV-10 to PRIV-15, PRIV-17 (R1, R2, R4, R5 implemented), PRIV-18 (one purge path, simplified), PRIV-20, PRIV-21 (simplified receipt), PRIV-22 (no persistence), PRIV-24. Timer values are the proposed values, provisional until H-02 approval.

## What is implemented

- **Explicit Start (PRIV-10, R1):** the browser opens the WebSocket only after the Start button. The server opens the camera only after a `start` message with the current `noticeVersion`. No start within 30 s: closed (`start_timeout`).
- **Notice (PRIV-12):** notice text and `noticeVersion` `2026-11-30-1` (`backend/mirror_service/session.py`, `frontend/src/main.ts`). Wrong or missing version: closed 1008 before the camera starts. Notice wording is a placeholder pending Privacy Engineer and legal review.
- **Attract screen (PRIV-11):** no connection, no camera and no processing until Start.
- **Processing indicator and End (PRIV-14):** "Body analysis running" and "End & delete" are shown during a session. End sends `{"type":"end"}`.
- **Person-lost prompt (PRIV-15, R4 and R2):** 10 s without a person shows "Continue your session?" (Continue / End). 30 s without a person and no Continue ends the session (`idle_timeout`). Continue restarts the window.
- **Max duration (R5):** `max_warning` at 14 min, end at 15 min (`max_duration`).
- **Stream silence (R6, browser side):** 3 s without any server message ends the session on the page.
- **One purge path (PRIV-18, simplified):** every end reason calls `_finish_session`: camera stopped (joined), perception closed, one receipt sent.
- **Receipt (PRIV-21, simplified):** `{"scope":"mirror-service","reason":...,"categories":["frames","landmarks","masks"],"verified":...}`. `verified` is `true` only when the camera thread has stopped. The browser shows "deleted" only when `verified` is `true`.
- **Browser clearing (PRIV-20):** garment hidden, geometry and mask buffers zero-filled, canvases cleared, filters reset. Clearing runs before the outcome message is shown.
- **No browser storage (PRIV-24):** static test `frontend/tests/privacy.test.ts` fails on `localStorage`, `sessionStorage`, IndexedDB, Cache API, service workers, `MediaRecorder`, `captureStream`, `toBlob`, `toDataURL` and cookies in every `src/*.ts` file.

## Commands and results (executed, exit codes in the logs)

| Check | Command | Result |
|---|---|---|
| Backend tests | `cd backend && .venv/Scripts/python.exe -m pytest -q` | 30 passed, exit 0 ([backend-pytest.log](backend-pytest.log)) |
| Frontend typecheck | `cd frontend && npx tsc --noEmit` | exit 0 ([frontend-tsc.log](frontend-tsc.log)) |
| Frontend tests | `cd frontend && npx vitest run` | 18 passed, exit 0 ([frontend-vitest.log](frontend-vitest.log)) |
| Frontend build | `cd frontend && npm run build` | exit 0 ([frontend-build.log](frontend-build.log)) |

Backend tests use a fake clock for timers (`test_session.py`: start rules, person-lost prompt and end, Continue, max warning and end) and a fake camera and perception for the WebSocket flow (wrong notice closes before camera start; start then end returns `verified: true` receipt and stops the camera).

Note: the first vitest run after these edits failed with `Cannot read properties of undefined (reading 'config')` in all test files. Clearing `frontend/node_modules/.vite` and `.vitest` fixed it. Tests were not changed for this.

## Not implemented (deferred, C-5 remainder)

- R3 touch-idle prompt (no touch concept in the app yet).
- R7 to R9 bounded buffers: the pipeline keeps no buffers, but no test measures them (PRIV-19).
- PRIV-18 full store counts, session generation, 800 ms drain, post-purge count check.
- `DELETE` endpoint, heartbeats, session API `/sessions/**` (ADR-0007 scope).
- PRIV-23 pooled, zero-filled buffers (buffers are dropped, not pooled).
- PRIV-22 crash and restart tests (behaviour by design: no persistence; not tested).
- PRIV-13 signage, PRIV-16 staffing and accessibility: human items.
- `camera_error` receipt reason is not in the `EndReason` enum (session-common). Fix when the session API is built.

## NOT TESTED

- Browser end-to-end in a real browser with the real camera and a person in view.
- Timer values at production length in a real run (only fake-clock tests).
- Whether the "deleted" message wording is acceptable (PRIV-21 open item for the Privacy Engineer).
- Whether the notice text is accurate for the jurisdiction (LQ-01 to LQ-16 open).
