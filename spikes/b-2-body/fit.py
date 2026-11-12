"""Synthetic observation model, Anny shape fit and scale recovery (B-2 spike).

Pipeline under test (warm loop, one person standing in A-pose facing the camera):
  1. Simulated MediaPipe-like 2D landmarks (21 of the 33 BlazePose names:
     face 5, arms 6, hips 2, legs 4, heels 2, foot index 2) from a pinhole
     camera, with a per-body systematic bias plus per-frame jitter averaged
     over the aggregation window.
  2. Optional silhouette breadths (person-mask width at chest, waist and hip
     rows), with mask-edge noise and an optional clothing allowance.
  3. Fronto-parallel lifting of the 2D observations to a plane at depth Z.
  4. Least-squares fit of Anny's 6 phenotype parameters plus a global scale
     and a 2D translation (prior towards the population centre).
  5. Scale recovery by one of several methods, then the custom measurements.

All noise magnitudes are ASSUMPTIONS for a 720x1280 portrait camera at
~2.6 m; B-1 owns real MediaPipe error measurements. Nothing here touches a
real person.
"""
from __future__ import annotations

import dataclasses

import numpy as np
import torch
from scipy.optimize import least_squares

from body import PHENOTYPES, AnnyBody, Body
from measure import Mesh, section_loops, to_plane_2d, point_in_polygon

LANDMARKS = [
    "nose", "left_eye", "right_eye", "left_ear", "right_ear",
    "left_shoulder", "right_shoulder", "left_elbow", "right_elbow",
    "left_wrist", "right_wrist", "left_hip", "right_hip",
    "left_knee", "right_knee", "left_ankle", "right_ankle",
    "left_heel", "right_heel", "left_foot_index", "right_foot_index",
]

BREADTH_LEVELS = {"chest": 0.75, "waist": 0.40, "hip": -0.05}  # fraction hip->shoulder landmark height


@dataclasses.dataclass
class Camera:
    fx: float = 914.0  # ~70 deg vertical FOV on a 1280-px-tall portrait image
    fy: float = 914.0
    cx: float = 360.0
    cy: float = 640.0
    width: int = 720
    height: int = 1280
    camera_height_m: float = 1.30  # optical centre above the floor, level
    distance_m: float = 2.60  # camera to the body's mid-coronal plane

    def project(self, p_anny_floor: np.ndarray) -> np.ndarray:
        """Anny-frame points with the floor at z=0 -> pixel (u, v)."""
        x = p_anny_floor[..., 0]
        y = self.camera_height_m - p_anny_floor[..., 2]
        z = self.distance_m + p_anny_floor[..., 1]
        return np.stack([self.fx * x / z + self.cx, self.fy * y / z + self.cy], -1)


@dataclasses.dataclass
class NoiseLevel:
    name: str
    kp_bias_px: float  # per-body, per-landmark systematic offset (1-sigma, each axis)
    kp_jitter_px: float  # per-frame jitter (1-sigma, each axis)
    frames: int  # aggregation window
    mask_edge_px: float  # silhouette edge error per side (1-sigma)


NOISE_LEVELS = [
    NoiseLevel("ideal", 0.0, 0.0, 30, 0.0),
    NoiseLevel("good", 3.0, 3.0, 30, 1.0),
    NoiseLevel("typical", 8.0, 5.0, 30, 2.0),
    NoiseLevel("poor", 15.0, 8.0, 30, 4.0),
]


def floor_align(body: Body) -> Body:
    """Translate so that the sole is at z=0 and the root is at x=y=0."""
    z0 = body.vertices[:, 2].min()
    off = np.array([0.0, 0.0, z0])
    return Body(
        body.vertices - off,
        body.faces,
        {k: v - off for k, v in body.bones.items()},
        {},
        {k: v - off for k, v in body.landmarks.items()},
        body.phenotype,
        body.scale,
    )


def torso_loop(vertices, faces, z, centre_xy):
    o = np.array([centre_xy[0], centre_xy[1], z])
    n = np.array([0.0, 0.0, 1.0])
    loops = section_loops(Mesh(vertices, faces), o, n)
    p2 = to_plane_2d(o[None], o, n)[0]
    for lp in loops:
        if point_in_polygon(p2, to_plane_2d(lp, o, n)):
            return lp
    return None


