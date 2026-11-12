"""B-1 spike: shared helpers (fixture frames, statistics, resource and network sampling, bench lock).

Privacy (ADR-0008): nothing in this module writes frames, landmarks or masks anywhere.
Only aggregate numbers leave the process, through write_result().
"""
from __future__ import annotations

import contextlib
import datetime as dt
import ipaddress
import json
import math
import os
import platform
import subprocess
import threading
import time
from pathlib import Path

import numpy as np
import psutil

SPIKE_DIR = Path(__file__).resolve().parents[1]
REPO_ROOT = SPIKE_DIR.parents[1]
MODELS = SPIKE_DIR / "models"
FIXTURES = SPIKE_DIR / "fixtures"
EVIDENCE = REPO_ROOT / "evidence" / "2026-11-09-b1-perception"
LOCK_DIR = REPO_ROOT / ".bench-lock"

FRAME_W, FRAME_H = 1280, 720

# The 12 body joints shared by MediaPipe Pose (33) and COCO-17 (RTMO), anatomical sides.
CORE12 = [
    "left_shoulder", "right_shoulder", "left_elbow", "right_elbow", "left_wrist", "right_wrist",
    "left_hip", "right_hip", "left_knee", "right_knee", "left_ankle", "right_ankle",
]


# --------------------------------------------------------------------------- bench lock
QUIET_MAX_PCT = 30.0     # coordinator rule 2026-11-09: baseline system CPU over 10 s must be <= 30 %
QUIET_SAMPLE_S = 10.0
QUIET_RETRY_S = 30.0
QUIET_MAX_WAIT_S = float(os.environ.get("B1_QUIET_MAX_WAIT_S", "0"))  # 0 = sample once, record, flag (coordinator 2026-11-12)


def quiet_gate(sample_s: float = QUIET_SAMPLE_S, max_pct: float = QUIET_MAX_PCT,
               retry_s: float = QUIET_RETRY_S, max_wait_s: float = QUIET_MAX_WAIT_S) -> dict:
    """Sample whole-machine CPU for 10 s (while holding the lock); retry until <= 30 % or the wait limit.
    Returns the record that goes into the evidence."""
    tries = []
    t0 = time.monotonic()
    while True:
        pct_ = psutil.cpu_percent(interval=sample_s)
        tries.append(round(pct_, 1))
        if pct_ <= max_pct:
            met = True
            break
        if time.monotonic() - t0 > max_wait_s:
            met = False
            break
        print(f"[quiet-gate] baseline {pct_:.1f} % > {max_pct} %, retrying in {retry_s:.0f} s", flush=True)
        time.sleep(retry_s)
    if not met:
        print(f"[quiet-gate] NOT MET after {max_wait_s:.0f} s; run proceeds and is flagged", flush=True)
    return {"rule": f"system CPU sampled {sample_s:.0f} s before the run must be <= {max_pct:.0f} %",
            "baselineSystemCpuPct": tries[-1], "attempts": len(tries), "attemptBaselines": tries[:16], "met": met,
            "note": "the human's own Edge/Chrome (normal profiles) may be open and are included in the baseline"}


@contextlib.contextmanager
def bench_lock(task: str = "B-1", poll_s: float = 15.0, timeout_s: float = 3600.0):
    """Take the shared .bench-lock (spikes/README.md). If B1_LOCK_HELD=1, the calling batch script
    already holds it for the whole batch, so do not take or release it here."""
    if os.environ.get("B1_LOCK_HELD") == "1":
        if not LOCK_DIR.exists():
            raise RuntimeError("B1_LOCK_HELD=1 but .bench-lock does not exist")
        yield "held-by-batch: " + (LOCK_DIR / "owner").read_text().strip()
        return
    t0 = time.monotonic()
    while True:
        try:
            LOCK_DIR.mkdir()
            break
        except FileExistsError:
            if time.monotonic() - t0 > timeout_s:
                raise TimeoutError("bench lock not acquired")
            print(f"[lock] waiting for {LOCK_DIR} ...", flush=True)
            time.sleep(poll_s)
    (LOCK_DIR / "owner").write_text(f"{task} {dt.datetime.now().astimezone().isoformat()}\n")
    acquired = dt.datetime.now().astimezone().isoformat()
    try:
        yield acquired
    finally:
        with contextlib.suppress(FileNotFoundError):
            (LOCK_DIR / "owner").unlink()
        with contextlib.suppress(OSError):
            LOCK_DIR.rmdir()


