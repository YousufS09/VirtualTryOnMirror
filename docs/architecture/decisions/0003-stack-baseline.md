# 0003 — Baseline development stack (frontend and backend)

- **Status**: Accepted (2026-11-08, human approval at the Phase A gate: "Approve all recommendations"; see [phase-a-gate.md](../phase-a-gate.md#decision-record-2026-11-08))
- **Amendment at acceptance (gate G37)**: the backend Python version is **3.12**, not 3.11 (NumPy 2.5.x and SciPy 1.18.x dropped 3.11 wheels; A-7 confirmed 3.12 Windows wheels for all key packages). Wherever this ADR says "Python 3.11", read 3.12.
- **Amendment 2026-11-08 (A-11, recording gate item G37 and the human's GPU and PoC-machine decisions; the text below is kept as history)**:
  1. **G37 is decided: Python 3.12.** The options table, the A-7 update and the Decision below still mention 3.11 as history; nothing in this ADR selects 3.11 any more. The dev machine still has only 3.11.4; installing 3.12 (in a project venv) is part of the approved Phase B installs.
  2. **Pinning**: on 3.12, pin the current releases that ship cp312 `win_amd64` wheels (on 2026-11-08: NumPy 2.5.4 and SciPy 1.18.1, per the [A-7 evidence](../../../evidence/2026-11-08-licence-verification/README.md)), not the 3.11 fallbacks NumPy 2.4.x / SciPy 1.17.x. Exact versions and hashes go into the lock file and the [technology register](../technology-register.md) at install time.
  3. **CPU-first is no longer a constraint**: the GPU may be used freely and CPU-only execution is optional. GPU builds of inference libraries (for example a CUDA or DirectML build of ONNX Runtime) are adopted through their Phase B ADRs with their own register rows.
  4. The "interim machine" is the **PoC machine** (the dev laptop; internal demos only).
  5. **G39 telemetry controls** apply to this stack: never install an OpenTelemetry SDK or exporter next to FastAPI's `opentelemetry-api`; a project `.npmrc` with `ignore-scripts=true` and `update-notifier=false` is a C-1 requirement ([PRIV-03](../privacy/privacy-requirements.md#priv-03--telemetry-and-crash-upload-off), [SEC-38](../threat-model.md#71-poc-must)).
- **Date**: 2026-11-08
- **Owner**: Software Architect (task A-1)
- **Approval**: Human approval at the Phase A exit gate. **This is a proposal only. Nothing has been installed.** Installing any of it is a separate approved task (Phase C, C-1). Every licence below is **preliminary (from prior knowledge, Unverified)** and recorded as such in the [technology register](../technology-register.md). Each must be verified against the upstream LICENSE before adoption.
- **Update 2026-11-08 (A-7 licence verification)**: the stack's licences have now been checked against upstream; the [technology register](../technology-register.md) is authoritative and supersedes the licence notes below. Corrections: pip-tools is **BSD-3-Clause** (not MIT); FastAPI now depends on `opentelemetry-api` (API only, no exporter). **Python 3.11 caveat:** NumPy 2.5.x and SciPy 1.18.x no longer ship Python 3.11 wheels. The newest with cp311 Windows wheels are NumPy 2.4.6 and SciPy 1.17.1. Staying on 3.11 vs moving to 3.12 is gate item [G37](../phase-a-gate.md) (recommendation: 3.12). Runtime telemetry controls are gate item G39. Evidence: [licence verification](../../../evidence/2026-11-08-licence-verification/README.md).

## Context
[ADR-0001](0001-runtime-placement.md) puts capture, fitting, physics and rendering in the browser, and perception, reconstruction, measurement and the offline tools in Python. [ADR-0002](0002-local-transport.md) needs an HTTP + WebSocket server with binary messages on loopback. Already present on the interim machine ([dev-machine evidence](../../../evidence/2026-11-08-dev-machine/README.md)): **Python 3.11.4, Node 24.14.1, npm 11.11.0, git 2.49.0**. Constraints: CPU-first, 8 GB RAM, permissive licences preferred (possible commercial future), contracts in `contracts/` are the source of truth, and agents must discover commands from config files.

## Options considered
### Frontend
| Concern | Option | Pros | Cons | Licence (prelim.) |
|---|---|---|---|---|
| Language | **TypeScript** | Types for contracts (generated from JSON Schema or hand-mirrored); catches unit and axis mix-ups early | Build step | Apache-2.0 |
| | Plain JS + JSDoc | No build | Weaker contract typing | n/a |
| UI framework | **None at first** (vanilla TS modules + DOM) | Lowest overhead; the mirror UI is small; nothing competes with the render loop | More hand-written UI later | n/a |
| | React / Vue / Svelte | Productive UI | Re-render overhead near the render loop; one more dependency. Can be added later for the operator UI | MIT |
| Bundler / dev server | **Vite** | Fast; native TS, workers, WASM; simple static build that the service serves | Dev server is a separate process during development only | MIT |
| | esbuild alone / webpack | esbuild: tiny; webpack: mature | esbuild: no dev-server ergonomics for workers; webpack: heavy config | MIT |
| Unit tests | **Vitest** | Shares the Vite config; fast; jsdom/happy-dom optional | Not a real browser | MIT |
| Browser / E2E tests | **Playwright** (Chromium) | Real WebGL/WASM/camera (fake media stream from a fixture video); traces | Downloads browser binaries (approval needed at install) | Apache-2.0 |
| Contract validation (tests) | **Ajv** (draft 2020-12) | Validates the same JSON Schemas | Not on the hot path | MIT |
| Rendering | Three.js (already a Candidate) | Given | | MIT |
| Package manager | **npm** with committed `package-lock.json`, `npm ci` | Already installed; no extra tool | Slower than pnpm | Artistic-2.0 (npm CLI) |
| Runtime for tooling | **Node 24 LTS** (installed 24.14.1) | Present | | MIT (Node.js) |
| Kiosk browser | **Chromium-family (Edge or Chrome), choice open** | `requestVideoFrameCallback`, WebCodecs `VideoFrame`, WASM SIMD; Edge preinstalled on Windows 11 | Proprietary builds send telemetry by default, an egress risk for A-3 | Edge/Chrome proprietary EULA; Chromium BSD-3-Clause |

### Backend
| Concern | Option | Pros | Cons | Licence (prelim.) |
|---|---|---|---|---|
| Python version | **3.11** (installed 3.11.4) | Present; expected to be inside the supported range of MediaPipe, Open3D and ONNX Runtime wheels (**assumption**: verify per package before C-1) | Not the newest | PSF-2.0 |
| | 3.12 / 3.13 | Newer | Wheel availability for Open3D/MediaPipe uncertain | PSF-2.0 |
| Web framework | **FastAPI on Starlette, served by Uvicorn** | Async HTTP + WebSocket in one process; request validation; widely known by agents; TestClient for HTTP and WS tests | Pydantic models can drift from `contracts/`. Mitigation: contracts stay the source of truth, and a test diffs the app's generated OpenAPI against `contracts/session-api.openapi.yaml` | FastAPI MIT; Starlette BSD-3-Clause; Uvicorn BSD-3-Clause; Pydantic MIT |
| | Starlette alone | Smaller; no Pydantic | Hand-written validation | BSD-3-Clause |
| | aiohttp | Mature WS | Less ASGI ecosystem; different test style | Apache-2.0 |
| WebSocket implementation | **`websockets`** (Uvicorn backend) | Binary frames, permessage-deflate can be disabled (it must be: compression adds latency on loopback) | | BSD-3-Clause |
| Numerics | NumPy | Required by every CV/geometry library | | BSD-3-Clause |
| Dependency manager | **uv**, with committed `uv.lock` and the Python version pinned in `pyproject.toml` | Fast, reproducible lock with hashes; one `pyproject.toml` | Is itself an install (approval needed) | MIT OR Apache-2.0 |
| | pip + venv + pip-tools (`requirements.txt` with hashes) | Nothing new beyond pip-tools | Slower, two files | MIT (pip), BSD-3-Clause (pip-tools; corrected by A-7) |
| | Poetry | Mature | Heavier; slower resolver | MIT |
| Test runner | **pytest** (+ `pytest-asyncio` only if needed; FastAPI TestClient via `httpx`) | Standard; fixtures; JSON evidence output via plugins or our own harness | | MIT; Apache-2.0; httpx BSD-3-Clause |
| Contract validation (tests + debug mode) | **jsonschema + referencing** | Same validator as the Phase A evidence | Too slow to run on every hot-loop message; used in tests and an opt-in strict mode | MIT |
| Lint / format | **Ruff** (Python); ESLint + Prettier (TS), optional | Fast; one tool for Python | | MIT |

## Decision
Proposed baseline:
- **Frontend** (`frontend/`): TypeScript, Vite, Vitest, Playwright (Chromium), Ajv for contract tests, Three.js, npm + `package-lock.json`, Node 24 LTS, no UI framework initially.
- **Backend** (`backend/`): Python 3.11, FastAPI + Starlette + Uvicorn (`websockets` backend, per-message compression **off**), NumPy, pytest (+ httpx TestClient), jsonschema + referencing for contract tests, Ruff, managed with **uv** and a committed lock file. Fallback if uv is not approved: pip-tools with hashed requirements.
- **Kiosk browser**: a Chromium-family browser; the specific product is decided with A-3 (telemetry/egress policy) and A-6 (mirror OS). Edge is the zero-install option on the dev machine.
- **Repository commands** (to be created in C-1 and recorded in `README.md`/`CLAUDE.md`): `npm ci`, `npm run dev`, `npm test`, `npx playwright test`; `uv sync`, `uv run pytest`, `uv run mirror-service`.
- Perception, geometry and physics libraries (MediaPipe, ONNX Runtime, Open3D, Rapier, …) are **not** part of this baseline. They are adopted through their Phase B ADRs.

## Consequences
- **Easier**: both sides validate against the same schemas. Headless tests are possible on both sides, except WebGL/camera paths (Playwright). Static build plus one Python process means only two runtime processes in the store.
- **Harder**: two toolchains; FastAPI/Pydantic models must be kept aligned with `contracts/` (drift test); Playwright browser binaries need a download approval.
- **Reversibility**: the framework choice is confined to the service's HTTP/WS adapter layer. Stage code (perception, reconstruction, measurement) must not import FastAPI/Starlette, so swapping the framework is cheap. Same rule on the frontend: stage modules don't depend on the UI shell.
- **Register**: each proposed component is added to the technology register as **Candidate**, licence "(preliminary)", check "Unverified".
- **Follow-ups**: A-7 (verify these licences and the Python 3.11 wheel support of the Phase B candidates); C-1 (approved install and scaffold).

## Evidence
None. This is a proposal. Toolchain versions come from [evidence/2026-11-08-dev-machine](../../../evidence/2026-11-08-dev-machine/README.md).
