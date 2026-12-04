"""Mirror service tests. Inputs: a NASA public-domain portrait fixture (see technology register) and blank frames.
No real person from a live camera is used and nothing is written to disk."""
from pathlib import Path

import cv2
import numpy as np
import pytest
from fastapi.testclient import TestClient
from starlette.websockets import WebSocketDisconnect

from mirror_service import app as app_mod
from mirror_service.perception import MASK_H, MASK_W, Perception
from mirror_service.protocol import pack_frame, unpack_frame

FIXTURE = Path(__file__).resolve().parents[2] / "tests" / "fixtures" / "nasa_chari_full_length.jpg"


def test_protocol_roundtrip():
    header = {"t": 5, "w": 4, "h": 2, "pose": None, "mw": 2, "mh": 1, "ms": 1.5}
    buf = pack_frame(header, b"\xff\xd8jpeg", b"\x00\xff")
    assert unpack_frame(buf) == (header, b"\xff\xd8jpeg", b"\x00\xff")


def test_protocol_empty_mask():
    h, j, m = unpack_frame(pack_frame({"pose": None}, b"x", b""))
    assert (h, j, m) == ({"pose": None}, b"x", b"")


HOST = f"127.0.0.1:{app_mod.PORT}"
CLIENT = TestClient(app_mod.app, base_url=f"http://{HOST}")  # exact Host, ADR-0012
GOOD_ORIGIN = f"http://{HOST}"


def ws_headers(origin=GOOD_ORIGIN, host=HOST):
    h = {"host": host}
    if origin is not None:
        h["origin"] = origin
    return h


def ws_protocols(*extra):
    return ["vtm.v1", f"vtm.auth.{app_mod.TOKEN}", *extra]


def test_health():
    r = CLIENT.get("/health")
    assert r.json()["status"] == "ok"
    assert r.headers["cache-control"] == "no-store"
    assert r.headers["x-content-type-options"] == "nosniff"
    assert r.headers["referrer-policy"] == "no-referrer"
    assert "default-src 'self'" in r.headers["content-security-policy"]


@pytest.mark.parametrize("host", ["evil.example", "localhost:8765", "127.0.0.1:9999"])
def test_http_rejects_foreign_host(host):
    r = TestClient(app_mod.app, base_url=f"http://{host}").get("/health")
    assert r.status_code == 421
    assert r.headers["cache-control"] == "no-store"


@pytest.mark.parametrize("origin", [None, "http://evil.example", "http://127.0.0.1:9999", "null"])
def test_ws_rejects_foreign_origin(origin):
    with pytest.raises(WebSocketDisconnect) as e:
        with CLIENT.websocket_connect("/ws", headers=ws_headers(origin), subprotocols=ws_protocols()) as ws:
            ws.receive_bytes()
    assert e.value.code == 1008


@pytest.mark.parametrize("host", ["evil.example:8765", "localhost:8765"])
def test_ws_rejects_foreign_host(host):
    with pytest.raises(WebSocketDisconnect) as e:
        with CLIENT.websocket_connect("/ws", headers=ws_headers(f"http://{host}", host), subprotocols=ws_protocols()) as ws:
            ws.receive_bytes()
    assert e.value.code == 1008


@pytest.mark.parametrize(
    "protocols",
    [
        ["vtm.v1"],  # no token
        ["vtm.v1", "vtm.auth.wrong-token"],
        ["vtm.auth." + app_mod.TOKEN],  # no vtm.v1
        ["vtm.v1", f"vtm.auth.{app_mod.TOKEN}", f"vtm.auth.{app_mod.TOKEN}"],  # two token entries
    ],
)
def test_ws_rejects_missing_or_wrong_token(protocols):
    with pytest.raises(WebSocketDisconnect) as e:
        with CLIENT.websocket_connect("/ws", headers=ws_headers(), subprotocols=protocols) as ws:
            ws.receive_bytes()
    assert e.value.code == 1008


def test_ws_accepts_valid_token_and_never_echoes_it():
    with CLIENT.websocket_connect("/ws", headers=ws_headers(), subprotocols=ws_protocols()) as ws:
        assert ws.accepted_subprotocol == "vtm.v1"
        assert app_mod.TOKEN not in (ws.accepted_subprotocol or "")


def test_token_is_fresh_and_long():
    assert len(app_mod.TOKEN) >= 43  # 32 bytes, base64url


def test_allowed_origins_are_loopback_only():
    assert all(o.startswith(("http://127.0.0.1:", "http://localhost:")) for o in app_mod.ALLOWED_ORIGINS)


MODEL = Path(__file__).resolve().parents[1] / "models" / "pose_landmarker_full.task"


@pytest.fixture(scope="module")
def perception():
    if not MODEL.exists():  # the model file is not in git (see backend/model-sha256.txt); CI has no copy
        pytest.skip("pose model not present")
    p = Perception()
    yield p
    p.close()


def test_perception_finds_pose_on_fixture(perception):
    bgr = cv2.imread(str(FIXTURE))
    assert bgr is not None
    bgr = cv2.resize(bgr, (960, round(bgr.shape[0] * 960 / bgr.shape[1])))
    pose = world = mask = None
    for t in range(3):  # VIDEO mode: a few frames to lock on
        pose, world, mask = perception.process(cv2.cvtColor(bgr, cv2.COLOR_BGR2RGB), t * 33)
    assert pose is not None and len(pose) == 33
    assert world is not None and len(world) == 33
    sw = abs(world[11][0] - world[12][0])
    assert 0.2 < sw < 0.6  # shoulder width in metres, plausible for an adult
    ls, rs, lh, rh = pose[11], pose[12], pose[23], pose[24]
    assert min(ls[3], rs[3], lh[3], rh[3]) > 0.5
    assert ls[1] < lh[1] and rs[1] < rh[1]  # shoulders above hips
    assert len(mask) == MASK_W * MASK_H
    assert max(mask) > 200  # some confident person pixels


def test_perception_no_person_on_blank(perception):
    blank = np.full((540, 960, 3), 128, np.uint8)
    pose, world, mask = None, None, b""
    for t in range(3):
        pose, world, mask = perception.process(blank, 10_000 + t * 33)
    assert pose is None and world is None and mask == b""
