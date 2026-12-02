# Evidence: E-2 egress check, partial (2026-12-02)

Script: [egress_check.py](egress_check.py). Starts the real mirror service, opens one session (start, messages, end), samples the service's TCP sockets with `netstat -ano` every 0.5 s, and lists new files under the repo and the temp folder.

Command (repo root): `backend/.venv/Scripts/python.exe evidence/2026-12-02-e2-egress/egress_check.py` → exit 0. Summary: [egress-summary.json](egress-summary.json).

## Result (one run)
- Service sockets seen: loopback only (`127.0.0.1:8765` and the client's loopback ports). External remote endpoints: **none**.
- Server messages: `session_ended`. No webcam here, so the session took the camera-error path. MediaPipe was loaded when the session started; no frames were processed.
- New files: none in the repo outside evidence; none in the temp folder during the run.

## Not covered (NOT TESTED)
- Packet capture on all interfaces (PRIV-34 requires it, with firewall blocking). `netstat` sampling can miss short connections.
- Real frame processing: no camera here, so MediaPipe ran no inference. MediaPipe's documented usage-metrics upload (technology register, G36) was **not observed in this run**, and is not ruled out either.
- Browser-side traffic (kiosk policy, C-3).
- Only one session on one machine.
