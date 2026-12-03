# Evidence: receipt verification and disconnect purge (2026-12-03)

- PRIV-18 (simplified): the receipt `verified` is true only when the camera thread has stopped **and** perception is closed (`Perception.closed`).
- PRIV-22 (browser crash or reload): new test `test_client_disconnect_mid_session_purges` drops the stream without End; the service stops the camera.

Command: `cd backend && .venv/Scripts/python.exe -m pytest -q` -> 51 passed, exit 0 ([backend-pytest.log](backend-pytest.log)).

NOT TESTED: a real service process killed mid-session and restarted (browser side R6 is implemented, not tested in a browser).
