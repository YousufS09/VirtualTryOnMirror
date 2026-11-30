"""Validate the recorded live messages and hand-written negative cases against contracts/mirror-stream.schema.json.

Run with the system Python (has jsonschema), not the backend venv:
    python -I validate_messages.py <repo_root> <messages.json>
"""
import copy
import json
import os
import sys

from jsonschema import Draft202012Validator

root, msgs_path = sys.argv[1], sys.argv[2]
schema = json.load(open(os.path.join(root, "contracts", "mirror-stream.schema.json"), encoding="utf-8"))
Draft202012Validator.check_schema(schema)
DEFS = schema["$defs"]


def validator_for(def_name):
    # Wrapper keeps the $defs so internal $ref resolve.
    return Draft202012Validator({"$ref": f"#/$defs/{def_name}", "$defs": DEFS})


KIND_TO_DEF = {"frame_header": "frameHeader", "server_text": "serverMessage", "client_text": "clientMessage"}
failures = 0
counts = {}
for scenario in json.load(open(msgs_path, encoding="utf-8")):
    for rec in scenario["messages"]:
        d = KIND_TO_DEF[rec["kind"]]
        errs = list(validator_for(d).iter_errors(rec["body"]))
        counts[rec["kind"]] = counts.get(rec["kind"], 0) + 1
        if errs:
            failures += 1
            print("FAIL", scenario["scenario"], rec["kind"], errs[0].message[:200])
        else:
            print("PASS", scenario["scenario"], rec["kind"], (rec["body"].get("event") or rec["body"].get("type") or ("error" if "error" in rec["body"] else "frame")))

# Negative cases: each must be REJECTED.
pose_ok = [[0.5, 0.5, 0.0, 0.9]] * 33
header_ok = {"t": 5, "w": 960, "h": 540, "pose": pose_ok, "world": [[0.0, 0.0, 0.0]] * 33, "mw": 160, "mh": 90, "ms": 12.5}
receipt_ok = {"scope": "mirror-service", "reason": "user_ended", "categories": ["frames", "landmarks", "masks"], "verified": True}
negatives = [
    ("frame header with 32 pose landmarks", "frame_header", {**header_ok, "pose": pose_ok[:32]}),
    ("frame header with extra key", "frame_header", {**header_ok, "debugCapture": True}),
    ("frame header missing ms", "frame_header", {k: v for k, v in header_ok.items() if k != "ms"}),
    ("start with old notice version", "client_text", {"type": "start", "noticeVersion": "old"}),
    ("client sends unknown type", "client_text", {"type": "frame"}),
    ("session_ended without verified", "server_text", {"event": "session_ended", "reason": "user_ended", "receipt": {k: v for k, v in receipt_ok.items() if k != "verified"}}),
    ("receipt with logs category", "server_text", {"event": "session_ended", "reason": "user_ended", "receipt": {**receipt_ok, "categories": ["logs"]}}),
    ("receipt with retained field", "server_text", {"event": "session_ended", "reason": "user_ended", "receipt": {**receipt_ok, "retained": []}}),
    ("error with empty text", "server_text", {"error": ""}),
]
neg_fail = 0
for name, kind, body in negatives:
    d = KIND_TO_DEF[kind]
    rejected = bool(list(validator_for(d).iter_errors(body)))
    print("REJECTED" if rejected else "ACCEPTED (BAD)", "-", name)
    if not rejected:
        neg_fail += 1

print("COUNTS", counts, "negatives", len(negatives), "negatives_accepted_wrongly", neg_fail)
print("TOTAL failures:", failures + neg_fail)
sys.exit(1 if failures or neg_fail else 0)
