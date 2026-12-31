# Research Workspace Goals

Measurable success criteria, explicit non-goals, and regression guardrails in strict priority order (`G1 > G2 > ... > G5`).

## Non-Goals
- Building a custom web dashboard or GUI before CLI workflows and source curation prove daily value.
- Scraping auth-walled social sites via brittle headless-browser hacks instead of RSS/Atom, official APIs, or explicit user URLs.
- Installing heavy system packages (`apt-get` pandoc/ffmpeg/duckdb) when lightweight `uv` wheels + built-in `sqlite3`/`rg`/`jq` suffice.

### G1: Fast, Reliable Multi-Source Sync
- **Subsystem:** radar-sync
- **Metric:** Full sync wall-clock duration and source error count across `sources.yaml`
- **Baseline:** 5.8s, 16/16 sources OK, 0 errors (2026-12-29)
- **Target:** <= 12s wall-clock for full sync with >= 95% source success rate
- **Guardrail:** 0 unhandled exceptions; a failing single feed must never abort syncing other sources
- **Measure:** `time radar sync`

### G2: Fast, Idempotent Environment Bootstrap
- **Subsystem:** env-setup
- **Metric:** Warm rerun wall-clock duration of `/home/antigravity/env-setup.sh`
- **Baseline:** 1.22s warm rerun, ~5s cold uv install (2026-12-29)
- **Target:** <= 2s on warm rerun, <= 20s on cold VM boot
- **Guardrail:** Exit code 0 on two consecutive runs; never overwrites user edits to `sources.yaml`, `PRINCIPLES.md`, or `GOALS.md`
- **Measure:** `time bash /home/antigravity/env-setup.sh && time bash /home/antigravity/env-setup.sh`

### G3: High-Signal Daily Briefing Latency
- **Subsystem:** radar-digest
- **Metric:** Ranked digest generation time and source diversity in top 10 items
- **Baseline:** 0.4s, >= 4 distinct sources in top 10 (2026-12-29)
- **Target:** <= 1s runtime, >= 4 distinct sources in top 10 items
- **Guardrail:** 0 Rich markup stripping artifacts or uncaught date-parse errors
- **Measure:** `time radar digest --since 7d --limit 10`

### G4: Structural Compliance & Defect Catch Rate
- **Subsystem:** elemental-validator
- **Metric:** Seeded-defect catch rate in `elemental self-test` and workspace error count
- **Baseline:** 11/11 seeded defects caught, 0 workspace errors (2026-12-29)
- **Target:** 100% seeded-defect catch rate and 0 errors on `/home/antigravity/research`
- **Guardrail:** 0 false positives on valid `PRINCIPLES.md`, `GOALS.md`, and `research-log/*.md` fixtures
- **Measure:** `elemental self-test && elemental check all /home/antigravity/research`

### G5: Lean Context & Disk Footprint
- **Subsystem:** cost
- **Metric:** Combined line count across all 3 elemental `SKILL.md` files and venv disk footprint
- **Baseline:** 114 lines across 3 elemental skills (36 + 41 + 37, 2026-12-29)
- **Target:** <= 160 lines total across the 3 elemental `SKILL.md` files (zero unnecessary context tax)
- **Guardrail:** Never trim required deterministic gates or mechanical checks solely to hit line-count targets
- **Measure:** `wc -l /home/antigravity/.agents/skills/{design-principles,project-goals,empirical-research}/SKILL.md`
