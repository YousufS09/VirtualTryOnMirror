"""Perception warm-up (overview § 5) and best-effort zeroing (PRIV-23). Fakes only; no camera."""
import numpy as np
from starlette.testclient import TestClient

from mirror_service import app as app_mod
from mirror_service import session as session_mod
from mirror_service.camera import Camera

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
        return seq + 1, np.full((54, 96, 3), 128, np.uint8)

    def stop(self):
        self._running = False

    def is_running(self):
        return self._running


class CountingPerception:
    created = []
    used = []

    def __init__(self, *a, **k):
        CountingPerception.created.append(self)

    def process(self, rgb, t):
        if not CountingPerception.used or CountingPerception.used[-1] is not self:
            CountingPerception.used.append(self)
        return None, None, b""

    def close(self):
        pass


def one_session():
    with TestClient(app_mod.app, base_url=f"http://{HOST}").websocket_connect(
        "/ws", headers=HEADERS, subprotocols=PROTOCOLS
    ) as ws:
        ws.send_json({"type": "start", "noticeVersion": session_mod.NOTICE_VERSION})
        assert ws.receive().get("bytes") is not None
        ws.send_json({"type": "end"})
        for _ in range(50):
            m = ws.receive()
            if m.get("text") and "session_ended" in m["text"]:
                break


def test_prewarmed_instance_is_used_and_never_reused(monkeypatch):
    monkeypatch.setattr(app_mod, "Camera", FakeCamera)
    monkeypatch.setattr(app_mod, "Perception", CountingPerception)
    CountingPerception.created.clear()
    CountingPerception.used.clear()
    monkeypatch.setattr(app_mod, "_warm", None)
    app_mod.prewarm_perception()  # as at service start
    app_mod._warm[1].result(timeout=5)
    first = CountingPerception.created[0]
    one_session()
    one_session()
    assert CountingPerception.used[0] is first  # session 1 used the instance built at start
    assert len(CountingPerception.used) == 2
    assert CountingPerception.used[0] is not CountingPerception.used[1]  # fresh instance per session


def test_camera_stop_zeroes_last_frame():
    cam = Camera(index=0)
    frame = np.full((4, 4, 3), 200, np.uint8)
    cam._frame = frame
    cam.stop()
    assert cam._frame is None
    assert not frame.any()
