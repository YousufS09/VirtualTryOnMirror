"""Camera capture thread that keeps only the newest frame (newest-frame-wins). Nothing is stored."""
from __future__ import annotations

import threading
import time

import cv2
import numpy as np


class Camera:
    def __init__(self, index: int = 0, width: int = 1280, height: int = 720, out_width: int = 960):
        self.index, self.width, self.height, self.out_width = index, width, height, out_width
        self._frame: np.ndarray | None = None
        self._seq = 0
        self._cond = threading.Condition()
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None
        self.error: str | None = None

    def start(self) -> None:
        self._stop.clear()
        self._thread = threading.Thread(target=self._run, name="camera", daemon=True)
        self._thread.start()

    def _run(self) -> None:
        cap = cv2.VideoCapture(self.index, cv2.CAP_DSHOW)
        cap.set(cv2.CAP_PROP_FRAME_WIDTH, self.width)
        cap.set(cv2.CAP_PROP_FRAME_HEIGHT, self.height)
        if not cap.isOpened():
            self.error = f"camera {self.index} could not be opened"
            return
        try:
            while not self._stop.is_set():
                ok, bgr = cap.read()
                if not ok:
                    time.sleep(0.01)
                    continue
                h, w = bgr.shape[:2]
                if w != self.out_width:
                    bgr = cv2.resize(bgr, (self.out_width, round(h * self.out_width / w)), interpolation=cv2.INTER_AREA)
                bgr = cv2.flip(bgr, 1)  # mirror view: everything downstream works on the mirrored image
                with self._cond:
                    self._frame, self._seq = bgr, self._seq + 1
                    self._cond.notify_all()
        finally:
            cap.release()

    def wait_newer(self, seq: int, timeout: float = 1.0) -> tuple[int, np.ndarray | None]:
        """Block until a frame newer than `seq` exists; return (seq, frame)."""
        with self._cond:
            self._cond.wait_for(lambda: self._seq > seq or self._stop.is_set(), timeout=timeout)
            return self._seq, self._frame

    def stop(self) -> None:
        self._stop.set()
        with self._cond:
            self._cond.notify_all()
        if self._thread:
            self._thread.join(timeout=2)
        if self._frame is not None:
            self._frame.fill(0)  # best-effort zeroing before release (PRIV-23)
        self._frame = None  # drop the last frame from memory

    def is_running(self) -> bool:
        """True while the capture thread is alive (used by the purge receipt, PRIV-18)."""
        return bool(self._thread and self._thread.is_alive())


class FixtureCamera:
    """TEST/DEV ONLY: serves one still image (a public-domain or synthetic fixture) as a ~30 fps camera.

    Enabled only by the MIRROR_FIXTURE_IMAGE environment variable, for automated end-to-end runs
    without a webcam or a person. Same interface as Camera. Never used for sessions with people.
    """

    def __init__(self, path: str, out_width: int = 960, fps: float = 30.0):
        self.error: str | None = None
        self._period = 1.0 / fps
        self._next = 0.0
        self._running = False
        bgr = cv2.imread(path)
        if bgr is None:
            self.error = "fixture image could not be read"
            self._frame = None
            return
        h, w = bgr.shape[:2]
        bgr = cv2.resize(bgr, (out_width, round(h * out_width / w)), interpolation=cv2.INTER_AREA)
        self._frame = cv2.flip(bgr, 1)  # mirrored, like Camera

    def start(self) -> None:
        self._running = True

    def wait_newer(self, seq: int, timeout: float = 1.0) -> tuple[int, np.ndarray | None]:
        # Like a real capture thread: a new frame is ready every period; wait only for what remains of it.
        now = time.perf_counter()
        if now < self._next:
            time.sleep(self._next - now)
        self._next = max(now, self._next) + self._period
        if not self._running or self._frame is None:
            return seq, None
        return seq + 1, self._frame.copy()  # a fresh array per frame, as a real capture would give

    def stop(self) -> None:
        self._running = False

    def is_running(self) -> bool:
        return self._running
