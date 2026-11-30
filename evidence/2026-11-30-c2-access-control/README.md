# Evidence: C-2 access control (2026-11-30)

Scope: [ADR-0012](../../docs/architecture/decisions/0012-c2-local-service-access-control.md). Host allowlist, per-run token on `/ws`, `no-store` and security headers, browser token from URL fragment.

## Commands and results (all executed, GPU not used by these checks)

| Check | Command | Result |
|---|---|---|
| Backend tests | `cd backend && .venv/Scripts/python.exe -m pytest -q` | 21 passed, exit 0 ([backend-pytest.log](backend-pytest.log)) |
| Frontend typecheck | `cd frontend && npx tsc --noEmit` | exit 0 ([frontend-tsc.log](frontend-tsc.log)) |
| Frontend tests | `cd frontend && npx vitest run` | 13 passed, exit 0 ([frontend-vitest.log](frontend-vitest.log)) |
| Frontend build | `cd frontend && npm run build` | exit 0 ([frontend-build.log](frontend-build.log)) |

Backend tests cover: Host rejection on HTTP (421) and WebSocket (1008); Origin rejection; missing, wrong, duplicate and absent `vtm.v1` tokens (1008); accepted token gets `vtm.v1` and never echoes the token; `no-store`, `nosniff`, `no-referrer` and CSP on responses.

## Live smoke test (service run on 127.0.0.1:8765, curl)

- `GET /health` with `Host: 127.0.0.1:8765` → `HTTP/1.1 200 OK` with `cache-control: no-store`, `x-content-type-options: nosniff`, `referrer-policy: no-referrer`, CSP header.
- `GET /health` with `Host: evil.example:8765` → `421 Misdirected Request`.
- `GET /health` with `Host: localhost:8765` → `421 Misdirected Request`.
- `GET /` (frontend build) → `200 OK`, `cache-control: no-store`.

## Not tested

- Real camera and browser WebSocket session end-to-end (needs the camera and a browser with the printed URL). NOT TESTED.
- Chromium subprotocol negotiation in a real browser. NOT TESTED (covered only by the Starlette test client).
- ADR-0012 is Proposed; human review pending.

## Privacy note

The service prints the per-run token once to its console. Nothing is written to disk. The smoke-test output file that contained the token was deleted.
