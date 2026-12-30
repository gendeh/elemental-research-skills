#!/usr/bin/env python3
"""
radar — Cross-OS, vault-aware research & info-tracking CLI.

Tracks RSS/Atom feeds, GitHub users & repos (via `gh` or Atom), YouTube channels,
and watched web pages into a disposable local SQLite + FTS5 index, while saving
durable LF-normalized Markdown snapshots, transcripts, and digests.
"""

from __future__ import annotations

import argparse
import concurrent.futures
import datetime as dt
import hashlib
import json
import os
import re
import shutil
import sqlite3
import subprocess
import sys
import tempfile
import urllib.parse
import warnings
from pathlib import Path
from typing import Any

warnings.filterwarnings("ignore", message="SOCKS support in urllib3.*")

import feedparser
import httpx
import trafilatura
import yaml
from bs4 import BeautifulSoup
from markdownify import markdownify as md_convert
from rich.console import Console
from rich.markup import escape as rich_escape
from rich.table import Table

USER_AGENT = "elemental-research-radar/1.0"
console = Console()


def _is_git_repo(path: Path) -> bool:
    for cur in (path, *path.parents):
        if (cur / ".git").exists():
            return True
    return False


def _candidate_paths_from_config() -> list[Path]:
    cfg = Path.home() / ".config" / "elemental-research" / "vault-paths.txt"
    if not cfg.exists():
        return []
    out: list[Path] = []
    for raw in cfg.read_text(encoding="utf-8", errors="replace").splitlines():
        line = raw.strip()
        if line and not line.startswith("#"):
            out.append(Path(line).expanduser())
    return out


def resolve_root() -> Path:
    """Resolve research workspace root in deterministic priority order."""
    env_res = os.environ.get("RESEARCH_DIR", "").strip()
    if env_res:
        return Path(env_res).expanduser().resolve()

    cwd = Path.cwd().resolve()
    if (cwd / "sources.yaml").is_file():
        return cwd

    candidates: list[Path] = []
    env_vault = os.environ.get("VAULT_DIR", "").strip()
    if env_vault:
        vp = Path(env_vault).expanduser()
        candidates.extend([vp / "research", vp])

    for p in _candidate_paths_from_config():
        candidates.extend([p / "research", p])

    # Auto-detect attached cloud repos (preferring */research over */vault)
    home = Path.home()
    for base in (Path("/home/antigravity"), home):
        if base.is_dir():
            for child in sorted(base.glob("*/research")):
                if child.is_dir():
                    candidates.append(child)
            for child in sorted(base.glob("*/vault")):
                if child.is_dir():
                    candidates.extend([child / "research", child])

    candidates.extend([home / "research", home / "vault" / "research", home / "vault"])

    for c in candidates:
        if (c / "sources.yaml").is_file():
            return c.resolve()

    for c in (home / "research", Path("/home/antigravity/research")):
        if c.is_dir():
            return c.resolve()

    return (home / "research").resolve()


def resolve_db_path(root: Path) -> Path:
    """Keep disposable SQLite cache outside Git working trees by default."""
    env_db = os.environ.get("RADAR_DB_PATH", "").strip()
    if env_db:
        return Path(env_db).expanduser().resolve()
    if _is_git_repo(root):
        key = hashlib.sha256(str(root).encode("utf-8")).hexdigest()[:10]
        return (Path.home() / ".cache" / "research-radar" / f"radar-{key}.db").resolve()
    return (root / "data" / "radar.db").resolve()


ROOT = resolve_root()
SOURCES_FILE = ROOT / "sources.yaml"
DB_PATH = resolve_db_path(ROOT)
SNAPSHOTS_DIR = ROOT / "snapshots"
TRANSCRIPTS_DIR = ROOT / "transcripts"
DIGESTS_DIR = ROOT / "digests"


def utc_now() -> dt.datetime:
    return dt.datetime.now(dt.timezone.utc)


def utc_iso(ts: dt.datetime | None = None) -> str:
    return (ts or utc_now()).strftime("%Y-%m-%dT%H:%M:%SZ")


def slugify(text: str, max_len: int = 64) -> str:
    slug = re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")
    return (slug[:max_len].strip("-")) or "untitled"


def parse_duration(spec: str) -> dt.timedelta:
    m = re.fullmatch(r"(\d+)\s*([hdwm])", spec.strip().lower())
    if not m:
        raise ValueError(f"Invalid duration '{spec}' (use e.g. 24h, 7d, 4w)")
    n, unit = int(m.group(1)), m.group(2)
    return {
        "h": dt.timedelta(hours=n),
        "d": dt.timedelta(days=n),
        "w": dt.timedelta(weeks=n),
        "m": dt.timedelta(minutes=n),
    }[unit]


def parse_entry_date(entry: Any) -> str:
    for attr in ("published_parsed", "updated_parsed", "created_parsed"):
        val = entry.get(attr)
        if val:
            try:
                return dt.datetime(*val[:6], tzinfo=dt.timezone.utc).strftime(
                    "%Y-%m-%dT%H:%M:%SZ"
                )
            except Exception:
                pass
    for attr in ("published", "updated"):
        raw = entry.get(attr)
        if raw:
            try:
                cleaned = raw.replace("Z", "+00:00")
                return (
                    dt.datetime.fromisoformat(cleaned)
                    .astimezone(dt.timezone.utc)
                    .strftime("%Y-%m-%dT%H:%M:%SZ")
                )
            except Exception:
                pass
    return utc_iso()


