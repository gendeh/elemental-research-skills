---
name: research-radar
description: Sync curated AI/engineering feeds, GitHub repos, and web watches; generate ranked briefings; snapshot primary articles to Markdown; fetch YouTube talk transcripts; and search accumulated research notes via the `radar` CLI. Use when the user asks to catch up on the latest news, track builders/repos, archive a URL or video, or update their research watchlist.
---
# Research Radar

Use the `radar` CLI (on `PATH`, or bundled `scripts/radar.py` via `uv run --with-requirements requirements.txt python scripts/radar.py`) to pull primary signals without drowning in noise.

## Research Root Auto-Resolution

`radar.py` automatically resolves the research workspace in strict order:
1. `$RESEARCH_DIR` environment variable
2. Current directory (if `sources.yaml` is present)
3. `$VAULT_DIR` (checking `<VAULT_DIR>/research` then `<VAULT_DIR>` for `sources.yaml`)
4. Paths listed in `~/.config/elemental-research/vault-paths.txt` (one path per line)
5. Attached cloud repos (`/home/antigravity/*/research`, `/home/antigravity/*/vault`) or `~/research` / `~/vault`
6. Fallback `/home/antigravity/research`

When the resolved root is inside a Git repository, `radar.py` stores its disposable SQLite cache outside the repo at `~/.cache/research-radar/radar.db` so `git status` stays clean.

## Checklist

1. **Sync sources**: Run `radar sync` (or `radar sync --source <id>` / `--type <type>`).
2. **Generate ranked digest**: Run `radar digest --since 24h --unread --md` (or `--since 7d` for weekly). Use `--save` to archive into `<root>/digests/YYYY-MM-DD.md`.
3. **Inspect primary sources before summarizing**:
   - Web article / blog / doc: `radar snapshot "<url>" --tags "<tags>"` (use `--jina` for JS-heavy pages).
   - YouTube talk / podcast: `radar yt "<url-or-id>" --tags "<tags>"`.
   - GitHub repo / commit / PR: inspect directly with `gh`.
4. **Search local archive**: Run `radar search "<query>"` or `rg` across `<root>/{snapshots,transcripts,digests,notes,research-log}/`.
5. **Mark processed items**: Run `radar mark <id> --read` or `--star`.

## Output Contract

When briefing the user, always return:
- **Top Signals** (3–7 ranked items, distinguishing primary sources from secondary commentary)
- **Why It Matters** (1–2 sentences tied to active engineering decisions or shifts)
- **Primary Links / Local Paths** (exact URLs and any saved snapshot/transcript file paths)
- **Empirical Research Candidates** (1–3 asks/claims worth testing via `/empirical-research`)

## Maintenance

- Edit `<root>/sources.yaml` to add/prune RSS/Atom feeds, `github_user`, `github_repo`, `youtube` (`channel_id`), or `web_watch` entries.
- Run `radar doctor --network` to verify health.
- Pair with `/schedule` if the user wants automated daily or weekly briefings.
