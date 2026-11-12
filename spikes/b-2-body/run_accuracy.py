"""B-2 accuracy experiments on synthetic Anny bodies (no real people).

Usage (from the project root):
  spikes/b-2-body/.venv/Scripts/python.exe spikes/b-2-body/run_accuracy.py --out evidence/2026-11-09-b2-body --n 60

Stages
  1. Synthetic population + ground truth (custom measurements, 2 mm scan, true mesh).
  2. Measurement-algorithm checks on the true mesh: 5 mm production scan vs 2 mm GT,
     Open3D slicer vs project slicer, NAVER's independent height/waist code, pose sensitivity.
  3. End-to-end: simulated noisy landmarks (+ silhouette breadths) -> Anny fit ->
     scale recovery (6 methods) -> measurements, versus ground truth.
Accuracy runs are not timed benchmarks (no .bench-lock needed); see bench.py.
"""
from __future__ import annotations

import sys
import pathlib

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import netguard  # noqa: F401,E402

import argparse  # noqa: E402
import json  # noqa: E402
import platform  # noqa: E402
import time  # noqa: E402

import numpy as np  # noqa: E402
import torch  # noqa: E402

from body import PHENOTYPES, AnnyBody, sample_adult_phenotypes  # noqa: E402
from fit import (  # noqa: E402
    NOISE_LEVELS, SCALE_METHODS, Camera, Fitter, floor_align, lift, scale_factor, simulate_observation,
)
from measure import MEASUREMENT_NAMES, Mesh, girth, hull_perimeter_2d, largest_component, measure_body, to_plane_2d, point_in_polygon  # noqa: E402

GT_STEP = 0.002
PROD_STEP = 0.005


def stats(err: np.ndarray) -> dict:
    e = np.asarray(err, dtype=np.float64)
    e = e[np.isfinite(e)]
    if len(e) == 0:
        return {"n": 0}
    a = np.abs(e)
    return {
        "n": int(len(e)),
        "bias": round(float(e.mean()), 3),
        "mae": round(float(a.mean()), 3),
        "sd": round(float(e.std(ddof=1)) if len(e) > 1 else 0.0, 3),
        "p95_abs": round(float(np.percentile(a, 95)), 3),
        "max_abs": round(float(a.max()), 3),
    }


def clean(m: dict) -> dict:
    return {k: float(v) for k, v in m.items() if not k.startswith("_")}


def make_population(ab: AnnyBody, n: int, seed: int):
    rng = np.random.default_rng(seed)
    bodies = []
    rejected = 0
    while len(bodies) < n:
        ph = sample_adult_phenotypes(rng, 1)[0]
        b = floor_align(ab.make(ph))
        H = np.ptp(b.vertices[:, 2])
        if 1.50 <= H <= 2.00:
            bodies.append(b)
        else:
            rejected += 1
    return bodies, rejected