def get_db() -> sqlite3.Connection:
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL")
    conn.executescript(
        """
        CREATE TABLE IF NOT EXISTS items (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            uid TEXT UNIQUE NOT NULL,
            source_id TEXT NOT NULL,
            kind TEXT NOT NULL DEFAULT 'feed',
            tier INTEGER NOT NULL DEFAULT 2,
            title TEXT NOT NULL,
            url TEXT NOT NULL,
            author TEXT DEFAULT '',
            published_at TEXT NOT NULL,
            fetched_at TEXT NOT NULL,
            summary TEXT DEFAULT '',
            tags TEXT DEFAULT '',
            local_path TEXT DEFAULT '',
            is_read INTEGER NOT NULL DEFAULT 0,
            is_starred INTEGER NOT NULL DEFAULT 0
        );

        CREATE TABLE IF NOT EXISTS source_state (
            source_id TEXT PRIMARY KEY,
            etag TEXT DEFAULT '',
            last_modified TEXT DEFAULT '',
            content_hash TEXT DEFAULT '',
            last_ok TEXT DEFAULT '',
            last_error TEXT DEFAULT '',
            http_status INTEGER DEFAULT 0
        );

        CREATE VIRTUAL TABLE IF NOT EXISTS items_fts USING fts5(
            title, summary, tags, source_id, url,
            content='items', content_rowid='id'
        );

        CREATE TRIGGER IF NOT EXISTS items_ai AFTER INSERT ON items BEGIN
            INSERT INTO items_fts(rowid, title, summary, tags, source_id, url)
            VALUES (new.id, new.title, new.summary, new.tags, new.source_id, new.url);
        END;

        CREATE TRIGGER IF NOT EXISTS items_ad AFTER DELETE ON items BEGIN
            INSERT INTO items_fts(items_fts, rowid, title, summary, tags, source_id, url)
            VALUES ('delete', old.id, old.title, old.summary, old.tags, old.source_id, old.url);
        END;

        CREATE TRIGGER IF NOT EXISTS items_au AFTER UPDATE ON items BEGIN
            INSERT INTO items_fts(items_fts, rowid, title, summary, tags, source_id, url)
            VALUES ('delete', old.id, old.title, old.summary, old.tags, old.source_id, old.url);
            INSERT INTO items_fts(rowid, title, summary, tags, source_id, url)
            VALUES (new.id, new.title, new.summary, new.tags, new.source_id, new.url);
        END;
        """
    )
    return conn


def load_config() -> dict[str, Any]:
    if not SOURCES_FILE.exists():
        return {"keywords": {"boost": [], "mute": []}, "sources": []}
    data = yaml.safe_load(SOURCES_FILE.read_text(encoding="utf-8")) or {}
    data.setdefault("keywords", {"boost": [], "mute": []})
    data.setdefault("sources", [])
    return data


def upsert_item(conn: sqlite3.Connection, item: dict[str, Any]) -> bool:
    cur = conn.execute("SELECT id FROM items WHERE uid = ?", (item["uid"],))
    row = cur.fetchone()
    if row:
        if item.get("local_path"):
            conn.execute(
                "UPDATE items SET local_path = ?, summary = ?, title = ?, tags = ? WHERE id = ?",
                (
                    item["local_path"],
                    item.get("summary", ""),
                    item["title"],
                    item.get("tags", ""),
                    row["id"],
                ),
            )
        return False
    conn.execute(
        """
        INSERT INTO items
            (uid, source_id, kind, tier, title, url, author, published_at, fetched_at, summary, tags, local_path)
        VALUES
            (:uid, :source_id, :kind, :tier, :title, :url, :author, :published_at, :fetched_at, :summary, :tags, :local_path)
        """,
        {
            "uid": item["uid"],
            "source_id": item["source_id"],
            "kind": item.get("kind", "feed"),
            "tier": int(item.get("tier", 2)),
            "title": item["title"][:400],
            "url": item["url"],
            "author": (item.get("author") or "")[:120],
            "published_at": item["published_at"],
            "fetched_at": utc_iso(),
            "summary": (item.get("summary") or "")[:4000],
            "tags": item.get("tags", ""),
            "local_path": item.get("local_path", ""),
        },
    )
    return True


def strip_html(raw: str) -> str:
    if not raw:
        return ""
    if "<" not in raw:
        return re.sub(r"\s+", " ", raw).strip()
    soup = BeautifulSoup(raw, "html.parser")
    return re.sub(r"\s+", " ", soup.get_text(" ", strip=True)).strip()


