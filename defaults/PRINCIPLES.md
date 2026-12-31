# Research Workspace Design Principles

Durable, tradeoff-bearing principles ranked in strict priority order (`P1 > P2 > ... > P6`).
This ranked list **is** the single priority ladder—higher rank always wins on conflict.

### P1: Primary Sources Beat Secondary Commentary
- **Rule:** Never treat a thread summary, tweet screenshot, or blog recap as ground truth when the primary source (git commit, source code, original talk/transcript, RFC, paper, or benchmark) is reachable. Inspect primary artifacts first and tag unverified claims `[UNVERIFIED]`.
- **Trade-off:** Takes extra minutes per investigation compared to skimming aggregators; slows initial triage in exchange for eliminating telephone-game distortions.
- **Enforced via:** judgment + `radar snapshot` / `radar yt` / `gh` primary fetch workflow

### P2: Determinism Over Prose
- **Rule:** Any recurring research or validation rule that can be enforced mechanically (deduplication, feed health, stale-baseline checks, required verdict headers, platitude detection) lives in code (`radar.py`, `elemental.py`, `env-setup.sh`), not in markdown reminders. Once enforced in code, delete redundant prose.
- **Trade-off:** Higher upfront scripting effort than jotting a rule in `AGENTS.md`, in exchange for 100% enforcement and zero recurring context-window token tax.
- **Enforced via:** code/check (`elemental check all`, `elemental self-test`)

### P3: Plain Markdown for Memory, Disposable SQLite for Indexing
- **Rule:** Durable human/agent knowledge (snapshots, transcripts, digests, evergreen notes, principles, goals, empirical verdicts) lives strictly as plain Markdown/YAML files (`rg`-searchable, `git`-diffable). SQLite (`data/radar.db`) is strictly a rebuildable index and sync cache.
- **Trade-off:** Less relational richness than a database-first note app, in exchange for zero vendor lock-in, instant grepability, and trivial version control.
- **Enforced via:** code/check (`radar.py` writes Markdown + YAML frontmatter to `snapshots/`, `transcripts/`, `digests/`)

### P4: Signal Diversity Over Feed Volume
- **Rule:** Keep `sources.yaml` lean and tiered (Tier 1 primary builders/repos, Tier 2 curated aggregators, Tier 3 background). Cap any single noisy source in digests (`--max-per-source 3`) and prune sources that yield zero useful signals over 30 days.
- **Trade-off:** Risks missing obscure niche chatter on high-volume channels in exchange for digests readable in under 5 minutes without alert fatigue.
- **Enforced via:** code/check (`radar digest --max-per-source`) + periodic source review

### P5: Falsify Before Adopting New Tools or Workflows
- **Rule:** Before adding a new skill, scraper, MCP server, or dependency to this environment, run the cheapest empirical test that could prove it unnecessary or broken (e.g., check preinstalled toolchain, test live reachability, measure runtime/accuracy) and record an explicit verdict (`ADOPT | ADAPT | REJECT | ASK`) in `research-log/`.
- **Trade-off:** Adds brief upfront friction against impulse installs in exchange for a fast, zero-bloat VM boot (`env-setup.sh`) and reproducible tooling.
- **Enforced via:** code/check (`elemental check research`) + judgment

### P6: Single Git Source, Auto-Synced Read-Only Context
- **Rule:** Never manually copy-paste skills, `PRINCIPLES.md`, or `GOALS.md` across machines or chat sandboxes; author once in Git and distribute read-only context to every surface (including no-Git sandboxes) via auto-synced plugin manifests, reserving bidirectional Git for writable repos.
- **Trade-off:** Adds small plugin manifest files and accepts read-only context delivery inside air-gapped sandboxes in exchange for zero per-device path files, zero manual Project Knowledge pastes, and zero cross-device drift.
- **Enforced via:** code/check (GitHub App auto-sync + `agy plugin` + `elemental check all`) + judgment

## Autonomy Boundary
- **Autonomous (Reversible):** Syncing feeds, archiving snapshots/transcripts, writing research notes, refactoring local scripts, and making reversible decisions inside approved `P1..P6` / `GOALS.md` (log the winning `P#` in 1 line).
- **STOP & ASK (Irreversible / Constitutional):** Editing `PRINCIPLES.md`, changing `GOALS.md` targets or `## Non-Goals`, deleting archived user notes, pushing to remote GitHub repos, or sending external messages.
