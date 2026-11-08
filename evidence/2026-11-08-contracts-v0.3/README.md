# Contracts v0.3 (security and privacy merge): schema validation

- **Task**: merge of the A-3 (Security Architect) and A-4 (Privacy Engineer) proposed contract edits, Software Architect, 2026-11-08. Decision record: [ADR-0006](../../docs/architecture/decisions/0006-contract-changes-v0-3.md) (Proposed).
- **Requirements exercised** (schema level only): SEC-05 token placement, SEC-06 no debug capture in the API, SEC-08 no input echo, SEC-09 asset file names, SEC-10/PRIV-25 `no-store`, SEC-07 frame `shape`, PRIV-12 `noticeVersion`, PRIV-21 receipt semantics, PRIV-17/18 end reasons ([threat model § 7](../../docs/architecture/threat-model.md#7-security-requirements), [privacy-requirements.md](../../docs/architecture/privacy/privacy-requirements.md)).
- **Machine**: interim dev machine ([2026-11-08-dev-machine](../2026-11-08-dev-machine/README.md)). Python 3.11.4 with pre-installed jsonschema 4.21.1, referencing 0.33.0 and PyYAML 6.0.1. Nothing installed or downloaded.
- **Data**: synthetic examples written by hand (`source.kind = mock`, made-up ids and a made-up token). No customer data, no camera frames.
- **Mocked components**: none involved; no producer or consumer code exists.

| File | What it shows | Result |
|---|---|---|
| [schema-check.log](schema-check.log) | `Draft202012Validator.check_schema` on all 7 `contracts/*.schema.json`; PyYAML parse of the OpenAPI file (`3.1.0`, version `0.3.0`, 10 paths) | exit 0 for both |
| [example-check.log](example-check.log) | [check_examples.py](check_examples.py): meta-check of the 13 OpenAPI component schemas and the path-parameter schemas; 35 valid synthetic instances accepted; 70 deliberately invalid instances rejected; 66 structural checks of the OpenAPI document pass | 0 failures, exit 0 |
| [link-check.log](link-check.log) | [check_links.py](check_links.py): every relative markdown link and `#anchor` in the 12 markdown files edited or created by this merge resolves (GitHub heading slugs plus explicit `<a id>` anchors). A negative control (one missing anchor, one missing file) was reported as 2 broken links during development; that run was not saved | 199 links, 0 broken, exit 0 |

Deliberately invalid instances include: an `assetFile` / `asset.uri` with `..`, a leading dot, a trailing dot, Windows device names (`CON`, `nul`, `LPT1`, `COM1`, `Aux`, `PRN.v1`), `.gltf`, upper-case `.GLB`, percent-encoding, backslash, slash, space, a leading dash, an empty name and a 134-character name; `asset.format: gltf`; a `CreateSessionRequest` containing `debugCapture` or missing `noticeVersion`; a `Session` (GET) carrying `sessionToken` or the legacy `streamToken`; a `SessionCreated` without a token or with a 128-bit token; a `DeletionReceipt` listing `logs`, missing `retained` or `verified`, with an unknown reason, a duplicate category or an extra member; an `Error` with a FastAPI-style `input` member; a frame blob without `shape` or with a 1-D shape; old contract versions; an unknown envelope header field; a person with a `faceMesh` member. The structural checks confirm `no-store` on every `/sessions/**` response (except the 101 switch, which has no HTTP body), bearer or subprotocol security plus 401 on every session operation, 421 on every operation, the token returned only by `POST /sessions` 201, no `streamToken` anywhere, and identical end-reason enums in the Session API and the stream envelope.

Commands (from the repository root):
```bash
python -I -c "import json,glob; from jsonschema import Draft202012Validator as V; [ (V.check_schema(json.load(open(f,encoding='utf-8'))), print('OK',f)) for f in sorted(glob.glob('contracts/*.schema.json')) ]"
python -I -c "import yaml; d=yaml.safe_load(open('contracts/session-api.openapi.yaml',encoding='utf-8')); print(d['openapi'], d['info']['version'], len(d['paths']))"
python -I evidence/2026-11-08-contracts-v0.3/check_examples.py .
python -I evidence/2026-11-08-contracts-v0.3/check_links.py . <the 12 files listed in link-check.log>
```

**Result per item**: schema meta-validation PASS; OpenAPI parse PASS; example and structure checks PASS (0 failures).

**NOT TESTED**:
- The OpenAPI document was not validated against the OpenAPI 3.1 meta-schema (no OpenAPI validator is installed). Its component schemas were meta-checked as JSON Schema 2020-12.
- The regular expressions were run with Python `re` (jsonschema). ECMAScript (Ajv, task C-0) was not run; the patterns use only lookahead and character classes, which both engines support.
- Rules that JSON Schema cannot express (bystander field restriction, byte-level stream limits, `byteLength` arithmetic, timer values, header checks, token comparison, the purge itself) are not tested here; they belong to C-0, C-2 and C-5.
- The [v0.2 checker](../2026-11-08-contracts-v0.2/README.md) was not re-run. It is historical and is expected to fail against v0.3 because its examples use the old versions.