def fetch_rss(
    src: dict[str, Any], state: dict[str, Any], timeout: float
) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    url = src["url"]
    if src["type"] == "youtube":
        url = f"https://www.youtube.com/feeds/videos.xml?channel_id={src['channel_id']}"
    headers = {"User-Agent": USER_AGENT}
    if state.get("etag"):
        headers["If-None-Match"] = state["etag"]
    if state.get("last_modified"):
        headers["If-Modified-Since"] = state["last_modified"]

    with httpx.Client(timeout=timeout, follow_redirects=True) as client:
        resp = client.get(url, headers=headers)

    new_state = {
        "etag": resp.headers.get("etag", state.get("etag", "")),
        "last_modified": resp.headers.get("last-modified", state.get("last_modified", "")),
        "content_hash": state.get("content_hash", ""),
        "http_status": resp.status_code,
        "last_ok": utc_iso(),
        "last_error": "",
    }
    if resp.status_code == 304:
        return [], new_state
    resp.raise_for_status()

    parsed = feedparser.parse(resp.text)
    tags = ",".join(src.get("tags", []))
    items: list[dict[str, Any]] = []
    limit = int(src.get("limit", 15))
    for entry in parsed.entries[:limit]:
        link = entry.get("link") or url
        uid = entry.get("id") or link
        title = strip_html(entry.get("title") or "(untitled)")
        summary = strip_html(entry.get("summary") or entry.get("description") or "")[:800]
        items.append(
            {
                "uid": f"{src['id']}::{uid}",
                "source_id": src["id"],
                "kind": "youtube" if src["type"] == "youtube" else "feed",
                "tier": src.get("tier", 2),
                "title": title,
                "url": link,
                "author": entry.get("author", ""),
                "published_at": parse_entry_date(entry),
                "summary": summary,
                "tags": tags,
                "local_path": "",
            }
        )
    return items, new_state


def run_gh_json(args: list[str], timeout: float) -> Any:
    proc = subprocess.run(
        ["gh", *args],
        capture_output=True,
        text=True,
        timeout=timeout,
    )
    if proc.returncode != 0:
        raise RuntimeError(proc.stderr.strip() or f"gh exited {proc.returncode}")
    return json.loads(proc.stdout)


def fetch_github_repo(
    src: dict[str, Any], state: dict[str, Any], timeout: float
) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    repo = src["repo"]
    tags = ",".join(src.get("tags", []))
    items: list[dict[str, Any]] = []
    use_gh = shutil.which("gh") is not None

    if use_gh:
        try:
            releases = run_gh_json(["api", f"repos/{repo}/releases?per_page=5"], timeout)
            for rel in releases:
                tag = rel.get("tag_name") or rel.get("name") or "release"
                items.append(
                    {
                        "uid": f"{src['id']}::rel::{rel.get('id', tag)}",
                        "source_id": src["id"],
                        "kind": "github",
                        "tier": src.get("tier", 2),
                        "title": f"[{repo}] Release {tag}: {rel.get('name') or tag}",
                        "url": rel.get("html_url") or f"https://github.com/{repo}/releases",
                        "author": (rel.get("author") or {}).get("login", ""),
                        "published_at": rel.get("published_at") or rel.get("created_at") or utc_iso(),
                        "summary": (rel.get("body") or "")[:800],
                        "tags": tags,
                        "local_path": "",
                    }
                )
            path_filter = src.get("path", "")
            q = "per_page=5" + (f"&path={urllib.parse.quote(path_filter)}" if path_filter else "")
            commits = run_gh_json(["api", f"repos/{repo}/commits?{q}"], timeout)
            for c in commits:
                sha = (c.get("sha") or "")[:7]
                commit = c.get("commit") or {}
                first_line = (commit.get("message") or "").splitlines()[0]
                date = (commit.get("author") or {}).get("date") or utc_iso()
                author = (c.get("author") or {}).get("login") or (commit.get("author") or {}).get("name", "")
                items.append(
                    {
                        "uid": f"{src['id']}::commit::{c.get('sha', sha)}",
                        "source_id": src["id"],
                        "kind": "github",
                        "tier": src.get("tier", 2),
                        "title": f"[{repo}] {sha}: {first_line}",
                        "url": c.get("html_url") or f"https://github.com/{repo}/commit/{sha}",
                        "author": author,
                        "published_at": date,
                        "summary": (commit.get("message") or "")[:800],
                        "tags": tags,
                        "local_path": "",
                    }
                )
            return items, {
                **state,
                "http_status": 200,
                "last_ok": utc_iso(),
                "last_error": "",
            }
        except Exception:
            pass

    fallback = {**src, "type": "rss", "url": f"https://github.com/{repo}/releases.atom"}
    return fetch_rss(fallback, state, timeout)


def fetch_github_user(
    src: dict[str, Any], state: dict[str, Any], timeout: float
) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    user = src["user"]
    tags = ",".join(src.get("tags", []))
    items: list[dict[str, Any]] = []

    atom_src = {**src, "type": "rss", "url": f"https://github.com/{user}.atom", "limit": 10}
    atom_items, new_state = fetch_rss(atom_src, state, timeout)
    for it in atom_items:
        it["kind"] = "github"
    items.extend(atom_items)

    if shutil.which("gh"):
        try:
            repos = run_gh_json(
                ["api", f"users/{user}/repos?sort=pushed&per_page=6"], timeout
            )
            for r in repos:
                pushed = r.get("pushed_at") or utc_iso()
                full = r.get("full_name", f"{user}/{r.get('name', '')}")
                items.append(
                    {
                        "uid": f"{src['id']}::repo::{full}::{pushed[:10]}",
                        "source_id": src["id"],
                        "kind": "github",
                        "tier": src.get("tier", 2),
                        "title": f"[{full}] Active repo ({r.get('stargazers_count', 0)}★) — {r.get('description') or 'no description'}",
                        "url": r.get("html_url") or f"https://github.com/{full}",
                        "author": user,
                        "published_at": pushed,
                        "summary": f"Stars: {r.get('stargazers_count', 0)} | Lang: {r.get('language') or 'n/a'} | {r.get('description') or ''}",
                        "tags": tags,
                        "local_path": "",
                    }
                )
        except Exception:
            pass

    return items, new_state


