# Phase A Final Report (2026-11-08)

**Status: Phase A COMPLETE. Approved by the human on 2026-11-08.** All tasks A-1 to A-12 are DONE and verified. After approval: one local git commit "Phase A complete" (no push), then a Claude Code restart. Phase B has not started.

## Tasks
| Task | Result |
|---|---|
| A-1 Architecture | [Overview](../../docs/architecture/overview.md), ADR-0001/0003 (Accepted, amended for the laptop, GPU and Python 3.12) |
| A-2 Transport / Session API | Closed by A-8 + A-10 |
| A-3 Threat model | [Threat model](../../docs/architecture/threat-model.md): SEC-01…38, ADR-0005 (amended) |
| A-4 Privacy | [Privacy requirements](../../docs/architecture/privacy/privacy-requirements.md) PRIV-01…37, [data inventory](../../docs/architecture/privacy/data-inventory.md), [consent protocol v0.2](../../docs/architecture/privacy/ground-truth-consent-protocol.md) (DRAFT) |
| A-5 Targets | [poc-targets.md](../../docs/architecture/poc-targets.md): provisional hypotheses; privacy rows REQUIRED |
| A-6 Hardware | Dev laptop = PoC machine; internal demos only; GPU may be used |
| A-7 Licences | [Register](../../docs/architecture/technology-register.md): 46 verified, 7 Restricted, open items routed to B-1, B-2, E-2 |
| A-8 Backend review | [Review](../../docs/architecture/reviews/a-8-backend-review.md): 9 Majors, all applied in A-10 |
| A-9 Privacy-doc consistency | Done |
| A-10 Contract fixes | [ADR-0007](../../docs/architecture/decisions/0007-session-lifecycle-and-stream-v0-4.md): heartbeat, service-owned timers, one receipt per purge, check order, alignment, concurrency |
| A-11 Licence follow-ups | Telemetry controls (PRIV-03, SEC-38), MediaPipe metrics exception (G36), pickle-weight rule (SEC-20), GPU/laptop wording |
| A-12 Never store people's data | [ADR-0008](../../docs/architecture/decisions/0008-no-storage-of-peoples-data.md): debug capture removed everywhere; PRIV-29 = "no feature saves people's data"; accuracy checks = "measure, compare, discard" |

## Key decisions (all recorded in the [decision record](../../docs/architecture/phase-a-gate.md#decision-record-2026-11-08))
- People's data is temporary and session-only, **never stored anywhere** (ADR-0008, binding).
- PoC machine: dev laptop, internal demos only; GPU allowed.
- MediaPipe anonymous usage metrics accepted; people's data never leaves the machine.
- Python 3.12; restricted-licence rules; telemetry controls.
- Agent guard: `.claude/settings.json` blocks agents from `var/`, `captures/`, `sessions/`, `recordings/` and `evidence/**/raw/`.

## Contracts (final Phase A versions)
session-api **0.5.0**, session-common **0.2.0**, stream-envelope **0.4.0**, product-asset 0.3.0, perception-frame / body-model / measurements / fit-state 0.2.0, camera-calibration 0.1.0.

## Final validation ([final-validation-2.log](final-validation-2.log))
| Check | Result |
|---|---|
| `phase_a_review.py` (updated for v0.5 / ADR-0008) | 0 FAIL, 0 INFO |
| 8 JSON Schemas + Session API | valid; OpenAPI 3.1.0, v0.5.0 |
| Contract examples v0.5 | 63 valid, 120 rejected as intended, 0 failures |
| No contract defines `debugCapture` or `retained` | confirmed |
| Links, all markdown | 0 broken after this report was written |
| Agent lint / agent files vs lock | 0 errors, 0 warnings / unchanged |
| CR bytes (non-log files) | 0 in 76 files |
| Upstream Agency Agents / user-level agents / project commits | unchanged / 118 untouched / 0 |

Note: the A-8 experiment script ([a8_experiments.py](../2026-11-08-a8-backend-review/a8_experiments.py)) probes the **old v0.2** contracts for gaps; it now exits non-zero because those gaps are closed (the probes are rejected). That is the expected result of A-10, not a regression; the script is kept as historical evidence.

## Late fix found in the human's "did you miss anything?" review
Five agent definitions still contradicted the decisions. They were aligned on 2026-11-08: Evidence Collector, XR Immersive Developer, Human Perception, Body Reconstruction & Measurement, and Fitting & Physics ("CPU-first / no GPU", "consented ground-truth fixtures", "unless the human has approved otherwise", "retention rules"). The lock hashes for the two customised agents were updated. The 9 copied agents stay byte-identical; [agents/README.md](../../agents/README.md) rule 0 states that project rules override their generic guidance. Re-validation: review 0 FAIL, agent lint 0/0, 543 links 0 broken, 0 CR bytes.

## Open items (do not block Phase A)
- G19 disk-encryption status (human to check).
- Legal PD-1/PD-2/PD-3 (LQ-01…16, including the MediaPipe consent requirement LQ-16): needed before any public deployment or real-person accuracy check.
- Consent protocol v0.2 ("measure, compare, discard") is DRAFT and needs human approval before any tester is measured.

## NOT TESTED
OpenAPI 3.1 meta-schema validation and Ajv behaviour (no validators installed); FastAPI behaviour; every SEC/PRIV requirement (design only; tests planned for C-0, C-2, C-5 and Phase E); runtime network behaviour of libraries (E-2 egress test).
