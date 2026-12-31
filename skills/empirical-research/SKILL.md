---
name: empirical-research
description: Research new asks, features, tools, or architectural ideas against installed skills, `PRINCIPLES.md`, and `GOALS.md` using live primary sources and pre-registered falsifying checks before building. Always concludes with a single verdict (`ADOPT`, `ADAPT`, `REJECT`, or `ASK`) saved to a persistent research note.
---
# Empirical Research

Test every new ask against your standing skills, principles, and goals **empirically**—using live primary sources and pre-registered falsification checks—before committing implementation effort.

## Deterministic Gate Pipeline (Execute Strictly in Order)

1. **Gate 1 — Standing Skills & Duplicate Check (free)**: Scan installed skills (`.agents/skills/`, `~/.gemini/config/plugins/`, and active skill list) to flag overlap, conflicts, or already-solved workflows. Record `Skills checked: <names or none>`.
2. **Gate 2 — Principle & Autonomy Check (free)**: Locate `PRINCIPLES.md` (project knowledge / attached chat files → active repo root `./PRINCIPLES.md` → `$RESEARCH_DIR` / `$VAULT_DIR` → local `~/research` → bundled plugin default `../../defaults/PRINCIPLES.md` relative to this `SKILL.md` / `${CLAUDE_PLUGIN_ROOT}/defaults/PRINCIPLES.md`). Read `P1..Pn` and `## Autonomy Boundary`.
   - If the ask violates a higher-ranked `P#`, it **cannot** be `ADOPT` as stated → short-circuit to `REJECT`, or to `ADAPT` *only* if a concrete reshaped option satisfies all `P#`.
   - If the ask requires an irreversible/constitutional change, note the `STOP & ASK` gate explicitly.
3. **Gate 3 — Non-Goals & Goals Mapping (free)**: Read `GOALS.md` from the same root.
   - If the ask matches `## Non-Goals`, default to `REJECT` (use `ASK` only if the human explicitly asked to retire that non-goal).
   - Map which `G#` (including `cost` / guardrails) this moves, and pre-register **`Kill criteria:`** upfront (expected metric delta + exact result that proves the idea is NOT worth building).
4. **Gate 4 — Cheapest Falsifying Empirical Check**: Pick the lowest-cost rung that can disprove the premise:
   - *Rung 1:* Inspect live primary source (code, git history, API/docs with **exact URL + ISO date checked**, CLI probe — zero training-data guesses)
   - *Rung 2:* Measure current real-world bottleneck / profile baseline
   - *Rung 3:* Timeboxed throwaway spike / falsifying prototype (discard after learning)
   - *Rung 4:* Offline / blinded A/B eval or shadow test
   - **Strict evidence rule:** Tag anything not directly measured or reproduced as `[UNVERIFIED]`. An `ADOPT` verdict **cannot** depend on `[UNVERIFIED]` evidence (enforced mechanically by `elemental`).
5. **Gate 5 — Counter-Case Challenge**: Test the strongest objection or edge case that would flip your provisional verdict, and state what evidence would reverse it.
6. **Gate 6 — Close the Loop (Propose Only) & Persist**:
   - If findings uncover a missing tradeoff, non-goal, or benchmark bar, add a 1-line diff proposal under `## Proposed Updates` — **never auto-edit `PRINCIPLES.md` or `GOALS.md`** without human sign-off.
   - Save the note with LF line endings to `<repo>/docs/research/YYYY-MM-DD-<slug>.md` (in a code repo) or `<research-root>/research-log/YYYY-MM-DD-<slug>.md`.
7. **Gate 7 — Run Hard Check**: Execute `elemental check research <path/to/note.md>` (if `elemental` isn't on `PATH`, run bundled `scripts/elemental.py` with `python3`/`python` — fetch via `get_skill_resources` if needed) and confirm exit code `0`.

## Output Contract

- **Lead on line 1** with exactly one verdict:
  - `Verdict: ADOPT` — premise empirically verified (zero `[UNVERIFIED]` load-bearing claims), passes all gates.
  - `Verdict: ADAPT` — premise partially holds or hits a constraint; specifies the exact reshaped approach.
  - `Verdict: REJECT` — falsified by principles, non-goals, or empirical evidence; do not build.
  - `Verdict: ASK` — reserved strictly for irreducible human taste, strategy, or irreversible/constitutional decisions that empirical checks cannot settle.
- Must include `Skills checked:`, cited `P#` and `G#`, `Kill criteria:`, live URLs/dates under `## Empirical Check`, and the `elemental check research` result.
