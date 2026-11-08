# Agent Orchestration

The **main Claude Code session is the orchestrator**. It reads the task board, decides the current phase, delegates to the minimum set of specialist agents, integrates their results, and keeps the human in the loop for gated decisions.

## Orchestrator responsibilities

1. Keep [task-board.md](task-board.md) current: one owner agent per task, a phase, a status, and links to evidence.
2. Activate only the agents the current phase and task need. **Do not invoke every agent for every task.**
3. Give each delegated agent a self-contained brief (see [protocol.md](protocol.md#delegation-brief)). Subagents start without this conversation's context.
4. Never accept a completion report at face value. Require the agent's completion format, check cited evidence paths exist, and route anything claimed as "done" past the gate agents for the phase.
5. Stop and ask the human at every [approval gate](#human-approval-gates).

## Activation matrix

`●` = owner/primary, `○` = consulted or reviewer, blank = not activated by default.

| Agent | 0 Setup | A Architecture | B Experiments | C Walking skeleton | D Features | E Hardening |
|---|---|---|---|---|---|---|
| Software Architect | | ● | ○ | ● | ○ | ○ |
| Security Architect | | ● | | ○ | | ● |
| Application Security Engineer | | | | | ○ | ● |
| Privacy Engineer | | ● | ○ | ○ | ○ | ● |
| Backend Architect | | ○ | | ● | ● | ○ |
| Frontend Developer | | | | ● | ● | ○ |
| XR Immersive Developer | | ○ | ● | ● | ● | ○ |
| Code Reviewer | | | | ○ | ○ | ○ |
| Evidence Collector | ● | | ○ | ● | ● | ● |
| Reality Checker | ● | | | ○ (gate) | ○ (gate) | ● |
| Test Automation Engineer | | | | ● | ● | ● |
| Performance Benchmarker | | | ○ | | ○ | ● |
| Human Perception Engineer | | ○ | ● | ● | ● | ○ |
| 3D Body Reconstruction & Measurement Engineer | | ○ | ● | ● | ● | ○ |
| Product Digitisation Engineer | | ○ | ● | ● | ● | ○ |
| Garment & Jewellery Fitting and Physics Engineer | | ○ | ● | ● | ● | ○ |

## Typical flows

**Specialist implementation task (Phase B–D)**
1. Orchestrator briefs the owner specialist.
2. The specialist implements, tests and stores evidence, then returns its completion report.
3. Code Reviewer reviews the diff for changes touching shared code or contracts.
4. Evidence Collector re-runs the cited commands and confirms the evidence.
5. At a phase gate, Reality Checker classifies each feature (verified / untested / partial / mocked / not implemented).

**Contract change**
Owner proposes → Software Architect reviews → affected consumers are consulted → ADR when breaking → contract tests updated.

**Anything touching customer-derived data**
Privacy Engineer is consulted. Security Architect is consulted when it crosses a process or network boundary.

## Human approval gates

The orchestrator must stop and obtain explicit human approval before:

- Major architectural changes (new service boundary, change of runtime placement, contract-breaking change)
- Adopting any component with a **restricted, non-commercial, research-only or unclear licence**
- **Any** processing of customer-derived data by an external service
- Downloading model weights or installing dependencies outside an approved task
- Irreversible operations: deleting data/files not created in the current task, history rewrites, commits/pushes when not requested, publishing anything
- Collecting ground-truth data from people (consent protocol required)

Record each approval in the relevant ADR or on the task board with date and approver.
