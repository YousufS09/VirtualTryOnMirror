# Project Phases

Pipeline under construction:

```
Camera Capture → Human Perception → Body Reconstruction → Physical Measurement
→ Product Digitisation → Product Fitting → Physics Simulation → Three.js Rendering
```

Each phase has entry criteria, the agents it activates (see [orchestration.md](orchestration.md)), deliverables and an exit gate. A phase is complete only when its exit gate has evidence.

## Phase 0: Library and project setup
- **Goal**: Create and validate the project-specific agent collection and repository foundation.
- **Agents**: orchestrator, Evidence Collector, Reality Checker (validation)
- **Deliverables**: `.claude/agents/` (16 agents), `agents/` registry and lock file, docs skeleton, contract skeletons
- **Exit gate**: all 16 agents present; the linter passes with 0 errors; copied agents hash-match upstream; upstream clone unchanged; no commits/pushes

## Phase A: Architecture
- **Goal**: Agree the system architecture, contracts and privacy/security requirements.
- **Agents**: Software Architect (owner), Security Architect, Privacy Engineer; consult the Backend Architect and specialists
- **Deliverables**: architecture overview, runtime placement ADR (what runs in the browser vs local Python), transport ADR, contracts v0.1 reviewed, threat model, data-flow and retention/privacy requirements, populated `poc-targets.md`
- **Exit gate**: human approval of the architecture and targets

## Phase B: Technology experiments
- **Goal**: Validate candidates on the actual hardware before building on them.
- **Agents**: Human Perception (MediaPipe vs alternative), Body Reconstruction & Measurement (representation, Open3D, scale), Product Digitisation (TripoSR per category), Fitting & Physics (engines), XR Immersive (Three.js backdrop, calibration, occlusion); Performance Benchmarker consulted
- **Deliverables**: one spike per candidate with runnable code, measurements in `evidence/`, an ADR each, and technology register entries with licences
- **Exit gate**: each ADR accepted (human approval for restricted licences or downloads)
- **Scope change (human decision 2026-11-12)**: lean Phase B. Only B-1 (perception), B-2 (body/scale, done) and B-5 (physics) run here. The backdrop and latency spikes (B-4, B-7) move into Phase C; TripoSR and the offline pipeline (B-3, B-9) move to Phase D; whole-system memory (B-8) moves to Phase E; the transport benchmark (B-6) runs only if perception is placed in the Python service. See the task board.

## Phase C: Walking skeleton
- **Goal**: First end-to-end application, with mocks where needed, that exercises every contract.
- **Agents**: Software Architect, Backend Architect, Frontend Developer, XR Immersive Developer, specialists (mocks/initial real stages), Test Automation Engineer, Evidence Collector, Code Reviewer, Privacy Engineer
- **Deliverables**: runnable frontend plus local backend; camera backdrop; mock/real stages emitting contract-valid data; session start/end with data clearing; automated contract tests; documented run/test commands in `README.md`
- **Exit gate**: Reality Checker report listing each stage's status (MOCKED is acceptable here) with evidence of the end-to-end run

## Phase D: Feature implementation
- **Goal**: Replace mocks with real perception, reconstruction, measurement, digitisation, fitting and rendering.
- **Agents**: specialists (owners), Frontend/Backend, XR Immersive, Test Automation, Code Reviewer, Evidence Collector; Reality Checker at gate
- **Deliverables**: real implementation per stage, tests, measured accuracy/performance against targets
- **Exit gate**: Reality Checker shows each stage as `IMPLEMENTED — VERIFIED` or explains the remaining gaps

## Phase E: Hardening
- **Goal**: Security, privacy, accuracy, performance and end-to-end testing for the in-store demo.
- **Agents**: Security Architect, Application Security Engineer, Privacy Engineer, Performance Benchmarker, Test Automation Engineer, Evidence Collector, Reality Checker
- **Deliverables**: threat-model verification, appsec review, privacy verification (no egress, retention enforced), accuracy study results, performance report on the target machine, E2E test suite
- **Exit gate**: Reality Checker certification against `poc-targets.md` (default NEEDS WORK) plus human sign-off
