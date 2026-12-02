"""B-8 (service side): memory of the mirror service's perception path with the real MediaPipe model.

Runs in-process: baseline after imports, after loading the pose model, and after 300 frames of
real inference on the public-domain fixture (tests/fixtures/nasa_chari_full_length.jpg), including
the JPEG encode the service does per frame. CPU delegate (as in perception.py); GPU not used.
No camera, no person from a live camera, nothing written except the JSON summary.

Run from backend/:  .venv/Scripts/python.exe ../evidence/2026-12-02-b8-memory/measure_service_memory.py
"""
import ctypes
import json
import sys
import time
from ctypes import wintypes
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "backend"))


class PMC(ctypes.Structure):
    _fields_ = [
        ("cb", wintypes.DWORD), ("PageFaultCount", wintypes.DWORD),
        ("PeakWorkingSetSize", ctypes.c_size_t), ("WorkingSetSize", ctypes.c_size_t),
        ("QuotaPeakPagedPoolUsage", ctypes.c_size_t), ("QuotaPagedPoolUsage", ctypes.c_size_t),
        ("QuotaPeakNonPagedPoolUsage", ctypes.c_size_t), ("QuotaNonPagedPoolUsage", ctypes.c_size_t),
        ("PagefileUsage", ctypes.c_size_t), ("PeakPagefileUsage", ctypes.c_size_t),
    ]


_k32 = ctypes.WinDLL("kernel32", use_last_error=True)
_k32.GetCurrentProcess.restype = wintypes.HANDLE
_k32.K32GetProcessMemoryInfo.argtypes = [wintypes.HANDLE, ctypes.POINTER(PMC), wintypes.DWORD]
_k32.K32GetProcessMemoryInfo.restype = wintypes.BOOL


def mem():
    c = PMC()
    c.cb = ctypes.sizeof(PMC)
    if not _k32.K32GetProcessMemoryInfo(_k32.GetCurrentProcess(), ctypes.byref(c), c.cb):
        raise OSError(ctypes.get_last_error(), "GetProcessMemoryInfo failed")
    mb = 1024 * 1024
    return {"working_set_mb": round(c.WorkingSetSize / mb, 1), "peak_working_set_mb": round(c.PeakWorkingSetSize / mb, 1),
            "private_mb": round(c.PagefileUsage / mb, 1)}


import cv2  # noqa: E402

from mirror_service.perception import Perception  # noqa: E402

result = {"after_imports": mem()}
perc = Perception()
result["after_model_load"] = mem()
bgr = cv2.imread(str(ROOT / "tests" / "fixtures" / "nasa_chari_full_length.jpg"))
bgr = cv2.resize(bgr, (960, round(bgr.shape[0] * 960 / bgr.shape[1])))
rgb = cv2.cvtColor(bgr, cv2.COLOR_BGR2RGB)
times = []
for i in range(300):
    t0 = time.perf_counter()
    pose, world, mask = perc.process(rgb, i * 33)
    cv2.imencode(".jpg", bgr, [cv2.IMWRITE_JPEG_QUALITY, 80])
    times.append((time.perf_counter() - t0) * 1000)
result["after_300_frames"] = mem()
perc.close()
times.sort()
result["per_frame_ms"] = {"p50": round(times[149], 1), "p95": round(times[284], 1), "n": 300}
result["pose_found_last_frame"] = pose is not None
result["note"] = "CPU delegate, GPU not used. Fixture image repeated; real camera not used."
out = Path(__file__).resolve().parent / "memory-summary.json"
out.write_text(json.dumps(result, indent=1), encoding="utf-8")
print(json.dumps(result, indent=1))
