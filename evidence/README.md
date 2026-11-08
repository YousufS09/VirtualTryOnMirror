# Evidence

Stored proof that something was executed and what it produced. Reports from agents must point to files here. A claim without evidence is reported as **NOT TESTED**.

## Layout
```
evidence/
  YYYY-MM-DD-<topic>/
    README.md        # what was tested, requirement quoted, commands, environment, result summary
    *.log            # raw stdout/stderr of each command (include the exit code)
    *.json           # machine-readable results (timings, errors, metrics)
    *.png            # screenshots / turntables (non-identifying)
```

## Evidence README minimum fields
- Requirement(s) tested, quoted with source
- Exact commands and exit codes
- Environment: machine, CPU/GPU (and whether the GPU was used), OS, browser, library versions
- Fixtures used
- Result per requirement: PASS / FAIL / NOT TESTED (reason)
- Mocked components

## Privacy
Rules from [PRIV-30](../docs/architecture/privacy/privacy-requirements.md#priv-30--evidence-and-fixture-rules) and [SEC-26](../docs/architecture/threat-model.md#71-poc-must):
- **No real people's data in evidence, ever** (binding human decision 2026-11-08, [ADR-0008](../docs/architecture/decisions/0008-no-storage-of-peoples-data.md); [PRIV-29](../docs/architecture/privacy/privacy-requirements.md#priv-29--no-feature-saves-data-of-people)). Evidence uses synthetic or licensed fixtures only. No images, video, landmarks, masks, meshes, measurements or anything else derived from a real person captured by the project, not even of consenting testers and not by hash reference; there is no study store. Live-camera benchmarks with team members record only aggregate, non-personal numbers (latency, frame rate, counts).
- **Ground-truth accuracy evidence** contains only the anonymous error records of the [consent protocol](../docs/architecture/privacy/ground-truth-consent-protocol.md) ("measure, compare, discard"; DRAFT, needs human approval before use): signed errors per measurement name and size-match classes, with no absolute values, names, codes, times or order.
- **Provenance**: every evidence folder states that its inputs are synthetic or licensed, with the source.
- **Playwright traces, screenshots and videos only from fixture runs** (capture source `fixture` or `mock`, never `live`). E2E configuration must fail a run that has tracing on with a live camera.
- **Logs**: excerpts come from fixture-driven runs and follow the logging allow-list ([PRIV-27](../docs/architecture/privacy/privacy-requirements.md#priv-27--logging-allow-list)). Crash dumps are never copied into `evidence/` (debug capture no longer exists, ADR-0008).
- **Egress captures** (PRIV-34): store the analysed summary, not a raw capture that might contain sensitive content.
- Evidence is never uploaded to external services.
- Large media (video) is excluded from git by default; record its hash and local location in the evidence README.

The Phase 0 validation results are in the setup completion report. Phase A folders so far: [2026-11-08-dev-machine](2026-11-08-dev-machine/README.md), [2026-11-08-contracts-v0.2](2026-11-08-contracts-v0.2/README.md), [2026-11-08-contracts-v0.3](2026-11-08-contracts-v0.3/README.md), [2026-11-08-contracts-v0.4](2026-11-08-contracts-v0.4/README.md), [2026-11-08-contracts-v0.5](2026-11-08-contracts-v0.5/README.md).
