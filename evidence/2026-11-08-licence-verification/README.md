# A-7 Licence and wheel verification (2026-11-08)

- **Task**: A-7 (Software Architect). Verify the licences of the ADR-0003 stack and the Phase B candidates against upstream sources. Record runtime network behaviour, weight formats, and Python 3.11 (Windows x64) wheel availability.
- **Date of all checks**: 2026-11-08.
- **Method**: read only. Web requests contained only public package, repository and model names. Nothing was installed, and no package or weight file was downloaded. Model-card PDFs (Google-hosted documentation, not weights) were fetched and their text was extracted locally with a stdlib-only script.
- **Scope of claims**: licences and network behaviour below are **what upstream documentation and metadata say**. No runtime network behaviour was observed or tested. Every "runtime network" statement is **NOT TESTED** until the Phase E egress test (PRIV-34 / SEC-18).

## Commands run (all exit code 0)

Scripts were kept in the session scratchpad, outside the repository, and run with `python -I` (CPython 3.11.4).

| # | Script | What it did |
|---|---|---|
| 1 | `meta.py` | `GET https://pypi.org/pypi/<name>/json` for 32 Python packages: latest version, licence fields, `requires_python`, files of the latest release. `GET https://registry.npmjs.org/<name>/latest` for 22 npm packages: version, licence, install scripts. |
| 2 | `meta2.py` | PyPI release history: the newest release with a `cp311-cp311-win_amd64` wheel (numpy, scipy, mediapipe); core `requires_dist` of key packages. |
| 3 | `gh.py` | `GET https://api.github.com/repos/<owner>/<repo>/license` for 62 repos (SPDX detection plus the licence file path). The last 6 calls hit the anonymous rate limit (HTTP 403); those were checked by reading the raw LICENSE files instead. |
| 4 | `pdftext.py` | Local text extraction from 4 MediaPipe model-card PDFs (zlib streams plus ToUnicode CMaps). |
| 5 | `meta3.py` and an inline check | cp311 and cp312/cp313 win_amd64 wheels for the transitive dependencies (scipy, scikit-image, pillow, matplotlib, …) and the key packages. |

## 1. Licence verification

"API" means the GitHub licence API (SPDX id). "PyPI" or "npm" means the registry metadata. "Read" means the upstream file or page was read.

### ADR-0003 stack