def fetch_web_watch(
    src: dict[str, Any], state: dict[str, Any], timeout: float
) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    url = src["url"]
    with httpx.Client(timeout=timeout, follow_redirects=True) as client:
        resp = client.get(url, headers={"User-Agent": USER_AGENT})
    resp.raise_for_status()
    extracted = trafilatura.extract(resp.text, url=url, output_format="txt") or strip_html(resp.text)
    normalized = re.sub(r"\s+", " ", extracted).strip()
    digest = hashlib.sha256(normalized.encode("utf-8")).hexdigest()[:16]
    prev_hash = state.get("content_hash", "")
    new_state = {
        "etag": resp.headers.get("etag", ""),
        "last_modified": resp.headers.get("last-modified", ""),
        "content_hash": digest,
        "http_status": resp.status_code,
        "last_ok": utc_iso(),
        "last_error": "",
    }
    if prev_hash and prev_hash == digest:
        return [], new_state

    label = "Initial capture" if not prev_hash else "Page updated"
    return (
        [
            {
                "uid": f"{src['id']}::hash::{digest}",
                "source_id": src["id"],
                "kind": "web_watch",
                "tier": src.get("tier", 2),
                "title": f"[{src['id']}] {label}: {src.get('name', url)}",
                "url": url,
                "author": src.get("name", ""),
                "published_at": utc_iso(),
                "summary": normalized[:600],
                "tags": ",".join(src.get("tags", [])),
                "local_path": "",
            }
        ],
        new_state,
    )


def fetch_source(
    src: dict[str, Any], state: dict[str, Any], timeout: float
) -> tuple[str, list[dict[str, Any]], dict[str, Any], str]:
    stype = src.get("type", "rss")
    try:
        if stype in ("rss", "youtube"):
            items, new_state = fetch_rss(src, state, timeout)
        elif stype == "github_repo":
            items, new_state = fetch_github_repo(src, state, timeout)
        elif stype == "github_user":
            items, new_state = fetch_github_user(src, state, timeout)
        elif stype == "web_watch":
            items, new_state = fetch_web_watch(src, state, timeout)
        else:
            raise ValueError(f"Unsupported source type: {stype}")
        return src["id"], items, new_state, ""
    except Exception as exc:
        err_state = {
            **state,
            "last_error": f"{type(exc).__name__}: {exc}"[:300],
        }
        return src["id"], [], err_state, err_state["last_error"]


def cmd_sync(args: argparse.Namespace) -> int:
    cfg = load_config()
    sources = [s for s in cfg["sources"] if s.get("enabled", True)]
    if args.source:
        sources = [s for s in sources if s["id"] == args.source]
    if args.type:
        sources = [s for s in sources if s.get("type") == args.type]
    if not sources:
        console.print(f"[yellow]No matching sources found in {SOURCES_FILE}.[/yellow]")
        return 1

    conn = get_db()
    states = {
        r["source_id"]: dict(r)
        for r in conn.execute("SELECT * FROM source_state").fetchall()
    }

    added_total = 0
    errors = 0
    with concurrent.futures.ThreadPoolExecutor(max_workers=8) as pool:
        futs = [
            pool.submit(fetch_source, s, states.get(s["id"], {}), args.timeout)
            for s in sources
        ]
        for fut in concurrent.futures.as_completed(futs):
            sid, items, new_state, err = fut.result()
            conn.execute(
                """
                INSERT INTO source_state (source_id, etag, last_modified, content_hash, last_ok, last_error, http_status)
                VALUES (:source_id, :etag, :last_modified, :content_hash, :last_ok, :last_error, :http_status)
                ON CONFLICT(source_id) DO UPDATE SET
                    etag=excluded.etag,
                    last_modified=excluded.last_modified,
                    content_hash=excluded.content_hash,
                    last_ok=CASE WHEN excluded.last_ok != '' THEN excluded.last_ok ELSE source_state.last_ok END,
                    last_error=excluded.last_error,
                    http_status=excluded.http_status
                """,
                {
                    "source_id": sid,
                    "etag": new_state.get("etag", ""),
                    "last_modified": new_state.get("last_modified", ""),
                    "content_hash": new_state.get("content_hash", ""),
                    "last_ok": new_state.get("last_ok", ""),
                    "last_error": new_state.get("last_error", ""),
                    "http_status": int(new_state.get("http_status", 0) or 0),
                },
            )
            added = 0
            for item in items:
                if upsert_item(conn, item):
                    added += 1
            added_total += added
            if err:
                errors += 1
                console.print(f"[red]ERR[/red] {sid}: {rich_escape(err)}")
            else:
                status = new_state.get("http_status", 200)
                console.print(f"[green]OK [/green] {sid} ({status}): +{added} new ({len(items)} seen)")

    conn.commit()
    console.print(
        f"\n[bold]Sync complete:[/bold] {len(sources)} sources, +{added_total} new items, {errors} errors."
    )
    return 0


