#!/usr/bin/env python3
"""Deterministic CI gate for elemental-research-skills."""

import argparse
import ast
import json
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import List

ELEMENTAL_SKILLS = ("design-principles", "project-goals", "empirical-research")
PARITY_RELPATHS = (
    "scripts/elemental.py",
    "defaults/PRINCIPLES.md",
    "defaults/GOALS.md",
)
MANIFEST_PATHS = (
    "plugin.json",
    ".antigravity-plugin/plugin.json",
    ".claude-plugin/plugin.json",
    ".claude-plugin/marketplace.json",
    ".agents/skills.json",
)
MAX_ELEMENTAL_SKILL_LINES = 160
FORBIDDEN_DEFAULT_RE = re.compile(
    r"(/home/|/Users/|C:\\Users\\|env-setup\.sh|radar\.db|sources\.yaml|"
    r"-----BEGIN [A-Z0-9 ]*PRIVATE KEY-----|\b(?:AKIA|ASIA)[0-9A-Z]{16}\b|"
    r"\b(?:gh[pousr]_[A-Za-z0-9_]{20,}|github_pat_[A-Za-z0-9_]{20,})\b|"
    r"\bsk-(?:proj-|ant-)?[A-Za-z0-9_-]{20,}\b)",
    re.IGNORECASE,
)


def check_py36_compat(path: Path) -> List[str]:
    errors: List[str] = []
    src = path.read_text(encoding="utf-8")
    try:
        if sys.version_info >= (3, 8):
            tree = ast.parse(src, filename=str(path), feature_version=(3, 6))
        else:
            tree = ast.parse(src, filename=str(path))
    except SyntaxError as exc:
        return [f"{path}:{exc.lineno}: Python 3.6 SyntaxError: {exc.msg}"]

    named_expr = getattr(ast, "NamedExpr", None)
    for node in ast.walk(tree):
        if named_expr is not None and isinstance(node, named_expr):
            errors.append(f"{path}:{node.lineno}: walrus operator requires Python 3.8+")
        if isinstance(node, ast.ImportFrom) and node.module == "__future__":
            for alias in node.names:
                if alias.name == "annotations":
                    errors.append(f"{path}:{node.lineno}: 'from __future__ import annotations' requires Python 3.7+")
        if isinstance(node, (ast.FunctionDef, ast.AnnAssign)):
            ann_nodes = []
            if isinstance(node, ast.FunctionDef):
                if node.returns is not None:
                    ann_nodes.append(node.returns)
                for arg in node.args.args + node.args.kwonlyargs:
                    if arg.annotation is not None:
                        ann_nodes.append(arg.annotation)
            elif node.annotation is not None:
                ann_nodes.append(node.annotation)
            for ann in ann_nodes:
                for sub in ast.walk(ann):
                    if isinstance(sub, ast.BinOp) and isinstance(sub.op, ast.BitOr):
                        errors.append(f"{path}:{sub.lineno}: PEP 604 '|' union in annotation requires Python 3.10+")
                    if (
                        isinstance(sub, ast.Subscript)
                        and isinstance(sub.value, ast.Name)
                        and sub.value.id in ("list", "tuple", "set", "dict")
                    ):
                        errors.append(
                            f"{path}:{sub.lineno}: PEP 585 '{sub.value.id}[...]' annotation requires Python 3.9+"
                        )
        if isinstance(node, ast.Attribute) and node.attr == "fromisoformat":
            errors.append(f"{path}:{node.lineno}: fromisoformat() requires Python 3.7+")
        if (
            isinstance(node, ast.Call)
            and isinstance(node.func, ast.Attribute)
            and node.func.attr == "add_subparsers"
            and any(kw.arg == "required" for kw in node.keywords)
        ):
            errors.append(f"{path}:{node.lineno}: add_subparsers(required=...) requires Python 3.7+")
    return errors


