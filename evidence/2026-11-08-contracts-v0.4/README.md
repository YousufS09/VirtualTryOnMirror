# Contracts v0.4 (session lifecycle and stream protocol): schema validation

- **Task**: A-10, Software Architect, 2026-11-08. Decision record: [ADR-0007](../../docs/architecture/decisions/0007-session-lifecycle-and-stream-v0-4.md) (Accepted, gate item G34), from the [A-8 backend review](../../docs/architecture/reviews/a-8-backend-review.md).
- **Contracts under test**: [session-api.openapi.yaml](../../contracts/session-api.openapi.yaml) 0.4.0, [stream-envelope.schema.json](../../contracts/stream-envelope.schema.json) 0.3.0, the new [session-common.schema.json](../../contracts/session-common.schema.json) 0.1.0, and the unchanged contracts they reference.
- **Requirements exercised** (schema level only): A-8 BA-01 heartbeat, BA-02 `session_state` and the DELETE reason, BA-03 receipt in `session_ended` and shared definitions, BA-06 status codes and `default` responses, BA-07 `hello` negotiation, BA-08 blob alignment and shapes, BA-10/11/13/14/15 minor items; SEC-04/05/07/08/10, PRIV-06 (≤ 640 px), PRIV-17/18/21 (end reasons, receipt), PRIV-25 (`no-store`).
- **Machine**: interim dev machine ([2026-11-08-dev-machine](../2026-11-08-dev-machine/README.md)). Python 3.11.4 with the pre-installed jsonschema 4.21.1, referencing 0.33.0 and PyYAML 6.0.1 (versions printed in [schema-check.log](schema-check.log)). Nothing installed or downloaded.
- **Data**: synthetic examples written by hand (`source.kind = mock`, made-up ids and a made-up token). No customer data, no camera frames.
- **Mocked components**: none involved; no producer or consumer code exists.

| File | What it shows | Result |
|---|---|---|
| [schema-check.log](schema-check.log) | `Draft202012Validator.check_schema` on all 8 `contracts/*.schema.json` (including session-common); PyYAML parse of the OpenAPI file (`3.1.0`, version `0.4.0`, 10 paths); library versions | exit 0 for all three |
| [example-check.log](example-check.log) | [check_examples.py](check_examples.py) (extends the [v0.3 checker](../2026-11-08-contracts-v0.3/README.md)): one `referencing` registry holding every `contracts/*.schema.json` (by `$id` URN and file URI) plus the OpenAPI document; meta-check of the 16 OpenAPI component schemas; **63** valid synthetic instances accepted; **109** deliberately invalid instances rejected; **148** structural, cross-contract and framing checks | 0 failures, exit 0 |
| [link-check.log](link-check.log) | [../2026-11-08-contracts-v0.3/check_links.py](../2026-11-08-contracts-v0.3/check_links.py) on the 8 markdown files created or edited by A-10 (relative links and `#anchors`) | 189 links, 0 broken, exit 0 |

**Valid instances include**: `hello` with `upload` size and formats and all six contract names; `hello_ack` with process size, `pixelFormat` and `maxMessageBytes`; `heartbeat` from the service (`{}`) and from the client (with and without a Continue answer); `session_state` with nothing pending and with each `pending` value; `session_ended` carrying a full receipt for each of the 7 reasons and with `verified: false`; a second `float32` blob at an 8-aligned offset; `frame_dropped{processing_error}`; `EndSessionRequest {reason: user_ended}`; receipts through the session-common alias; bounded `Selection`; each new error code; `Health.status = starting`.

**Deliberately invalid instances include** (each rejected, and the log shows the first validation message, which names the intended rule):
- heartbeat: missing `promptAnswered`, an extra member, `promptAnswered` true with no prompt, an unknown prompt, no payload, a blob, an integer `frameId`;
- `session_state`: a pending prompt without deadline, a deadline with nothing pending, states `ending`/`ended`/`prompt`, missing `maxEndsAt`, a blob;
- `session_ended`: the old 0.2.0 payload `{reason, deletedAt}`, a receipt listing `logs`, a receipt without `verified`, an unknown reason, an extra payload member;
- `DELETE` body claiming each non-user reason (`idle_timeout`, `stream_lost`, `start_timeout`, `max_duration`, `operator`, `service_shutdown`), an empty body object, an extra member;
- `hello` missing `upload`/`contracts`/`capture`/`maxInFlight`, `upload` missing width, height or `pixelFormats`, width 1280, empty or unknown formats, an empty `contracts` map, missing `session-common`/`session-api`/`perception-frame`, a non-semver version; `maxInFlight` 0, 3 and 4 in `hello`, 4 in `hello_ack`; `hello_ack` missing each required field, `processWidth` 1280, `maxMessageBytes` 16 MiB;
- blobs: shape `[0,0,4]` with `byteLength` 0, a shape dimension of 0, `byteLength` 0, `byteOffset` 3, 4 and 36 868 (**misaligned offsets are expressible**: `multipleOf: 8`), an empty shape, a `float32` frame blob, frame width 1280;
- envelope `sessionId` `"s1"`; free-form or over-long error code/message; an error member echoing a value; unknown message types `ping`/`resume`; old `contractVersion`; the session-common root (definitions only);
- `Selection` with 10 000 ids (the A-8 probe), 11 ids, a duplicate, markup in an id or size label, 11 overrides, a 17-character label, a path as an override key; `Session.state` `ending`/`ended`; `Health.status` `ready`; and the earlier v0.3 cases kept as regression (token in `Session`, `debugCapture` in the request, `logs` in the receipt, input-echoing `Error`, asset-name traversal and device names).

