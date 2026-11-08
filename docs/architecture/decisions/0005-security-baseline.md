# 0005 — Security baseline for the mirror machine

- **Status**: Accepted (2026-11-08, human approval at the Phase A gate: "Approve all recommendations"; see [phase-a-gate.md](../phase-a-gate.md#decision-record-2026-11-08))
- **Amendments 2026-11-08 (A-11 and A-12, Security Architect and Privacy Engineer; the text below is kept as history)**:
  1. **Decision 1: check order and status codes** (from [ADR-0007](0007-session-lifecycle-and-stream-v0-4.md) decision 6, gate item G34). Host failures are **421 only** (the "400/421" wording is withdrawn). Origin and `Sec-Fetch-Site` failures are **403 on every route** (was 400 on HTTP in session-api 0.3.0). A body without `Content-Type: application/json` gets 415 and a body over 16 KiB gets 413. One pure-ASGI middleware applies the fixed order 421 → 403 → 404/405 → 401 → 413 → 415 → 400 → 409 → 503, identically to HTTP and the WebSocket upgrade. The stream limits are those of stream-envelope 0.4.0 (SEC-07). The launcher opens the browser only after `GET /health` reports ready (SEC-02, BA-22).
  2. **Decision 2 (debug capture) is superseded by [ADR-0008](0008-no-storage-of-peoples-data.md)** (human decision): debug capture is removed entirely, and no feature exists that saves images or other data of people (SEC-06, PRIV-29).
  3. **Decision 9 gains the G39 runtime telemetry controls** (new SEC-38): ONNX Runtime telemetry disabled at start-up, `HF_HUB_OFFLINE=1`, rembg only with a pinned permissive model and never a cloud backend, no OpenTelemetry SDK, and a project `.npmrc` with `ignore-scripts=true` and `update-notifier=false` (C-1). **G36 exception**: MediaPipe's anonymous usage metrics are allowed because they contain no people's data; people's data never leaves the machine (PRIV-01 unchanged). Sessions with real people still run disconnected (SEC-18), so no metrics are sent during them.
  4. **Pickle weights (G17/G38, H9)**: the SEC-20 offline-only rule names TripoSR `model.ckpt` and `facebook/dino-vitb16` `pytorch_model.bin`: after a SHA-256 match, load once with `torch.load(..., weights_only=True)`, convert to safetensors, and use only the safetensors copy afterwards.
  5. **Machine scope** (human decisions 2026-11-08): the PoC machine is the dev laptop and PoC demos are internal only (team and consenting testers). The kiosk lockdown and OS edition parts of decision 5, decision 6 (physical) and the public-session gates of decisions 7 and 10 apply to a **future public deployment**; the telemetry, crash-upload and cloud-feature policies of SEC-12 still apply to the PoC browser (T-37). Decision 10 is answered: the dev laptop is the PoC machine and is never used with members of the public. "CPU-first, no GPU assumed" in the Context no longer applies: the GPU may be used freely.
- **Date**: 2026-11-08
- **Owner**: Security Architect (task A-3)
- **Approval**: Required at the Phase A exit gate (human). This ADR (a) confirms and replaces the "A-3 to confirm" items in [ADR-0002](0002-local-transport.md) decision 6, and (b) is the ADR that CLAUDE.md rule 7 requires for the breaking contract changes listed under Consequences (session-api and product-asset 0.2.0 → 0.3.0). Several items depend on human decisions H1–H11 in the [threat model § 9](../threat-model.md#9-decisions-needed-from-the-human).

## Context
The [threat model](../threat-model.md) analyses one unattended, kiosk-style Windows machine in a public store. It runs a Chromium-family kiosk browser and a local Python `mirror-service` on loopback (ADR-0001, ADR-0002), and the offline digitisation and calibration tools. Constraints and targets:
- **Hard constraint** ([poc-targets.md](../poc-targets.md), privacy & security rows, all REQUIRED): zero customer-derived data off the machine (verified by egress monitoring); session data deleted at session end or timeout; no raw frames persisted by default, debug capture opt-in only; local services bound to loopback only (subject to this threat model).
- CPU-first, no GPU assumed; 8 GB interim machine, so memory paging is plausible.
- A PoC with a commercial future: controls must be proportionate now and extensible later.
- The interim machine is Windows 11 **Home** and a general-purpose, internet-connected developer laptop (threat model § 4.2).

The inherent top risks are: browser telemetry and crash uploads (Critical), customer data in logs (Critical), kiosk escape and USB attacks (High), `debugCapture` settable by any client (High), and stream hijacking by local processes or cross-site pages (High).

## Options considered

### 1. Protecting the loopback service from other local processes and from web pages
| Option | Pros | Cons | Licence | Measured evidence |
|---|---|---|---|---|
| 127.0.0.1 bind only | Removes network attackers | Any local process or user account, and any web page via the browser, can still reach it | n/a | none |
| + `Host` allowlist + `Origin` checks | Stops DNS rebinding and cross-site WebSocket hijacking from pages | Does not stop local processes, which can forge any header | n/a | none |
| + **per-session bearer token** for HTTP and WS (token sent in `Authorization` for HTTP and in `Sec-WebSocket-Protocol` for the upgrade) | Stops local processes and pages that do not hold the token; no cookie; works with the browser `WebSocket` API, which cannot set custom headers | Token lives in browser memory (readable by same-user code, accepted as R1); the server must select a non-secret subprotocol in its reply | n/a | none |
| Token in the WS URL query | Simple | Ends up in access logs and history | n/a | n/a |
| Token in the first `hello` message | No header tricks | The socket is open and the service must parse unauthenticated input first; needs a stream-envelope change | n/a | n/a |
| Cookie (`HttpOnly`, `SameSite=Strict`) | Automatic | Cookies are shared across all ports of `127.0.0.1`, so any other local web server is "same-site"; adds CSRF surface | n/a | n/a |
| TLS on loopback (self-signed or locally trusted certificate) | Encrypted loopback | Admins can read loopback anyway; certificate management on a kiosk; does not authenticate the client; `http://127.0.0.1` is already a secure context (assumption A7) | n/a | n/a |
| Named pipe / native messaging instead of TCP | OS ACLs on the channel | Not reachable from a web page without a browser extension (more attack surface); breaks ADR-0002 | n/a | n/a |

### 2. Debug capture control (superseded by ADR-0008: removed)
| Option | Pros | Cons |
|---|---|---|
| Keep `debugCapture` in `CreateSessionRequest` (v0.2) | Convenient | Any client that reaches the API can persist frames |
| **Service-side operator flag at start-up + on-screen indicator; API field removed** | Only someone with control of the machine can enable it; visible to everyone | Needs a restart to toggle (acceptable) |

### 3. Kiosk browser and OS hardening
| Option | Pros | Cons | Licence |
|---|---|---|---|
| Consumer browser with defaults | Zero effort | Telemetry, crash upload, sync, cloud spellcheck, sidebar/AI page-context features; any URL reachable | Proprietary EULA |
| **Edge or Chrome in kiosk mode + machine-wide enterprise policies (URL allowlist, telemetry and cloud features off, devtools/downloads/printing off, camera only for the service origin)** | Uses supported, documented controls; the interim machine already has both browsers | Policy names change between versions; some policies apply only on managed devices (to verify on the chosen edition) | Proprietary EULA (Chromium BSD-3-Clause) |
| Plain Chromium build | Fewer vendor services | Manual updates; less policy tooling | BSD-3-Clause |
| Electron/Tauri shell app | Full control of the window and permissions | Changes the runtime architecture (new ADR); its own update and signing burden | MIT / MIT-Apache |
| OS: Windows Home + browser kiosk flags | Works on the interim machine | No Assigned Access; weak lockdown | n/a |
| **OS: Windows Pro/Enterprise/IoT Enterprise with Assigned Access or Shell Launcher (H1)** | Supported kiosk lockdown, group policy, BitLocker | Licence cost; image work | Commercial |

### 4. Model weight formats
| Option | Pros | Cons |
|---|---|---|
| Accept whatever format upstream ships (pickle `.pt`/`.ckpt`/`.pkl`) | No conversion work | Loading a pickle can run arbitrary code |
| **Runtime: only ONNX, TFLite/MediaPipe `.task`, safetensors, glTF. Offline: pickle only after a SHA-256 match, with `weights_only=True`, preferably converted once to safetensors** | Removes code execution from model loading at runtime; keeps candidates such as SMPL-family and TripoSR usable offline | Conversion step and a hash record per model |

### 5. Data at rest and OS spill
| Option | Pros | Cons |
|---|---|---|
| Rely on "RAM only" by design | No work | Page file, hibernation file, crash dumps and deleted debug files persist on an unencrypted disk |
| Disable the page file | No paging spill | Risky on 8 GB; crashes under memory pressure |
| **Full-disk encryption (TPM) + hibernation off + WER/browser crash dumps off for the kiosk processes + no-disk-write rule on the session path** | Protects every spill path at rest with standard tools; small cost | TPM-only unlock does not protect a running machine (R5); Home edition support is limited |

### 6. Egress
| Option | Pros | Cons |
|---|---|---|
| Rely on application design only | No work | OS, browser and libraries talk to the network on their own |
| Host firewall outbound default-deny | Works while connected | Rule maintenance; third-party firewalls (Bitdefender on the dev machine) may override Windows Firewall |
| **Disconnected during customer sessions, with network only in maintenance windows; firewall default-deny if the human requires connectivity (H2)** | Strongest, simplest, easy to verify | No remote monitoring during the PoC |

## Decision
Adopt the following baseline. Requirement IDs refer to [threat model § 7](../threat-model.md#7-security-requirements).

1. **Loopback service access** (replaces ADR-0002 decision 6, "A-3 to confirm"):
   - Bind `127.0.0.1` only; refuse other binds in store mode (SEC-01). Exclusive bind; the launcher starts the service first and the browser only after the service reports a successful bind; fail closed (SEC-02).
   - Strict `Host` allowlist: exactly `127.0.0.1:<port>`. `localhost` is not served (SEC-03).
   - `Origin` must equal `http://127.0.0.1:<port>` on WS upgrades and every non-GET request; `Sec-Fetch-Site` must be `same-origin` when present; JSON bodies require `Content-Type: application/json`; no CORS headers ever (SEC-04).
   - **Session token, not a stream-only token.** `POST /sessions` returns `sessionToken` once (≥ 256 bits, CSPRNG, e.g. Python `secrets.token_urlsafe(32)`). It is required as `Authorization: Bearer <token>` on every `/sessions/{id}/**` HTTP request and on the WS upgrade as the subprotocol entry `vtm.auth.<token>`, offered together with `vtm.v1`. The server replies selecting `vtm.v1` (never the token). Constant-time comparison; one stream per session (second upgrade → 409); the token dies with the session (SEC-05). This replaces the proposed single-use `streamToken`: one secret now protects both the HTTP resources (measurements, meshes) and the stream.
   - Unauthenticated, Host-checked reads remain for non-customer data: `/health`, `/calibration`, `/products`, `/assets/*`, and the frontend build.
2. *(Superseded by [ADR-0008](0008-no-storage-of-peoples-data.md): debug capture removed entirely.)* **Debug capture** is enabled only by an operator start-up flag, shows a persistent on-screen indicator, is refused in store mode unless the human approved a consented test, and cannot be enabled through the API (SEC-06). Retention is A-4's.
3. **Input and output handling in the service**: stream limits (SEC-07), generic errors and no interactive docs in store mode (SEC-08), allowlist-based asset serving with hash checks (SEC-09), logging allowlist with no payloads, tokens or session-id paths (SEC-17).
4. **Browser security headers and CSP** as specified in SEC-10, with no external origins ever added; self-contained bundle (SEC-11); text-only rendering of data (SEC-25).
5. **Kiosk browser**: Edge or Chrome (human to choose, H3) in kiosk mode with the SEC-12 enterprise-policy baseline, verified by a policy export on the target edition. **Kiosk OS**: dedicated non-admin account and minimal image (SEC-13); Windows 11 Pro or higher for any session with members of the public (H1).
6. **Physical**: enclosure, no reachable keyboard, USB storage disabled, firmware password, Secure Boot (SEC-14).
7. **Data at rest**: full-disk encryption before any public session (SEC-15); remanence controls (SEC-16).
8. **Egress**: disconnected during customer sessions (SEC-18, H2); camera exclusivity (SEC-24); no remote access during the PoC (SEC-23).
9. **Supply chain**: lockfiles with hashes and install scripts off by default (SEC-19); safe model formats, pickle never at runtime (SEC-20); offline input hardening (SEC-21); file ACLs and integrity (SEC-22); update discipline (SEC-28).
10. **The interim dev laptop is not used with members of the public** (H4). It stays a development and consented-participant machine.

Commercial-later controls (SEC-29 to SEC-37) are recorded in the threat model and are not part of this decision.

## Consequences
- **Easier**: one secret and one set of header checks cover HTTP and WS; checks are cheap (well under 1 ms; not measured) and do not affect the latency budget in [overview § 4](../overview.md#4-per-frame-data-flow-and-latency-budget). Most controls are configuration and are testable with simple scripts.
- **Harder**:
  - the frontend must keep the token in memory only and attach it to every session call; the service needs middleware for Host/Origin/token checks and must handle the subprotocol reply correctly (Chromium fails a connection when it offered subprotocols and the server selects none).
  - the in-process TS fake service (`InProcessMirrorService`, overview § 10) must implement the same token behaviour so the frontend cannot drift.
  - a launcher is now required (start-up ordering).
  - kiosk hardening and an egress test become explicit Phase E deliverables.
  - offline model conversion work for pickle-format candidates.
- **Contract changes** (breaking; proposed, not applied, for the Software Architect to make after approval):
  - `session-api` 0.2.0 → 0.3.0: replace `Session.streamToken` with `sessionToken` (returned only by `POST /sessions`); add a bearer `securityScheme` applied to `/sessions/{sessionId}/**`; add 401 responses and 400/421 for Host/Origin failures; add a `pattern` to the `sessionId` parameter; remove `debugCapture` from `CreateSessionRequest`; tighten the `/assets/{assetFile}` pattern (no leading dot, no `..`, `.glb` only); document the `vtm.v1` / `vtm.auth.<token>` subprotocols on the stream operation.
  - `product-asset` 0.2.0 → 0.3.0: `asset.format` → `glb` only (or require "no external URIs" for `gltf`); align `asset.uri` with the tightened filename pattern.
  - `stream-envelope` 0.1.0: no field change needed; add the size limits (maximum header length, `byteLength` consistency with `shape`) to the description, and make `blob.shape` required for `frame` messages (minor bump to 0.2.0).
- **Register**: verification tools used later must be registered first: `pip-audit`, Khronos glTF Validator (already listed), Sysinternals Process Monitor (optional), any pickle scanner (optional). Windows' built-in `pktmon`, `manage-bde` and `icacls` need no install. The kiosk browser choice gets a register row update once H3 is decided.
- **Follow-up tasks**: contract 0.3.0 update (Software Architect, after the gate); service security middleware and tests (Backend Architect, C-0/C-1); kiosk browser policy file and OS hardening runbook (Security Architect spec, human applies, Phase C/D); offline pipeline hardening (Product Digitisation Engineer, with B-3); Phase E security test pack (Application Security Engineer).
- **Reversibility**: header, token and logging rules live in the service's adapter layer (ADR-0003), so changing them later is local. Hardware and OS edition choices (H1) are the expensive, hard-to-reverse part.

## Evidence
None yet. This decision is based on analysis, not tests. Read-only observations of the interim machine are recorded in [threat model § 4.2](../threat-model.md#42-verified-facts-interim-dev-machine-read-only-snapshot-2026-11-08). Phase E security evidence will go under `evidence/<date>-security-*/`.