def breadth_rows(lm: dict[str, np.ndarray]) -> dict[str, float]:
    hip = 0.5 * (lm["left_hip"][2] + lm["right_hip"][2])
    sh = 0.5 * (lm["left_shoulder"][2] + lm["right_shoulder"][2])
    return {k: hip + f * (sh - hip) for k, f in BREADTH_LEVELS.items()}


def true_silhouette_breadths(body: Body, cam: Camera, rows: dict[str, float] | None = None) -> dict[str, float]:
    """Perspective silhouette breadth of the torso at the breadth rows, lifted to depth Z (metres)."""
    rows = breadth_rows(body.landmarks) if rows is None else rows
    cxy = np.array([0.0, body.bones["spine03"][1]])
    out = {}
    for k, z in rows.items():
        lp = torso_loop(body.vertices, body.faces, z, cxy)
        if lp is None:
            out[k] = float("nan")
            continue
        X = lp[:, 0] * cam.distance_m / (cam.distance_m + lp[:, 1])
        out[k] = float(X.max() - X.min())
    return out


@dataclasses.dataclass
class Observation:
    uv: np.ndarray  # (21,2) aggregated pixel landmarks
    breadth_m: dict[str, float] | None  # lifted silhouette breadths at depth Z_true (metres)
    rows_px: dict[str, float] | None


def simulate_observation(body: Body, cam: Camera, noise: NoiseLevel, rng: np.random.Generator,
                         clothing_cm_per_side: float = 0.0) -> Observation:
    P = np.stack([body.landmarks[k] for k in LANDMARKS])
    uv = cam.project(P)
    bias = rng.normal(0.0, noise.kp_bias_px, uv.shape) if noise.kp_bias_px > 0 else 0.0
    jit = (rng.normal(0.0, noise.kp_jitter_px, (noise.frames,) + uv.shape).mean(0)
           if noise.kp_jitter_px > 0 else 0.0)
    uv_obs = uv + bias + jit
    # Breadth rows come from the NOISY landmarks (as they would in the pipeline).
    xz = lift(uv_obs, cam, cam.distance_m)
    noisy_lm = {n: np.array([xz[j, 0], 0.0, xz[j, 1]]) for j, n in enumerate(LANDMARKS)}
    br = true_silhouette_breadths(body, cam, rows=breadth_rows(noisy_lm))
    mpp = cam.distance_m / cam.fx  # metres per pixel at depth Z
    br_obs = {}
    for k, b in br.items():
        e = rng.normal(0.0, noise.mask_edge_px, 2).sum() * mpp if noise.mask_edge_px > 0 else 0.0
        br_obs[k] = b + 2 * clothing_cm_per_side / 100.0 + e
    return Observation(uv_obs, br_obs, None)


def lift(uv: np.ndarray, cam: Camera, Z: float) -> np.ndarray:
    """Fronto-parallel lifting to depth Z; returns Anny-frame (x, z) with floor at z=0."""
    X = (uv[:, 0] - cam.cx) * Z / cam.fx
    Y = (uv[:, 1] - cam.cy) * Z / cam.fy
    return np.stack([X, cam.camera_height_m - Y], -1)


