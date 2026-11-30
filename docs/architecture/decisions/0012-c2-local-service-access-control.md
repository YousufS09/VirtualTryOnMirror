# 0012 — C-2 access control for the clothing PoC service

- **Status**: Proposed (awaiting human review; implementation started 2026-11-30 against this text)
- **Date**: 2026-11-30
- **Owner**: Backend Architect (C-2), with Frontend Developer for the browser side
- **Approval**: Required. It changes how the browser obtains a secret (a delivery mechanism not yet approved). Narrows [ADR-0005](0005-security-baseline.md) for the Phase C single-session service; it does not change [ADR-0007](0007-session-lifecycle-and-stream-v0-4.md) contracts.

## Context
The Phase C service (`backend/mirror_service`) streams camera frames and pose data over `ws://127.0.0.1:8765/ws`. Today it checks only the `Origin` header on the WebSocket upgrade. It has no Host check, no secret, and no response headers. Consequences, per the threat model:

- A local process that does not send an `Origin` header can read frames (T-02, SEC-05). The Origin check does not stop it.
- A DNS-rebinding page is stopped only indirectly, by its Origin (T-05, SEC-03). A Host allowlist is missing.
- Responses carry no `Cache-Control: no-store` or security headers (SEC-10, PRIV-25).

ADR-0005 decided a per-session bearer token and a strict Host allowlist for the full session API (`/sessions/**`, ADR-0007). The Phase C service has no session API yet. It needs the same protections for its single `/ws` stream and its static pages.

## Decision
1. **Host allowlist.** Every HTTP and WebSocket request must have `Host` exactly equal to `127.0.0.1:<PORT>`. Otherwise respond 421 (HTTP) or close the upgrade. `localhost` is refused, as in ADR-0005, so there is one canonical origin.
2. **Per-run token.** At start-up the service generates `token = secrets.token_urlsafe(32)` (256 bits, CSPRNG). It is held in memory only, never written to disk, logs or evidence (ADR-0008, PRIV-27). It lasts until the process exits.
3. **Token delivery to the browser.** The service prints one URL, `http://127.0.0.1:<PORT>/#t=<token>`. The fragment is never sent to the server. The frontend reads `location.hash`, keeps the token in a JavaScript variable, and calls `history.replaceState` to remove it from the address bar. The token is not stored in `localStorage`, `sessionStorage`, cookies or IndexedDB (SEC-16, PRIV-20).
4. **WebSocket auth.** The browser offers subprotocols `["vtm.v1", "vtm.auth.<token>"]`. The server compares the token with `hmac.compare_digest`. If it is missing or wrong, the server closes with 1008 before accepting. On success it accepts with subprotocol `vtm.v1` and never echoes the token (ADR-0005 decision 4).
5. **Origin check kept.** `/ws` still requires an allowlisted `Origin`. HTTP non-GET requests are not added in Phase C (none exist).
6. **Response headers on every response** (including errors): `Cache-Control: no-store`, `X-Content-Type-Options: nosniff`, `Referrer-Policy: no-referrer`. The existing CSP `<meta>` in `frontend/index.html` is kept; the same policy is also sent as a header.
7. **Public routes.** `/health` stays unauthenticated (it reports only `status` and whether a viewer is connected). Static frontend files are served without the token, as ADR-0005 allows for non-customer data.

## Scope and limits
- Same-user local code can read the token from the browser or the console. This is accepted residual risk R1 in the threat model. The control protects against other accounts, scripts and pages that do not hold the token.
- The token exists only for one service run. Restarting the service invalidates the old URL.
- Out of scope here: the `/sessions` API and its 401/421/403 order (ADR-0007), C-0 contract harness, kiosk policy (C-3), OS hardening (C-4), privacy controls (C-5).

## Consequences
- **Behaviour change for the developer.** The URL printed at start-up must be opened with its `#t=` fragment. A bare `http://127.0.0.1:8765/` loads the page but shows "not connected" until the token is supplied.
- **Dev server.** `npm run dev` on port 5173 uses the same mechanism: the token is passed as `#t=` on the 5173 URL and sent to `ws://127.0.0.1:8765/ws`.
- **Tests.** Backend: wrong Host → 421; missing or wrong token → WebSocket 1008; correct token → accepted with `vtm.v1` and token not echoed; `no-store` on every response. Frontend: token read from the fragment and removed from the URL.
- **Not tested until run.** Browser behaviour with subprotocols (Chromium fails a connection when the client offers subprotocols and the server selects none; the server must select `vtm.v1`).
- **Contract changes.** None to `contracts/`. Phase C does not use the session contracts.

## Evidence
`evidence/2026-11-30-c2-access-control/` (to be written when the tests run).
