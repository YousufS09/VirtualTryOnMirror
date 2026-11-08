"""Validate hand-written example instances against the v0.3 contract set.

Usage (from anywhere): python -I check_examples.py <repo_root>

Covers contracts/*.schema.json AND the component/parameter schemas inside
contracts/session-api.openapi.yaml (OpenAPI 3.1 schema objects are JSON Schema
draft 2020-12). All examples are synthetic (source.kind = mock, made-up ids and
tokens); no customer data, no camera frames.
"""
import copy
import glob
import json
import os
import sys

import yaml
from jsonschema import Draft202012Validator, FormatChecker
from referencing import Registry, Resource
from referencing.jsonschema import DRAFT202012

root = sys.argv[1]
cdir = os.path.join(root, "contracts")
BASE = "file:///contracts/"
API_URI = BASE + "session-api.openapi.yaml"

schemas = {}
resources = []
for f in sorted(glob.glob(os.path.join(cdir, "*.schema.json"))):
    s = json.load(open(f, encoding="utf-8"))
    schemas[os.path.basename(f).split(".")[0]] = s
    r = Resource.from_contents(s)
    resources += [(s["$id"], r), (BASE + os.path.basename(f), r)]
api = yaml.safe_load(open(os.path.join(cdir, "session-api.openapi.yaml"), encoding="utf-8"))
resources.append((API_URI, Resource(contents=api, specification=DRAFT202012)))
registry = Registry().with_resources(resources)

fails = 0


def errors(schema, instance):
    v = Draft202012Validator(schema, registry=registry, format_checker=FormatChecker())
    return sorted(e.message[:120] for e in v.iter_errors(instance))


def contract(name):
    return schemas[name]


def component(name):
    return {"$ref": API_URI + "#/components/schemas/" + name}


def param_schema(path, pname):
    item = api["paths"][path]
    for p in item.get("parameters", []):
        if p.get("name") == pname:
            return p["schema"]
    raise KeyError(pname)


def expect_valid(label, schema, inst):
    global fails
    errs = errors(schema, inst)
    print(("PASS valid   " if not errs else "FAIL valid   ") + label + ("" if not errs else f" {errs}"))
    fails += bool(errs)


def expect_reject(label, schema, inst):
    global fails
    errs = errors(schema, inst)
    print(("PASS reject  " if errs else "FAIL accept  ") + label + (f" -> {errs[0]}" if errs else ""))
    fails += not errs


def expect_true(label, cond):
    global fails
    print(("PASS check   " if cond else "FAIL check   ") + label)
    fails += not cond


# ---------------------------------------------------------------- meta-check of OpenAPI schemas
for cname, cs in api["components"]["schemas"].items():
    Draft202012Validator.check_schema(cs)
for path, item in api["paths"].items():
    for p in item.get("parameters", []):
        if "schema" in p:
            Draft202012Validator.check_schema(p["schema"])
print(f"OK   check_schema on {len(api['components']['schemas'])} OpenAPI component schemas and all path-parameter schemas")

# ---------------------------------------------------------------- JSON Schema contracts
src = {"kind": "mock", "name": "MockExample"}
perception = {
    "contractVersion": "0.2.0", "sessionId": "s1", "frameId": 42, "timestampMs": 1234.5,
    "image": {"width": 1280, "height": 720, "processedWidth": 640, "processedHeight": 360, "calibrationId": None},
    "source": src, "primaryTrackId": 0,
    "persons": [
        {"trackId": 0, "bbox": [400, 50, 300, 650], "confidence": 0.9,
         "pose2d": [{"name": "left_shoulder", "x": 600, "y": 200, "confidence": 0.95}],
         "pose3d": [{"name": "left_shoulder", "x": 0.2, "y": -0.4, "z": 0.05, "space": "hip_relative_m"}],
         "segmentation": {"encoding": "uint8", "width": 256, "height": 144, "ref": "msg:mask0"}},
        {"trackId": 1, "bbox": [900, 80, 200, 600], "confidence": 0.7},
    ],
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
    "contractVersion": "0.3.0", "productId": "p1", "sku": "PLACEHOLDER-1", "category": "necklace", "name": "Placeholder torus",
    "dimensions": {"boundingBoxM": [0.2, 0.25, 0.01], "source": "estimated"},
    "asset": {"uri": "/assets/placeholder-torus.glb", "format": "glb", "sha256": "0" * 64, "placeholder": True},
    "provenance": {"sourceImages": [], "imageRights": "n/a (procedural)", "method": "placeholder", "processingSteps": ["procedural"]},
    "approval": {"status": "approved"},
}


