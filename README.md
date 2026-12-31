# Elemental Research Skills (Antigravity Plugin)

A lightweight, cross-OS, vault-aware Antigravity plugin implementing the **3 elemental decision skills** plus **Research Radar**, backed by a stdlib-only deterministic Python validator (`elemental.py`).

## Included Skills

| Skill | Role | Mechanical Check |
|---|---|---|
| `/design-principles` | Ranked tradeoff principles (`P1 > P2 > ... > Pn`) + `## Autonomy Boundary` | `elemental.py check principles` (rejects vague platitudes, enforces tradeoffs & autonomy gate) |
| `/project-goals` | Explicit `## Non-Goals` + ranked subsystem metrics, dated baselines, guardrails, cost | `elemental.py check goals` (enforces non-goals, guardrails, fresh baselines <=180d) |
| `/empirical-research` | 7-gate empirical falsification pipeline (`ADOPT \| ADAPT \| REJECT \| ASK`) | `elemental.py check research` (enforces `Skills checked:`, `Kill criteria:`, blocks `ADOPT` on `[UNVERIFIED]`) |
| `/research-radar` | Multi-source RSS/Atom/GitHub/YouTube/web-watch tracker + FTS5 search | `radar.py doctor` (disposable SQLite outside Git working trees) |

## Install

### Antigravity CLI / Desktop App (Windows PowerShell, macOS, Linux)

```bash
agy plugin install https://github.com/gendeh/elemental-research-skills
```

Then run `/skills reload` inside `agy` (or open a new session). All 4 skills appear immediately in `/`.

### Claude Code / Claude.ai

The repository includes `.claude-plugin/plugin.json` alongside `.antigravity-plugin/plugin.json`, so Claude Code and Claude.ai can load it directly. In Claude.ai Projects, attach your `PRINCIPLES.md` and `GOALS.md` to project knowledge (resolved first at Priority 0).

### Remote Agents (Cloud)

Attach this repository to any Antigravity Remote Project—`.agents/skills.json` automatically exposes all 4 skills under `skills/` with zero duplication.

## Vault & Research Workspace Path Resolution

All 4 skills and `radar.py` resolve your workspace in strict order:
0. Project knowledge or files attached in the current chat/project
1. Active working repository root (if `PRINCIPLES.md`, `GOALS.md`, or `sources.yaml` exists there)
2. `$RESEARCH_DIR` or `$VAULT_DIR` environment variable
3. Optional user-local path list at `~/.config/elemental-research/vault-paths.txt` (one path per line—keeps machine-specific paths out of version control)
4. Standard attached/local paths (`/home/antigravity/*/research`, `~/research`, `/home/antigravity/*/vault`, `~/vault`)

### Optional Local Path Configuration

**macOS / Linux (`~/.zshrc` or `~/.bashrc`):**
```bash
export RESEARCH_DIR="$HOME/research"
export VAULT_DIR="/path/to/your/vault"
```

**Windows PowerShell (`$PROFILE`):**
```powershell
$env:RESEARCH_DIR = "$env:USERPROFILE\research"
$env:VAULT_DIR = "$env:USERPROFILE\your-vault"
```

## Running the Validators Directly

```bash
# Pure stdlib Python — zero dependencies, works on Windows/macOS/Linux
python skills/design-principles/scripts/elemental.py self-test
python skills/design-principles/scripts/elemental.py check all /path/to/workspace
```
