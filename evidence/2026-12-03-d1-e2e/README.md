# Evidence: end-to-end run in headless Chrome with a fixture camera (2026-12-03)

Purpose: check the real app (service + built frontend) through a whole session without a webcam or a person.

Setup: `MIRROR_FIXTURE_IMAGE` makes the service serve the public-domain NASA fixture (`tests/fixtures/nasa_chari_full_length.jpg`) as a still ~30 fps camera (`FixtureCamera`, **test/dev only**; the webcam is the default and a test checks that). [run_e2e.py](run_e2e.py) starts the service, opens the printed link in headless Chrome (`--headless=new`, SwiftShader software WebGL, throwaway profile deleted afterwards), drives it through the Chrome DevTools Protocol, and takes screenshots.

Command (repo root): `backend/.venv/Scripts/python.exe evidence/2026-12-03-d1-e2e/run_e2e.py` → exit 0. Report: [e2e-report.json](e2e-report.json).

| Check | Result |
|---|---|
| Notice shown, Start enabled before any connection | yes ([01-attract.png](01-attract.png)) |
| Token removed from the address bar after load | yes |
| Start → session bar ("Body analysis running", End & delete) | yes ([02-session.png](02-session.png)) |
| 3D garment on the body, men's T-shirt, contrasting fabric | yes ([02b-session-men-red.png](02b-session-men-red.png)) |
| Women's fitted top after a cut change | yes ([02c-session-women.png](02c-session-women.png)) |
| End & delete → "Your session has ended and your data has been deleted from this mirror." | yes ([03-ended.png](03-ended.png)) |
| `localStorage.length`, `sessionStorage.length` after the session | 0, 0 |
| Status line, software WebGL ([run_e2e.py](run_e2e.py)) | 7–10 fps, perception 78–99 ms |
| Status line, GPU WebGL via ANGLE D3D11 ([run_e2e_gpu.py](run_e2e_gpu.py), [gpu-run/](gpu-run/)) | **21–24 fps**, perception 31–44 ms |

Visual observations: the garment wraps the torso and sleeves, follows the suit's width (silhouette fit) and keeps a neckline; the women's top is shorter and narrower at the waist. The hem is drawn over the helmet held in front of the body: only arms occlude the garment, not held objects. The fixture is a still image, so cloth motion is not exercised here (the cloth unit tests cover motion).

Frame rate: 21–24 fps with GPU WebGL in headless Chrome on the laptop (on mains); 7–10 fps with software WebGL. The fixture camera paces frames like a real capture thread (a new frame every 33 ms, no extra wait); an earlier version slept a full period per frame and capped the rate at 12–13 fps. Perception runs on the CPU in the service (MediaPipe Python has no GPU delegate on Windows, B-1). NOT TESTED: normal (headed) Chrome, real webcam, a real person moving.

Backend tests with the fixture camera: `cd backend && .venv/Scripts/python.exe -m pytest -q` → 54 passed.
