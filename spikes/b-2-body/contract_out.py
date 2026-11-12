"""Contract-shaped outputs (BodyModel 0.2.0, Measurements 0.2.0) from a synthetic body.

Spike adapter only: shows that the Anny representation and the custom
measurements fit the existing contracts without a contract change. Values
are synthetic (source.kind = "fixture"); nothing here is a real person.
"""
from __future__ import annotations

import json
import math
import pathlib

import numpy as np

from body import Body, anny_to_camera

ROOT = pathlib.Path(__file__).resolve().parents[2]
CONTRACTS = ROOT / "contracts"

# contract joint name -> (Anny bone whose head is the joint, parent contract joint)
JOINTS = {
    "pelvis": ("root", None),
    "spine_mid": ("spine03", "pelvis"),
    "chest": ("spine01", "spine_mid"),
    "neck": ("neck01", "chest"),
    "head": ("head", "neck"),
    "left_shoulder": ("upperarm01.L", "chest"),
    "left_elbow": ("lowerarm01.L", "left_shoulder"),
    "left_wrist": ("wrist.L", "left_elbow"),
    "right_shoulder": ("upperarm01.R", "chest"),
    "right_elbow": ("lowerarm01.R", "right_shoulder"),
    "right_wrist": ("wrist.R", "right_elbow"),
    "left_hip": ("upperleg01.L", "pelvis"),
    "left_knee": ("lowerleg01.L", "left_hip"),
    "left_ankle": ("foot.L", "left_knee"),
    "right_hip": ("upperleg01.R", "pelvis"),
    "right_knee": ("lowerleg01.R", "right_hip"),
    "right_ankle": ("foot.R", "right_knee"),
}

TOPOLOGY_ID = "anny-0.6.2-makehuman-default-main-component"
METHOD_REF = "b2-spike/measure.py@2026-11-09 (custom plane-section + taut-tape hull); evidence/2026-11-09-b2-body"


def body_model(body: Body, measurements_cm: dict[str, float], *, scale_method: str, scale_rel_unc: float | None,
               distance_m: float = 2.6, camera_height_m: float = 1.3, frame_id: int = 0,
               session_id: str = "synthetic-b2", vertex_count: int | None = None, face_count: int | None = None) -> dict:
    metric = scale_method != "none"
    joints = []
    for name, (bone, parent) in JOINTS.items():
        p = anny_to_camera(body.bones[bone], distance_m, camera_height_m)
        joints.append({"name": name, "parent": parent, "position": [round(float(x), 5) for x in p], "confidence": 1.0})
    r = lambda g: round(measurements_cm[g] / (2 * math.pi) / 100.0, 4)  # noqa: E731  (girth cm -> radius m)
    colliders = [
        {"kind": "capsule", "joint": "pelvis", "joint2": "chest", "radius": r("waist_girth")},
        {"kind": "capsule", "joint": "neck", "joint2": "head", "radius": r("neck_girth")},
        {"kind": "capsule", "joint": "left_elbow", "joint2": "left_wrist", "radius": r("wrist_girth")},
        {"kind": "capsule", "joint": "right_elbow", "joint2": "right_wrist", "radius": r("wrist_girth")},
    ]
    return {
        "contractVersion": "0.2.0",
        "sessionId": session_id,
        "frameId": frame_id,
        "timestampMs": 0.0,
        "representation": "parametric_model",
        "trackingState": "tracking",
        "coordinateSpace": {"frame": "camera", "handedness": "right", "units": "m", "up": "-y", "forward": "+z",
                            "calibrationId": None},
        "scale": {"metric": metric, "method": scale_method, "relativeUncertainty": scale_rel_unc},
        "skeleton": {"joints": joints},
        "mesh": {"ref": "mem:anny-b2-0", "version": 0, "posed": True, "format": "float32-interleaved",
                 "vertexCount": int(vertex_count if vertex_count is not None else len(body.vertices)),
                 "faceCount": int(face_count if face_count is not None else len(body.faces)),
                 "topologyId": TOPOLOGY_ID},
        "colliders": colliders,
        "source": {"kind": "fixture", "name": "b2-synthetic-anny"},
    }


def measurements(measurements_cm: dict[str, float], uncertainty_cm: dict[str, float], *, scale_method: str,
                 scale_rel_unc: float | None, frame_id: int = 0, session_id: str = "synthetic-b2") -> dict:
    metric = scale_method != "none"
    items = []
    for name, v in measurements_cm.items():
        if name.startswith("_"):
            continue
        it = {"name": name, "value": round(float(v), 2), "uncertainty": round(float(uncertainty_cm[name]), 2),
              "status": "estimate_unvalidated" if metric else "user_provided", "methodRef": METHOD_REF}
        if name in ("arm_length", "wrist_girth"):
            it["side"] = "left"
        items.append(it)
    return {
        "contractVersion": "0.2.0",
        "sessionId": session_id,
        "timestampMs": 0.0,
        "bodyModelFrameId": frame_id,
        "aggregation": {"frameCount": 30, "firstFrameId": 0, "method": "robust_fit"},
        "units": "cm",
        "scale": {"metric": metric, "method": scale_method, "relativeUncertainty": scale_rel_unc, "calibrationId": None},
        "measurements": items,
        "source": {"kind": "fixture", "name": "b2-synthetic-anny"},
    }


def uncertainty_from_accuracy(acc: dict, condition: str, method: str) -> dict[str, float]:
    """1-sigma per measurement = RMS error (bias and spread) of the synthetic study for that condition/method.

    A lower bound for real people: synthetic bodies, no clothing, model-consistent shapes.
    """
    d = acc["end_to_end"][condition]["measurement_error_cm"][method]
    return {k: math.sqrt(v["bias"] ** 2 + v["sd"] ** 2) for k, v in d.items() if v.get("n", 0) > 0}


def validate(instance: dict, schema_file: str) -> list[str]:
    import jsonschema

    schema = json.loads((CONTRACTS / schema_file).read_text(encoding="utf-8"))
    v = jsonschema.Draft202012Validator(schema)
    return [f"{list(e.path)}: {e.message}" for e in v.iter_errors(instance)]


def _np(x):
    return x.tolist() if isinstance(x, np.ndarray) else x
