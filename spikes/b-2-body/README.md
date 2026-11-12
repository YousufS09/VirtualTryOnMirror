# B-2 spike: body representation and scale recovery (synthetic bodies only)

Throw-away experiment code (Phase B). Decision record: [ADR-0010](../../docs/architecture/decisions/0010-body-representation-and-scale-recovery.md). Evidence: [evidence/2026-11-09-b2-body](../../evidence/2026-11-09-b2-body/README.md).

**No real people's data.** Every body here is generated from the Anny parametric model with random phenotype values. Nothing reads a camera, image or file of a person.

## What is in here
| File | Purpose |
|---|---|
| `netguard.py` | Imported first by everything. Blocks every non-loopback socket and DNS lookup, and points Anny's cache at `models/anny-cache/` (instead of `~/.cache/anny`). Anny can download a **non-commercial** SMPL/SMPL-X interoperability archive at run time (`anny/paths.py`, only for the `smpl`/`smplx` topologies), so the guard makes that impossible. |
| `body.py` | Anny wrapper (default `anny` topology only; pure-torch LBS; NVIDIA Warp blocked). Synthetic adult phenotype sampler. Anny-to-camera-frame conversion (ADR-0004). |
| `measure.py` | **Custom measurement algorithms**: exact plane sections chained by mesh topology, taut-tape (convex-hull) girths, crotch/armpit level finders, acromion points, axis-perpendicular min-girth search. Definitions are in the module docstring. |
| `fit.py` | Simulated MediaPipe-like 2D landmarks (21 BlazePose names) and silhouette breadths with noise, perspective-aware Anny shape fit (6 phenotypes + scale + 2D shift), six scale-recovery methods. |
| `run_accuracy.py` | Accuracy experiments (not timed, no lock): ground truth, algorithm checks, end-to-end error per noise level and scale method. Writes `accuracy.json` and `synthetic-population.json`. |
| `bench.py` | Timed benchmark (hold `.bench-lock`): load, forward, fit, measure, memory, GPU check. Writes `bench.json`. |
| `contract_out.py` | BodyModel 0.2.0 / Measurements 0.2.0 adapter and schema validation. |
| `tests/` | Analytic-geometry tests (closed-form answers) and Anny/contract tests. |
| `models/` | Git-ignored. `anny-0.6.2-py3-none-any.whl` (hash check copy) and `anny-cache/` (Anny's generated safetensors cache). |

## Install (exact commands used, Git Bash, from the project root)
```bash
export UV_PYTHON_INSTALL_DIR="$PWD/.tools/python"
export UV_CACHE_DIR="$PWD/.tools/uv-cache"
uv venv --python 3.12 spikes/b-2-body/.venv
uv pip install --python spikes/b-2-body/.venv torch --index-url https://download.pytorch.org/whl/cpu
uv pip install --python spikes/b-2-body/.venv anny==0.6.2 trimesh open3d scipy jsonschema pytest psutil
# Hash check of the Anny distribution (PyPI sha256 bad70bdc...b8d2):
curl -sSL -o spikes/b-2-body/models/anny-0.6.2-py3-none-any.whl https://files.pythonhosted.org/packages/py3/a/anny/anny-0.6.2-py3-none-any.whl
sha256sum spikes/b-2-body/models/anny-0.6.2-py3-none-any.whl
```
Resolved versions: `evidence/2026-11-09-b2-body/pip-freeze.txt`. `anny` 0.6.2 declares `warp-lang` as a hard dependency, so it was installed, but the spike blocks it at import (see Licences). Phase C should install Anny without Warp (`--no-deps` plus an explicit dependency list); `anny-without-warp.log` shows Anny works without it.

The first `anny.Anny()` build takes about 90 s and writes its cache to `models/anny-cache/` (two safetensors files). Later builds take about 1 s.

## Run (from the project root)
```bash
PY=spikes/b-2-body/.venv/Scripts/python.exe
# Unit tests (analytic geometry + Anny/contract checks), ~30 s
(cd spikes/b-2-body && .venv/Scripts/python.exe -m pytest)
# Accuracy experiments (60 synthetic bodies; ~30-40 min on the dev laptop; no lock needed)
$PY spikes/b-2-body/run_accuracy.py --out evidence/2026-11-09-b2-body --n 60
# Timed benchmark: take the lock first (spikes/README.md)
until mkdir .bench-lock 2>/dev/null; do sleep 15; done; echo "B-2 $(date -Iseconds)" > .bench-lock/owner
$PY spikes/b-2-body/bench.py --out evidence/2026-11-09-b2-body
rm -rf .bench-lock
```

## Licences (details in the technology register and ADR-0010)
- **Anny** 0.6.2: code Apache-2.0 (NAVER); bundled MakeHuman/MPFB2 assets and Face Units CC0-1.0; `soma` topology Apache-2.0. **Not used**: the `smpl`/`smplx` topologies, which need the separately downloaded non-commercial archive.
- Anny's bundled `.pth` files (`data/cached/*.pth`, `data/keypoints/coco.pth`, ...) are torch zip-pickle files, loaded by Anny with `torch.load(..., weights_only=True)`. They come inside the hash-checked wheel. Phase C should convert them to safetensors under SEC-20.
- **warp-lang** 1.19.0: code Apache-2.0, but the wheel bundles NVIDIA CUDA/NVRTC/libmathdx binaries under the proprietary **NVIDIA EULA**. It is blocked in this spike (`body.py`), and the human decides whether to keep it.
- torch (BSD-3-style, CPU build), roma (BSD-3), trimesh (MIT), Open3D (MIT; `open3d.data` never used), SciPy (BSD-3), NumPy (BSD-3), psutil (BSD-3), jsonschema (MIT), pytest (MIT).