| Component | Latest version (2026-11-08) | Code licence | Source(s) | Notes |
|---|---|---|---|---|
| TypeScript | 7.0.2 (npm) | Apache-2.0 | API: https://github.com/microsoft/TypeScript/blob/main/LICENSE.txt; npm | |
| Vite | 8.3.6 | MIT | API: https://github.com/vitejs/vite/blob/main/LICENSE; npm | |
| Vitest | 5.1.0 | MIT | API: https://github.com/vitest-dev/vitest/blob/main/LICENSE; npm | |
| Playwright (`@playwright/test`) | 1.65.0 | Apache-2.0 | API: https://github.com/microsoft/playwright/blob/main/LICENSE; npm | No npm install scripts in `latest`. Browser binaries are fetched by an explicit `npx playwright install` step. |
| Ajv | 8.20.0 | MIT | API: https://github.com/ajv-validator/ajv/blob/master/LICENSE; npm | |
| ESLint / Prettier | 10.14.0 / 3.9.10 | MIT / MIT | API: https://github.com/eslint/eslint/blob/main/LICENSE, https://github.com/prettier/prettier/blob/main/LICENSE | |
| Three.js | 0.187.0 | MIT | API: https://github.com/mrdoob/three.js/blob/dev/LICENSE; npm | |
| Node.js | 24.14.1 installed | MIT-style (own code). Bundled deps have other licences: Apache-2.0 (OpenSSL, SWC, LIEF), Unicode-3.0 (ICU), BSD-3, some GPL build files | Read: https://github.com/nodejs/node/blob/main/LICENSE | Dev-machine tooling only |
| npm CLI | 11.11.0 installed | Artistic-2.0 | Read: https://github.com/npm/cli/blob/latest/LICENSE | `update-notifier` default **true** (checks the registry for newer npm); `ignore-scripts` default **false**. Source: https://docs.npmjs.com/cli/v11/using-npm/config |
| CPython | 3.11.4 installed | PSF-2.0 (docs examples also 0BSD) | Read: https://github.com/python/cpython/blob/main/LICENSE | |
| FastAPI | 0.162.2 | MIT | API: https://github.com/fastapi/fastapi/blob/master/LICENSE; PyPI | **New hard dependency `opentelemetry-api>=1.44.0`** (read: https://github.com/fastapi/fastapi/blob/master/pyproject.toml). Only the API package is required; no SDK or exporter is in the core dependencies. |
| Starlette | 1.10.0 | BSD-3-Clause | API: https://github.com/Kludex/starlette/blob/main/LICENSE.md (repo moved from encode/) | `requires_python >=3.11` |
| Uvicorn | 0.54.0 | BSD-3-Clause | API: https://github.com/Kludex/uvicorn/blob/main/LICENSE.md | |
| websockets | 17.4 | BSD-3-Clause | API: https://github.com/python-websockets/websockets/blob/main/LICENSE | `requires_python >=3.11` |
| Pydantic / pydantic-core | 2.14.3 / 2.50.4 | MIT | API: https://github.com/pydantic/pydantic/blob/main/LICENSE; PyPI | |
| httpx | 0.28.1 | BSD-3-Clause | API: https://github.com/encode/httpx/blob/master/LICENSE.md | |
| NumPy | 2.5.4 (needs Python >=3.12); **2.4.6 is the newest with cp311 win_amd64** | BSD-3-Clause; the wheel licence expression is `BSD-3-Clause AND 0BSD AND MIT AND Zlib AND CC0-1.0` (bundled parts) | Read: https://github.com/numpy/numpy/blob/main/LICENSE.txt; PyPI | See section 3 |
| pytest / pytest-asyncio | 9.2.0 / 1.4.1.post1 | MIT / Apache-2.0 | API: https://github.com/pytest-dev/pytest/blob/main/LICENSE, https://github.com/pytest-dev/pytest-asyncio/blob/main/LICENSE | |
| jsonschema / referencing | 4.26.0 / 0.37.0 | MIT / MIT | API: https://github.com/python-jsonschema/jsonschema/blob/main/COPYING, https://github.com/python-jsonschema/referencing/blob/main/COPYING | |
| PyYAML | 6.0.3 | MIT | API: https://github.com/yaml/pyyaml/blob/main/LICENSE | |
| Ruff | 0.17.4 | MIT | API: https://github.com/astral-sh/ruff/blob/main/LICENSE | `py3-none-win_amd64` wheel |
| uv | 0.13.7 | MIT OR Apache-2.0 | PyPI `license_expression`; API found https://github.com/astral-sh/uv/blob/main/LICENSE-APACHE (dual-licence files) | `py3-none-win_amd64` wheel |
| pip-tools | 7.6.2 | **BSD-3-Clause** (the register said MIT; corrected) | API: https://github.com/pypa/pip-tools/blob/main/LICENSE (repo moved from jazzband/); PyPI | |
| pip-audit | 2.10.1 | Apache-2.0 | API: https://github.com/pypa/pip-audit/blob/main/LICENSE | Default service `pypi` (PyPI JSON API); also `osv`, `esms`. No offline mode documented. Source: https://github.com/pypa/pip-audit/blob/main/README.md |
| opentelemetry-api (FastAPI dependency) | 1.45.2 | Apache-2.0 | PyPI `license_expression` only: https://pypi.org/pypi/opentelemetry-api/json (upstream LICENSE not read) | |
| picklescan / modelscan | 1.0.5 / 0.8.8 | MIT / Apache-2.0 | API: https://github.com/mmaitre314/picklescan/blob/main/LICENSE, https://github.com/protectai/modelscan/blob/main/LICENSE | modelscan needs Python <3.13 and >=3.10 |

