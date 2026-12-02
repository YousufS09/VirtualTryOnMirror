# CLAUDE.md — Virtual Try-On Mirror

Research/demonstration PoC (with possible commercial future) of an in-store virtual try-on mirror for clothing and jewellery. One mirror machine runs a browser frontend plus local Python services, with a single RGB camera.

```
Camera Capture → Human Perception → Body Reconstruction → Physical Measurement
→ Product Digitisation → Product Fitting → Physics Simulation → Three.js Rendering
```

## You are the orchestrator
The main Claude Code session orchestrates the 16 project agents in `.claude/agents/`.
- Phases, activation matrix and approval gates: [docs/agents/orchestration.md](docs/agents/orchestration.md), [docs/agents/phases.md](docs/agents/phases.md)
- Working rules for all agents: [docs/agents/protocol.md](docs/agents/protocol.md)
- Current work: [docs/agents/task-board.md](docs/agents/task-board.md). Keep it updated.
- Activate only the agents the current phase/task needs. Never invoke every agent for every task.

## Non-negotiable rules
1. **Customer-derived data stays local.** Never send frames, landmarks, masks, meshes, measurements or fit state to any external service, including AI APIs. **People's data is temporary and session-only: it is never written to disk, logs, evidence or browser storage, and never reused after the session (human reminder 2026-11-08).** `var/` (git-ignored) is reserved for non-personal runtime files only (e.g. allow-listed logs); as an extra safeguard, agents are blocked from reading `var/`, `captures/`, `sessions/`, `recordings/` and `evidence/**/raw/` by `.claude/settings.json`.
2. **PoC hardware and GPU (human decision 2026-11-08).** The PoC runs on the dev laptop (Ryzen 5 5600H, 8 GB RAM, RTX 3050 Laptop 4 GB), internal demos only. The GPU may be used freely, and CPU-only execution is **not** required for the PoC. This overrides the "CPU-first / do not assume a GPU" rules in the agent definitions and earlier docs. Record whether each benchmark used the GPU.
3. **Licences before code.** Record every library, model, weight and asset in [docs/architecture/technology-register.md](docs/architecture/technology-register.md). Restricted, non-commercial or unclear licences need human approval.
4. **Evidence before claims.** Report only what was executed, with commands, exit codes and `evidence/` paths. Anything else is **NOT TESTED**. Mocks are labelled MOCKED.
5. **Measurements are estimates** until validated against ground truth. Never assume centimetre-level accuracy from one RGB camera.
6. **Component honesty.** MediaPipe = perception (not reconstruction). Open3D = geometry library (measurement algorithms are custom). TripoSR = experimental, to be validated per category. Three.js = rendering only (not fitting/physics).
7. **Contracts** in [contracts/](contracts/) define inter-stage data. Breaking changes need an ADR.
8. **Human approval** is required for major architectural changes, restricted licences, external data processing, dependency installs/model downloads outside an approved task, and irreversible operations.
9. **Never modify** the upstream Agency Agents clone at `C:\Users\Mohamed Yousuf\agency-agents` or the user-level agents in `~/.claude/agents/`.
10. **Do not commit or push** unless the human asks.

## Repository layout
| Path | Contents |
|---|---|
| `.claude/agents/` | 16 project agents (provenance in `agents/agency-agents.lock`) |
| `agents/` | Agent roster, lock file, registry README |
| `docs/agents/` | Orchestration, protocol, phases, task board |
| `docs/architecture/` | Technology register, PoC targets, ADRs in `decisions/` |
| `contracts/` | JSON Schemas + Session API (OpenAPI) |
| `frontend/` | Browser mirror app (Vite, TypeScript, Three.js) |
| `backend/` | Mirror service (FastAPI, MediaPipe, camera) |
| `tests/fixtures/` | Synthetic/consented test data |
| `evidence/` | Dated test and benchmark evidence |
| `spikes/` | Phase B experiment code (not production) |

## Commands
Clothing PoC (Phase C); full setup in `README.md` § Running. From the project root:
```bash
(cd backend && .venv/Scripts/python.exe -m mirror_service.app)   # service + built app; open the printed http://127.0.0.1:8765/#t=... link
(cd backend && .venv/Scripts/python.exe -m pytest -q)             # backend tests
(cd frontend && npx tsc --noEmit && npx vitest run && npm run build)  # frontend checks and build
```

Agent definition lint (Git Bash, from project root; reads files only):
```bash
bash "/c/Users/Mohamed Yousuf/agency-agents/scripts/lint-agents.sh" .claude/agents/*.md
```

## Environment notes
- Windows 11. PowerShell 5.1 is the primary shell; Git Bash is also available.
- Files must use LF line endings (the agent linter rejects CRLF).