def check_repo(root: Path) -> List[str]:
    errors: List[str] = []

    for rel in PARITY_RELPATHS:
        paths = [root / "skills" / s / rel for s in ELEMENTAL_SKILLS]
        missing = [p for p in paths if not p.is_file()]
        if missing:
            errors.extend(f"missing required skill file: {p.relative_to(root)}" for p in missing)
            continue
        baseline = paths[0].read_bytes()
        for other in paths[1:]:
            if other.read_bytes() != baseline:
                errors.append(
                    f"parity drift: {other.relative_to(root)} differs from {paths[0].relative_to(root)}"
                )

    for s in ELEMENTAL_SKILLS:
        script = root / "skills" / s / "scripts" / "elemental.py"
        if script.is_file():
            errors.extend(check_py36_compat(script))
        for fname in ("PRINCIPLES.md", "GOALS.md"):
            df = root / "skills" / s / "defaults" / fname
            if df.is_file():
                text = df.read_text(encoding="utf-8")
                m = FORBIDDEN_DEFAULT_RE.search(text)
                if m:
                    errors.append(
                        f"{df.relative_to(root)}: forbidden machine-specific/secret pattern '{m.group(0)}'"
                    )

    radar_py = root / "skills" / "research-radar" / "scripts" / "radar.py"
    if radar_py.is_file():
        try:
            ast.parse(radar_py.read_text(encoding="utf-8"), filename=str(radar_py))
        except SyntaxError as exc:
            errors.append(f"{radar_py.relative_to(root)}:{exc.lineno}: SyntaxError: {exc.msg}")

    parsed = {}
    for mrel in MANIFEST_PATHS:
        mp = root / mrel
        if not mp.is_file():
            errors.append(f"missing manifest: {mrel}")
            continue
        try:
            parsed[mrel] = json.loads(mp.read_text(encoding="utf-8"))
        except ValueError as exc:
            errors.append(f"{mrel}: invalid JSON: {exc}")

    if "plugin.json" in parsed and ".antigravity-plugin/plugin.json" in parsed:
        v1 = parsed["plugin.json"].get("version")
        v2 = parsed[".antigravity-plugin/plugin.json"].get("version")
        if not v1 or v1 != v2:
            errors.append(f"version mismatch: plugin.json={v1!r} vs .antigravity-plugin/plugin.json={v2!r}")
    if ".claude-plugin/plugin.json" in parsed and "version" in parsed[".claude-plugin/plugin.json"]:
        errors.append(".claude-plugin/plugin.json must omit 'version' so Claude auto-updates on every main commit")
    if ".agents/skills.json" in parsed:
        entries = parsed[".agents/skills.json"].get("entries", [])
        if not any(isinstance(e, dict) and e.get("path") == "skills" for e in entries):
            errors.append(".agents/skills.json must include entry with path='skills'")

    total_lines = 0
    for s in ELEMENTAL_SKILLS:
        sp = root / "skills" / s / "SKILL.md"
        if not sp.is_file():
            errors.append(f"missing SKILL.md: skills/{s}/SKILL.md")
        else:
            total_lines += len(sp.read_text(encoding="utf-8").splitlines())
    if total_lines > MAX_ELEMENTAL_SKILL_LINES:
        errors.append(
            f"G3 context budget exceeded: {total_lines} lines > {MAX_ELEMENTAL_SKILL_LINES} across elemental SKILL.md files"
        )

    for p in sorted(root.rglob("*")):
        if ".git" in p.parts or not p.is_file():
            continue
        if p.suffix.lower() in (".md", ".py", ".json", ".yml", ".yaml", ".txt"):
            if b"\r\n" in p.read_bytes():
                errors.append(f"{p.relative_to(root)}: CRLF line endings detected (use LF)")

    for s in ELEMENTAL_SKILLS:
        sdir = root / "skills" / s
        script = sdir / "scripts" / "elemental.py"
        if not script.is_file():
            continue
        for cmd in ([sys.executable, "-B", str(script), "self-test"], [sys.executable, "-B", str(script), "check", "all", str(sdir / "defaults")]):
            proc = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, universal_newlines=True)
            if proc.returncode != 0:
                detail = (proc.stderr or proc.stdout).strip().splitlines()
                errors.append(f"skills/{s}: {' '.join(cmd[2:])} failed: {detail[0] if detail else proc.returncode}")

    return errors


def run_self_test(repo_root: Path) -> int:
    failures: List[str] = []

    def copy_repo(dest: Path) -> Path:
        target = dest / "repo"
        shutil.copytree(repo_root, target, ignore=shutil.ignore_patterns(".git", "__pycache__"))
        return target

    with tempfile.TemporaryDirectory() as tmp:
        base = Path(tmp)
        clean = copy_repo(base / "t0")
        errs = check_repo(clean)
        if errs:
            failures.append(f"clean repo failed unexpectedly: {errs}")

        cases = [
            ("py37-future-annotations", lambda r: [
                (r / "skills" / s / "scripts" / "elemental.py").write_text(
                    "from __future__ import annotations\n" + (r / "skills" / s / "scripts" / "elemental.py").read_text(encoding="utf-8"),
                    encoding="utf-8",
                )
                for s in ELEMENTAL_SKILLS
            ], "annotations"),
            ("parity-drift", lambda r: (r / "skills" / "project-goals" / "defaults" / "PRINCIPLES.md").write_text(
                (r / "skills" / "project-goals" / "defaults" / "PRINCIPLES.md").read_text(encoding="utf-8") + "\n",
                encoding="utf-8",
            ), "parity drift"),
            ("hardcoded-home-path", lambda r: [
                (r / "skills" / s / "defaults" / "GOALS.md").write_text(
                    (r / "skills" / s / "defaults" / "GOALS.md").read_text(encoding="utf-8").replace("defaults", "/home/antigravity/research"),
                    encoding="utf-8",
                )
                for s in ELEMENTAL_SKILLS
            ], "/home/"),
            ("claude-plugin-version", lambda r: (r / ".claude-plugin" / "plugin.json").write_text(
                json.dumps({"name": "elemental-research-skills", "version": "9.9.9"}),
                encoding="utf-8",
            ), "omit 'version'"),
            ("skill-line-budget", lambda r: (r / "skills" / "empirical-research" / "SKILL.md").write_text(
                (r / "skills" / "empirical-research" / "SKILL.md").read_text(encoding="utf-8") + ("\nextra" * 60),
                encoding="utf-8",
            ), "context budget"),
            ("crlf-endings", lambda r: (r / "README.md").write_bytes(
                (r / "README.md").read_bytes().replace(b"\n", b"\r\n")
            ), "CRLF"),
        ]
        for idx, (name, mutator, needle) in enumerate(cases, 1):
            sandbox = copy_repo(base / f"t{idx}")
            mutator(sandbox)
            errs = check_repo(sandbox)
            if not any(needle in e for e in errs):
                failures.append(f"missed seeded defect '{name}' (expected '{needle}', got {errs})")

    if failures:
        for f in failures:
            print(f"FAIL: {f}", file=sys.stderr)
        return 1
    print("ci_check self-test: PASS (7/7 checks, all seeded defects caught, 0 false positives)")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description="CI invariant checker for elemental-research-skills")
    parser.add_argument("--root", type=Path, default=Path(__file__).resolve().parents[2])
    parser.add_argument("--self-test", action="store_true")
    args = parser.parse_args()
    if args.self_test:
        return run_self_test(args.root)
    errs = check_repo(args.root)
    if errs:
        for e in errs:
            print(f"ERR: {e}", file=sys.stderr)
        return 1
    print("ci_check: OK (0 errors)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
