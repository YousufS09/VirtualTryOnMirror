# 0007 — Session lifecycle and stream protocol v0.4 (backend review)

- **Status**: Accepted (2026-11-08, human approval at the Phase A gate, item G34: "Accept the 9 Major findings of the backend review and open ADR-0007"; see [phase-a-gate.md](../phase-a-gate.md#decision-record-2026-11-08))
- **Amendment 2026-11-08 ([ADR-0008](0008-no-storage-of-peoples-data.md), human decision; added by A-12; the text below is kept as history)**: `RetainedCategory` and `DeletionReceipt.retained` were removed, so the contract versions are now **session-api 0.5.0, stream-envelope 0.4.0 and session-common 0.2.0**. Everything else in this ADR stands. "CPU-first" in the Context no longer applies: the GPU may be used freely on the PoC machine (the dev laptop), and B-6 records whether it did (human decision 2026-11-08). The notes this ADR asked for in ADR-0005 decision 1 and threat model SEC-02/03/04/07 were added under A-11.
- **Date**: 2026-11-08
- **Owner**: Software Architect (task A-10), from the Backend Architect's review ([A-8](../reviews/a-8-backend-review.md))
- **Approval**: Human, at the Phase A gate (G34 approves this ADR; G35 keeps `maxInFlight` 1 provisionally until B-6). CLAUDE.md rule 7 requires an ADR for breaking contract changes. Consumer sign-off (Backend Architect, Frontend Developer) is requested with C-0. **Partially supersedes** [ADR-0002](0002-local-transport.md) decisions 2, 4 and 7 and the Origin status in [ADR-0005](0005-security-baseline.md) decision 1 (see "Supersession" below).

## Context
The A-8 review confirmed the transport in ADR-0002 (HTTP control plane, one binary WebSocket per session, `VTM1` framing, browser as clock master, token as a subprotocol) and found no Blockers. It found **9 Major** gaps in protocol semantics. Tests and fakes written against session-api 0.3.0 / stream-envelope 0.2.0 would encode them, so they have to be fixed before C-0 and `InProcessMirrorService` start:

| Finding | Gap |
|---|---|
| BA-01 | No liveness message: R6 ("3 s without a client message") purges healthy sessions whenever frames stop (camera lost, slow service), and the browser cannot tell a silent service from a dead one |
| BA-02 | R3/R4 depend on touches and prompt answers that only the browser sees; `DELETE` cannot carry an end reason; the browser is never told about state changes |
| BA-03 | Only `DELETE` returns a receipt; a `DELETE` racing a timer purge gets 401 and no receipt; `EndReason` is duplicated in two contracts |
| BA-04 | The purge does not say how it handles CPU work that cannot be interrupted, so `verified` and R10 are not well defined |
| BA-05 | `maxInFlight` 1 gives about 14.3 Hz (below the 15 Hz target); 2 gives 20 Hz but a p95 above the latency budget (simulation, not measurement) |
| BA-06 | The check order and several status codes (403/413/415/503/404/405/500) are unspecified |
| BA-07 | `hello` negotiation is incomplete: optional process size, no pixel-format negotiation, no required contract names, no comparison rule |
| BA-08 | No alignment or byte-order rule for blobs; degenerate shapes allowed |
| BA-09 | The concurrency model inside the one Python process is unspecified, and the measured GIL effect is large |

Constraints: local-only, CPU-first, the 150 ms p95 budget ([overview § 4](../overview.md#4-per-frame-data-flow-and-latency-budget)), the approved retention schedule ([PRIV-17](../privacy/privacy-requirements.md#priv-17--retention-schedule-enforced-by-timers), G22), the security baseline (ADR-0005) and the contract conventions of ADR-0004/0006 (reference pattern, `sessionToken`, `no-store`, `Error` never echoes input). No producer or consumer code exists yet, so the migration cost is zero today.

Evidence used: [evidence/2026-11-08-a8-backend-review](../../../evidence/2026-11-08-a8-backend-review/README.md) (schema probes, Python per-message cost, clock and handoff measurements on the dev machine, and a flow-control **simulation**). Nothing about FastAPI, Starlette, Uvicorn or `websockets` was executed.

## Options considered
| Question | Option | Pros | Cons | Chosen |
|---|---|---|---|---|
| Liveness | WebSocket protocol ping only | No contract change | A browser answers pings even when the page is hung; cannot carry activity facts | Backstop only |
| | **Application `heartbeat` both ways, 1 s; R6 = 3 s of silence** | Detects a hung page and a hung service; carries R3/R4 facts | New message type (breaking) | **Yes** |
| Who owns end timers | Browser owns R3/R4 prompts, `DELETE` with `idle_timeout` | Simple UI code | A hung browser never ends the session; a client could claim any reason | No |
| | **Service owns R1–R6; browser reports facts and renders `session_state`** | One authority (the service already owns state); the receipt reason is always true | Two new messages; UI depends on the stream | **Yes** |
| Receipt delivery | DELETE only (v0.3) | Exists | Timer-ended sessions never get `verified` | No |
| | **One receipt per purge, returned by DELETE and sent in `session_ended`** | Every path that can reach the browser carries the same object | `session_ended` payload changes (breaking) | **Yes** |
| Shared definitions | Duplicate enums, kept equal by a test | No new file | Drift risk; two places to change | No |
| | **`session-common.schema.json`, `$ref`'d from both** | Defined once | One more contract to version | **Yes** |
| Uninterruptible work at purge | Wait for all work | `verified` always true | Can exceed R10 (warm loop up to ≈ 1 s) | No |
| | **Generation counter, 800 ms drain, honest `verified`; terminate the warm process if it does not answer** | R10 holds; late results never published; receipt never lies | `verified` can be false; warm process respawn after a stuck purge | **Yes** |
| `maxInFlight` | 1 / 2 / send every frame | See decision 5 | See decision 5 | **Deferred to B-6** (1 provisionally, G35) |
| Warm loop placement | Thread in the service process | No IPC | Python code in it delays every hot-loop result (measured 15.6 ms p50 / 50.7 ms p95 handoff under contention) | No |
| | **Child process (spawn), landmarks over a pipe** | Hot loop isolated from warm-loop Python code | ≈ 0.1–0.2 GB more memory (assumption, B-8); the purge must reach it | **Yes** |

## Decision
Contract versions after this ADR: **session-api 0.4.0**, **stream-envelope 0.3.0**, new **session-common 0.1.0**; the other contracts are unchanged ([contracts/README.md](../../../contracts/README.md)). Values R1–R11 are those of PRIV-17 (approved, G22).

### 1. Liveness: heartbeat both ways (BA-01)
1. New text message `heartbeat` (no blobs, `frameId` null), sent by **each side at least every 1 s after `hello_ack`**, independently of frames and of `maxInFlight`. The service's payload is `{}`; the client's carries the facts in decision 2.
2. **R6** is redefined as: *after `hello_ack`, in any state, no message of any type from the peer for **3 s**, or the WebSocket closes*. The service then purges with `stream_lost` (≤ 1 s, R10); the browser clears its state (≤ 1 s, R11). No resume in the PoC.
3. **Hello deadline**: the socket is open but no `hello` arrived within **2 s** → `error{hello_timeout}`, close **4408**. The session stays `created` and is ended by R1 (30 s after creation, `start_timeout`). While still `created`, a new upgrade is allowed.
4. The WebSocket protocol ping (Uvicorn `ws_ping_interval`) stays only as a backstop for a dead TCP peer.
5. **Camera lost**: frames stop, heartbeats continue, and the session runs until **R2** (no primary person for 30 s; R2 explicitly counts time in which no frames arrive) or until the camera returns. This is the behaviour the overview already described; the old R6 text contradicted it.

### 2. The service owns every end timer; `session_state` (BA-02)
1. The **service owns R1–R6** and computes `expiresAt`/`maxEndsAt`. The browser runs no end timer of its own except the R6 loss detector.
2. The **client heartbeat** reports facts only: `interaction` (a touch since the previous heartbeat; refreshes R3), `prompt` (`none` / `still_trying_on` / `continue_session`: the prompt that was on screen since the previous heartbeat) and `promptAnswered` (the user tapped Continue on it). These are booleans and enums, not customer-derived values. They are not logged per message (PRIV-27); only the resulting state transitions are.
3. New service message **`session_state`** `{state, expiresAt, maxEndsAt, pending, deadline}`, sent right after `hello_ack` and on every change. `pending` is `null`, `no_person` (R2 countdown from 20 s), `prompt_still_trying_on` (R3), `prompt_continue_session` (R4) or `max_duration_warning` (R5, from 14 min); when several apply, the one with the earliest `deadline`. A deadline runs from the moment the service sets `pending`, whether or not the browser displays the prompt, so a hung browser cannot extend a session. On `prompt_continue_session` the browser hides personal results **no later than on receipt** (it may hide earlier from `body_model.trackingState`).
4. **`DELETE` carries only `user_ended`**: an optional body `{"reason": "user_ended"}`; any other value is 400. A client can never claim a timeout.
5. `Session.state` and `session_state.state` are `created | calibrating | active`. `ending` and `ended` are service-internal and are never returned (BA-15); prompts are `pending` values, not states.

### 3. One purge, one receipt (BA-03)
1. The purge function is idempotent, guarded by a per-session lock and an `ending` flag, and builds **exactly one `DeletionReceipt`** per session.
2. **Delivery**: the receipt is the `DELETE` 200 body **and** the payload of `session_ended` (`{"receipt": DeletionReceipt}`), on every end path while a stream is open. With `stream_lost`, or with no stream, it reaches nobody and is recorded only as the allow-listed `session_purged` log event.
3. **DELETE racing a purge**: from the start of a purge until it completes, the session's token is refused (401) on every route **except `DELETE`**, which waits for that purge (≤ R10) and returns **200 with that purge's receipt**, carrying the real reason (for example `idle_timeout`). After the purge completes, every request, including a retried `DELETE`, gets 401.
4. **Browser clearing triggers** (PRIV-20) gain **any 401 from a `/sessions/**` route** and **any WebSocket close** (including the expected close after its own `DELETE`). Clearing is idempotent and never waits for a receipt.
5. **Shared definitions**: `SessionIdString`, `SessionState`, `EndReason`, `DeletionCategory`, `RetainedCategory` (removed in session-common 0.2.0, ADR-0008), `DeletionReceipt`, `ErrorCode` and `ErrorMessage` live in [session-common.schema.json](../../../contracts/session-common.schema.json) 0.1.0. The OpenAPI components of the same names are `$ref` aliases; the envelope `$ref`s them by URN.

### 4. Purge cancellation by session generation (BA-04)
Purge sequence (all within R10 = 1 s):
1. Set `ending`; refuse the token (decision 3.3); stop accepting frames (`frame_dropped{session_not_active}`); cancel the session's timers.
2. **Advance the session generation** (an integer captured by every job when it starts). Drop every store reference for the session (DS4–DS7), zero-fill pooled buffers (PRIV-23), and send a purge message carrying the generation to the warm-loop process.
3. **Workers check the generation before publishing**; a result from an older generation is dropped and zero-filled, never published. The warm loop checks it between steps, at least every 100 ms of work.
4. **Drain**: wait up to **800 ms** for in-flight jobs of the old generation to finish and for the warm process to acknowledge. If the warm process has not acknowledged by the deadline, the service **terminates it** (its memory is released by the OS) and respawns it after the purge; the warm loop reports `degraded` until the new process is ready.
5. **Count** the session's objects in every store, in both processes, then build the receipt. **`verified` is `true` only if the drain completed (or the warm process was terminated) within the deadline and every count is 0**; otherwise `false`, which is honest and contract-valid.
6. Send `session_ended{receipt}` if the stream is open, close it with 1000 (1001 for `service_shutdown`), log `session_purged`, release waiting `DELETE`s with the same receipt.

`DeletionReceipt.scope` (`mirror-service`) means the service's **process tree** (service plus warm-loop child).

**R7 is not reworded.** The review proposed "500 ms in the waiting slot; a frame being processed is released when the call returns". That relaxes the R7 hard cap for the frame in processing, so it is **not adopted** (A-10 rule: no change that weakens a PRIV requirement). Instead: the waiting slot enforces 500 ms (`stale`); a frame in processing cannot be released from Python while a native call runs, so the hot-loop watchdog **detects and reports** any frame held longer than 500 ms (an allow-listed `r7_exceeded` log event and `stage_status{over_budget}`). At the 50 ms perception budget this should not occur. Whether R7 needs different wording is for the Privacy Engineer to decide.

### 5. Flow control: `maxInFlight` trade-off stated, decision deferred to B-6 (BA-05)
1. **Trade-off** (A-8 simulation with the overview's step times; a model, not a measurement):

   | Policy | Processed rate | Capture → result p95 | `stale` drops |
   |---|---|---|---|
   | `maxInFlight` 1 | ≈ 14.3 Hz (below 15 Hz) | ≈ 68 ms | 0 |
   | `maxInFlight` 2 | ≈ 20 Hz | ≈ 103 ms (≈ 38 ms over budget lines 2–5 and 7) | 0 |
   | Send every frame, newest-wins | ≈ 20 Hz | ≈ 94 ms | ≈ 10/s, plus ≈ 12 % of the main thread for readback |

   With 1 the loop is serialised: rate ≈ 1 / (perception + round trip + readback + frame wait). With 2 the second frame waits a whole perception cycle in the slot. Budget line 4 is therefore "≤ one camera interval (33 ms at 30 fps) when pipelined, ≈ 0 when serialised", and it cannot coexist with "≈ 20 Hz" at line 4 = 5 ms.
2. **Decision deferred to B-6**, which measures all three policies with the real readback cost and ties the choice to the 15 Hz target. **G35: keep `maxInFlight` 1 provisionally.** The schema allows 1–2 (`maximum: 2` in `hello` and `hello_ack`).
3. **Service slots** are fixed: one processing plus one waiting. A newly received frame replaces the waiting one (`stale`); a waiting frame older than 500 ms is dropped (`stale`, R7). `busy` is used only when a client exceeds its accepted `maxInFlight`, and then the **new** frame is dropped. DS4 therefore holds at most 2 frames plus the one being received.

### 6. Request check order and status codes (BA-06, BA-13, BA-22)
One pure ASGI middleware applies the same order to HTTP and to the WebSocket upgrade; the first failure decides:

| # | Check | Failure |
|---|---|---|
| 1 | `Host` is exactly `127.0.0.1:<port>` (exactly one header; absolute-form target rejected) | 421 `host_rejected` |
| 2 | `Origin` = `http://127.0.0.1:<port>` and `Sec-Fetch-Site` = `same-origin` when present, on WS upgrades and every non-GET request | **403** `origin_rejected` (was 400 on HTTP in 0.3.0) |
| 3 | Route and method exist | 404 `not_found` / 405 `method_not_allowed` |
| 4 | Session token for `/sessions/{sessionId}/**`; a malformed `sessionId` is also 401 | 401 `unauthorized` |
| 5 | Body ≤ **16 KiB** on every route (`Content-Length` and while streaming) | 413 `body_too_large` |
| 6 | `Content-Type` when a body is present: media type `application/json`, parameters ignored; body-less requests need none | 415 `unsupported_media_type` |
| 7 | Body and parameter validation | 400 `invalid_request` (or a specific 400 code) |
| 8 | State conflicts (second session, second stream) | 409 (`Retry-After` on `POST /sessions`) |
| 9 | Models still loading | 503 `service_starting` with `Retry-After`; `/health.status` = `starting` |

Unhandled exceptions give 500 `internal_error`. Every operation documents a **`default` response** (closed `Error` body, `Cache-Control: no-store`), so framework `text/plain` defaults never escape. `Error.code` and the stream `error.code` come from one closed list (`ErrorCode`, BA-14), each with one fixed message (≤ 200 characters). `Selection` is bounded: `productIds` ≤ 10, unique, pattern `^[A-Za-z0-9._-]{1,64}$`; `sizeOverrides` ≤ 10 entries, labels ≤ 16 characters from `[A-Za-z0-9 ./+-]`.

### 7. Complete `hello` negotiation (BA-07)
1. `hello` requires `contracts`, `capture`, **`upload` {`width`, `height` (each ≤ 640, long edge ≤ 640, PRIV-06), `pixelFormats`}** and `maxInFlight` (1–2).
2. `hello_ack` requires `contracts`, `maxInFlight` (≤ requested, ≤ 2), **`processWidth`, `processHeight` (≤ 640), `pixelFormat`** (the one format every frame must use) and **`maxMessageBytes`** (informative: 8 + 65 536 + w × h × 4).
3. Both `contracts` maps must name `stream-envelope`, `perception-frame`, `body-model`, `measurements`, `session-api` and `session-common`. **Rule: equal major.minor for every named contract**, else `error{contract_version_mismatch, fatal}` and close **4002**. The service reads `contractVersion` and `payload.contracts` of a received `hello` leniently, before schema validation, so a peer on another envelope version gets the polite error.
4. The **frontend compares `GET /health` `contracts` before `POST /sessions`**, so a mismatch normally never creates a session.
5. `vtm.v1` names the framing (`VTM1` magic). It changes only if the binary layout changes, not with every envelope minor version.

### 8. Binary layout: 8-byte alignment, little-endian, shapes ≥ 1 (BA-08)
1. The producer pads the JSON header with trailing ASCII spaces (0x20) so that the blob section starts at a multiple of 8 (`(8 + N) % 8 == 0`). Padding does not change the parsed object (shown in [the v0.4 evidence](../../../evidence/2026-11-08-contracts-v0.4/README.md), framing section).
2. Every `byteOffset` is a multiple of 8 (`multipleOf: 8` in the schema). Every multi-byte dtype is little-endian.
3. `shape` items ≥ 1, `byteLength` ≥ 1. Frame blobs are `uint8`. For `frame`, `shape[0] == payload.height`, `shape[1] == payload.width` and `payload.pixelFormat == hello_ack.pixelFormat` (receiver-checked, SEC-07). The framing is unchanged, so the subprotocol stays `vtm.v1`.

### 9. Concurrency model in the mirror service (BA-09, BA-18, BA-19)
1. **Event loop**: I/O, framing, header checks and timers only. No NumPy work above ≈ 1 ms, and **no `jsonschema` on the hot path** (measured 0.35–6.5 ms per message; strict validation only in tests).
2. **Hot loop**: **one dedicated worker thread** for perception plus the per-frame body pose, fed by the two slots of decision 5. Glue code is vectorised; results return to the loop with `call_soon_threadsafe`.
3. **Warm loop**: a **separate process** (`multiprocessing`, spawn on Windows) that receives landmarks only (a few KB) over a pipe, never frames or masks. The purge reaches it (decision 4), and the memory budget includes it (≈ 0.1–0.2 GB, assumption for B-8).
4. **Clocks**: `timings` and benchmarks use `time.perf_counter`. Timers of a second or more (R1–R6) may use the loop clock (15.6 ms resolution on Python 3.11/Windows, measured); no millisecond pacing with `asyncio.sleep`/`wait_for`.
5. **WebSocket implementation**: the `websockets` backend with its compiled extension (pure-Python unmasking of a 0.9 MB frame took 2.5–86.5 ms, measured); store mode refuses to start if the extension did not load; no `wsproto`.
6. **B-6 measures** event-loop lag and hot-loop result jitter with the warm process on and off.

### 10. Minor and Note items
| Item | Disposition |
|---|---|
| BA-10 `sessionId` pattern | **Applied** to the envelope (`$ref` to `SessionIdString`; header id ≠ path id → `session_id_mismatch`, close 4400). Payload contracts (perception-frame, body-model, measurements) **deferred** to their next version bump, so three unaffected contracts do not move for this alone; the receiver checks payload id = header id |
| BA-11 sequencing | **Applied**: `seq` from 0, +1 per message per sender per connection; `frame.frameId` strictly increasing (violation → `invalid`); exactly one answer per accepted frame, in order; `body_model` N after `perception_frame` N; `session_ended` answers all outstanding frames; new reason `processing_error` |
| BA-12 close codes | **Applied**: 1000 after `session_ended`, 1001 shutdown, 1008 SEC-07 or protocol violation, 1011 internal, 4002 version mismatch, 4400 id mismatch, 4408 hello deadline. Upgrade-rejection bodies are optional (status and `no-store` where possible); the browser decides with `GET /sessions/{id}` |
| BA-13 body limits | **Applied** (decision 6) |
| BA-14 closed stream error | **Applied** (`ErrorCode`, `ErrorMessage` ≤ 200; the frame is in the envelope `frameId`) |
| BA-15 unobservable states | **Applied** (removed from the response enum, decision 2.5) |
| BA-16 resource rules | **Applied** (description): ids immutable, current + previous kept per kind, evicted id → 404 |
| BA-17 framework hazards | **Applied** as the C-2 checklist: one pure-ASGI middleware for Host/Origin/token/headers (not `TrustedHostMiddleware`, not `BaseHTTPMiddleware`); Uvicorn `ws="websockets"`, `ws_per_message_deflate=False`, static `ws_max_size` ≈ 1.7 MiB with finer per-connection checks in code, `ws_max_queue` 2–4, `access_log=False`, `proxy_headers=False`, `server_header=False`; `websockets`/`uvicorn` loggers ≥ INFO, `trace` refused in store mode (the handshake log carries the token); FastAPI docs URLs `None`, a `RequestValidationError` handler returning 400 `Error`, a catch-all handler; start-up self-test of the effective config. All NOT TESTED |
| BA-18 unmasking cost | **Applied** (decision 9.5) |
| BA-19 clocks | **Applied** (decision 9.4); B-6 evidence records the Python minor version |
| BA-20 transcripts | **Deferred to C-0** (test fixtures, outside this task's files). C-0 must add `tests/fixtures/transcripts/*.jsonl` covering the happy path, every end trigger, `DELETE` racing a timer, version mismatch, a SEC-07 violation and heartbeat loss, replayed against the service and `InProcessMirrorService`, with an injectable clock |
| BA-21 capture size change | **Applied** (description): `frame.payload.captureWidth/Height` authoritative per frame; process size stays bound by `hello_ack`; the client letterboxes or pads |
| BA-22 start-up | **Applied**: `Retry-After` on 409 and 503, `Health.status` `starting`. The launcher "start the browser only after ready" rule is a SEC-02 wording change for the Security Architect (A-11) |
| BA-23 subprotocol auth | **Applied**: exactly one `vtm.v1` and one `vtm.auth.*` entry, any order, otherwise 401 |
| BA-24 measured cost | Noted; no change (JSON landmarks fit lines 3 and 7) |
| BA-25 Windows shutdown | **Applied**: the launcher stops the service with `CTRL_BREAK_EVENT` to its process group, then a hard kill after a timeout; a hard kill loses RAM data (PRIV-22) and the browser detects the loss through R6 |
| BA-26 create-rate limit | **Deferred**: within residual risk R1/T-04; whether to add a per-minute limit and a `/health` counter is the Security Architect's call (A-11 or C-2) |
| BA-27 ADR-0002 text | **Applied**: supersession notes in ADR-0002 (history kept) |

### Supersession
- **ADR-0002**: its decision 2 is extended by this ADR's decision 8 (alignment, byte order); its decision 4 is replaced by decision 5 here (slots, `stale`/`busy`, maximum 2, choice deferred to B-6); its decision 7 is replaced by decision 7 here (complete `hello` negotiation); the contract versions named in its decisions 1–2 are now session-api 0.4.0 / stream-envelope 0.3.0. Its decisions 1, 3, 5, 6 and 8 stand. Notes were added to ADR-0002 without rewriting it.
- **ADR-0005 decision 1** and threat model **SEC-03/SEC-04/SEC-07**: the Origin failure is 403 on every route (was 400 on HTTP), Host failures are 421 only, and the check order and limits above apply. ADR-0005 and the threat model are outside this task's files; the Security Architect adds the notes under A-11.

## Consequences
- **Easier**: one timer authority and one receipt per purge, so the receipt reason is always true and every reachable browser gets `verified`; the browser shows countdowns without polling; a hung page or service is detected within 3 s; C-0 gets a deterministic status matrix; typed-array views never need a copy; the end-reason, receipt and error lists are defined once.
- **Harder**: two new message types and a heartbeat on both sides; the purge is a small protocol of its own (generation, drain, warm-process acknowledgement or termination); a second process to start, monitor and purge; `verified` can be `false`, and the UI needs wording for that case (Privacy Engineer); every producer pads headers.
- **Privacy alignment** (applied under A-10, Privacy Engineer to review): PRIV-17 (R2 counts time without frames, R6 redefinition, R11 triggers, values referenced to session-common), PRIV-18 (one receipt, delivered by DELETE and `session_ended`, race, honest `verified`, Windows shutdown), PRIV-20 (new clearing triggers), PRIV-21 (receipt delivery, shared definitions); data inventory D03, D17, D18, D19. **Not applied** (would weaken a requirement): the BA-04 R7 rewording (decision 4).
- **Follow-up**:
  - C-0: contract tests for v0.4 in Python and TypeScript (seed: the [v0.4 checker](../../../evidence/2026-11-08-contracts-v0.4/README.md)), the BA-20 transcripts, the check-order matrix, framing property tests.
  - C-1/C-2: decisions 6 and 9 and the BA-17 checklist; `InProcessMirrorService` implements heartbeat, `session_state`, close codes and the purge race.
  - B-6: `maxInFlight` (G35), event-loop lag, warm-process effect. B-8: memory of the warm process.
  - A-11 (Security Architect): ADR-0005 and SEC-02/03/04/07 notes, BA-26.
  - Privacy Engineer: review of the A-10 wording; PRIV-27 note that heartbeat payloads are not logged; R7 wording decision; customer message when `verified` is `false`.
  - Orchestrator: `evidence/2026-11-08-phase-a-review/phase_a_review.py` still asserts the v0.3 versions.
- **Reversibility**: high while no code exists. `maxInFlight` is a negotiated value; heartbeat interval and timeouts are constants in one place on each side.

## Evidence
- [evidence/2026-11-08-contracts-v0.4/](../../../evidence/2026-11-08-contracts-v0.4/README.md): schema meta-validation, OpenAPI parse, valid and deliberately invalid synthetic examples (heartbeat, `session_state`, DELETE reasons, receipts in `session_ended`, hello negotiation, `maxInFlight`, blob shapes and alignment), OpenAPI structure checks and a stdlib framing check. These show what the schemas accept and reject, not that any implementation follows them (none exists).
- [evidence/2026-11-08-a8-backend-review/](../../../evidence/2026-11-08-a8-backend-review/README.md): the review's measurements and simulation.