def score_item(row: sqlite3.Row, boost: list[str], mute: list[str]) -> float:
    hay = f"{row['title']} {row['summary']} {row['tags']}".lower()
    if any(m.lower() in hay for m in mute if m):
        return -1e9
    tier_weight = {1: 30.0, 2: 15.0, 3: 5.0}.get(row["tier"], 10.0)
    kw_hits = sum(6.0 for b in boost if b and b.lower() in hay)
    try:
        pub = dt.datetime.fromisoformat(row["published_at"].replace("Z", "+00:00"))
        age_hours = max(0.0, (utc_now() - pub).total_seconds() / 3600.0)
    except Exception:
        age_hours = 72.0
    recency = max(0.0, 24.0 - min(age_hours, 168.0) * 0.14)
    star_bonus = 20.0 if row["is_starred"] else 0.0
    return tier_weight + kw_hits + recency + star_bonus


def cmd_digest(args: argparse.Namespace) -> int:
    cfg = load_config()
    boost = cfg.get("keywords", {}).get("boost", [])
    mute = cfg.get("keywords", {}).get("mute", [])
    cutoff = utc_iso(utc_now() - parse_duration(args.since))

    conn = get_db()
    clauses = ["published_at >= ?"]
    params: list[Any] = [cutoff]
    if args.unread:
        clauses.append("is_read = 0")
    if args.tier:
        clauses.append("tier <= ?")
        params.append(args.tier)
    if args.tag:
        clauses.append("tags LIKE ?")
        params.append(f"%{args.tag}%")

    rows = conn.execute(
        f"SELECT * FROM items WHERE {' AND '.join(clauses)} ORDER BY published_at DESC LIMIT 500",
        params,
    ).fetchall()

    ranked = []
    for r in rows:
        sc = score_item(r, boost, mute)
        if sc > -1e8:
            ranked.append((sc, r))
    ranked.sort(key=lambda x: (x[0], x[1]["published_at"]), reverse=True)
    if args.max_per_source > 0:
        counts: dict[str, int] = {}
        diversified = []
        for sc, r in ranked:
            sid = r["source_id"]
            if counts.get(sid, 0) < args.max_per_source:
                diversified.append((sc, r))
                counts[sid] = counts.get(sid, 0) + 1
        top = diversified[: args.limit]
    else:
        top = ranked[: args.limit]

    if args.json:
        payload = [
            {
                "id": r["id"],
                "score": round(sc, 1),
                "tier": r["tier"],
                "source": r["source_id"],
                "kind": r["kind"],
                "published_at": r["published_at"],
                "title": r["title"],
                "url": r["url"],
                "tags": r["tags"],
                "summary": r["summary"][:280],
            }
            for sc, r in top
        ]
        print(json.dumps(payload, indent=2))
        return 0

    today = utc_now().strftime("%Y-%m-%d")
    md_lines = [
        f"# Research Radar Digest — {today}",
        f"_Window: last `{args.since}` | Items shown: {len(top)} / {len(ranked)} matching_\n",
    ]
    for sc, r in top:
        star = "★ " if r["is_starred"] else ""
        date_short = r["published_at"][:10]
        md_lines.append(
            f"- **#{r['id']}** {star}[T{r['tier']} · `{r['source_id']}` · {date_short}] "
            f"[{r['title']}]({r['url']})"
        )
        if r["summary"]:
            snippet = r["summary"][:180].replace("\n", " ")
            md_lines.append(f"  > {snippet}")
    md_text = "\n".join(md_lines) + "\n"

    if args.save:
        DIGESTS_DIR.mkdir(parents=True, exist_ok=True)
        out = DIGESTS_DIR / f"{today}.md"
        out.write_text(md_text, encoding="utf-8", newline="\n")
        console.print(f"[green]Saved digest:[/green] {out}")

    if args.md:
        print(md_text)
        return 0

    table = Table(title=f"Research Radar Digest (last {args.since})", show_lines=False)
    table.add_column("ID", style="dim", width=5)
    table.add_column("T", width=2)
    table.add_column("Source", style="cyan", width=22)
    table.add_column("Date", width=10)
    table.add_column("Title & URL")
    for _, r in top:
        star = "★ " if r["is_starred"] else ""
        table.add_row(
            str(r["id"]),
            str(r["tier"]),
            r["source_id"],
            r["published_at"][:10],
            f"{star}{rich_escape(r['title'])}\n[dim]{rich_escape(r['url'])}[/dim]",
        )
    console.print(table)
    return 0


