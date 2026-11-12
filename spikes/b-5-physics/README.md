# B-5 spike: physics engine evaluation (cloth + chain)

Throw-away Phase B experiment code (see [../README.md](../README.md)). It compares physics approaches for garment-like cloth and a necklace chain on a moving synthetic body proxy, in the browser, on the PoC laptop. Result and recommendation: [ADR-0011](../../docs/architecture/decisions/0011-physics-approach-cloth-and-chain.md); evidence: [evidence/2026-11-09-b5-physics](../../evidence/2026-11-09-b5-physics/README.md).

**Synthetic data only.** The body is a hand-made capsule proxy and the motion is scripted (ADR-0008). Nothing reads a camera.

## What is evaluated

| Engine id | Approach | Package |
|---|---|---|
| `xpbd` | Custom XPBD particle solver (TypeScript): distance constraints, long-range tethers, capsule collisions with friction, substeps | project code ([src/engines/xpbd.ts](src/engines/xpbd.ts)) |
| `cannon` | cannon-es: sphere particle bodies + `DistanceConstraint`, kinematic compound body proxy | `cannon-es` 0.20.0 |
| `rapier-joints` | Rapier: dynamic ball bodies + rope joints, kinematic capsule proxy (SIMD WASM build) | `@dimforge/rapier3d-simd-compat` 0.21.0 |
| `rapier-soft` | Rapier 0.21 native soft body (edges, bend edges, surface/wire collision, kinematic pin targets) (SIMD WASM build) | `@dimforge/rapier3d-simd-compat` 0.21.0 |
| `rapier-joints-nosimd`, `rapier-soft-nosimd` | Same, plain WASM build | `@dimforge/rapier3d-compat` 0.21.0 |

Ammo.js was not evaluated (optional in the brief; it needs vendoring a build from GitHub).

Scenes ([src/scene.ts](src/scene.ts)):
- **Cloth**: a tube (the body of a sleeveless T-shirt) pinned on a ring above the shoulders, tapering onto a two-capsule torso. Sizes S = 24 x 12 = 288, M = 48 x 24 = 1152, L = 64 x 32 = 2048 particles; structural, shear and bending edges.
- **Chain**: a 0.50 m necklace, 40 or 80 links, both ends pinned 3 cm apart at the back of the neck, with a 4 g pendant in the middle (6 g chain).
- **Motion** (13 s at 60 Hz = 780 frames): settle 3 s, walking sway 4 s, fast turns (up to about 385 deg/s), fast side step (0.4 m in 0.25 s), noisy hold (4 mm / 1 deg Gaussian tracking noise per frame), final rest.

Metrics per run ([src/metrics.ts](src/metrics.ts)): step + read-back time per frame (p50/p95/p99/max; first 30 frames excluded), particle-centre penetration into the proxy (mm), deep penetrations (> 10 mm), particles trapped inside at the end, structural-edge stretch (worst edge and mean), pin error, jitter (RMS displacement per frame at rest and under noisy input), explosions (NaN, speed > 20 m/s, > 2 m away), memory delta, init time.

## Commands
Run from this folder (`spikes/b-5-physics`). Node 24.14.1, npm 11.11.0. `.npmrc` sets `ignore-scripts=true` and `update-notifier=false`.

```bash
npm ci                      # install exact versions from package-lock.json (no install scripts, no browser download)
npm run typecheck           # tsc --noEmit
npm test                    # Vitest unit + smoke tests (Node)
npm run build               # Vite production build into dist/
npm run sizes -- <out.json> # bundle and WASM sizes (needs dist/)
npm run dev                 # interactive viewer: http://127.0.0.1:5173/?engine=xpbd&scene=cloth&size=M
```

Benchmark (headless, installed Microsoft Edge via Playwright `channel: "msedge"`; set `B5_CHANNEL=chrome` for Chrome). It builds nothing itself: run `npm run build` first. Playwright starts `vite preview` on port 4175 with cross-origin isolation headers. **Take the repository bench lock for every timed run** ([../README.md](../README.md#benchmark-lock-timed-runs-only)):

```bash
# Git Bash, from the repository root
until mkdir .bench-lock 2>/dev/null; do sleep 15; done
echo "B-5 $(date -Iseconds)" > .bench-lock/owner
(cd spikes/b-5-physics && B5_OUT=../../evidence/2026-11-09-b5-physics B5_REPS=3 npx playwright test bench/bench.spec.ts)
rm -rf .bench-lock
```

Options: `B5_REPS` (default 3), `B5_ONLY` (substring filter on `engine/scene/size`), `B5_BUDGET_MS` (abort a run whose summed step time exceeds this; default 90000). Output: `runs/*.json` (one per run, with per-frame times) and `summary.json`.

Screenshots of the synthetic scenes (not timed): `B5_OUT=<dir> npx playwright test bench/shots.spec.ts`.

Do **not** run `npx playwright install`: the installed Edge/Chrome is used.

## Layout
- `src/math.ts`, `src/colliders.ts`: vectors, quaternions, capsule SDF
- `src/scene.ts`: body proxy, scripted motion, cloth/chain builders
- `src/engines/`: one adapter per approach behind the `Sim` interface ([types.ts](src/engines/types.ts)); engines are dynamically imported, so each is its own build chunk
- `src/runner.ts`, `src/metrics.ts`: scripted run, timing, quality metrics
- `src/bench-main.ts` (`bench.html`), `src/viewer.ts` (`index.html`, Three.js rendering only)
- `tests/`: Vitest; `bench/`: Playwright benchmark and screenshots; `scripts/bundle-sizes.mjs`