# --------------------------------------------------------------------------- fixtures
class FixtureSource:
    """Deterministic synthetic motion: a licensed still photo moved by a known similarity
    transform (translation + scale) on a 1280x720 canvas. The known transform lets us
    measure landmark jitter exactly (residual after undoing the motion)."""

    name = "fixture"

    def __init__(self, image_name: str = "nasa_meir_full_length.jpg", fps: float = 30.0, seed: int = 0):
        import cv2

        img = cv2.imread(str(FIXTURES / image_name))
        if img is None:
            raise FileNotFoundError(image_name)
        h = 640  # base person image height on the canvas
        self.base = cv2.resize(img, (int(img.shape[1] * h / img.shape[0]), h), interpolation=cv2.INTER_AREA)
        self.bh, self.bw = self.base.shape[:2]
        self.fps = fps
        self.i = 0
        self.rng = np.random.default_rng(seed)
        self.bg = np.full((FRAME_H, FRAME_W, 3), 200, np.uint8)

    def transform(self, i: int) -> tuple[float, float, float]:
        t = i / self.fps
        s = 1.0 + 0.05 * math.sin(2 * math.pi * t / 7.0)
        cx = FRAME_W / 2 + 120 * math.sin(2 * math.pi * t / 5.0)
        cy = FRAME_H / 2 + 10 * math.sin(2 * math.pi * t / 3.0)
        tx = cx - s * self.bw / 2
        ty = cy - s * self.bh / 2
        return s, tx, ty

    def read(self):
        import cv2

        s, tx, ty = self.transform(self.i)
        m = np.array([[s, 0, tx], [0, s, ty]], np.float32)
        frame = cv2.warpAffine(self.base, m, (FRAME_W, FRAME_H), borderMode=cv2.BORDER_CONSTANT, borderValue=(200, 200, 200))
        # light sensor-like noise so consecutive frames are never bit-identical
        noise = self.rng.integers(-3, 4, frame.shape, dtype=np.int16)
        frame = np.clip(frame.astype(np.int16) + noise, 0, 255).astype(np.uint8)
        info = {"i": self.i, "transform": (s, tx, ty)}
        self.i += 1
        return frame, info

    def release(self):
        pass


class CameraSource:
    """Live webcam, in memory only. Frames are never written anywhere."""

    name = "live"

    def __init__(self, index: int = 0, width: int = FRAME_W, height: int = FRAME_H, fps: int = 30):
        import cv2

        self.cap = cv2.VideoCapture(index, cv2.CAP_MSMF)
        if not self.cap.isOpened():
            self.cap = cv2.VideoCapture(index, cv2.CAP_DSHOW)
        if not self.cap.isOpened():
            raise RuntimeError("camera did not open")
        self.cap.set(cv2.CAP_PROP_FRAME_WIDTH, width)
        self.cap.set(cv2.CAP_PROP_FRAME_HEIGHT, height)
        self.cap.set(cv2.CAP_PROP_FPS, fps)
        self.i = 0

    def describe(self) -> dict:
        import cv2

        return {
            "width": int(self.cap.get(cv2.CAP_PROP_FRAME_WIDTH)),
            "height": int(self.cap.get(cv2.CAP_PROP_FRAME_HEIGHT)),
            "fpsReported": float(self.cap.get(cv2.CAP_PROP_FPS)),
            "backend": self.cap.getBackendName(),
        }

    def read(self):
        ok, frame = self.cap.read()
        if not ok:
            return None, None
        info = {"i": self.i}
        self.i += 1
        return frame, info

    def release(self):
        self.cap.release()


# --------------------------------------------------------------------------- statistics
def pct(values, ps=(50, 95, 99)) -> dict:
    a = np.asarray(values, dtype=np.float64)
    if a.size == 0:
        return {"n": 0}
    out = {"n": int(a.size), "mean": round(float(a.mean()), 3), "min": round(float(a.min()), 3), "max": round(float(a.max()), 3)}
    for p in ps:
        out[f"p{p}"] = round(float(np.percentile(a, p)), 3)
    return out


def torso_length(pts: dict) -> float | None:
    need = ["left_shoulder", "right_shoulder", "left_hip", "right_hip"]
    if not all(k in pts for k in need):
        return None
    sh = (np.asarray(pts["left_shoulder"]) + np.asarray(pts["right_shoulder"])) / 2
    hp = (np.asarray(pts["left_hip"]) + np.asarray(pts["right_hip"])) / 2
    d = float(np.linalg.norm(sh - hp))
    return d if d > 1 else None