### Phase B candidates

| Component | Latest version | Code licence | Model / weight terms | Weight format | Source(s) |
|---|---|---|---|---|---|
| MediaPipe (Python) | 1.2.2 (`py3-none-win_amd64`) | Apache-2.0 | Model cards for BlazePose GHUM 3D (2021-04-16), Hand Tracking Lite/Full (Oct 2021), Selfie Segmentation, Multiclass Segmentation (2023-05-10) each say **"LICENSED UNDER Apache License, Version 2.0"**. Out of scope on the cards: "Any form of surveillance or identity recognition is explicitly out of scope and not enabled by this technology". The BlazePose card also excludes "Applications requiring metric accurate depth" and "Multiple people in an image". **Separate MediaPipe APIs Terms of Service apply to the distributed SDK, including mandatory usage-metrics collection (see section 2).** | `.task` bundles (pose, hand); `.tflite` (segmenters). Both are FlatBuffers, not pickle. | API: https://github.com/google-ai-edge/mediapipe/blob/master/LICENSE; https://developers.google.com/edge/mediapipe/solutions/vision/pose_landmarker; …/hand_landmarker; …/image_segmenter; cards: https://storage.googleapis.com/mediapipe-assets/Model%20Card%20BlazePose%20GHUM%203D.pdf, https://storage.googleapis.com/mediapipe-assets/Model%20Card%20Hand%20Tracking%20(Lite_Full)%20with%20Fairness%20Oct%202021.pdf, https://storage.googleapis.com/mediapipe-assets/Model%20Card%20MediaPipe%20Selfie%20Segmentation.pdf, https://storage.googleapis.com/mediapipe-assets/Model%20Card%20Multiclass%20Segmentation.pdf; ToS: https://developers.google.com/edge/mediapipe/legal/tos (last modified 2026-04-07) |
| `@mediapipe/tasks-vision` | 1.2.2 | Apache-2.0 (npm) | Same model cards | Same | npm metadata (no `repository` field) |
| OpenCV (`opencv-python`, `-headless`, `-contrib`) | 5.0.0.93 (`cp37-abi3-win_amd64`) | OpenCV Apache-2.0; packaging scripts MIT. **All wheels ship FFmpeg under LGPL-2.1**; Qt 5 (LGPLv3) only in non-headless Linux wheels. SURF and other non-free algorithms are not included. | n/a | n/a | API: https://github.com/opencv/opencv/blob/5.x/LICENSE, https://github.com/opencv/opencv-python/blob/4.x/LICENSE.txt, https://github.com/opencv/opencv_contrib/blob/5.x/LICENSE; read: https://github.com/opencv/opencv-python/blob/4.x/README.md |
| ONNX Runtime | 1.31.1 (cp311 win_amd64) | MIT | Depends on model | ONNX | API: https://github.com/microsoft/onnxruntime/blob/main/LICENSE; read: https://github.com/microsoft/onnxruntime/blob/main/docs/Privacy.md |
| Open3D | 0.20.0 (cp311 win_amd64; `open3d-cpu` is Linux-only) | MIT | n/a | n/a | Read: https://github.com/isl-org/Open3D/blob/main/LICENSE; https://www.open3d.org/docs/release/tutorial/data/index.html |
| trimesh | 5.2.0 (pure Python) | MIT | n/a | n/a | API: https://github.com/mikedh/trimesh/blob/main/LICENSE.md |
| PyMeshLab | 2025.7.post1 (cp311 win_amd64) | **GPL-3.0** | n/a | n/a | API: https://github.com/cnr-isti-vclab/PyMeshLab/blob/main/LICENSE; PyPI `GPL3` |
| TripoSR | code: GitHub `main`; weights: HF `stabilityai/TripoSR` sha `5b521936b01fbe1890f6f9baed0254ab6351c04a` (lastModified 2024-08-09) | MIT | Model card: "License: MIT". Use restriction: do not intentionally create disturbing or offensive 3D models or ones that propagate stereotypes. Training data: "a carefully curated subset of the Objaverse dataset", stated to be CC-BY. **Gated download** (name, email, country and organisation required). | **`model.ckpt` only: pickle.** No safetensors file in the repo. `tsr/system.py` calls `torch.load(weight_path, map_location="cpu")` with no explicit `weights_only` and downloads via `hf_hub_download`. `config.yaml` names `facebook/dino-vitb16`, which the loader fetches from the Hub. | API: https://github.com/VAST-AI-Research/TripoSR/blob/main/LICENSE; https://huggingface.co/stabilityai/TripoSR; https://huggingface.co/api/models/stabilityai/TripoSR; https://huggingface.co/stabilityai/TripoSR/raw/main/config.yaml; https://github.com/VAST-AI-Research/TripoSR/blob/main/tsr/system.py |
| facebook/dino-vitb16 (TripoSR dependency) | HF | n/a | `apache-2.0` (HF licence tag) | `pytorch_model.bin` (**pickle**), `tf_model.h5`. No safetensors. | https://huggingface.co/api/models/facebook/dino-vitb16 |
| SMPL | n/a | Custom MPI licence | **Non-commercial scientific research, education and artistic projects only.** Single user; no redistribution; commercial use prohibited; no training for commercial use; no pornography; no reverse engineering. Commercial licence via Meshcapade (smpl@max-planck-innovation.de). | Not verified (download is behind a login) | https://smpl.is.tue.mpg.de/modellicense.html |
| SMPL-X | n/a | Custom MPI licence | Same non-commercial grant. Also: "Any other use, in particular any use for commercial, pornographic, military, or surveillance, purposes is prohibited". No fake, libellous, misleading or defamatory content. | Not verified (download is behind a login) | https://smpl-x.is.tue.mpg.de/modellicense.html |
| Rapier (`@dimforge/rapier3d`, `-compat`) | 0.21.0 | Apache-2.0 | n/a | n/a | API: https://github.com/dimforge/rapier/blob/master/LICENSE, https://github.com/dimforge/rapier.js/blob/master/LICENSE |
| cannon-es | 0.20.0 | MIT | n/a | n/a | API: https://github.com/pmndrs/cannon-es/blob/master/LICENSE |
| Ammo.js | npm `ammo.js` 0.0.10 (no licence field; very old) | zlib | n/a | n/a | Read: https://github.com/kripken/ammo.js/blob/main/LICENSE |
| three-mesh-bvh | 0.9.18 | MIT | n/a | n/a | API: https://github.com/gkjohnson/three-mesh-bvh/blob/master/LICENSE |
| glTF-Transform (`@gltf-transform/core`, `cli`) | 4.5.1 | MIT | n/a | n/a | API: https://github.com/donmccurdy/glTF-Transform/blob/main/LICENSE.md |
| Khronos glTF Validator (`gltf-validator`) | 2.0.0-dev.3.10 (prerelease on npm) | Apache-2.0 | n/a | n/a | API: https://github.com/KhronosGroup/glTF-Validator/blob/main/LICENSE |
| Draco (`draco3d`) | 1.5.9 | Apache-2.0 | n/a | n/a | API: https://github.com/google/draco/blob/main/LICENSE |
| meshoptimizer | 1.3.0 | MIT | n/a | n/a | API: https://github.com/zeux/meshoptimizer/blob/master/LICENSE.md |
| KTX-Software (libktx, `toktx`) | n/a | Apache-2.0 for repo-unique files. Third-party parts are under licences listed in `LICENSES/`. **`external/etcdec/etcdec.cxx` is under an Ericsson licence (not open source)**; it can be excluded with `LIBKTX_FEATURE_ETC_UNPACK=NO`. | n/a | n/a | Read: https://github.com/KhronosGroup/KTX-Software/blob/main/LICENSE.md |
| Basis Universal | npm `basis_universal` 1.16.4-1 | Apache-2.0 | n/a | n/a | API: https://github.com/BinomialLLC/basis_universal/blob/master/LICENSE |
| Blender | not checked (PyPI `bpy` 5.2.3 is cp313-only) | Source: GPL-2.0-or-later; **binaries distributed under GPL-3.0-or-later**. Output (.blend, images, GLB) belongs to the user. **Published bpy scripts must be GPL-compatible.** | n/a | n/a | Read: https://github.com/blender/blender/blob/main/COPYING; https://www.blender.org/about/license/ |
| rembg | 2.0.87 (pure Python; `requires_python >=3.11,<4`) | MIT | "Model weights carry their own licenses". **Default model is now `bria-rmbg` (RMBG-2.0)**. Its HF licence is `bria-rmbg-2.0`, linking to CC BY-NC 4.0; the README says it "requires a paid agreement for commercial use". Other models (upstream repo licences): u2net, u2netp, u2net_human_seg and silueta (U-2-Net, Apache-2.0); isnet-general-use (DIS, Apache-2.0); birefnet-* (BiRefNet, MIT); sam (segment-anything, not verified, rate-limited); u2net_cloth_seg (levindabhi, not verified); isnet-anime (SkyTNT, not verified). | ONNX (rembg models); RMBG-2.0 also ships safetensors and pickle `pytorch_model.bin` | API: https://github.com/danielgatis/rembg/blob/main/LICENSE.txt; read: https://github.com/danielgatis/rembg/blob/main/README.md; https://huggingface.co/api/models/briaai/RMBG-2.0; read: https://github.com/xuebinqin/U-2-Net/blob/master/LICENSE, https://github.com/xuebinqin/DIS/blob/main/LICENSE.md, https://github.com/ZhengPeng7/BiRefNet/blob/main/LICENSE |

