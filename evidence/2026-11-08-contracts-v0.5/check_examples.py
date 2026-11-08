"""Validate hand-written example instances against the v0.5 contract set (ADR-0008).

Usage (from anywhere): python -I check_examples.py <repo_root>

Copied from evidence/2026-11-08-contracts-v0.4/check_examples.py (ADR-0007) and
updated for ADR-0008 (people's data is never stored): session-api 0.5.0,
stream-envelope 0.4.0, session-common 0.2.0. debugCapture and the receipt
field retained no longer exist; new rejection cases show that a receipt with
retained and a Session, SessionCreated or CreateSessionRequest with
debugCapture are invalid. Earlier lineage: the v0.3 checker. Covers every
contracts/*.schema.json (including the new session-common.schema.json, loaded
into ONE referencing registry by $id URN and by file URI) AND the component and
parameter schemas inside contracts/session-api.openapi.yaml (OpenAPI 3.1 schema
objects are JSON Schema draft 2020-12). All examples are synthetic
(source.kind = mock, made-up ids and tokens); no customer data, no camera
frames. Section "framing" builds synthetic VTM1 byte strings with the stdlib
only, to show the alignment rule is satisfiable; it does not test any
implementation (none exists).
"""
import copy
import glob
import json
import os
import re
import struct
import sys

import yaml
from jsonschema import Draft202012Validator, FormatChecker
from referencing import Registry, Resource
from referencing.jsonschema import DRAFT202012

root = sys.argv[1]
cdir = os.path.join(root, "contracts")
BASE = "file:///contracts/"
API_URI = BASE + "session-api.openapi.yaml"
COMMON = "urn:vtom:contracts:session-common:0.2.0"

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
print(f"OK   registry: {len(schemas)} JSON Schema contracts loaded ({', '.join(sorted(schemas))}) + session-api.openapi.yaml")

fails = 0
counts = {"valid": 0, "reject": 0, "check": 0}


def errors(schema, instance):
    v = Draft202012Validator(schema, registry=registry, format_checker=FormatChecker())
    return sorted(e.message[:120] for e in v.iter_errors(instance))


def contract(name):
    return schemas[name]


def component(name):
    return {"$ref": API_URI + "#/components/schemas/" + name}


def common(name):
    return {"$ref": COMMON + "#/$defs/" + name}


def param_schema(path, pname):
    item = api["paths"][path]
    for p in item.get("parameters", []):
        if p.get("name") == pname:
            return p["schema"]
    raise KeyError(pname)


def expect_valid(label, schema, inst):
    global fails
    counts["valid"] += 1
    errs = errors(schema, inst)
    print(("PASS valid   " if not errs else "FAIL valid   ") + label + ("" if not errs else f" {errs}"))
    fails += bool(errs)


def expect_reject(label, schema, inst):
    global fails
    counts["reject"] += 1
    errs = errors(schema, inst)
    print(("PASS reject  " if errs else "FAIL accept  ") + label + (f" -> {errs[0]}" if errs else ""))
    fails += not errs


def expect_true(label, cond):
    global fails
    counts["check"] += 1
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

