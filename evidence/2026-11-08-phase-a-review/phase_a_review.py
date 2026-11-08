"""Phase A review checks (orchestrator, 2026-11-08). Read-only. Run from repo root:
    python -I evidence/2026-11-08-phase-a-review/phase_a_review.py .
Uses only pre-installed jsonschema / PyYAML. Exit code = number of FAIL lines.
"""
import glob
import json
import pathlib
import re
import sys

import yaml
from jsonschema import Draft202012Validator

root = pathlib.Path(sys.argv[1] if len(sys.argv) > 1 else ".")
fails = 0
infos = []


def check(ok, msg):
    global fails
    print(("PASS  " if ok else "FAIL  ") + msg)
    if not ok:
        fails += 1


def info(msg):
    infos.append(msg)
    print("INFO  " + msg)


def read(p):
    return (root / p).read_text(encoding="utf-8")


# 1. Deliverables exist
deliverables = [
    "docs/architecture/overview.md",
    "docs/architecture/threat-model.md",
    "docs/architecture/privacy/data-inventory.md",
    "docs/architecture/privacy/privacy-requirements.md",
    "docs/architecture/privacy/ground-truth-consent-protocol.md",
    "docs/architecture/phase-a-gate.md",
] + [f"docs/architecture/decisions/{n}" for n in (
    "0001-runtime-placement.md", "0002-local-transport.md", "0003-stack-baseline.md",
    "0004-contract-conventions-v0-2.md", "0005-security-baseline.md", "0006-contract-changes-v0-3.md")]
for d in deliverables:
    check((root / d).is_file(), f"deliverable exists: {d}")

# 2. ADR status: all Proposed, and indexed
idx = read("docs/architecture/decisions/README.md")
for f in sorted(glob.glob(str(root / "docs/architecture/decisions/0*.md"))):
    t = pathlib.Path(f).read_text(encoding="utf-8")
    m = re.search(r"\*\*Status\*\*:\s*([A-Za-z]+)", t)
    num = pathlib.Path(f).name[:4]
    check(m is not None and m.group(1) in ("Proposed", "Accepted"), f"ADR {num} status = {m.group(1) if m else 'MISSING'} (Proposed before gate, Accepted after)")
    check(num in idx, f"ADR {num} listed in decisions index")

# 3. Schemas valid; versions
versions = {}
for f in sorted(glob.glob(str(root / "contracts/*.schema.json"))):
    s = json.loads(pathlib.Path(f).read_text(encoding="utf-8"))
    try:
        Draft202012Validator.check_schema(s)
        ok = True
    except Exception as e:  # noqa: BLE001
        ok = False
        print("      ", e)
    versions[pathlib.Path(f).name] = s["$id"].rsplit(":", 1)[-1]
    check(ok, f"schema valid 2020-12: {pathlib.Path(f).name} ({versions[pathlib.Path(f).name]})")
    check(s["properties"].get("contractVersion", {}).get("const") in (None, versions[pathlib.Path(f).name]) or "contractVersion" not in s["properties"],
          f"contractVersion const matches $id: {pathlib.Path(f).name}")
api = yaml.safe_load(read("contracts/session-api.openapi.yaml"))
check(api["openapi"] == "3.1.0" and api["info"]["version"] in ("0.3.0", "0.4.0", "0.5.0"), f"session-api parses, openapi {api['openapi']}, version {api['info']['version']}")

# 4. Merge spot-checks (A-3/A-4 edits really applied)
schemas = api["components"]["schemas"]
csr = schemas.get("CreateSessionRequest", {})
check("debugCapture" not in csr.get("properties", {}), "CreateSessionRequest has no debugCapture (SEC-06 / PRIV-29)")
check("noticeVersion" in csr.get("required", []), "CreateSessionRequest requires noticeVersion (PRIV-12)")
# debugCapture lives in a shared base schema composed into Session/SessionCreated via allOf
# ADR-0008 (human decision 2026-11-08): debug capture removed; no schema may define debugCapture
dc = [n for n, s in schemas.items() if "debugCapture" in s.get("properties", {})]
check(not dc, f"no Session schema defines debugCapture (ADR-0008); found in {dc}")
# v0.4 (ADR-0007): DeletionReceipt / EndReason moved to session-common.schema.json
common = json.loads(read("contracts/session-common.schema.json")) if (root / "contracts/session-common.schema.json").is_file() else {}
rc = common.get("$defs", {}).get("DeletionReceipt") or schemas.get("DeletionReceipt", {})
cats = json.dumps(rc)
check('"logs"' not in cats, "DeletionReceipt categories exclude 'logs' (PRIV-21)")
check("verified" in rc.get("properties", {}), "DeletionReceipt has 'verified'")
check("retained" not in rc.get("properties", {}), "DeletionReceipt has no 'retained' (ADR-0008)")
api_txt = read("contracts/session-api.openapi.yaml")
check("streamToken" not in api_txt and "sessionToken" in api_txt, "session-api uses sessionToken, no streamToken")
check("securitySchemes" in api.get("components", {}), "bearer security scheme declared (SEC-05)")
check("no-store" in api_txt, "Cache-Control no-store documented (PRIV-25)")
pa = json.loads(read("contracts/product-asset.schema.json"))
fmt = pa["properties"]["asset"]["properties"]["format"]
check(fmt.get("const") == "glb" or fmt.get("enum") == ["glb"], f"product-asset format GLB only (const={fmt.get('const')}, enum={fmt.get('enum')})")
env = read("contracts/stream-envelope.schema.json")
check(("start_timeout" in env and "stream_lost" in env) or ("start_timeout" in json.dumps(common) and "stream_lost" in json.dumps(common) and "session-common" in env), "stream-envelope has start_timeout and stream_lost reasons")
check(versions.get("stream-envelope.schema.json") in ("0.2.0", "0.3.0", "0.4.0"), f"stream-envelope at {versions.get('stream-envelope.schema.json')} (0.2.0 pre-A-10, 0.3.0 after)")

# 5. Known cross-document inconsistencies (reported, not failures of the merge)
priv = read("docs/architecture/privacy/privacy-requirements.md")
inv = read("docs/architecture/privacy/data-inventory.md")
n_st = priv.count("streamToken") + inv.count("streamToken")
if n_st:
    info(f"privacy docs still mention 'streamToken' {n_st}x (contract now 'sessionToken'; ADR-0006 C1)")
if re.search(r"PRIV-18.*?404", priv, re.S) and "404" in priv:
    info("privacy-requirements still expects 404 after purge; contract returns 401 (ADR-0006 C3, gate item G25)")
if "DS15" not in inv:
    info("data-inventory does not list DS15 (screen contents) added by the merge")

# 6. Requirement ID completeness
sec = read("docs/architecture/threat-model.md")
sec_ids = set(re.findall(r"SEC-(\d{2})", sec))
priv_ids = set(re.findall(r"PRIV-(\d{2})", priv))
check(sec_ids >= {f"{i:02d}" for i in range(1, 38)}, f"SEC-01..37 all present ({len(sec_ids)} distinct)")
check(priv_ids >= {f"{i:02d}" for i in range(1, 38)}, f"PRIV-01..37 all present ({len(priv_ids)} distinct)")

# 7. Line endings in authored files
cr = [p for p in root.rglob("*") if p.is_file() and ".git" not in p.parts and p.suffix != ".log" and b"\r" in p.read_bytes()]
check(not cr, f"no CR bytes in authored files ({[str(p) for p in cr]})")

print(f"\nSUMMARY: {fails} FAIL, {len(infos)} INFO")
sys.exit(fails)
