"""E-1 canary (PRIV-01, PRIV-27, ADR-0008): a unique value that stands in for customer-derived data
must reach the client in memory, and must not appear in server output or in any file written during
the run. Uses fake camera and perception only; no webcam, no person, no real image."""
import json
import os
import random
import time
from pathlib import Path

import numpy as np
import pytest
from starlette.testclient import TestClient

from mirror_service import app as app_mod
from mirror_service import session as session_mod
from mirror_service.protocol import unpack_frame

ROOT = Path(__file__).resolve().parents[2]
SKIP_DIRS = {".venv", ".git", "node_modules", "__pycache__", ".pytest_cache", "dist"}
HOST = f"127.0.0.1:{app_mod.PORT}"
HEADERS = {"host": HOST, "origin": f"http://{HOST}"}
PROTOCOLS = ["vtm.v1", f"vtm.auth.{app_mod.TOKEN}"]


class FakeCamera:
    def __init__(self, index=0):
        self.error = None
        self._running = False

    def start(self):
        self._running = True

    def wait_newer(self, seq, timeout=1.0):
        time.sleep(0.02)
        return seq + 1, np.full((540, 960, 3), 128, np.uint8)

    def stop(self):
        self._running = False

    def is_running(self):
        return self._running


def make_canary_perception(canary_x):
    class CanaryPerception:
        calls = 0

        def __init__(self, *a, **k):
            pass

        def process(self, rgb, t):
            CanaryPerception.calls += 1
            pose = [[canary_x, 0.5, 0.0, 0.9]] + [[0.5, 0.5, 0.0, 0.9]] * 32
            return pose, [[0.0, 0.0, 0.0]] * 33, bytes(160 * 90)

        def close(self):
            pass

    return CanaryPerception


def recently_written(root, since, limit=20000):
    found = []
    for dp, dn, fn in os.walk(root):
        dn[:] = [d for d in dn if d not in SKIP_DIRS]
        for f in fn:
            p = os.path.join(dp, f)
            try:
                if os.path.getmtime(p) >= since:
                    found.append(p)
            except OSError:
                continue
            if len(found) >= limit:
                return found
    return found


def test_canary_reaches_client_but_not_logs_or_disk(monkeypatch, capsys, tmp_path):
    # 8 random digits as a float, e.g. 0.41829365: unique per run, unlikely to appear by chance.
    digits = f"{random.SystemRandom().randrange(10**7, 10**8)}"
    canary_text = f"0.{digits}"
    canary_x = float(canary_text)

    monkeypatch.setattr(app_mod, "Camera", FakeCamera)
    monkeypatch.setattr(app_mod, "Perception", make_canary_perception(canary_x))
    monkeypatch.setattr(session_mod, "PERSON_LOST_PROMPT_S", 60.0)
    monkeypatch.setattr(session_mod, "PERSON_LOST_END_S", 120.0)

    since = time.time() - 1  # files written from just before the run
    seen_in_memory = False
    with TestClient(app_mod.app, base_url=f"http://{HOST}").websocket_connect(
        "/ws", headers=HEADERS, subprotocols=PROTOCOLS
    ) as ws:
        ws.send_json({"type": "start", "noticeVersion": session_mod.NOTICE_VERSION})
        for _ in range(6):
            m = ws.receive()
            if m.get("bytes") is not None:
                header, _jpeg, _mask = unpack_frame(m["bytes"])
                if header["pose"] and abs(header["pose"][0][0] - canary_x) < 1e-9:
                    seen_in_memory = True
        ws.send_json({"type": "end"})
        for _ in range(50):
            m = ws.receive()
            if m.get("text") is not None and json.loads(m["text"]).get("event") == "session_ended":
                break

    # Sanity: the canary really travelled to the client (so a leak would be detectable).
    assert seen_in_memory, "canary did not reach the client; test would prove nothing"

    out = capsys.readouterr()
    assert canary_text not in out.out and canary_text not in out.err, "canary in server output"

    leaks = []
    for p in recently_written(ROOT, since) + recently_written(Path(os.environ.get("TEMP", tmp_path)), since, limit=2000):
        try:
            if canary_text.encode() in Path(p).read_bytes():
                leaks.append(p)
        except OSError:
            continue
    assert not leaks, f"canary written to disk: {leaks[:5]}"


def test_canary_scan_detects_a_planted_leak(tmp_path):
    """Mutation check: the disk scan used above must find a canary that really was written."""
    since = time.time() - 1
    canary_text = f"0.{random.SystemRandom().randrange(10**7, 10**8)}"
    planted = tmp_path / "planted.log"
    planted.write_text(f"header pose x={canary_text}\n", encoding="utf-8")
    hits = [p for p in recently_written(tmp_path, since) if canary_text.encode() in Path(p).read_bytes()]
    assert str(planted) in hits
