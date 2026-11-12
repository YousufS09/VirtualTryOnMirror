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


def test_health():
    assert TestClient(app_mod.app).get("/health").json()["status"] == "ok"


@pytest.mark.parametrize("origin", [None, "http://evil.example", "http://127.0.0.1:9999", "null"])
def test_ws_rejects_foreign_origin(origin):
    headers = {"origin": origin} if origin else {}
    with pytest.raises(WebSocketDisconnect) as e:
        with TestClient(app_mod.app).websocket_connect("/ws", headers=headers) as ws:
            ws.receive_bytes()
    assert e.value.code == 1008


def test_allowed_origins_are_loopback_only():
    assert all(o.startswith(("http://127.0.0.1:", "http://localhost:")) for o in app_mod.ALLOWED_ORIGINS)


@pytest.fixture(scope="module")
def perception():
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
