# B-1 perception spike

Throw-away Phase B experiment (task B-1). It compares MediaPipe perception (pose, hands, person segmentation) in a **local Python process** against **`@mediapipe/tasks-vision` in a browser Web Worker**, plus one permissively licensed alternative (**RTMO** via ONNX Runtime). The results feed [ADR-0009](../../docs/architecture/decisions/0009-perception-stack-and-placement.md) and the ADR-0001 overturn rule.

Evidence: [evidence/2026-11-09-b1-perception/](../../evidence/2026-11-09-b1-perception/README.md).

## People's data
Live webcam input is processed **in memory only**. Frames, landmarks and masks are never written to disk, logs or evidence ([ADR-0008](../../docs/architecture/decisions/0008-no-storage-of-peoples-data.md)). Both runners write only aggregate numbers (latency percentiles, rates, CPU/RAM, jitter and dropout statistics), and both refuse to write a result that contains landmark-like keys or numeric series (`assert_aggregate_only` in `py/common.py`, `assertAggregate` in `web/run-bench.mjs`). No Playwright trace, screenshot or video is ever taken. During live browser runs, outbound requests from the page are aborted and only recorded.

## Layout
| Path | What |
|---|---|
| `py/common.py` | Fixture motion source, webcam source, statistics, jitter/dropout accumulator, CPU/RAM sampler, in-process network watcher, `.bench-lock` helper, evidence writer with privacy guard |
| `py/pipelines.py` | `MediaPipePipeline` (Pose/Hand Landmarker, Image Segmenter; VIDEO mode) and `RtmoPipeline` (RTMO-s/-t ONNX) |
| `py/bench.py` | Python benchmark CLI (fixture or live; one JSON per run) |
| `py/camera_smoke.py` | Opens the webcam, reads 60 frames, keeps only the capture settings |
| `py/test_spike.py` | pytest: metric correctness, pipeline correctness on fixtures, failure cases, privacy guard |
| `web/server.mjs` | Static server on 127.0.0.1 (self-hosted WASM, models, fixtures; COOP/COEP) |
| `web/public/worker.mjs` | tasks-vision in a classic Web Worker (CPU or GPU delegate) |
| `web/public/main.mjs` | Page: frame source, one frame in flight, rAF render-rate proxy, in-memory aggregation |
| `web/run-bench.mjs` | Runner: installed Edge/Chrome via `playwright-core`, CPU/RAM/GPU sampling, request log |
| `run_fixture_benchmarks.sh` | Tests + all unattended timed runs on fixtures (2 repeats), lock held for the whole batch |
| `attended_run.sh` | Three attended live-camera runs, one command each (need a consenting person) |
| `py/summarize.py` | Tables from the evidence JSONs, the ADR-0001 overturn rule, the endpoint list |
| `models/`, `fixtures/` | Downloaded files (git-ignored); SHA-256 in the technology register and in evidence |

## Install (Git Bash, from the repository root)
```bash
export UV_PYTHON_INSTALL_DIR="$PWD/.tools/python" UV_CACHE_DIR="$PWD/.tools/uv-cache"
uv venv --python 3.12 spikes/b-1-perception/.venv
uv pip install --python spikes/b-1-perception/.venv/Scripts/python.exe -r spikes/b-1-perception/py/requirements.lock.txt
# (mediapipe depends on opencv-contrib-python; do not also install opencv-python-headless: both provide cv2)

cd spikes/b-1-perception/web    # contains .npmrc with ignore-scripts=true
npm ci                           # @mediapipe/tasks-vision 1.2.2, playwright-core 1.65.0 (no browser download)
cd ../../..
```

Models (Apache-2.0; hashes in [model-sha256.txt](../../evidence/2026-11-09-b1-perception/model-sha256.txt)):
```bash
cd spikes/b-1-perception/models
B=https://storage.googleapis.com/mediapipe-models
curl -sSfLO $B/pose_landmarker/pose_landmarker_lite/float16/1/pose_landmarker_lite.task
curl -sSfLO $B/pose_landmarker/pose_landmarker_full/float16/1/pose_landmarker_full.task
curl -sSfLO $B/pose_landmarker/pose_landmarker_heavy/float16/1/pose_landmarker_heavy.task
curl -sSfLO $B/hand_landmarker/hand_landmarker/float16/1/hand_landmarker.task
curl -sSfLO $B/image_segmenter/selfie_segmenter/float16/latest/selfie_segmenter.tflite
curl -sSfLO $B/image_segmenter/selfie_segmenter_landscape/float16/latest/selfie_segmenter_landscape.tflite
mkdir -p rtmo-s rtmo-t
curl -sSfL -o rtmo-s/rtmo-s.zip https://download.openmmlab.com/mmpose/v1/projects/rtmo/onnx_sdk/rtmo-s_8xb32-600e_body7-640x640-dac2bf74_20231211.zip
curl -sSfL -o rtmo-t/rtmo-t.zip https://download.openmmlab.com/mmpose/v1/projects/rtmo/onnx_sdk/rtmo-t_8xb32-600e_body7-416x416-f48f75cb_20231219.zip
(cd rtmo-s && unzip -o rtmo-s.zip) && (cd rtmo-t && unzip -o rtmo-t.zip)
sha256sum -c ../../../evidence/2026-11-09-b1-perception/model-sha256.txt
```

