# B-5: physics engine evaluation (cloth + chain), evidence

- **Task**: B-5, Phase B. Owner: Garment & Jewellery Fitting and Physics Engineer.
- **Dates**: code and run 1 on 2026-11-09; final run 3 and checks on 2026-11-12.
- **Spike**: [spikes/b-5-physics](../../spikes/b-5-physics/README.md). **Decision draft**: [ADR-0011](../../docs/architecture/decisions/0011-physics-approach-cloth-and-chain.md).
- **Provenance**: all inputs are **synthetic**. The body is a hand-made capsule proxy, the motion is a script, and the tracking noise is seeded pseudo-random noise. No camera was opened. There is no data of any person (ADR-0008). The screenshots show the synthetic proxy only.

## Requirements tested (quoted from the B-5 brief)
1. "A runnable spike in `spikes/b-5-physics/` (TypeScript + Vite) with a README giving exact install/run/test commands."
2. "Scenes: (a) a garment-like cloth ... at two or three particle counts ... colliding with a moving capsule/mesh body proxy driven by a scripted synthetic motion; (b) a necklace chain (for example 30 to 80 links) on a neck/shoulder proxy, including fast turns."
3. "Evaluate at least Rapier, cannon-es and a custom XPBD solver ... step time per frame (p50/p95) at each size, stability (explosions, tunnelling, jitter), collision quality, WASM/bundle size, memory."
4. "Automated, headless measurement through Playwright in the installed browser, with results written to JSON. Record GPU use (WebGL/WebGPU) and the browser version."
5. "Vitest unit tests for whatever solver code you write ..., executed."
6. ADR-0011 draft. 7. Register rows with exact versions.

Related target ([poc-targets.md](../../docs/architecture/poc-targets.md)): "Fitting + physics frame cost (CPU or GPU, record which) ≤ 8 ms p95" (PROVISIONAL), and "Garment–body penetration ≤ 5 mm max on fixture bodies" (PROVISIONAL).

## Environment
- PoC laptop: Ryzen 5 5600H (6C/12T), 8 GB RAM, AMD Radeon iGPU + RTX 3050 Laptop 4 GB. Windows 11 Home 10.0.26300, mains power (battery 100 %, status 1), power plan "Balanced".
- Browser: **Microsoft Edge 157.0.4341.42**, headless, driven by Playwright 1.65.0 with `channel: "msedge"` (no browser download). Page cross-origin isolated (COOP/COEP), so `performance.now()` resolution is about 5 µs. Launch flags: `--js-flags=--expose-gc --enable-blink-features=ForceEagerMeasureMemory --enable-unsafe-webgpu`.
- **GPU use**: **none for physics.** Every engine evaluated runs on the CPU, single-threaded (JavaScript or WASM). WebGL2 was only used for the screenshots; headless Edge picked **ANGLE D3D11 on the AMD Radeon iGPU**, not the RTX 3050. WebGPU adapter reported: vendor `amd`, architecture `gcn-5` (not used).
- Node 24.14.1, npm 11.11.0, Vite 8.3.6, Vitest 5.1.0, TypeScript 5.9.3, three 0.187.0, cannon-es 0.20.0, @dimforge/rapier3d-compat and -simd-compat 0.21.0.

## Commands and exit codes
All heavy commands ran under the repository `.bench-lock`, through [scripts/locked.sh](../../spikes/b-5-physics/scripts/locked.sh). It takes a 10 s system-CPU baseline (`typeperf "\Processor(_Total)\% Processor Time"`), retries up to 3 times while it is above 30 %, then runs and flags, and it samples CPU every 2 s during the run.