def o3d_girth(V, F, origin, normal, inside):
    import open3d as o3d
    from scipy.spatial import cKDTree

    m = o3d.t.geometry.TriangleMesh()
    m.vertex.positions = o3d.core.Tensor(V)
    m.triangle.indices = o3d.core.Tensor(F)
    ls = m.slice_plane(o3d.core.Tensor(origin), o3d.core.Tensor(normal), [0.0])
    P = ls.point.positions.numpy()
    Lidx = ls.line.indices.numpy()
    if len(Lidx) == 0:
        return float("nan")
    # Merge coincident points, then chain segments into loops.
    tree = cKDTree(P)
    groups = tree.query_ball_point(P, 1e-9)
    rep = np.array([min(g) for g in groups])
    segs = rep[Lidx]
    adj: dict[int, list[int]] = {}
    for a, b in segs:
        if a == b:
            continue
        adj.setdefault(a, []).append(b)
        adj.setdefault(b, []).append(a)
    seen = set()
    p2 = to_plane_2d(np.asarray(inside)[None], origin, normal)[0]
    for s0 in adj:
        if s0 in seen:
            continue
        loop = [s0]
        seen.add(s0)
        prev, cur = None, s0
        while True:
            nxts = [x for x in adj[cur] if x != prev]
            if not nxts:
                break
            nxt = nxts[0]
            if nxt == s0 or nxt in seen:
                break
            loop.append(nxt)
            seen.add(nxt)
            prev, cur = cur, nxt
        q = to_plane_2d(P[np.array(loop)], origin, normal)
        if len(q) >= 3 and point_in_polygon(p2, q):
            return hull_perimeter_2d(q)
    return float("nan")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", required=True)
    ap.add_argument("--n", type=int, default=60)
    ap.add_argument("--seed", type=int, default=20261109)
    ap.add_argument("--pose-n", type=int, default=20)
    args = ap.parse_args()
    out_dir = pathlib.Path(args.out)
    out_dir.mkdir(parents=True, exist_ok=True)
    t_start = time.perf_counter()

    torch.set_num_threads(6)
    ab = AnnyBody()
    cam = Camera()
    print(f"Anny loaded in {ab.load_seconds:.2f} s", flush=True)

    # ---- 1. population + GT ------------------------------------------------
    bodies, rejected = make_population(ab, args.n, args.seed)
    gt = []
    for i, b in enumerate(bodies):
        m = largest_component(b.vertices, b.faces)
        gt.append(measure_body(m, b.bones, step=GT_STEP))
    gt_fallbacks = sum(len(g["_fallbacks"]) for g in gt)
    print(f"GT done for {len(bodies)} bodies ({rejected} rejected by stature filter)", flush=True)
    gt_arr = {k: np.array([g[k] for g in gt]) for k in MEASUREMENT_NAMES}

    # ---- 2. algorithm checks on the true mesh ------------------------------
    checks = {}
    # 2a. production step vs GT step
    prod = [measure_body(largest_component(b.vertices, b.faces), b.bones, step=PROD_STEP) for b in bodies]
    checks["scan_5mm_vs_2mm_cm"] = {k: stats([p[k] - g[k] for p, g in zip(prod, gt)]) for k in MEASUREMENT_NAMES}
    # 2b. Open3D slicer vs project slicer at the GT chest/waist/hip levels (horizontal planes)
    o3d_err = {"chest": [], "hip": []}
    for b, g in zip(bodies, gt):
        m = largest_component(b.vertices, b.faces)
        lv = g["_levels_m"]
        cxy = np.array([0.0, b.bones["spine03"][1]])
        for name, z in (("chest", lv["chest_z"]), ("hip", lv["hip_joint_z"] + 0.03)):
            o = np.array([cxy[0], cxy[1], z])
            mine, _ = girth(m, o, np.array([0.0, 0.0, 1.0]))
            theirs = o3d_girth(m.vertices, m.faces, o, np.array([0.0, 0.0, 1.0]), o)
            o3d_err[name].append((theirs - mine) * 100)
    checks["open3d_slice_vs_project_slice_cm"] = {k: stats(v) for k, v in o3d_err.items()}
    # 2c. NAVER Anthropometry (independent implementation; waist = fixed vertex loop, not a taut tape)
    from anny.anthropometry import Anthropometry

    A = Anthropometry(ab.model)
    nav_h, nav_w = [], []
    for b, g in zip(bodies, gt):
        phen = np.array([[b.phenotype[k] for k in PHENOTYPES]])
        out, _ = ab.forward_batch(phen)
        r = A(out["vertices"])
        nav_h.append(float(r["height"][0]) * 100 - g["height"])
        nav_w.append(float(r["waist_circumference"][0]) * 100 - g["waist_girth"])
    checks["naver_anthropometry_minus_project_cm"] = {"height": stats(nav_h), "waist_girth": stats(nav_w)}
    # 2d. pose sensitivity: arms raised/lowered 10 deg and a 5 deg trunk lean, same body
    pose_deltas = {k: [] for k in MEASUREMENT_NAMES}
    rng_pose = np.random.default_rng(args.seed + 1)
    for b, g in list(zip(bodies, gt))[: args.pose_n]:
        rot = {
            # bone-local y = ab-/adduction in the frontal plane; spine02 local x = forward/back lean
            "upperarm01.L": (np.array([0.0, 1.0, 0.0]), np.deg2rad(rng_pose.uniform(-10, 10))),
            "upperarm01.R": (np.array([0.0, 1.0, 0.0]), np.deg2rad(rng_pose.uniform(-10, 10))),
            "spine02": (np.array([1.0, 0.0, 0.0]), np.deg2rad(rng_pose.uniform(-5, 5))),
        }
        P = ab.pose_tensor(rot)
        bp = floor_align(ab.make(b.phenotype, pose=P))
        mp = measure_body(largest_component(bp.vertices, bp.faces), bp.bones, step=PROD_STEP)
        for k in MEASUREMENT_NAMES:
            pose_deltas[k].append(mp[k] - g[k])
    checks["pose_perturbation_minus_gt_cm"] = {k: stats(v) for k, v in pose_deltas.items()}
    print("algorithm checks done", flush=True)

    # ---- 3. end-to-end -----------------------------------------------------
    rng = np.random.default_rng(args.seed + 2)
    pop_mean_h = float(gt_arr["height"].mean()) / 100.0
    conditions = []
    for nl in NOISE_LEVELS:
        conditions.append((nl, False, 0.0))
        conditions.append((nl, True, 0.0))
    typical = [n for n in NOISE_LEVELS if n.name == "typical"][0]
    conditions.append((typical, True, "loose"))

    fitters = {False: Fitter(ab, use_breadths=False), True: Fitter(ab, use_breadths=True)}
    e2e = {}
    fit_seconds = []
    for nl, use_br, clothing in conditions:
        cname = f"{nl.name}|{'kp+sil' if use_br else 'kp'}" + (f"|{clothing}" if clothing else "")
        errs = {meth: {k: [] for k in MEASUREMENT_NAMES} for meth in SCALE_METHODS}
        errs["oracle_scale"] = {k: [] for k in MEASUREMENT_NAMES}
        scale_rel = {meth: [] for meth in SCALE_METHODS}
        param_err = []
        fallback_counts: dict[str, int] = {}
        for b, g in zip(bodies, gt):
            c_cm = rng.uniform(1.0, 3.0) if clothing == "loose" else 0.0
            obs = simulate_observation(b, cam, nl, rng, clothing_cm_per_side=c_cm)
            xz = lift(obs.uv, cam, cam.distance_m)
            t0 = time.perf_counter()
            sol = fitters[use_br].fit(xz, obs.breadth_m if use_br else None, cam)
            fit_seconds.append(time.perf_counter() - t0)
            theta, s = sol.x[:6], sol.x[6]
            fb = floor_align(ab.make(dict(zip(PHENOTYPES, theta)))).scaled(s)
            fm = measure_body(largest_component(fb.vertices, fb.faces), fb.bones, step=PROD_STEP)
            for fbk in fm["_fallbacks"]:
                fallback_counts[fbk] = fallback_counts.get(fbk, 0) + 1
            H_fit = fm["height"] / 100.0
            H_true = g["height"] / 100.0
            param_err.append((theta - np.array([b.phenotype[k] for k in PHENOTYPES])).tolist())
            # oracle: perfect metric scale (isolates shape error)
            ko = H_true / H_fit
            for k in MEASUREMENT_NAMES:
                errs["oracle_scale"][k].append(fm[k] * ko - g[k])
            for meth in SCALE_METHODS:
                if meth == "population_prior":
                    kf = pop_mean_h / H_fit
                else:
                    kf = scale_factor(meth, rng, true_height_m=H_true, fitted_height_m=H_fit, obs=obs, cam=cam)
                scale_rel[meth].append((H_fit * kf / H_true - 1.0) * 100)
                for k in MEASUREMENT_NAMES:
                    errs[meth][k].append(fm[k] * kf - g[k])
            # "fit scale" = the metric scale implied by fitting at the true depth (no extra error)
        e2e[cname] = {
            "noise": nl.__dict__,
            "silhouette_breadths": use_br,
            "clothing": clothing or "none (nude synthetic body)",
            "scale_relative_error_pct": {m: stats(v) for m, v in scale_rel.items()},
            "measurement_error_cm": {m: {k: stats(v) for k, v in d.items()} for m, d in errs.items()},
            "level_fallbacks_on_fitted_meshes": fallback_counts,
            "phenotype_param_mae": dict(zip(PHENOTYPES, np.round(np.abs(np.array(param_err)).mean(0), 3).tolist())),
        }
        mae = e2e[cname]["measurement_error_cm"]["oracle_scale"]
        print(f"[{cname}] oracle-scale MAE cm: " + ", ".join(f"{k}={mae[k]['mae']}" for k in MEASUREMENT_NAMES), flush=True)

    result = {
        "task": "B-2",
        "data": "synthetic Anny bodies only (no real people); seed-reproducible",
        "seed": args.seed,
        "n_bodies": len(bodies),
        "rejected_by_stature_filter": rejected,
        "gt_level_fallbacks": gt_fallbacks,
        "population": {
            "phenotype_ranges": "gender U(0,1), age U(0.62,0.9), muscle U(0.2,0.8), weight U(0.15,0.85), height U(0.1,0.9), proportions U(0,0.6); stature filter 150-200 cm",
            "gt_summary_cm": {k: {"min": round(float(v.min()), 1), "mean": round(float(v.mean()), 1), "max": round(float(v.max()), 1)} for k, v in gt_arr.items()},
        },
        "camera": cam.__dict__,
        "gt_scan_step_m": GT_STEP,
        "production_scan_step_m": PROD_STEP,
        "algorithm_checks": checks,
        "end_to_end": e2e,
        "fit_seconds_untimed_run": stats(fit_seconds),
        "environment": {
            "python": platform.python_version(),
            "torch": torch.__version__,
            "device": "cpu (GPU not used)",
            "platform": platform.platform(),
        },
        "wall_seconds": round(time.perf_counter() - t_start, 1),
    }
    (out_dir / "accuracy.json").write_text(json.dumps(result, indent=1), encoding="utf-8")
    # Per-body synthetic records (phenotype + GT): synthetic data only.
    recs = [{"phenotype": b.phenotype, "gt_cm": clean(g)} for b, g in zip(bodies, gt)]
    (out_dir / "synthetic-population.json").write_text(json.dumps(recs, indent=1), encoding="utf-8")
    print(f"done in {result['wall_seconds']} s", flush=True)


if __name__ == "__main__":
    main()