class QualityAccumulator:
    """Collects per-frame core landmarks IN MEMORY during a run and reduces them to
    aggregate stability/dropout numbers at the end. The raw series is discarded."""

    def __init__(self, conf_threshold: float):
        self.th = conf_threshold
        self.frames = 0
        self.no_person = 0
        self.low_conf = {k: 0 for k in CORE12}
        self.series: dict[str, list] = {k: [] for k in CORE12}  # (frame_idx, x, y) in pixels
        self.torso: list[float] = []
        self.hand_counts = {0: 0, 1: 0, 2: 0}
        self.transforms: dict[int, tuple] = {}  # fixture only: known motion per frame index (not personal data)

    def add(self, idx: int, pts: dict | None, hands: int | None = None, transform=None):
        self.frames += 1
        if hands is not None:
            self.hand_counts[min(hands, 2)] += 1
        if not pts:
            self.no_person += 1
            return
        tl = torso_length({k: v[:2] for k, v in pts.items()})
        if tl:
            self.torso.append(tl)
        for k in CORE12:
            if k not in pts:
                self.low_conf[k] += 1
                continue
            x, y, c = pts[k]
            if c < self.th:
                self.low_conf[k] += 1
                continue
            self.series[k].append((idx, x, y))
        if transform is not None:
            self.transforms[idx] = transform

    def summary(self, still_until_idx: int | None = None) -> dict:
        torso = float(np.median(self.torso)) if self.torso else None
        out: dict = {
            "framesEvaluated": self.frames,
            "noPersonFrames": self.no_person,
            "noPersonRate": round(self.no_person / self.frames, 4) if self.frames else None,
            "core12LowConfidenceRate": round(sum(self.low_conf.values()) / (12 * self.frames), 4) if self.frames else None,
            "core12LowConfidenceRateWorstJoint": round(max(self.low_conf.values()) / self.frames, 4) if self.frames else None,
            "confidenceThreshold": self.th,
            "torsoLengthPxMedian": round(torso, 1) if torso else None,
        }
        if sum(self.hand_counts.values()):
            n = sum(self.hand_counts.values())
            out["handsDetectedRate"] = {str(k): round(v / n, 4) for k, v in self.hand_counts.items()}
        # Acceleration jitter: RMS of the second difference on consecutive frames, per joint.
        acc = []
        for k, s in self.series.items():
            a = np.asarray(s, np.float64)
            if len(a) < 5:
                continue
            consec = (np.diff(a[:, 0]) == 1)
            ok = consec[:-1] & consec[1:]
            if ok.sum() < 3:
                continue
            d2 = a[2:, 1:] - 2 * a[1:-1, 1:] + a[:-2, 1:]
            d2 = d2[ok]
            acc.append(float(np.sqrt((d2 ** 2).sum(axis=1).mean())))
        if acc:
            out["jitterAccelRmsPx"] = {"medianOverJoints": round(float(np.median(acc)), 3), "maxOverJoints": round(float(np.max(acc)), 3), "joints": len(acc)}
            if torso:
                out["jitterAccelRmsTorsoPct"] = {"medianOverJoints": round(100 * float(np.median(acc)) / torso, 3), "maxOverJoints": round(100 * float(np.max(acc)) / torso, 3)}
        # Still-phase positional std (live runs: person asked to stand still at the start).
        if still_until_idx is not None:
            sd = []
            for k, s in self.series.items():
                a = np.asarray([p for p in s if p[0] < still_until_idx], np.float64)
                if len(a) < 10:
                    continue
                sd.append(float(np.sqrt(a[:, 1].var() + a[:, 2].var())))
            if sd:
                out["stillPhaseStdPx"] = {"medianOverJoints": round(float(np.median(sd)), 3), "maxOverJoints": round(float(np.max(sd)), 3), "joints": len(sd)}
                if torso:
                    out["stillPhaseStdTorsoPct"] = {"medianOverJoints": round(100 * float(np.median(sd)) / torso, 3), "maxOverJoints": round(100 * float(np.max(sd)) / torso, 3)}
        # Fixture: undo the known motion; what remains is model jitter + any smoothing lag.
        # Search the lag L (frames on the fixture's 30 fps clock) that best explains the output,
        # then report the residual std at that lag (= jitter with lag removed).
        if self.transforms:
            def residual_std(lag: int) -> list[float]:
                res = []
                for k, s in self.series.items():
                    q = []
                    for idx, x, y in s:
                        tr = self.transforms.get(idx - lag)
                        if tr is None or idx < 40:  # skip the first frames (filter settling)
                            continue
                        sc, tx, ty = tr
                        q.append(((x - tx) / sc, (y - ty) / sc))
                    a = np.asarray(q, np.float64)
                    if len(a) >= 10:
                        res.append(float(np.sqrt(a[:, 0].var() + a[:, 1].var())))
                return res
            by_lag = {L: residual_std(L) for L in range(0, 16)}
            by_lag = {L: r for L, r in by_lag.items() if r}
            if by_lag:
                r0 = by_lag.get(0, [])
                best = min(by_lag, key=lambda L: float(np.median(by_lag[L])))
                rb = by_lag[best]
                out["fixtureResidualStdPxAtLag0"] = {"medianOverJoints": round(float(np.median(r0)), 3), "maxOverJoints": round(float(np.max(r0)), 3)} if r0 else None
                out["fixtureEstimatedLag"] = {"lagFrames": best, "ms": round(best * 1000 / 30, 1), "note": "frames of the fixture's 30 fps timestamp clock; 0 = no measurable lag"}
                out["fixtureResidualStdPx"] = {"medianOverJoints": round(float(np.median(rb)), 3), "maxOverJoints": round(float(np.max(rb)), 3), "joints": len(rb), "atLagFrames": best}
                if torso:
                    out["fixtureResidualStdTorsoPct"] = {"medianOverJoints": round(100 * float(np.median(rb)) / torso, 3), "maxOverJoints": round(100 * float(np.max(rb)) / torso, 3)}
        # Discard the in-memory series (ADR-0008: session-only).
        self.series = {k: [] for k in CORE12}
        self.transforms = {}
        return out


