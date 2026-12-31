# Portable Research & Decision Quality Goals

Portable fallback defaults bundled with `elemental-research-skills`. For project-specific performance or product metrics, create a repo-local `./GOALS.md` (which automatically takes precedence over these defaults).

Measurable success criteria, explicit non-goals, and regression guardrails in strict priority order (`G1 > G2 > G3`).

## Non-Goals
- Adopting tools, libraries, or workflows based on secondary hype without running a cheap falsifying check first.
- Maintaining duplicate per-machine configuration files or manual copy-paste sync steps when Git-backed plugin sync suffices.
- Overriding repository-specific engineering goals with generic plugin defaults when a project defines its own `./GOALS.md`.

### G1: Structural Compliance & Defect Catch Rate
- **Subsystem:** elemental-validator
- **Metric:** Seeded-defect catch rate in `elemental.py self-test` and structural error count on bundled defaults
- **Baseline:** 11/11 seeded defects caught, 0 errors on defaults (2026-12-31)
- **Target:** 100% seeded-defect catch rate and 0 errors on checked `PRINCIPLES.md`, `GOALS.md`, and research notes
- **Guardrail:** 0 false positives on valid fixtures and 0 external non-stdlib Python dependencies
- **Measure:** `python3 -B scripts/elemental.py self-test && python3 -B scripts/elemental.py check all defaults`

### G2: Evidence-Bound Research Verdicts
- **Subsystem:** empirical-research
- **Metric:** Share of saved `ADOPT` research notes backed solely by directly verified primary evidence (zero `[UNVERIFIED]` load-bearing claims)
- **Baseline:** 100% verified, 0 `ADOPT` notes with `[UNVERIFIED]` claims (2026-12-31)
- **Target:** 100% of `ADOPT` verdicts pass `elemental.py check research` with 0 errors and explicit primary-source URLs or command outputs
- **Guardrail:** Never fabricate live web facts or bypass `[UNVERIFIED]` tagging when offline or blocked
- **Measure:** `python3 -B scripts/elemental.py check research <path/to/note.md>`

### G3: Lean Skill Context Footprint
- **Subsystem:** cost
- **Metric:** Combined line count across the three elemental `SKILL.md` files (`design-principles`, `project-goals`, `empirical-research`)
- **Baseline:** 124 lines across 3 elemental skills (41 + 46 + 37, 2026-12-31)
- **Target:** <= 160 lines total across the 3 elemental `SKILL.md` files
- **Guardrail:** Never drop deterministic gates, lookup precedence, or mechanical checks solely to hit line-count targets
- **Measure:** `wc -l skills/design-principles/SKILL.md skills/project-goals/SKILL.md skills/empirical-research/SKILL.md`
