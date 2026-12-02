# Evidence: E-1 canary test (2026-12-02)

Test: `backend/tests/test_canary.py`. A random 8-digit value (e.g. `0.41829365`) is put into the fake pose of one session, standing in for customer-derived data.

Checks:
1. Sanity: the value reaches the client in the frame header (so a leak would be detectable).
2. The value is not in the service's stdout or stderr.
3. The value is not in any file written during the run under the repo (excluding `.venv`, `.git`, `node_modules`, caches, `dist`) or in the temp folder (first 2000 recent files).

Command: `cd backend && .venv/Scripts/python.exe -m pytest -q` → 41 passed, exit 0 ([backend-pytest.log](backend-pytest.log)).

## Not covered (NOT TESTED)
- Browser profile and browser storage scan after a real session (PRIV-24 E2E); only the static source scan exists.
- Real camera frames and real MediaPipe output.
- A mutation check (deliberately leaking the canary to prove the scan catches it) was not run.
- Files written outside the repo and temp folder (e.g. Windows page file, crash dumps, PRIV-32).
