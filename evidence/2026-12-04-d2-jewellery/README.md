# Evidence: D-2 jewellery (2026-12-04)

Human decision 2026-12-04: all three pieces (necklace with pendant, earrings, bracelet), realism "metal look + chain physics".

## What was built (frontend only, no new dependencies, no downloaded assets)
- `frontend/src/jewellery.ts` (geometry and motion, MediaPipe world metres):
  - **Necklace**: a U-shaped loop at neck width (neck ratio of the worn garment × shoulder half-width × 1.25). Back and sides follow the neck; the front arc and a heavier pendant hang on an XPBD chain (8 substeps, 4 iterations, damping 2/s) with collision against a neck cylinder and the chest/garment front (pushes only outward from the neck or forward off the chest, never sideways). Only the camera-facing run is drawn.
  - **Earrings**: 3-link drops hanging 22 mm below the pose ear points (landmarks 7/8), with chain physics; hidden when the ear's visibility is below 0.5. Coarse placement: no face mesh (PRIV-05).
  - **Bracelet**: a rigid bangle 25 mm up the forearm from the wrist, perpendicular to the forearm, radius 0.28 × shoulder half-width (wider than the arm's depth-only proxy so the arm does not hide it); front half drawn.
- `frontend/src/jewelleryView.ts` (Three.js): physically based metal (gold or silver, metalness 1, roughness 0.28) lit by a generated studio environment (`RoomEnvironment`, part of three, MIT, already in the register). Chains and the bangle are tubes rebuilt each frame; the pendant is a drop-shaped octahedron; earrings end in a bead. Drawn after the garment, so the arm proxies still hide jewellery behind an arm.
- UI: Necklace, Earrings, Bracelet toggles and a Gold/Silver toggle in a column on the right (moved out of the top bar, which otherwise covered the head). Session-only state, reset on every session end and hidden on person-lost (PRIV-20).
- `END_REPLY_TIMEOUT_MS` raised from 2 s to 3 s (failure fallback only). Server End → receipt measured 0.18–0.31 s with the real model and the fixture camera (R10 ≤ 1 s); one headless run under heavy load had passed 2 s.

## Results
- `cd frontend && npx vitest run` (PowerShell) → 63 passed, exit 0 ([frontend-vitest.log](frontend-vitest.log)). New `tests/jewellery.test.ts` (11 tests): necklace drop and forward placement, neck width (not shoulder width), chain stays connected and in front of the body, collision, front-only drawing; earring anchor, hiding and hang; bangle position, perpendicularity, front half, hiding. `privacy.test.ts` now also scans `jewellery.ts` and `jewelleryView.ts`.
- `npx tsc --noEmit`, `npm run build`: exit 0.
- End-to-end (headless Chrome, GPU WebGL, test-only fixture camera, `evidence/2026-12-03-d1-e2e/run_e2e_gpu.py`): all three pieces on, 20–23 fps, End & delete → "deleted" in 0.62 s. Screenshots: [gold](02d-jewellery-gold.png), [silver](02e-jewellery-silver.png); report [e2e-report.json](e2e-report.json).

## Observed in the screenshots
Necklace sits at neck width with the pendant on the upper chest, over the shirt; bangles at both wrists; earrings are small drops at the ear points; silver switch works. The fixture is a still photo, so chain motion is not exercised in the browser (unit tests cover it).

## NOT TESTED
A real person moving (swing, turning the head, raising arms), earring accuracy on a real ear, frame rate in headed Chrome.
