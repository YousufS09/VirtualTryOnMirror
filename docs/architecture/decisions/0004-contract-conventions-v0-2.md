# 0004 — Contract conventions v0.2 (coordinate frame, clock, references)

- **Status**: Accepted (2026-11-08, human approval at the Phase A gate: "Approve all recommendations"; see [phase-a-gate.md](../phase-a-gate.md#decision-record-2026-11-08))
- **Date**: 2026-11-08
- **Owner**: Software Architect (task A-2)
- **Approval**: Human approval at the Phase A exit gate. CLAUDE.md rule 7 requires an ADR for breaking contract changes, so this ADR exists even though no producer or consumer code exists yet. Consumer sign-off (Human Perception, Body Reconstruction, Fitting/Physics, XR Immersive) is requested during Phase B kick-off.

## Context
The v0.1.0 skeletons left several conventions open. Each one would otherwise be decided differently by different specialists:
- **3D axes**: `body-model` allowed `up ∈ {+y, −y}` × `forward ∈ {+z, −z}`, so every consumer would need four code paths, and the renderer could be off by a flip.
- **Time**: `timestampMs` was "monotonic clock" without saying whose clock. The browser and Python have unrelated monotonic clocks.
- **Pixel space**: when perception runs on a downscaled frame, it was unclear which resolution landmarks refer to.
- **References**: `ref` fields were free strings, which permits file paths or URLs (privacy and egress risks).
- **Scale semantics**: measurements in centimetres could be emitted from non-metric bodies.

## Options considered
| Option | Pros | Cons | Licence | Measured evidence |
|---|---|---|---|---|
| **Canonical frame = OpenCV camera frame** (x right, y down, z forward, metres) | Matches image axes (x right, y down) and OpenCV calibration/PnP directly; Python geometry code needs no conversion; projection is the plain pinhole formula | The renderer must convert to Three.js (y up, −z forward): one 180° rotation about x, in one function | n/a | n/a |
| Canonical frame = Three.js/OpenGL camera frame (x right, y up, −z forward) | No conversion in the renderer | Every Python stage converts, and image-to-3D lifting needs sign flips | n/a | n/a |
| Keep the flexible enum | No decision now | Combinatorial consumer code; silent mismatches | n/a | n/a |
| **Clock = frontend capture timeline, copied unchanged** | No cross-process clock sync; the renderer and glass-to-glass measurements share one clock | The service can't timestamp in that domain itself (it reports durations only) | n/a | n/a |
| Clock = wall-clock / NTP-synced | Comparable across processes | Not monotonic; sync error comparable to the budget; unnecessary on one machine | n/a | n/a |
| **Typed reference handles `msg:` / `res:` / `mem:`** | Validatable; can't point at files or external URLs; makes lifetime explicit | Small custom scheme | n/a | n/a |

## Decision
Adopt the conventions recorded in [contracts/README.md § Conventions](../../../contracts/README.md#conventions):
1. Canonical 3D frame `"camera"`: OpenCV axes, right-handed, metres. It is enforced with `const` in `body-model` (`frame`, `up: -y`, `forward: +z`) and `fit-state` (`coordinateFrame`). Asset space follows glTF (+y up, front faces +z).
2. Pixel space is the unmirrored full capture frame. `processedWidth/Height` are informative only.
3. `frameId`/`timestampMs` are assigned by frontend capture and copied unchanged by every stage. Backend values are durations only.
4. By-reference handles must match `^(msg|res|mem):[A-Za-z0-9._-]{1,128}$`. Product assets use same-origin `/assets/<file>`.
5. `landmark3d.space` is required. `Measurements` carries scale provenance; non-metric scale allows only `user_provided` values.
6. New contracts: `camera-calibration` 0.1.0, `stream-envelope` 0.1.0. All changed contracts go to 0.2.0 (`session-api` too).

## Consequences
- **Easier**: one conversion point (renderer), one clock, validatable references. Mock and fixture producers can be checked by schema for axis and reference mistakes. The [example check](../../../evidence/2026-11-08-contracts-v0.2/README.md) shows non-canonical axes, file-path references and external asset URLs are rejected.
- **Harder**: MediaPipe world landmarks and any library with y-up output must be converted at the perception/reconstruction boundary. The fitting stage must apply the glTF-asset-space → camera-frame transform explicitly.
- **Breaking changes** (v0.1.0 → v0.2.0) are listed in the contracts changelog. No code depends on v0.1.0, so the migration cost is zero today.
- **Follow-up**: C-0 contract tests in Python and TS, including a round-trip test of the Three.js conversion function against reprojected landmarks (XR Immersive Developer).

## Evidence
[evidence/2026-11-08-contracts-v0.2/](../../../evidence/2026-11-08-contracts-v0.2/README.md): schema meta-validation and synthetic example checks. These show the schemas enforce the conventions; they do not show that any implementation follows them.
