# Virtual Try-On Mirror (PoC)

An in-store mirror/display with an RGB camera that lets customers virtually try on clothing and jewellery. All customer-derived processing happens locally on the mirror machine.

```
Camera Capture → Human Perception → Body Reconstruction → Physical Measurement
→ Product Digitisation → Product Fitting → Physics Simulation → Three.js Rendering
```

## Status
**Phase A** (architecture) complete 2026-11-08. **Phase B** (lean technology experiments) complete 2026-11-12: ADR-0009 to ADR-0011 Accepted. **Phase C** (clothing PoC) built 2026-11-12: live mirror with a men's T-shirt and a women's fitted top, re-shaded from the live video. It is 2D (image-space) only; see [evidence](evidence/2026-11-12-phase-c-clothing/README.md).

| Area | Status |
|---|---|
| Agent collection (16) | Created; lint passes (0 errors, 0 warnings) |
| Architecture | [Overview](docs/architecture/overview.md), ADRs 0001–0006 (Proposed), [threat model](docs/architecture/threat-model.md), [privacy requirements](docs/architecture/privacy/privacy-requirements.md), [backend review](docs/architecture/reviews/a-8-backend-review.md) |
| Contracts | session-api 0.3.0, product-asset 0.3.0, stream-envelope 0.2.0, others 0.1–0.2 (Proposed); further breaking changes pending gate G34 |
| Licences | [Technology register](docs/architecture/technology-register.md): 46 verified, 3 unverified, 7 Restricted |
| Frontend / backend | Clothing PoC: `backend/mirror_service` (camera, MediaPipe, WebSocket) and `frontend/` (Three.js mirror view) |
| Tests | Backend pytest 10, frontend Vitest 14 ([evidence](evidence/2026-11-12-phase-c-clothing/README.md)) |

## Key constraints
- Customer images, frames, landmarks, masks, meshes, measurements and fit data **never leave the machine**.
- CPU-compatible execution required; GPU optional.
- Single-camera measurements are **estimates** until validated.
- Licences for every library, model, weight and asset are recorded in the [technology register](docs/architecture/technology-register.md).

## Documentation
- [CLAUDE.md](CLAUDE.md): rules for Claude Code sessions
- [docs/agents/](docs/agents/): orchestration, protocol, phases, task board
- [docs/architecture/](docs/architecture/): technology register, PoC targets, ADRs
- [contracts/](contracts/README.md): data contracts and Session API
- [agents/](agents/README.md): agent roster and provenance lock

## Running
Clothing PoC (Phase C). Windows, Git Bash, from the project root. Needs the project-local Python 3.12 in `.tools/` (see [spikes/README.md](spikes/README.md)) and Node 24.

```bash
# one-time setup
export UV_PYTHON_INSTALL_DIR="$PWD/.tools/python" UV_CACHE_DIR="$PWD/.tools/uv-cache"
uv venv --python 3.12 backend/.venv
uv pip install --python backend/.venv/Scripts/python.exe -r backend/requirements.txt
cp spikes/b-1-perception/models/pose_landmarker_full.task backend/models/   # hash list: backend/model-sha256.txt
(cd frontend && npm install && npm run build)

# run: starts the camera service and serves the built app on http://127.0.0.1:8765
(cd backend && .venv/Scripts/python.exe -m mirror_service.app)

# tests
(cd backend && .venv/Scripts/python.exe -m pytest -q)
(cd frontend && npx tsc --noEmit && npx vitest run)
```

Development: `cd frontend && npm run dev` serves the app on http://127.0.0.1:5173 against the running service. One viewer at a time; the camera opens only while a viewer is connected. Nothing is recorded.

## Open issues
- The dev laptop is the PoC machine (human decision 2026-11-08, task A-6); PoC demos are internal only (team and consenting testers), and the GPU may be used. See [evidence/2026-11-08-dev-machine](evidence/2026-11-08-dev-machine/README.md). Real mirror hardware is only for a future public deployment.
- People's data is never stored anywhere, not even for consenting testers ([ADR-0008](docs/architecture/decisions/0008-no-storage-of-peoples-data.md)).
- PoC targets are provisional hypotheses, not guarantees.
- MediaPipe (main perception candidate) sends anonymous usage metrics to Google; the human accepted this (G36) because the metrics contain no people's data, but its terms put user consent on the deployer (legal review PD-1 and the internal-tester notice).
- Legal review (jurisdiction, biometric classification, DPIA) is required before any public demo (G27–G31).

## Licence
Project licence: TBD. Agent definitions copied from [Agency Agents](https://github.com/msitarzewski/agency-agents) are MIT-licensed.