def cmd_snapshot(args: argparse.Namespace) -> int:
    url = args.url
    extractor = "trafilatura"
    title = ""
    author = ""
    published = ""
    body = ""

    with httpx.Client(timeout=20.0, follow_redirects=True) as client:
        if args.jina:
            resp = client.get(f"https://r.jina.ai/{url}", headers={"User-Agent": USER_AGENT})
            resp.raise_for_status()
            body = resp.text.strip()
            extractor = "jina"
        else:
            resp = client.get(url, headers={"User-Agent": USER_AGENT})
            resp.raise_for_status()
            html = resp.text
            meta = trafilatura.extract_metadata(html, default_url=url)
            if meta:
                title = meta.title or ""
                author = meta.author or ""
                published = meta.date or ""
            body = (
                trafilatura.extract(
                    html,
                    url=url,
                    output_format="markdown",
                    include_links=True,
                    include_tables=True,
                )
                or ""
            ).strip()

            if len(body) < 200:
                soup = BeautifulSoup(html, "html.parser")
                if not title and soup.title:
                    title = soup.title.get_text(strip=True)
                for tag in soup(["script", "style", "noscript"]):
                    tag.decompose()
                main = soup.find("main") or soup.find("article") or soup.body or soup
                body = md_convert(str(main), heading_style="ATX").strip()
                extractor = "bs4+markdownify"

            if len(body) < 120:
                jresp = client.get(f"https://r.jina.ai/{url}", headers={"User-Agent": USER_AGENT})
                if jresp.status_code == 200 and len(jresp.text.strip()) > len(body):
                    body = jresp.text.strip()
                    extractor = "jina-fallback"

    if not title:
        for line in body.splitlines():
            if line.startswith("# "):
                title = line[2:].strip()
                break
        if not title:
            title = urllib.parse.urlparse(url).netloc + urllib.parse.urlparse(url).path

    today = utc_now().strftime("%Y-%m-%d")
    slug = slugify(args.slug or title)
    SNAPSHOTS_DIR.mkdir(parents=True, exist_ok=True)
    out_path = SNAPSHOTS_DIR / f"{today}-{slug}.md"
    if out_path.exists() and not args.force:
        out_path = SNAPSHOTS_DIR / f"{today}-{slug}-{hashlib.sha256(url.encode()).hexdigest()[:6]}.md"

    tags = [t.strip() for t in (args.tags or "").split(",") if t.strip()]
    fm = {
        "url": url,
        "title": title,
        "author": author,
        "published": published,
        "fetched_at": utc_iso(),
        "extractor": extractor,
        "word_count": len(body.split()),
        "tags": tags,
    }
    content = f"---\n{yaml.safe_dump(fm, sort_keys=False).strip()}\n---\n\n{body}\n"
    out_path.write_text(content, encoding="utf-8", newline="\n")

    conn = get_db()
    upsert_item(
        conn,
        {
            "uid": f"snapshot::{url}",
            "source_id": "snapshots",
            "kind": "snapshot",
            "tier": 1,
            "title": title,
            "url": url,
            "author": author,
            "published_at": f"{published}T00:00:00Z" if re.fullmatch(r"\d{4}-\d{2}-\d{2}", published) else utc_iso(),
            "summary": body[:3500],
            "tags": ",".join(tags),
            "local_path": str(out_path),
        },
    )
    conn.commit()
    console.print(f"[green]Saved snapshot ({extractor}, {fm['word_count']} words):[/green] {out_path}")
    return 0


def extract_yt_id(url_or_id: str) -> str:
    if re.fullmatch(r"[A-Za-z0-9_-]{11}", url_or_id):
        return url_or_id
    parsed = urllib.parse.urlparse(url_or_id)
    if parsed.netloc in ("youtu.be", "www.youtu.be"):
        return parsed.path.lstrip("/").split("/")[0]
    qs = urllib.parse.parse_qs(parsed.query)
    if "v" in qs:
        return qs["v"][0]
    m = re.search(r"/(?:shorts|live|embed)/([A-Za-z0-9_-]{11})", parsed.path)
    if m:
        return m.group(1)
    raise ValueError(f"Could not extract YouTube video ID from: {url_or_id}")


def parse_vtt(vtt_text: str) -> str:
    lines: list[str] = []
    current_ts = ""
    last_text = ""
    for raw in vtt_text.splitlines():
        line = raw.strip()
        if not line or line.startswith(("WEBVTT", "Kind:", "Language:", "NOTE")):
            continue
        m = re.match(r"(\d{2}:\d{2}:\d{2})\.\d+\s+-->", line)
        if m:
            hms = m.group(1)
            h, mn, s = hms.split(":")
            current_ts = f"{int(h)*60+int(mn):02d}:{s}"
            continue
        if re.fullmatch(r"\d+", line):
            continue
        clean = re.sub(r"<[^>]+>", "", line).strip()
        if clean and clean != last_text:
            prefix = f"[{current_ts}] " if current_ts else ""
            lines.append(f"{prefix}{clean}")
            current_ts = ""
            last_text = clean
    return "\n".join(lines)


