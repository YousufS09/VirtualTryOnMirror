# Evidence: perception warm-up, best-effort zeroing, canary mutation check (2026-12-03)

Changes:
- `backend/mirror_service/app.py`: the pose model is built at service start in a background thread (`prewarm_perception`). Each session takes one fresh instance and the next one is built in the background. A used instance is never reused, so no MediaPipe tracking state passes from one person's session to the next. Matches overview § 5 ("models load before a session").
- PRIV-23 (best effort): per-frame RGB copy and JPEG buffer are zero-filled after send; the camera's last frame is zero-filled on stop. Python `bytes` (mask, packed message) cannot be zeroed; freed memory and paged-out copies are not guaranteed to be overwritten.
- E-1: mutation check; the canary disk scan finds a canary that was deliberately written.

Tests: `cd backend && .venv/Scripts/python.exe -m pytest -q` → 44 passed, exit 0 ([backend-pytest.log](backend-pytest.log)). New: `tests/test_warmup_and_zeroing.py` (warm instance used by session 1, fresh instance for session 2; camera stop zeroes the frame), `test_canary_scan_detects_a_planted_leak`.

Live: service started, `GET /health` → 200 with warm-up running, then stopped.

NOT TESTED: session-start time with the real model and a real camera; memory with two instances alive during the hand-over (one in use, one warming).
