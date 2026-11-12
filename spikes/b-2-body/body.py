"""Anny body wrapper for the B-2 spike (synthetic bodies only).

Anny (NAVER, Apache-2.0 code, CC0 MakeHuman/MPFB2 assets) is used with its
default "anny" topology only. The SMPL/SMPL-X topologies (non-commercial
download) are never requested, and `netguard` blocks the network anyway.

Anny frame: metres, Z up, X lateral (body's left = +X), -Y = body front.
`anny_to_camera` converts to the contract camera frame (ADR-0004: OpenCV,
x right in the unmirrored image, y down, z forward from the camera).
"""
from __future__ import annotations

import netguard  # noqa: F401  (must be first: blocks network, sets cache dir)

import dataclasses
import os
import sys
import time
import warnings

import numpy as np
import torch

# NVIDIA Warp (anny's optional fast skinning) ships NVIDIA-EULA CUDA/NVRTC/libmathdx
# binaries. Block it so that Anny falls back to pure-torch LBS. Set
# VTOM_B2_ALLOW_WARP=1 to allow it (not used for any B-2 evidence after 2026-11-09 14:00).
if os.environ.get("VTOM_B2_ALLOW_WARP") != "1":
    sys.modules.setdefault("warp", None)  # `import warp` -> ImportError
    warnings.filterwarnings("ignore", message="Fallback to lbs skinning")

import anny  # noqa: E402
from anny.keypoints import KeypointsRegressor  # noqa: E402

PHENOTYPES = ["gender", "age", "muscle", "weight", "height", "proportions"]

# Anny's built-in COCO-WholeBody-style regressor also gives heels and toes;
# MediaPipe Pose has heels and foot indices (between big and small toe).
EXTRA_COCO_LANDMARKS = {
    "left_heel": "left_heel",
    "right_heel": "right_heel",
    "left_foot_index": "left_big_toe",
    "right_foot_index": "right_big_toe",
}

COCO_TO_MEDIAPIPE = {
    "nose": "nose",
    "left_eye": "left_eye",
    "right_eye": "right_eye",
    "left_ear": "left_ear",
    "right_ear": "right_ear",
    "left_shoulder": "left_shoulder",
    "right_shoulder": "right_shoulder",
    "left_elbow": "left_elbow",
    "right_elbow": "right_elbow",
    "left_wrist": "left_wrist",
    "right_wrist": "right_wrist",
    "left_hip": "left_hip",
    "right_hip": "right_hip",
    "left_knee": "left_knee",
    "right_knee": "right_knee",
    "left_ankle": "left_ankle",
    "right_ankle": "right_ankle",
}


@dataclasses.dataclass
class Body:
    """One synthetic body in the Anny frame (metres)."""

    vertices: np.ndarray  # (V, 3)
    faces: np.ndarray  # (F, 3)
    bones: dict[str, np.ndarray]  # bone label -> head position (3,)
    bone_tails: dict[str, np.ndarray]
    landmarks: dict[str, np.ndarray]  # MediaPipe-named landmark -> (3,)
    phenotype: dict[str, float]
    scale: float = 1.0

    def scaled(self, s: float) -> "Body":
        """Uniformly scaled copy about the sole centre (floor contact stays at z_min)."""
        z0 = self.vertices[:, 2].min()
        origin = np.array([0.0, 0.0, z0])

        def f(p):
            return (p - origin) * s + origin

        return Body(
            vertices=f(self.vertices),
            faces=self.faces,
            bones={k: f(v) for k, v in self.bones.items()},
            bone_tails={k: f(v) for k, v in self.bone_tails.items()},
            landmarks={k: f(v) for k, v in self.landmarks.items()},
            phenotype=dict(self.phenotype),
            scale=self.scale * s,
        )


