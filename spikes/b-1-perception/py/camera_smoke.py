"""B-1 camera smoke test: does the webcam open, and at which resolution/fps?
Reads a few frames IN MEMORY, discards them, and writes only the capture settings (no image data)."""
from __future__ import annotations

import time

from common import CameraSource, bench_lock, write_result


def main():
    with bench_lock() as acquired:
        cam = CameraSource(0)
        desc = cam.describe()
        ok = 0
        t0 = time.perf_counter()
        shape = None
        for _ in range(60):
            f, _ = cam.read()
            if f is not None:
                ok += 1
                shape = list(f.shape)
            del f
        dt = time.perf_counter() - t0
        cam.release()
    result = {"task": "B-1", "test": "camera smoke (opens, delivers frames; no image data kept)", "camera": desc,
              "frameShape": shape, "framesRead": ok, "framesRequested": 60, "measuredReadFps": round(ok / dt, 1),
              "underBenchLock": True, "benchLockAcquiredAt": acquired}
    p = write_result("camera-smoke", result)
    print(result, "->", p)
    if ok == 0:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