Fixtures (US Government works, public domain, NASA / Robert Markowitz, via Wikimedia Commons; hashes in [fixture-sha256.txt](../../evidence/2026-11-09-b1-perception/fixture-sha256.txt)):
```bash
cd spikes/b-1-perception/fixtures
curl -sSfL -A "vtom-b1-spike/0.1" -o nasa_meir_full_length.jpg "https://thumb.wikimedia.org/wikipedia/commons/thumb/6/64/Jessica_Meir_full_length_portrait_%281%29.jpg/1920px-Jessica_Meir_full_length_portrait_%281%29.jpg"
curl -sSfL -A "vtom-b1-spike/0.1" -o nasa_chari_full_length.jpg "https://thumb.wikimedia.org/wikipedia/commons/thumb/7/7a/Raja_Chari%2C_official_portrait_%282021%29_full_length.jpg/1920px-Raja_Chari%2C_official_portrait_%282021%29_full_length.jpg"
```
Sources: [File:Jessica Meir full length portrait (1).jpg](https://commons.wikimedia.org/wiki/File:Jessica_Meir_full_length_portrait_(1).jpg), [File:Raja Chari, official portrait (2021) full length.jpg](https://commons.wikimedia.org/wiki/File:Raja_Chari,_official_portrait_(2021)_full_length.jpg). These are third-party licensed images, not data captured by the project; they are not copied into evidence.

## Test (no lock needed: untimed)
```bash
cd spikes/b-1-perception/py && ../.venv/Scripts/python.exe -m pytest -q -p no:cacheprovider test_spike.py
```

## Run
Unattended timed benchmarks on fixtures. The script takes `.bench-lock` once for the whole batch (tests included) and each timed run records a 10 s system-CPU baseline first; above 30 % the run proceeds and is flagged. About 20 minutes:
```bash
bash spikes/b-1-perception/run_fixture_benchmarks.sh      # DURATION=30, REPEATS=2 by default
```
Camera smoke test (lock taken inside; keeps only resolution/fps):
```bash
spikes/b-1-perception/.venv/Scripts/python.exe spikes/b-1-perception/py/camera_smoke.py
```
Attended live runs (need one consenting person; each takes the lock itself; about 1.5 minutes each including the CPU baseline and countdown; 60 s measured: 20 s still, 40 s moving):
```bash
bash spikes/b-1-perception/attended_run.sh 1   # Python MediaPipe pose full + hands + segmentation (CPU)
bash spikes/b-1-perception/attended_run.sh 2   # Browser tasks-vision Worker, GPU delegate (RTX 3050), same tasks
bash spikes/b-1-perception/attended_run.sh 3   # Python RTMO-t (alternative, ONNX Runtime CPU)
```
Single runs, for example:
```bash
spikes/b-1-perception/.venv/Scripts/python.exe spikes/b-1-perception/py/bench.py --label my-run --pipeline mp --pose full --hands --seg selfie_segmenter --duration 30
(cd spikes/b-1-perception/web && node run-bench.mjs --label my-web --source fixture --duration 30 --high-perf-gpu --configs "GPU:full+hands+seg")
```

## What the metrics mean
- **Latency** (`latencyMs`): per-stage durations in the producing process. Python `total` = BGR→RGB + `mp.Image` + all tasks. Browser `total` = all tasks inside the worker; `pageTotal` adds `createImageBitmap` and the worker round trip.
- **Throughput**: frames processed per second with one frame in flight (fixture frames are produced as fast as the pipeline takes them).
- **CPU %**: process CPU time / wall time (Python: own process; browser: every process of the run's profile). "% of one core" can exceed 100.
- **Fixture jitter**: the fixture photo moves by a known similarity transform. Undoing it leaves model jitter plus any smoothing lag. The lag (in frames of the fixture's 30 fps clock) that best explains the output is reported, and the residual std at that lag is the jitter.
- **Live jitter**: RMS second difference of each core joint over consecutive frames, and positional std in the first 20 s "stand still" phase. Both are reported in pixels and as % of torso length (median shoulder-mid to hip-mid distance).
- **Dropout**: share of frames with no person, and share of the 12 core joints below the confidence threshold (MediaPipe visibility < 0.5; RTMO score < 0.3).
- **Network**: Python: the process's own non-loopback sockets sampled every 0.25 s. Browser: every non-loopback request made by the page or its workers (Playwright routing).

## Known limits
- The fixture motion is synthetic (a still photo translated and scaled). It measures model latency and jitter, not accuracy on real motion or loose clothing.
- The browser render-rate number is a proxy (2D canvas draw per rAF), not the Three.js renderer (B-4).
- Runs between 2026-11-09 12:50 and 14:32 were contaminated by other spikes' unlocked work and were discarded (runs 1 and 2); run 3 was cut off. Only the 2026-11-12 batch is used. The human's own browsers keep the baseline near 40 %, so results carry a flagged baseline.
- MediaPipe handedness labels assume a mirrored image. On the unmirrored camera frame they must be swapped to match the contract's anatomical sides (not needed for these metrics).