| What | Command (from `spikes/b-5-physics`) | Exit | Log |
|---|---|---|---|
| Install | `npm install --save-exact ...` (`.npmrc`: `ignore-scripts=true`, `update-notifier=false`), plus `@types/node@24.19.2` | 0 | lock file `spikes/b-5-physics/package-lock.json` (no log kept: run on 2026-11-09 before the lock rule covered installs) |
| Typecheck | `npx tsc --noEmit` | 0 | [typecheck.log](typecheck.log) |
| Unit + smoke tests | `npx vitest run --silent=false` | 0 (5 files, 38 tests passed) | [vitest.log](vitest.log) |
| Production build | `npx vite build` | 0 | [build.log](build.log) |
| Bundle sizes | `node scripts/bundle-sizes.mjs ../../evidence/2026-11-09-b5-physics/bundle-sizes.json` | 0 | [bundle-sizes.json](bundle-sizes.json) |
| Benchmark (run 3, final) | `B5_OUT=../../evidence/2026-11-09-b5-physics B5_REPS=2 B5_BUDGET_MS=45000 npx playwright test bench/bench.spec.ts` | 0 | [bench.log](bench.log), [bench.cpu.csv](bench.cpu.csv), [summary.json](summary.json), [runs/](runs/) |
| Screenshots | `B5_OUT=../../evidence/2026-11-09-b5-physics/screenshots npx playwright test bench/shots.spec.ts` | 0 | [shots.log](shots.log), [screenshots/](screenshots/) |
| Checks wrapper | typecheck, tests, build, sizes and screenshots in one locked session | 0 | [checks.log](checks.log) (baseline 20.2 %), [checks.cpu.csv](checks.cpu.csv) |

