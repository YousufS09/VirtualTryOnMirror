"""B-1 spike benchmark (Python path).

Runs one pipeline configuration on fixture or live input for a fixed duration and writes ONE
aggregate JSON to evidence/2026-11-09-b1-perception/. No frame, landmark or mask is ever written.

Examples (from the repository root, Git Bash):
  spikes/b-1-perception/.venv/Scripts/python.exe spikes/b-1-perception/py/bench.py --pipeline mp --pose full --source fixture --duration 30
  spikes/b-1-perception/.venv/Scripts/python.exe spikes/b-1-perception/py/bench.py --pipeline rtmo --source fixture --duration 30
  spikes/b-1-perception/.venv/Scripts/python.exe spikes/b-1-perception/py/bench.py --pipeline mp --pose full --hands --seg selfie_segmenter --source live --duration 60
"""
from __future__ import annotations

import argparse
import datetime as dt
import sys
import time
import traceback

from common import (CameraSource, FixtureSource, NetWatcher, QualityAccumulator, ResourceSampler, bench_lock,
                    environment, pct, quiet_gate, write_result)

STILL_SECONDS = 20
COUNTDOWN_SECONDS = 5


def build(args):
    from pipelines import MediaPipePipeline, RtmoPipeline

    if args.pipeline == "mp":
        return MediaPipePipeline(pose=args.pose, hands=args.hands, seg=args.seg, delegate=args.delegate, pose_mask=args.pose_mask)
    return RtmoPipeline(provider=args.delegate if args.delegate != "gpu" else "dml", threads=args.threads, variant=args.rtmo)