### Not verified

| Component | Reason |
|---|---|
| PIFu / PIFuHD family | Not in the A-7 priority list; no specific repo chosen yet. Left Unverified (Restricted). |
| Kiosk browser (Edge/Chrome EULA) | Product choice pending H3; EULA review belongs with A-3/A-6. Left Unverified. |
| Sysinternals Process Monitor | Optional; proprietary terms page not read. Left Unverified. |
| SMPL/SMPL-X weight file format | Download is behind a login; not inspected. Weight format stays "to confirm in B-2". |
| rembg models `sam`, `u2net_cloth_seg`, `isnet-anime` | GitHub API rate limit; upstream licences not read. Irrelevant if a verified-permissive model is pinned. |
| Bullet (under Ammo.js) | The bullet3 API returned NOASSERTION and the file was not read. Ammo.js's own LICENSE (zlib) was read. |
| Whether the `@mediapipe/tasks-vision` web build contains the metrics uploader | The ToS covers "MediaPipe Solutions" generally. The maintainer said telemetry "will roll out to all platforms". No primary statement for Web was found, and inspecting the package would need a download. |

## 2. Runtime network behaviour (documented; NOT TESTED)

| Component | What upstream says | Source |
|---|---|---|
| **MediaPipe Tasks (Python wheels)** | **Sends usage metrics to Google, with no opt-out.** Privacy Notice (last modified 2026-06-05): "MediaPipe Tasks APIs send metrics about the performance and utilization of the APIs in your app to Google". Input images and video stay on the device. "You are responsible for obtaining informed consent from your app users about Google's processing of MediaPipe metrics data." ToS (2026-04-07) lists: SDK usage/downloads, installs, session counts; inference counts and hardware metrics; "App ID and general characteristics of processed media (e.g., image, video)"; host system and version. GitHub issue #6291 (closed 2026-07-06): a Clearcut uploader (`portable_clearcut_uploader.cc`) connects to `play.googleapis.com` (216.239.x). 0.10.21 was reported clean; 0.10.35 was not. The maintainer said: "We are not adding an official API to disable this data collection". Suggested workarounds: build from source or block the host. Separately, legacy `mediapipe.solutions.pose` downloads lite/heavy `.tflite` from `storage.googleapis.com/mediapipe-assets/` if missing (`download_utils.download_oss_model`). The Tasks API loads from `model_asset_path` or `model_asset_buffer`. | https://developers.google.com/edge/mediapipe/solutions/privacy; https://developers.google.com/edge/mediapipe/legal/tos; https://github.com/google-ai-edge/mediapipe/issues/6291; https://github.com/google-ai-edge/mediapipe/blob/master/mediapipe/python/solutions/download_utils.py; …/solutions/pose.py; …/tasks/python/core/base_options.py |
| **ONNX Runtime** | "turned ON by default in the official builds". Windows apps and components use TraceLogging/ETW; other builds use the 1DS SDK. `ORT_DISABLE_TELEMETRY=1` disables 1DS but **not** legacy Windows TraceLogging. The API can suppress non-essential telemetry; a minimal initialisation event may be emitted before that call. Build flag `--no_telemetry`. The docs do not say whether the PyPI wheel counts as an "official build". | https://github.com/microsoft/onnxruntime/blob/main/docs/Privacy.md |
| rembg | Local ONNX models **auto-download on first use** from rembg GitHub releases into `~/.rembg/models` (`REMBG_HOME`, deprecated `U2NET_HOME`), with hash verification (`MODEL_CHECKSUM_DISABLED=1` turns it off). **Cloud backends `withoutbg` and `atlascloud` send images to third-party servers**; in server mode they need `--allow-remote-models`. | https://github.com/danielgatis/rembg/blob/main/README.md |
| TripoSR | `from_pretrained` downloads `config.yaml` and `model.ckpt` from the HF Hub unless given a local directory; `facebook/dino-vitb16` is fetched from the Hub by the config. | `tsr/system.py`, `config.yaml` (above) |
| Open3D | `open3d.data` datasets "will be downloaded automatically from the internet" to `~/open3d_data` (`OPEN3D_DATA_ROOT`). Core dependencies include dash, flask and werkzeug (web visualiser). | https://www.open3d.org/docs/release/tutorial/data/index.html; PyPI requires_dist |
| FastAPI | Hard dependency on `opentelemetry-api`. The API package alone is a no-op unless an SDK or exporter is configured; that is general OpenTelemetry behaviour, not verified for this version. | FastAPI pyproject.toml |
| Blender | "By default Blender does not access the internet". Online Access is a preference; `--offline-mode` locks it off. It is **not enforced** on add-ons. | Blender manual (add-ons/extensions pages), found via search |
| npm CLI | `update-notifier` default true (registry check). `ignore-scripts` default false, so SEC-19 must set it. | https://docs.npmjs.com/cli/v11/using-npm/config |
| pip-audit | Queries PyPI (default) or OSV with the audited package names and versions; no offline mode documented. | pip-audit README |
| Three.js, Vite, Vitest, Playwright (runtime), Ajv, Rapier, cannon-es, three-mesh-bvh, glTF-Transform, Draco, meshoptimizer, trimesh, NumPy, Starlette, Uvicorn, websockets, pytest, jsonschema, Ruff, uv, OpenCV | No telemetry or auto-download is documented in the sources read. This is **not** proof of absence; Phase E egress test required. | n/a |

