"""FastAPI app: GET /health, WebSocket /ws (frame + landmarks + mask stream), static frontend if built.

Loopback only. One viewer at a time. The camera opens when a viewer connects and closes when it leaves.
People's data is never written to disk or logs (ADR-0008).
"""
from __future__ import annotations

import asyncio
import os
import time
from pathlib import Path

import cv2
from fastapi import FastAPI, WebSocket, WebSocketDisconnect
from fastapi.staticfiles import StaticFiles

from .camera import Camera
from .perception import MASK_H, MASK_W, Perception
from .protocol import pack_frame

PORT = int(os.environ.get("MIRROR_PORT", "8765"))
CAMERA_INDEX = int(os.environ.get("MIRROR_CAMERA", "0"))
ALLOWED_ORIGINS = {
    f"http://127.0.0.1:{PORT}",
    f"http://localhost:{PORT}",
    "http://127.0.0.1:5173",  # Vite dev server
    "http://localhost:5173",
}
FRONTEND_DIST = Path(__file__).resolve().parents[2] / "frontend" / "dist"

app = FastAPI(title="Virtual Try-On Mirror service", docs_url=None, redoc_url=None, openapi_url=None)
_busy = asyncio.Lock()


@app.get("/health")
def health() -> dict:
    return {"status": "ok", "viewer": _busy.locked()}


def origin_allowed(origin: str | None) -> bool:
    return origin in ALLOWED_ORIGINS


@app.websocket("/ws")
async def stream(ws: WebSocket) -> None:
    if not origin_allowed(ws.headers.get("origin")):
        await ws.close(code=1008)
        return
    if _busy.locked():
        await ws.close(code=1013)  # one viewer at a time
        return
    async with _busy:
        await ws.accept()
        cam = Camera(CAMERA_INDEX)
        perc = await asyncio.to_thread(Perception)
        cam.start()
        seq, t0 = 0, time.perf_counter()
        try:
            while True:
                seq, bgr = await asyncio.to_thread(cam.wait_newer, seq)
                if cam.error:
                    await ws.send_json({"error": cam.error})
                    break
                if bgr is None:
                    continue
                t_ms = int((time.perf_counter() - t0) * 1000)
                p0 = time.perf_counter()
                rgb = cv2.cvtColor(bgr, cv2.COLOR_BGR2RGB)
                pose, world, mask = await asyncio.to_thread(perc.process, rgb, t_ms)
                ms = round((time.perf_counter() - p0) * 1000, 1)
                ok, jpg = cv2.imencode(".jpg", bgr, [cv2.IMWRITE_JPEG_QUALITY, 80])
                if not ok:
                    continue
                h, w = bgr.shape[:2]
                header = {"t": t_ms, "w": w, "h": h, "pose": pose, "world": world, "mw": MASK_W, "mh": MASK_H if mask else 0, "ms": ms}
                await ws.send_bytes(pack_frame(header, jpg.tobytes(), mask))
                del rgb, bgr, jpg, mask  # nothing outlives the frame
        except WebSocketDisconnect:
            pass
        finally:
            cam.stop()
            perc.close()


if FRONTEND_DIST.is_dir():
    app.mount("/", StaticFiles(directory=FRONTEND_DIST, html=True), name="frontend")


def main() -> None:
    import uvicorn

    uvicorn.run(app, host="127.0.0.1", port=PORT, access_log=False)  # loopback only


if __name__ == "__main__":
    main()