def env(**kw):
    return {"contractVersion": "0.2.0", "sessionId": "s1", "seq": 7, **kw}


frame_msg = env(type="frame", frameId=42, timestampMs=1234.5,
                payload={"width": 640, "height": 360, "pixelFormat": "RGBA8", "captureWidth": 1280, "captureHeight": 720, "ref": "msg:px"},
                blobs=[{"id": "px", "byteOffset": 0, "byteLength": 921600, "dtype": "uint8", "shape": [360, 640, 4]}])
gray_msg = env(type="frame", frameId=43, timestampMs=1268.0,
               payload={"width": 640, "height": 360, "pixelFormat": "GRAY8", "captureWidth": 1280, "captureHeight": 720, "ref": "msg:px"},
               blobs=[{"id": "px", "byteOffset": 0, "byteLength": 230400, "dtype": "uint8", "shape": [360, 640]}])
perc_msg = env(type="perception_frame", frameId=42, timestampMs=1234.5, payload=perception,
               blobs=[{"id": "mask0", "byteOffset": 0, "byteLength": 36864, "dtype": "uint8", "shape": [144, 256]}])
status_msg = env(type="stage_status", frameId=None, payload={"stage": "perception", "status": "degraded", "kind": "mock", "reason": "no_person"})

print("--- JSON Schema contracts: valid")
expect_valid("perception-frame (primary + bystander with bbox only)", contract("perception-frame"), perception)
expect_valid("body-model", contract("body-model"), body)
expect_valid("measurements", contract("measurements"), meas)
expect_valid("fit-state", contract("fit-state"), fit)
expect_valid("camera-calibration", contract("camera-calibration"), calib)
expect_valid("product-asset 0.3.0 (glb)", contract("product-asset"), product)
p2 = copy.deepcopy(product); p2["asset"]["uri"] = "/assets/ring_01.v2.glb"
expect_valid("product-asset uri with dotted segments", contract("product-asset"), p2)
p2 = copy.deepcopy(product); p2["asset"]["uri"] = "/assets/console.glb"
expect_valid("product-asset uri 'console.glb' (not a device name)", contract("product-asset"), p2)
expect_valid("stream-envelope frame RGBA8 with shape", contract("stream-envelope"), frame_msg)
expect_valid("stream-envelope frame GRAY8 with 2-D shape", contract("stream-envelope"), gray_msg)
expect_valid("stream-envelope perception_frame", contract("stream-envelope"), perc_msg)
expect_valid("stream-envelope stage_status", contract("stream-envelope"), status_msg)
expect_valid("stream-envelope body_model", contract("stream-envelope"), env(type="body_model", frameId=42, timestampMs=1234.5, payload=body))
for reason in ("user_ended", "start_timeout", "idle_timeout", "max_duration", "stream_lost", "operator", "service_shutdown"):
    expect_valid(f"stream-envelope session_ended reason={reason}", contract("stream-envelope"),
                 env(type="session_ended", payload={"reason": reason, "deletedAt": "2026-11-08T12:05:00Z"}))

