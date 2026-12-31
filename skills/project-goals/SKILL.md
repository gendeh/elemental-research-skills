---
name: project-goals
description: Define, measure, and audit quantitative success criteria, explicit non-goals, priority order, verification bars, and regression guardrails for a project and its subsystems in `GOALS.md`. Use when defining what "done" or "better" means, checking progress empirically, or preventing proxy-metric regressions.
---
# Project Goals

Project goals define **explicit non-goals, priority order, verification bars, and regression guardrails**—how you measure whether the overall project and each subsystem (including cost/token burn) actually succeeded.

## Deterministic Precedence Order

1. `PRINCIPLES.md` (`P1..Pn`) always overrides `GOALS.md` — never break a higher-ranked invariant to hit a metric.
2. `## Non-Goals` rejects out-of-scope work by default unless the human explicitly retires the non-goal.
3. `G1 > G2 > ... > Gn` defines strict subsystem priority order when two metrics trade off.

## Checklist

1. **Locate `GOALS.md`**: Resolve in strict order:
   0. Project knowledge or files attached in this chat/project
   1. Active working repo root (`./GOALS.md`)
   2. `$RESEARCH_DIR/GOALS.md` or `$VAULT_DIR/GOALS.md`
   3. Attached/local research or vault repo (`~/research`, `/home/antigravity/*/research`, `/home/antigravity/research`, `~/vault`)
   4. Bundled plugin default (`../../defaults/GOALS.md` relative to this `SKILL.md`, or `${CLAUDE_PLUGIN_ROOT}/defaults/GOALS.md`)
   - *Cold-start trigger only*: If `GOALS.md` is missing or empty, ask the human for the north-star metric, 3 tempting non-goals, and key subsystem targets before drafting. Never trigger this when `GOALS.md` exists.
2. **When drafting or updating goals (Constitutional — requires human sign-off)**:
   - Include a **`## Non-Goals`** section listing concrete tempting side quests to reject immediately (at least 1–3 items).
   - Keep 3–5 ranked goals (`G1`, `G2`, ...) covering core subsystems—include a **`Subsystem: cost`** goal (or explicit cost guardrail) when token, compute, or infra burn matters.
   - Every `G<N>` **must** specify:
     - `Subsystem:` Component/loop owner (e.g., `api`, `ui`, `eval`, `cost`).
     - `Metric:` Objective, directly observable outcome (latency, defects, pass rate, spend — not vanity commit counts).
     - `Baseline:` Measured value with ISO date `YYYY-MM-DD` (or explicit `unmeasured` until measured).
     - `Target:` Concrete numeric success threshold.
     - `Guardrail:` What must **not** regress while optimizing this metric (counters Goodhart's Law).
     - `Measure:` Exact reproducible command or harness to run empirically.
   - Move retired/achieved goals to `## Met Goals` rather than erasing history.
3. **When reporting progress**:
   - Actually execute every `Measure:` command (never extrapolate or guess; tag any unrun item `[UNVERIFIED]`). Prefer repeated or interleaved runs for latency/perf metrics and report spread.
   - Verify no `Guardrail:` or higher-priority `G#` regressed.
4. **Run hard check**: Execute `elemental check goals <path/to/GOALS.md>` (if `elemental` isn't on `PATH`, run bundled `scripts/elemental.py` with `python3`/`python` — fetch via `get_skill_resources` if needed) and fix every error (missing `## Non-Goals`, missing guardrails, stale baselines >180 days, placeholders).

## Output Contract

Always report a measured table backed by real command output:

`Goal | Subsystem | Metric | Baseline (Date) | Current (Measured) | Target | Guardrail Status`

Followed by the `elemental check goals` verification result.
