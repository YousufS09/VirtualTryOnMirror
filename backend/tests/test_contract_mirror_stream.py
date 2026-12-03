"""C-0 contract check: the messages the Phase C service really sends and accepts must match
contracts/mirror-stream.schema.json (ADR-0013 option A). Uses a fake camera and fake perception
(synthetic frames and pose; no webcam, no person, nothing written to disk)."""
import json
from pathlib import Path

import numpy as np
import pytest
from jsonschema import Draft202012Validator
from starlette.testclient import TestClient

from mirror_service import app as app_mod
from mirror_service import session as session_mod
from mirror_service.protocol import unpack_frame

SCHEMA_PATH = Path(__file__).resolve().parents[2] / "contracts" / "mirror-stream.schema.json"
SCHEMA = json.loads(SCHEMA_PATH.read_text(encoding="utf-8"))
DEFS = SCHEMA["$defs"]
Draft202012Validator.check_schema(SCHEMA)

KIND_TO_DEF = {"frame_header": "frameHeader", "server_text": "serverMessage", "client_text": "clientMessage"}


def validator_for(def_name):
    # Wrapper carries the $defs so the internal $ref resolve.
    return Draft202012Validator({"$ref": f"#/$defs/{def_name}", "$defs": DEFS})


def errors_for(kind, body):
    return list(validator_for(KIND_TO_DEF[kind]).iter_errors(body))


SYNTH_POSE = [[0.5, 0.5, 0.0, 0.9] for _ in range(33)]
SYNTH_WORLD = [[0.0, 0.0, 0.0] for _ in range(33)]
HOST = f"127.0.0.1:{app_mod.PORT}"
HEADERS = {"host": HOST, "origin": f"http://{HOST}"}
PROTOCOLS = ["vtm.v1", f"vtm.auth.{app_mod.TOKEN}"]


class FakeCamera:
    fail = False

    def __init__(self, index=0):
        self.error = None
        self._running = False

    def start(self):
        self._running = True
        if FakeCamera.fail:
            self.error = "camera 0 could not be opened"

    def wait_newer(self, seq, timeout=1.0):
        return seq + 1, np.full((540, 960, 3), 128, np.uint8)

    def stop(self):
        self._running = False

    def is_running(self):
        return self._running


class FakePerception:
    calls = 0

    def __init__(self, *a, **k):
        pass

    def process(self, rgb, t):
        FakePerception.calls += 1
        if FakePerception.calls <= 2:  # person in view for two frames, then none
            return SYNTH_POSE, SYNTH_WORLD, bytes(160 * 90)
        return None, None, b""

    def close(self):
        pass


@pytest.fixture
def fake_service(monkeypatch):
    monkeypatch.setattr(app_mod, "Camera", FakeCamera)
    monkeypatch.setattr(app_mod, "Perception", FakePerception)
    monkeypatch.setattr(session_mod, "PERSON_LOST_PROMPT_S", 0.05)  # shortened timers for the test only
    monkeypatch.setattr(session_mod, "PERSON_LOST_END_S", 60.0)
    FakePerception.calls = 0
    FakeCamera.fail = False
    yield
    FakeCamera.fail = False


def record_session(continue_after_lost=True, limit=400):
    """Run one session: start, read until person_lost, continue, end. Return recorded messages."""
    records = []
    client = TestClient(app_mod.app, base_url=f"http://{HOST}")
    with client.websocket_connect("/ws", headers=HEADERS, subprotocols=PROTOCOLS) as ws:
        ws.send_json({"type": "start", "noticeVersion": session_mod.NOTICE_VERSION})
        records.append(("client_text", {"type": "start", "noticeVersion": session_mod.NOTICE_VERSION}))
        for _ in range(limit):
            m = ws.receive()
            if m.get("bytes") is not None:
                header, _jpeg, _mask = unpack_frame(m["bytes"])
                records.append(("frame_header", header))
                continue
            if m.get("text") is not None:
                body = json.loads(m["text"])
                records.append(("server_text", body))
                if body.get("event") == "person_lost" and continue_after_lost:
                    ws.send_json({"type": "continue"})
                    records.append(("client_text", {"type": "continue"}))
                    ws.send_json({"type": "end"})
                    records.append(("client_text", {"type": "end"}))
                if body.get("event") == "session_ended" or "error" in body:
                    break
            if m.get("type") == "websocket.close":
                break
    return records


def test_normal_session_messages_match_contract(fake_service):
    records = record_session()
    kinds = {body.get("event") or body.get("type") or ("error" if "error" in body else "frame") for _, body in records}
    assert {"person_lost", "continue", "end", "session_ended", "frame"} <= kinds
    for kind, body in records:
        assert errors_for(kind, body) == [], (kind, body)


def test_camera_error_message_matches_contract(fake_service):
    FakeCamera.fail = True
    records = record_session(continue_after_lost=False)
    errs = [body for kind, body in records if kind == "server_text" and "error" in body]
    assert errs, "camera error should be reported"
    for body in errs:
        assert errors_for("server_text", body) == []


@pytest.mark.parametrize(
    "kind, body",
    [
        ("frame_header", {"t": 1, "w": 960, "h": 540, "pose": None, "world": None, "mw": 0, "mh": 0, "ms": 1.0, "debugCapture": True}),
        ("frame_header", {"t": 1, "w": 960, "h": 540, "pose": [[0, 0, 0, 0]] * 32, "world": None, "mw": 0, "mh": 0, "ms": 1.0}),
        ("client_text", {"type": "start", "noticeVersion": "old"}),
        ("client_text", {"type": "frame"}),
        ("server_text", {"event": "session_ended", "reason": "user_ended", "receipt": {"scope": "mirror-service", "reason": "user_ended", "categories": [], "verified": True, "retained": []}}),
        ("server_text", {"event": "session_ended", "reason": "user_ended", "receipt": {"scope": "mirror-service", "reason": "user_ended", "categories": ["logs"], "verified": True}}),
        ("server_text", {"error": ""}),
    ],
)
def test_contract_rejects_bad_messages(kind, body):
    assert errors_for(kind, body), "schema should reject this message"


def test_frontend_fixture_copies_match_contract_sources():
    """frontend/tests/fixtures holds copies of the schema and recorded messages (the frontend test
    cannot import files outside its folder). This fails if either copy drifts from its source."""
    root = Path(__file__).resolve().parents[2]
    pairs = [
        (root / "contracts" / "mirror-stream.schema.json", root / "frontend" / "tests" / "fixtures" / "mirror-stream.schema.json"),
        (root / "evidence" / "2026-11-30-contract-a-live-check" / "messages.json", root / "frontend" / "tests" / "fixtures" / "mirror-stream.messages.json"),
    ]
    for source, copy in pairs:
        assert source.read_bytes() == copy.read_bytes(), f"{copy} differs from {source}"


@pytest.mark.parametrize(
    "kind, body",
    [("client_text", {"type": "touch"}), ("server_text", {"event": "still_there"})],
)
def test_contract_accepts_r3_messages(kind, body):
    assert errors_for(kind, body) == []