print("--- JSON Schema contracts: deliberately invalid")
b = copy.deepcopy(body); b["coordinateSpace"]["up"] = "+y"
expect_reject("body-model: up=+y (non-canonical axes)", contract("body-model"), b)
b = copy.deepcopy(perception); b["persons"][0]["segmentation"]["ref"] = "C:/temp/mask.bin"
expect_reject("perception-frame: mask ref is a file path", contract("perception-frame"), b)
b = copy.deepcopy(perception); del b["persons"][0]["pose3d"][0]["space"]
expect_reject("perception-frame: pose3d without space", contract("perception-frame"), b)
b = copy.deepcopy(perception); b["persons"][0]["faceMesh"] = []
expect_reject("perception-frame: person with a faceMesh member", contract("perception-frame"), b)
b = copy.deepcopy(meas); b["scale"]["metric"] = False
expect_reject("measurements: non-metric scale with estimated girth", contract("measurements"), b)
b = copy.deepcopy(fit); del b["items"][0]["visible"]
expect_reject("fit-state: item without visible", contract("fit-state"), b)
bad_uris = {
    "external URL": "https://cdn.example.com/x.glb",
    "'..' traversal": "/assets/../logs/service.glb",
    "'..' inside the name": "/assets/a..glb",
    "leading dot": "/assets/.hidden.glb",
    "trailing dot (Windows alias)": "/assets/a.glb.",
    "device name CON.glb": "/assets/CON.glb",
    "device name nul (lower case)": "/assets/nul.glb",
    "device name LPT1.glb": "/assets/LPT1.glb",
    ".gltf extension": "/assets/x.gltf",
    "upper-case .GLB": "/assets/x.GLB",
    "percent-encoded traversal": "/assets/%2e%2e%2fx.glb",
    "backslash": "/assets/a\\b.glb",
    "space": "/assets/a b.glb",
}
for label, uri in bad_uris.items():
    b = copy.deepcopy(product); b["asset"]["uri"] = uri
    expect_reject(f"product-asset uri: {label}", contract("product-asset"), b)
b = copy.deepcopy(product); b["asset"]["format"] = "gltf"
expect_reject("product-asset: format gltf (glb only in 0.3.0)", contract("product-asset"), b)
b = copy.deepcopy(product); b["contractVersion"] = "0.2.0"
expect_reject("product-asset: old contractVersion 0.2.0", contract("product-asset"), b)
b = copy.deepcopy(frame_msg); del b["blobs"]
expect_reject("stream-envelope: frame without pixel blob", contract("stream-envelope"), b)
b = copy.deepcopy(frame_msg); del b["blobs"][0]["shape"]
expect_reject("stream-envelope: frame blob without shape", contract("stream-envelope"), b)
b = copy.deepcopy(frame_msg); b["blobs"][0]["shape"] = [921600]
expect_reject("stream-envelope: frame blob with 1-D shape", contract("stream-envelope"), b)
b = copy.deepcopy(frame_msg); b["contractVersion"] = "0.1.0"
expect_reject("stream-envelope: old contractVersion 0.1.0", contract("stream-envelope"), b)
b = copy.deepcopy(perc_msg); b["payload"]["contractVersion"] = "0.1.0"
expect_reject("stream-envelope: perception payload at old version 0.1.0", contract("stream-envelope"), b)
b = copy.deepcopy(status_msg); b["blobs"] = [frame_msg["blobs"][0]]
expect_reject("stream-envelope: stage_status carrying a blob", contract("stream-envelope"), b)
expect_reject("stream-envelope: session_ended reason 'crashed'", contract("stream-envelope"),
              env(type="session_ended", payload={"reason": "crashed", "deletedAt": "2026-11-08T12:05:00Z"}))
b = copy.deepcopy(frame_msg); b["token"] = "x"
expect_reject("stream-envelope: unknown header field", contract("stream-envelope"), b)

# ---------------------------------------------------------------- OpenAPI component schemas
SID = "AbCdEfGhIjKlMnOpQrStUv"                     # 22 chars, synthetic
TOK = "T0k3n_synthetic-example-not-a-real-secret-0"  # 43 chars, synthetic
create_req = {"noticeVersion": "notice-2026-11.v1", "userHeightCm": 172.0}
session_common = {"sessionId": SID, "state": "created", "createdAt": "2026-11-08T12:00:00Z",
                  "expiresAt": "2026-11-08T12:00:30Z", "maxEndsAt": "2026-11-08T12:15:00Z", "debugCapture": False}
session_created = {**session_common, "sessionToken": TOK}
session = {**session_common, "state": "active", "selection": {"productIds": ["p1"], "sizeOverrides": {"p1": "M"}}}
receipt = {"sessionId": SID, "deletedAt": "2026-11-08T12:05:00Z", "reason": "user_ended", "scope": "mirror-service",
           "categories": ["frames", "landmarks", "masks", "meshes", "body_shape", "measurements", "user_inputs", "session_state", "resources"],
           "retained": [], "verified": True}
