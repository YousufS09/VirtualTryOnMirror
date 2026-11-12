"""B-2 timed benchmark: Anny load, forward, shape fit, measurement; CPU time and memory.

Run ONLY while holding the project .bench-lock (spikes/README.md):
  spikes/b-2-body/.venv/Scripts/python.exe spikes/b-2-body/bench.py --out evidence/2026-11-09-b2-body
Synthetic bodies only.
"""
from __future__ import annotations

import sys
import pathlib

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
T_PROC0 = __import__("time").perf_counter()
import netguard  # noqa: F401,E402

import argparse  # noqa: E402
import json  # noqa: E402
import os  # noqa: E402
import platform  # noqa: E402
import subprocess  # noqa: E402
import time  # noqa: E402

import numpy as np  # noqa: E402
import psutil  # noqa: E402

PROC = psutil.Process()


def mem():
    mi = PROC.memory_info()
    return {"rss_mb": round(mi.rss / 2**20, 1), "peak_wset_mb": round(getattr(mi, "peak_wset", mi.rss) / 2**20, 1)}


def pct(xs):
    a = np.asarray(xs) * 1000.0
    return {"n": len(a), "p50_ms": round(float(np.percentile(a, 50)), 1), "p95_ms": round(float(np.percentile(a, 95)), 1),
            "max_ms": round(float(a.max()), 1)}


def gpu_apps():
    try:
        r = subprocess.run(["nvidia-smi", "--query-compute-apps=pid,used_memory", "--format=csv,noheader"],
                           capture_output=True, text=True, timeout=20)
        pids = [ln.split(",")[0].strip() for ln in r.stdout.strip().splitlines() if ln.strip()]
        return {"nvidia_smi_exit": r.returncode, "this_pid_listed": str(os.getpid()) in pids, "compute_apps": len(pids)}
    except Exception as e:  # noqa: BLE001
        return {"error": repr(e)}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", required=True)
    ap.add_argument("--n", type=int, default=20)
    ap.add_argument("--seed", type=int, default=777)
    args = ap.parse_args()
    res = {"task": "B-2", "data": "synthetic Anny bodies only", "lock": "run under .bench-lock"}
    res["mem_start"] = mem()

    t = time.perf_counter()
    import torch

    torch.set_num_threads(6)
    from body import PHENOTYPES, AnnyBody, sample_adult_phenotypes
    from fit import NOISE_LEVELS, Camera, Fitter, floor_align, lift, simulate_observation
    from measure import largest_component, measure_body

    res["import_s"] = round(time.perf_counter() - t, 2)
    t = time.perf_counter()
    ab = AnnyBody()
    res["anny_build_s"] = round(time.perf_counter() - t, 2)
    res["mem_after_load"] = mem()
    res["gpu_after_load"] = gpu_apps()

    rng = np.random.default_rng(args.seed)
    phens = sample_adult_phenotypes(rng, args.n)
    # forward
    ab.make(phens[0])  # warm-up
    fw = []
    for ph in phens:
        t = time.perf_counter()
        ab.make(ph)
        fw.append(time.perf_counter() - t)
    res["forward_single"] = pct(fw)

    cam = Camera()
    typical = [n for n in NOISE_LEVELS if n.name == "typical"][0]
    bodies = [floor_align(ab.make(ph)) for ph in phens]
    fit_t = {}
    for use_br in (False, True):
        F = Fitter(ab, use_breadths=use_br)
        ts, nfev = [], []
        for b in bodies:
            obs = simulate_observation(b, cam, typical, rng)
            xz = lift(obs.uv, cam, cam.distance_m)
            t = time.perf_counter()
            sol = F.fit(xz, obs.breadth_m if use_br else None, cam)
            ts.append(time.perf_counter() - t)
            nfev.append(int(sol.nfev))
        fit_t["kp+sil" if use_br else "kp"] = {**pct(ts), "mean_nfev": round(float(np.mean(nfev)), 1)}
    res["fit_typical_noise"] = fit_t

    ms = {}
    for step in (0.005, 0.002):
        ts = []
        for b in bodies:
            t = time.perf_counter()
            measure_body(largest_component(b.vertices, b.faces), b.bones, step=step)
            ts.append(time.perf_counter() - t)
        ms[f"step_{int(step * 1000)}mm"] = pct(ts)
    res["measure"] = ms
    res["mem_after_fit_and_measure"] = mem()
    res["gpu_after_run"] = gpu_apps()

    r0 = PROC.memory_info().rss
    t = time.perf_counter()
    import open3d  # noqa: F401

    res["open3d_import"] = {"s": round(time.perf_counter() - t, 2), "rss_delta_mb": round((PROC.memory_info().rss - r0) / 2**20, 1)}
    res["mem_end"] = mem()
    res["process_wall_s"] = round(time.perf_counter() - T_PROC0, 1)
    res["environment"] = {
        "cpu": platform.processor(), "logical_cpus": psutil.cpu_count(), "ram_gb": round(psutil.virtual_memory().total / 2**30, 1),
        "os": platform.platform(), "python": platform.python_version(), "torch": torch.__version__,
        "torch_threads": torch.get_num_threads(), "device": "cpu (torch CPU build; Anny skinning = pure-torch lbs)",
    }
    out = pathlib.Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    (out / "bench.json").write_text(json.dumps(res, indent=1), encoding="utf-8")
    print(json.dumps(res, indent=1))


if __name__ == "__main__":
    main()