def cmd_yt(args: argparse.Namespace) -> int:
    vid = extract_yt_id(args.target)
    url = f"https://www.youtube.com/watch?v={vid}"
    title = f"YouTube {vid}"
    author = ""
    try:
        with httpx.Client(timeout=10.0) as client:
            r = client.get(
                "https://www.youtube.com/oembed",
                params={"url": url, "format": "json"},
                headers={"User-Agent": USER_AGENT},
            )
            if r.status_code == 200:
                meta = r.json()
                title = meta.get("title") or title
                author = meta.get("author_name") or ""
    except Exception:
        pass

    transcript_text = ""
    extractor = "youtube-transcript-api"
    try:
        from youtube_transcript_api import YouTubeTranscriptApi

        api = YouTubeTranscriptApi()
        fetched = api.fetch(vid, languages=[args.lang, "en"])
        chunks = []
        for seg in fetched:
            start = int(getattr(seg, "start", seg["start"] if isinstance(seg, dict) else 0))
            txt = (getattr(seg, "text", seg["text"] if isinstance(seg, dict) else "")).replace("\n", " ").strip()
            if txt:
                chunks.append(f"[{start // 60:02d}:{start % 60:02d}] {txt}")
        transcript_text = "\n".join(chunks)
    except Exception:
        extractor = "yt-dlp-vtt"
        ytdlp = shutil.which("yt-dlp") or str(Path(sys.executable).parent / "yt-dlp")
        with tempfile.TemporaryDirectory() as tmp:
            proc = subprocess.run(
                [
                    ytdlp,
                    "--write-subs",
                    "--write-auto-subs",
                    "--sub-lang",
                    args.lang,
                    "--sub-format",
                    "vtt",
                    "--skip-download",
                    "-o",
                    f"{tmp}/%(id)s.%(ext)s",
                    url,
                ],
                capture_output=True,
                text=True,
                timeout=45,
            )
            vtts = list(Path(tmp).glob("*.vtt"))
            if not vtts:
                console.print(f"[red]Failed to fetch transcript for {vid}:[/red] {proc.stderr[-300:]}")
                return 1
            transcript_text = parse_vtt(vtts[0].read_text(encoding="utf-8", errors="replace"))

    today = utc_now().strftime("%Y-%m-%d")
    slug = slugify(args.slug or title)
    TRANSCRIPTS_DIR.mkdir(parents=True, exist_ok=True)
    out_path = TRANSCRIPTS_DIR / f"{today}-{slug}.md"
    tags = [t.strip() for t in (args.tags or "youtube").split(",") if t.strip()]
    fm = {
        "url": url,
        "video_id": vid,
        "title": title,
        "author": author,
        "fetched_at": utc_iso(),
        "extractor": extractor,
        "word_count": len(transcript_text.split()),
        "tags": tags,
    }
    out_path.write_text(
        f"---\n{yaml.safe_dump(fm, sort_keys=False).strip()}\n---\n\n# {title}\n\n{transcript_text}\n",
        encoding="utf-8",
        newline="\n",
    )

    conn = get_db()
    upsert_item(
        conn,
        {
            "uid": f"transcript::{vid}",
            "source_id": "transcripts",
            "kind": "transcript",
            "tier": 1,
            "title": title,
            "url": url,
            "author": author,
            "published_at": utc_iso(),
            "summary": transcript_text[:3500],
            "tags": ",".join(tags),
            "local_path": str(out_path),
        },
    )
    conn.commit()
    console.print(f"[green]Saved transcript ({extractor}, {fm['word_count']} words):[/green] {out_path}")
    return 0


def cmd_search(args: argparse.Namespace) -> int:
    conn = get_db()
    sql = """
        SELECT i.id, i.kind, i.source_id, i.published_at, i.title, i.url, i.local_path,
               snippet(items_fts, 1, '[', ']', '…', 18) AS snip
        FROM items_fts
        JOIN items i ON i.id = items_fts.rowid
        WHERE items_fts MATCH ?
    """
    params: list[Any] = [args.query]
    if args.kind != "all":
        sql += " AND i.kind = ?"
        params.append(args.kind)
    sql += " ORDER BY bm25(items_fts) LIMIT ?"
    params.append(args.limit)

    rows = conn.execute(sql, params).fetchall()
    if not rows:
        console.print(f"[yellow]No matches for:[/yellow] {args.query}")
        return 0
    table = Table(title=f"Search results for '{args.query}'")
    table.add_column("ID", width=5, style="dim")
    table.add_column("Kind", width=10)
    table.add_column("Source", width=18, style="cyan")
    table.add_column("Title / Location")
    for r in rows:
        loc = r["local_path"] or r["url"]
        table.add_row(
            str(r["id"]),
            r["kind"],
            r["source_id"],
            f"{rich_escape(r['title'])}\n[dim]{rich_escape(loc)}[/dim]\n{rich_escape(r['snip'] or '')}",
        )
    console.print(table)
    return 0


def cmd_mark(args: argparse.Namespace) -> int:
    conn = get_db()
    updates = []
    if args.read:
        updates.append("is_read = 1")
    if args.unread:
        updates.append("is_read = 0")
    if args.star:
        updates.append("is_starred = 1")
    if args.unstar:
        updates.append("is_starred = 0")
    if not updates:
        console.print("[yellow]Specify --read, --unread, --star, or --unstar[/yellow]")
        return 1
    if args.target == "all":
        cur = conn.execute(f"UPDATE items SET {', '.join(updates)}")
    else:
        cur = conn.execute(
            f"UPDATE items SET {', '.join(updates)} WHERE id = ?", (int(args.target),)
        )
    conn.commit()
    console.print(f"[green]Updated {cur.rowcount} item(s).[/green]")
    return 0


def cmd_sources(_: argparse.Namespace) -> int:
    cfg = load_config()
    conn = get_db()
    states = {
        r["source_id"]: dict(r)
        for r in conn.execute("SELECT * FROM source_state").fetchall()
    }
    table = Table(title=f"Configured Sources ({SOURCES_FILE})")
    table.add_column("ID", style="cyan")
    table.add_column("Type", width=12)
    table.add_column("T", width=2)
    table.add_column("Target")
    table.add_column("Last OK", width=19)
    table.add_column("Error")
    for s in cfg["sources"]:
        st = states.get(s["id"], {})
        target = s.get("url") or s.get("repo") or s.get("user") or s.get("channel_id") or ""
        table.add_row(
            s["id"],
            s.get("type", ""),
            str(s.get("tier", 2)),
            rich_escape(target),
            st.get("last_ok", "-"),
            rich_escape(st.get("last_error", "")[:40]),
        )
    console.print(table)
    return 0