## 3. Python 3.11 (CPython, Windows x64) wheel availability

| Package | Latest | Latest has cp311 win_amd64? | Newest release usable on 3.11/Win x64 |
|---|---|---|---|
| mediapipe | 1.2.2 | **yes** (`py3-none-win_amd64`, version-independent) | 1.2.2 (last clean-telemetry candidate per #6291: 0.10.21, cp311 wheel 2025-02-06) |
| opencv-python / -headless / -contrib | 5.0.0.93 | yes (`cp37-abi3-win_amd64`) | 5.0.0.93 |
| onnxruntime | 1.31.1 | yes | 1.31.1 |
| open3d | 0.20.0 | yes | 0.20.0 |
| pymeshlab | 2025.7.post1 | yes | 2025.7.post1 |
| trimesh | 5.2.0 | pure Python | 5.2.0 |
| rembg | 2.0.87 | pure Python (needs numpy>=2.3, scipy>=1.16.3, scikit-image 0.26) | 2.0.87 |
| torch (TripoSR, offline) | 2.15.0 | yes | 2.15.0 |
| **numpy** | 2.5.4 | **no** (`requires_python >=3.12`) | **2.4.6** |
| **scipy** | 1.18.1 | **no** (`>=3.12`) | **1.17.1** |
| scikit-image / pillow / matplotlib | 0.26.0 / 13.0.0 / 3.11.2 | yes | latest |
| websockets / pydantic-core / pyyaml / safetensors | 17.4 / 2.50.4 / 6.0.3 / 0.8.0 | yes | latest |
| fastapi, starlette, uvicorn, pydantic, pytest, pytest-asyncio, jsonschema, referencing, httpx, pip-tools, pip-audit, picklescan, modelscan | see section 1 | pure Python | latest |
| ruff, uv | see section 1 | yes (`py3-none-win_amd64`) | latest |
| bpy | 5.2.3 | **no** (cp313 only) | not needed: use the Blender CLI |
| open3d-cpu | 0.20.0 | **no** (Linux only) | use `open3d` |

All candidate packages install on CPython 3.11 / Windows x64 **today**. NumPy and SciPy have already dropped 3.11 from new releases, so 3.11 will soon stop receiving new scientific-stack releases. Every key package checked also has cp312 and cp313 win_amd64 wheels: open3d, onnxruntime, pymeshlab, torch, numpy, scipy, pydantic-core, websockets; opencv via abi3; mediapipe via py3-none.

## 4. Surprises

1. **MediaPipe collects usage metrics with no opt-out** (Python wheels confirmed by issue #6291; ToS covers all "MediaPipe Solutions"). This conflicts with PRIV-03 unless blocked or avoided. It also brings a ToS obligation to get informed consent from end users.
2. **ONNX Runtime telemetry is ON by default in official builds.** The environment variable does not disable the Windows TraceLogging path.
3. **rembg's default model is non-commercial** (RMBG-2.0, CC BY-NC 4.0 / paid licence), and rembg now includes **cloud backends that upload images**.
4. **TripoSR weights are pickle only** (`model.ckpt`), behind a gated download. Loading also pulls `facebook/dino-vitb16` (pickle `pytorch_model.bin`) from the Hub. `torch.load` is called without an explicit `weights_only`. torch >= 2.6 defaults to `weights_only=True`; that the checkpoint loads that way is untested.
5. **FastAPI now hard-depends on `opentelemetry-api`.**
6. **NumPy 2.5 / SciPy 1.18 dropped Python 3.11**; pin numpy 2.4.x / scipy 1.17.x on 3.11 or move to 3.12.
7. The register had **pip-tools as MIT; it is BSD-3-Clause**.
8. OpenCV wheels bundle **FFmpeg (LGPL-2.1)**, so notices must be kept in any redistribution. KTX-Software contains one **non-open-source Ericsson file** (excludable at build time).
9. The BlazePose model card lists "Applications requiring metric accurate depth" as out of scope, which supports CLAUDE.md rule 5 (measurements are estimates).
