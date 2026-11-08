"""Validate hand-written example instances against contracts/*.schema.json.

Usage: python -I check_examples.py <repo_root>
All examples are synthetic (source.kind = mock); no customer data.
"""
import copy
import glob
import json
import os
import sys

import yaml
from jsonschema import Draft202012Validator, FormatChecker
from referencing import Registry, Resource

root = sys.argv[1]
schemas = {}
for f in sorted(glob.glob(os.path.join(root, "contracts", "*.schema.json"))):
    s = json.load(open(f, encoding="utf-8"))
    schemas[os.path.basename(f).split(".")[0]] = s
registry = Registry().with_resources(
    [(s["$id"], Resource.from_contents(s)) for s in schemas.values()]
)


def check(name, instance):
    v = Draft202012Validator(schemas[name], registry=registry, format_checker=FormatChecker())
    return sorted(e.message[:110] for e in v.iter_errors(instance))


src = {"kind": "mock", "name": "MockExample"}
perception = {
    "contractVersion": "0.2.0", "sessionId": "s1", "frameId": 42, "timestampMs": 1234.5,
    "image": {"width": 1280, "height": 720, "processedWidth": 640, "processedHeight": 360, "calibrationId": None},
    "source": src, "primaryTrackId": 0,
    "persons": [{"trackId": 0, "bbox": [400, 50, 300, 650], "confidence": 0.9,
                 "pose2d": [{"name": "left_shoulder", "x": 600, "y": 200, "confidence": 0.95}],
                 "pose3d": [{"name": "left_shoulder", "x": 0.2, "y": -0.4, "z": 0.05, "space": "hip_relative_m"}],
                 "segmentation": {"encoding": "uint8", "width": 256, "height": 144, "ref": "msg:mask0"}}],
    "timings": {"pose": 21.0},
}
body = {
    "contractVersion": "0.2.0", "sessionId": "s1", "frameId": 42, "timestampMs": 1234.5,
    "representation": "proxy_capsules", "trackingState": "tracking",
    "coordinateSpace": {"frame": "camera", "handedness": "right", "units": "m", "up": "-y", "forward": "+z", "calibrationId": None},
    "scale": {"metric": False, "method": "none"},
    "skeleton": {"joints": [{"name": "left_wrist", "position": [0.3, 0.1, 2.0]}]},
    "mesh": {"ref": "res:mesh-3", "version": 3, "posed": False, "vertexCount": 100, "faceCount": 196},
    "source": src,
}
meas = {
    "contractVersion": "0.2.0", "sessionId": "s1", "timestampMs": 1234.5, "bodyModelFrameId": 42,
    "units": "cm", "scale": {"metric": True, "method": "user_height", "relativeUncertainty": 0.03},
    "measurements": [{"name": "chest_girth", "value": 96.0, "uncertainty": 6.0, "status": "estimate_unvalidated"}],
    "source": src,
}
fit = {
    "contractVersion": "0.2.0", "sessionId": "s1", "frameId": 42, "timestampMs": 1234.5, "coordinateFrame": "camera",
    "items": [{"productId": "p1", "visible": True, "mode": "rigid_attach", "sizeBasis": "default",
               "transform": {"position": [0, 0, 2], "rotation": [0, 0, 0, 1], "scale": [1, 1, 1]},
               "deformedVerticesRef": None}],
    "source": src,
}
calib = {
    "contractVersion": "0.1.0", "calibrationId": "cal-nominal-1280x720", "status": "nominal_estimate",
    "image": {"width": 1280, "height": 720},
    "intrinsics": {"fx": 1000.0, "fy": 1000.0, "cx": 640.0, "cy": 360.0, "nominalHorizontalFovDeg": 65.0},
    "method": "nominal_fov", "reprojectionErrorPx": None, "createdAt": "2026-11-08T12:00:00Z",
}
product = {
    "contractVersion": "0.2.0", "productId": "p1", "sku": "PLACEHOLDER-1", "category": "necklace", "name": "Placeholder torus",
    "dimensions": {"boundingBoxM": [0.2, 0.25, 0.01], "source": "estimated"},
    "asset": {"uri": "/assets/placeholder-torus.glb", "format": "glb", "sha256": "0" * 64, "placeholder": True},
    "provenance": {"sourceImages": [], "imageRights": "n/a (procedural)", "method": "placeholder", "processingSteps": ["procedural"]},
    "approval": {"status": "approved"},
}
env = lambda **kw: {"contractVersion": "0.1.0", "sessionId": "s1", "seq": 7, **kw}
frame_msg = env(type="frame", frameId=42, timestampMs=1234.5,
                payload={"width": 640, "height": 360, "pixelFormat": "RGBA8", "captureWidth": 1280, "captureHeight": 720, "ref": "msg:px"},
                blobs=[{"id": "px", "byteOffset": 0, "byteLength": 921600, "dtype": "uint8", "shape": [360, 640, 4]}])
