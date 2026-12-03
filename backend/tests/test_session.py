"""C-5 session timers (PRIV-10, PRIV-12, PRIV-15, PRIV-17 subset) and the start/end flow.
Uses a fake clock and a fake camera and perception, so no real camera or person is involved."""
import time

import numpy as np
import pytest
from starlette.testclient import TestClient

from mirror_service import app as app_mod
from mirror_service.session import (
    MAX_SESSION_S,
    MAX_WARNING_S,
    NOTICE_VERSION,
    PERSON_LOST_END_S,
    PERSON_LOST_PROMPT_S,
    START_TIMEOUT_S,
    Session,
)


class Clock:
    def __init__(self):
        self.t = 1000.0

    def __call__(self):
        return self.t

    def advance(self, s):
        self.t += s


# ---- timer logic -------------------------------------------------------------------------------

def test_start_requires_current_notice_version_and_only_once():
    c = Clock()
    s = Session(clock=c)
    assert not s.accept_start("old-version")
    assert not s.accept_start(None)
    assert s.accept_start(NOTICE_VERSION)
    assert not s.accept_start(NOTICE_VERSION)  # second start refused


def test_start_timeout_only_before_start():
    c = Clock()
    s = Session(clock=c)
    c.advance(START_TIMEOUT_S + 1)
    assert s.start_expired()
    s2 = Session(clock=c)
    s2.accept_start(NOTICE_VERSION)
    c.advance(START_TIMEOUT_S + 1)
    assert not s2.start_expired()


def test_no_events_before_start():
    c = Clock()
    s = Session(clock=c)
    s.observe_person(False)
    c.advance(MAX_SESSION_S + 1)
    assert s.events() == []


def test_person_lost_prompt_then_idle_end():
    c = Clock()
    s = Session(clock=c)
    s.accept_start(NOTICE_VERSION)
    s.observe_person(False)
    c.advance(PERSON_LOST_PROMPT_S + 0.1)
    assert s.events() == ["person_lost"]
    assert s.events() == []  # prompt reported once
    c.advance(PERSON_LOST_END_S - PERSON_LOST_PROMPT_S)
    assert s.events() == ["idle_timeout"]


def test_person_returns_cancels_prompt():
    c = Clock()
    s = Session(clock=c)
    s.accept_start(NOTICE_VERSION)
    s.observe_person(False)
    c.advance(PERSON_LOST_PROMPT_S + 0.1)
    assert s.events() == ["person_lost"]
    s.observe_person(True)
    c.advance(PERSON_LOST_END_S * 2)
    assert s.events() == []


def test_continue_restarts_lost_window():
    c = Clock()
    s = Session(clock=c)
    s.accept_start(NOTICE_VERSION)
    s.observe_person(False)
    c.advance(PERSON_LOST_PROMPT_S + 0.1)
    assert s.events() == ["person_lost"]
    c.advance(PERSON_LOST_END_S - 1 - (PERSON_LOST_PROMPT_S + 0.1))  # 29 s absent in total
    assert "idle_timeout" not in s.events()
    s.on_continue()  # user taps Continue: the 30 s window restarts
    c.advance(PERSON_LOST_END_S - 1)
    events = s.events()
    assert "idle_timeout" not in events  # restarted window has not run out
    assert events == ["person_lost"]  # prompt shows again after 10 s without a person


def test_max_warning_then_max_duration():
    c = Clock()
    s = Session(clock=c)
    s.accept_start(NOTICE_VERSION)
    s.observe_person(True)
    c.advance(MAX_WARNING_S + 1)
    s.on_touch()  # someone is interacting, so R3 does not end the session first
    assert s.events() == ["max_warning"]
    c.advance(MAX_SESSION_S - MAX_WARNING_S)
    s.on_touch()
    assert s.events() == ["max_duration"]


# ---- WebSocket flow with fakes -----------------------------------------------------------------

class FakeCamera:
    instances = []

    def __init__(self, index=0):
        self.error = None
        self._seq = 0
        self._running = False
        FakeCamera.instances.append(self)

    def start(self):
        self._running = True

    def wait_newer(self, seq, timeout=1.0):
        time.sleep(0.02)
        return seq + 1, np.full((540, 960, 3), 128, np.uint8)

    def stop(self):
        self._running = False

    def is_running(self):
        return self._running


class FakePerception:
    def __init__(self, *a, **k):
        self.closed = False

    def process(self, rgb, t):
        return None, None, b""  # no person

    def close(self):
        self.closed = True


