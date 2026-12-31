---
name: design-principles
description: Draft, audit, and apply durable, tradeoff-bearing engineering and product decision principles in `PRINCIPLES.md`. Use when establishing how a project makes tradeoffs, resolving architectural ambiguity, or auditing whether a rule belongs in deterministic code rather than prose.
---
# Design Principles

Durable principles encode **tradeoffs, defaults, and hard invariants**—specifically where two sensible engineers would disagree, or where project policy diverges from model defaults.

## Deterministic Precedence Order

When deciding, evaluate strictly top-to-bottom (higher layer always wins):
1. **Mechanical checks** (types, lints, CI, `elemental`) — non-negotiable.
2. **`## Autonomy Boundary`** — hard **STOP & ASK** before constitutional edits (`PRINCIPLES.md`, `GOALS.md` targets/non-goals) or irreversible external actions (DB drops, auth/security changes, billing, force-push, prod deploys, external sends).
3. **Ranked principles (`P1 > P2 > ... > Pn`)** — `P1..Pn` *is* the single priority ladder; do not add a competing secondary ladder.

## Checklist

1. **Locate `PRINCIPLES.md`**: Resolve in strict order:
   0. Project knowledge or files attached in this chat/project
   1. Active working repo root (`./PRINCIPLES.md`)
   2. `$RESEARCH_DIR/PRINCIPLES.md` or `$VAULT_DIR/PRINCIPLES.md`
   3. Attached/local research or vault repo (`~/research`, `/home/antigravity/*/research`, `/home/antigravity/research`, `~/vault`)
   4. Bundled plugin default (`../../defaults/PRINCIPLES.md` relative to this `SKILL.md`, or `${CLAUDE_PLUGIN_ROOT}/defaults/PRINCIPLES.md`)
   - *Cold-start trigger only*: If `PRINCIPLES.md` is missing or empty, run one 5-question tradeoff interview with the human (priority order, non-negotiable invariants, unacceptable costs, reversible vs. irreversible stop-list, what can live in lint/CI) to draft it. Never trigger this interview when `PRINCIPLES.md` already exists.
2. **Apply existing principles to decisions**:
   - Read `## Autonomy Boundary` first. If irreversible or constitutional → **STOP & ASK**.
   - If reversible → read `P1..Pn` in rank order, choose autonomously using the highest-ranked applicable `P#`, log the winning `P#` in 1 line, and keep shipping.
3. **When drafting or editing a principle (Constitutional — requires human sign-off)**:
   - **Shift-left test first**: Can code, types, a lint rule, or CI enforce this? If yes, implement the deterministic check and **do not** add prose.
   - **10-second bad-PR rejection test**: Every `P<N>: <Name>` must be concrete enough to reject a bad PR or proposal in 10 seconds (no vague slogans like "clean code" or "high quality") and include:
     - `Rule:` Concrete tradeoff rule (`When X conflicts with Y, choose X`).
     - `Trade-off:` Explicit cost accepted or plausible proposal this rejects.
     - `Enforced via:` `code/check` vs `judgment`.
   - **Keep lean**: Aim for 5–9 principles (hard cap 15). Prune rules showing zero lift in evals or reviews.
   - **Maintain `## Autonomy Boundary`**: Keep explicit `Autonomous (Reversible):` and `STOP & ASK (Irreversible / Constitutional):` lists.
4. **Run hard check**: Execute `elemental check principles <path/to/PRINCIPLES.md>` (if `elemental` isn't on `PATH`, run bundled `scripts/elemental.py` with `python3`/`python` — fetch via `get_skill_resources` if needed) and fix every error.

## Output Contract

- When deciding: state `Autonomy: reversible` + name the exact winning `P#` and the concrete alternative it eliminated in 1 line (or stop immediately if irreversible).
- When proposing edits to `PRINCIPLES.md`: show the exact diff for human sign-off and report `elemental check principles` output.