**Structural checks** (OpenAPI document and cross-contract): `info.version` 0.4.0; the check order 421 → 403 → 404/405 → 401 → 413 → 415 → 400 → 409 → 503 appears in that order in `info.description`; every operation has a `default` `Error` response with `no-store`; every error response and every `/sessions/**` response (except the 101 switch) carries `no-store`; 421 everywhere; 403 on every non-GET operation and the stream, and not on plain GETs; 413 and 415 on every operation with a body; 401 and the right security scheme on every session operation; the token only in `POST /sessions` 201; `Retry-After` on the 409 and 503 of `POST /sessions`; the `DELETE` body is optional and is `EndSessionRequest`, its 200 body is `DeletionReceipt`, and its description states the purge race; the shared components are `$ref` aliases to session-common; `EndReason` is defined only in session-common; envelope `$id`/`contractVersion` 0.3.0, the new types, `SessionIdString` and the receipt references, `multipleOf: 8`, minimum 1 for `byteLength` and shape items, `maxInFlight` maximum 2, and the alignment, byte-order and close-code text.

**Framing section** (stdlib only; it uses no mocks, and it is not an implementation test because no codec exists): builds `VTM1` byte strings for four synthetic headers, pads each header with spaces so the blob section starts at a multiple of 8, and checks that the padded header parses back to the same object; also checks the little-endian `float32` byte order.

## Commands
From the repository root (Git Bash). Each log holds the command line, its output and `exit=<code>`. Output was piped through `tr -d '\r'`, because Windows Python writes CRLF to stdout and the repository uses LF only; no other change was made.
```bash
python -I -c "import json,glob; from jsonschema import Draft202012Validator as V; [ (V.check_schema(json.load(open(f,encoding='utf-8'))), print('OK',f)) for f in sorted(glob.glob('contracts/*.schema.json')) ]"
python -I -c "import yaml; d=yaml.safe_load(open('contracts/session-api.openapi.yaml',encoding='utf-8')); print(d['openapi'], d['info']['version'], len(d['paths']))"
python -I evidence/2026-11-08-contracts-v0.4/check_examples.py .
python -I evidence/2026-11-08-contracts-v0.3/check_links.py . <the files listed in link-check.log>
```

**Result per item**: schema meta-validation PASS; OpenAPI parse PASS; example, structure and framing checks PASS (0 failures); link check PASS (0 broken).

## NOT TESTED
- The OpenAPI document was not validated against the OpenAPI 3.1 meta-schema (no OpenAPI validator is installed). Its component schemas were meta-checked as JSON Schema 2020-12.
- Patterns and `multipleOf` were evaluated by Python jsonschema only. Ajv (TypeScript, task C-0) was not run.
- Everything the schemas cannot express: the check order at runtime, header checks, token comparison, byte-level framing limits, `byteLength` arithmetic, payload width/height = blob shape, `pixelFormat` = `hello_ack.pixelFormat`, the major.minor comparison, `seq`/`frameId` sequencing, heartbeat timing (1 s / 3 s / 2 s), service-owned timers, the purge (generation, 800 ms drain, warm-process termination, one receipt, the DELETE race), close codes and browser clearing. These belong to C-0 (transcripts, property tests), C-1/C-2 and C-5.
- The [v0.3 checker](../2026-11-08-contracts-v0.3/README.md) was not re-run against v0.4; it is historical and expected to fail (old versions, old `session_ended` payload, Origin 400).
- `evidence/2026-11-08-phase-a-review/phase_a_review.py` was run for the A-10 report; its v0.3 version assertions fail by design after this bump (reported to the orchestrator; the script was not edited).
