# 0002 — Local transport between the browser and the mirror service

- **Status**: Accepted (2026-11-08, human approval at the Phase A gate: "Approve all recommendations"; see [phase-a-gate.md](../phase-a-gate.md#decision-record-2026-11-08)). **Partially superseded by [ADR-0007](0007-session-lifecycle-and-stream-v0-4.md)** (2026-11-08): decisions 2 (extended), 4 and 7 (replaced); see the notes at those decisions.
- **Date**: 2026-11-08
- **Owner**: Software Architect (task A-2); Backend Architect review pending. *Update 2026-11-08 (A-10)*: the Backend Architect review is done ([A-8](../reviews/a-8-backend-review.md)); it confirmed the transport, and its findings are applied by [ADR-0007](0007-session-lifecycle-and-stream-v0-4.md)
- **Approval**: Human approval at the Phase A exit gate. The Security Architect (A-3) must confirm or replace the authentication and binding details marked below. *Update 2026-11-08*: A-3 answered in [ADR-0005](0005-security-baseline.md) (decision 6 below); the contract versions named in decisions 1 and 2 move to session-api 0.3.0 and stream-envelope 0.2.0 under [ADR-0006](0006-contract-changes-v0-3.md). Both are Proposed.

## Context
Under [ADR-0001](0001-runtime-placement.md), the browser captures frames and uploads a downscaled raw frame per perception cycle. The `mirror-service` (Python) returns a `PerceptionFrame` (with mask) and a `BodyModel` per processed frame, plus occasional `Measurements`. Control operations (start/end session, product selection, catalogue, calibration, health) are low-rate. Requirements: loopback only; no customer data off the machine; the latency budget allocates **≈ 3 ms up + ≈ 3 ms down** for transport and **≈ 4 ms** for browser readback ([overview](../overview.md#4-per-frame-data-flow-and-latency-budget)); large payloads passed by reference; frame IDs that tie video, perception and overlay together; no unbounded queues (latency and memory).

## Options considered
### Channel
| Option | Pros | Cons | Licence | Measured evidence |
|---|---|---|---|---|
| **HTTP/JSON control plane + one WebSocket per session for per-frame data** | Simple; native in browsers and every Python ASGI server; full duplex; binary frames; message ordering per connection; easy to mock in-process | Head-of-line blocking on one TCP connection (negligible on loopback); needs our own flow control | Server libs BSD/MIT (prelim.) | none |
| HTTP POST per frame | Stateless, trivial to test | Per-request overhead; no server push for async results (measurements, status); harder flow control | n/a | none |
| WebRTC (media track or data channel) to Python (e.g. aiortc) | Built-in congestion control; media track avoids readback | Codec encode/decode adds latency and CPU; signalling complexity; lossy video harms landmark accuracy; heavier dependency | aiortc BSD (prelim.) | none |
| WebTransport (HTTP/3) | Unreliable datagrams; multiple streams | Needs TLS certificates even on loopback; immature Python server support; Chromium-only | n/a | none |
| Shared memory / native messaging | Zero-copy | Not available to a web page; native messaging needs a browser extension (more kiosk attack surface) | n/a | n/a |

### Payload encoding on the stream
| Option | Pros | Cons |
|---|---|---|
| All JSON (base64 for binary) | Human-readable | +33 % size and encode/decode cost on pixels/masks; tempting to log |
| **Binary envelope: magic + length-prefixed JSON header + raw blob section** | JSON stays debuggable and schema-validated; blobs zero-copy into `Uint8Array`/NumPy (`np.frombuffer`); no extra dependency | Custom framing (small, specified in `stream-envelope.schema.json`) |
| MessagePack/CBOR/Protobuf | Compact, typed | Adds dependencies on both sides; duplicates the JSON Schema contracts or needs codegen; the gain is small because the bulk is raw blobs anyway |

### Frame upload format
Raw downscaled `RGBA8` (or `RGB8`) is proposed over JPEG/WebP. On loopback, bandwidth is not the constraint. Encode/decode CPU and compression artefacts are, and both hurt landmark accuracy and latency. B-6 measures readback paths (`VideoFrame.copyTo`, `OffscreenCanvas` + `getImageData`, WebGL `readPixels`) and whether `RGB8` or `GRAY8` packing pays off.

## Decision
1. **Control plane**: HTTP/1.1 + JSON, specified in [session-api.openapi.yaml](../../../contracts/session-api.openapi.yaml) v0.2.0.
2. **Data plane**: one WebSocket per session at `GET /sessions/{sessionId}/stream`. Messages follow [stream-envelope.schema.json](../../../contracts/stream-envelope.schema.json) v0.1.0:
   - **text** messages are envelope JSON only, with no blobs;
   - **binary** messages are `"VTM1"` (4 bytes) + `uint32 LE` header length N + N bytes of UTF-8 JSON envelope + the blob section. `blobs[]` give `id`, `byteOffset`, `byteLength`, `dtype` and `shape`.

   > **Partially superseded by [ADR-0007](0007-session-lifecycle-and-stream-v0-4.md) decision 8** (2026-11-08): the header is space-padded so the blob section starts at a multiple of 8, every `byteOffset` is a multiple of 8, multi-byte dtypes are little-endian, and `shape` items and `byteLength` are ≥ 1. New message types `heartbeat` and `session_state` (decisions 1–2). Current versions: session-api 0.4.0, stream-envelope 0.3.0, session-common 0.1.0. The framing itself is unchanged (`vtm.v1`).
3. **By-reference payloads**, using three handle schemes (contracts/README.md):
   - `msg:<blobId>` is a blob in the same message. It carries uploaded frame pixels (up) and the perception mask (down).
   - `res:<resourceId>` is a session-scoped resource fetched with `GET /sessions/{id}/resources/{resourceId}`. It carries body meshes, which change rarely and are versioned by `mesh.version`. Resources live in service RAM only, are served `Cache-Control: no-store`, and are deleted with the session.
   - `mem:<id>` is an in-process buffer that is never serialised (e.g. physics vertex buffers in the browser).
   - Product GLBs are not customer data. They come from `GET /assets/{file}` (same origin, cacheable).
4. **Flow control: latest-wins, bounded in flight.** The frontend sends a `frame` only while fewer than `maxInFlight` (proposed **1**, maximum 2 after B-6) frames are unanswered. A frame is answered by `perception_frame` or `frame_dropped`. The service never queues more than `maxInFlight` frames. If a newer frame arrives while one is waiting, the older one is dropped with `frame_dropped{reason: stale}`. The perception rate therefore self-adjusts to the CPU (≥ 15 Hz target) and latency can't build up in queues.

   > **Superseded by [ADR-0007](0007-session-lifecycle-and-stream-v0-4.md) decision 5** (2026-11-08): with a compliant client the `stale` replacement above never fires, and neither value meets both the 15 Hz target and the latency budget (A-8 simulation: 1 → ≈ 14.3 Hz, p95 ≈ 68 ms; 2 → ≈ 20 Hz, p95 ≈ 103 ms). The service holds one frame processing plus one waiting; `busy` drops the new frame only when a client exceeds its accepted `maxInFlight`; the maximum is 2; the choice is deferred to B-6, with 1 kept provisionally (gate item G35).
5. **Synchronisation: the browser is the single clock master.**
   - In the `requestVideoFrameCallback` handler, the capture stage assigns `frameId` (monotonic per session, from 0) and `timestampMs`. It uses `metadata.captureTime` when the browser provides it, otherwise the callback's `now`. Which source was used is recorded in the session diagnostics.
   - Every stage copies `frameId`/`timestampMs` **unchanged**. The service reports only *durations* (`timings`) from its own monotonic clock, so no cross-process clock sync is needed and none is attempted.
   - The renderer looks up body/fit state by `frameId`. Glass-to-glass is measured on the browser clock (presentation time − `timestampMs`) plus an external camera-to-capture offset from B-7.
   - The display policy is either **synchronised** (delay the backdrop to the overlay's frame using a small ring buffer of `VideoFrame`/`ImageBitmap`) or **low-latency** (live backdrop, latest overlay, optional pose extrapolation). It is chosen by measurement in B-4. The default is low-latency with extrapolation off, which keeps the video lag at camera latency only.
6. **Binding and origin.**
   - The service binds **127.0.0.1 only** (not `0.0.0.0`, not `::`) on a configurable port (proposed default 8765) and refuses to start if asked to bind elsewhere without an explicit operator flag.
   - It serves the built frontend from the same origin, so no CORS is needed. `http://127.0.0.1` counts as a secure context for `getUserMedia`, so TLS is not needed (assumption to verify in B-4 with the kiosk browser).
   - It checks the `Host` header (DNS-rebinding defence) and rejects WebSocket upgrades whose `Origin` is not its own origin.
   - It sends cross-origin isolation headers (`COOP: same-origin`, `COEP: require-corp`) so WASM threads (`SharedArrayBuffer`) are possible if B-1/B-5 need them.
   - ~~**A-3 to confirm**: a per-session `streamToken` returned by `POST /sessions` and presented on the upgrade via `Sec-WebSocket-Protocol`, so that other local processes cannot attach to a session stream.~~ **Resolved by [ADR-0005](0005-security-baseline.md) (Proposed)**: a `sessionToken` returned once by `POST /sessions` protects every `/sessions/{id}/**` HTTP route (`Authorization: Bearer`) and the stream upgrade (subprotocols `vtm.v1` + `vtm.auth.<token>`; the server selects `vtm.v1`). ADR-0005 also tightens the binding and header rules above (exact `Host` = `127.0.0.1:<port>`, `localhost` not served, `Origin` on every non-GET request, fail-closed start-up). Contract changes: [ADR-0006](0006-contract-changes-v0-3.md) (session-api 0.3.0, stream-envelope 0.2.0).
7. **Versioning handshake.** `hello` / `hello_ack` exchange contract versions, `maxInFlight`, the requested upload size and each stage's `live|fixture|mock` kind. On a major/minor mismatch the service sends `error{fatal}` and closes.

   > **Superseded by [ADR-0007](0007-session-lifecycle-and-stream-v0-4.md) decision 7** (2026-11-08): `hello` requires the upload size (each side ≤ 640 px) and the pixel formats the client can produce; `hello_ack` requires `processWidth`/`processHeight`, the one `pixelFormat` and `maxMessageBytes`; both name six required contracts, and major.minor must be equal for each (else close 4002). The frontend checks `GET /health` versions before `POST /sessions`. A 2 s hello deadline and a 1 s heartbeat both ways (R6 = 3 s of silence) are added by ADR-0007 decision 1.
8. **Logging**: envelopes may be logged as type, `frameId`, sizes and timings only. Payloads and blobs of customer-derived messages are never logged. **Formalised by the logging allow-list [PRIV-27](../privacy/privacy-requirements.md#priv-27--logging-allow-list)** (with [SEC-17](../threat-model.md#71-poc-must)).

## Consequences
- **Easier**: one well-understood transport for both directions. The payload schemas are the same JSON Schemas used everywhere else. Mocking is simple (an in-process fake stream with the same envelope), and so is recording/replay for tests (fixtures stored as envelope + blob files).
- **Harder**: we own a small framing format and a flow-control protocol, both of which need tests (C-0). TCP head-of-line blocking means a stalled large message delays the next one. Messages are kept small: meshes go via `res:`, never on the stream.
- **Risks**: browser readback cost could exceed the 4 ms budget at the chosen upload size (B-6). Webcam `captureTime` may be missing on some browser/driver combinations, in which case `timestampMs` misses the camera's internal latency (B-7 quantifies it). Loopback ports are reachable by any local process; the token, origin and host checks are partial defences, and A-3 owns the full threat model.
- **Contracts**: `stream-envelope` 0.1.0 is new. `session-api` 0.2.0 adds the stream spec, the resources and calibration endpoints, single active session, and a deletion receipt scoped to the service. *(Later steps: 0.3.0 / 0.2.0 by ADR-0006; session-api 0.4.0, stream-envelope 0.3.0 and the new session-common 0.1.0 by [ADR-0007](0007-session-lifecycle-and-stream-v0-4.md).)*

## Evidence
None yet. B-6 (transport round-trip and readback benchmark) will produce `evidence/<date>-transport-benchmark/`.