class AnnyBody:
    """Loads Anny once and generates bodies from phenotype values."""

    def __init__(self, skinning: str = "lbs", dtype=torch.float32):
        t0 = time.perf_counter()
        self.model = anny.Anny().to(dtype=dtype)
        # Pure-torch LBS: avoids NVIDIA Warp kernels (and their user-profile kernel cache).
        self.model.set_skinning_method(skinning)
        self.model.eval()
        self.dtype = dtype
        self.kp = KeypointsRegressor.coco(self.model)
        self.kp_labels = list(self.kp.labels) if hasattr(self.kp, "labels") else None
        self.faces = self.model.faces.cpu().numpy().astype(np.int64)
        if self.faces.shape[1] == 4:
            self.faces = self.model.get_triangular_faces().cpu().numpy().astype(np.int64)
        self.bone_labels = list(self.model.bone_labels)
        self.load_seconds = time.perf_counter() - t0
        self._pose = torch.eye(4, dtype=dtype)[None, None].repeat(1, self.model.bone_count, 1, 1)

    def pose_tensor(self, rotations: dict[str, tuple[np.ndarray, float]] | None = None, batch: int = 1):
        """Rest pose plus optional per-bone axis-angle rotations (bone-local)."""
        P = self._pose.repeat(batch, 1, 1, 1).clone()
        if rotations:
            for bone, (axis, angle) in rotations.items():
                i = self.bone_labels.index(bone)
                ax = torch.as_tensor(axis, dtype=self.dtype)
                ax = ax / ax.norm()
                R = _axis_angle(ax, float(angle))
                P[:, i, :3, :3] = R
        return P

    @torch.no_grad()
    def forward_batch(self, phen: np.ndarray, pose=None):
        """phen: (B, 6) in PHENOTYPES order. Returns vertices (B,V,3), bone heads/tails, coco kps."""
        phen_t = torch.as_tensor(phen, dtype=self.dtype)
        B = phen_t.shape[0]
        P = self.pose_tensor(batch=B) if pose is None else pose.expand(B, -1, -1, -1)
        kw = {k: phen_t[:, i] for i, k in enumerate(PHENOTYPES)}
        out = self.model(pose_parameters=P, phenotype_kwargs=kw)
        kps = self.kp(out)
        return out, kps

    def make(self, phenotype: dict[str, float], pose=None) -> Body:
        phen = np.array([[phenotype[k] for k in PHENOTYPES]], dtype=np.float64)
        out, kps = self.forward_batch(phen, pose)
        return self._to_body(out, kps, 0, phenotype)

    def _to_body(self, out, kps, b, phenotype) -> Body:
        v = out["vertices"][b].cpu().numpy().astype(np.float64)
        # Posed bone heads = translation part of the posed bone frames.
        heads = out["bone_poses"][b, :, :3, 3].cpu().numpy().astype(np.float64)
        bones = {lab: heads[i] for i, lab in enumerate(self.bone_labels)}
        btails = {}
        lm = {}
        k = kps[b].cpu().numpy().astype(np.float64)
        labels = self.kp_labels or [f"kp{i}" for i in range(k.shape[0])]
        for i, lab in enumerate(labels):
            if lab in COCO_TO_MEDIAPIPE:
                lm[COCO_TO_MEDIAPIPE[lab]] = k[i]
        for name, coco in EXTRA_COCO_LANDMARKS.items():
            if coco in labels:
                lm[name] = k[labels.index(coco)]
        return Body(v, self.faces, bones, btails, lm, dict(phenotype))


def _axis_angle(axis: torch.Tensor, angle: float) -> torch.Tensor:
    x, y, z = axis.tolist()
    c, s = np.cos(angle), np.sin(angle)
    C = 1 - c
    return torch.tensor(
        [
            [c + x * x * C, x * y * C - z * s, x * z * C + y * s],
            [y * x * C + z * s, c + y * y * C, y * z * C - x * s],
            [z * x * C - y * s, z * y * C + x * s, c + z * z * C],
        ],
        dtype=axis.dtype,
    )


def anny_to_camera(p: np.ndarray, distance_m: float, camera_height_m: float) -> np.ndarray:
    """Anny frame (Z up, -Y front, feet at z=0 assumed) -> contract camera frame.

    The person faces the camera, standing `distance_m` in front of it, with
    the camera optical centre `camera_height_m` above the floor, level.
    Camera frame: x right in the unmirrored image, y down, z forward.
    The person's left (+X in Anny) appears on the image right, so x_cam = +X.
    """
    p = np.asarray(p, dtype=np.float64)
    out = np.empty_like(p)
    out[..., 0] = p[..., 0]
    out[..., 1] = camera_height_m - p[..., 2]
    out[..., 2] = distance_m + p[..., 1]
    return out


def sample_adult_phenotypes(rng: np.random.Generator, n: int) -> list[dict[str, float]]:
    """Synthetic adult population over Anny's phenotype space (not a census model)."""
    out = []
    for _ in range(n):
        out.append(
            {
                "gender": float(rng.uniform(0.0, 1.0)),
                "age": float(rng.uniform(0.62, 0.9)),
                "muscle": float(rng.uniform(0.2, 0.8)),
                "weight": float(rng.uniform(0.15, 0.85)),
                "height": float(rng.uniform(0.1, 0.9)),
                "proportions": float(rng.uniform(0.0, 0.6)),
            }
        )
    return out