# --------------------------------------------------------------------------- resources and network
class ResourceSampler:
    def __init__(self):
        self.p = psutil.Process()
        self.t0 = None
        self.c0 = None
        self.rss_samples: list[int] = []

    def start(self):
        self.t0 = time.perf_counter()
        ct = self.p.cpu_times()
        self.c0 = ct.user + ct.system
        self.sys0 = psutil.cpu_times()

    def sample(self):
        self.rss_samples.append(self.p.memory_info().rss)

    def stop(self) -> dict:
        wall = time.perf_counter() - self.t0
        ct = self.p.cpu_times()
        cpu = ct.user + ct.system - self.c0
        s1 = psutil.cpu_times()
        busy0 = sum(self.sys0) - self.sys0.idle
        busy1 = sum(s1) - s1.idle
        sys_pct = 100 * (busy1 - busy0) / max(sum(s1) - sum(self.sys0), 1e-9)
        mi = self.p.memory_info()
        out = {
            "wallSeconds": round(wall, 2),
            "processCpuPctOfOneCore": round(100 * cpu / wall, 1),
            "processCpuPctOfMachine": round(100 * cpu / wall / psutil.cpu_count(), 1),
            "systemCpuPctDuringRun": round(sys_pct, 1),
            "logicalCores": psutil.cpu_count(),
            "rssMBEnd": round(mi.rss / 2**20, 1),
            "rssMBMaxSampled": round(max(self.rss_samples) / 2**20, 1) if self.rss_samples else None,
        }
        if hasattr(mi, "peak_wset"):
            out["peakWorkingSetMB"] = round(mi.peak_wset / 2**20, 1)
        return out


class NetWatcher(threading.Thread):
    """Samples this process's non-loopback TCP/UDP endpoints (G36 endpoint record)."""

    def __init__(self, period_s: float = 0.25):
        super().__init__(daemon=True)
        self.p = psutil.Process()
        self.period = period_s
        self.stop_evt = threading.Event()
        self.seen: dict[tuple, dict] = {}
        self.samples = 0

    def run(self):
        while not self.stop_evt.is_set():
            try:
                for c in self.p.net_connections(kind="inet"):
                    if not c.raddr:
                        continue
                    ip = ipaddress.ip_address(c.raddr.ip)
                    if ip.is_loopback:
                        continue
                    key = (c.raddr.ip, c.raddr.port, "tcp" if c.type == 1 else "udp")
                    e = self.seen.setdefault(key, {"firstSeenS": round(time.perf_counter() - T0, 1), "states": set()})
                    e["states"].add(c.status)
            except psutil.Error:
                pass
            self.samples += 1
            self.stop_evt.wait(self.period)

    def finish(self) -> dict:
        self.stop_evt.set()
        self.join(timeout=2)
        ips = sorted({k[0] for k in self.seen})
        names = dns_names_for(ips) if ips else {}
        eps = [
            {"remoteIp": k[0], "remotePort": k[1], "proto": k[2], "dnsNames": names.get(str(ipaddress.ip_address(k[0])), []),
             "states": sorted(v["states"]), "firstSeenSecondsAfterStart": v["firstSeenS"]}
            for k, v in sorted(self.seen.items())
        ]
        return {"method": "psutil.Process().net_connections(kind='inet') sampled every %.2f s in-process (short-lived connections between samples can be missed); names by reverse DNS and by matching forward-resolved candidate hosts (shared Google front ends: ambiguous)" % self.period,
                "samples": self.samples, "nonLoopbackEndpoints": eps}