### Benchmark runs and their status
| Run | When | Lock | CPU baseline | Status |
|---|---|---|---|---|
| Run 1 | 2026-11-09 14:42 to 15:07, 3 reps, budget 90 s | held | **not recorded** (rule came later) | Complete, exit 0. Kept as history in [run1-unbaselined/](run1-unbaselined/). Timings are about 2x faster than runs 2 and 3. The cause is unknown (machine boost/thermal state is the likely one), so these timings are **not used for claims**. Quality metrics are identical to run 3. |
| Run 2 | 2026-11-09 16:59 to 18:46 | held | 13.0 % | **Discarded** ([run2-discarded/](run2-discarded/)). It hit Playwright's 30-minute test timeout, so it is incomplete, and the coordinator reported that B-1 was running fixture batches at the same time. |
| **Run 3 (final)** | 2026-11-12 07:34 to 07:43, **2 reps**, budget 45 s | held, B-5 alone (coordinator: B-1 paused, B-2 done) | 45.5 %, 60.5 %, 41.7 % on 3 tries | Complete, exit 0. **FLAGGED: taken under background load** per the coordinator's rule. The human's own Chrome and Edge were open. A per-process check right after the first failed baseline showed no process above about 1 % of the CPU, so the `_Total` counter and the per-process view disagree. In-run CPU: mean 28.0 %, max 84.1 % (this includes the benchmark's own browser, about one core = 8 %). Run-3 timings agree with run 2 to within about ±15 %. |

Timing per frame = `sim.step(pose)` plus `sim.read(positions)` (the copy a renderer needs), for one 1/60 s frame. Rendering is excluded. The first 30 of 780 frames are excluded as warm-up. Each table value is the **median over reps** of the per-rep p50 or p95. The per-rep p95 values are in `summary.json` (`totalMs.perRep`).

## Results (run 3)
Budget: physics share 8 ms p95 (overview §4 line 8, which also covers fitting). Penetration is the depth of a particle **centre** inside the analytic proxy (vertex-based; triangles between vertices are not checked).

| Engine | Scene | Particles | p50 ms | p95 ms (rep p95s) | Exploded | Max pen. mm | Deep (>10 mm) samples / trapped at end | Link/edge stretch: worst edge % / mean % | Rest motion mm/frame (settle / final) | Noisy-input ratio | Mem. delta MB |
|---|---|---|---|---|---|---|---|---|---|---|---|
| **xpbd** | cloth S | 288 | 0.78 | 1.29 (1.69, 1.29) | no | 0 | 0 / 0 | 15.9 / 0.15 | 0.79 / 0.77 | 0.90 | 0.3 |
| **xpbd** | cloth M | 1152 | 3.02 | **4.35** (4.46, 4.35) | no | 0 | 0 / 0 | 35.4 / 0.43 | 0.77 / 1.02 | 0.78 | 0.5 |
| **xpbd** | cloth L | 2048 | 5.63 | **7.75** (7.75, 8.25) | no | 0 | 0 / 0 | 55.1 / 0.67 | 1.11 / 1.05 | 0.75 | 0.7 |
| **xpbd** | chain 40 | 41 | 0.32 | 0.54 (0.54, 0.66) | no | 0 | 0 / 0 | 5.1 / 0.32 | 0.003 / 0.11 | 0.89 | 0.3 |
| **xpbd** | chain 80 | 81 | 0.64 | **1.00** (1.00, 1.03) | no | 0 | 0 / 0 | 18.6 / 1.19 | 0.009 / 0.18 | 0.81 | 0.3 |
| cannon | cloth S | 288 | 9.10 | 11.97 (11.97, 12.65) | no | 5.2 | 0 / 0 | 7.2 / 0.22 | 0.001 / 0.10 | 0.57 | 3.5 |
| cannon | cloth M | 1152 | 53.0 | 86.5 (86.5, 86.9; rep 2 aborted at frame 771) | no | 5.4 | 0 / 0 | 44.8 / 1.28 | 0.05 / 0.48 | 0.45 | 15.7 |
| cannon | cloth L | 2048 | 112.7 | 199.2 (1 rep, **aborted** at the 45 s budget) | no (partial) | 0 (partial) | 0 / n/a | 35.3 / 1.95 | 0.09 / n/a | n/a | 35.4 |
| cannon | chain 40 | 41 | 3.65 | 5.05 (5.19, 5.05) | no | 10.9 | 1 / 0 | 81.1 / 7.54 | 0.43 / 0.24 | 0.99 | 1.3 |
| cannon | chain 80 | 81 | 7.42 | 10.07 (10.69, 10.07) | no | 8.5 | 0 / 0 | 206 / 23.8 | 0.13 / 0.76 | 0.96 | 1.5 |
| rapier-joints (SIMD) | cloth S | 288 | 3.92 | 5.98 (5.98, 8.30) | no | 11.1 | 2 / 0 | 11.0 / 0.09 | 0.02 / 1.31 | 0.67 | 10.5 |
| rapier-joints (SIMD) | cloth M | 1152 | 17.5 | 22.5 (22.5, 24.6) | no | 11.9 | 1 / 0 | 28.5 / 0.33 | 0.12 / 1.16 | 0.63 | 10.9 |
| rapier-joints (SIMD) | cloth L | 2048 | 37.5 | 53.6 (55.9, 53.6) | no | 9.0 | 0 / 0 | 44.5 / 0.60 | 0.14 / 1.14 | 0.63 | 11.4 |
| rapier-joints (SIMD) | chain 40 | 41 | 0.68 | 1.11 (1.17, 1.11) | no | 5.2 | 0 / 0 | 20.1 / 1.37 | 0.14 / 0.44 | 0.88 | 10.3 |
| rapier-joints (SIMD) | chain 80 | 81 | 1.28 | 2.20 (2.20, 2.23) | no | 7.0 | 0 / 0 | 299 / 6.11 | 0.015 / 0.26 | 0.92 | 10.3 |
| rapier-soft (SIMD) | cloth S | 288 | 2.70 | 4.40 (4.98, 4.40) | no | 0 | 0 / 0 | 11.6 / 0.33 | 0.09 / 0.82 | 0.77 | 10.4 |
| rapier-soft (SIMD) | cloth M | 1152 | 11.9 | 22.2 (22.2, 22.3) | no | 5.5 | 0 / 0 | 42.7 / 1.16 | 0.43 / 1.15 | 0.65 | 10.5 |
| rapier-soft (SIMD) | cloth L | 2048 | 23.8 | 42.0 (46.4, 42.0) | no | 6.1 | 0 / 0 | 52.6 / 1.91 | 1.13 / 1.90 | 0.73 | 10.6 |
| rapier-soft (SIMD) | chain 40 | 41 | 0.99 | 1.65 (2.13, 1.65) | no | 10.6 | 4 / **1** | 32.2 / 3.07 | 0.24 / 0.47 | 0.91 | 10.3 |
| rapier-soft (SIMD) | chain 80 | 81 | 1.41 | 2.81 (2.81, 2.97) | no | 9.6 | 0 / 0 | 89.9 / 14.4 | 0.11 / 0.19 | 0.98 | 10.3 |
| rapier-joints (plain WASM) | cloth M | 1152 | 24.6 | 36.0 (44.2, 36.0) | no | 9.8 | 0 / 0 | 26.2 / 0.34 | 0.12 / 1.22 | 0.63 | 10.4 |
| rapier-joints (plain WASM) | chain 80 | 81 | 2.53 | 4.15 (4.26, 4.15) | no | 6.8 | 0 / 0 | 324 / 6.11 | 0.015 / 0.27 | 0.91 | 9.8 |
| rapier-soft (plain WASM) | cloth M | 1152 | 11.8 | 23.6 (24.0, 23.6) | no | 2.2 | 0 / 0 | 33.5 / 1.15 | 0.43 / 1.19 | 0.63 | 9.9 |
| rapier-soft (plain WASM) | chain 80 | 81 | 1.28 | 2.24 (2.59, 2.24) | no | 7.9 | 0 / 0 | 88.9 / 14.2 | 0.12 / 0.18 | 0.94 | 9.7 |

Column notes:
- **Exploded**: NaN, speed above 20 m/s, or a particle more than 2 m from the body. No NaN and no explosion occurred in any run. Rapier rope-joint chain 80 did explode (frame 289) with its default 4 iterations during tuning in Node, before the tuned settings below.
- **Noisy-input ratio**: during the noisy hold (4 mm / 1° Gaussian noise per frame), the RMS per-frame motion of free particles divided by the RMS per-frame motion of the pinned anchors. Below 1 means the object moves less than the noisy input. Every engine passes most of the noise through (0.45 to 0.99). Input filtering is needed upstream.
- **Mem. delta**: `performance.measureUserAgentSpecificMemory()` after the run (simulation alive) minus before engine import, after `gc()`. It includes the engine module and, for Rapier, its WASM memory (about 10 MB regardless of size).
- **Quality is deterministic**: quality metrics were identical across reps and identical to run 1 for every configuration that completed. Only timing varies.
- **Fairness caveats**: XPBD collides against the same analytic capsules the metric uses, while cannon-es uses 16-sided cylinders (up to about 2.5 mm faceting at r = 13 cm) and Rapier uses its own capsules with contact tolerances. XPBD has long-range tethers; cannon-es and Rapier have no equivalent built in. Engine settings came from a short tuning sweep in Node (see "Tuning" below), one sweep per engine, not an exhaustive search.

Settings used (scene-aware defaults in code):
- `xpbd`: cloth 8 substeps × 1 iteration, compliance structural 0 / shear 1e-4 / bend 0.1 m/N, damping 1/s, friction 0.3, tethers on. Chain 24 substeps × 2 iterations.
- `cannon`: GS 20 iterations, cloth 2 substeps per frame, chain 6 substeps, SAP broadphase.
- `rapier-joints`: rope joints, 8 solver iterations for cloth, 16 for chain.
- `rapier-soft`: edge 240 Hz, bend 5 Hz, damping ratio 1; chain plus 8 solver iterations.

### Bundle and WASM size ([bundle-sizes.json](bundle-sizes.json))
| Approach | Production chunk raw | gzip | brotli |
|---|---|---|---|
| Custom XPBD (`xpbd-*.js` plus shared `colliders`/`common`, about 1 kB) | 5.0 kB | 2.2 kB | 2.1 kB |
| cannon-es (`cannon-*.js`) | 87.9 kB | 25.4 kB | 22.0 kB |
| Rapier SIMD compat (WASM inlined as base64) | 4.61 MB | 1.64 MB | 1.18 MB |
| Rapier plain compat (WASM inlined as base64) | 4.33 MB | 1.64 MB | 1.19 MB |
| Rapier raw `.wasm` (non-compat packaging would ship this) | 3.29 MB SIMD / 3.08 MB plain | 1.15 / 1.18 MB | 0.84 / 0.85 MB |

### Tuning and diagnosis (Node, Vitest; correctness only, not timed claims)
- XPBD, first defaults: stiff distance bending (compliance 1e-3) made the cloth fight itself and never settle (about 6 mm/frame at rest). A 55:1 pendant-to-link mass ratio gave 44 to 100 % chain stretch at 8 substeps. Fixes: softer bending (0.1) and shear (1e-4), long-range tethers, and 24 substeps × 2 iterations for chains (chain still costs ≤ 1 ms p95).
- The damping check ([tests/xpbd-damping.test.ts](../../spikes/b-5-physics/tests/xpbd-damping.test.ts), in [vitest.log](vitest.log)): raising damping from 1/s to 4/s lowers cloth M rest motion only from 0.77 to 0.69 mm/frame. The residual XPBD cloth motion is therefore mostly **not** undamped swing. The likely cause is a few particles fighting at collider creases, which also matches the large worst-edge stretch next to a low mean stretch. This is an open issue.

## Result per requirement
| # | Requirement | Result |
|---|---|---|
| 1 | Runnable spike + README | **PASS**: [spikes/b-5-physics/README.md](../../spikes/b-5-physics/README.md); build exit 0 |
| 2 | Cloth at 3 sizes + chain 40/80 on a moving proxy with fast turns | **PASS** (synthetic proxy, rigid whole-body motion; articulated arms/neck motion NOT TESTED) |
| 3 | Rapier, cannon-es, custom XPBD: p50/p95 per size, stability, collision quality, bundle size, memory | **PASS**, with caveats: cannon cloth M rep 2 and cloth L were aborted by the 45 s time budget (they are far over budget anyway). Ammo.js was **NOT TESTED** (optional in the brief). |
| 4 | Headless Playwright in the installed browser, JSON, GPU and browser version | **PASS**: Edge 157.0.4341.42 headless; [summary.json](summary.json); GPU recorded (physics CPU-only; WebGL on the AMD iGPU) |
| 5 | Vitest tests for the solver, executed | **PASS**: 38 tests, exit 0 |
| 6 | ADR-0011 draft | **DONE**: Status Proposed |
| 7 | Register rows with exact versions | **DONE** |
| target | Fitting + physics ≤ 8 ms p95 | Physics alone: XPBD cloth M 4.35 ms + chain 80 1.00 ms = about 5.4 ms (sum of p95s, conservative). XPBD cloth L 7.75 to 8.25 ms per rep, so at the limit by itself. Every third-party engine misses 8 ms for cloth ≥ M. Taken under flagged background load. Not a target verdict: fitting is not included and no real garment was used |
| target | Penetration ≤ 5 mm max on fixture bodies | XPBD: 0 mm (vertex centres, synthetic proxy only). This is not a verdict on the target: it needs B-2 fixture bodies and real garment meshes |

## Mocked components
- **Synthetic body proxy** (5 capsules/spheres) and **scripted rigid-body motion**, standing in for the B-2 body model and B-1 perception. Labelled "SYNTHETIC body proxy" in the viewer.
- No fitting stage: garments are pinned on a fixed ring, not fitted to a body.

## Files
`summary.json`, `runs/*.json` (one file per run, with per-frame times), `bench.log`, `bench.cpu.csv`, `checks.log`, `checks.cpu.csv`, `typecheck.log`, `vitest.log`, `build.log`, `bundle-sizes.json`, `bundle-sizes.err` (empty), `shots.log`, `screenshots/*.png` (16 synthetic scenes), `run1-unbaselined/`, `run2-discarded/`.