@pytest.fixture
def fake_stack(monkeypatch):
    FakeCamera.instances.clear()
    monkeypatch.setattr(app_mod, "Camera", FakeCamera)
    monkeypatch.setattr(app_mod, "Perception", FakePerception)
    return FakeCamera


CLIENT = TestClient(app_mod.app, base_url=f"http://127.0.0.1:{app_mod.PORT}")
HEADERS = {"host": f"127.0.0.1:{app_mod.PORT}", "origin": f"http://127.0.0.1:{app_mod.PORT}"}
PROTOCOLS = ["vtm.v1", f"vtm.auth.{app_mod.TOKEN}"]


def _next_text(ws, limit=200):
    for _ in range(limit):
        m = ws.receive()
        if m.get("text") is not None:
            import json
            return json.loads(m["text"])
    raise AssertionError("no text message")


def test_wrong_notice_closes_before_camera(fake_stack):
    with CLIENT.websocket_connect("/ws", headers=HEADERS, subprotocols=PROTOCOLS) as ws:
        ws.send_json({"type": "start", "noticeVersion": "wrong"})
        msg = ws.receive()
    assert msg["type"] == "websocket.close" and msg["code"] == 1008
    assert camera_running_count(fake_stack) == 0


def camera_running_count(cls):
    return sum(1 for c in cls.instances if c._running)


def test_start_then_end_returns_receipt_and_stops_camera(fake_stack):
    with CLIENT.websocket_connect("/ws", headers=HEADERS, subprotocols=PROTOCOLS) as ws:
        ws.send_json({"type": "start", "noticeVersion": NOTICE_VERSION})
        # at least one frame arrives while the session runs
        frame = ws.receive()
        assert frame.get("bytes") is not None
        ws.send_json({"type": "end"})
        ended = _next_text(ws)
    assert ended["event"] == "session_ended"
    assert ended["reason"] == "user_ended"
    assert ended["receipt"] == {
        "scope": "mirror-service",
        "reason": "user_ended",
        "categories": ["frames", "landmarks", "masks"],
        "verified": True,
    }
    assert all(not c.is_running() for c in fake_stack.instances)


# ---- R3 touch-idle -----------------------------------------------------------------------------
from mirror_service.session import TOUCH_IDLE_S, TOUCH_PROMPT_S  # noqa: E402


def test_touch_idle_prompt_then_end_while_person_present():
    c = Clock()
    s = Session(clock=c)
    s.accept_start(NOTICE_VERSION)
    s.observe_person(True)
    c.advance(TOUCH_IDLE_S + 0.1)
    assert s.events() == ["still_there"]
    assert s.events() == []  # reported once
    c.advance(TOUCH_PROMPT_S)
    assert s.events() == ["idle_timeout"]


def test_touch_resets_r3_window():
    c = Clock()
    s = Session(clock=c)
    s.accept_start(NOTICE_VERSION)
    s.observe_person(True)
    c.advance(TOUCH_IDLE_S - 1)
    s.on_touch()
    c.advance(TOUCH_IDLE_S - 1)
    assert s.events() == []


def test_continue_answers_still_there_prompt():
    c = Clock()
    s = Session(clock=c)
    s.accept_start(NOTICE_VERSION)
    s.observe_person(True)
    c.advance(TOUCH_IDLE_S + 0.1)
    assert s.events() == ["still_there"]
    s.on_continue()
    c.advance(TOUCH_PROMPT_S + 1)
    assert s.events() == []


def test_r3_does_not_apply_while_no_person():
    c = Clock()
    s = Session(clock=c)
    s.accept_start(NOTICE_VERSION)
    s.observe_person(False)
    s.on_continue()  # keep R2/R4 from ending it during this check
    c.advance(TOUCH_IDLE_S + TOUCH_PROMPT_S + 1)
    assert "still_there" not in s.events()


def test_client_disconnect_mid_session_purges(fake_stack):
    """PRIV-22 (browser crash or reload): the stream drops without End; the service still stops the camera."""
    with CLIENT.websocket_connect("/ws", headers=HEADERS, subprotocols=PROTOCOLS) as ws:
        ws.send_json({"type": "start", "noticeVersion": NOTICE_VERSION})
        assert ws.receive().get("bytes") is not None
        # leave without sending end: simulates a browser crash
    deadline = time.time() + 5
    while time.time() < deadline and any(c.is_running() for c in fake_stack.instances):
        time.sleep(0.05)
    assert fake_stack.instances and all(not c.is_running() for c in fake_stack.instances)
