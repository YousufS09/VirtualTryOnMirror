# A-8 — Backend review of ADR-0002 and the Session API / stream envelope contracts

- **Task**: A-8 (completes A-2). **Reviewer**: Backend Architect. **Date**: 2026-11-08.
- **Reviewed**: [ADR-0002](../decisions/0002-local-transport.md) (local transport), [ADR-0005](../decisions/0005-security-baseline.md) and [ADR-0006](../decisions/0006-contract-changes-v0-3.md) where they touch transport; [session-api.openapi.yaml](../../../contracts/session-api.openapi.yaml) **0.3.0**; [stream-envelope.schema.json](../../../contracts/stream-envelope.schema.json) **0.2.0**; [overview.md](../overview.md) §§ 3–5, 8–10; [threat model § 7](../threat-model.md#71-poc-must) (SEC-01 to SEC-17); [privacy requirements](../privacy/privacy-requirements.md) PRIV-17 to PRIV-22, PRIV-25, PRIV-27.
- **Status of this document**: review findings only. No contract, ADR or overview text was edited; the orchestrator applies accepted changes.
- **Amendment note (2026-11-08, A-12)**: this review predates [ADR-0008](../decisions/0008-no-storage-of-peoples-data.md). Its mentions of the receipt field `retained` and `RetainedCategory` describe session-api 0.3.0; both were removed in session-common 0.2.0 because debug capture no longer exists. The findings are kept unchanged as history.
- **Evidence**: [evidence/2026-11-08-a8-backend-review/](../../../evidence/2026-11-08-a8-backend-review/README.md). The stdlib and jsonschema experiments in that folder were run (exit 0). **Everything about FastAPI, Starlette, Uvicorn and `websockets` is a judgement from documentation and is marked NOT TESTED**; none of them is installed. Section 5 of the experiments is a simulation model, not a measurement.

## Summary

The transport choice is sound and I confirm it: one HTTP/JSON control plane plus one binary WebSocket per session, the `VTM1` length-prefixed envelope, raw downscaled frames, the browser as the only clock master, by-reference payloads, and the token offered as a subprotocol. All of these can be built on FastAPI/Starlette/Uvicorn on Windows. On the Python side the envelope is cheap (5 µs to parse a frame header, measured). Nothing needs rework.

The gaps are in protocol semantics, not in the transport:
- **Liveness**: there is no heartbeat, so R6 ("3 s without a client message") would purge healthy sessions.
- **Timers**: the browser-side timers R3 and R4 have no owner on the wire, and DELETE cannot carry an end reason.
- **Receipts**: only DELETE delivers a receipt; the other end triggers do not.
- **Purge**: the purge does not say how it handles CPU work that cannot be cancelled.
- **Flow control**: `maxInFlight` cannot meet both the 15 Hz rate and the latency budget.
- **Unspecified rules**: the check order, the hello negotiation and the blob byte layout.

Each gap has a concrete fix. Most of the fixes are additive, but together they are breaking, so they need one more contract step (proposed **ADR-0007**: session-api 0.4.0 and stream-envelope 0.3.0) before C-0 starts.

| Severity | Count |
|---|---|
| Blocker | 0 |
| Major | 9 |
| Minor | 13 |
| Note | 5 |

Breaking = needs a contract version bump and an ADR (CLAUDE.md rule 7). Pre-1.0, any change to validation or semantics bumps the minor version ([contracts/README.md](../../../contracts/README.md#conventions), ADR-0006 reading).

---

## Major findings

### BA-01 — No liveness message, so R6 purges healthy sessions and the browser cannot detect a silent service (Major, breaking)
- **Location**:
  - session-api `openStream` description, lines 328–330 ("no client message arrives for 3 s while the session is active").
  - PRIV-17 R6 (privacy-requirements.md line 186).
  - overview § 9 rows "Camera lost mid-session" (line 218) and "Backend crash / WS drop" (line 227).
  - stream-envelope `type` enum (line 12).
- **Problem**: the client sends only `hello` and `frame`, so a client message is a frame. Frames stop in at least three legitimate cases:
  1. **The camera is lost.** Overview § 9 says the session continues until the idle timeout, but R6 purges it after 3 s.
  2. **The service is slow.** With `maxInFlight` = 1, the client may not send until the service answers. If perception stalls for more than 3 s (first inference after warm-up, a Defender scan, paging on 8 GB), the service declares its *own* stall to be client silence and purges.
  3. **During `calibrating`**, if the UI pauses uploads.

  The reverse direction has the same problem. The browser's rule "no message for 3 s means the service is lost" (overview line 227) fires whenever the client stops sending frames, because the service sends nothing unless it is answering a frame. There is also no message type that either side could use as a heartbeat (probe: `heartbeat` is rejected by the schema, [log § 1](../../../evidence/2026-11-08-a8-backend-review/a8-experiments.log)). The R6 wording also differs between documents: OpenAPI says "while active", the overview state diagram also applies it to `calibrating`, and nothing covers `created` with the socket open but no `hello`.
- **Proposed change**:
  1. Add a text message `heartbeat` in both directions with no blobs. Its payload is `{}` from the service; from the client it carries the activity fields in BA-02. Each side sends one at least every **1 s**, independently of frames and of `maxInFlight`.
  2. Redefine R6 as: "no message of any type from the peer for 3 s in any state after `hello_ack`, or the WebSocket closes". Add a **hello deadline**: the socket is open but no `hello` has arrived within 2 s, so close with code 4408 (BA-12). The session then continues to R1.
  3. Keep the WebSocket protocol ping (Uvicorn `ws_ping_interval`) only as a backstop for a dead TCP peer. Browsers answer pings automatically even when the page's main thread is hung, so a ping does not prove that the page is alive.
  4. Fix overview § 9 "camera lost": frames stop, heartbeats continue, and the session runs until R2 (no person, 30 s).
- **Breaking**: yes (new `type` value; stream-envelope 0.3.0).

### BA-02 — Timer ownership: R3/R4 depend on touch and prompt answers that only the browser sees; DELETE cannot carry an end reason; the browser is never told about state changes (Major, breaking)
- **Location**:
  - session-api `SessionCommon.expiresAt` (lines 585–596) and `DELETE` (lines 168–187).
  - overview § 8 (diagram lines 182–201 and text line 208).
  - PRIV-17 R2–R5.
- **Problem**:
  - **Touch timers**: `expiresAt` is computed by the service and includes R3 (180 s without touch, then a 20 s prompt) and R4 (track lost, then a 20 s prompt). Touches and prompt taps happen only in the browser, and nothing on the wire reports them. The service cannot refresh `expiresAt` on a touch, and it cannot know that the user tapped "Continue".
  - **End reason**: if the browser ends the session itself when a prompt goes unanswered, its only tool is `DELETE`, which has no reason. The receipt then says `user_ended` for what was an `idle_timeout`, which breaks PRIV-21's accuracy requirement.
  - **State changes**: the browser learns `created → calibrating → active`, a changed `expiresAt` and the 14-minute warning (R5) only by polling `GET /sessions/{id}`. The stream has no state message (probe: `session_state` is rejected).
- **Proposed change**: the **service owns every end timer (R1–R6)**, because it already owns the authoritative session state (overview line 207).
  - The client reports facts in its `heartbeat` payload: `{"interaction": bool /* touch since the last heartbeat */, "prompt": "none" | "still_trying_on" | "continue_session", "promptAnswered": bool}`. These are booleans and enums only; they are not customer-derived and they are allowed by PRIV-27.
  - The service sends a new message `session_state`, `{state, expiresAt, maxEndsAt, pending: null | "no_person" | "prompt_still_trying_on" | "prompt_continue_session" | "max_duration_warning", deadline}`, on every change. The browser renders countdowns and prompts from this message. It does not run end timers of its own, except the R6 loss detector.
  - Add an optional request body to `DELETE` with `{"reason": "user_ended"}` as the only value a client may send, so a DELETE never claims a timeout. If the human prefers browser-owned prompts, the alternative is to allow `"idle_timeout"` in that body. I do not recommend it: a hung browser would then never end the session (R6 would still catch it).
- **Breaking**: yes (stream-envelope new types; session-api `DELETE` body and descriptions).

### BA-03 — Only DELETE delivers a deletion receipt; races between end triggers are unspecified (Major, breaking)
- **Location**:
  - session-api `DELETE` (lines 168–205), `DeletionReceipt` (lines 663–699), `EndReason` (lines 700–706).
  - stream-envelope `sessionEndedPayload` (lines 195–204).
  - PRIV-18 (line 204), PRIV-21 item 6 (line 228), PRIV-20 (line 216).
- **Problem**:
  - **Missing receipts**: a receipt (`categories`, `retained`, `verified`) reaches the browser only when the end trigger was its own `DELETE`. For R1–R5, operator and shutdown, the browser gets `session_ended {reason, deletedAt}`, which has no `verified` (probe: adding receipt fields is rejected). PRIV-21 item 6 says the "deleted from this mirror" message needs the receipt, so for timer-ended sessions the UI either shows the message without knowing `verified`, or never shows it.
  - **DELETE racing a timer purge**: the token dies during the purge, so the user's `DELETE` gets **401** and no receipt, although the token was valid when the request arrived.
  - **DELETE retried after a lost response**: also 401, so the browser cannot tell "already ended" from "never existed".
  - **Duplicated enum**: `EndReason` is duplicated between the YAML and the envelope, and is kept equal only by a test.
- **Proposed change**:
  1. **One purge, one receipt**: the purge function builds exactly one receipt per session. It is idempotent, guarded by a per-session lock and an `ending` flag.
  2. **Deliver it on every path**: `session_ended.payload` becomes `{"receipt": DeletionReceipt}`, and the same object is the `DELETE` 200 body. With `stream_lost` the stream is gone, so the receipt is only logged (`session_purged`), as now.
  3. **DELETE racing a purge**: a `DELETE` whose token was valid when it arrived and which finds the session `ending` waits for that purge (≤ R10) and returns **200 with that purge's receipt**, which carries the real reason (for example `idle_timeout`). Any later `DELETE` gets 401. Document that the browser treats 401 on `DELETE` as "already ended" and clears.
  4. **Browser clearing triggers**: add **"any 401 from a `/sessions/**` route"** and **"any WebSocket close"** to PRIV-20's list. The browser's clearing is idempotent, and a stream close after its own `DELETE` is expected, not an error.
  5. **Shared definitions**: move `EndReason` and `DeletionReceipt` (and `DeletionCategory`, `RetainedCategory`) into one JSON Schema file (for example `contracts/session-common.schema.json`) and `$ref` it from both the OpenAPI file and the envelope. The test that keeps the duplicated enums equal is then no longer needed.
- **Breaking**: yes (envelope `session_ended` payload; session-api refs). The privacy documents need a matching wording update (PRIV-18 "returns or records", PRIV-20 triggers, PRIV-21.6). That is A-9 / the Privacy Engineer's work.

### BA-04 — The purge does not say how it handles CPU work that cannot be cancelled, so `verified` and R10 (≤ 1 s) are not well-defined (Major, not breaking)
- **Location**: session-api `DELETE` description (lines 171–177); `DeletionReceipt.verified` (lines 697–699); overview § 8 "Purge" (line 210); PRIV-18; PRIV-17 R7, R10.
- **Problem**: a perception call (about 50 ms) or a warm-loop shape fit (up to about 1 s, overview § 4) cannot be interrupted from Python while it runs native code. The worker still holds references to the frame, landmarks or mesh in local variables until the call returns, and then it tries to publish into a purged session. If the purge waits for the warm loop, it can exceed R10. If it doesn't wait, the post-purge count is not 0, and a claim of `verified: true` is false. The same applies to R7 ("hard cap 500 ms"): a frame that is being processed cannot be released before the call returns.
- **Proposed change** (add to ADR-0002 or a backend ADR, and to the DELETE description):
  1. **Epoch**: each session has an `epoch`. The purge first sets `ending` and invalidates the token, so new requests get 401 and frames are refused. It then bumps the epoch and drops all references held by stores.
  2. **Discard late results**: workers check the epoch before publishing, and drop and zero their result if it changed.
  3. **Drain**: the purge waits for in-flight work to drain, with a deadline of **800 ms**. The warm loop checks the epoch between steps, at least every 100 ms of work.
  4. **Honest `verified`**: `verified = true` only if the drain completed within the deadline **and** every store count is 0; otherwise the receipt says `false`, which is honest and valid. Document R7 as "500 ms in the waiting slot; a frame being processed is released when the call returns".
  5. **Child processes**: if a stage moves to a child process (BA-09), the purge and the counts must reach into it. "mirror-service process" in `DeletionReceipt.scope` then means the service's process tree.
- **Breaking**: no (semantics clarified within the existing fields).

### BA-05 — `maxInFlight` cannot meet both the 15 Hz rate and the latency budget, and "latest-wins" never fires with a compliant client (Major, not breaking)
- **Location**: ADR-0002 decision 4 (line 41); overview § 3 (line 89), § 4 budget line 4 "wait in service 5 ms" (line 124) and implication "~20 Hz" (line 134); overview DS4 "≤ maxInFlight + 1" (line 278); envelope description item (7).
- **Problem**: in a simulation (a model, not a measurement; [log § 5](../../../evidence/2026-11-08-a8-backend-review/a8-experiments.log)) with the overview's own step times (readback 4 ms, upload 3 ms, perception N(50, 5) ms, downlink 3 ms) and a 30 fps camera:

  | Policy | Processed rate | Capture → result p95 | `stale` drops |
  |---|---|---|---|
  | `maxInFlight` 1 (proposed default) | **14.3 Hz** (below the 15 Hz target) | 68 ms | 0 |
  | `maxInFlight` 2 | 20 Hz | **103 ms** (+38 ms over the 65 ms that lines 2–5 and 7 allow) | **0** |
  | Send every camera frame, service newest-wins | 20 Hz | 94 ms (80 ms at 60 fps) | 10/s |

  With `maxInFlight` 1 the loop is serialised: perception, then a round trip, then readback, then a wait for the next camera frame. With `maxInFlight` 2 the second frame waits in the slot for a whole perception cycle, because the client may not send a third, newer frame. The newest-wins replacement (`stale`) that ADR-0002 relies on therefore **never happens** with a compliant client. Budget line 4 (5 ms) and the "~20 Hz" implication cannot both hold. Separately, ADR-0002 says "never queues more than `maxInFlight`", while DS4 says "≤ `maxInFlight` + 1", and the envelope says excess frames get `busy`. Which frame is dropped (the newest as `busy`, or the waiting one as `stale`) is not defined.
- **Proposed change**:
  1. Amend ADR-0002 decision 4 and overview § 4 to state the trade-off explicitly: line 4 is "≤ one camera interval (33 ms at 30 fps) when pipelined, 0 when serialised", and § 3 is "rate ≈ 1 / (perception + round trip + readback + frame wait) at `maxInFlight` 1".
  2. B-6 must measure all three policies with the real readback cost (a policy that sends every frame costs about 4 ms × 30 = 12 % of the main thread for readback).
  3. Define the service slots exactly: one processing plus one waiting. A new frame always replaces the waiting one (`stale`). `busy` is used only when the client exceeds its accepted `maxInFlight`, and the *new* frame is dropped.
  4. Tie the choice to the 15 Hz target, not to a fixed default. Allow `maxInFlight` 2 as the likely default if B-1 confirms perception at about 50 ms.
- **Breaking**: no for the schema (the bounds already allow it); it is an ADR and overview amendment. BA-07 caps the value.

### BA-06 — Check order and status codes are not deterministic, so C-0, the service and `InProcessMirrorService` will drift (Major, breaking)
- **Location**: session-api `info.description` lines 19–23; `BadRequest`/`SessionBadRequest` (lines 458–477); stream 403 (lines 340–348); every operation's `responses`.
- **Problem**:
  - **Check order**: several checks can fail on one request, for example a foreign `Origin` plus no token plus a bad body, and the contract does not say which status wins. FastAPI's own order (dependencies first, then collected parameter and body errors) is an implementation accident.
  - **Origin status**: an Origin failure is 400 on HTTP but 403 on the upgrade.
  - **Undocumented responses**: unknown routes (404), wrong methods (405), `OPTIONS` preflights, oversized bodies (413), a wrong `Content-Type` (documented as 400; 415 is the standard code), unhandled exceptions (500) and requests during model warm-up (503) are all missing. Under `/sessions/**` every one of them still has to carry `no-store` and an `Error` body. Starlette's defaults return `text/plain` bodies without `no-store` (NOT TESTED; documented default behaviour).
  - **`Content-Type` rule**: it does not say whether `application/json; charset=utf-8` is accepted, or what a body-less `DELETE` needs.
- **Proposed change**: put a normative check order in `info.description` and in ADR-0005, applied identically to HTTP and WS:

  | # | Check | Failure |
  |---|---|---|
  | 1 | `Host` is exactly `127.0.0.1:<port>` (exactly one Host header; absolute-form request target rejected) | 421 |
  | 2 | `Origin` (WS and non-GET) and `Sec-Fetch-Site` (when present) | **403** on every route |
  | 3 | Route and method exist | 404 / 405 |
  | 4 | Session token (bearer or subprotocol) for `/sessions/{id}/**`; malformed `sessionId` also gives 401, not 400 | 401 |
  | 5 | Body size (BA-13) | 413 |
  | 6 | `Content-Type` when a body is present (media type `application/json`, parameters ignored) | 415 |
  | 7 | Body/parameter validation | 400 |
  | 8 | State conflicts (second session, second stream) | 409 |
  | 9 | Service not ready (models still loading) | 503 |

  Add an OpenAPI `default` response (Error, plus `no-store` under `/sessions/**`) to every operation. Implement steps 1–4 and the `no-store`/security headers as **one pure ASGI middleware** that wraps `send` for both `http` and `websocket` scopes (see BA-17).
- **Breaking**: yes (the Origin status changes from 400 to 403; 413/415/503 are added; session-api 0.4.0).

### BA-07 — The hello/hello_ack negotiation is incomplete (Major, breaking)
- **Location**: stream-envelope `helloPayload` (lines 107–126) and `helloAckPayload` (lines 127–149); description items (1) and (5); ADR-0002 decisions 4 and 7 (lines 41, 53); PRIV-06.
- **Problem**:
  - **Upload geometry**: `processWidth`/`processHeight` are optional (probe: an ack without them is accepted), yet SEC-07 limit (5) and the maximum message size are defined from them. The pixel format is never negotiated; the client picks `RGBA8`/`RGB8`/`GRAY8` per frame. PRIV-06's 640 px long edge is not expressed.
  - **Versions**: `contracts` has no required keys (probe: `{}` is accepted) and no comparison rule. Pre-1.0, "major/minor mismatch" means an exact match on major.minor, but the text does not say so. The envelope's own `contractVersion` is a `const`, so a peer on a different envelope version fails schema validation before it can receive a polite `contract_version_mismatch`.
  - **`maxInFlight` bounds**: 1–4 in the schema, "maximum 2" in ADR-0002.
- **Proposed change**:
  - `hello_ack` requires `processWidth`, `processHeight` (each `maximum: 640`; the service enforces long edge ≤ 640 and the capture aspect ratio), `pixelFormat` (the one format the client must use) and `maxMessageBytes` (informative).
  - `hello.contracts` requires `stream-envelope`, `perception-frame`, `body-model`, `measurements` and `session-api`.
  - Rule: equal major.minor per contract, or `error{code: "contract_version_mismatch", fatal: true}`, then close 4002 (BA-12). The service reads `contractVersion` leniently on `hello` only.
  - `maxInFlight` maximum 2 in both payloads.
  - The frontend compares `GET /health` `contracts` **before** `POST /sessions`, so a mismatch never creates a session that then needs a purge.
  - `vtm.v1` names the framing (`VTM1` magic). It changes only if the binary layout changes, not with every envelope minor version. State this.
- **Breaking**: yes (stream-envelope 0.3.0).

### BA-08 — Binary layout: no alignment or byte-order rule, and degenerate shapes are allowed (Major, breaking)
- **Location**: stream-envelope description (wire format, items 3–5) and `$defs/blob` (lines 89–100); ADR-0002 decision 2 (line 35).
- **Problem**:
  - **Alignment**: the blob section starts at byte `8 + N`, and N is arbitrary. In the browser, `new Float32Array(buf, off, n)` and `new Uint16Array(...)` throw a `RangeError` unless `off` is a multiple of the element size (ECMAScript typed-array rule; not executed here). A `float32` mask, or any future `uint16` depth or `int32` index blob, then needs a copy, or the code breaks once a header happens to change length. The measured frame header was 328 B, so its blob section happened to start at byte 336, which is 8-aligned **by chance** ([log § 2](../../../evidence/2026-11-08-a8-backend-review/a8-experiments.log)). The probe of a `float32` blob at offset 3 shows that the schema accepts it.
  - **Byte order**: the byte order of multi-byte dtypes is not stated. Only the header length is little-endian.
  - **Degenerate shapes**: `shape: [0, 0, 4]` with `byteLength: 0` is accepted, and nothing requires the payload `width`/`height` to equal `shape` (both probes accepted).
- **Proposed change**:
  1. The producer pads the JSON header with ASCII spaces (0x20, valid JSON whitespace; the log shows that padding does not change the parsed object) so that the blob section starts at a multiple of 8.
  2. Every `byteOffset` is a multiple of 8.
  3. Every multi-byte dtype is little-endian.
  4. `shape` items have `minimum: 1`, and `byteLength` has `minimum: 1`.
  5. For `frame`, `shape[0] == payload.height` and `shape[1] == payload.width` (receiver-checked, listed with the SEC-07 rules).

  NumPy `frombuffer` accepts any offset, but unaligned arrays are slower, so the rule helps both sides.
- **Breaking**: yes (new MUST for producers; stream-envelope 0.3.0). The framing does not change, so it stays `vtm.v1`.

### BA-09 — The concurrency model in one Python process is unspecified, and the measured GIL effect is large (Major, not breaking)
- **Location**: overview § 2 (one process, line 49), § 4 implication "warm loop … in their own worker" (line 135), § 12 Q3 (line 324); ADR-0003 backend row; task B-6.
- **Problem**: on this machine (Python 3.11.4, `ProactorEventLoop`), a worker-thread → event-loop handoff takes **0.07 ms** at p50 when idle or when the other thread runs GIL-releasing code (`hashlib`). With a background thread running pure-Python code, it takes **15.6 ms p50 / 50.7 ms p95 / 79 ms max** (first run 31.6 / 63.5 / 94 ms). `asyncio.sleep(2 ms)` overshoots by about 14 ms even when idle (BA-19). This is a stress case, and each sample also started a thread (see the evidence limits). It still shows that Python-level code in the warm loop (filtering, aggregation, Open3D glue, measurement code) or in hot-loop glue can add tens of ms to every result in the same process. The 150 ms budget has about 5 ms of slack for that. Native inference that releases the GIL is not the risk; the Python code around it is.
- **Proposed change**: record the model in a backend ADR (or an ADR-0002 amendment) before C-1:
  1. **Event loop**: I/O, framing, header checks and timers only. It never runs NumPy work larger than about 1 ms, and never runs `jsonschema` on the hot path (measured 0.35–6.5 ms per message; strict mode only in tests).
  2. **Hot loop**: one dedicated worker thread for perception plus the per-frame body pose, with the newest-wins slot from BA-05. Glue code is vectorised, and results go back to the loop with `call_soon_threadsafe`.
  3. **Warm loop**: in a **child process** (`multiprocessing`, spawn on Windows), exchanging landmarks only (a few KB) over a pipe. This is planned from the start, so the purge (BA-04) and the memory budget (+≈ 0.1–0.2 GB for a second interpreter with NumPy, an assumption to measure in B-8) include it.
  4. **B-6 measures**: event-loop lag (scheduled versus actual wake-up) and hot-loop result jitter with the warm loop on and off, in-thread versus child process.
- **Breaking**: no.

---

## Minor findings

| ID | Location | Problem | Proposed change | Breaking |
|---|---|---|---|---|
| BA-10 | envelope `sessionId` (line 15); perception-frame, body-model, measurements `sessionId` (`minLength: 1`) | The envelope accepts `"s1"`, but `SessionIdString` requires 22–64 base64url characters (probe). The behaviour on a mismatch with the URL's `sessionId` is not defined | `$ref` one shared `SessionIdString` (BA-03's common file) everywhere. A header `sessionId` ≠ the stream path's id → `error{fatal}` + close 4400 | Yes (envelope 0.3.0; payload contracts take it at their next bump) |
| BA-11 | envelope `seq` (line 16), `frameId` (line 17); `frameDroppedPayload` (lines 164–171) | "Monotonic" is not testable. Nothing guarantees one answer per frame, the order `perception_frame` N before `body_model` N, or a drop reason for a model exception | `seq` starts at 0 and is +1 per message per sender. The client's `frame.frameId` is strictly increasing; a violation → `frame_dropped{invalid}`. Every accepted frame gets exactly one `perception_frame` or `frame_dropped` before any answer to a later frame, except that `session_ended` answers all outstanding frames. `body_model` N only after `perception_frame` N. Add the reason `processing_error` | Yes (envelope enum) |
| BA-12 | envelope description; session-api `openStream` 401/403/409/421 (lines 333–359) | (a) The browser `WebSocket` API never exposes the HTTP status of a failed upgrade; it sees `error` plus close 1006. (b) A rejection with a status code and a body needs the ASGI WebSocket Denial Response extension (Starlette `send_denial_response`, Uvicorn support in recent releases; **NOT TESTED**, version to pin in C-1). Without it, closing before accept gives a bare 403. (c) No close codes are defined for closes after accept | Make upgrade-rejection bodies optional (status plus `no-store` where possible). Define close codes: 1000 after `session_ended`; 1008 for a SEC-07 violation; 4400 header mismatch; 4002 version mismatch; 4408 hello deadline; 1011 internal error; 1001 service shutdown. The browser decides with `GET /sessions/{id}` (401 means gone) | Yes (doc semantics, envelope 0.3.0 / session-api 0.4.0) |
| BA-13 | session-api `Selection` (lines 635–648), `CreateSessionRequest`; no HTTP body limit anywhere | SEC-07 limits only the stream. Uvicorn and FastAPI apply no request-body limit by default (NOT TESTED; documented behaviour), and `POST /sessions` is unauthenticated. `productIds` and `sizeOverrides` are unbounded (probe: 10 000 ids accepted) | Body ≤ 16 KiB on every route → 413, checked against `Content-Length` and while streaming. `productIds`: `maxItems: 10`, `uniqueItems`, item pattern `^[A-Za-z0-9._-]{1,64}$`. `sizeOverrides`: `maxProperties: 10`, value `maxLength: 16` | Yes (session-api 0.4.0) |
| BA-14 | envelope `errorPayload` (lines 185–194) vs session-api `Error` (lines 707–727) | The stream `error` accepts any code and any message text (probe: a value-echoing message is accepted), unlike the closed HTTP `Error` (SEC-08, PRIV-27) | Use the same `code` pattern and `message maxLength: 200` with fixed text per code, plus optional `frameId`. Share the code list (`unauthorized`, `contract_version_mismatch`, `invalid_frame`, …) between both contracts in one table | Yes (envelope 0.3.0) |
| BA-15 | session-api `SessionCommon.state` (lines 576–581) | `ending` and `ended` can never be observed. After the purge the token is dead (401), and during the purge the token is already invalid (BA-04). If a `GET` were served mid-purge it would return `selection`, which is customer-derived | Document `ending`/`ended` as service-internal, or remove them from the response enum. The browser learns the end only from `session_ended`, the `DELETE` 200 or a 401 | Yes if removed (session-api 0.4.0); no if documented |
| BA-16 | session-api `/resources/{resourceId}` (lines 265–305); body-model `mesh.ref`/`version` | It is not stated whether a `res:` id is immutable, how many versions are kept (PRIV-19 needs a bound), or what happens when the browser fetches an id that was just replaced | A `res:` id is immutable, and a new version gets a new id. The service keeps at most the current and previous version per kind; an evicted id → 404; the browser then waits for the next `body_model`. `Content-Type` is fixed per kind and stated in the referencing field's description | No (description) |
| BA-17 | ADR-0002 decision 6, ADR-0005 decision 1; C-2 | Implementation hazards for the framework (all **NOT TESTED**, from documentation): Starlette `TrustedHostMiddleware` compares the host without the port and answers 400 in plain text, so it cannot enforce exact `127.0.0.1:<port>` or 421. `BaseHTTPMiddleware` does not see `websocket` scopes. Uvicorn defaults that conflict with the contracts: `ws_per_message_deflate=True`, `ws_max_size` 16 MiB (server-wide, so not negotiable per connection), access log on (logs the path with `sessionId`), `proxy_headers`, `server_header`. The `websockets` library logs the handshake headers at DEBUG level, **including `Sec-WebSocket-Protocol`, which carries the token**, and Uvicorn's `trace` level logs the ASGI scope | C-2 checklist: a custom pure-ASGI middleware for Host, Origin, token and headers (BA-06). `ws="websockets"`, `ws_per_message_deflate=False`, static `ws_max_size` = 640×640×4 + 65 536 + 8 (≈ 1.7 MiB) with the finer per-connection checks in application code, a small `ws_max_queue` (2–4), `access_log=False`, `proxy_headers=False`, `server_header=False`. The `websockets`/`uvicorn` loggers are pinned at ≥ INFO, and `trace` is refused in store mode. FastAPI `docs_url`/`redoc_url`/`openapi_url=None`, a `RequestValidationError` handler that returns 400 `Error`, and a catch-all exception handler. Start-up self-test of the effective config | No |
| BA-18 | overview § 4 line 3 (3 ms for WS + `np.frombuffer`) | Client-to-server frames are masked (RFC 6455), so the server unmasks about 0.9 MB per frame. In pure Python this took **73.6–86.5 ms** with a per-byte loop and **2.5 ms** with a big-integer XOR ([log § 3](../../../evidence/2026-11-08-a8-backend-review/a8-experiments.log)). Budget line 3 holds only with a C implementation (the `websockets` C speedups; NOT TESTED). `uvloop` does not support Windows, so the loop is asyncio's `ProactorEventLoop` (observed) | C-1 pins `websockets` with its compiled extension, and the service refuses to start in store mode if the extension did not load. Do not use the pure-Python `wsproto` backend. B-6 measures line 3 end to end | No |
| BA-19 | overview § 4/§ 9; PRIV-17 timers; envelope `timings` | On Python 3.11/Windows, `time.monotonic` (and therefore the asyncio clock) is `GetTickCount64` with a **15.625 ms** resolution (observed steps 15–16 ms); `perf_counter` is QPC, 100 ns. Python 3.13 documents a switch of `monotonic` to QPC (documentation, NOT TESTED) | `timings` and every benchmark use `perf_counter`. Timers of a second or more (R1–R6) are fine on the loop clock. No millisecond-level pacing or timeouts with `asyncio.sleep`/`wait_for`. Record the Python minor version in B-6 evidence | No |
| BA-20 | ADR-0005 / overview § 10 `InProcessMirrorService`; task C-0 | The contracts have no machine-readable *sequences*, so the Python service and the TS fake can each pass their schema checks and still disagree on the protocol | Add `tests/fixtures/transcripts/*.jsonl`: ordered message headers with blob files (synthetic), covering the happy path, every end trigger, `DELETE` racing a timer, a version mismatch, a SEC-07 violation and heartbeat loss. Replay them against the service (pytest) and the fake (Vitest). Use two test tiers: the Starlette `TestClient` for logic (configure Host `127.0.0.1:<port>`, not the default `testserver`) and a real Uvicorn on an ephemeral `127.0.0.1` port with a raw stdlib-socket client for header and handshake tests (duplicate Host, absolute-form, offered deflate, oversize). Timers use an injectable clock (PRIV-17 verify) | No |
| BA-21 | overview § 9 "Capture resolution ≠ calibration" and "Camera lost … resolution change" (line 218); envelope `hello.capture` | After the camera reconnects at another resolution, `hello.capture` is stale, and the geometry accepted in `hello_ack` may no longer fit the aspect ratio | Rule: `frame.payload.captureWidth/Height` is authoritative per frame. A change in capture size triggers a `session_state`/`stage_status{uncalibrated}` re-evaluation; the process size stays bound by `hello_ack`, and the client letterboxes or pads if the aspect ratio changed (or the session ends with a new Start, the simplest option) | No (description) |
| BA-22 | session-api `POST /sessions` 409 (lines 133–141); SEC-02 launcher | During R1 (≤ 30 s) and R6 (≤ 4 s) after a page reload, `POST /sessions` gets 409 with no hint. With models still loading after start, there is no defined answer | Add `Retry-After` to 409 and define 503 `service_starting` (BA-06). Better still: the launcher starts the browser only after a "ready" signal (models loaded), not just "bound" | Yes (session-api 0.4.0, together with BA-06) |

## Notes

| ID | Location | Note |
|---|---|---|
| BA-23 | session-api `openStream`, ADR-0005 decision 1 | **Subprotocol authentication can be implemented** (NOT TESTED, from the ASGI spec and the Starlette documentation). The ASGI scope carries the offered list as `scope["subprotocols"]`, and Starlette's `websocket.accept(subprotocol="vtm.v1")` selects one. Base64url characters and `.` are valid RFC 7230 token characters. `secrets.token_urlsafe` emits no `=` padding (`=` is not a token character; the contract pattern already excludes it). The service must not depend on the order of entries, and must reject anything other than exactly one `vtm.v1` and one `vtm.auth.*` entry (→ 401) |
| BA-24 | overview § 4 lines 3 and 7 | **Measured Python-side per-message cost** ([log § 2](../../../evidence/2026-11-08-a8-backend-review/a8-experiments.log)): frame header parse plus checks plus a zero-copy view **5.1 µs**; a 0.9 MB copy 47 µs. A `perception_frame` header with full pose and hands is **17 KB**: `json.dumps` 0.31 ms, `json.loads` 0.19 ms. `body_model` serialises in 0.065 ms. This fits lines 3 and 7 with room to spare, *provided* that `jsonschema` stays off the hot path (6.5 ms for one `perception_frame`). Landmarks as JSON objects are the largest cost; a typed-array blob is a later option, not needed now |
| BA-25 | PRIV-18 "service shutdown … SIGINT/SIGTERM/console close" | On Windows, SIGTERM is not delivered by `taskkill`, and `taskkill /F` (TerminateProcess) runs no handler. The launcher should stop the service with `CTRL_BREAK_EVENT` to its process group, with a timeout before a hard kill. A hard kill loses RAM data anyway (PRIV-22), but no `session_ended` reaches the browser, which detects the loss itself (BA-01) |
| BA-26 | ADR-0005 decision 1 (public `POST /sessions`) | A local process can forge `Origin` and create sessions to lock the kiosk out (409). This is within residual risk R1 / threat T-04. A per-minute create limit (for example 6/min) and an operator-visible counter in `/health` would make it observable |
| BA-27 | ADR-0002 header and decisions 1–2, "Contracts" consequence (lines 6, 32–35, 60) | Text still names session-api v0.2.0 and stream-envelope v0.1.0 (pointed to by the update note), and "Backend Architect review pending". When this review is accepted, update the owner line and point decisions 1–2 at the current versions |

---

## What C-0 and C-2 need from the contracts (testability summary)

- **C-0 (contract tests)**:
  - one shared schema registry;
  - the BA-20 transcripts;
  - property and fuzz tests on the framing codec for header length, overlapping blobs, alignment (BA-08), `byteLength` = product(`shape`) × dtype size, and payload/shape equality;
  - the BA-06 check-order table as a parametrised matrix (Host × Origin × token × body);
  - receipt-path tests (BA-03) with an injectable clock.
- **C-2 (security middleware)**:
  - the BA-17 checklist;
  - header tests on every route, including 404/405/500 under `/sessions/**` (`no-store`, `Error` body, no CORS);
  - handshake tests through real Uvicorn (BA-12, BA-23);
  - a log canary scan that includes the WebSocket handshake at the configured log level (token must not appear).
- **`InProcessMirrorService`**: implements the same state machine, close codes and transcripts. Parity is shown by running the shared transcripts, not by code review.

## Proposed contract step (for the orchestrator)

One combined step, so consumers migrate once (the same reasoning as ADR-0006): **ADR-0007 "Contract changes v0.4 (backend review)"**:
- **stream-envelope 0.2.0 → 0.3.0**:
  - new types `heartbeat` and `session_state` (BA-01, BA-02);
  - `session_ended.payload.receipt` (BA-03);
  - required `hello_ack` geometry and format, and the version rule (BA-07);
  - alignment and byte order (BA-08);
  - `sessionId` pattern (BA-10);
  - sequencing and `processing_error` (BA-11);
  - close codes (BA-12);
  - closed `error` payload (BA-14).
- **session-api 0.3.0 → 0.4.0**:
  - check order and statuses: 403, 413, 415, 503, `default` (BA-06, BA-22);
  - `DELETE` body and race semantics (BA-02, BA-03);
  - shared receipt schema (BA-03);
  - `Selection` bounds and body limit (BA-13);
  - state enum (BA-15);
  - resource rules (BA-16).
- **New `session-common.schema.json` 0.1.0**: `SessionIdString`, `EndReason`, `DeletionReceipt` and its categories, and the error-code list.
- **ADR or overview amendments with no version effect**: BA-04, BA-05, BA-09, BA-19, BA-21, BA-25, BA-27.
- **Privacy wording** (Privacy Engineer, A-9 or follow-up): PRIV-17 R6 definition, PRIV-18 receipt delivery, PRIV-20 clearing triggers, PRIV-21 item 6.

## Verdict

**A-2 can close after listed changes.** The transport architecture in ADR-0002 is confirmed. There are no Blockers. The nine Majors are protocol-semantics gaps with concrete fixes, and none of them changes the channel, the framing or the authentication design. BA-01, BA-02, BA-03, BA-06, BA-07 and BA-08 must be in contracts (ADR-0007) **before C-0 and `InProcessMirrorService` are written**, because tests built on v0.3/0.2 would encode the gaps. BA-04, BA-05 and BA-09 are ADR/overview amendments, and B-6 then measures BA-05 and BA-09.