def run(args) -> dict:
    net = NetWatcher()
    net.start()
    result: dict = {
        "task": "B-1", "path": "python", "label": args.label,
        "startedAt": dt.datetime.now().astimezone().isoformat(timespec="seconds"),
        "config": {k: v for k, v in vars(args).items()},
        "environment": environment(),
        "underBenchLock": not args.no_lock,
    }
    t_init = time.perf_counter()
    try:
        pipe = build(args)
    except Exception as e:  # e.g. GPU delegate unsupported on Windows
        result["status"] = "INIT_FAILED"
        result["error"] = f"{type(e).__name__}: {str(e)[:400]}"
        result["gpuUsed"] = False
        result["network"] = net.finish()
        return result
    result["initMs"] = round((time.perf_counter() - t_init) * 1e3, 1)
    result["pipelineName"] = pipe.name
    result["gpuUsed"] = (args.delegate == "gpu") or ("Dml" in getattr(pipe, "name", ""))

    src = FixtureSource(args.fixture) if args.source == "fixture" else CameraSource(args.camera)
    if args.source == "live":
        result["camera"] = src.describe()
        print("=" * 72)
        print("ATTENDED RUN: one person, whole body (head to knees at least) in view.")
        print(f"  First {STILL_SECONDS} s: STAND STILL, arms relaxed, facing the camera.")
        print(f"  Then until the end ({args.duration} s total): move naturally (turn, raise arms, step side to side).")
        print("  Nothing is recorded; only aggregate timing/stability numbers are saved.")
        print(f"Starting in {COUNTDOWN_SECONDS} s ...")
        print("=" * 72, flush=True)
        t_end = time.perf_counter() + COUNTDOWN_SECONDS
        while time.perf_counter() < t_end:  # keep the camera streaming during the countdown
            src.read()

    # One timestamp clock for warm-up and the timed loop (MediaPipe VIDEO mode smooths on these
    # timestamps, so they must advance at the real frame spacing). Fixture: 30 fps clock from the
    # frame index. Live: milliseconds since the clock origin.
    clock0 = time.perf_counter()

    def ts_for(info) -> int:
        return int(info["i"] * 1000 / 30) if args.source == "fixture" else int((time.perf_counter() - clock0) * 1000)

    # warm-up (not timed)
    for _ in range(args.warmup):
        f, info = src.read()
        if f is None:
            break
        pipe.process(f, ts_for(info))

    q = QualityAccumulator(pipe.conf_threshold)
    stage: dict[str, list] = {}
    capture_ms: list[float] = []
    res = ResourceSampler()
    res.start()
    t_start = time.perf_counter()
    still_idx = None
    n = 0
    read_fail = 0
    last_mem = t_start
    while True:
        now = time.perf_counter()
        if now - t_start >= args.duration:
            break
        if args.source == "live" and still_idx is None and now - t_start >= STILL_SECONDS:
            still_idx = n
            print(">>> Now MOVE naturally.", flush=True)
        tc = time.perf_counter()
        f, info = src.read()
        capture_ms.append((time.perf_counter() - tc) * 1e3)
        if f is None:
            read_fail += 1
            if read_fail > 30:
                break
            continue
        pts, nh, timings = pipe.process(f, ts_for(info))
        for k, v in timings.items():
            stage.setdefault(k, []).append(v)
        q.add(n, pts, nh, info.get("transform") if args.source == "fixture" else None)
        del f, pts
        n += 1
        if now - last_mem > 0.5:
            res.sample()
            last_mem = now
    wall = time.perf_counter() - t_start
    result["resources"] = res.stop()
    src.release()
    pipe.close()
    result["framesProcessed"] = n
    result["throughputFps"] = round(n / wall, 2)
    result["latencyMs"] = {k: pct(v) for k, v in stage.items()}
    result["captureReadMs"] = pct(capture_ms)
    result["sustainableRateFromP50Hz"] = round(1000 / result["latencyMs"]["total"]["p50"], 1) if n else None
    if args.source == "live":
        result["stillPhaseFrames"] = still_idx
        result["readFailures"] = read_fail
    result["quality"] = q.summary(still_until_idx=still_idx if args.source == "live" else None)
    if args.linger:
        time.sleep(args.linger)  # keep sampling network after close (telemetry flush)
    result["network"] = net.finish()
    result["status"] = "OK"
    result["finishedAt"] = dt.datetime.now().astimezone().isoformat(timespec="seconds")
    return result


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--pipeline", choices=["mp", "rtmo"], default="mp")
    ap.add_argument("--pose", choices=["lite", "full", "heavy"], default="full")
    ap.add_argument("--rtmo", choices=["s", "t"], default="s", help="RTMO variant (alternative pipeline)")
    ap.add_argument("--hands", action="store_true")
    ap.add_argument("--seg", choices=["selfie_segmenter", "selfie_segmenter_landscape"], default=None)
    ap.add_argument("--pose-mask", action="store_true", help="pose landmarker's own segmentation mask")
    ap.add_argument("--delegate", choices=["cpu", "gpu"], default="cpu")
    ap.add_argument("--threads", type=int, default=0, help="ORT intra-op threads (0 = default)")
    ap.add_argument("--source", choices=["fixture", "live"], default="fixture")
    ap.add_argument("--fixture", default="nasa_meir_full_length.jpg")
    ap.add_argument("--camera", type=int, default=0)
    ap.add_argument("--duration", type=float, default=30)
    ap.add_argument("--warmup", type=int, default=30)
    ap.add_argument("--linger", type=float, default=0)
    ap.add_argument("--label", required=True, help="evidence file name (without .json)")
    ap.add_argument("--no-lock", action="store_true", help="correctness runs only; timed runs must hold the lock")
    args = ap.parse_args()
    if args.source == "live" and args.no_lock:
        sys.exit("camera runs must hold the bench lock")
    try:
        if args.no_lock:
            result = run(args)
        else:
            with bench_lock() as acquired:
                gate = quiet_gate()
                result = run(args)
                result["benchLockAcquiredAt"] = acquired
                result["quietGate"] = gate
    except Exception:
        traceback.print_exc()
        sys.exit(2)
    path = write_result(args.label, result)
    lat = result.get("latencyMs", {}).get("total", {})
    print(f"[{result['status']}] {result.get('pipelineName', '')} gpu={result['gpuUsed']} p50={lat.get('p50')} p95={lat.get('p95')} fps={result.get('throughputFps')} -> {path}")
    if result["status"] != "OK":
        print(result.get("error"))
        sys.exit(3)


if __name__ == "__main__":
    main()
