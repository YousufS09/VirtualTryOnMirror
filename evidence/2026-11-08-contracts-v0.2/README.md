# Contracts v0.2 review: schema validation

- **Task**: A-2 (contract review), Software Architect, 2026-11-08
- **Machine**: interim dev machine ([2026-11-08-dev-machine](../2026-11-08-dev-machine/README.md)). Python 3.11.4, with pre-installed jsonschema 4.21.1, referencing 0.33.0 and PyYAML 6.0.1. Nothing installed.
- **Data**: synthetic examples written by hand, with `source.kind = mock`. No customer data and no camera frames.

| File | What it shows | Result |
|---|---|---|
| [schema-check.log](schema-check.log) | `Draft202012Validator.check_schema` on all 7 `contracts/*.schema.json`, and a PyYAML parse of the OpenAPI file (`3.1.0`, 10 paths) | exit 0 for both |
| [example-check.log](example-check.log) | [check_examples.py](check_examples.py): 11 valid synthetic instances pass; 9 deliberately invalid instances are rejected (non-canonical axes, file-path refs, missing `space`, non-metric measurements, external asset URL, missing `visible`, frame without blob, old payload version, blob on a control message); OpenAPI external `$ref` files exist | 0 failures, exit 0 |

Commands (from the repository root):
```bash
python -I -c "import json,sys,glob; from jsonschema import Draft202012Validator as V; [ (V.check_schema(json.load(open(f,encoding='utf-8'))), print('OK',f)) for f in sorted(glob.glob('contracts/*.schema.json')) ]"
python -I -c "import yaml; d=yaml.safe_load(open('contracts/session-api.openapi.yaml',encoding='utf-8')); print(d['openapi'], len(d['paths']))"
python -I evidence/2026-11-08-contracts-v0.2/check_examples.py .
```

**NOT TESTED**: the OpenAPI document was parsed as YAML but not validated against the OpenAPI 3.1 meta-schema, because no OpenAPI validator is installed. No producer or consumer code exists yet. The contract tests in both languages are task C-0.