# ---------------------------------------------------------------- synthetic instances
SID = "AbCdEfGhIjKlMnOpQrStUv"                     # 22 chars, synthetic
TOK = "T0k3n_synthetic-example-not-a-real-secret-0"  # 43 chars, synthetic
src = {"kind": "mock", "name": "MockExample"}
perception = {
    "contractVersion": "0.2.0", "sessionId": SID, "frameId": 42, "timestampMs": 1234.5,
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
    "contractVersion": "0.2.0", "sessionId": SID, "frameId": 42, "timestampMs": 1234.5,
    "representation": "proxy_capsules", "trackingState": "tracking",
    "coordinateSpace": {"frame": "camera", "handedness": "right", "units": "m", "up": "-y", "forward": "+z", "calibrationId": None},
    "scale": {"metric": False, "method": "none"},
    "skeleton": {"joints": [{"name": "left_wrist", "position": [0.3, 0.1, 2.0]}]},
    "mesh": {"ref": "res:mesh-3", "version": 3, "posed": False, "vertexCount": 100, "faceCount": 196},
    "source": src,
}
meas = {
    "contractVersion": "0.2.0", "sessionId": SID, "timestampMs": 1234.5, "bodyModelFrameId": 42,
    "units": "cm", "scale": {"metric": True, "method": "user_height", "relativeUncertainty": 0.03},
    "measurements": [{"name": "chest_girth", "value": 96.0, "uncertainty": 6.0, "status": "estimate_unvalidated"}],
    "source": src,
}
fit = {
    "contractVersion": "0.2.0", "sessionId": SID, "frameId": 42, "timestampMs": 1234.5, "coordinateFrame": "camera",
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
receipt = {"sessionId": SID, "deletedAt": "2026-11-08T12:05:00Z", "reason": "user_ended", "scope": "mirror-service",
           "categories": ["frames", "landmarks", "masks", "meshes", "body_shape", "measurements", "user_inputs", "session_state", "resources"],
           "verified": True}
receipt_lost = {**receipt, "reason": "stream_lost", "verified": False}
CONTRACTS = {"stream-envelope": "0.4.0", "perception-frame": "0.2.0", "body-model": "0.2.0",
             "measurements": "0.2.0", "session-api": "0.5.0", "session-common": "0.2.0"}


def env(**kw):
    return {"contractVersion": "0.4.0", "sessionId": SID, "seq": 7, **kw}


hello = env(type="hello", seq=0, payload={
    "contracts": dict(CONTRACTS), "capture": {"width": 1280, "height": 720, "frameRate": 30, "source": "fixture"},
    "upload": {"width": 640, "height": 360, "pixelFormats": ["RGBA8", "RGB8"]}, "maxInFlight": 1})
hello_ack = env(type="hello_ack", seq=0, payload={
    "contracts": dict(CONTRACTS), "maxInFlight": 1, "processWidth": 640, "processHeight": 360, "pixelFormat": "RGBA8",
    "maxMessageBytes": 8 + 65536 + 640 * 360 * 4, "stages": {"perception": {"kind": "mock", "status": "ok"}}})
hb_service = env(type="heartbeat", payload={})
hb_client = env(type="heartbeat", payload={"interaction": True, "prompt": "none", "promptAnswered": False})
hb_answer = env(type="heartbeat", payload={"interaction": True, "prompt": "continue_session", "promptAnswered": True})
state_plain = env(type="session_state", payload={"state": "active", "expiresAt": "2026-11-08T12:03:00Z",
                                                  "maxEndsAt": "2026-11-08T12:15:00Z", "pending": None, "deadline": None})
state_prompt = env(type="session_state", payload={"state": "active", "expiresAt": "2026-11-08T12:03:20Z",
                                                   "maxEndsAt": "2026-11-08T12:15:00Z", "pending": "prompt_continue_session",
                                                   "deadline": "2026-11-08T12:03:20Z"})
frame_msg = env(type="frame", frameId=42, timestampMs=1234.5,
                payload={"width": 640, "height": 360, "pixelFormat": "RGBA8", "captureWidth": 1280, "captureHeight": 720, "ref": "msg:px"},
                blobs=[{"id": "px", "byteOffset": 0, "byteLength": 921600, "dtype": "uint8", "shape": [360, 640, 4]}])
gray_msg = env(type="frame", frameId=43, timestampMs=1268.0,
               payload={"width": 640, "height": 360, "pixelFormat": "GRAY8", "captureWidth": 1280, "captureHeight": 720, "ref": "msg:px"},
               blobs=[{"id": "px", "byteOffset": 0, "byteLength": 230400, "dtype": "uint8", "shape": [360, 640]}])
perc_msg = env(type="perception_frame", frameId=42, timestampMs=1234.5, payload=perception,
               blobs=[{"id": "mask0", "byteOffset": 0, "byteLength": 36864, "dtype": "uint8", "shape": [144, 256]}])
status_msg = env(type="stage_status", frameId=None, payload={"stage": "perception", "status": "degraded", "kind": "mock", "reason": "no_person"})
ended_msg = env(type="session_ended", payload={"receipt": receipt})
err_msg = env(type="error", payload={"code": "contract_version_mismatch", "message": "Contract versions do not match.", "fatal": True})

print("--- JSON Schema contracts: valid")
expect_valid("perception-frame (primary + bystander with bbox only)", contract("perception-frame"), perception)
expect_valid("body-model", contract("body-model"), body)
expect_valid("measurements", contract("measurements"), meas)
expect_valid("fit-state", contract("fit-state"), fit)
expect_valid("camera-calibration", contract("camera-calibration"), calib)
expect_valid("product-asset 0.3.0 (glb)", contract("product-asset"), product)
p2 = copy.deepcopy(product); p2["asset"]["uri"] = "/assets/ring_01.v2.glb"
expect_valid("product-asset uri with dotted segments", contract("product-asset"), p2)
expect_valid("stream-envelope hello (upload size + formats, all six contracts)", contract("stream-envelope"), hello)
expect_valid("stream-envelope hello_ack (process size, pixelFormat, maxMessageBytes)", contract("stream-envelope"), hello_ack)
h2 = copy.deepcopy(hello); h2["payload"]["maxInFlight"] = 2; h2["payload"]["upload"] = {"width": 360, "height": 640, "pixelFormats": ["GRAY8"]}
expect_valid("stream-envelope hello maxInFlight 2, portrait 360x640, GRAY8", contract("stream-envelope"), h2)
expect_valid("stream-envelope heartbeat from service ({})", contract("stream-envelope"), hb_service)
expect_valid("stream-envelope heartbeat from client (interaction, no prompt)", contract("stream-envelope"), hb_client)
expect_valid("stream-envelope heartbeat from client (Continue tapped)", contract("stream-envelope"), hb_answer)
expect_valid("stream-envelope heartbeat with frameId null", contract("stream-envelope"), {**hb_service, "frameId": None})
expect_valid("stream-envelope session_state, nothing pending", contract("stream-envelope"), state_plain)
expect_valid("stream-envelope session_state, R4 prompt pending with deadline", contract("stream-envelope"), state_prompt)
for pend in ("no_person", "prompt_still_trying_on", "max_duration_warning"):
    s2 = copy.deepcopy(state_prompt); s2["payload"]["pending"] = pend
    expect_valid(f"stream-envelope session_state pending={pend}", contract("stream-envelope"), s2)
s2 = copy.deepcopy(state_plain); s2["payload"]["state"] = "created"
expect_valid("stream-envelope session_state state=created", contract("stream-envelope"), s2)
expect_valid("stream-envelope frame RGBA8 with shape", contract("stream-envelope"), frame_msg)
expect_valid("stream-envelope frame GRAY8 with 2-D shape", contract("stream-envelope"), gray_msg)
expect_valid("stream-envelope perception_frame", contract("stream-envelope"), perc_msg)
f2 = copy.deepcopy(perc_msg); f2["blobs"].append({"id": "aux", "byteOffset": 36864, "byteLength": 400, "dtype": "float32", "shape": [100]})
expect_valid("stream-envelope second blob float32 at 8-aligned offset 36864", contract("stream-envelope"), f2)
expect_valid("stream-envelope stage_status", contract("stream-envelope"), status_msg)
expect_valid("stream-envelope body_model", contract("stream-envelope"), env(type="body_model", frameId=42, timestampMs=1234.5, payload=body))
expect_valid("stream-envelope frame_dropped processing_error", contract("stream-envelope"),
             env(type="frame_dropped", frameId=42, payload={"reason": "processing_error"}))
expect_valid("stream-envelope error (closed code, fixed text)", contract("stream-envelope"), err_msg)
for reason in ("user_ended", "start_timeout", "idle_timeout", "max_duration", "stream_lost", "operator", "service_shutdown"):
    expect_valid(f"stream-envelope session_ended carries receipt, reason={reason}", contract("stream-envelope"),
                 env(type="session_ended", payload={"receipt": {**receipt, "reason": reason}}))
expect_valid("stream-envelope session_ended receipt stream_lost, verified false (no retained member)", contract("stream-envelope"),
             env(type="session_ended", payload={"receipt": receipt_lost}))
expect_valid("session-common DeletionReceipt", common("DeletionReceipt"), receipt)
expect_valid("session-common SessionIdString", common("SessionIdString"), SID)

print("--- JSON Schema contracts: deliberately invalid")
b = copy.deepcopy(body); b["coordinateSpace"]["up"] = "+y"
expect_reject("body-model: up=+y (non-canonical axes)", contract("body-model"), b)
b = copy.deepcopy(perception); b["persons"][0]["segmentation"]["ref"] = "C:/temp/mask.bin"
expect_reject("perception-frame: mask ref is a file path", contract("perception-frame"), b)
b = copy.deepcopy(perception); b["persons"][0]["faceMesh"] = []
expect_reject("perception-frame: person with a faceMesh member", contract("perception-frame"), b)
b = copy.deepcopy(meas); b["scale"]["metric"] = False
expect_reject("measurements: non-metric scale with estimated girth", contract("measurements"), b)
for label, uri in {"external URL": "https://cdn.example.com/x.glb", "'..' traversal": "/assets/../logs/service.glb",
                   "device name CON.glb": "/assets/CON.glb", ".gltf extension": "/assets/x.gltf"}.items():
    b = copy.deepcopy(product); b["asset"]["uri"] = uri
    expect_reject(f"product-asset uri: {label}", contract("product-asset"), b)
# BA-01 / BA-02 heartbeat
E = contract("stream-envelope")
expect_reject("heartbeat: client payload missing promptAnswered", E, env(type="heartbeat", payload={"interaction": True, "prompt": "none"}))
expect_reject("heartbeat: unknown payload member (e.g. a touch position)", E,
              env(type="heartbeat", payload={"interaction": True, "prompt": "none", "promptAnswered": False, "x": 10}))
expect_reject("heartbeat: promptAnswered true while prompt none", E,
              env(type="heartbeat", payload={"interaction": True, "prompt": "none", "promptAnswered": True}))
expect_reject("heartbeat: unknown prompt value", E,
              env(type="heartbeat", payload={"interaction": False, "prompt": "end_session", "promptAnswered": False}))
expect_reject("heartbeat: without payload", E, env(type="heartbeat"))
expect_reject("heartbeat: carrying a blob", E, {**hb_service, "blobs": [frame_msg["blobs"][0]]})
expect_reject("heartbeat: with an integer frameId", E, {**hb_service, "frameId": 42})
# session_state
s2 = copy.deepcopy(state_prompt); s2["payload"]["deadline"] = None
expect_reject("session_state: pending prompt without deadline", E, s2)
s2 = copy.deepcopy(state_plain); s2["payload"]["deadline"] = "2026-11-08T12:03:00Z"
expect_reject("session_state: deadline with nothing pending", E, s2)
for st in ("ending", "ended", "prompt"):
    s2 = copy.deepcopy(state_plain); s2["payload"]["state"] = st
    expect_reject(f"session_state: state '{st}' (service-internal or browser sub-state)", E, s2)
s2 = copy.deepcopy(state_plain); del s2["payload"]["maxEndsAt"]
expect_reject("session_state: without maxEndsAt", E, s2)
expect_reject("session_state: carrying a blob", E, {**state_plain, "blobs": [frame_msg["blobs"][0]]})
# BA-03 session_ended
expect_reject("session_ended: old 0.2.0 payload {reason, deletedAt} without receipt", E,
              env(type="session_ended", payload={"reason": "idle_timeout", "deletedAt": "2026-11-08T12:05:00Z"}))
expect_reject("session_ended: receipt listing 'logs'", E,
              env(type="session_ended", payload={"receipt": {**receipt, "categories": ["frames", "logs"]}}))
r2 = dict(receipt); del r2["verified"]
expect_reject("session_ended: receipt without verified", E, env(type="session_ended", payload={"receipt": r2}))
expect_reject("session_ended: receipt reason 'crashed'", E,
              env(type="session_ended", payload={"receipt": {**receipt, "reason": "crashed"}}))
expect_reject("session_ended: receipt plus an extra payload member", E,
              env(type="session_ended", payload={"receipt": receipt, "reason": "user_ended"}))
# ADR-0008: nothing of a session is retained, so the receipt has no retained member
expect_reject("session_ended: receipt with retained [] (removed in session-common 0.2.0)", E,
              env(type="session_ended", payload={"receipt": {**receipt, "retained": []}}))
expect_reject("session_ended: receipt with retained [landmarks, timings] (old debug capture)", E,
              env(type="session_ended", payload={"receipt": {**receipt, "retained": ["landmarks", "timings"]}}))
expect_reject("session-common DeletionReceipt with retained []", common("DeletionReceipt"), {**receipt, "retained": []})
expect_reject("session-common DeletionReceipt with retained [frames]", common("DeletionReceipt"), {**receipt, "retained": ["frames"]})
# BA-07 hello / hello_ack
for key in ("upload", "contracts", "capture", "maxInFlight"):
    h2 = copy.deepcopy(hello); del h2["payload"][key]
    expect_reject(f"hello: missing {key}", E, h2)
for key in ("width", "height", "pixelFormats"):
    h2 = copy.deepcopy(hello); del h2["payload"]["upload"][key]
    expect_reject(f"hello: upload missing {key} (size/format)", E, h2)
h2 = copy.deepcopy(hello); h2["payload"]["upload"]["width"] = 1280
expect_reject("hello: upload width 1280 > 640 (PRIV-06)", E, h2)
h2 = copy.deepcopy(hello); h2["payload"]["upload"]["pixelFormats"] = []
expect_reject("hello: empty pixelFormats", E, h2)
h2 = copy.deepcopy(hello); h2["payload"]["upload"]["pixelFormats"] = ["JPEG"]
expect_reject("hello: pixel format JPEG", E, h2)
h2 = copy.deepcopy(hello); h2["payload"]["contracts"] = {}
expect_reject("hello: empty contracts map", E, h2)
for name in ("session-common", "session-api", "perception-frame"):
    h2 = copy.deepcopy(hello); del h2["payload"]["contracts"][name]
    expect_reject(f"hello: contracts missing '{name}'", E, h2)
h2 = copy.deepcopy(hello); h2["payload"]["contracts"]["stream-envelope"] = "0.3"
expect_reject("hello: contract version not semver", E, h2)
for n in (0, 3, 4):
    h2 = copy.deepcopy(hello); h2["payload"]["maxInFlight"] = n
    expect_reject(f"hello: maxInFlight {n} (allowed 1..2)", E, h2)
for key in ("processWidth", "processHeight", "pixelFormat", "maxMessageBytes", "contracts"):
    a2 = copy.deepcopy(hello_ack); del a2["payload"][key]
    expect_reject(f"hello_ack: missing {key}", E, a2)
a2 = copy.deepcopy(hello_ack); a2["payload"]["processWidth"] = 1280
expect_reject("hello_ack: processWidth 1280 > 640", E, a2)
a2 = copy.deepcopy(hello_ack); a2["payload"]["maxInFlight"] = 4
expect_reject("hello_ack: maxInFlight 4 (> 2)", E, a2)
a2 = copy.deepcopy(hello_ack); a2["payload"]["maxMessageBytes"] = 16 * 1024 * 1024
expect_reject("hello_ack: maxMessageBytes 16 MiB (library default)", E, a2)
# BA-08 blobs
b = copy.deepcopy(frame_msg); b["blobs"][0]["shape"] = [0, 0, 4]; b["blobs"][0]["byteLength"] = 0
expect_reject("frame: degenerate shape [0,0,4] with byteLength 0", E, b)
b = copy.deepcopy(frame_msg); b["blobs"][0]["shape"] = [360, 0, 4]
expect_reject("frame: blob shape dimension 0", E, b)
b = copy.deepcopy(perc_msg); b["blobs"][0]["byteLength"] = 0
expect_reject("perception_frame: blob byteLength 0", E, b)
b = copy.deepcopy(f2); b["blobs"][1]["byteOffset"] = 3
expect_reject("perception_frame: float32 blob at byteOffset 3 (misaligned)", E, b)
b = copy.deepcopy(f2); b["blobs"][1]["byteOffset"] = 36868
expect_reject("perception_frame: blob at byteOffset 36868 (4-aligned, not 8-aligned)", E, b)
b = copy.deepcopy(frame_msg); b["blobs"][0]["byteOffset"] = 4
expect_reject("frame: pixel blob at byteOffset 4", E, b)
b = copy.deepcopy(frame_msg); b["blobs"][0]["dtype"] = "float32"
expect_reject("frame: pixel blob dtype float32 (frames are uint8)", E, b)
b = copy.deepcopy(frame_msg); b["payload"]["width"] = 1280
expect_reject("frame: payload width 1280 > 640", E, b)
b = copy.deepcopy(f2); b["blobs"][1]["shape"] = []
expect_reject("blob: empty shape", E, b)
# BA-10, BA-11, BA-14 and versions
expect_reject("envelope: sessionId 's1' (shared SessionIdString pattern)", E, {**hb_service, "sessionId": "s1"})
expect_reject("frame_dropped: unknown reason 'timeout'", E, env(type="frame_dropped", frameId=42, payload={"reason": "timeout"}))
expect_reject("error: free-form code 'oops'", E, env(type="error", payload={"code": "oops", "message": "x", "fatal": False}))
expect_reject("error: message longer than 200 characters", E,
              env(type="error", payload={"code": "invalid_message", "message": "m" * 201, "fatal": True}))
expect_reject("error: extra member echoing a value", E,
              env(type="error", payload={"code": "invalid_message", "message": "Rejected.", "fatal": True, "value": 921600}))
expect_reject("stage_status: detail longer than 200 characters", E,
              env(type="stage_status", payload={"stage": "perception", "status": "ok", "kind": "mock", "detail": "d" * 201}))
for t in ("ping", "resume"):
    expect_reject(f"envelope: unknown type '{t}'", E, env(type=t, payload={}))
expect_reject("envelope: old contractVersion 0.2.0", E, {**hb_service, "contractVersion": "0.2.0"})
expect_reject("envelope: old contractVersion 0.3.0 (before ADR-0008)", E, {**hb_service, "contractVersion": "0.3.0"})
b = copy.deepcopy(perc_msg); b["payload"]["contractVersion"] = "0.1.0"
expect_reject("envelope: perception payload at old version 0.1.0", E, b)
b = copy.deepcopy(frame_msg); b["token"] = "x"
expect_reject("envelope: unknown header field", E, b)
expect_reject("session-common root rejects every instance (definitions container)", contract("session-common"), {})

# ---------------------------------------------------------------- OpenAPI component schemas
create_req = {"noticeVersion": "notice-2026-11.v1", "userHeightCm": 172.0}
session_common = {"sessionId": SID, "state": "created", "createdAt": "2026-11-08T12:00:00Z",
                  "expiresAt": "2026-11-08T12:00:30Z", "maxEndsAt": "2026-11-08T12:15:00Z"}
session_created = {**session_common, "sessionToken": TOK}
session = {**session_common, "state": "active", "selection": {"productIds": ["p1"], "sizeOverrides": {"p1": "M"}}}
error = {"code": "invalid_notice_version", "message": "Request rejected.", "field": "noticeVersion"}

print("--- OpenAPI components: valid")
expect_valid("CreateSessionRequest with noticeVersion", component("CreateSessionRequest"), create_req)
expect_valid("SessionCreated (POST 201) with sessionToken", component("SessionCreated"), session_created)
expect_valid("Session (GET/PUT) without token", component("Session"), session)
for st in ("created", "calibrating", "active"):
    expect_valid(f"Session state '{st}'", component("Session"), {**session, "state": st})
expect_valid("EndSessionRequest {reason: user_ended}", component("EndSessionRequest"), {"reason": "user_ended"})
expect_valid("DeletionReceipt (via session-common), no retained member", component("DeletionReceipt"), receipt)
expect_valid("DeletionReceipt, stream_lost, verified false", component("DeletionReceipt"), receipt_lost)
expect_valid("DeletionReceipt, idle_timeout (DELETE that waited for a timer purge)", component("DeletionReceipt"),
             {**receipt, "reason": "idle_timeout"})
expect_valid("DeletionReceipt, verified false (drain deadline missed)", component("DeletionReceipt"), {**receipt, "verified": False})
expect_valid("Selection with 10 unique ids and 10 overrides", component("Selection"),
             {"productIds": [f"p{i}" for i in range(10)], "sizeOverrides": {f"p{i}": "EU 38" for i in range(10)}})
for code in ("host_rejected", "origin_rejected", "unauthorized", "body_too_large", "unsupported_media_type", "service_starting", "not_found"):
    expect_valid(f"Error code {code}", component("Error"), {"code": code, "message": "Request rejected."})
expect_valid("Error with field path", component("Error"), error)
expect_valid("Health status starting", component("Health"),
             {"status": "starting", "contracts": dict(CONTRACTS), "activeSession": False,
              "components": {"perception": {"status": "down", "kind": "mock", "name": "MockPerceptionSource"}}})
expect_valid("SessionIdString (22-char base64url)", component("SessionIdString"), SID)
asset_param = param_schema("/assets/{assetFile}", "assetFile")
for name in ("placeholder-torus.glb", "ring_01.v2.glb", "console.glb"):
    expect_valid(f"assetFile '{name}'", asset_param, name)

print("--- OpenAPI components: deliberately invalid")
for reason in ("idle_timeout", "stream_lost", "start_timeout", "max_duration", "operator", "service_shutdown"):
    expect_reject(f"EndSessionRequest: DELETE claiming reason '{reason}'", component("EndSessionRequest"), {"reason": reason})
expect_reject("EndSessionRequest: empty object (reason required when a body is sent)", component("EndSessionRequest"), {})
expect_reject("EndSessionRequest: extra member", component("EndSessionRequest"), {"reason": "user_ended", "verified": True})
for st in ("ending", "ended"):
    expect_reject(f"Session state '{st}' (service-internal, never returned)", component("Session"), {**session, "state": st})
expect_reject("Selection: 10 000 product ids (A-8 probe)", component("Selection"), {"productIds": [f"p{i}" for i in range(10000)]})
expect_reject("Selection: 11 product ids", component("Selection"), {"productIds": [f"p{i}" for i in range(11)]})
expect_reject("Selection: duplicate product id", component("Selection"), {"productIds": ["p1", "p1"]})
expect_reject("Selection: product id with markup", component("Selection"), {"productIds": ["<script>"]})
expect_reject("Selection: 11 size overrides", component("Selection"),
              {"productIds": ["p1"], "sizeOverrides": {f"p{i}": "M" for i in range(11)}})
expect_reject("Selection: size label longer than 16", component("Selection"), {"productIds": ["p1"], "sizeOverrides": {"p1": "X" * 17}})
expect_reject("Selection: size label with markup", component("Selection"), {"productIds": ["p1"], "sizeOverrides": {"p1": "<b>M</b>"}})
expect_reject("Selection: override key with a path", component("Selection"), {"productIds": ["p1"], "sizeOverrides": {"../p1": "M"}})
expect_reject("Error: free-form code 'oops' (closed list)", component("Error"), {"code": "oops", "message": "x"})
expect_reject("Error: message longer than 200", component("Error"), {"code": "internal_error", "message": "m" * 201})
expect_reject("Error echoing input (FastAPI-style 'input')", component("Error"), {**error, "input": {"userHeightCm": 172}})
expect_reject("CreateSessionRequest containing debugCapture true", component("CreateSessionRequest"), {**create_req, "debugCapture": True})
expect_reject("CreateSessionRequest containing debugCapture false", component("CreateSessionRequest"), {**create_req, "debugCapture": False})
expect_reject("Session (GET/PUT) with debugCapture false (removed in 0.5.0)", component("Session"), {**session, "debugCapture": False})
expect_reject("Session (GET/PUT) with debugCapture true (removed in 0.5.0)", component("Session"), {**session, "debugCapture": True})
expect_reject("SessionCreated (POST 201) with debugCapture false (removed in 0.5.0)", component("SessionCreated"), {**session_created, "debugCapture": False})
expect_reject("DeletionReceipt (OpenAPI alias) with retained []", component("DeletionReceipt"), {**receipt, "retained": []})
expect_reject("DeletionReceipt (OpenAPI alias) with retained [frames, masks]", component("DeletionReceipt"), {**receipt, "retained": ["frames", "masks"]})
expect_reject("CreateSessionRequest without noticeVersion", component("CreateSessionRequest"), {"userHeightCm": 172.0})
expect_reject("Session (GET) carrying sessionToken", component("Session"), {**session, "sessionToken": TOK})
expect_reject("Session with sessionId 's1' (pattern)", component("Session"), {**session, "sessionId": "s1"})
expect_reject("DeletionReceipt listing 'logs'", component("DeletionReceipt"), {**receipt, "categories": ["frames", "logs"]})
expect_reject("DeletionReceipt with extra member", component("DeletionReceipt"), {**receipt, "userHeightCm": 172})
expect_reject("Health status 'ready' (not in enum)", component("Health"),
              {"status": "ready", "contracts": {}, "components": {}})
expect_reject("Health contract version not semver", component("Health"),
              {"status": "ok", "contracts": {"session-api": "latest"}, "components": {}})
for name in ("..", "../logs.glb", "CON.glb", "a.gltf", "a b.glb", ""):
    expect_reject(f"assetFile '{name}'", asset_param, name)

# ---------------------------------------------------------------- structural checks of the OpenAPI document
print("--- OpenAPI structure")
raw = open(os.path.join(cdir, "session-api.openapi.yaml"), encoding="utf-8").read()
desc = api["info"]["description"]
expect_true("info.version is 0.5.0", api["info"]["version"] == "0.5.0")
expect_true("no 'streamToken' anywhere in session-api", "streamToken" not in raw)
order = re.findall(r"->\s*(\d{3})", desc)
expect_true(f"info.description check list gives the order 421 > 403 > 404(/405) > 401 > 413 > 415 > 400 > 409 > 503 (found {order})",
            order[:9] == ["421", "403", "404", "401", "413", "415", "400", "409", "503"] and "405 method_not_allowed" in desc
            and order[9:] == ["500"])  # 500 = unhandled exception, stated after the list
expect_true("info.description references stream-envelope 0.4.0 and session-common 0.2.0",
            "stream-envelope.schema.json (0.4.0)" in desc and "session-common.schema.json (0.2.0)" in desc)


def resolve(obj):
    while isinstance(obj, dict) and "$ref" in obj and obj["$ref"].startswith("#/components/"):
        parts = obj["$ref"][2:].split("/")
        obj = api
        for p in parts:
            obj = obj[p]
    return obj


def has_no_store(r):
    hdr = r.get("headers", {}).get("Cache-Control")
    return hdr is not None and resolve(hdr)["schema"].get("const") == "no-store"


created_refs = []
for path, item in api["paths"].items():
    for method in ("get", "post", "put", "delete"):
        op = item.get(method)
        if not op:
            continue
        name = f"{method.upper()} {path}"
        rs = op["responses"]
        expect_true(f"{name} documents a default response (Error + no-store)",
                    "default" in rs and has_no_store(resolve(rs["default"]))
                    and resolve(rs["default"])["content"]["application/json"]["schema"] == {"$ref": "#/components/schemas/Error"})
        for code, resp in rs.items():
            r = resolve(resp)
            for ct in r.get("content", {}).values():
                if ct.get("schema", {}).get("$ref", "").endswith("/SessionCreated"):
                    created_refs.append(f"{name} {code}")
            is_error = code == "default" or code[0] in "45"
            if (path.startswith("/sessions") and code != "101") or is_error:
                expect_true(f"{name} {code} has Cache-Control no-store", has_no_store(r))
        expect_true(f"{name} documents 421 (Host)", "421" in rs)
        if method != "get" or path.endswith("/stream"):
            expect_true(f"{name} documents 403 (Origin, check 2)", "403" in rs)
        else:
            expect_true(f"{name} documents no 403 (plain GET is not Origin-checked)", "403" not in rs)
        if "requestBody" in op:
            expect_true(f"{name} documents 413 and 415 (body ops)", "413" in rs and "415" in rs)
        if path.startswith("/sessions/{sessionId}"):
            sec = [list(s.keys()) for s in op.get("security", [])]
            want = "streamSubprotocol" if path.endswith("/stream") else "sessionBearer"
            expect_true(f"{name} requires {want}", [want] in sec)
            expect_true(f"{name} documents 401", "401" in rs)
            expect_true(f"{name} has no 400 for a malformed sessionId unless it has a body or query", "400" not in rs or "requestBody" in op)
expect_true("sessionToken is returned only by POST /sessions 201", created_refs == ["POST /sessions 201"])
post = api["paths"]["/sessions"]["post"]["responses"]
expect_true("POST /sessions 409 carries Retry-After", "Retry-After" in post["409"]["headers"])
expect_true("POST /sessions 503 (service_starting) carries Retry-After", "Retry-After" in resolve(post["503"])["headers"])
dele = api["paths"]["/sessions/{sessionId}"]["delete"]
expect_true("DELETE requestBody is optional and is EndSessionRequest",
            dele["requestBody"]["required"] is False
            and dele["requestBody"]["content"]["application/json"]["schema"] == {"$ref": "#/components/schemas/EndSessionRequest"})
expect_true("DELETE 200 body is DeletionReceipt", dele["responses"]["200"]["content"]["application/json"]["schema"]
            == {"$ref": "#/components/schemas/DeletionReceipt"})
expect_true("DELETE description states the purge race (waits and returns that purge's receipt)",
            "waits for that purge" in dele["description"] and "THAT purge's receipt" in dele["description"])
stream_desc = " ".join(api["paths"]["/sessions/{sessionId}/stream"]["get"]["description"].split())
expect_true("stream operation documents vtm.v1, vtm.auth., hello deadline 2 s, R6 3 s and heartbeat 1 s",
            all(s in stream_desc for s in ("vtm.v1", "vtm.auth.", "hello within 2 s", "for 3 s", "every 1 s")))
cs = api["components"]["schemas"]
for alias in ("SessionIdString", "SessionState", "EndReason", "DeletionCategory", "DeletionReceipt", "ErrorCode"):
    expect_true(f"component {alias} is a $ref to session-common (defined once)",
                cs[alias] == {"$ref": f"./session-common.schema.json#/$defs/{alias}"})
expect_true("no RetainedCategory component in session-api (ADR-0008)", "RetainedCategory" not in cs)
expect_true("SessionCommon has no debugCapture property and does not require it (ADR-0008)",
            "debugCapture" not in cs["SessionCommon"]["properties"] and "debugCapture" not in cs["SessionCommon"]["required"])
expect_true("CreateSessionRequest has no debugCapture property and is closed",
            "debugCapture" not in cs["CreateSessionRequest"]["properties"] and cs["CreateSessionRequest"]["additionalProperties"] is False)
expect_true("Session and SessionCreated are closed (unevaluatedProperties false)",
            cs["Session"].get("unevaluatedProperties") is False and cs["SessionCreated"].get("unevaluatedProperties") is False)
expect_true("no 'Recording for testing' indicator text in session-api", "Recording for testing" not in raw)
expect_true("Error.code uses the shared ErrorCode", cs["Error"]["properties"]["code"] == {"$ref": "#/components/schemas/ErrorCode"})
expect_true("Health status has 'starting'", "starting" in cs["Health"]["properties"]["status"]["enum"])
for f in ("./measurements.schema.json", "./product-asset.schema.json", "./camera-calibration.schema.json", "./session-common.schema.json"):
    expect_true(f"openapi external ref exists: {f}", os.path.exists(os.path.join(cdir, f)))

print("--- cross-contract structure")
envs = schemas["stream-envelope"]
com = schemas["session-common"]
expect_true("stream-envelope $id is 0.4.0 and contractVersion const 0.4.0",
            envs["$id"].endswith(":0.4.0") and envs["properties"]["contractVersion"] == {"const": "0.4.0"})
expect_true("session-common $id is urn:vtom:contracts:session-common:0.2.0", com["$id"] == COMMON)
expect_true("stream-envelope references only session-common 0.2.0 (no 0.1.0 URN left)",
            "session-common:0.1.0" not in json.dumps(envs) and json.dumps(envs).count("session-common:0.2.0#") >= 5)
expect_true("session-common has no RetainedCategory definition", "RetainedCategory" not in com["$defs"])
expect_true("DeletionReceipt: no retained property, not required, closed object",
            "retained" not in com["$defs"]["DeletionReceipt"]["properties"]
            and "retained" not in com["$defs"]["DeletionReceipt"]["required"]
            and com["$defs"]["DeletionReceipt"]["additionalProperties"] is False
            and "verified" in com["$defs"]["DeletionReceipt"]["required"])


def property_names(node, found):
    if isinstance(node, dict):
        for k, v in node.items():
            if k == "properties" and isinstance(v, dict):
                found.update(v.keys())
            property_names(v, found)
    elif isinstance(node, list):
        for v in node:
            property_names(v, found)
    return found


all_props = property_names(api, set())
for s in schemas.values():
    property_names(s, all_props)
for banned in ("debugCapture", "retained"):
    expect_true(f"no contract defines a property named {banned!r} (ADR-0008: no feature saves data of people)", banned not in all_props)
expect_true("envelope type enum has heartbeat and session_state",
            {"heartbeat", "session_state"} <= set(envs["properties"]["type"]["enum"]))
expect_true("envelope sessionId refs session-common SessionIdString",
            envs["properties"]["sessionId"] == {"$ref": COMMON + "#/$defs/SessionIdString"})
expect_true("envelope session_ended payload refs session-common DeletionReceipt",
            envs["$defs"]["sessionEndedPayload"]["properties"]["receipt"] == {"$ref": COMMON + "#/$defs/DeletionReceipt"})
expect_true("EndReason enum defined only in session-common (not in session-api or stream-envelope)",
            '"user_ended", "start_timeout"' not in json.dumps(envs) and "[user_ended, start_timeout" not in raw)
expect_true("blob byteOffset multipleOf 8, byteLength >= 1, shape items >= 1",
            envs["$defs"]["blob"]["properties"]["byteOffset"].get("multipleOf") == 8
            and envs["$defs"]["blob"]["properties"]["byteLength"]["minimum"] == 1
            and envs["$defs"]["blob"]["properties"]["shape"]["items"]["minimum"] == 1)
expect_true("hello and hello_ack maxInFlight maximum is 2",
            envs["$defs"]["helloPayload"]["properties"]["maxInFlight"]["maximum"] == 2
            and envs["$defs"]["helloAckPayload"]["properties"]["maxInFlight"]["maximum"] == 2)
expect_true("envelope description states 8-byte alignment, little-endian, close codes 4002/4400/4408",
            all(s in envs["description"] for s in ("multiple of 8", "little-endian", "4002", "4400", "4408")))

print("--- framing (stdlib only; shows the alignment rule is satisfiable, tests no implementation)")


def encode(header, blob_bytes):
    h = json.dumps(header, separators=(",", ":")).encode("utf-8")
    pad = (-(8 + len(h))) % 8
    h += b" " * pad
    return b"VTM1" + struct.pack("<I", len(h)) + h + blob_bytes, pad


for hdr in (frame_msg, perc_msg, hb_client, ended_msg):
    msg, pad = encode(hdr, b"\x00" * sum(b["byteLength"] for b in hdr.get("blobs", [])))
    n = struct.unpack("<I", msg[4:8])[0]
    parsed = json.loads(msg[8:8 + n].decode("utf-8"))
    expect_true(f"{hdr['type']}: header N={n} padded by {pad} space(s); blob section starts at {8 + n} (multiple of 8); padded header parses to the same object",
                (8 + n) % 8 == 0 and parsed == hdr and msg[:4] == b"VTM1")
le = struct.pack("<f", 1.5)
expect_true("float32 1.5 little-endian bytes are 00 00 c0 3f", le == b"\x00\x00\xc0\x3f")

print(f"COUNTS valid={counts['valid']} reject={counts['reject']} structural/framing checks={counts['check']}")
print("TOTAL failures:", fails)
sys.exit(1 if fails else 0)