perc_msg = env(type="perception_frame", frameId=42, timestampMs=1234.5, payload=perception,
               blobs=[{"id": "mask0", "byteOffset": 0, "byteLength": 36864, "dtype": "uint8", "shape": [144, 256]}])
status_msg = env(type="stage_status", frameId=None, payload={"stage": "perception", "status": "degraded", "kind": "mock", "reason": "no_person"})

valid = [
    ("perception-frame", perception), ("body-model", body), ("measurements", meas), ("fit-state", fit),
    ("camera-calibration", calib), ("product-asset", product),
    ("stream-envelope", frame_msg), ("stream-envelope", perc_msg), ("stream-envelope", status_msg),
    ("stream-envelope", env(type="body_model", frameId=42, timestampMs=1234.5, payload=body)),
    ("stream-envelope", env(type="session_ended", payload={"reason": "user_ended", "deletedAt": "2026-11-08T12:05:00Z"})),
]

bad = []
b = copy.deepcopy(body); b["coordinateSpace"]["up"] = "+y"; bad.append(("body-model", "up=+y (non-canonical axes)", b))
b = copy.deepcopy(perception); b["persons"][0]["segmentation"]["ref"] = "C:/temp/mask.bin"; bad.append(("perception-frame", "mask ref is a file path", b))
b = copy.deepcopy(perception); del b["persons"][0]["pose3d"][0]["space"]; bad.append(("perception-frame", "pose3d without space", b))
b = copy.deepcopy(meas); b["scale"]["metric"] = False; bad.append(("measurements", "non-metric scale with estimated girth", b))
b = copy.deepcopy(product); b["asset"]["uri"] = "https://cdn.example.com/x.glb"; bad.append(("product-asset", "external asset URL", b))
b = copy.deepcopy(fit); del b["items"][0]["visible"]; bad.append(("fit-state", "item without visible", b))
b = copy.deepcopy(frame_msg); del b["blobs"]; bad.append(("stream-envelope", "frame without pixel blob", b))
b = copy.deepcopy(perc_msg); b["payload"]["contractVersion"] = "0.1.0"; bad.append(("stream-envelope", "perception payload at old version 0.1.0", b))
b = copy.deepcopy(status_msg); b["blobs"] = [frame_msg["blobs"][0]]; bad.append(("stream-envelope", "stage_status carrying a blob", b))

fails = 0
for name, inst in valid:
    errs = check(name, inst)
    print(("PASS valid   " if not errs else "FAIL valid   ") + name + ("" if not errs else f" {errs}"))
    fails += bool(errs)
for name, label, inst in bad:
    errs = check(name, inst)
    print(("PASS reject  " if errs else "FAIL accept  ") + f"{name}: {label}" + (f" -> {errs[0]}" if errs else ""))
    fails += not errs

api = yaml.safe_load(open(os.path.join(root, "contracts", "session-api.openapi.yaml"), encoding="utf-8"))
for f in ("./measurements.schema.json", "./product-asset.schema.json", "./camera-calibration.schema.json"):
    ok = os.path.exists(os.path.join(root, "contracts", f))
    print(("PASS " if ok else "FAIL ") + f"openapi external ref exists: {f}")
    fails += not ok
print("TOTAL failures:", fails)
sys.exit(1 if fails else 0)
