# Threat Model — Virtual Try-On Mirror (mirror machine)

- **Status**: Proposed (Phase A, task A-3). Awaiting human approval at the Phase A exit gate.
- **Date**: 2026-11-08 · **Version**: 0.1 · **Owner**: Security Architect
- **Decision record**: [ADR-0005 security baseline](decisions/0005-security-baseline.md)
- **Inputs**: [overview.md](overview.md) (§ 6 process boundaries, § 11 security and privacy boundaries), ADRs [0001](decisions/0001-runtime-placement.md)–[0004](decisions/0004-contract-conventions-v0-2.md), [contracts/](../../contracts/README.md) v0.2, [poc-targets.md](poc-targets.md), [technology-register.md](technology-register.md), [dev-machine evidence](../../evidence/2026-11-08-dev-machine/README.md)
- **Companion**: the Privacy Engineer's A-4 documents in `docs/architecture/privacy/` (written in parallel) own the data inventory, retention durations, consent and notice. This document owns the attack analysis and the security controls. Where both touch the same store (logs, OS spill), A-4 sets *how long and why*, and this document sets *how it is protected and how that is tested*.

> **Honesty note.** This is a design document. **Nothing in it has been tested.** There is no application code yet. Every "Verification" entry is a **planned** test (Phase C contract tests where noted, otherwise Phase E), and its status is **NOT TESTED**. The only facts verified here are the read-only machine observations in § 4.2, and each one names the command that produced it. Ratings are expert judgement for an unattended in-store PoC, not measurements.

