# Virtual Try-On Mirror (PoC)

An in-store mirror/display with an RGB camera that lets customers virtually try on clothing and jewellery. All customer-derived processing happens locally on the mirror machine.

```
Camera Capture → Human Perception → Body Reconstruction → Physical Measurement
→ Product Digitisation → Product Fitting → Physics Simulation → Three.js Rendering
```

## Status
**Phase A (architecture): COMPLETE, approved 2026-11-08.** Design decisions are Accepted (ADR-0001 to ADR-0008). **No application code exists yet**; nothing has been installed or downloaded. Next: Phase B (technology experiments), not started.

| Area | Status |
|---|---|
| Agent collection (16) | Created; lint passes (0 errors, 0 warnings) |
| Architecture | [Overview](docs/architecture/overview.md), ADRs 0001–0006 (Proposed), [threat model](docs/architecture/threat-model.md), [privacy requirements](docs/architecture/privacy/privacy-requirements.md), [backend review](docs/architecture/reviews/a-8-backend-review.md) |
| Contracts | session-api 0.3.0, product-asset 0.3.0, stream-envelope 0.2.0, others 0.1–0.2 (Proposed); further breaking changes pending gate G34 |
| Licences | [Technology register](docs/architecture/technology-register.md): 46 verified, 3 unverified, 7 Restricted |
| Frontend / backend | Not started |
| Tests | Contract example checks only ([evidence](evidence/2026-11-08-contracts-v0.3/README.md)); no application tests yet |

## Key constraints
- Customer images, frames, landmarks, masks, meshes, measurements and fit data **never leave the machine**.
- CPU-compatible execution required; GPU optional.
- Single-camera measurements are **estimates** until validated.
- Licences for every library, model, weight and asset are recorded in the [technology register](docs/architecture/technology-register.md).

## Documentation
- [CLAUDE.md](CLAUDE.md): rules for Claude Code sessions
- [docs/agents/](docs/agents/): orchestration, protocol, phases, task board
- [docs/architecture/](docs/architecture/): technology register, PoC targets, ADRs
- [contracts/](contracts/README.md): data contracts and Session API
- [agents/](agents/README.md): agent roster and provenance lock

## Running
Not yet available. Run and test commands will be added here in Phase C (walking skeleton).

## Open issues
- The dev laptop is the PoC machine (human decision 2026-11-08, task A-6); PoC demos are internal only (team and consenting testers), and the GPU may be used. See [evidence/2026-11-08-dev-machine](evidence/2026-11-08-dev-machine/README.md). Real mirror hardware is only for a future public deployment.
- People's data is never stored anywhere, not even for consenting testers ([ADR-0008](docs/architecture/decisions/0008-no-storage-of-peoples-data.md)).
- PoC targets are provisional hypotheses, not guarantees.
- MediaPipe (main perception candidate) sends anonymous usage metrics to Google; the human accepted this (G36) because the metrics contain no people's data, but its terms put user consent on the deployer (legal review PD-1 and the internal-tester notice).
- Legal review (jurisdiction, biometric classification, DPIA) is required before any public demo (G27–G31).

## Licence
Project licence: TBD. Agent definitions copied from [Agency Agents](https://github.com/msitarzewski/agency-agents) are MIT-licensed.
