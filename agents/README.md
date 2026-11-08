# Agents

This folder is the **registry** for the project's agent collection. The agent definitions that Claude Code loads live in [`.claude/agents/`](../.claude/agents/).

| File | Purpose |
|---|---|
| [roster.txt](roster.txt) | The 16 agents: name, file, origin (copied / customised / new) and the phases each one is active in |
| [agency-agents.lock](agency-agents.lock) | Provenance: upstream commit, upstream path and SHA-256 hashes for every copied or customised agent |

## Origins

- **Copied (9)**: byte-identical copies of [Agency Agents](https://github.com/msitarzewski/agency-agents) definitions at the commit pinned in the lock file.
- **Customised (3)**: project-specific derivatives of upstream definitions. Each one starts with a "Project customisation" note:
  - XR Immersive Developer: camera-backdrop AR, calibration, projection alignment, mirroring, occlusion, performance
  - Evidence Collector: obsolete upstream paths/commands removed; command discovery, execution evidence and NOT TESTED reporting
  - Reality Checker: obsolete upstream paths/commands removed; implemented / partial / mocked / untested classification
- **New (4)**, prefixed `vtom-`: Human Perception; 3D Body Reconstruction & Measurement; Product Digitisation; Garment & Jewellery Fitting and Physics.

## Rules

0. **Project rules take precedence.** `CLAUDE.md`, the [decision record](../docs/architecture/phase-a-gate.md#decision-record-2026-11-08) and ADR-0008 (people's data is never stored) override any conflicting generic guidance in the agent definitions, especially the 9 byte-identical upstream copies (e.g. general advice about data retention, debug logging or CPU-only targets). The 4 new and 3 customised agents were aligned with these decisions on 2026-11-08.

1. **Never edit the upstream clone** (`C:\Users\Mohamed Yousuf\agency-agents`). All changes happen here.
2. **Copied files stay byte-identical.** To change one, convert it to `customised`: edit it, add a "Project customisation" note, and update its lock line and hash.
3. **Unique names.** Every `name:` in `.claude/agents/` must be unique. Project agents with the same name as a user-level agent (`~/.claude/agents/`) take precedence inside this project. This is intended.
4. **Validate after any change.** Run from the project root (Git Bash):
   ```bash
   bash "/c/Users/Mohamed Yousuf/agency-agents/scripts/lint-agents.sh" .claude/agents/*.md
   ```
   The linter only reads the files you pass it. It requires LF line endings and `name`, `description` and `color` frontmatter.

How agents are activated per phase: [docs/agents/orchestration.md](../docs/agents/orchestration.md).
