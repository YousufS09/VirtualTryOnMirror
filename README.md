# Virtual Try-On Mirror (PoC)

[![ci](https://github.com/YousufS09/VirtualTryOnMirror/actions/workflows/ci.yml/badge.svg)](https://github.com/YousufS09/VirtualTryOnMirror/actions/workflows/ci.yml)

An in-store mirror/display with an RGB camera that lets customers virtually try on clothing and jewellery. All customer-derived processing happens locally on the mirror machine; nothing about a person is stored or sent anywhere.

```
Camera Capture → Human Perception → Body Reconstruction → Physical Measurement
→ Product Digitisation → Product Fitting → Physics Simulation → Three.js Rendering
```

## What it does today
- **Live mirror**: a local Python service reads the webcam and runs MediaPipe pose and segmentation; the browser shows the mirrored video with the products drawn on top.
- **3D garments**: a men's T-shirt and a women's fitted top, fitted to the person's silhouette at shoulder, chest, waist and hip level, draped with XPBD cloth physics, re-shaded from the live video. Fabrics, patterns or your own product photo.
- **Jewellery**: necklace with pendant, earrings and bracelets in gold or silver, with chain physics. Generated in code, no downloaded assets.
- **Privacy built in**: a notice and an explicit Start, no camera or processing before Start, End & delete at any time, automatic end after no person (30 s), no touch (180 s) or 15 minutes, one purge path with a deletion receipt, and no browser storage.
- **Local-only access**: loopback service with an exact Host check, a per-run token on the stream, and security headers.

Known limits: measurements are not shown and not validated; held objects (a bag, a helmet) do not hide the garment; earring placement is coarse (no face mesh by design, PRIV-05). Not yet tested with a real person moving in front of the camera.

## Status
| Phase | State |
|---|---|
| A: architecture, contracts, security and privacy baseline | Complete 2026-11-08 |
| B: technology spikes (perception, body, physics) | Complete 2026-11-12; ADR-0009 to ADR-0011 Accepted |
| C: clothing PoC, access control, privacy controls, contract tests | Built 2026-11-12, hardened 2026-11-30 to 2026-12-03 (ADR-0012, ADR-0013) |
| D: 3D garment fit + cloth (D-1), jewellery (D-2) | Built 2026-12-03/04; end-to-end tested with a fixture image, not yet with a person |
| E: verification | Partial: canary leak test, egress sampling, memory (service 576 MB, browser 571 MB private), CI. Packet capture script ready, to be run as admin |

Details and evidence: [task board](docs/agents/task-board.md).

| Area | Where |
|---|---|
| Architecture | [Overview](docs/architecture/overview.md), [ADRs 0001–0013](docs/architecture/decisions/), [threat model](docs/architecture/threat-model.md), [privacy requirements](docs/architecture/privacy/privacy-requirements.md), [PoC machine runbook](docs/architecture/poc-machine-runbook.md) |
| Contracts | Running service: [mirror-stream](contracts/mirror-stream.schema.json) 0.2.0 (ADR-0013). Design targets, not used by the running service: session-api 0.5.0, stream-envelope 0.4.0, perception-frame 0.2.0 |
| Licences | [Technology register](docs/architecture/technology-register.md) |
| Code | `backend/mirror_service` (camera, MediaPipe, WebSocket, token, session timers, purge) and `frontend/` (Three.js mirror view, garment fit and cloth, jewellery, session logic) |
| Tests | Backend pytest 54, frontend Vitest 63; CI on every push ([workflow](.github/workflows/ci.yml)) |

## Running
Windows, from the project root. Needs the project-local Python 3.12 in `.tools/` (see [spikes/README.md](spikes/README.md)), Node 24 and Google Chrome.

One-time setup (Git Bash):
```bash
export UV_PYTHON_INSTALL_DIR="$PWD/.tools/python" UV_CACHE_DIR="$PWD/.tools/uv-cache"
uv venv --python 3.12 backend/.venv
uv pip install --python backend/.venv/Scripts/python.exe -r backend/requirements.txt
cp spikes/b-1-perception/models/pose_landmarker_full.task backend/models/   # hash list: backend/model-sha256.txt
(cd frontend && npm install && npm run build)
```

Run the mirror (PowerShell):
```powershell
cd backend
.venv\Scripts\python.exe -m mirror_service.app
```
Open the printed `http://127.0.0.1:8765/#t=...` link in Chrome (it carries the per-run token, ADR-0012). Read the notice, press **Start**, stand back so your shoulders and hips are visible, pick a cut and fabric, switch jewellery on in the column on the right, and press **End & delete** when done. One viewer at a time; nothing is recorded.

Tests (PowerShell; Vitest fails when started from Git Bash):
```powershell
cd backend;  .venv\Scripts\python.exe -m pytest -q
cd ..\frontend;  npx tsc --noEmit;  npx vitest run;  npm run build
```

End-to-end without a webcam (test only: the public-domain fixture photo acts as the camera, headless Chrome):
```powershell
backend\.venv\Scripts\python.exe evidence\2026-12-03-d1-e2e\run_e2e_gpu.py
```

Egress packet capture (PRIV-34; PowerShell **as administrator**; headers only, raw capture deleted afterwards):
```powershell
powershell -ExecutionPolicy Bypass -File scripts\egress_pktmon.ps1
```

Development: `cd frontend && npm run dev` serves the app on http://127.0.0.1:5173 against the running service.

## Key constraints
- Customer images, frames, landmarks, masks, meshes, measurements and fit data **never leave the machine** and are **never stored** ([ADR-0008](docs/architecture/decisions/0008-no-storage-of-peoples-data.md)).
- The PoC runs on the dev laptop for internal demos only (team and consenting testers); the GPU may be used. Real mirror hardware is for a future public deployment.
- Single-camera measurements are **estimates** until validated.
- Licences for every library, model, weight and asset are recorded in the [technology register](docs/architecture/technology-register.md).

## Before any public demo
- Legal review (jurisdiction, biometric classification), DPIA, notice wording and controller, signage, staffing and children rules (task board PD-1, PD-2; G27–G31).
- MediaPipe sends anonymous usage metrics to Google; accepted (G36) because they contain no people's data, but its terms put user consent on the deployer (part of PD-1).
- Apply the [PoC machine runbook](docs/architecture/poc-machine-runbook.md).

## Documentation
- [CLAUDE.md](CLAUDE.md): rules for Claude Code sessions
- [docs/agents/](docs/agents/): orchestration, protocol, phases, task board
- [docs/architecture/](docs/architecture/): technology register, PoC targets, ADRs, runbook
- [contracts/](contracts/README.md): data contracts
- [evidence/](evidence/README.md): dated test and benchmark evidence
- [agents/](agents/README.md): agent roster and provenance lock

## Licence
Personal project, all rights reserved: no open-source licence is granted (human decision 2026-12-04). The code may be viewed on GitHub but not copied, modified or redistributed without permission. Third-party libraries keep their own licences (see the [technology register](docs/architecture/technology-register.md)). Agent definitions copied from [Agency Agents](https://github.com/msitarzewski/agency-agents) are MIT-licensed.
