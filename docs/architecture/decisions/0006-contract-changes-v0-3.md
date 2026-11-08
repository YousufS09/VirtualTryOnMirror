# 0006 — Contract changes v0.3 (security and privacy merge)

- **Status**: Accepted (2026-11-08, human approval at the Phase A gate: "Approve all recommendations"; see [phase-a-gate.md](../phase-a-gate.md#decision-record-2026-11-08))
- **Amendment 2026-11-08 ([ADR-0008](0008-no-storage-of-peoples-data.md), human decision; added by A-12; the text below is kept as history)**: debug capture no longer exists. Item 6 (`Session.debugCapture`) and the `retained` part of item 8 are **superseded**: session-api 0.5.0 removes `Session.debugCapture`, and session-common 0.2.0 removes `retained` and `RetainedCategory`. Item 5 still holds (a create request containing `debugCapture` gets 400). Conflict resolutions C2 (read-only flag) and C6 (debug capture with the public) are superseded the same way.
- **Date**: 2026-11-08
- **Owner**: Software Architect (merge of the A-3 and A-4 proposals)
- **Approval**: Required at the Phase A exit gate (human), together with [ADR-0005](0005-security-baseline.md) (threat model H11). CLAUDE.md rule 7 requires an ADR for breaking contract changes. Consumer sign-off (Backend Architect, Frontend Developer, Human Perception Engineer, Product Digitisation Engineer, XR Immersive Developer) is requested with task A-8 and C-0. [ADR-0004](0004-contract-conventions-v0-2.md) is unchanged and still governs the v0.2 conventions (frame, clock, references).

## Context
The Security Architect (task A-3: [threat model](../threat-model.md), [ADR-0005](0005-security-baseline.md)) and the Privacy Engineer (task A-4: [privacy requirements](../privacy/privacy-requirements.md), [data inventory](../privacy/data-inventory.md)) worked in parallel and each proposed changes to the same contracts without applying them. Applied separately, they would conflict in places (token naming, what a purged session returns, debug capture, asset formats). This ADR applies **all** proposed changes in one version step, so producers and consumers move once.

Drivers:
- **Security**: SEC-05 (session token on every session route and the stream), SEC-03/SEC-04 (Host and Origin checks, documented as responses), SEC-06 (debug capture not settable through the API), SEC-07 (stream limits), SEC-08 (generic errors), SEC-09/SEC-11 (asset serving allowlist, GLB only), SEC-10 (`no-store`).
- **Privacy**: PRIV-12 (notice version), PRIV-17 (retention values), PRIV-18 (one purge path), PRIV-21 (accurate deletion receipt), PRIV-25 (`no-store` on all session responses), PRIV-27 (no input echo), PRIV-29 (operator-only debug capture, read-only indicator), PRIV-05/PRIV-07 (bystanders and face data).
- No producer or consumer code exists yet, so the migration cost today is zero. The cost is in tests and mocks written from now on (C-0, `InProcessMirrorService`).

## Options considered
| Option | Pros | Cons | Licence | Measured evidence |
|---|---|---|---|---|
| **One combined step: session-api 0.3.0, product-asset 0.3.0, stream-envelope 0.2.0** | Consumers migrate once; conflicts resolved in one place; one ADR to approve | Larger single change | n/a | Schema checks only ([evidence](../../../evidence/2026-11-08-contracts-v0.3/README.md)) |
| Two steps (security first, then privacy) | Smaller diffs | Two migrations; the receipt and request bodies would change twice | n/a | n/a |
| Defer all changes to Phase C | No work now | C-0 and the walking skeleton would be built on contracts known to be unsafe (any client could enable debug capture; no stream authentication) | n/a | n/a |

| Sub-question | Options | Chosen |
|---|---|---|
| What does a request for an ended or unknown session get? | (a) 404, as PRIV-18's verification text says; (b) **401 whenever there is no token valid for an active session with that id** | (b): no oracle for which session ids exist or existed; the token check runs before any lookup; satisfies SEC-05. PRIV-18's intent (nothing retrievable after purge) holds |
| Asset format | (a) `glb` or `gltf` without external URIs; (b) **`glb` only** | (b): the schema cannot see URIs inside a `.gltf` file, SEC-09 serves `.glb` only, SEC-11/SEC-21 already require embedded buffers |
| `debugCapture` in a create request | (a) ignored; (b) **rejected with 400** | (b): fails loudly; enforced by `additionalProperties: false` |
| Perception-frame privacy note | (a) bump to 0.3.0; (b) **description only, version unchanged** | (b): no validation rule changes, and a bump would force every producer, consumer and the envelope `$ref` to move for documentation. The human may prefer (a) at the gate; the README rule "any change bumps the minor version" is read as "any change to validation or semantics" |

## Decision
Apply the following, all **Proposed** until the Phase A gate.

### session-api 0.2.0 → 0.3.0 (breaking)
1. **Session token** (SEC-05): `Session.streamToken` is removed. `POST /sessions` returns `SessionCreated`, the only schema with `sessionToken` (≥ 256 bits, base64url, pattern `^[A-Za-z0-9_-]{43,128}$`). `Session` (GET, PUT) is closed with `unevaluatedProperties: false`, so it cannot carry the token.
2. **Security schemes**: `sessionBearer` (HTTP bearer) on every `/sessions/{sessionId}/**` HTTP operation; `streamSubprotocol` on the stream: the client offers `vtm.v1` and `vtm.auth.<token>`, the server selects `vtm.v1` and never echoes the token. Public routes (`/health`, `/calibration`, `/products`, `/assets`, `POST /sessions`) have `security: []`.
3. **Responses**: 401 (no valid token for an active session; unknown, ended and purged sessions get the same 401), 421 (Host not exactly `127.0.0.1:<port>`) on every route, 400 for Origin, `Sec-Fetch-Site`, Content-Type and validation failures, 403 for Origin on the stream upgrade, 409 for a second stream.
4. **`sessionId`** pattern `^[A-Za-z0-9_-]{22,64}$` (≥ 128 bits, base64url), shared by the path parameter, `Session` and `DeletionReceipt`.
5. **Create request**: `debugCapture` removed (SEC-06, PRIV-29); `noticeVersion` required (PRIV-12), pattern `^[A-Za-z0-9._-]{1,32}$`; the request body is required.
6. *(Superseded by ADR-0008: removed in session-api 0.5.0.)* **`Session.debugCapture`**: required, read-only boolean so the UI can show the indicator (PRIV-14, PRIV-29). `maxEndsAt` is now required.
7. **Retention values in the descriptions** of `expiresAt`/`maxEndsAt`/`DELETE`: R1 start timeout 30 s, R2 30 s without a person, R3 180 s without interaction + 20 s prompt, R4 track lost 10 s + 20 s prompt, R5 15 min maximum, R6 stream lost (3 s silence), purge ≤ 1 s (R10). Values are PRIV-17 proposals pending human decision H-02.
8. **Deletion receipt** (PRIV-21): `logs` removed from `categories` (logs hold no customer data and are not deleted, so listing them made the receipt false); categories `body_shape`, `user_inputs`, `session_state` added; new required `retained` (what debug capture kept in DS9; empty otherwise; removed by ADR-0008) and `verified` (post-purge store counts were 0); `uniqueItems`; closed object. Reasons come from the shared `EndReason` enum, which adds `start_timeout` and `stream_lost`.
9. **Caching**: `Cache-Control: no-store` on every response under `/sessions/**`, including `POST /sessions` and errors (SEC-10, PRIV-25).
10. **Errors** (SEC-08, PRIV-27): `Error` is closed (`additionalProperties: false`) with `code` (pattern), fixed `message` (≤ 200 characters) and an optional `field` path; it never echoes input, so FastAPI's default 422 body (which has an `input` member) is not contract-valid.
11. **Assets** (SEC-09): `/assets/{assetFile}` pattern allows only dot-separated `[A-Za-z0-9_-]` segments that start with a letter or digit and end in lower-case `.glb`; it rejects `..`, a leading or trailing dot and Windows device names (`CON`, `PRN`, `AUX`, `NUL`, `COM0-9`, `LPT0-9`, any case, with or without an extension); maximum 128 characters. Serving is by allowlist lookup, never a path join.

### product-asset 0.2.0 → 0.3.0 (breaking)
12. `asset.format` is `const: glb` (embedded buffers and images, no external URIs; the offline approval gate checks inside the file). `asset.uri` uses the same file-name pattern as item 11 under `/assets/`.

### stream-envelope 0.1.0 → 0.2.0 (breaking)
13. `blobs[].shape` is **required** on `frame` messages, with 2 or 3 dimensions.
14. The SEC-07 limits are documented in the schema description: maximum message size from the negotiated frame size (never the 16 MiB library default), header ≤ 64 KiB, blob ranges inside the message and non-overlapping, `byteLength` = product(`shape`) × dtype size, frame dimensions ≤ the accepted `processWidth`/`processHeight`, unknown fields rejected, server-side `maxInFlight`, no permessage-deflate, connection/rate/idle limits. Violations drop or close without echoing values.
15. `sessionEndedPayload.reason` gains `start_timeout` and `stream_lost`; it equals the Session API `EndReason` enum. Subprotocol `vtm.v1` documented.

### perception-frame 0.2.0 (no version change)
16. Description only: non-primary persons carry only `trackId`, `bbox`, `confidence`; no face-mesh or face-landmarker landmarks; `trackId` restarts per session (PRIV-04, PRIV-05, PRIV-07). JSON Schema cannot compare `trackId` with `primaryTrackId`, so C-0 tests enforce rule 1 on fixtures.

### Conflict resolutions between the two reports
| # | Topic | A-3 (security) | A-4 (privacy) | Resolution |
|---|---|---|---|---|
| C1 | Token name and scope | `sessionToken` on all session routes and the stream | PRIV-18, PRIV-27 and D18 say `streamToken` (written before ADR-0005) | `sessionToken`. Wherever the privacy documents say `streamToken`, the rule applies to `sessionToken` (those documents were not edited) |
| C2 | Debug capture in the API | Remove from the request; "400 or ignored" | Remove from the request; add read-only `Session.debugCapture` | Both: removed, read-only flag added, request containing it → **400** (stricter than "ignored"). *Read-only flag superseded by ADR-0008 (removed in session-api 0.5.0); the 400 stands* |
| C3 | Ended or unknown session | 401 for missing, wrong or ended-session tokens | PRIV-18 verification: `GET` and repeated `DELETE` → 404 | **401** uniformly (no existence oracle). PRIV-18's verification step should expect 401; the Privacy Engineer is asked to confirm |
| C4 | Asset format | `.glb` only (SEC-09) or "no external URIs for gltf" | n/a | **`glb` only** |
| C5 | `no-store` scope | `/sessions/**` | Every `/sessions/**` response including `POST /sessions` | Every response under `/sessions/**`, including 4xx |
| C6 | Debug capture with the public | Refused in store mode **unless** the human approved a consented test | Never while `publicDemo = true` | **Never** while the public-demo / store-mode setting is on (treated as one operator setting; the Backend Architect names it in C-1). Consented tests run without that setting. *Superseded by ADR-0008: debug capture removed for everyone* |
| C7 | Error body | Generic codes only | Code plus field path, never input | Closed `Error` with `code`, fixed `message`, optional `field` |

Non-contract conflicts (CSP baseline, disk encryption priority, data-store numbering, log fields) are resolved in [overview § 11](../overview.md#11-security--privacy-boundaries--to-be-completed-by-a-3--a-4) and [poc-targets.md](../poc-targets.md).

## Consequences
- **Easier**: one migration for all consumers; the receipt is accurate; the schemas themselves now reject the main abuse cases (client-enabled debug capture, token in `GET` responses, traversal asset names, input-echoing errors, receipts claiming log deletion). Examples are checked in [evidence/2026-11-08-contracts-v0.3](../../../evidence/2026-11-08-contracts-v0.3/README.md).
- **Harder**:
  - every session call in the frontend and in `InProcessMirrorService` must carry the token; the fake must implement 401, the subprotocol reply and `no-store` so the frontend cannot drift (ADR-0005).
  - the service must replace FastAPI's default validation handler (its 422 body echoes input) and map Host failures to 421.
  - the PRIV-18 verification text (404 after purge) and the `streamToken` wording in the privacy documents are now stale; they are not edited here (A-4 owns them).
  - `asset.format: glb` means any `.gltf` supplier file must be converted to GLB offline (B-3).
- **Not enforceable by schema** (C-0 or service tests needed): bystander field restriction, byte-level stream limits, `byteLength` consistency, `expiresAt`/`maxEndsAt` arithmetic, header checks, token comparison, the purge itself.
- **Version table after this ADR**: session-api 0.3.0, product-asset 0.3.0, stream-envelope 0.2.0; perception-frame, body-model, measurements, fit-state 0.2.0; camera-calibration 0.1.0.
- **Follow-up**: C-0 contract tests for v0.3 in Python and TS (seed: the v0.3 checker); service security middleware (C-2); privacy controls in the walking skeleton (C-5). See the [task board](../../agents/task-board.md).
- **Reversibility**: high while no code exists. The token-check order (C3) and GLB-only (C4) can be relaxed later with a minor bump if a real need appears.

## Evidence
[evidence/2026-11-08-contracts-v0.3/](../../../evidence/2026-11-08-contracts-v0.3/README.md): schema meta-validation, OpenAPI parse, and valid/invalid synthetic examples, including the OpenAPI component schemas. These show what the schemas accept and reject. They do not show that any implementation follows them (none exists).
