"""E-2 (partial): what the real mirror service connects to and writes during one session.

Starts the service from backend/ with the project venv, opens one WebSocket session (start -> a few
messages -> end), samples the service's TCP connections with netstat every 0.5 s, and lists new files
written under the repo and the user temp folder during the run.

No webcam is available here, so the camera path is the camera_error path; MediaPipe is still loaded
when the session starts. No personal data is used. The token is read from the service's stdout in
memory and is not written to disk.

Run with the backend venv from the repo root:
    backend/.venv/Scripts/python.exe evidence/2026-12-02-e2-egress/egress_check.py
"""
import json
import os
import re
import subprocess
import sys
import time
from pathlib import Path

from websockets.sync.client import connect

ROOT = Path(__file__).resolve().parents[2]
BACKEND = ROOT / "backend"
PY = BACKEND / ".venv" / "Scripts" / "python.exe"
PORT = 8765
OUT = Path(__file__).resolve().parent / "egress-summary.json"


def netstat_for(pid):
    """TCP rows owned by the service: the launcher PID and any PID that owns a socket on the service port
    (the venv launcher may spawn a child that does the actual work)."""
    out = subprocess.run(["netstat", "-ano", "-p", "TCP"], capture_output=True, text=True).stdout
    rows = []
    for line in out.splitlines():
        parts = line.split()
        if len(parts) != 5 or parts[0] != "TCP":
            continue
        local, remote, state, owner = parts[1], parts[2], parts[3], parts[4]
        if owner == str(pid) or local.endswith(f":{PORT}") or remote.endswith(f":{PORT}"):
            rows.append({"owner": owner, "local": local, "remote": remote, "state": state})
    return rows


def snapshot(dirs):
    files = set()
    for d in dirs:
        for dp, _dn, fn in os.walk(d):
            if any(x in dp for x in (".venv", "node_modules", "__pycache__", ".git", "evidence")):
                continue
            for f in fn:
                files.add(os.path.join(dp, f))
    return files


def main():
    before_repo = snapshot([ROOT])
    before_tmp = snapshot([os.environ.get("TEMP", "/tmp")])
    env = dict(os.environ, PYTHONUNBUFFERED="1")
    proc = subprocess.Popen([str(PY), "-m", "mirror_service.app"], cwd=BACKEND, env=env,
                            stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
    token = None
    deadline = time.time() + 30
    while time.time() < deadline and token is None:
        line = proc.stdout.readline()
        m = re.search(r"#t=([A-Za-z0-9_-]{43,})", line or "")
        if m:
            token = m.group(1)
    if token is None:
        proc.kill()
        sys.exit("service did not print its start URL")

    samples = []
    stop = {"flag": False}
    messages = []
    try:
        url = f"ws://127.0.0.1:{PORT}/ws"
        with connect(url, subprotocols=["vtm.v1", f"vtm.auth.{token}"],
                     origin=f"http://127.0.0.1:{PORT}", open_timeout=10, close_timeout=5) as ws:
            ws.send(json.dumps({"type": "start", "noticeVersion": "2026-11-30-1"}))
            t_end = time.time() + 6
            while time.time() < t_end:
                samples.append({"t": round(time.time(), 2), "conns": netstat_for(proc.pid)})
                try:
                    msg = ws.recv(timeout=0.5)
                except TimeoutError:
                    continue
                if isinstance(msg, str):
                    messages.append(json.loads(msg))
                    if "error" in messages[-1]:
                        break
            ws.send(json.dumps({"type": "end"}))
            for _ in range(20):
                try:
                    msg = ws.recv(timeout=2)
                except TimeoutError:
                    break
                if isinstance(msg, str):
                    messages.append(json.loads(msg))
                    if messages[-1].get("event") == "session_ended":
                        break
    finally:
        proc.terminate()
        try:
            proc.wait(timeout=10)
        except subprocess.TimeoutExpired:
            proc.kill()

    remotes = sorted({c["remote"] for s in samples for c in s["conns"]})
    external = [r for r in remotes if not r.startswith(("127.0.0.1:", "[::1]:", "0.0.0.0:", "*:"))]
    new_repo = sorted(p for p in snapshot([ROOT]) - before_repo)
    new_tmp = sorted(p for p in snapshot([os.environ.get("TEMP", "/tmp")]) - before_tmp)
    summary = {
        "service_pid_samples": len(samples),
        "remote_endpoints_seen": remotes,
        "external_remote_endpoints": external,
        "server_messages": [m.get("event") or m.get("error") or "frame" for m in messages],
        "new_files_in_repo_outside_evidence": new_repo,
        "new_files_in_temp": [str(Path(p).name) for p in new_tmp][:50],
        "new_files_in_temp_count": len(new_tmp),
    }
    OUT.write_text(json.dumps(summary, indent=1), encoding="utf-8")
    print(json.dumps(summary, indent=1))


if __name__ == "__main__":
    main()