> **Amendments 2026-11-08 (A-11 and A-12, Security Architect with the Privacy Engineer), applying the human decisions in [phase-a-gate.md](phase-a-gate.md#decision-record-2026-11-08).** Changed rows say "amended" where they changed; nothing was weakened.
> 1. **People's data is never stored** ([ADR-0008](decisions/0008-no-storage-of-peoples-data.md)): debug capture is removed entirely. SEC-06 now reads "no feature exists that saves images or other data of people"; T-11 and T-20 are rewritten; H6 is superseded; the stores DS9 (debug capture) and DS13 (study store) no longer exist.
> 2. **Machine scope**: the PoC machine is the dev laptop and PoC demos are **internal only** (team and consenting testers), never the public (G13 and the A-6 follow-up). Controls needed only for sessions with members of the public are kept and labelled **[future public deployment]** (kiosk lockdown, OS edition, enclosure, legal items). Everything not so labelled applies to the PoC, including every session with a real person on the dev laptop.
> 3. **GPU**: the GPU may be used freely; CPU-only is not required. Security impact: the GPU driver stack is in scope (assumption A9).
> 4. **Telemetry (G39) and MediaPipe (G36)**: new PoC-must requirement SEC-38. MediaPipe's anonymous usage metrics are allowed; people's data never leaves the machine (PRIV-01, PRIV-03).
> 5. **Supersession by [ADR-0007](decisions/0007-session-lifecycle-and-stream-v0-4.md)**: Host failures are 421 only, Origin failures are 403 on every route, the checks run in one fixed order, and the stream limits are those of stream-envelope 0.4.0 (SEC-02, SEC-03, SEC-04, SEC-07; ADR-0005 decision 1 has the same note).
> 6. **Pickle weights (G17/G38)**: SEC-20 names TripoSR `model.ckpt` and dino-vitb16 `pytorch_model.bin` (offline only, `weights_only=True`, converted to safetensors).

## 1. Scope

**In scope**
- The mirror machine as one unit: the kiosk browser, the `mirror-service` (Python, FastAPI/Uvicorn proposed) on loopback, the camera, the OS and its account model, the local filesystem, physical exposure in a store, and the machine's network interfaces.
- The offline tools (`digitise`, `calibrate`) and the files they consume and produce, **when they run on the mirror machine** (the current plan, ADR-0001).
- The software supply chain that puts code and model weights onto the machine: npm, PyPI, model hubs, the build, and the deployment copy.
- The PoC machine (amended 2026-11-08): the HP Victus dev laptop (Windows 11 Home), which is the development, benchmark **and** PoC demo machine; demos are internal only (team and consenting testers).

**Out of scope (for this version)**
- Any cloud or back-office system. None exists, and the design forbids one for customer-derived data.
- Product catalogue authoring outside the machine (supplier systems, PIM).
- Legal analysis (DPIA, biometric-data law). That is A-4 and the human, though § 9 lists the security inputs to it.
- Safety of the physical installation (mounting, electrical).

## 2. System summary

One kiosk-style machine, unattended, in a public place. A Chromium-family browser in kiosk mode loads the frontend from `http://127.0.0.1:8765`, owns the camera through `getUserMedia`, uploads downscaled raw frames over a loopback WebSocket, and renders overlays. The `mirror-service` runs perception, body reconstruction and measurement on those frames, holds session state in RAM only, and serves the frontend build, catalogue, GLBs and calibration from local files. One session at a time. The offline tools never run while a session can start. Details: [overview § 2](overview.md#2-containers-and-processes), [ADR-0002](decisions/0002-local-transport.md).

## 3. Assets

Ranked by the harm their compromise causes. Customer-derived data is ranked highest.

| Rank | ID | Asset | Where it lives (overview § 11 store IDs) | Why it matters |
|---|---|---|---|---|
| 1 | AS-1 | **Customer images**: raw frames, the mirrored video on the display, the segmentation masks (a body silhouette) | DS1, DS4, DS5, screen (new DS15) | Identifiable images of members of the public, possibly in tight clothing. Highest privacy harm. Any copy that leaves the machine breaks the project's hard constraint |
| 1 | AS-2 | **Customer body data**: landmarks, poses, body meshes, measurements, `userHeightCm`, fit state, size recommendations | DS2, DS5, DS6, DS7 | Personal and potentially sensitive (body shape). May count as biometric-adjacent data (A-4 to classify). Same hard constraint |
| 2 | AS-3 | **Session credentials**: `sessionId`, the proposed session token | Service and browser memory | Whoever holds them can read AS-1/AS-2 through the API |
| 2 | AS-4 | **Integrity of what the customer sees**: the frontend build, the UI, the overlays and size advice | Disk (build), browser | A tampered UI can phish, show offensive content on a public screen, or give false size advice |
| 3 | AS-5 | **Integrity of code and model weights**: service code, Python and npm dependencies, model files | Disk | Code execution on the machine leads straight to AS-1/AS-2 |
| 3 | AS-6 | **Catalogue and product assets**: source images, GLBs, size charts | Disk; offline tool inputs | Commercially confidential (overview § 7); an input to parsers |
| 3 | AS-7 | **Calibration** | Disk | Tampering silently corrupts measurements (the customer gets the wrong size) |
| 4 | AS-8 | **Machine credentials**: Wi-Fi keys, the endpoint-security agent enrolment, OS accounts, any remote-admin credentials | OS stores | Lead to wider compromise or to a remote viewing channel |
| 4 | AS-9 | **Availability of the mirror** | n/a | A demo that is down hurts, but the plain-mirror floor (overview § 9) limits the impact |
| 4 | AS-10 | **Development data**: synthetic or licensed fixtures, `evidence/` (amended 2026-11-08: no consented-participant data exists, ADR-0008) | Repository; dev machine | Must never contain people's data (DS11, PRIV-30); a slip would be customer-class data |

## 4. Assumptions and verified facts

### 4.1 Assumptions

| ID | Assumption | If wrong |
|---|---|---|
| A1 | The mirror runs Windows (11) with a Chromium-family browser (overview Q5). The final hardware and OS edition are open (A-6) | Kiosk and OS controls (SEC-13/14/15) must be redone for the new platform |
| A2 | The machine is unattended for minutes at a time while the public is present. Staff are nearby but not watching it | If supervised constantly, physical risks drop one likelihood level |
| A3 | No network connection is needed for a customer session (overview § 1) | If the store requires connectivity, SEC-18 changes from "disconnected" to "default-deny firewall", and egress risks rise |
| A4 | An attacker who already runs code **as the same Windows user** as the browser or the service can read their memory and the screen. No application control defeats that. Our controls aim to stop *other* users, *web content*, *sandboxed* code and *physical* attackers from getting there | This is accepted as a residual risk (R1) |
| A5 | *Amended 2026-11-08*: the PoC **never** has sessions with members of the public. Sessions with real people are internal demos with team members and consenting testers on the dev laptop. Sessions with the public need a **[future public deployment]** on a dedicated, hardened image with every § 7 requirement verified (H4) | If members of the public used the dev laptop as-is, several High risks would be live (§ 4.2) |
| A6 | Loopback traffic (127.0.0.1) cannot be sniffed or injected by a non-administrator on Windows | An administrator can capture loopback traffic. Admin compromise is already game over (A4) |
| A7 | `http://127.0.0.1` is a secure context, so `getUserMedia` works without TLS (ADR-0002; B-4 verifies with the kiosk browser) | TLS on loopback would be needed: see ADR-0005 option table |
| A8 | Product files from suppliers and the catalogue team are untrusted input, even though they are not customer data | n/a (conservative assumption) |
| A9 | *Added 2026-11-08*: the GPU (RTX 3050 Laptop) may be used by perception, reconstruction, rendering and the offline tools. The NVIDIA driver, its crash dumps and any companion app with telemetry are then in scope (R9, PRIV-32), and their traffic is attributed in the egress test (SEC-18) | GPU memory is not zeroed by the app; a GPU driver dump could hold frame data (covered by SEC-16 and PRIV-32) |

<a id="42-verified-facts-interim-dev-machine-read-only-snapshot-2026-11-08"></a>

### 4.2 Verified facts: the dev laptop (now the PoC machine), read-only snapshot (2026-11-08)

These were collected with read-only PowerShell queries as a standard (non-elevated) user. No setting was changed. No serial numbers, keys or account names were recorded.

| Observation | Value | Command | Relevance |
|---|---|---|---|
| OS edition | Windows 11 **Home** Single Language | `(Get-CimInstance Win32_OperatingSystem).Caption` | Home has no Assigned Access (kiosk), no Group Policy editor, and no full BitLocker management (to confirm against Microsoft docs in A-6). See H1 |
| Disk encryption | **UNKNOWN**. `Get-BitLockerVolume` and `Win32_EncryptableVolume` returned *Access denied* (non-elevated). The shell property `System.Volume.BitLockerProtection` for C: returned `7`, a value whose meaning is not documented authoritatively | `Get-BitLockerVolume`; `Get-CimInstance … Win32_EncryptableVolume`; `Shell.Application … ExtendedProperty('System.Volume.BitLockerProtection')` | SEC-15. An administrator must run `manage-bde -status C:` and record only the status (no recovery key) |
| Page file | `C:\pagefile.sys`, 21,504 MB allocated; `ClearPageFileAtShutdown = 0` | `Get-CimInstance Win32_PageFileUsage`; registry read `…\Memory Management` | T-44. With 8 GB RAM, paging under memory pressure is likely |
| Hibernation | Enabled (`HibernateEnabled = 1`) | registry read `HKLM:\SYSTEM\CurrentControlSet\Control\Power` | T-44. `hiberfil.sys` holds a RAM image |
| Kernel crash dump | `CrashDumpEnabled = 3` (small memory dump), `AutoReboot = 1` | registry read `…\CrashControl` | T-44. Small dumps hold limited memory |
| WER local dumps | `LocalDumps` key **present** with no values (Windows then uses default per-app minidumps, documented as `%LOCALAPPDATA%\CrashDumps`, 10 files; to confirm in Phase E) | registry read `…\Windows Error Reporting\LocalDumps` | T-44. A `python.exe` or browser crash may leave a dump on disk |
| Antivirus | Bitdefender Endpoint Security Tools active (registered in Security Center). Microsoft Defender passive | `Get-CimInstance root/SecurityCenter2 AntiVirusProduct`; `Get-MpComputerStatus` | T-38, T-46. An endpoint agent with a cloud console is both a protection and an egress and remote-task channel |
| Firewall | Windows Firewall profiles enabled with default actions *NotConfigured*. A Bitdefender firewall is registered | `Get-NetFirewallProfile`; `SecurityCenter2 FirewallProduct` | SEC-18. The effective outbound policy is set by Bitdefender and was not inspected |
| Network | Connected, profile *Public*, IPv4 Internet connectivity | `Get-NetConnectionProfile` | T-37–T-40. The machine is online today |
| Listening sockets | 13 listeners on 127.0.0.1 and 11 on 0.0.0.0 (other software); none on 8765 | `Get-NetTCPConnection -State Listen` (counts only) | T-06, T-45. A busy local socket landscape. Port 8765 is free today |
| Camera privacy | Machine-level camera consent `Allow`; 8 per-app consent entries in the user's store | registry read `…\CapabilityAccessManager\ConsentStore\webcam` (value and subkey count only) | T-15. Several other apps have camera permission |
| USB mass storage | `USBSTOR Start = 3` (driver loads on demand, so USB storage works) | registry read `HKLM:\SYSTEM\CurrentControlSet\Services\USBSTOR` | T-31 |
| Browser policies | No `HKLM\SOFTWARE\Policies\Microsoft\Edge` or `…\Google\Chrome` key. Edge and Chrome both installed; the default browser is Chrome | `Test-Path` on the policy keys; installation paths; `UserChoice` ProgId | T-37. Telemetry, sync and cloud features are at consumer defaults |
| Local accounts | 3 enabled local accounts | `Get-LocalUser` (count only) | T-42 |
| Secure Boot / TPM | Not readable without elevation | `Confirm-SecureBootUEFI`; `Win32_Tpm` | SEC-14/15: to record in A-6 |

**Conclusion from § 4.2**: the dev laptop is a normal, internet-connected, multi-purpose developer machine. It is the PoC machine (human decision 2026-11-08) and is suitable for synthetic data and internal demos with team members and consenting testers, provided sessions run disconnected (SEC-18) and nothing of people is stored (SEC-06). It is **never** used for sessions with members of the public; that needs a **[future public deployment]** on a separate, dedicated image. See H4.

## 5. Data-flow diagram and trust boundaries

Boundaries TB1–TB7 are those of [overview § 11](overview.md#11-security--privacy-boundaries--to-be-completed-by-a-3--a-4). This threat model adds **TB8–TB11** and one data store, **DS15** (numbered DS15 because the data inventory uses DS12–DS14; see [overview § 11](overview.md#11-security--privacy-boundaries--to-be-completed-by-a-3--a-4)).

```mermaid
flowchart LR
    subgraph phys["Public store floor (physical zone)"]
        cust([Customer])
        pass([Passer-by / next customer])
        att([Physical attacker: USB, keyboard, theft])
    end
    subgraph machine["Mirror machine"]
        cam[[Camera]]
        disp[[Display: mirrored video = DS15]]
        subgraph kioskacct["Kiosk OS account"]
            subgraph brw["Kiosk browser (sandboxed renderer), origin http://127.0.0.1:8765"]
                fe["Frontend: capture, fitting, physics, render<br/>DS1, DS2"]
                gl["GLB / texture / WASM decoders"]
            end
            svc["mirror-service on 127.0.0.1:8765<br/>HTTP control + WS stream<br/>DS4–DS7 (RAM)"]
            launcher["Launcher (starts service, then browser)"]
        end
        subgraph fs["Local filesystem"]
            cat[("Catalogue, GLBs, calibration, frontend build<br/>(read-only at runtime)")]
            logs[("Logs DS8 (allow-listed, no people's data)")]
            spill[("OS spill DS10: page file, hiberfil, crash dumps<br/>browser profile, temp files")]
        end
        subgraph offacct["Maintenance / offline account"]
            off["Offline tools: digitise, calibrate"]
        end
        other["Other local processes and users<br/>(apps, agents, other accounts)"]
    end
    supplier[(Untrusted product files:<br/>images, GLB, archives)]
    registries[(npm, PyPI, model hubs)]
    net((Network / Internet / store LAN))
    admin([Operator / developer / remote admin])

    cust -- "is seen by (TB1)" --> cam
    cam -- "getUserMedia (TB1)" --> fe
    fe -- "frames up, results down (TB2)" --> svc
    svc -- "read (TB3)" --> cat
    svc -- "write (TB3)" --> logs
    fe -- "fetch /assets (TB9)" --> gl
    cat -- "GLBs (TB9)" --> gl
    fe -- "composite" --> disp
    disp -- "visible to" --> pass
    att -. "touch, USB, keys, theft (TB5)" .-> machine
    supplier -- "import (TB4)" --> off
    off -- "publish approved assets (TB9)" --> cat
    registries -- "install / weights (TB8)" --> svc
    registries -- "install / weights (TB8)" --> off
    registries -- "bundle (TB8)" --> fe
    other -. "loopback connect, camera, screen, files (TB10)" .-> svc
    other -.-> cam
    other -.-> spill
    svc -. "page out / dump (DS10)" .-> spill
    fe -. "cache / dump (DS10)" .-> spill
    machine -. "egress: telemetry, CDN, crash upload, sync (TB6)" .-> net
    net -. "inbound (TB11)" .-> machine
    admin -- "debug, logs, updates, remote access (TB7)" --> machine
    launcher --> svc
    launcher --> brw
```

| ID | Boundary | Source | New? |
|---|---|---|---|
| TB1 | Camera device → browser | overview § 11 | |
| TB2 | Browser ↔ `mirror-service` over loopback HTTP/WS | overview § 11 | |
| TB3 | `mirror-service` ↔ local filesystem | overview § 11 | |
| TB4 | Offline tools ↔ untrusted product files | overview § 11 | |
| TB5 | Kiosk user (public) ↔ browser/OS/hardware | overview § 11 | |
| TB6 | Machine → network (egress) | overview § 11 | |
| TB7 | Operator/developer/remote-admin access, update channels | overview § 11 | |
| **TB8** | **Software supply chain → machine** (npm, PyPI, model hubs, build output, deployment copy) | added by A-3 | New |
| **TB9** | **Catalogue publication → runtime parsers** (offline output becomes input to the browser's GLB/texture/WASM decoders and to the service's file serving) | added by A-3 | New |
| **TB10** | **Other local principals ↔ mirror resources** (other processes and user accounts reaching the loopback port, the camera, the screen, the files and process memory) | added by A-3; overview TB2 mentions the port only | New |
| **TB11** | **Network → machine (inbound)** (store LAN/Wi-Fi, Bluetooth, listening services) | added by A-3; overview TB6 covers egress only | New |

| ID | New data store | Contents | Note |
|---|---|---|---|
| **DS15** | **Screen content and captures of it**: the live mirrored video and overlays on the display; any screenshot, Game Bar recording, Windows Recall snapshot (Copilot+ PCs only), remote-support screen view | AS-1, AS-2 | The display output is itself customer-derived. Any screen-capture path is an exfiltration and remanence path |

The overview's DS10 should also name, explicitly, the **browser profile** (HTTP cache, IndexedDB, Cache Storage, service workers, session-restore data), **temp files and library caches**, and **Volume Shadow Copies / File History** (deleted files can survive there). See the proposed edits in the completion report.

## 6. Threat analysis

### 6.1 Rating method

- **Likelihood (L)**: 1 Low (needs a skilled, motivated attacker or an unlikely accident), 2 Medium (plausible in a public deployment or by default misconfiguration), 3 High (expected by default, or trivial for a passer-by).
- **Impact (I)**: 1 Low (cosmetic, brief outage), 2 Medium (outage, metadata leak, wrong advice), 3 High (customer-derived data exposed locally, or code execution with limited reach), 4 Critical (customer-derived data leaves the machine, persists on disk unprotected, or full machine compromise).
- **Risk = L × I**: 9–12 **Critical**, 6–8 **High**, 3–4 **Medium**, 1–2 **Low**. Ratings are **inherent** (before the controls in § 7). The *Residual* column is the expected rating once the listed PoC-must controls are verified.
- **Owner** is the agent that implements the mitigation. "Human" means a decision or a physical/OS action that no agent performs. The **Application Security Engineer** and **Test Automation Engineer** run the Phase E verification unless noted.
- **Verification**: every entry is **planned, NOT TESTED**. "C-0" means it can be automated with the Phase C contract-test harness. Everything else is Phase E.

STRIDE letters: **S**poofing, **T**ampering, **R**epudiation, **I**nformation disclosure, **D**enial of service, **E**levation of privilege.

### 6.2 TB2: browser ↔ mirror-service (loopback HTTP and WebSocket)

Key facts. Loopback ports are reachable by every process and every user account on the machine. WebSockets are not covered by the browser's same-origin policy. Cookies are shared across ports of the same host, so they cannot isolate `127.0.0.1:8765` from another server on `127.0.0.1`. The `sessionId` sits in URL paths, so it ends up in access logs unless those are suppressed.

| ID | STRIDE | Threat / scenario | L | I | Risk | Mitigation | Residual | Owner | Verification (planned) |
|---|---|---|---|---|---|---|---|---|---|
| T-01 | S, I | A local process (another account, or any app) calls `GET /sessions/{id}/measurements` or `/resources/{rid}` using a `sessionId` it learned from a log, from browser history or by observing the UI | 2 | 4 | **High** | SEC-05 session token required on every `/sessions/{id}/**` call; SEC-17 no ids or tokens in logs; random 128-bit+ `sessionId` (contract already says unguessable) | Low (same-user code: R1) | Backend Architect | C-0 API tests: no token, wrong token, token of an ended session → 401; log canary scan |
| T-02 | S, T, I | **WebSocket hijacking by a local process**: it attaches to `/sessions/{id}/stream` before or alongside the browser, receives `perception_frame`/`body_model`/masks, or injects frames so the customer sees manipulated overlays | 2 | 4 | **High** | SEC-05 token on the upgrade (via `Sec-WebSocket-Protocol`), exactly one stream per session (second upgrade → 409), token invalid after purge; SEC-04 Origin check | Low | Backend Architect | C-0: raw WS client with no token / a guessed token / a second connection → refused; frames on a refused socket never reach perception |
| T-03 | S, I | **Cross-site WebSocket hijacking (CSWSH)** from any web page in *any* browser on the machine (the kiosk, or the operator's everyday Chrome on the dev laptop) opening `ws://127.0.0.1:8765/...` | 2 | 4 | **High** | SEC-04 exact `Origin` match on upgrade; SEC-05 (a foreign page cannot learn the token); SEC-12 kiosk URL allowlist so the kiosk never loads foreign pages | Low | Backend Architect | Test pages served from `http://localhost:8765`, `http://127.0.0.1:<other port>` and a `null` origin (sandboxed iframe) attempt the upgrade → 403 |
| T-04 | T, D | **Cross-origin "simple" requests**: a foreign page sends no-cors `POST /sessions` (text/plain body) to create sessions and lock out the kiosk (409), or state-changing requests that need no preflight | 2 | 2 | Medium | SEC-04 reject non-GET requests without a same-origin `Origin` (and `Sec-Fetch-Site` other than `same-origin` when present); require `Content-Type: application/json`, which forces a preflight the service never approves; never emit CORS headers | Low | Backend Architect | C-0: `POST` with `text/plain`, with a foreign `Origin`, with `Sec-Fetch-Site: cross-site` → rejected; no `Access-Control-*` header in any response |
| T-05 | I, S | **DNS rebinding**: a page on `attacker.example` re-resolves its name to 127.0.0.1, becomes same-origin with the service from the browser's point of view, and reads responses (health, catalogue, calibration; session data if it can obtain an id) | 2 | 3 | **High** | SEC-03 strict `Host` allowlist: exactly `127.0.0.1:<port>`; everything else gets 421 (amended: 421 only, ADR-0007; including `localhost`, to keep one canonical origin). SEC-12 URL allowlist. Chromium's Local/Private Network Access restrictions are defence in depth only, not relied on | Low | Backend Architect | C-0: requests with `Host: attacker.example:8765`, `Host: localhost:8765`, missing Host → rejected. Phase E: rebinding simulation from a test page |
| T-06 | S, I | **Port squatting / service impersonation**: another local process binds 127.0.0.1:8765 before the service starts (or during a restart). The kiosk browser loads the impostor's page on the same origin, which inherits the persisted camera permission; the impostor receives camera frames and controls the public display | 1 | 4 | Medium | SEC-02 the launcher starts the service, waits for its own child to report a successful **exclusive** bind, and only then starts the browser; the service fails closed if the port is taken; SEC-13 no unknown software on the kiosk; commercial: SEC-29 application allowlisting | Low | Backend Architect (service), Frontend Developer (launcher) | Phase E: occupy the port with a dummy listener, start the mirror → service exits non-zero, browser not launched, "unavailable" screen; a second bind attempt on a running service fails |
| T-07 | D, E | **Malformed or oversized stream messages**: header length `N` up to 4 GiB, blob ranges outside the message, `byteLength` ≠ width×height×channels, huge dimensions, permessage-deflate bombs; crash, memory exhaustion, or a parser bug in native array code | 2 | 2 | Medium | SEC-07 limits and bounds checks; compression off; strict header schema | Low | Backend Architect | C-0 fuzz/property tests on the framing parser; memory stays bounded; service survives and logs an error type only |
| T-08 | D | **Flooding**: a client ignores `maxInFlight`, opens many connections, or holds connections open (slowloris) | 2 | 2 | Medium | SEC-07 server-side in-flight enforcement (excess → `frame_dropped{busy}`), one stream per session, connection and request-rate limits, timeouts | Low | Backend Architect | Load test with a misbehaving client; hot-loop latency of the legitimate session recorded |
| T-09 | I | **Verbose errors and exposed developer endpoints**: FastAPI `/docs`, `/redoc`, `/openapi.json`; stack traces; errors that echo request values | 2 | 1 | Low | SEC-08 | Low | Backend Architect | C-0: those paths → 404 in kiosk mode; an induced exception returns a generic body |
| T-10 | I, E | **Path traversal and Windows name tricks in `/assets/{assetFile}`**: the v0.2 pattern `^[A-Za-z0-9._-]+$` allows `..`, a leading dot, trailing dots (Windows strips them, so `a.glb.` aliases `a.glb`) and reserved device names (`CON`, `NUL`). Risk of serving files outside the catalogue (logs, other local files) or hanging on device names | 2 | 3 | **High** | SEC-09: serve only files named by an *approved* catalogue entry (allowlist lookup, not a path join), check the resolved path stays inside the assets directory, tighten the pattern, verify SHA-256 | Low | Backend Architect | C-0 traversal corpus: `..`, `.`, `.hidden`, `a.glb.`, `CON`, `NUL.glb`, URL-encoded variants, very long names → 404/400 |
| T-11 | E, I | *Amended 2026-11-08.* **A request, flag or setting that makes the service save people's data**: originally `debugCapture: true` from any client (v0.2) or an operator debug-capture flag; today any page, local process or operator trying to switch on persistence of frames, landmarks, masks, meshes or measurements | 2 | 4 | **High** | SEC-06: no such feature exists (ADR-0008). `debugCapture` is rejected in requests (400) and absent from `Session`/`SessionCreated`; the receipt has no `retained`; no write path exists on the session path | Low | Backend Architect, Frontend Developer, Privacy Engineer | C-0: `debugCapture` in a create request → 400; contract tests reject `debugCapture` in responses and `retained` in receipts; CI code/config scan; no-write-path E2E (file and hash diff before/after a full fixture session) |
| T-12 | T, E | **Injection into the UI**: catalogue strings (product names), `sizeOverrides` or error messages rendered as HTML → XSS in the kiosk origin, which has camera permission and the session token | 1 | 3 | Medium | SEC-25 (text-only rendering, no `innerHTML`/`eval`), SEC-10 CSP (`script-src 'self'`) | Low | Frontend Developer | Phase E: catalogue entry with an HTML/script payload in `name` renders as text; CSP blocks inline script (console report) |
| T-13 | I | **Customer data in browser persistence**: measurements or meshes cached by the HTTP cache, back/forward cache, a service worker, IndexedDB or `localStorage` | 2 | 3 | **High** | SEC-10 `Cache-Control: no-store` on `/sessions/**`; SEC-16 no service worker, no persistent web storage of customer data | Low | Frontend Developer, Backend Architect | Phase E canary session, then scan the browser profile directory for the canary values |
| T-14 | R | **Unaccountable actions**: sessions ended or modes switched (verbose logging, fixture, mock) with no trace; deletion claimed but unverifiable | 2 | 1 | Low | SEC-17 minimal local audit events (event type, reason, time; no customer data); `DeletionReceipt` already exists | Low | Backend Architect | Review the audit log after a scripted day |

### 6.3 TB1 and TB10: camera, screen and other local principals

| ID | STRIDE | Threat / scenario | L | I | Risk | Mitigation | Residual | Owner | Verification (planned) |
|---|---|---|---|---|---|---|---|---|---|
| T-15 | I | **Other apps use the camera** while the mirror runs. Windows can share a camera between apps (Frame Server), and the "desktop apps" camera permission is one switch for all desktop apps, the browser included. The dev laptop has 8 per-app camera consent entries (§ 4.2) | 2 | 4 | **High** | SEC-24 only the kiosk browser may use the camera: uninstall or deny other apps, no virtual camera drivers; SEC-13 dedicated kiosk image with minimal software; commercial SEC-29 allowlisting | Medium (driver/OEM utilities) | Human (image), Security Architect (spec) | Phase E: list camera-capable apps in Settings > Privacy > Camera and the ConsentStore "last used" history after a test day; try to open the camera from a second app during a session |
| T-16 | S, T | **Camera spoofing**: a virtual camera driver or a swapped USB camera feeds attacker video (inappropriate content on a public screen, manipulated measurements) | 1 | 2 | Low | SEC-24 the frontend selects the expected device by label/ID and refuses others; SEC-14 the camera cable is inside the enclosure | Low | Frontend Developer | Phase E: add a virtual camera → frontend refuses it |
| T-17 | I | **The origin's camera permission is reused**: anything served from `http://127.0.0.1:8765` inherits camera access | 1 | 4 | Medium | SEC-09 the service serves only the frontend build and approved assets; SEC-10 CSP; SEC-12 camera allowed only for that exact origin by policy; SEC-02 | Low | Backend Architect | Phase E: route inventory test (only the expected paths exist) |
| T-41 | I, E | **Same-user code execution** (malware, a second app run under the kiosk account, a compromised dependency) reads browser or service memory, the token or the screen. No in-app control stops this (A4) | 1 (kiosk image) / 2 (dev laptop) | 4 | **High** (dev laptop) / Medium (kiosk) | SEC-13 dedicated non-admin kiosk account with nothing else installed; SEC-19/20 supply chain; commercial SEC-29, SEC-31 | Medium; accepted as R1 | Human (image), Security Architect | Phase E: installed-software and autorun inventory of the kiosk image matches the approved list |
| T-42 | I | **Other accounts and services on the machine** (3 enabled accounts on the dev laptop) reach the loopback API or read world-readable logs or temp files | 2 | 3 | **High** | SEC-05 token; SEC-22 ACLs (logs readable only by the service account and administrators); SEC-13 single kiosk account | Low | Backend Architect, Human | Phase E: from a second standard account, call the API and read the log/debug paths → denied |
| T-43 | I | **Screen capture of the mirror (DS15)**: screenshots, Xbox Game Bar recording (Win+Alt+R) or background recording, Windows Recall snapshots on Copilot+ hardware, remote-support screen view | 2 | 4 | **High** | SEC-13 Game Bar/capture and Recall disabled, no keyboard attached (SEC-14); SEC-23 no remote-view tools; SEC-12 `ScreenCaptureAllowed` false in the browser | Low | Human, Security Architect | Phase E: settings/registry checklist; attempt a capture shortcut on the kiosk |

### 6.4 TB3: mirror-service ↔ filesystem, and data remanence

| ID | STRIDE | Threat / scenario | L | I | Risk | Mitigation | Residual | Owner | Verification (planned) |
|---|---|---|---|---|---|---|---|---|---|
| T-18 | I | **Customer data in logs**: Uvicorn access logs carry `sessionId` in paths; exception tracebacks (especially "rich" tracebacks that print local variables) dump frame arrays, measurements or `userHeightCm`; debug `print`s of envelopes. Very likely by default | 3 | 3 | **Critical** | SEC-17 logging allowlist (type, ids, sizes, timings, error codes), access log off or path-redacted, tracebacks without locals, no payload/token logging; A-4 sets log retention | Low | Backend Architect, Privacy Engineer | Phase E canary session (synthetic frame with a unique byte pattern, `userHeightCm = 173.4567`, a known token) then search every log, console capture and crash dump for the canaries; C-0 unit test on the log formatter |
| T-19 | I | **Temp files and library caches**: Python `tempfile`, OpenCV/Open3D/MediaPipe writing intermediates, NumPy memmaps, browser GPU/shader caches | 2 | 3 | **High** | SEC-16 no disk writes on the session path (code rule + review); temp directory of the kiosk account monitored; library behaviour reviewed when adopted (B-1/B-2) | Low | Backend Architect, Human Perception Engineer, Body Reconstruction & Measurement Engineer | Phase E: snapshot of file listings (profile, `%TEMP%`, app dirs) before and after a canary session; diff must show no new customer-derived files; Process Monitor trace if its download is approved |
| T-20 | I | *Amended 2026-11-08.* **People's data written to disk outlives the session**: a debugging shortcut, a library intermediate or a developer habit (saving a frame "just to look", a screenshot during a tester session) writes frames, masks, meshes or measurements; the file is then indexed by Windows Search, synced by OneDrive or File History, preserved in Volume Shadow Copies, copied into `evidence/` or pushed to a git remote | 2 | 4 | **High** | SEC-06 no feature saves people's data, enforced by a code/config scan and a no-write-path test; SEC-16 no disk writes on the session path; SEC-26 evidence and fixtures synthetic or licensed only, runtime folders git-ignored and denied to agents; SEC-15 FDE for what slips through (deleted SSD data is not reliably erased) | Low–Medium | Privacy Engineer, Backend Architect, Human | C-1/CI: code/config scan; E2E no-write-path test; git pre-push check for media in `evidence/` and `tests/fixtures/` (proposed) |
| T-21 | T | **Tampering with catalogue, GLBs, calibration, the frontend build or service code** by a non-admin local user or process: malicious asset aimed at the browser's parsers, altered calibration (wrong sizes), modified frontend | 1 | 4 | Medium | SEC-22 these paths are writable only by the maintenance/admin account; the service checks each GLB's SHA-256 against its catalogue entry before serving; commercial SEC-33 signed catalogue manifest | Low | Backend Architect, Human | Phase E: `icacls` review; modify a GLB byte → service refuses to serve it |
| T-44 | I | **OS-level remanence (DS10)**: page file (21.5 GB allocated, not cleared at shutdown), `hiberfil.sys` (hibernation enabled), kernel small dumps, WER per-app minidumps (`LocalDumps` key present), browser crash minidumps; Python does not zero freed buffers | 2 | 3 | **High** | SEC-15 FDE (protects all of these at rest); SEC-16 hibernation off, WER local dumps and upload disabled for the kiosk processes, browser crash reporting off, best-effort zeroing of frame/mask buffers on purge; memory headroom (overview § 5) | Low (at rest, with FDE); Medium while running (R1) | Human (OS), Privacy Engineer, Backend Architect | Phase E: `powercfg /a`, registry and policy checklist recorded; force-crash a fixture-mode service and confirm no dump file appears |

### 6.5 TB4 and TB9: offline pipeline inputs and catalogue → runtime parsers

| ID | STRIDE | Threat / scenario | L | I | Risk | Mitigation | Residual | Owner | Verification (planned) |
|---|---|---|---|---|---|---|---|---|---|
| T-22 | E | **Malicious product images** exploit native decoders (libwebp, libpng, libjpeg, libtiff via Pillow/OpenCV; e.g. the 2023 libwebp heap overflow class) in the offline tools → code execution as the operator, on the same disk as the mirror | 2 | 3 | **High** | SEC-21 input allowlist (PNG/JPEG only), size and pixel limits, decode-and-re-encode step, patched pinned libraries, tools run under a separate non-admin account with the service stopped and the network off; commercial SEC-33 separate digitisation workstation/VM | Medium (decoder 0-days) | Product Digitisation Engineer | Phase E: malformed-image corpus (truncated, oversized dimensions, polyglots, wrong magic) → clean rejection, no crash |
| T-23 | D, E | **Decompression bombs and archive attacks**: pixel bombs, zip bombs, zip-slip paths (`../../`) in supplier archives, output names built from SKUs containing path characters | 2 | 2 | Medium | SEC-21 pixel cap (e.g. Pillow `MAX_IMAGE_PIXELS`), archive size/entry limits and path checks (or no archives at all), output names from a sanitised `productId` | Low | Product Digitisation Engineer | Phase E: bomb and zip-slip fixtures → rejected; outputs only inside the output directory |
| T-24 | E, I | **Supplier 3D files**: `.blend` files with auto-run Python, glTF with `uri` values pointing outside the folder (`../`) or to `http(s)://` (egress, SSRF-like fetch), OBJ/MTL path references | 2 | 3 | **High** | SEC-21: never open supplier `.blend` files; Blender only with `--factory-startup --disable-autoexec`; glTF/GLB inputs re-exported with embedded buffers and images; reject external URIs | Low | Product Digitisation Engineer | Phase E: fixture GLB with an external `uri` and a `../` `uri` → rejected; Blender command line reviewed |
| T-25 | T | **Malformed or over-budget GLB reaches the runtime** (validation skipped, manual approval of a bad file) | 2 | 2 | Medium | SEC-21 approval gate requires Khronos glTF Validator + project checks (GLB only, no external URIs, extension allowlist, triangle/texture budgets from poc-targets) to pass; SEC-09/22 SHA-256 | Low | Product Digitisation Engineer, XR Immersive Developer | C-0/Phase E: catalogue loader refuses entries whose validation record is missing or failed |
| T-26 | I | **Confidential product images leave the machine** via online tools (cloud background removal, AI APIs) or tools that download models on first use (e.g. `rembg` model downloads, Hugging Face Hub) | 2 | 2 | Medium | SEC-21 network off for offline runs; SEC-20 weights pre-provisioned by hash, `HF_HUB_OFFLINE=1`; register review of every tool | Low | Product Digitisation Engineer | Phase E: offline-tool run with the network disabled succeeds |
| T-27 | E | **Malformed GLB/texture exploits the browser**: native image decoders, WebGL/ANGLE, the GPU driver, or the WASM decoders (Draco, Basis/KTX2, meshopt) | 1 | 4 | Medium | Browser sandbox; SEC-21 validation; SEC-22 integrity; the frontend checks the asset's SHA-256 (Web Crypto) before parsing; SEC-28 browser patching in maintenance windows | Low–Medium | XR Immersive Developer | Phase E: GLB fuzz corpus through the loader in Playwright; tampered asset refused |
| T-28 | D | **Over-budget assets** exhaust GPU memory or RAM → browser crash, which may write a crash dump containing frames | 2 | 2 | Medium | SEC-21 budgets; SEC-16 crash dumps off | Low | XR Immersive Developer | Phase E: budget check in the validator; WebGL context-loss handling test (overview § 9) |
| T-29 | I, T | **Runtime fetches of external resources**: glTF external URIs, Three.js `DRACOLoader`/`KTX2Loader` decoder paths that point at a public CDN in many examples, web fonts, MediaPipe WASM/model files loaded from a CDN | 2 | 2 | Medium | SEC-11 everything self-hosted and same-origin; SEC-10 CSP `connect-src`/`script-src` `'self'` blocks the rest; product-asset contract already forbids external asset URIs | Low | Frontend Developer, XR Immersive Developer | Phase E: scan the built bundle for `http://`/`https://` literals; run the E2E suite with the network disabled; CSP violation reports must be empty |

### 6.6 TB5: physical attacks on an unattended kiosk

| ID | STRIDE | Threat / scenario | L | I | Risk | Mitigation | Residual | Owner | Verification (planned) |
|---|---|---|---|---|---|---|---|---|---|
| T-30 | E | **Kiosk escape**: keyboard shortcuts (Win, Alt+Tab, Ctrl+N/O/P, F12, Ctrl+Alt+Del → Task Manager), touch edge swipes and multi-finger gestures, browser UI (context menu, file pickers, print, downloads, devtools, links on error pages), OS pop-ups (notifications, Windows Update restart prompts, accessibility shortcuts such as Sticky Keys) → a desktop as the kiosk user | 2 (3 if a keyboard is reachable) | 4 | **High** | SEC-12 browser policies; SEC-13 OS lockdown (dedicated account, shell replacement or Assigned Access where the edition allows, notifications and gestures off); SEC-14 no keyboard or mouse reachable | Medium on Windows Home (no Assigned Access); Low on Pro/Enterprise/IoT | Security Architect (spec), Human (apply), Frontend Developer (in-app) | Phase E: written kiosk-escape test script run on the target machine (every shortcut, gesture and UI path above); result per item |
| T-31 | E, I | **Malicious USB device**: keystroke injection (a "rubber ducky" types commands in seconds), USB mass storage carrying malware or used to copy files, USB network adapter, DMA through USB4/Thunderbolt | 2 | 4 | **High** | SEC-14 enclosure covering all ports, USB mass storage disabled (`USBSTOR` currently enabled, § 4.2), firmware/Kernel DMA Protection where available; commercial SEC-29 device-installation restrictions | Low with enclosure | Human | Phase E: physical inspection; insert a USB stick → not mounted |
| T-32 | I | **Theft of the device or its disk**; offline reading of the page file, `hiberfil.sys`, crash dumps, browser profile, Wi-Fi and agent credentials, confidential catalogue | 2 | 4 | **High** | SEC-15 full-disk encryption with TPM; SEC-16 remanence controls; SEC-14 physical locking; credential minimisation (no saved operator passwords) | Low–Medium (TPM-only unlock does not stop advanced attacks on a stolen running/sleeping machine) | Human | Phase E: `manage-bde -status` (admin; status only) recorded in evidence |
| T-33 | E | **Firmware and boot bypass**: boot from external media, change boot order, disable Secure Boot, reset BIOS | 1 | 4 | Medium | SEC-14 firmware admin password, external boot disabled, Secure Boot on (with FDE bound to the TPM, tampering forces recovery) | Low | Human | Phase E: firmware settings checklist |
| T-34 | I | **Next customer or bystander sees the previous customer's data**: the customer walks away mid-session and their measurements or body overlay stay on screen | 3 | 2 | **High** | SEC-27 person-absent and idle timeouts return to the attract screen and clear all state (durations from A-4) | Low | Frontend Developer, Privacy Engineer | Phase E E2E: fixture video with the person leaving → UI cleared within the A-4 timeout |
| T-35 | I | **Shoulder surfing / photographing the public screen** during a session | 3 | 1 | Medium | Design choice for A-4 (e.g. measurements hidden by default, shown on request); security cannot fully mitigate | Medium (accepted, R6) | Privacy Engineer, Frontend Developer | UX review |
| T-36 | D | **Physical disruption**: unplugging the camera, power cuts, covering the lens | 2 | 1 | Low | Plain-mirror floor (overview § 9); enclosure | Low | Frontend Developer | Phase E failure-mode tests (overview § 9) |

### 6.7 TB6 and TB11: network egress and inbound

| ID | STRIDE | Threat / scenario | L | I | Risk | Mitigation | Residual | Owner | Verification (planned) |
|---|---|---|---|---|---|---|---|---|---|
| T-37 | I | **Browser telemetry and cloud features**: usage metrics and crash uploads (browser crash minidumps can contain heap memory, i.e. frames), sync and sign-in, cloud spellcheck, translation, search suggestions, enhanced Safe Browsing, Edge sidebar and Copilot page-context features, shopping assistants. Consumer defaults on the dev machine, with no policy keys present (§ 4.2) | 3 | 4 | **Critical** | SEC-12 enterprise policies turn these off (and the URL allowlist limits what pages exist at all); SEC-18 no network during sessions as the backstop | Low | Security Architect (policy spec), Human (apply) | Phase E: export `edge://policy` or `chrome://policy` to evidence; egress capture during a scripted session (see SEC-18) |
| T-38 | I | **OS-level egress**: Windows Error Reporting uploads, diagnostic data (Home cannot go below "Required"), OneDrive/File History sync of folders, cloud-backed features, endpoint-security cloud scanning and sample submission (Bitdefender on the dev machine) | 2 | 4 | **High** | SEC-16 WER upload off; SEC-18 disconnected sessions; SEC-23 endpoint agent policy reviewed by the human; SEC-26 no customer data in synced folders | Low (disconnected) / Medium (connected) | Human, Privacy Engineer | Phase E: egress capture; WER and sync settings checklist |
| T-39 | I, T | **Application and library egress**: Python packages that download models or send analytics at runtime, frontend CDN loads, update checks inside libraries | 2 | 3 | **High** | SEC-11 self-contained bundle; SEC-20 weights pre-provisioned, hub libraries forced offline; SEC-18 | Low | Backend Architect, Frontend Developer | Phase E: the full system runs with the network disabled; egress capture with the network enabled shows no connections from the service or browser process |
| T-40 | I | **Developer-tooling egress on the dev machine**: AI coding agents (including this project's Claude Code sessions) reading people's data and sending it to a cloud API; `git push` of `evidence/` | 2 | 4 | **High** | SEC-06 no people's data is ever on disk to read (ADR-0008); SEC-26 runtime folders (`var/` and the other denied paths) git-ignored and denied to agents; evidence policy (synthetic or licensed only, PRIV-30) | Medium | Human (settings), Privacy Engineer | Review of `.claude/settings.json` deny rules and `.gitignore`; Evidence Collector checks evidence folders for media |
| T-45 | S, E | **Inbound network attack**: a LAN/Wi-Fi attacker reaches the service if it is mis-bound (0.0.0.0/`::`), or reaches other listening services (11 wildcard listeners on the dev laptop), Bluetooth | 1 | 4 | Medium | SEC-01 loopback-only bind; SEC-18 disconnected; inbound firewall default-deny; SEC-13 unneeded services removed | Low | Backend Architect, Human | Phase E: `Get-NetTCPConnection -State Listen` shows 8765 on 127.0.0.1 only; connection attempt from another LAN host fails |

### 6.8 TB7: operators, remote administration and updates

| ID | STRIDE | Threat / scenario | L | I | Risk | Mitigation | Residual | Owner | Verification (planned) |
|---|---|---|---|---|---|---|---|---|---|
| T-46 | I, E | **Remote-admin channels**: RDP, Quick Assist, third-party remote tools, endpoint-security console remote tasks or live response. Used to watch the screen or pull data during sessions, or abused if the vendor console is compromised | 2 | 4 | **High** | SEC-23 no remote-access tools during the PoC; maintenance on site; endpoint agent policy decided by the human (H5); commercial SEC-32 audited, MFA-protected management that refuses to connect during sessions | Low–Medium | Human | Phase E: installed-software and listener inventory; agent policy recorded |
| T-47 | T, D | **Update channels**: automatic browser or OS updates reset or ignore policies, change behaviour, or restart the machine mid-session; our own deployment copied by hand from an unverified source | 2 | 2 | Medium | SEC-28 updates only in maintenance windows, never during opening hours, followed by a re-run of the policy and egress checks; deployment from a tagged commit with hashes recorded; commercial SEC-30 signed releases | Low | Human, Backend Architect | Phase E: post-update checklist rerun recorded |
| T-48 | E, I | **Debug features left on in the store**: service debug flag, browser devtools, verbose logging, fixture/mock stages presented as live | 2 | 3 | **High** | SEC-06, SEC-08, SEC-12; `/health` and `hello_ack` already expose stage `kind`; a "store mode" start-up self-check refuses to run if any debug setting is on | Low | Backend Architect, Frontend Developer | Phase E: start in store mode with each debug setting enabled → refuses to start or shows the indicator |

### 6.9 TB8: supply chain (packages, model weights, build)

| ID | STRIDE | Threat / scenario | L | I | Risk | Mitigation | Residual | Owner | Verification (planned) |
|---|---|---|---|---|---|---|---|---|---|
| T-49 | E | **Malicious or compromised npm/PyPI package** (typosquat, maintainer account takeover, malicious install script; npm saw several such compromises of popular packages in 2025). Runs on the dev machine at install, or ships in the frontend bundle or the service | 2 | 4 | **High** | SEC-19 lockfiles with hashes, `npm ci`/locked `uv sync`, install scripts off by default, minimal dependencies, register before install, a waiting period for new releases, audit before each phase gate; SEC-10 CSP `connect-src 'self'` and SEC-18 limit what bundled code can send | Medium (accepted, R4) | Backend Architect, Frontend Developer; AppSec Engineer audits | C-1/Phase E: lockfile-present and hash checks; `npm audit` and `pip-audit` reports in evidence (tool install needs approval) |
| T-50 | E | **Pickle-based model weights execute code on load**: PyTorch `.pt`/`.pth`/`.ckpt` loaded with `torch.load` (unless `weights_only=True`), `.pkl` (the SMPL family is distributed as pickles), `joblib`, `np.load(allow_pickle=True)`. Candidates on the register (TripoSR, SMPL-family, PIFu-family) are likely to ship in such formats; to confirm per model in B-2/B-3 | 2 | 4 | **High** | SEC-20 runtime accepts only non-executable formats (ONNX, TFLite/MediaPipe `.task`, safetensors, glTF); pickle formats only in offline tools, after SHA-256 match, with `weights_only=True`, ideally converted once to safetensors in an isolated step | Low | Human Perception Engineer, Body Reconstruction & Measurement Engineer, Product Digitisation Engineer | Phase E: static scan of `backend/` for `pickle`, `torch.load` without `weights_only=True`, `joblib.load`, `allow_pickle=True`; tampered-hash weight refused |
| T-51 | T | **Substituted or tampered weights** (wrong file, poisoned model); ONNX external-data paths that escape the model directory (path-traversal CVEs have occurred in ONNX tooling) | 1 | 3 | Medium | SEC-20 hash check against the register before load; models kept in a read-only directory; reject ONNX models with external data outside their own directory; keep ONNX/ONNX Runtime patched | Low | Human Perception Engineer | Phase E: modified weight file → load refused |
| T-52 | E, I | **Development servers on the mirror**: the Vite dev server (which has had file-serving bypass vulnerabilities) or a Python `--reload` server running in the store | 2 | 2 | Medium | SEC-13/SEC-19 the mirror runs only the static build and the service; no Node at runtime; dev servers bound to localhost on dev machines only | Low | Frontend Developer | Phase E: process inventory of the running kiosk |

### 6.10 Top risks (inherent)

| Rank | Threat | Risk | Why it ranks here |
|---|---|---|---|
| 1 | T-37 Browser telemetry, crash upload and cloud features | **Critical** (3×4) | On by default in consumer browsers; crash dumps can carry frames; the dev machine has no policies |
| 2 | T-18 Customer data in logs | **Critical** (3×3) | Default framework behaviour (access logs with session ids, tracebacks with locals) makes it likely |
| 3 | T-30 / T-31 Kiosk escape and malicious USB | **High** (2×4) | Unattended public machine; Windows Home lacks kiosk lockdown; USB storage enabled today |
| 4 | T-11 A request or flag that saves people's data (originally `debugCapture` settable by any client) | **High** (2×4) | One request turned on frame persistence in v0.2; the feature is now removed (ADR-0008) and the residual is Low |
| 5 | T-02 / T-03 Stream hijacking (local process or cross-site page) | **High** (2×4) | Loopback ports and WebSockets have no built-in isolation; the token was only proposed |

Close behind: T-15 camera use by other apps, T-50 pickle weights, T-49 compromised packages, T-32 device theft, T-43 screen capture, T-46 remote admin.

## 7. Security requirements

Every requirement is testable. **PoC-must** requirements gate the first session with a member of the public (not development with synthetic data). **Commercial-later** requirements are needed before a commercial deployment. All are **NOT TESTED**.

*Amended 2026-11-08 (machine scope).* The PoC has no sessions with members of the public. Requirements, or parts of requirements, labelled **[future public deployment]** gate only a future public deployment. All other PoC-must requirements apply to the PoC and gate the first **internal** session with a real person (team member or consenting tester) on the dev laptop, except where the row names a later gate. This is stricter than before, when consented-participant sessions needed none of § 7.

### 7.1 PoC-must

| ID | Requirement | Threats | Verification (planned) |
|---|---|---|---|
| SEC-01 | The service listens on `127.0.0.1:<port>` only (never `0.0.0.0` or `::`). Binding elsewhere needs an explicit operator flag, logs a warning and is refused in store mode | T-45 | `Get-NetTCPConnection -State Listen`; connection from another host fails |
| SEC-02 | **Fail-closed start-up.** The launcher starts the service as its child, waits for the child's "bound" signal **and for `GET /health` to report ready** (amended 2026-11-08, ADR-0007 BA-22), then starts the kiosk browser. The service binds with exclusive address use and exits non-zero if the port is taken; the launcher then shows "unavailable" and does not open the browser | T-06, T-17 | Port pre-occupied by a dummy listener → no browser; second bind on a running service fails |
| SEC-03 | **Host allowlist.** Every HTTP request and WS upgrade whose `Host` is not exactly `127.0.0.1:<port>` (exactly one Host header; absolute-form targets rejected) is rejected with **421** only (amended 2026-11-08, ADR-0007; was "400/421"). It is check 1 of the fixed order in SEC-04. The canonical origin is `http://127.0.0.1:<port>`; `localhost` is not served | T-05 | C-0 tests with foreign, `localhost` and missing Host headers |
| SEC-04 | **Origin and request-shape checks.** WS upgrades and all non-GET requests require `Origin` = `http://127.0.0.1:<port>`; a `Sec-Fetch-Site` other than `same-origin` is rejected; request bodies require `Content-Type: application/json`; the service never sends CORS headers. *Amended 2026-11-08 (ADR-0007 decision 6)*: an Origin or `Sec-Fetch-Site` failure is **403** on every route (was 400 on HTTP); a body without `application/json` is 415 (media-type parameters ignored; body-less requests need none); a body over 16 KiB is 413. One pure-ASGI middleware applies the fixed order 421 → 403 → 404/405 → 401 → 413 → 415 → 400 → 409 → 503, identically for HTTP and the WebSocket upgrade | T-03, T-04 | C-0 cross-origin, `null`-origin and `text/plain` tests; header scan |
| SEC-05 | **Session token.** `POST /sessions` returns a `sessionToken` (≥ 256 bits from a CSPRNG) once. It is required as `Authorization: Bearer` on every `/sessions/{id}/**` HTTP request and on the WS upgrade as a `Sec-WebSocket-Protocol` entry (`vtm.auth.<token>` alongside `vtm.v1`; the server selects `vtm.v1` and never echoes the token). Constant-time comparison; one stream per session; invalid after purge; never in URLs, logs or `GET` responses. `sessionId` gets a strict pattern | T-01, T-02, T-03, T-42 | C-0: missing, wrong, ended-session tokens → 401/403; second stream → 409; canary scan of logs |
| SEC-06 | *Rewritten 2026-11-08 (human decision, [ADR-0008](decisions/0008-no-storage-of-peoples-data.md); was "debug capture is operator-only").* **No feature exists that saves images or other data of people.** No operator flag, configuration option, environment variable, API field or build flag writes frames, landmarks, masks, meshes, measurements or fit state anywhere; `debugCapture` is rejected in requests (400) and absent from `Session`/`SessionCreated` (session-api 0.5.0); the deletion receipt has no `retained` (session-common 0.2.0). Operators, developers and agents never screenshot, record or photograph the display or camera while a real person is in a session (procedural) | T-11, T-20, T-40, T-43, T-48 | CI code/config scan for file, storage and recording APIs on the session path and for capture-like settings; C-0 contract tests (`debugCapture` → 400 and invalid in responses; `retained` invalid); E2E no-write-path test (file list and hash diff of the service directory, logs, `%TEMP%`, browser profile and repository before and after a full fixture session and a restart) |
| SEC-07 | **Stream input limits.** Maximum WS message size sized to the largest negotiated frame (a few MiB, not the 16 MiB library default); header length ≤ 64 KiB; blob ranges inside the message; `byteLength` = width × height × channels; dimensions ≤ the negotiated process size; strict header schema (unknown fields rejected); `maxInFlight` enforced server-side; permessage-deflate off; connection, rate and idle limits. *Amended 2026-11-08 (ADR-0007)*: the authoritative limits are those of stream-envelope **0.4.0**: `hello_ack.maxMessageBytes` = 8 + 65 536 + w × h × 4; header N ≤ 65 536 and 8 + N a multiple of 8; `byteOffset` multiple of 8, `byteLength` ≥ 1 and = product(shape) × dtype size, shapes ≥ 1, little-endian; process size ≤ 640 and the pixel format fixed by `hello`/`hello_ack`; `maxInFlight` 1–2 with one processing and one waiting slot; heartbeat both ways, R6 after 3 s of silence; hello within 2 s; close codes 1008 (violation), 4002, 4400, 4408; HTTP bodies ≤ 16 KiB (SEC-04). A per-minute session-create limit (BA-26) is **not** added for the PoC: demos are internal, one active session (409) and the token already bound the impact (R7); reconsider for a future public deployment (SEC-35) | T-07, T-08 | C-0 framing fuzz/property tests; misbehaving-client load test |
| SEC-08 | **Fail securely.** Generic error bodies with codes only; no stack traces or values in responses; `/docs`, `/redoc`, `/openapi.json` disabled in store mode; minimal `Server` header | T-09, T-48 | C-0 route and error tests |
| SEC-09 | **Serving allowlist.** `/` serves only the built frontend; `/assets/{file}` serves only files named by approved catalogue entries, by lookup (not path joining), with the resolved path checked inside the assets directory and the SHA-256 verified; tightened filename pattern (no leading dot, no `..`, no trailing dot, `.glb` only); no directory listings | T-10, T-17, T-21 | C-0 traversal and route-inventory tests |
| SEC-10 | **Browser security headers** on every response: `Content-Security-Policy: default-src 'none'; script-src 'self' 'wasm-unsafe-eval'; worker-src 'self'; connect-src 'self' ws://127.0.0.1:<port>; img-src 'self' blob: data:; media-src 'self' blob:; style-src 'self'; font-src 'self'; object-src 'none'; base-uri 'none'; form-action 'none'; frame-ancestors 'none'` (exact values tuned in C-1 and B-1, never adding external hosts); `Permissions-Policy` allowing only `camera=(self)`; COOP/COEP (ADR-0002); `Cross-Origin-Resource-Policy: same-origin`; `X-Content-Type-Options: nosniff`; `Referrer-Policy: no-referrer`; `Cache-Control: no-store` on `/sessions/**` | T-12, T-13, T-17, T-29 | Header tests; a deliberate external fetch is blocked (CSP report) |
| SEC-11 | **Self-contained runtime.** The frontend bundle includes every font, WASM module, decoder (Draco/KTX2/meshopt) and perception model it uses; no CDN. Runtime GLBs are binary GLB with embedded buffers and images and no external URIs | T-29, T-39 | Bundle scan for `http(s)://`; full E2E with the network disabled |
| SEC-12 | *Scope amended 2026-11-08*: the telemetry, crash-upload, sync and cloud-feature policies apply to the PoC browser on the dev laptop for every session with a real person (T-37); the kiosk lockdown parts (URL allowlist, devtools, downloads, printing, extensions, kiosk mode) are **[future public deployment]**. **Kiosk browser policy baseline** (enterprise policies, machine scope), at minimum: URL blocklist `*` with an allowlist of only the service origin; developer tools, downloads, printing, extensions, file-selection dialogs where possible, sign-in, sync, password manager and autofill off; metrics, diagnostic data, crash upload, spellcheck service, translation, search suggestions, sidebar/Copilot/page-context sharing and shopping features off; camera allowed only for the service origin; microphone, screen capture, geolocation and notifications denied; background mode off; a dedicated profile. Exact policy names are checked against the chosen browser's current documentation in Phase C, and their application on the chosen OS edition is confirmed (some policies apply only to managed devices) | T-03, T-05, T-30, T-37, T-43 | Policy export (`edge://policy` / `chrome://policy`) saved to evidence; kiosk-escape script; egress capture |
| SEC-13 | **[future public deployment]** (amended 2026-11-08; on the dev laptop only the screen-capture rule of SEC-06 applies) **Kiosk OS baseline**: dedicated standard (non-admin) kiosk account that auto-starts only the launcher; no other user apps, dev tools or Node runtime on the store image; notifications, touch edge gestures, Game Bar/screen recording and Recall (where present) off; Windows Update active hours cover opening hours with no forced restarts; unneeded listening services removed. On an edition with Assigned Access or Shell Launcher, use it (H1) | T-15, T-30, T-41, T-43, T-45, T-52 | Kiosk-escape script; software, autorun, listener and process inventories |
| SEC-14 | **[future public deployment]** (amended 2026-11-08) **Physical baseline**: enclosure covering USB ports, power button and camera cable; no keyboard or mouse reachable in the store; USB mass storage disabled; firmware admin password, external boot off, Secure Boot on | T-30, T-31, T-33, T-16 | Inspection checklist; USB stick not mounted; firmware settings photographed (no serials) |
| SEC-15 | **Full-disk encryption** (BitLocker or Windows Device Encryption, TPM-protected) on before any session with a member of the public; the recovery key kept offline by the human, never in the repository or evidence. *Amended 2026-11-08*: required before any session with a member of the public, i.e. **[future public deployment]**; on the dev laptop it is recommended before tester sessions (status unknown, G19) | T-32, T-44, T-20 | `manage-bde -status` (admin) with status lines only in evidence |
| SEC-16 | **Remanence controls**: hibernation off; WER local dumps and uploads off for the kiosk processes (Python, browser); browser crash reporting off; kernel dump at most "small"; no service worker and no customer data in IndexedDB, `localStorage` or Cache Storage; no disk writes on the session path; best-effort zeroing of frame and mask buffers at purge | T-13, T-19, T-28, T-44 | Canary session followed by a profile/temp/log/dump scan; `powercfg /a`; registry and policy checklist |
| SEC-17 | **Logging allowlist**: logs contain only event type, ids that are not secrets, sizes, timings and error codes; no payloads, blobs, measurements, `userHeightCm`, tokens or session ids in paths (access log off or redacted); tracebacks without local variables; minimal local audit events for session end reasons and mode changes | T-01, T-14, T-18 | C-0 formatter unit test; Phase E canary scan |
| SEC-18 | **Egress control**: customer sessions run with the machine **disconnected** (Wi-Fi and Ethernet off, Bluetooth off). If the human requires a connection, a host-firewall outbound default-deny for the kiosk account and processes is the minimum. Updates happen only in maintenance windows with no customers present | T-37, T-38, T-39, T-45 | Egress test: a scripted fixture session with packet capture on all non-loopback interfaces (Windows built-in `pktmon`) plus connection sampling of the browser and service processes; result: zero customer-session connections. This is the evidence for the poc-targets "zero customer-derived data off-machine" row |
| SEC-19 | **Dependency hygiene**: committed lockfiles with integrity hashes; `npm ci` and locked `uv sync` (or pip `--require-hashes`); npm install scripts disabled by default with a reviewed exception list; every package in the register before install; no adoption of a release in its first days unless it is a security fix; vulnerability audit before each phase gate | T-49, T-52 | Lockfile and hash check; audit reports in evidence |
| SEC-20 | **Safe model formats**: `mirror-service` loads only ONNX, TFLite/MediaPipe `.task`, safetensors or glTF/GLB; pickle-based formats (`.pt`, `.pth`, `.ckpt`, `.pkl`, `joblib`, `.npy`/`.npz` with pickles) are forbidden at runtime. Offline tools may load them only after a SHA-256 match against the register, with `torch.load(weights_only=True)` and `np.load(allow_pickle=False)` where possible, and should convert them once to safetensors. Weights are pre-provisioned; runtime downloads are forbidden (`HF_HUB_OFFLINE=1` and equivalents). *Amended 2026-11-08 (G17/G38, H9)*: known pickle-only weights are TripoSR **`model.ckpt`** (HF `stabilityai/TripoSR`) and **`facebook/dino-vitb16` `pytorch_model.bin`** (pulled by TripoSR); both may be used only offline, after a SHA-256 match against the register, loaded once with `torch.load(..., weights_only=True)` (never relying on the PyTorch default), converted to safetensors in an isolated step with the network off, and afterwards loaded only from the safetensors copy; the optional pickle scanner runs before the first load. SMPL-family `.pkl` and PIFu-family weights stay unadopted (Restricted, G38) | T-26, T-39, T-50, T-51 | Static scan for forbidden calls; tampered-hash test |
| SEC-21 | **Offline input hardening**: allowlisted input types (PNG/JPEG images; GLB for imports); pixel and file-size limits; decode-and-re-encode of images; no supplier `.blend` files and Blender only with `--factory-startup --disable-autoexec`; archive handling with size and path checks (or none); output names from a sanitised `productId`; approval requires the Khronos glTF Validator plus project checks (GLB only, no external URIs, extension allowlist, poc-targets triangle/texture budgets); tools run with the service stopped, under a non-admin maintenance account, network off | T-22, T-23, T-24, T-25, T-26, T-27, T-28 | Malformed-file corpus tests; validator gate test |
| SEC-22 | **File ACLs and integrity**: application code, frontend build, catalogue, assets, calibration and models are writable only by the maintenance/admin account and read-only for the kiosk account; logs readable only by the service account and administrators; the service verifies GLB hashes before serving | T-21, T-42 | `icacls` review; tamper test |
| SEC-23 | **No remote access during the PoC**: no RDP host, Quick Assist sessions, third-party remote tools or remote endpoint-agent tasks on the store machine; maintenance on site; the endpoint-security agent's cloud sample submission and remote features decided by the human (H5) | T-38, T-43, T-46 | Software and listener inventory; agent policy recorded |
| SEC-24 | **Camera exclusivity**: only the kiosk browser may use the camera (other apps removed or denied; no virtual camera drivers); the frontend selects the expected device and refuses others | T-15, T-16 | Camera app list and ConsentStore history review; virtual-camera test |
| SEC-25 | **Safe rendering in the frontend**: data from the catalogue, the service or the user is inserted as text only (`textContent`), never as HTML; no `eval`/`new Function` | T-12 | Code review; XSS payload fixture renders as text |
| SEC-26 | *Amended 2026-11-08 (ADR-0008).* **Development data separation**: no people's data exists on disk to separate (SEC-06). Runtime folders (`var/`, and the paths `captures/`, `sessions/`, `recordings/`, `evidence/**/raw/` that should never exist) are git-ignored, outside OneDrive/indexed/backed-up folders and denied to AI coding agents in project settings; `evidence/` and `tests/fixtures/` hold synthetic or licensed data only (PRIV-30) | T-20, T-40 | Settings and `.gitignore` review; evidence and fixture scan for media without synthetic/licensed provenance |
| SEC-27 | **No carry-over between customers**: on session end, idle timeout or person-absent timeout the UI returns to the attract screen and clears all session state; nothing from a previous session is visible or retrievable (durations from A-4) | T-34 | E2E test with a fixture video where the person leaves |
| SEC-38 | *Added 2026-11-08 (gate item G39; G36 exception).* **Runtime telemetry controls**: (1) ONNX Runtime telemetry is disabled at service start-up, before any model load or session, through the API's disable call (Python `onnxruntime.disable_telemetry_events()`, name confirmed against the pinned version in B-1), with `ORT_DISABLE_TELEMETRY=1` also set; on Windows the official builds use TraceLogging/ETW, which that variable does not switch off and which leaves the machine only through Windows diagnostic data, so SEC-18 and the egress test cover the remainder; (2) `HF_HUB_OFFLINE=1` for the service and every offline tool; (3) rembg only offline with an explicitly pinned, permissively licensed, hash-checked model, never its default `bria-rmbg` and never a cloud backend (`withoutbg`, `atlascloud`) or remote-model option; (4) no OpenTelemetry SDK or exporter installed (FastAPI's `opentelemetry-api` alone is allowed); (5) a project `.npmrc` with `ignore-scripts=true` and `update-notifier=false`, required at C-1. **G36 exception**: MediaPipe's anonymous usage metrics (no frames or media) are allowed; people's data never leaves the machine (PRIV-01). Sessions with real people still run disconnected (SEC-18), so no metrics are sent during them. MediaPipe's terms require users' informed consent for the metrics: legal review (PD-1, LQ-16) and the internal-tester notice (PRIV-12) | T-37, T-39, T-49 | C-1/CI: start-up order check for the ORT disable call; launch-environment check for `HF_HUB_OFFLINE`; lock-file check for `opentelemetry-sdk`/`opentelemetry-exporter-*`; `.npmrc` content check; rembg config check. B-1 records MediaPipe endpoints; E-2 egress test attributes all traffic |
| SEC-28 | **Patch and update discipline**: browser, OS and dependencies are updated in maintenance windows only, from vendor-signed channels; deployment uses a tagged commit with recorded hashes; after every update, SEC-12 and SEC-18 checks are re-run | T-27, T-47 | Post-update checklist in evidence |

### 7.2 Commercial-later

| ID | Requirement | Threats |
|---|---|---|
| SEC-29 | Application allowlisting (WDAC or AppLocker) so only the signed launcher, browser and service binaries run; device-installation restrictions (USB classes); Kernel DMA Protection required in the hardware specification | T-06, T-15, T-31, T-41 |
| SEC-30 | Signed release packages with an update channel that verifies signatures, supports rollback, and ships an SBOM; continuous vulnerability monitoring of the SBOM | T-47, T-49 |
| SEC-31 | Managed OS image (Windows IoT Enterprise or Enterprise with MDM), Assigned Access or Shell Launcher, Credential Guard/VBS where supported, standardised hardening baseline, chassis-intrusion detection | T-30, T-41 |
| SEC-32 | Remote management only through an audited, MFA-protected channel that refuses screen viewing or file access while a session is active | T-46 |
| SEC-33 | Product digitisation on a separate workstation or disposable VM; catalogue published as a signed manifest that the service verifies at start-up | T-21, T-22, T-24 |
| SEC-34 | Privilege separation: the service under its own account, separate from the kiosk browser account; perception/decoding in a low-privilege worker process | T-41, T-07 |
| SEC-35 | Kiosk-client authentication for `POST /sessions` (a per-boot secret provisioned by the launcher) and a tamper-evident local audit log | T-04, T-14 |
| SEC-36 | Hardware memory encryption where the platform supports it (e.g. AMD memory encryption features) and a decision on pre-boot authentication; independent penetration test and a security review of the DPIA before commercial launch | T-32, all |
| SEC-37 | Trusted Types (`require-trusted-types-for 'script'`) in the CSP | T-12 |

### 7.3 Mapping to poc-targets.md (privacy & security rows)

| poc-targets requirement | Security requirements that implement it | Verification |
|---|---|---|
| Zero customer-derived data transmitted off-machine | SEC-11, SEC-12, SEC-16, SEC-18, SEC-20, SEC-23, SEC-26, SEC-38 | SEC-18 egress test (Phase E) |
| Session data deleted at session end or timeout | SEC-05 (token invalidation), SEC-13/16 (no spill), SEC-27; deletion logic and durations are A-4's | A-4 tests + SEC-16 canary scan |
| No feature exists that saves images or other data of people (amended 2026-11-08; was "no raw frames persisted by default; debug capture opt-in") | SEC-06, SEC-16, SEC-17, SEC-26 | SEC-06 scan and no-write-path test; SEC-16 tests |
| Local services bound to loopback only | SEC-01, plus SEC-02–SEC-05 because loopback alone does not isolate the service on a shared machine | SEC-01–SEC-05 tests |

## 8. Residual risks

These remain after the PoC-must controls and need the human's acceptance at the Phase A gate.

| ID | Residual risk | Rating after PoC-must controls | Why it is accepted (PoC) / what reduces it later |
|---|---|---|---|
| R1 | Code running as the kiosk user (or as administrator) can read browser and service memory, the token and the screen | Medium | No in-app control can stop it. Reduced by a minimal image (SEC-13); later SEC-29, SEC-31, SEC-34 |
| R2 | Unknown (0-day) bugs in browser image/GLB/WebGL decoders, GPU drivers, or Python image decoders in the offline tools | Medium | Sandbox, validation and patching reduce it; later SEC-33 separate digitisation machine |
| R3 | Windows Home: no Assigned Access, limited policy enforcement, diagnostic data cannot be fully turned off, BitLocker management limited | Medium (High if real customers use Home) | Amended 2026-11-08: accepted for internal PoC demos on the dev laptop (sessions disconnected, nothing of people stored); resolved for a **[future public deployment]** by a Pro/Enterprise/IoT edition (H1) |
| R4 | A compromised dependency already inside the lockfile when it was taken | Medium | Hygiene and egress blocking limit the damage; later SEC-30 continuous monitoring |
| R5 | TPM-only disk encryption does not protect a stolen machine that is running or asleep against a capable attacker; RAM contents are live while running | Low–Medium | Hibernation off (SEC-16), no secrets beyond the session in RAM; later SEC-36 |
| R6 | Bystanders can see or photograph the public display | Medium | UX choices by A-4; inherent to a public mirror |
| R7 | A local process can still deny service (occupy the port before boot, create a session first, flood) | Low | Fail-closed start (SEC-02), limits (SEC-07); availability is the lowest-ranked asset |
| R8 | Python cannot guarantee that every copy of a frame is erased from process memory before reuse | Low | Short session lifetime, FDE for spill, best-effort zeroing |
| R9 | OEM and driver utilities (camera, GPU vendor apps) may access the camera or send telemetry outside our control | Medium on the dev laptop; Low on a clean image | SEC-13, SEC-24 on the store image |

## 9. Decisions needed from the human

| ID | Question | Recommendation |
|---|---|---|
| H1 | **OS edition of the mirror (A-6).** Windows 11 Home lacks Assigned Access and full policy and BitLocker management | *Answered 2026-11-08*: the PoC machine is the dev laptop (Home), internal demos only. **[future public deployment]**: Windows 11 Pro at minimum; Enterprise or IoT Enterprise for commercial use |
| H2 | **Network posture during customer sessions**: fully disconnected, or connected behind an outbound default-deny firewall | Disconnected during sessions; network only in maintenance windows |
| H3 | **Kiosk browser product**: Edge (preinstalled, more built-in cloud/AI features to switch off) vs Chrome (default on the dev machine) vs a plain Chromium build | Either Edge or Chrome is acceptable **only** with the SEC-12 policy set verified on the target OS edition; choose one and record it in the register. *Amended 2026-11-08*: for the PoC, the telemetry part of SEC-12 on the dev laptop's browser; the full kiosk choice is **[future public deployment]** |
| H4 | **May members of the public use the interim dev laptop?** It has dev tools, AI coding agents, an endpoint-security cloud agent, three accounts, internet on a Public profile, hibernation on, USB storage on, and unknown disk encryption | *Answered 2026-11-08 (G13)*: no, never. The dev laptop is the PoC machine for internal demos (team and consenting testers) only; public sessions need a **[future public deployment]** on a dedicated, hardened image |
| H5 | **Endpoint-security agent (Bitdefender on the dev machine)**: keep it on the store image? If yes, what about cloud sample submission and remote tasks | Keep malware protection, but turn off sample submission and remote features on the store image, or use Microsoft Defender with cloud sample submission off |
| H6 | **Debug capture in the store**: allowed at all? | *Superseded 2026-11-08 (human decision, ADR-0008)*: debug capture is removed entirely, for everyone, including consented testers (SEC-06) |
| H7 | **Disk-encryption recovery key custody** | The human keeps it offline (printed or in a password manager outside the project); never in the repository |
| H8 | **Physical enclosure** procurement and who installs it | **[future public deployment]**: needed before any unattended public session |
| H9 | **Pickle-format weights** (e.g. SMPL-family `.pkl`, TripoSR `.ckpt` if that is what is shipped): allow them in offline tools under SEC-20 conditions? | *Decided at the gate (G17/G38)*: allow offline only, hash-verified, `weights_only=True`, converted to safetensors; never at runtime. Applies to TripoSR `model.ckpt` and dino-vitb16 `pytorch_model.bin` (SEC-20) |
| H10 | **Accept residual risks R1–R9** at the Phase A gate | Accept for the PoC; revisit at the commercial decision |
| H11 | **Contract changes** needed for SEC-05, SEC-06 and SEC-09 (session-api and product-asset to 0.3.0, breaking) | Approve together with ADR-0005 |

## 10. Verification plan summary (Phase E)

All planned, all **NOT TESTED**. The Application Security Engineer owns the Phase E security test pack, the Test Automation Engineer automates what can run in CI, and the Evidence Collector stores results under `evidence/<date>-security-*`.

1. **C-0 / CI (automatable early)**: Host, Origin, token, content-type and CORS tests (SEC-03/04/05); framing fuzz (SEC-07); route inventory, traversal corpus, error bodies (SEC-08/09); header checks (SEC-10); log-formatter canary test (SEC-17); bundle URL scan (SEC-11); static scan for pickle loading (SEC-20).
2. **Canary session** (Phase E): a fixture session with a synthetic frame containing a unique byte pattern, a unique `userHeightCm` and a known token, then a scan of logs, the browser profile, `%TEMP%`, crash-dump folders and the service directory for the canaries (SEC-13/16/17).
3. **Egress test** (SEC-18): the same session with packet capture on non-loopback interfaces and connection sampling; the result is attached to the poc-targets row.
4. **Kiosk-escape script** (SEC-12/13/14): every shortcut, gesture, UI path and USB test in T-30/T-31, run on the target machine with results per item.
5. **Machine posture checklist** (SEC-14/15/16/22/23/24): read-only and admin queries recorded without secrets: `manage-bde -status`, `powercfg /a`, crash/WER settings, `icacls`, camera app list, listener and software inventories, browser policy export.
6. **Offline-pipeline corpus** (SEC-21): malformed images, bombs, zip-slip, external-URI glTF, over-budget GLB.

## 11. Related documents

- [ADR-0005 security baseline](decisions/0005-security-baseline.md)
- [overview.md § 11](overview.md#11-security--privacy-boundaries--to-be-completed-by-a-3--a-4) (boundaries and stores)
- [ADR-0002](decisions/0002-local-transport.md) (binding, origin and token hooks confirmed or replaced here)
- `docs/architecture/privacy/` (A-4: data inventory, retention, consent)
- [poc-targets.md](poc-targets.md) (privacy and security rows)
