# Phase A review: orchestrator verification (2026-11-08)

**Requirement**: [phases.md, Phase A](../../docs/agents/phases.md#phase-a-architecture): "Exit gate: human approval of the architecture and targets". Human request 2026-11-08: confirm whether Phase A has completed, review outputs, verify the merge, run validations, update the task board, and do not start Phase B.

**Environment**: dev laptop ([profile](../2026-11-08-dev-machine/README.md)); Python 3.11.4 with pre-installed jsonschema 4.21.1 and PyYAML 6.0.1; Git Bash. No installs.

## Commands and results
| Command | Exit | Result | Log |
|---|---|---|---|
| `python -I evidence/2026-11-08-phase-a-review/phase_a_review.py .` | 0 | 54 PASS, 0 FAIL, 3 INFO | [phase-a-review.log](phase-a-review.log) |
| `python -I evidence/2026-11-08-contracts-v0.3/check_examples.py .` | 0 | TOTAL failures: 0 | [supporting-checks.log](supporting-checks.log) |
| `python -I evidence/2026-11-08-contracts-v0.3/check_links.py . <all *.md>` | 0 | 318 relative links in 46 files, 0 broken | supporting-checks.log |
| `bash <agency-agents>/scripts/lint-agents.sh .claude/agents/*.md` | 0 | 0 errors, 0 warnings, 16 files | supporting-checks.log |
| Agent hash check against `agents/agency-agents.lock` | n/a | 0 agent files changed | supporting-checks.log |
| Boundary checks | n/a | upstream clone: 0 porcelain lines, HEAD `b37b5bb`; 118 user-level agents; 0 project commits; no `.claude/settings.json` | supporting-checks.log |

The first run of `phase_a_review.py` reported 2 FAIL. Both were defects in the check script, not in the contracts: `debugCapture` is read-only in the shared `SessionCommon` component, and product-asset `format` is `const: "glb"` with a description. The checks were corrected and re-run, and the log above is the corrected run.

## What the review covers
- All 12 Phase A deliverables exist; ADRs 0001–0006 are all `Proposed` and indexed
- 7 JSON Schemas are valid under draft 2020-12, and `contractVersion` matches `$id`; Session API parses (OpenAPI 3.1.0, v0.3.0)
- Merge spot-checks of the A-3/A-4 edits (all applied): `debugCapture` removed from the request and read-only on `Session`; `noticeVersion` required; receipt without `logs`, with `retained`/`verified`; `sessionToken` plus bearer scheme; `no-store`; GLB-only assets; envelope 0.2.0 with `start_timeout`/`stream_lost`
- SEC-01…37 and PRIV-01…37 all present; no CR bytes in authored files

## Findings (INFO, not merge failures)
1. The privacy documents still say `streamToken` (5×); the contracts use `sessionToken` (ADR-0006 C1).
2. PRIV-18 verification still expects 404 after a purge; the contract returns 401 (ADR-0006 C3; gate item G25).
3. The data inventory does not list DS15 (screen contents) added during the merge.

## NOT TESTED
- OpenAPI 3.1 meta-schema validation (no validator installed)
- Ajv/JavaScript regex behaviour of the schema patterns
- Every security and privacy requirement: design only, verification planned for Phases C–E