receipt_dbg = {**receipt, "reason": "stream_lost", "retained": ["landmarks", "timings"]}
error = {"code": "invalid_notice_version", "message": "Request rejected.", "field": "noticeVersion"}

print("--- OpenAPI components: valid")
expect_valid("CreateSessionRequest with noticeVersion", component("CreateSessionRequest"), create_req)
expect_valid("CreateSessionRequest noticeVersion only", component("CreateSessionRequest"), {"noticeVersion": "v1"})
expect_valid("SessionCreated (POST 201) with sessionToken", component("SessionCreated"), session_created)
expect_valid("Session (GET/PUT) without token", component("Session"), session)
expect_valid("DeletionReceipt, no debug capture", component("DeletionReceipt"), receipt)
expect_valid("DeletionReceipt, stream_lost with retained debug data", component("DeletionReceipt"), receipt_dbg)
expect_valid("DeletionReceipt, start_timeout, verified false", component("DeletionReceipt"),
             {**receipt, "reason": "start_timeout", "categories": ["session_state"], "verified": False})
expect_valid("Error with field path", component("Error"), error)
expect_valid("Health", component("Health"),
             {"status": "ok", "contracts": {"session-api": "0.3.0"}, "activeSession": False,
              "components": {"perception": {"status": "ok", "kind": "mock", "name": "MockPerceptionSource"}}})
expect_true("sessionId path parameter uses SessionIdString",
            api["components"]["parameters"]["SessionId"]["schema"] == {"$ref": "#/components/schemas/SessionIdString"})
expect_valid("SessionIdString (22-char base64url)", component("SessionIdString"), SID)
asset_param = param_schema("/assets/{assetFile}", "assetFile")
for name in ("placeholder-torus.glb", "ring_01.v2.glb", "console.glb", "CON1.glb", "a.glb"):
    expect_valid(f"assetFile '{name}'", asset_param, name)

print("--- OpenAPI components: deliberately invalid")
expect_reject("CreateSessionRequest containing debugCapture", component("CreateSessionRequest"), {**create_req, "debugCapture": True})
expect_reject("CreateSessionRequest without noticeVersion", component("CreateSessionRequest"), {"userHeightCm": 172.0})
expect_reject("CreateSessionRequest noticeVersion with markup", component("CreateSessionRequest"), {"noticeVersion": "<b>v1</b>"})
expect_reject("Session (GET) carrying sessionToken", component("Session"), {**session, "sessionToken": TOK})
expect_reject("Session carrying legacy streamToken", component("Session"), {**session, "streamToken": TOK})
s2 = dict(session); del s2["debugCapture"]
expect_reject("Session without debugCapture", component("Session"), s2)
s2 = dict(session); del s2["maxEndsAt"]
expect_reject("Session without maxEndsAt", component("Session"), s2)
s2 = dict(session_created); del s2["sessionToken"]
expect_reject("SessionCreated without sessionToken", component("SessionCreated"), s2)
expect_reject("SessionCreated with a short (128-bit) token", component("SessionCreated"), {**session_created, "sessionToken": "short-token-22-chars-x"})
expect_reject("Session with sessionId 's1' (pattern)", component("Session"), {**session, "sessionId": "s1"})
expect_reject("DeletionReceipt listing 'logs'", component("DeletionReceipt"), {**receipt, "categories": ["frames", "logs"]})
r2 = dict(receipt); del r2["retained"]
expect_reject("DeletionReceipt without retained", component("DeletionReceipt"), r2)
r2 = dict(receipt); del r2["verified"]
expect_reject("DeletionReceipt without verified", component("DeletionReceipt"), r2)
expect_reject("DeletionReceipt reason 'timeout'", component("DeletionReceipt"), {**receipt, "reason": "timeout"})
expect_reject("DeletionReceipt retained 'logs'", component("DeletionReceipt"), {**receipt, "retained": ["logs"]})
expect_reject("DeletionReceipt with extra member", component("DeletionReceipt"), {**receipt, "userHeightCm": 172})
expect_reject("DeletionReceipt duplicate category", component("DeletionReceipt"), {**receipt, "categories": ["frames", "frames"]})
expect_reject("Error echoing input (FastAPI-style 'input')", component("Error"), {**error, "input": {"userHeightCm": 172}})
expect_reject("SessionIdString '../x'", component("SessionIdString"), "../x")
bad_names = ["..", "../logs.glb", ".hidden.glb", "a..glb", "a.glb.", "CON", "CON.glb", "con.glb", "nul.glb",
             "Aux.glb", "PRN.v1.glb", "COM1.glb", "lpt9.glb", "a.GLB", "a.gltf", "a b.glb", "%2e%2e%2fa.glb",
             "a\\b.glb", "a/b.glb", "-x.glb", "x" * 130 + ".glb", ""]