class Fitter:
    """Fits Anny phenotype + scale + translation to lifted landmarks (+ breadths)."""

    def __init__(self, ab: AnnyBody, prior_weight_m: float = 0.01, use_breadths: bool = True):
        self.ab = ab
        self.prior_w = prior_weight_m
        self.use_breadths = use_breadths
        # Main-component faces (topology is fixed; eyes/teeth dropped once).
        b = ab.make({k: 0.5 for k in PHENOTYPES})
        self.main_faces = b.faces[_main_face_mask(b.vertices, b.faces)]

    def _predict(self, phen_batch: np.ndarray):
        out, kps = self.ab.forward_batch(np.clip(phen_batch, -0.1, 1.1))
        res = []
        for i in range(phen_batch.shape[0]):
            v = out["vertices"][i].cpu().numpy().astype(np.float64)
            k = kps[i].cpu().numpy().astype(np.float64)
            heads = out["bone_poses"][i, :, :3, 3].cpu().numpy().astype(np.float64)
            z0 = v[:, 2].min()
            v = v - [0, 0, z0]
            k = k - [0, 0, z0]
            heads = heads - [0, 0, z0]
            labels = self.ab.kp_labels
            name_map = {"left_foot_index": "left_big_toe", "right_foot_index": "right_big_toe"}
            L = np.stack([k[labels.index(name_map.get(n, n))] for n in LANDMARKS])
            br = None
            if self.use_breadths:
                lmd = {n: L[j] for j, n in enumerate(LANDMARKS)}
                rows = breadth_rows(lmd)
                cxy = np.array([0.0, heads[self.ab.bone_labels.index("spine03")][1]])
                br = {}
                for kk, z in rows.items():
                    lp = torso_loop(v, self.main_faces, z, cxy)
                    br[kk] = lp[:, :2] if lp is not None else None
            res.append((L, br))
        return res

    def _residual_from(self, pred, s, tx, tz, obs_xz, obs_br, theta):
        """Model landmarks are placed at depth Z (scaled by s, shifted by tx/tz in the
        frontal plane) and lifted with the same perspective model as the observations."""
        L, br = pred
        Z, hc = self.cam.distance_m, self.cam.camera_height_m
        x, y, z = L[:, 0] * s + tx, L[:, 1] * s, L[:, 2] * s + tz
        persp = Z / (Z + y)
        px = x * persp
        pz = hc - (hc - z) * persp
        r = [px - obs_xz[:, 0], pz - obs_xz[:, 1]]
        if self.use_breadths and obs_br is not None:
            rb = []
            for k in BREADTH_LEVELS:
                lp = br[k]
                if lp is None:
                    rb.append(1.0)
                    continue
                X = (lp[:, 0] * s + tx) * Z / (Z + lp[:, 1] * s)
                rb.append((X.max() - X.min()) - obs_br[k])
            r.append(np.array(rb) * 2.0)
        r.append(self.prior_w * (theta - 0.5) / 0.3)
        r = np.concatenate(r)
        return np.nan_to_num(r, nan=1.0)

    def fit(self, obs_xz: np.ndarray, obs_br: dict | None, cam: "Camera", x0=None, max_nfev: int = 30):
        self.cam = cam
        if x0 is None:
            x0 = np.array([0.5] * 6 + [1.0, 0.0, 0.0])
        eps = 0.01
        cache = {}

        def preds(theta):
            key = tuple(np.round(theta, 12))
            if key not in cache:
                batch = np.vstack([theta] + [theta + eps * np.eye(6)[j] for j in range(6)])
                cache.clear()
                cache[key] = self._predict(batch)
            return cache[key]

        def fun(x):
            theta, s, tx, tz = x[:6], x[6], x[7], x[8]
            return self._residual_from(preds(theta)[0], s, tx, tz, obs_xz, obs_br, theta)

        def jac(x):
            theta, s, tx, tz = x[:6], x[6], x[7], x[8]
            P = preds(theta)
            r0 = self._residual_from(P[0], s, tx, tz, obs_xz, obs_br, theta)
            J = np.zeros((len(r0), 9))
            for j in range(6):
                th = theta + eps * np.eye(6)[j]
                J[:, j] = (self._residual_from(P[j + 1], s, tx, tz, obs_xz, obs_br, th) - r0) / eps
            ds = 1e-4
            J[:, 6] = (self._residual_from(P[0], s + ds, tx, tz, obs_xz, obs_br, theta) - r0) / ds
            J[:, 7] = (self._residual_from(P[0], s, tx + ds, tz, obs_xz, obs_br, theta) - r0) / ds
            J[:, 8] = (self._residual_from(P[0], s, tx, tz + ds, obs_xz, obs_br, theta) - r0) / ds
            return J

        lb = [0.0] * 6 + [0.7, -0.5, -0.5]
        ub = [1.0] * 6 + [1.4, 0.5, 0.5]
        sol = least_squares(fun, x0, jac=jac, bounds=(lb, ub), max_nfev=max_nfev, x_scale="jac")
        return sol


