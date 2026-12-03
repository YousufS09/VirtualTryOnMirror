# Evidence: D-1 3D garment fitted to the body + XPBD cloth (2026-12-03)

Human decision 2026-12-03: Phase D starts with 3D garments at the "fitted to the estimated body + XPBD cloth physics" realism level.

## What changed (frontend only)
- **Silhouette fit** (`frontend/src/garment.ts`: `measureFit`, `SilhouetteFit`; wired in `main.ts`): at four torso levels (v = 0.1, 0.4, 0.7, 1.0) the person's width is read from the segmentation mask the service already streams (160×90) and compared with the garment's projected width. Width factor = body width × ease (men 1.08, women 1.03) / garment width, clamped to 0.85–1.35, smoothed per frame (α 0.08). Levels where the mask run reaches 1.6× the expected half width (an arm merged with the torso, or the frame edge) are skipped. Depth follows width through the spec's depth ratio (single view: depth is not measured). Session-only; cleared with the page state (PRIV-20) and on a cut change.
- **XPBD cloth** (`Cloth`, ADR-0011, ported from the B-5 spike solver): 8 substeps; compliance-based stretch (3e-5), shear (1e-2) and bend (1) constraints with rest lengths from the fitted target; soft attachment to the target; tethers to the last pinned row (slack 1.02); gravity along the body's down axis; damping 3/s; speed clamp 10 m/s; collision with an inset elliptical torso. Upper rows and sleeves are kinematic and interpolated across substeps. Typed arrays, collision surface precomputed once per frame.
- Parameters differ from the B-5 defaults (shear 1e-4, bend 0.1, stretch 0, damping 1): a diagnostic run showed the stiff defaults move the hem rigidly with the body (it overshot the target on a sideways jump). Softer shear/bend and slight stretch compliance give a ~2 cm hem lag on an 8 cm jump at 30 fps, peak stretch under extreme alternating moves about the same as fully stiff fabric (~24 %), and a 4 mm settle error. The diagnostic script was not kept.

## Results (PowerShell, from `frontend/`; laptop on mains power, Win32_Battery status 2)
- `npx vitest run` → 51 passed, exit 0 ([frontend-vitest.log](frontend-vitest.log)). New: `tests/fit.test.ts` (8 tests: mask run width, proportional factor, arm-merged skip, clamping, smoothing, reset), `tests/cloth-timing.test.ts`. Existing cloth tests (settle < 2 cm on a still body; hem lags a sideways move, then catches up) pass with the new solver.
- Cloth step timing (Node/V8, CPU, 672 torso particles + kinematic sleeves, 600 steps): **p50 1.68 ms, p95 2.95 ms**; budget for fitting + physics is 8 ms p95 (overview § 4). Before the typed-array rewrite: p50 4.46 ms, p95 9.63 ms.
- `npx tsc --noEmit` exit 0; `npm run build` exit 0.

## NOT TESTED
- In a browser with a real camera and a person: visual fit quality, arm handling, folds, frame rate.
- Fit accuracy: the factors are a visual fit only; they are not body measurements and are not shown or stored.
- Anny 3D body fit (ADR-0010) is not integrated: it needs camera calibration, a height input and ~2.5 s per fit. Possible later upgrade for depth and shape.