for name in bad_names:
    shown = name if len(name) < 40 else name[:12] + f"...({len(name)} chars)"
    expect_reject(f"assetFile '{shown}'", asset_param, name)

# ---------------------------------------------------------------- structural checks of the OpenAPI document
print("--- OpenAPI structure")
raw = open(os.path.join(cdir, "session-api.openapi.yaml"), encoding="utf-8").read()
expect_true("info.version is 0.3.0", api["info"]["version"] == "0.3.0")
expect_true("no 'streamToken' anywhere in session-api", "streamToken" not in raw)
expect_true("CreateSessionRequest has no debugCapture property",
            "debugCapture" not in api["components"]["schemas"]["CreateSessionRequest"]["properties"])
expect_true("POST /sessions requestBody is required", api["paths"]["/sessions"]["post"]["requestBody"]["required"] is True)


def resolve(obj):
    while isinstance(obj, dict) and "$ref" in obj and obj["$ref"].startswith("#/components/"):
        parts = obj["$ref"][2:].split("/")
        obj = api
        for p in parts:
            obj = obj[p]
    return obj


created_refs = []
for path, item in api["paths"].items():
    for method in ("get", "post", "put", "delete"):
        op = item.get(method)
        if not op:
            continue
        for code, resp in op["responses"].items():
            r = resolve(resp)
            for ct in r.get("content", {}).values():
                if ct.get("schema", {}).get("$ref", "").endswith("/SessionCreated"):
                    created_refs.append(f"{method.upper()} {path} {code}")
            if path.startswith("/sessions") and code != "101":  # 101 = WebSocket switch, no HTTP body to cache
                hdr = r.get("headers", {}).get("Cache-Control")
                expect_true(f"{method.upper()} {path} {code} has Cache-Control no-store", hdr is not None and resolve(hdr)["schema"].get("const") == "no-store")
        if path.startswith("/sessions/{sessionId}"):
            sec = [list(s.keys()) for s in op.get("security", [])]
            want = "streamSubprotocol" if path.endswith("/stream") else "sessionBearer"
            expect_true(f"{method.upper()} {path} requires {want}", [want] in sec)
            expect_true(f"{method.upper()} {path} documents 401", "401" in op["responses"])
        expect_true(f"{method.upper()} {path} documents 421 (Host)", "421" in op["responses"])
expect_true("sessionToken is returned only by POST /sessions 201", created_refs == ["POST /sessions 201"])
expect_true("stream operation documents vtm.v1 and vtm.auth.", "vtm.v1" in api["paths"]["/sessions/{sessionId}/stream"]["get"]["description"]
            and "vtm.auth." in api["paths"]["/sessions/{sessionId}/stream"]["get"]["description"])
rc = api["components"]["schemas"]["DeletionCategory"]["enum"]
expect_true("DeletionCategory has no 'logs' and has body_shape/user_inputs/session_state",
            "logs" not in rc and {"body_shape", "user_inputs", "session_state"} <= set(rc))
env_reasons = schemas["stream-envelope"]["$defs"]["sessionEndedPayload"]["properties"]["reason"]["enum"]
expect_true("EndReason enum equals stream-envelope sessionEndedPayload.reason enum",
            api["components"]["schemas"]["EndReason"]["enum"] == env_reasons)
for f in ("./measurements.schema.json", "./product-asset.schema.json", "./camera-calibration.schema.json"):
    expect_true(f"openapi external ref exists: {f}", os.path.exists(os.path.join(cdir, f)))

print("TOTAL failures:", fails)
sys.exit(1 if fails else 0)
