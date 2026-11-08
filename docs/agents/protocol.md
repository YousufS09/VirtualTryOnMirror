# Agent Collaboration Protocol

These rules apply to every agent working in this repository.

## Core rules

1. **Implement, don't just plan.** When given an implementation task, write the code, write the tests, run them, and store evidence. Plans and recommendations alone do not complete an implementation task.
2. **Evidence before claims.** A result is reported only with the exact command run, its exit code, and an evidence path. Anything not executed is **NOT TESTED**.
3. **Honest status vocabulary**:
   - Task status: `TODO`, `IN PROGRESS`, `BLOCKED`, `DONE`, `PARTIAL`
   - Feature status (Reality Checker): `IMPLEMENTED — VERIFIED`, `IMPLEMENTED — UNTESTED`, `PARTIAL`, `MOCKED`, `NOT IMPLEMENTED`
   - Test result: `PASS`, `FAIL`, `NOT TESTED`, `NOT TESTED — BLOCKED: <reason>`
4. **Mocks are labelled.** Every mock is named or flagged as such in code (e.g. `MockPerceptionSource`), and reports list mocked components.
5. **Local data only, never stored.** Customer-derived data (frames, landmarks, masks, meshes, measurements, fit state) never leaves the mirror machine. No external AI/cloud APIs for it. It is temporary and session-only: never written to disk, logs, evidence, fixtures or browser storage, and never reused ([ADR-0008](../architecture/decisions/0008-no-storage-of-peoples-data.md)).
6. **Licences first.** Before a library, model, weight or asset is used in code, add it to [technology-register.md](../architecture/technology-register.md).
7. **Contracts are the interface.** Inter-stage data conforms to the schemas in [contracts/](../../contracts/). Changing a contract follows the contract-change flow in [orchestration.md](orchestration.md).
8. **Hardware (human decision 2026-11-08).** The PoC machine is the dev laptop (internal demos only), and its GPU may be used freely; CPU-only execution is not required. Record whether each benchmark used the GPU. (This replaces the earlier "CPU-only must work" rule.)
9. **Stay in scope.** Hand off out-of-scope work to the owning agent via the orchestrator rather than doing it silently.
10. **Respect gates.** See [orchestration.md § Human approval gates](orchestration.md#human-approval-gates).

## Delegation brief

The orchestrator's brief to an agent contains:

```markdown
**Task ID / title**:
**Phase**:
**Goal** (one sentence):
**Inputs**: contracts, fixtures, prior ADRs, relevant files
**Acceptance criteria**: measurable, linked to poc-targets.md where applicable
**Constraints**: local-only, people's data never stored (ADR-0008), GPU allowed (record use), licence rules, no installs/downloads unless authorised here: [yes/no]
**Out of scope**:
**Evidence location**: evidence/<YYYY-MM-DD>-<topic>/
**Report format**: the agent's completion report format
```

## Completion report (minimum fields)

Every agent's completion report includes at least:

- Status (`DONE` / `PARTIAL` / `BLOCKED`)
- Files created/modified
- Commands executed with exit codes
- Results, or NOT TESTED with the reason
- Mocked components
- Evidence paths
- Licence register changes
- Open issues and items needing human approval

## Evidence conventions

See [evidence/README.md](../../evidence/README.md). In short: one dated folder per topic, with raw logs, machine-readable results (JSON), captures, and a short `README.md` naming the commands and environment.

## Architecture decisions

Significant choices (runtime placement, model/library adoption, body representation, physics engine) are recorded as ADRs in [docs/architecture/decisions/](../architecture/decisions/README.md).
