"""FastAPI app: GET /health, WebSocket /ws (frame + landmarks + mask stream), static frontend if built.

Loopback only. One viewer at a time. The camera opens when a viewer connects and closes when it leaves.
Access control (ADR-0012): exact Host allowlist, per-run token on /ws, no-store and security headers.
People's data is never written to disk or logs (ADR-0008).
"""
from __future__ import annotations

import asyncio
import hmac
import os
import secrets
import threading
import time
from concurrent.futures import Future, ThreadPoolExecutor
from pathlib import Path

import cv2
from fastapi import FastAPI, WebSocket, WebSocketDisconnect
from fastapi.staticfiles import StaticFiles

from .camera import Camera, FixtureCamera
from .perception import MASK_H, MASK_W, Perception
from .protocol import pack_frame
from .session import START_TIMEOUT_S, Session

PORT = int(os.environ.get("MIRROR_PORT", "8765"))
CAMERA_INDEX = int(os.environ.get("MIRROR_CAMERA", "0"))
# TEST/DEV ONLY: a still fixture image instead of the webcam, for automated end-to-end runs.
FIXTURE_IMAGE = os.environ.get("MIRROR_FIXTURE_IMAGE") or None
ALLOWED_ORIGINS = {
    f"http://127.0.0.1:{PORT}",
    f"http://localhost:{PORT}",
    "http://127.0.0.1:5173",  # Vite dev server
    "http://localhost:5173",
}
FRONTEND_DIST = Path(__file__).resolve().parents[2] / "frontend" / "dist"
EXPECTED_HOST = f"127.0.0.1:{PORT}"  # exact; localhost is refused (ADR-0012 decision 1)
TOKEN = secrets.token_urlsafe(32)  # per run, memory only (ADR-0012 decision 2)
WS_SUBPROTOCOL = "vtm.v1"
CSP = (
    "default-src 'self'; connect-src 'self' ws://127.0.0.1:%d; img-src 'self' blob: data:; "
    "style-src 'self' 'unsafe-inline'; script-src 'self'" % PORT
)
SECURITY_HEADERS = [
    (b"cache-control", b"no-store"),
    (b"x-content-type-options", b"nosniff"),
    (b"referrer-policy", b"no-referrer"),
    (b"content-security-policy", CSP.encode("ascii")),
]

api = FastAPI(title="Virtual Try-On Mirror service", docs_url=None, redoc_url=None, openapi_url=None)
_busy = asyncio.Lock()


@api.get("/health")
def health() -> dict:
    return {"status": "ok", "viewer": _busy.locked()}


def origin_allowed(origin: str | None) -> bool:
    return origin in ALLOWED_ORIGINS


def token_ok(ws: WebSocket) -> bool:
    """Exactly one vtm.auth.<token> entry plus vtm.v1, compared in constant time (ADR-0012 decision 4)."""
    offered = [p.strip() for p in ws.headers.get("sec-websocket-protocol", "").split(",") if p.strip()]
    auth = [p for p in offered if p.startswith("vtm.auth.")]
    if WS_SUBPROTOCOL not in offered or len(auth) != 1:
        return False
    return hmac.compare_digest(auth[0][len("vtm.auth."):].encode("utf-8"), TOKEN.encode("ascii"))


@api.websocket("/ws")
async def stream(ws: WebSocket) -> None:
    if not origin_allowed(ws.headers.get("origin")):
        await ws.close(code=1008)
        return
    if not token_ok(ws):
        await ws.close(code=1008)
        return
    if _busy.locked():
        await ws.close(code=1013)  # one viewer at a time
        return
    async with _busy:
        await ws.accept(subprotocol=WS_SUBPROTOCOL)  # never echo the token
        sess = Session()
        inbox: asyncio.Queue = asyncio.Queue()
        reader = asyncio.create_task(_read_control(ws, inbox))
        cam: Camera | None = None
        perc: Perception | None = None
        try:
            # PRIV-10 / PRIV-12 / R1: the camera opens only after an explicit start with the current notice.
            try:
                msg = await asyncio.wait_for(inbox.get(), timeout=START_TIMEOUT_S)
            except asyncio.TimeoutError:
                await _finish_session(ws, None, None, "start_timeout")
                return
            if msg.get("type") != "start" or not sess.accept_start(msg.get("noticeVersion")):
                await ws.close(code=1008)
                return
            cam = _new_camera()
            perc = await _take_perception()
            cam.start()
            reason = await _run_session(ws, inbox, sess, cam, perc)
            await _finish_session(ws, cam, perc, reason)
        finally:
            reader.cancel()
            if cam is not None and cam.is_running():  # abnormal exit: still stop the camera
                await asyncio.to_thread(cam.stop)
            if perc is not None:
                perc.close()


def _new_camera():
    if FIXTURE_IMAGE:
        return FixtureCamera(FIXTURE_IMAGE)
    return Camera(CAMERA_INDEX)


async def _read_control(ws: WebSocket, inbox: asyncio.Queue) -> None:
    """Forward client control messages (start, continue, end) to the session loop."""
    try:
        while True:
            await inbox.put(await ws.receive_json())
    except Exception:  # disconnect or malformed input: the session loop treats it as stream loss
        await inbox.put({"type": "_disconnect"})


