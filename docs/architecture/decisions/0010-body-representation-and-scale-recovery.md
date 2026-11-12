# 0010 — Body representation and scale recovery

- **Status**: Accepted 2026-11-12 (human approval at the Phase B gate; warp-lang is not shipped)
- **Date**: 2026-11-09
- **Owner**: 3D Body Reconstruction & Measurement Engineer (task B-2)
- **Approval**: Required at the Phase B gate (model adoption). No Restricted licence is proposed. One licence item needs a human decision: keep or drop `warp-lang`, an Anny dependency that bundles NVIDIA-EULA binaries (see Consequences).

## Context
The Body Reconstruction stage must produce a `BodyModel` (contract 0.2.0) from one RGB camera, and the warm loop must produce `Measurements` estimates with uncertainty ([overview § 3](../overview.md), [poc-targets.md](../poc-targets.md): height ≤ 3 cm MAE, chest/waist/hip ≤ 5 cm MAE, both PROVISIONAL). Constraints:
- people's data is never stored ([ADR-0008](0008-no-storage-of-peoples-data.md)), and nothing leaves the machine;
- licences must allow a possible commercial future (Restricted needs human approval, G38);
- output coordinates follow the OpenCV camera frame in metres ([ADR-0004](0004-contract-conventions-v0-2.md));
- the GPU may be used, but CPU is enough if it meets the warm-loop budget (~1 s, overview § 4);
- memory: `mirror-service` budget 1.4 GB, reconstruction share ~0.3–0.5 GB (overview § 5).

One RGB camera cannot observe metric scale: a body twice as large at twice the distance gives the same image. Scale needs an extra cue, so this ADR decides both the representation and the scale method.

