# Contracts v0.5 (no storage of people's data): schema validation

- **Task**: A-12 (with A-11), Privacy Engineer and Security Architect, 2026-11-08. Decision record: [ADR-0008](../../docs/architecture/decisions/0008-no-storage-of-peoples-data.md) (Accepted, binding human decision 2026-11-08).
- **Contracts under test**: [session-api.openapi.yaml](../../contracts/session-api.openapi.yaml) **0.5.0**, [stream-envelope.schema.json](../../contracts/stream-envelope.schema.json) **0.4.0**, [session-common.schema.json](../../contracts/session-common.schema.json) **0.2.0**, and the unchanged contracts they reference (perception-frame, body-model, measurements, fit-state 0.2.0; product-asset 0.3.0; camera-calibration 0.1.0).
- **Requirements exercised** (schema level only): [PRIV-29](../../docs/architecture/privacy/privacy-requirements.md#priv-29--no-feature-saves-data-of-people) "no feature exists that saves images or other data of people" and SEC-06 (the contract part: no `debugCapture` anywhere, no `retained` in the receipt); PRIV-21 (receipt semantics, `verified` kept); plus every v0.4 case kept as regression (A-8 BA-01 to BA-15, SEC-04/05/07/08/10, PRIV-06/17/18/25).
- **Machine**: the dev laptop, which is the PoC machine ([2026-11-08-dev-machine](../2026-11-08-dev-machine/README.md)). Python 3.11.4 with the pre-installed jsonschema 4.21.1, referencing 0.33.0 and PyYAML 6.0.1 (printed in [schema-check.log](schema-check.log)). GPU not used. Nothing installed or downloaded.
- **Data**: synthetic examples written by hand (`source.kind = mock`, made-up ids and a made-up token). No people's data, no camera frames.
- **Mocked components**: none involved; no producer or consumer code exists.

| File | What it shows | Result |
|---|---|---|
| [schema-check.log](schema-check.log) | `Draft202012Validator.check_schema` on all 8 `contracts/*.schema.json`; PyYAML parse of the OpenAPI file (`3.1.0`, version **`0.5.0`**, 10 paths); library versions | exit 0 for all three |
| [example-check.log](example-check.log) | [check_examples.py](check_examples.py) (copied from the [v0.4 checker](../2026-11-08-contracts-v0.4/README.md) and updated): one `referencing` registry holding every `contracts/*.schema.json` (by `$id` URN and file URI) plus the OpenAPI document; meta-check of the 15 OpenAPI component schemas; **63** valid synthetic instances accepted; **120** deliberately invalid instances rejected; **157** structural, cross-contract and framing checks | 0 failures, exit 0 |
| [link-check.log](link-check.log) | [../2026-11-08-contracts-v0.3/check_links.py](../2026-11-08-contracts-v0.3/check_links.py) on every `*.md` file in the repository (relative links and `#anchors`). A first run found 2 broken anchors caused by two renamed headings (overview § 5, threat model § 4.2); legacy `<a id>` anchors were added and the run repeated | 524 links in 55 files, 0 broken, exit 0 |
| [phase-a-review-run.log](phase-a-review-run.log) | The orchestrator's [phase_a_review.py](../2026-11-08-phase-a-review/phase_a_review.py) run unchanged against the v0.5 state (the script was not edited) | **4 FAIL by design**, exit 4: it hard-codes pre-ADR-0008 expectations: session-api version in (0.3.0, 0.4.0), a read-only `debugCapture`, `DeletionReceipt` has `retained`, and stream-envelope in (0.2.0, 0.3.0). All four now fail because the binding decision removed or bumped exactly those items. The orchestrator owns the script |

**New in v0.5 (ADR-0008)**:
- **Rejected**: a `DeletionReceipt` containing `retained` (empty list and non-empty list), through session-common directly, through the OpenAPI alias and inside a `session_ended` message; a `Session` (GET/PUT) with `debugCapture` `true` and `false`; a `SessionCreated` (POST 201) with `debugCapture`; a `CreateSessionRequest` with `debugCapture` `true` and `false`; an envelope at the old `contractVersion` 0.3.0.
- **Accepted**: a receipt without `retained` (all 7 reasons in `session_ended`; `verified: false` with `stream_lost`); `Session` and `SessionCreated` without `debugCapture`.
- **Structural**: `info.version` 0.5.0; `info.description` names stream-envelope 0.4.0 and session-common 0.2.0; no `RetainedCategory` component or definition; `SessionCommon` neither defines nor requires `debugCapture`; `CreateSessionRequest` is closed and has no `debugCapture`; `Session`/`SessionCreated` are closed (`unevaluatedProperties: false`); no "Recording for testing" text; session-common `$id` 0.2.0; the envelope references only session-common 0.2.0; `DeletionReceipt` has no `retained` property, does not require it, is closed and still requires `verified`; **no contract file defines a property named `debugCapture` or `retained`** (recursive scan of every `properties` map in the OpenAPI document and all JSON Schemas).
- Removed from the v0.4 checker: the valid "receipt with retained debug data" cases and the `RetainedCategory` alias check, because those constructs no longer exist.

**Scope**: these checks show what the schemas accept and reject. They do not show that any implementation follows them (none exists). The PRIV-29 code/config scan and the no-write-path test are C-1/C-5 work and are **NOT TESTED**.

**Commands** (from the repository root, Git Bash; outputs piped through `tr -d '\r'`):
```bash
python -I -c "import json,glob; from jsonschema import Draft202012Validator as V; [ (V.check_schema(json.load(open(f,encoding='utf-8'))), print('OK',f)) for f in sorted(glob.glob('contracts/*.schema.json')) ]"
python -I -c "import yaml; d=yaml.safe_load(open('contracts/session-api.openapi.yaml',encoding='utf-8')); print(d['openapi'], d['info']['version'], len(d['paths']))"
python -I evidence/2026-11-08-contracts-v0.5/check_examples.py .
python -I evidence/2026-11-08-contracts-v0.3/check_links.py . $(find . -path ./.git -prune -o -name '*.md' -print)
```