def cmd_doctor(args: argparse.Namespace) -> int:
    ok = True
    console.print(f"[bold]Research Dir:[/bold] {ROOT}")
    console.print(f"[bold]Sources File:[/bold] {SOURCES_FILE} ({'exists' if SOURCES_FILE.exists() else 'missing'})")
    console.print(f"[bold]SQLite Cache:[/bold] {DB_PATH}")
    console.print(f"[bold]Python:[/bold] {sys.executable}")
    for mod in ("httpx", "feedparser", "trafilatura", "bs4", "markdownify", "yaml", "rich", "youtube_transcript_api", "yt_dlp", "sqlite_utils"):
        try:
            __import__(mod)
        except Exception as exc:
            console.print(f"[red]MISSING module {mod}:[/red] {exc}")
            ok = False
    cfg = load_config()
    console.print(f"[bold]Sources configured:[/bold] {len(cfg['sources'])}")
    conn = get_db()
    count = conn.execute("SELECT COUNT(*) FROM items").fetchone()[0]
    console.print(f"[bold]SQLite items indexed:[/bold] {count}")
    gh_path = shutil.which("gh")
    console.print(f"[bold]gh CLI:[/bold] {gh_path or 'not found'}")
    if args.network:
        for test_url in ("https://poteto.fyi/feed.xml", "https://github.com/poteto.atom", "https://hnrss.org/frontpage"):
            try:
                r = httpx.head(test_url, timeout=6.0, follow_redirects=True)
                console.print(f"  [green]NET {r.status_code}[/green] {test_url}")
            except Exception as exc:
                console.print(f"  [red]NET ERR[/red] {test_url}: {exc}")
                ok = False
    return 0 if ok else 1


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="radar", description="High-signal research & info-tracking CLI")
    sub = p.add_subparsers(dest="cmd", required=True)

    s_sync = sub.add_parser("sync", help="Fetch latest items from sources.yaml")
    s_sync.add_argument("--source", help="Sync only a single source ID")
    s_sync.add_argument("--type", choices=["rss", "youtube", "github_repo", "github_user", "web_watch"])
    s_sync.add_argument("--timeout", type=float, default=12.0)
    s_sync.set_defaults(func=cmd_sync)

    s_dig = sub.add_parser("digest", help="Show ranked digest of recent items")
    s_dig.add_argument("--since", default="7d", help="Lookback window (e.g. 24h, 7d, 4w)")
    s_dig.add_argument("--tag", help="Filter by tag substring")
    s_dig.add_argument("--tier", type=int, choices=[1, 2, 3], help="Max tier to include")
    s_dig.add_argument("--unread", action="store_true")
    s_dig.add_argument("--limit", type=int, default=25)
    s_dig.add_argument("--max-per-source", type=int, default=3, help="Max items per source (0 = unlimited)")
    s_dig.add_argument("--md", action="store_true", help="Output Markdown")
    s_dig.add_argument("--json", action="store_true", help="Output JSON")
    s_dig.add_argument("--save", action="store_true", help="Save Markdown digest to digests/YYYY-MM-DD.md")
    s_dig.set_defaults(func=cmd_digest)

    s_snap = sub.add_parser("snapshot", help="Save clean Markdown snapshot of any URL")
    s_snap.add_argument("url")
    s_snap.add_argument("--slug")
    s_snap.add_argument("--tags", default="")
    s_snap.add_argument("--jina", action="store_true", help="Force r.jina.ai Markdown reader")
    s_snap.add_argument("--force", action="store_true")
    s_snap.set_defaults(func=cmd_snapshot)

    s_yt = sub.add_parser("yt", help="Fetch clean timestamped YouTube transcript")
    s_yt.add_argument("target", help="YouTube URL or 11-char video ID")
    s_yt.add_argument("--lang", default="en")
    s_yt.add_argument("--slug")
    s_yt.add_argument("--tags", default="youtube")
    s_yt.set_defaults(func=cmd_yt)

    s_srch = sub.add_parser("search", help="Full-text search across feeds, snapshots, and transcripts")
    s_srch.add_argument("query")
    s_srch.add_argument("--limit", type=int, default=20)
    s_srch.add_argument("--kind", default="all", choices=["all", "feed", "github", "youtube", "web_watch", "snapshot", "transcript"])
    s_srch.set_defaults(func=cmd_search)

    s_mark = sub.add_parser("mark", help="Mark items read/unread/starred")
    s_mark.add_argument("target", help="Item ID or 'all'")
    s_mark.add_argument("--read", action="store_true")
    s_mark.add_argument("--unread", action="store_true")
    s_mark.add_argument("--star", action="store_true")
    s_mark.add_argument("--unstar", action="store_true")
    s_mark.set_defaults(func=cmd_mark)

    s_src = sub.add_parser("sources", help="List configured sources and sync status")
    s_src.set_defaults(func=cmd_sources)

    s_doc = sub.add_parser("doctor", help="Verify installation, DB, and optionally network")
    s_doc.add_argument("--network", action="store_true")
    s_doc.set_defaults(func=cmd_doctor)

    return p


def main() -> int:
    parser = build_parser()
    args = parser.parse_args()
    return args.func(args)


if __name__ == "__main__":
    raise SystemExit(main())