async def _run_session(ws: WebSocket, inbox: asyncio.Queue, sess: Session, cam: Camera, perc: Perception) -> str:
    """Stream frames and handle timers until an end reason. Returns the reason."""
    seq, t0 = 0, time.perf_counter()
    try:
        while True:
            while not inbox.empty():
                msg = inbox.get_nowait()
                kind = msg.get("type") if isinstance(msg, dict) else None
                if kind in ("_disconnect", "end"):
                    return "stream_lost" if kind == "_disconnect" else "user_ended"
                if kind == "continue":
                    sess.on_continue()
                elif kind == "touch":
                    sess.on_touch()
            for ev in sess.events():
                if ev in ("idle_timeout", "max_duration"):
                    return ev
                await ws.send_json({"event": ev})  # person_lost, still_there or max_warning
            if cam.error:
                await ws.send_json({"error": cam.error})
                return "camera_error"
            seq, bgr = await asyncio.to_thread(cam.wait_newer, seq)
            if bgr is None:
                continue
            t_ms = int((time.perf_counter() - t0) * 1000)
            p0 = time.perf_counter()
            rgb = cv2.cvtColor(bgr, cv2.COLOR_BGR2RGB)
            pose, world, mask = await asyncio.to_thread(perc.process, rgb, t_ms)
            sess.observe_person(pose is not None)
            ms = round((time.perf_counter() - p0) * 1000, 1)
            ok, jpg = cv2.imencode(".jpg", bgr, [cv2.IMWRITE_JPEG_QUALITY, 80])
            if not ok:
                continue
            h, w = bgr.shape[:2]
            header = {"t": t_ms, "w": w, "h": h, "pose": pose, "world": world, "mw": MASK_W, "mh": MASK_H if mask else 0, "ms": ms}
            await ws.send_bytes(pack_frame(header, jpg.tobytes(), mask))
            rgb.fill(0)  # best-effort zeroing of this frame's copies (PRIV-23); bytes objects cannot be zeroed
            jpg.fill(0)
            del rgb, bgr, jpg, mask  # nothing outlives the frame
    except WebSocketDisconnect:
        return "stream_lost"


async def _finish_session(ws: WebSocket, cam: Camera | None, perc: Perception | None, reason: str) -> None:
    """The one purge path (PRIV-18, simplified): stop the camera and perception, then send one receipt."""
    if cam is not None:
        await asyncio.to_thread(cam.stop)
    if perc is not None:
        perc.close()
    # verified: the camera thread has stopped and perception is closed (PRIV-18, simplified post-purge check)
    verified = (cam is None or not cam.is_running()) and (perc is None or getattr(perc, "closed", True))
    receipt = {
        "scope": "mirror-service",
        "reason": reason,
        "categories": ["frames", "landmarks", "masks"] if cam is not None else [],
        "verified": verified,
    }
    try:
        await ws.send_json({"event": "session_ended", "reason": reason, "receipt": receipt})
        await ws.close(code=1000)
    except Exception:  # client already gone: nothing can be delivered (PRIV-21 point 5)
        pass


if FRONTEND_DIST.is_dir():
    api.mount("/", StaticFiles(directory=FRONTEND_DIST, html=True), name="frontend")


class LocalGuard:
    """Pure ASGI wrapper (ADR-0012 decision 1 and 6): Host must be exactly one 127.0.0.1:<PORT>,
    and every HTTP response gets no-store and security headers, including errors."""

    def __init__(self, inner):
        self.inner = inner

    async def __call__(self, scope, receive, send):
        if scope["type"] not in ("http", "websocket"):
            await self.inner(scope, receive, send)
            return
        hosts = [v for k, v in scope.get("headers", []) if k == b"host"]
        if len(hosts) != 1 or hosts[0].decode("latin-1") != EXPECTED_HOST:
            if scope["type"] == "websocket":
                await send({"type": "websocket.close", "code": 1008})
                return
            body = b'{"error":"host_rejected"}'
            await send({
                "type": "http.response.start",
                "status": 421,
                "headers": [(b"content-type", b"application/json"), (b"content-length", str(len(body)).encode())] + SECURITY_HEADERS,
            })
            await send({"type": "http.response.body", "body": body})
            return

        async def send_with_headers(message):
            if message["type"] == "http.response.start":
                message["headers"] = list(message.get("headers", [])) + SECURITY_HEADERS
            await send(message)

        await self.inner(scope, receive, send_with_headers)


app = LocalGuard(api)


# --- Perception warm-up (overview § 5: models load before a session, not at its start) -----------------
# One fresh Perception per session, built ahead of time in a background thread. A used instance is never
# reused, so no MediaPipe tracking state carries over from one person's session to the next.
_warm_pool = ThreadPoolExecutor(max_workers=1, thread_name_prefix="perception-warmup")
_warm_lock = threading.Lock()
_warm: tuple[type, Future] | None = None


def prewarm_perception() -> None:
    global _warm
    with _warm_lock:
        if _warm is None:
            cls = Perception
            _warm = (cls, _warm_pool.submit(cls))


async def _take_perception() -> Perception:
    """Return a ready Perception (waiting for the warm-up if needed) and start building the next one."""
    global _warm
    with _warm_lock:
        taken, _warm = _warm, None
    if taken is not None and taken[0] is Perception:
        perc = await asyncio.wrap_future(taken[1])
    else:
        if taken is not None:  # built with a different class (tests swap it): discard
            taken[1].add_done_callback(lambda f: f.exception() is None and f.result().close())
        perc = await asyncio.to_thread(Perception)
    prewarm_perception()
    return perc


def main() -> None:
    import uvicorn

    prewarm_perception()  # load the model at service start
    if FIXTURE_IMAGE:
        print("FIXTURE CAMERA MODE (test only): serving a still image, not the webcam", flush=True)
    print(f"Open once: http://{EXPECTED_HOST}/#t={TOKEN}", flush=True)  # token shown to the operator only
    uvicorn.run(app, host="127.0.0.1", port=PORT, access_log=False)  # loopback only


if __name__ == "__main__":
    main()
