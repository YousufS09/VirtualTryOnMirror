"""Record the messages the Phase C service really sends, using the real app code with a FAKE camera
and FAKE perception (synthetic frames and synthetic pose; no person, no webcam, nothing written to disk
except the output JSON in this folder, which holds only synthetic values).

Run from backend/ with the project venv:
    .venv/Scripts/python.exe ../evidence/2026-11-30-contract-a-live-check/capture_messages.py ../evidence/2026-11-30-contract-a-live-check/messages.json
"""
import json
import sys
import time

import numpy as np
from starlette.testclient import TestClient

from mirror_service import app as app_mod
from mirror_service import session as session_mod
from mirror_service.protocol import unpack_frame

OUT = sys.argv[1]
# Shorter person-lost timers for this capture only (production values are in session.py and tested there).
session_mod.PERSON_LOST_PROMPT_S = 0.05
session_mod.PERSON_LOST_END_S = 60.0
HOST = f"127.0.0.1:{app_mod.PORT}"
HEADERS = {"host": HOST, "origin": f"http://{HOST}"}
PROTOCOLS = ["vtm.v1", f"vtm.auth.{app_mod.TOKEN}"]
SYNTH_POSE = [[0.5, 0.5, 0.0, 0.9] for _ in range(33)]
SYNTH_WORLD = [[0.0, 0.0, 0.0] for _ in range(33)]


class FakeCamera:
    error = None
    fail = False

    def __init__(self, index=0):
        self._running = False
        self._seq = 0

    def start(self):
        self._running = True
        if FakeCamera.fail:
            self.error = "camera 0 could not be opened"

    def wait_newer(self, seq, timeout=1.0):
        time.sleep(0.02)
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
            mask = bytes(160 * 90)
            return SYNTH_POSE, SYNTH_WORLD, mask
        return None, None, b""

    def close(self):
        pass


def run_scenario(name, actions):
    records = []
    app_mod.Camera = FakeCamera
    app_mod.Perception = FakePerception
    FakePerception.calls = 0
    FakeCamera.fail = name == "camera_error"
    client = TestClient(app_mod.app, base_url=f"http://{HOST}")
    with client.websocket_connect("/ws", headers=HEADERS, subprotocols=PROTOCOLS) as ws:
        ws.send_json({"type": "start", "noticeVersion": session_mod.NOTICE_VERSION})
        sent = []
        if name == "normal":
            sent_after = {"continue_after_lost": True}
        else:
            sent_after = {}
        seen_lost = False
        for _ in range(400):
            m = ws.receive()
            if m.get("bytes") is not None:
                header, _jpeg, mask = unpack_frame(m["bytes"])
                records.append({"kind": "frame_header", "body": header, "mask_len": len(mask)})
                continue
            if m.get("text") is not None:
                body = json.loads(m["text"])
                records.append({"kind": "server_text", "body": body})
                if body.get("event") == "person_lost" and not seen_lost:
                    seen_lost = True
                    if sent_after.get("continue_after_lost"):
                        ws.send_json({"type": "continue"})
                        records.append({"kind": "client_text", "body": {"type": "continue"}})
                        ws.send_json({"type": "end"})
                        records.append({"kind": "client_text", "body": {"type": "end"}})
                if body.get("event") == "session_ended" or "error" in body:
                    break
            if m.get("type") == "websocket.close":
                break
    return {"scenario": name, "messages": records}


# Start/continue/end path with person_lost; then camera-error path.
result = [run_scenario("normal", []), run_scenario("camera_error", [])]
with open(OUT, "w", encoding="utf-8") as f:
    json.dump(result, f, indent=1)
print("wrote", OUT, "scenarios", [r["scenario"] for r in result])
