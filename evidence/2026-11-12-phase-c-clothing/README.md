# Phase C: clothing PoC (2026-11-12)

Built by the orchestrator directly, on the human's instruction (lean Phase C, no subagents). Scope approved 2026-11-12: live mirror; men's straight-cut T-shirt and women's fitted top chosen by an on-screen button (never inferred from the person); several fabrics; arms in front; nothing recorded.

## Environment
Dev laptop: Ryzen 5 5600H, 8 GB RAM, RTX 3050 Laptop 4 GB (not used by the service; MediaPipe Python runs on the CPU), AMD iGPU. Windows 11 Home. Python 3.12.13 (project-local), Node 24.14.1, Edge 157. Versions: `backend/requirements.txt`, `frontend/package.json`.

## Inputs (provenance)
- Unit tests: synthetic poses in code; one NASA public-domain portrait (`tests/fixtures/nasa_chari_full_length.jpg`, see the technology register row "NASA official portraits").
- Live checks: the human on the live webcam, **processed in memory only**. Only aggregate numbers were saved (ADR-0008). No screenshots, video or landmarks of a person were stored.

## Commands and results
| Check | Command | Exit | Result | Log |
|---|---|---|---|---|
| Backend tests | `cd backend && .venv/Scripts/python.exe -m pytest -q` | 0 | 10 passed (protocol, health, foreign-origin rejection x4, loopback-only origins, pose found on fixture, no pose on blank) | `backend-pytest.log` |
| Frontend types (C3) | `npx tsc --noEmit` | 0 | clean | `frontend-tsc.log` |
| Frontend tests (C3) | `npx vitest run` | 0 | 14 passed (placement, cut widths, scaling, visibility gating, sleeves, cloth settle and lag, occluders, protocol, One Euro filter) | `frontend-vitest.log` |
| Frontend build (C3) | `npx vite build` | 0 | built | `frontend-build.log` |
| Live stream, 15 s | inline Python WebSocket client (`e2e-stream.log`) | 0 | 281 frames, **18.7 fps**, perception p50 32.9 ms / **p95 39.1 ms**, 64 kB per message, pose in 281/281 frames, 960x540; foreign origin rejected | `e2e-stream.log` |
| C4 types / tests / build | same three commands | 0 / 0 / 0 | clean / 14 passed / built | `frontend-*-c4.log` |
| C4 page smoke (headless Edge, console only) | scratchpad Playwright script | 0 | 29 fps, perception 30–32 ms, shader compiles (forced at load), no errors except one 404 (a missing static file, likely the favicon) | not stored (console text only, quoted here) |

Note: the first live-stream attempt failed because `websockets` was not installed (uvicorn needs it for WebSocket routes). It was added to `backend/requirements.txt` (15.0.1).

## Human review
- C3 (drawn garment, flat colour): **not realistic** ("like a drawn shirt was put on the person").
- C4 (re-shading from the live video, person-mask trimming, fabrics, product photo): "It is tracking live, but ... it is only 2D. But it is good, proceed."

## Status per feature
| Feature | Status |
|---|---|
| Camera capture, mirroring, MediaPipe pose + mask, loopback WebSocket | IMPLEMENTED — VERIFIED (tests + live stream) |
| Men's T-shirt / women's fitted top placement and sleeves | IMPLEMENTED — VERIFIED on synthetic poses; live look reviewed by the human |
| Cloth swing (2D position-based, lower garment) | IMPLEMENTED — VERIFIED in unit tests; live look reviewed |
| Arms in front (capsules x person mask) | IMPLEMENTED — VERIFIED in unit tests; live look reviewed |
| Re-shading, mask trimming, fabrics, product-photo upload | IMPLEMENTED — UNTESTED by automated tests (shader); reviewed live by the human |
| Size estimate, jewellery, dresses | NOT IMPLEMENTED (out of scope) |

## Known limits
- **2D only**: the garment is a flat panel warped in image space. It does not turn with the body or show depth. True 3D needs a 3D body (Anny, ADR-0010) and 3D garment models (option B), or AI photo try-on (option C).
- A logo or print on the person's own top shows through as shading; the garment cannot extend beyond the person's outline.
- Arm occluders near the torso can reveal a band of the person's own top.
- The service pipeline is sequential (about 19 fps); MediaPipe usage metrics may be sent to Google when online (G36).