T0 = time.perf_counter()


CANDIDATE_HOSTS = [
    "play.googleapis.com", "firebaselogging-pa.googleapis.com", "mediapipe.googleapis.com",
    "storage.googleapis.com", "www.gstatic.com", "connectivitycheck.gstatic.com", "clients3.google.com",
    "c.pki.goog", "o.pki.goog", "crl.pki.goog", "ocsp.pki.goog", "www.google.com",
    "update.googleapis.com", "clientservices.googleapis.com",
]


def dns_names_for(ips: list[str]) -> dict:
    """Name attribution for observed IPs. The Windows DNS client cache is empty on this machine
    (Get-DnsClientCache count 0), so: reverse DNS + forward-resolve a candidate host list and match.
    Google front ends are shared, so a match lists every candidate host that resolves to that IP."""
    import socket

    want = {str(ipaddress.ip_address(i)) for i in ips}
    m: dict[str, list] = {i: [] for i in want}
    for ip in want:
        try:
            m[ip].append("rDNS:" + socket.gethostbyaddr(ip)[0])
        except OSError:
            pass
    for h in CANDIDATE_HOSTS:
        try:
            addrs = {str(ipaddress.ip_address(a[4][0])) for a in socket.getaddrinfo(h, 443)}
        except OSError:
            continue
        for ip in want & addrs:
            m[ip].append(h)
    return m


def environment() -> dict:
    import cv2
    import mediapipe
    import onnxruntime

    env = {
        "machine": "Dev laptop (PoC machine): Ryzen 5 5600H 6C/12T, 8 GB RAM, RTX 3050 Laptop 4 GB",
        "os": platform.platform(),
        "python": platform.python_version(),
        "cpuName": platform.processor(),
        "logicalCores": psutil.cpu_count(),
        "ramTotalGB": round(psutil.virtual_memory().total / 2**30, 2),
        "powerPlugged": getattr(psutil.sensors_battery(), "power_plugged", None),
        "versions": {"mediapipe": mediapipe.__version__, "opencv": cv2.__version__, "onnxruntime": onnxruntime.__version__, "numpy": np.__version__, "psutil": psutil.__version__},
    }
    return env


def write_result(name: str, result: dict) -> Path:
    """Write ONE aggregate JSON to evidence. Guards against accidental per-frame data."""
    assert_aggregate_only(result)
    EVIDENCE.mkdir(parents=True, exist_ok=True)
    path = EVIDENCE / f"{name}.json"
    path.write_text(json.dumps(result, indent=2, default=_json_default) + "\n", encoding="utf-8")
    return path


def _json_default(o):
    if isinstance(o, (set, tuple)):
        return list(o)
    if isinstance(o, (np.floating, np.integer)):
        return o.item()
    raise TypeError(type(o))


FORBIDDEN_KEYS = {"landmarks", "landmarks2d", "landmarks3d", "pose2d", "pose3d", "mask", "frame", "frames", "series", "image", "keypoints"}


def assert_aggregate_only(obj, path="$", max_list=400):
    """Evidence must hold aggregates only: no forbidden keys, no long numeric lists, no arrays."""
    if isinstance(obj, np.ndarray):
        raise ValueError(f"ndarray at {path}")
    if isinstance(obj, dict):
        for k, v in obj.items():
            if str(k).lower() in FORBIDDEN_KEYS:
                raise ValueError(f"forbidden key {k} at {path}")
            assert_aggregate_only(v, f"{path}.{k}", max_list)
    elif isinstance(obj, (list, tuple)):
        if len(obj) > max_list:
            raise ValueError(f"list too long at {path}")
        if len(obj) > 16 and all(isinstance(x, (int, float)) for x in obj):
            raise ValueError(f"numeric series at {path}")
        for i, v in enumerate(obj):
            assert_aggregate_only(v, f"{path}[{i}]", max_list)