## Licence review (done first; no Restricted model was downloaded)
Sources were read on 2026-11-09. Quotes are in [evidence/2026-11-09-b2-body/README.md § Licence review](../../../evidence/2026-11-09-b2-body/README.md#licence-review).

| Candidate | Code / model licence (upstream text) | Commercial use | Verdict |
|---|---|---|---|
| SMPL / SMPL-X (MPI) | Custom MPI model licence (register row, verified A-7) | No: "non-commercial scientific research, education and artistic projects"; commercial via Meshcapade | **Restricted.** Not downloaded |
| STAR (MPI) | star.is.tue.mpg.de/license.html: "for the sole purpose of performing non-commercial scientific research"; "Any other use, in particular any use for commercial … purposes is prohibited"; commercial licensing via Meshcapade | No | **Restricted.** Not downloaded |
| SUPR (MPI) | supr.is.tue.mpg.de/license.html: same non-commercial grant and prohibition; commercial via ps-license@tue.mpg.de | No | **Restricted.** Not downloaded |
| GHUM / GHUML (Google) | No licence file or public model repository found; the CVPR 2020 paper says the models are available "for research" | Unclear | **Not usable** (unclear) |
| Google GNM | Apache-2.0, but only a head/face model is released ("starting with GNM Head") | Yes | Not a body model |
| PIFu / PIFuHD family | Unverified (register: Restricted) | Unclear | Not evaluated: clothed-surface reconstruction, heavy, no metric scale; not needed |
| **Anny** (NAVER LABS Europe, 2025; `pip install anny`) | Code: "licensed under the Apache License, Version 2.0" (LICENSE, Copyright 2025 NAVER Corp.). Assets: "MakeHuman assets adapted from MPFB2 that are licensed under the CC0 1.0 Universal License"; Face Units CC0; `soma` topology Apache-2.0. **Exception**: the `smplx`/`smpl` topology archive is "for non-commercial use only" and is downloaded at run time only if that topology is requested | Yes, with the default topology | **Chosen** (permissive). The non-commercial archive is never requested, and a network guard blocks it |
| MakeHuman / MPFB2 raw assets | `LICENSE.ASSETS.md`: CC0 1.0 | Yes | Already inside Anny. Usable directly as a template-mesh fallback |
| Proxy capsules from landmarks / own template | Project code | Yes | Kept as the Phase C mock and fallback |

## Options considered
| Option | Pros | Cons | Licence | Measured evidence |
|---|---|---|---|---|
| A. Proxy capsules from pose landmarks | Trivial, fast, no assets | No surface, so no girths; colliders only | Project code | None needed (mock in overview § 10) |
| B. Template mesh (MakeHuman CC0) deformed to landmarks | Permissive; real surface | Needs our own shape space and deformation code; essentially a re-implementation of Anny | CC0 | Not built (Anny supersedes it) |
| **C. Anny parametric model** (6 phenotype parameters, 13,718-vertex watertight body, 104-bone rig, COCO keypoint regressor) | Permissive; ready shape space; metric output; CPU forward ~11 ms | 6 global parameters cannot represent every individual; synthetic results are optimistic; heavy dependency set (torch, ~1 GB installed) | Apache-2.0 / CC0 | This ADR's evidence |
| D. SMPL-X / STAR / SUPR | Best-known research fits; large ecosystem | Non-commercial; pickle weights | Restricted | Not tested (licence) |
| E. Monocular depth / implicit surface (PIFu family, depth networks) | Clothed surface detail | Scale still unknown; licence unverified; heavy GPU; clothing inflates girths | Unverified | Not tested |

## Experiment summary (synthetic bodies only; details in the evidence README)
- **Measurement algorithms** (custom; plane sections chained by mesh topology plus taut-tape hull): 22/22 analytic tests pass. Open3D's slicer gives identical girths (0.000 cm), so Open3D is not needed. Changing the definition matters: NAVER's own fixed-loop waist reads +3.7 cm against our taut-tape minimum.
- **Shape**: fitting Anny's 6 phenotypes plus a scale to keypoints alone gives girth MAE 4.1–5.0 cm (p95 10–14 cm) at typical assumed landmark noise. Adding three silhouette breadths (chest, waist, hip rows) halves this to 2.0–2.5 cm (p95 5.4–7.0 cm).
- **Scale** (relative SD at typical noise): user-entered height 1.1 % (self-reported) or 0.3 % (measured); floor plane with a calibrated camera height 2.3 % (1.4 % with good landmarks, 3.1 % poor); standing-spot marker 2.3 %; hand-held card 3.1 %; no metric cue 8.4 %.
- **End-to-end** (typical noise, keypoints + silhouette, self-reported height), MAE (p95): height 1.9 (4.1) cm, chest 2.5 (7.0), waist 2.4 (5.6), hip 2.0 (5.4), inseam 1.5 (3.9), shoulder width 0.9 (2.8), arm 1.1 (2.5), neck 1.1 (4.2), wrist 0.6 (1.6). **Loose clothing**: chest/waist/hip bias +9 to +13 cm.
- **Runtime (CPU, no GPU)**: fit 2.5 s p50 / 3.8 s p95 plus measurement 0.56 / 0.70 s. That is over the ~1 s warm-loop allowance. Peak working set 435 MB, at the top of the 0.3–0.5 GB reconstruction share.

These are lower bounds from synthetic, model-consistent, nude-equivalent bodies with assumed noise. They are not accuracy for real people.

## Decision
1. **Representation: Anny parametric model** (`representation: "parametric_model"`), anny 0.6.2, **default `anny` topology only** (13,718 vertices; main watertight component used for measurement; `topologyId: anny-0.6.2-makehuman-default-main-component`), pure-torch LBS skinning, CPU. The `smpl`/`smplx` topologies and the non-commercial archive are forbidden. The service blocks outbound network (PRIV-01) and the spike's `netguard` shows the pattern. The proxy-capsule `MockBodyReconstructor` (overview § 10) stays as the Phase C mock and fallback.
2. **Shape observation**: fit to pose landmarks **and** person-mask breadths at landmark-defined rows (needs B-1 segmentation; contract change, see Consequences). Use keypoint-only shape for colliders and posing only, never for girth estimates shown to users.
3. **Scale recovery**: **primary = user-entered height** (`scale.method: "user_height"`; the session already accepts `userHeightCm`). **Automatic fallback = floor plane plus calibrated camera height** (`camera_height_calibration`), measured once at installation (height ±1 cm, pitch ±0.3°). Heel-landmark offsets must be calibrated against real MediaPipe output (B-1/C). A standing-spot marker is an acceptable alternative. A hand-held card is not recommended (3–4 % SD). **Without a metric cue, emit no metric measurements** (`scale.metric: false`; the contract already allows only `user_provided` values then).
4. **Measurements**: the custom algorithms in `spikes/b-2-body/measure.py` move to `backend/` in Phase C with their analytic tests. Every value stays `estimate_unvalidated` until PD-3. Uncertainty per value = RMS error of the synthetic study for the active condition and scale method, combined with the scale error (`contract_out.uncertainty_from_accuracy`). These are documented lower bounds, to be recalibrated from PD-3 anonymous errors.
5. **Not adopted**: SMPL/SMPL-X, STAR, SUPR (Restricted, non-commercial), GHUM (unclear), PIFu-family and monocular depth (unverified licences; no metric scale; not needed for the PoC). Open3D is not needed for measurement; keep it out of `mirror-service` unless another stage needs it.

## Consequences
- **Human decision needed (licence)**: `anny` 0.6.2 hard-depends on **`warp-lang`**. Its code is Apache-2.0, but the wheel bundles NVIDIA CUDA/NVRTC/libmathdx binaries under the proprietary NVIDIA EULA. Anny runs without it (pure-torch LBS; evidence `anny-without-warp.log`). Recommendation: **do not ship Warp**. In Phase C, install Anny with `--no-deps` plus an explicit dependency list (torch, roma, numpy, pyyaml, pillow, safetensors, trimesh; `requests` only if a test proves it is never imported at runtime), or vendor the needed Anny modules. Register status: Restricted (review).
- **Pickle data (SEC-20)**: Anny ships torch zip-pickle `.pth` data inside the wheel, loaded with `weights_only=True`. Phase C converts them to safetensors offline (or confirms `weights_only=True` loading is acceptable) and pins the wheel hash (`bad70bdc…b8d2`).
- **Warm-loop latency NOT MET** (~3–4.5 s per estimate vs ~1 s). Options for C/B-8: warm-start from the previous estimate (fewer iterations), autograd Jacobian instead of 7-way finite differences, fewer silhouette slices, GPU torch (allowed; untested), or run the fit less often. The warm loop is off the critical path (overview § 4), so ~3 s per update may be acceptable; the human or architect decides.
- **Memory**: ~0.4 GB for torch + Anny in the warm-loop child process. That is within the 1.4 GB `mirror-service` budget only if perception stays modest. B-8 measures it together with the other stages.
- **Contract impact**: none is breaking. `BodyModel` 0.2.0 and `Measurements` 0.2.0 validate as they are (evidence samples). Additive proposals for a later contract change, not made here: (a) `PerceptionFrame` must carry, or let the service compute, mask breadths at given rows; (b) `Measurements` may need a `definition` reference per value (taut tape vs loop), because definitions shift values by several cm; (c) a capture-protocol flag (tight clothing, A-pose). `bust_girth`, `underbust_girth` and `finger_girth` are not implemented; finger girth needs hand landmarks and is a jewellery follow-up.
- **Clothing** is the dominant real-world error (+9 to +13 cm girth bias with loose clothing). Girths need a capture protocol (fitted clothing) or a clothing-aware model. Until then, size recommendations should lean on height, inseam, shoulder width and arm length, which clothing barely affects (simulated changes ≤ 1.2 cm).
- **Garment definitions**: agree measurement definitions (chest at the armpit vs at the bust maximum, natural vs low waist) with the Garment & Jewellery Fitting engineer before Phase C.
- **Ground truth**: these are synthetic numbers. PD-3 ("measure, compare, discard") is required before any `estimate_validated` status or any target can be marked MET.
- **Register**: rows added or updated for Anny, warp-lang, torch (CPU), roma, SciPy, psutil, STAR, SUPR, GHUM; Open3D and trimesh used in Spike.

## Evidence
[evidence/2026-11-09-b2-body/](../../../evidence/2026-11-09-b2-body/README.md), spike [spikes/b-2-body/](../../../spikes/b-2-body/README.md).
