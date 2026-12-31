# Portable Engineering & Research Principles

Portable fallback defaults bundled with `elemental-research-skills`. For repository-specific tradeoffs, create a repo-local `./PRINCIPLES.md` (which automatically takes precedence over these defaults).

Durable, tradeoff-bearing principles ranked in strict priority order (`P1 > P2 > ... > P5`).
This ranked list **is** the single priority ladder—higher rank always wins on conflict.

### P1: Primary Sources Beat Secondary Commentary
- **Rule:** Never treat a thread summary, screenshot, or secondary recap as ground truth when the primary source (source code, git history, official spec/docs, benchmark, or live CLI probe) is reachable. Inspect primary artifacts first and tag unverified claims `[UNVERIFIED]`.
- **Trade-off:** Takes extra minutes per investigation compared to skimming summaries; slows initial triage in exchange for eliminating telephone-game distortions.
- **Enforced via:** judgment + live primary-source verification

### P2: Determinism Over Prose
- **Rule:** Any recurring validation or hygiene rule that can be enforced mechanically (lints, types, structural validators, automated tests, CI checks) lives in code, not in markdown reminders. Once enforced in code, delete redundant prose.
- **Trade-off:** Higher upfront scripting effort than jotting a note in `AGENTS.md`, in exchange for 100% enforcement and zero recurring context-window token tax.
- **Enforced via:** code/check (`elemental check all`, `elemental self-test`, project tests)

### P3: Plain Markdown for Durable Memory
- **Rule:** Durable decisions, research verdicts, and technical notes live strictly as plain Git-diffable, grep-searchable Markdown files. Any local index, database, or cache is strictly disposable and rebuildable.
- **Trade-off:** Less relational richness than a proprietary note app or database, in exchange for zero vendor lock-in, instant searchability, and portable version control across every OS.
- **Enforced via:** code/check (Git-tracked plain Markdown + `elemental check`)

### P4: Falsify Before Adopting New Tools or Workflows
- **Rule:** Before adding a new dependency, skill, tool, or architectural layer, run the cheapest empirical test that could prove it unnecessary or broken (check existing tools, probe live reachability, or run a timeboxed throwaway spike) and record an explicit verdict (`ADOPT | ADAPT | REJECT | ASK`).
- **Trade-off:** Adds brief upfront friction against impulse installs or over-engineering in exchange for lean, reproducible environments.
- **Enforced via:** code/check (`elemental check research`) + judgment

### P5: Single Git Source, Auto-Synced Read-Only Context
- **Rule:** Never manually duplicate or copy-paste skills, `PRINCIPLES.md`, or `GOALS.md` across machines or chat sandboxes; author once in Git and distribute read-only context to every surface (including no-Git sandboxes) via synced plugin manifests, reserving bidirectional Git for writable repos.
- **Trade-off:** Adds small plugin manifests and accepts read-only context delivery inside air-gapped sandboxes in exchange for zero per-device path files, zero manual Project Knowledge pastes, and zero cross-device drift.
- **Enforced via:** code/check (synced GitHub plugin manifests + `elemental check all`) + judgment

## Autonomy Boundary
- **Autonomous (Reversible):** Inspecting primary sources, running read-only probes, writing local research notes, running validators/tests, and making reversible decisions inside approved `P1..P5` / `GOALS.md` (log the winning `P#` in 1 line).
- **STOP & ASK (Irreversible / Constitutional):** Editing `PRINCIPLES.md`, changing `GOALS.md` targets or `## Non-Goals`, deleting archived user notes, modifying auth/security/billing, pushing to remote Git repos, or sending external messages.
