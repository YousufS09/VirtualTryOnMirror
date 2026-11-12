# 0011 — Physics approach for cloth and jewellery chains

- **Status**: Accepted 2026-11-12 (human approval at the Phase B gate)
- **Date**: 2026-11-12
- **Owner**: Garment & Jewellery Fitting and Physics Engineer (task B-5)
- **Approval**: Required at the Phase B gate (library adoption, physics engine choice). No restricted licence is involved.

## Context
Per [ADR-0001](0001-runtime-placement.md), fitting and physics run in the browser, in-process with the renderer ([ADR-0003](0003-stack-baseline.md): TypeScript, Vite, Three.js for rendering only). The provisional target is **fitting + physics ≤ 8 ms p95** per frame on the PoC laptop, CPU or GPU, recorded ([poc-targets.md](../poc-targets.md); [overview §4](../overview.md) line 8). The other provisional target is **garment–body penetration ≤ 5 mm**. Noisy tracking input must not make cloth explode or jewellery jitter. Fit state is derived from people's data, so it stays in memory only ([ADR-0008](0008-no-storage-of-peoples-data.md)). This spike used synthetic data only.

B-5 measured cloth and necklace-chain motion on a synthetic capsule body proxy driven by scripted motion: walking sway, fast turns up to about 385°/s, a 2.4 m/s side step, 4 mm / 1° per-frame tracking noise, and rest. It ran headless in Edge 157 on the PoC laptop. Every engine ran on the CPU, single-threaded; no GPU was used for physics. The final benchmark run is flagged as taken under background load (system CPU baseline 42 to 61 %). Its numbers agree with an earlier run to within about ±15 %. An even earlier run was about 2x faster with an unknown cause, so absolute timings carry roughly a 2x machine-state uncertainty. The ranking between engines was the same in all runs.

## Options considered
Timings: p95 ms per 1/60 s frame (step + read-back), run 3, median of 2 reps. Full table and caveats in [the evidence](../../../evidence/2026-11-09-b5-physics/README.md).

| Option | Pros | Cons | Licence | Measured evidence |
|---|---|---|---|---|
| **Custom XPBD particle solver (TypeScript)**: small-step XPBD, distance constraints, long-range tethers, analytic capsule collisions with friction | Fastest by far: cloth S/M/L **1.3 / 4.3 / 7.8 ms**, chain 40/80 **0.5 / 1.0 ms**. No NaN or explosion. **0 mm** vertex penetration and no tunnelling in every scene. Lowest chain stretch (mean 0.3 to 1.2 %). 5 kB of code, 0.3 to 0.7 MB memory. Deterministic, unit-tested. Works directly on mesh vertices (render buffers) | Our code to maintain. Cloth keeps a residual 0.7 to 1.1 mm/frame motion at rest (damping does not remove it; likely crease contacts). The worst single edge stretches 16 to 55 % at creases (mean ≤ 0.7 %). No self-collision. Collision only against analytic proxies (capsules/spheres), not against an SDF or mesh yet | Project code | 0 explosions; pen 0 mm; cloth M p95 4.35 ms |
| cannon-es 0.20.0: sphere bodies + DistanceConstraint | Small (88 kB raw / 25 kB gzip). Cloth S settles very still | Far too slow for cloth: S 12 ms, M 86 ms, L about 200 ms (aborted). Chain stretches badly with a pendant (mean 7.5 % on 40 links, 24 % on 80 links; worst edge 206 %). Chain penetration up to 10.9 mm. Faceted cylinders | MIT | cloth M p95 86.5 ms |
| Rapier 0.21.0, rigid particles + rope joints (SIMD WASM) | Mature engine; built-in CCD option. Chain 80 at 2.2 ms | Cloth M 22 ms, L 54 ms: over budget. 9 to 12 mm penetration, deep penetrations seen. Chain worst link stretch about 300 %. Exploded with default iterations during tuning. Per-body read-back over the WASM boundary. 1.2 MB brotli WASM, about 10 MB memory | Apache-2.0 | cloth M p95 22.5 ms |
| Rapier 0.21.0 native soft body (SIMD WASM) | Real cloth/wire API (edges, bend edges, surface or wire collision, kinematic pin targets); bulk position read-back. Lowest Rapier penetration on cloth (0 to 6 mm) | Cloth M 22 ms, L 42 ms: over budget. Chain mean stretch 3 to 14 %, and one chain particle stayed trapped inside the body at the end (chain 40). Very new API (0.21.0). Same WASM size and memory as above | Apache-2.0 | cloth M p95 22.2 ms |
| Ammo.js (Bullet soft bodies) | Mature soft-body solver | NOT TESTED (optional; needs vendoring a build from GitHub; large WASM) | zlib | none |

The plain (non-SIMD) Rapier build was not better: rope-joint cloth M 36 ms and chain 80 4.2 ms; soft cloth M 23.6 ms.

## Decision (proposed)
1. **Adopt the custom XPBD particle solver (TypeScript, in the browser, CPU) for both garment secondary motion and jewellery chains.** It is the only measured approach that fits the 8 ms budget for a garment-sized cloth (M, 1152 particles: 4.35 ms p95) plus a necklace (80 links: 1.0 ms p95). It is also the only one with 0 mm vertex penetration and no tunnelling under fast turns.
2. **Do not adopt cannon-es, Rapier or Ammo.js** for cloth or chains. Rapier stays the fallback for rigid jewellery collision (for example a bracelet or ring as a rigid body) if one is needed later. That use was not measured.
3. **Budget tiers** (the agent definition's quality tiers): simulate at most about 1,200 cloth particles per garment by default (tier "skinning + XPBD secondary motion"). Map the simulated particles onto the render mesh, rather than simulating the full garment mesh. Fall back to skinning plus a corrective pass when two simulated items exceed the budget. Chains use 24 substeps × 2 iterations.
4. **Upstream filtering is required.** All engines passed 45 to 99 % of per-frame tracking noise straight through via the pinned anchors. Anchors must be driven by filtered body poses (perception/body filtering, B-1/B-2), not raw landmarks.
5. **GPU is not needed for physics at these sizes.** A WebGPU compute XPBD path is a possible later optimisation, not part of this decision.

## Consequences
- Follow-up work before Phase C:
  - Fix the residual XPBD cloth motion at rest: collisions inside the constraint loop, a sleep/velocity threshold, or crease handling.
  - Add collision against a body SDF or a coarse body mesh (via three-mesh-bvh or a voxel SDF) once B-2 delivers a body representation.
  - Add triangle/edge–body checks: the current penetration metric checks vertices only.
  - Evaluate self-collision only if visual review needs it.
- Measured only with a **synthetic rigid-body proxy**. Articulated motion (arms, neck bending), real garments (B-3) and fitting (B-2) are NOT TESTED. Penetration and cost must be re-measured on fixture bodies.
- Timings were taken under flagged background load, with about a 2x run-to-run machine-state uncertainty. Re-benchmark on a quiet machine before the target status changes from PROVISIONAL.
- Contracts: no change required. `FitState.items[].mode = "simulated"` plus `deformedVerticesRef` already cover per-frame particle positions. A possible optional diagnostic (per-item simulation tier and solver health such as max stretch or penetration) is proposed for discussion only, not as a change.
- Register: Rapier (both builds) and cannon-es move to **Rejected** for cloth/chain (Spike-tested). The custom XPBD solver moves to **Spike**, and to Adopted on approval of this ADR.

## Evidence
[evidence/2026-11-09-b5-physics/](../../../evidence/2026-11-09-b5-physics/README.md)