def _main_face_mask(vertices, faces) -> np.ndarray:
    from scipy.sparse import coo_matrix
    from scipy.sparse.csgraph import connected_components

    V = len(vertices)
    rows = np.concatenate([faces[:, 0], faces[:, 1], faces[:, 2]])
    cols = np.concatenate([faces[:, 1], faces[:, 2], faces[:, 0]])
    g = coo_matrix((np.ones(len(rows)), (rows, cols)), shape=(V, V))
    _, labels = connected_components(g, directed=False)
    fl = labels[faces[:, 0]]
    return fl == np.bincount(fl).argmax()


# --------------------------------------------------------------------------
# Scale recovery
# --------------------------------------------------------------------------
# Each method returns k = (estimated metric scale) / (scale used for the fit).
# The shape fit runs on landmarks lifted at the TRUE depth, so k = 1 means a
# perfect scale. Lifting is linear in Z, so fitting at Z_est is equivalent to
# fitting at Z_true and multiplying by Z_est / Z_true (prior effects aside).

SCALE_METHODS = ["user_height_self_report", "user_height_measured", "floor_plane_camera_height",
                 "standing_spot_marker", "handheld_card", "population_prior"]

HEEL_HEIGHT_M = 0.034  # mean Anny body (all phenotypes 0.5), heel landmark above the sole
HEEL_BEHIND_M = 0.037  # mean Anny body, heel landmark behind the root (mid-coronal) plane

# Contract enum for BodyModel.scale.method / Measurements.scale.method
SCALE_METHOD_CONTRACT = {
    "user_height_self_report": "user_height",
    "user_height_measured": "user_height",
    "floor_plane_camera_height": "camera_height_calibration",
    "standing_spot_marker": "reference_object",
    "handheld_card": "reference_object",
    "population_prior": "none",
}


def scale_factor(method: str, rng: np.random.Generator, *, true_height_m: float, fitted_height_m: float,
                 obs: Observation, cam: Camera) -> float:
    Z = cam.distance_m
    if method == "user_height_self_report":
        # Self-reported stature: mean over-report ~1 cm, SD ~2 cm (assumption from survey literature).
        h_user = true_height_m + rng.normal(0.01, 0.02)
        return h_user / fitted_height_m
    if method == "user_height_measured":
        h_user = true_height_m + rng.normal(0.0, 0.005)
        return h_user / fitted_height_m
    if method == "floor_plane_camera_height":
        # Level camera at known height. The heel landmark sits above the sole and behind the
        # mid-coronal plane; the method corrects both with constants taken from the MEAN Anny
        # body (heel 3.4 cm above the sole, 3.7 cm behind the root plane). Per-person deviations
        # from these constants remain as error. Real MediaPipe heel offsets must be measured (B-1).
        # Z_heel = f * (h_c - h_heel) / (v_heel - c_y); Z_body = Z_heel - d_heel.
        # Calibration errors: camera height SD 1 cm, pitch SD 0.3 deg; heel rows carry landmark noise.
        hc = cam.camera_height_m + rng.normal(0.0, 0.01)
        pitch = np.deg2rad(rng.normal(0.0, 0.3))
        v_heel = 0.5 * (obs.uv[LANDMARKS.index("left_heel"), 1] + obs.uv[LANDMARKS.index("right_heel"), 1])
        v_heel = v_heel + cam.fy * np.tan(pitch)
        Z_est = cam.fy * (hc - HEEL_HEIGHT_M) / (v_heel - cam.cy) - HEEL_BEHIND_M
        return Z_est / Z
    if method == "standing_spot_marker":
        # Installed floor mark at a calibrated distance (SD 1 cm); the person stands on it,
        # foot placement / body-plane offset SD 5 cm.
        Z_est = Z + rng.normal(0.0, 0.01) + rng.normal(0.0, 0.05)
        return Z_est / Z
    if method == "handheld_card":
        # ID-1 card (85.6 mm) held flat at the chest, detected width SD 1 px; the card sits
        # ~10 cm (SD 3 cm) in front of the mid-coronal plane, which the method corrects by +10 cm.
        W = 0.0856
        z_card = Z - rng.normal(0.10, 0.03)
        w_px = cam.fx * W / z_card + rng.normal(0.0, 1.0)
        Z_est = cam.fx * W / w_px + 0.10
        return Z_est / Z
    if method == "population_prior":
        # No metric cue: stature assumed to be the synthetic population mean (set by caller).
        return np.nan
    raise ValueError(method)
