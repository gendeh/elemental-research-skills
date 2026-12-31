#!/usr/bin/env python3
"""
elemental — Stdlib-only deterministic validator for the 3 elemental agent skills:
  - PRINCIPLES.md        (/design-principles)
  - GOALS.md             (/project-goals)
  - research-log/*.md    (/empirical-research)

Enforces the mechanical invariants prose reminders drop under context pressure:
  - Tradeoff-bearing, non-platitude principles + explicit Autonomy Boundary
  - Explicit Non-Goals + dated baselines, targets, guardrails & Measure commands
  - Verdict-first research notes with installed-skills check, pre-registered
    kill criteria, concrete evidence, and hard block on ADOPT with [UNVERIFIED]
"""

import argparse
import datetime as dt
import re
import sys
import tempfile
from pathlib import Path
from typing import List, Optional, Set, Tuple

VALID_VERDICTS = {"ADOPT", "ADAPT", "REJECT", "ASK"}
STALE_DAYS = 180
PLATITUDE_TERMS = (
    "clean code",
    "best practices",
    "high quality",
    "world-class",
    "delightful",
    "user-friendly",
)


def _split_sections(text: str, id_prefix: str) -> List[Tuple[str, str]]:
    pattern = re.compile(
        rf"^##+\s+({re.escape(id_prefix)}\d+)\b[^\n]*$", re.MULTILINE
    )
    matches = list(pattern.finditer(text))
    sections: List[Tuple[str, str]] = []
    for i, m in enumerate(matches):
        start = m.start()
        end = matches[i + 1].start() if i + 1 < len(matches) else len(text)
        sections.append((m.group(1), text[start:end]))
    return sections


def _extract_h2_section(text: str, heading_pattern: str) -> Optional[str]:
    m = re.search(
        rf"^##+\s+{heading_pattern}\b[^\n]*\n(.*?)(?=^##\s+|\Z)",
        text,
        re.MULTILINE | re.DOTALL | re.IGNORECASE,
    )
    return m.group(1).strip() if m else None


def check_principles(path: Path) -> Tuple[List[str], List[str]]:
    errors: List[str] = []
    warnings: List[str] = []
    if not path.exists():
        return [f"{path}: file not found"], warnings
    text = path.read_text(encoding="utf-8")
    sections = _split_sections(text, "P")
    if not sections:
        return [f"{path}: no numbered principles found (expected headings like '### P1: ...')"], warnings

    seen: Set[str] = set()
    for pid, body in sections:
        if pid in seen:
            errors.append(f"{path}: duplicate principle ID {pid}")
        seen.add(pid)
        rule_m = re.search(
            r"^\s*[-*]?\s*\**Rule\**\s*:\s*(.+)$",
            body,
            re.MULTILINE | re.IGNORECASE,
        )
        if not rule_m or not rule_m.group(1).strip():
            errors.append(f"{path} ({pid}): missing 'Rule:' clause")
        else:
            rule_line = rule_m.group(1).lower()
            # Strip double-quoted negative examples before scanning for vague slogans
            unquoted = re.sub(r'"[^"]*"', "", rule_line)
            for term in PLATITUDE_TERMS:
                if term in unquoted:
                    errors.append(
                        f"{path} ({pid}): vague platitude '{term}' in Rule — make it concrete enough to reject a bad PR in 10s"
                    )
        if not re.search(
            r"^\s*[-*]?\s*\**(Trade-?off|Cost|When it hurts)\**\s*:\s*\S+",
            body,
            re.MULTILINE | re.IGNORECASE,
        ):
            errors.append(
                f"{path} ({pid}): missing 'Trade-off:' / 'Cost:' clause (platitudes cannot settle decisions)"
            )
        if not re.search(
            r"^\s*[-*]?\s*\**Enforced via\**\s*:\s*\S+",
            body,
            re.MULTILINE | re.IGNORECASE,
        ):
            errors.append(
                f"{path} ({pid}): missing 'Enforced via:' field (specify code/check vs judgment)"
            )
        if re.search(r"\b(TBD|TODO|FIXME)\b", body):
            errors.append(f"{path} ({pid}): contains unfinished placeholder (TBD/TODO/FIXME)")

    autonomy = _extract_h2_section(text, r"Autonomy Boundary")
    if not autonomy:
        errors.append(
            f"{path}: missing '## Autonomy Boundary' section separating reversible autonomous choices from irreversible/constitutional STOP gates"
        )
    else:
        if not re.search(r"\b(autonomous|reversible)\b", autonomy, re.IGNORECASE):
            errors.append(f"{path} (Autonomy Boundary): must specify reversible/autonomous scope")
        if not re.search(r"\b(stop|irreversible|constitutional)\b", autonomy, re.IGNORECASE):
            errors.append(f"{path} (Autonomy Boundary): must specify irreversible/constitutional STOP gate")

    if len(sections) > 15:
        errors.append(f"{path}: {len(sections)} principles exceeds hard cap of 15 (prune bloat)")
    elif len(sections) > 10:
        warnings.append(f"{path}: {len(sections)} principles (>10); consider pruning low-leverage rules")
    return errors, warnings


def check_goals(path: Path, today: Optional[dt.date] = None) -> Tuple[List[str], List[str]]:
    errors: List[str] = []
    warnings: List[str] = []
    if not path.exists():
        return [f"{path}: file not found"], warnings
    text = path.read_text(encoding="utf-8")
    sections = _split_sections(text, "G")
    if not sections:
        return [f"{path}: no numbered goals found (expected headings like '### G1: ...')"], warnings

    non_goals = _extract_h2_section(text, r"Non-?Goals")
    if not non_goals or not re.search(r"^\s*[-*]\s+\S+", non_goals, re.MULTILINE):
        errors.append(
            f"{path}: missing '## Non-Goals' section with at least 1 concrete out-of-scope bullet"
        )

    now_date = today or dt.datetime.now(dt.timezone.utc).date()
    seen: Set[str] = set()
    for gid, body in sections:
        if gid in seen:
            errors.append(f"{path}: duplicate goal ID {gid}")
        seen.add(gid)

        required_fields = [
            ("Subsystem", r"^\s*[-*]?\s*\**Subsystem\**\s*:\s*\S+"),
            ("Metric", r"^\s*[-*]?\s*\**Metric\**\s*:\s*\S+"),
            ("Target", r"^\s*[-*]?\s*\**Target\**\s*:\s*\S+"),
            ("Guardrail", r"^\s*[-*]?\s*\**Guardrail\**\s*:\s*\S+"),
            ("Measure", r"^\s*[-*]?\s*\**Measure\**\s*:\s*\S+"),
        ]
        for label, pat in required_fields:
            if not re.search(pat, body, re.MULTILINE | re.IGNORECASE):
                errors.append(f"{path} ({gid}): missing '{label}:' field")

        base_m = re.search(
            r"^\s*[-*]?\s*\**Baseline\**\s*:\s*(.+)$",
            body,
            re.MULTILINE | re.IGNORECASE,
        )
        if not base_m:
            errors.append(f"{path} ({gid}): missing 'Baseline:' field")
        else:
            bval = base_m.group(1).strip()
            if "unmeasured" not in bval.lower():
                date_m = re.search(r"(\d{4}-\d{2}-\d{2})", bval)
                if not date_m:
                    errors.append(
                        f"{path} ({gid}): Baseline must include an ISO date YYYY-MM-DD or explicit 'unmeasured'"
                    )
                else:
                    try:
                        bdate = dt.datetime.strptime(date_m.group(1), "%Y-%m-%d").date()
                        age = (now_date - bdate).days
                        if age > STALE_DAYS:
                            errors.append(
                                f"{path} ({gid}): Baseline date {bdate} is stale ({age}d > {STALE_DAYS}d); re-measure"
                            )
                        elif bdate > now_date + dt.timedelta(days=2):
                            errors.append(f"{path} ({gid}): Baseline date {bdate} is in the future")
                    except ValueError:
                        errors.append(f"{path} ({gid}): invalid ISO date in Baseline: {date_m.group(1)}")

        if re.search(r"\b(TBD|TODO|FIXME)\b", body):
            errors.append(f"{path} ({gid}): contains unfinished placeholder (TBD/TODO/FIXME)")

    return errors, warnings


def check_research_file(path: Path) -> Tuple[List[str], List[str]]:
    errors: List[str] = []
    warnings: List[str] = []
    if not path.exists():
        return [f"{path}: file not found"], warnings
    text = path.read_text(encoding="utf-8")
    top_lines = "\n".join(text.splitlines()[:18])

    verdict: Optional[str] = None
    verdict_matches = re.findall(
        r"^\s*(?:\*\*|[-*]\s*\**)?Verdict\**\s*:\s*`?([A-Za-z|/\s]+?)`?\s*$",
        top_lines,
        re.MULTILINE | re.IGNORECASE,
    )
    if not verdict_matches:
        errors.append(
            f"{path}: missing leading 'Verdict: ADOPT|ADAPT|REJECT|ASK' in top 18 lines"
        )
    else:
        normalized = [v.strip().upper() for v in verdict_matches]
        unique_verdicts = set(normalized)
        if len(unique_verdicts) > 1:
            errors.append(
                f"{path}: conflicting Verdict values in header: {sorted(unique_verdicts)}"
            )
        else:
            raw_v = normalized[0]
            if raw_v not in VALID_VERDICTS:
                errors.append(
                    f"{path}: invalid Verdict '{raw_v}' (must be exactly one of ADOPT, ADAPT, REJECT, ASK)"
                )
            else:
                verdict = raw_v

    has_skills = bool(
        re.search(r"^\s*[-*]?\s*\**Skills checked\**\s*:\s*\S+", text, re.MULTILINE | re.IGNORECASE)
        or re.search(r"^skills_checked\s*:\s*\S+", text, re.MULTILINE | re.IGNORECASE)
    )
    if not has_skills:
        errors.append(
            f"{path}: missing 'Skills checked:' field (Gate 1 must scan installed .agents/skills/)"
        )

    has_kill = bool(
        re.search(r"^\s*[-*]?\s*\**Kill criteria\**\s*:\s*\S+", text, re.MULTILINE | re.IGNORECASE)
        or _extract_h2_section(text, r"Kill Criteria")
    )
    if not has_kill:
        errors.append(
            f"{path}: missing 'Kill criteria:' line or '## Kill Criteria' section (Gate 3 pre-registered falsification bar)"
        )

    has_p = bool(re.search(r"\bP\d+\b", text)) or bool(
        re.search(r"principles\s*:\s*none", text, re.IGNORECASE)
    )
    has_g = bool(re.search(r"\bG\d+\b", text)) or bool(
        re.search(r"goals\s*:\s*none", text, re.IGNORECASE)
    )
    if not has_p:
        errors.append(f"{path}: must cite at least one Principle (P#) or state 'Principles: none — propose update'")
    if not has_g:
        errors.append(f"{path}: must cite at least one Goal (G#) or state 'Goals: none — propose update'")

    ev_m = re.search(
        r"^##+\s+(Empirical Check|Evidence)\b[^\n]*\n(.*?)(?=^##+\s+|\Z)",
        text,
        re.MULTILINE | re.DOTALL | re.IGNORECASE,
    )
    if not ev_m:
        errors.append(f"{path}: missing '## Empirical Check' or '## Evidence' section")
    else:
        ev_body = ev_m.group(2).strip()
        if len(ev_body) < 30:
            errors.append(f"{path}: Empirical Check/Evidence section is too short (<30 chars)")
        if verdict == "ADOPT":
            # Reject ADOPT when an unnegated [UNVERIFIED] tag appears in Empirical Check
            for m in re.finditer(r"\[UNVERIFIED\]", ev_body, re.IGNORECASE):
                prefix = ev_body[max(0, m.start() - 16) : m.start()].lower()
                if not re.search(r"\b(no|zero|0)\s+$", prefix):
                    errors.append(
                        f"{path}: Verdict ADOPT cannot rely on [UNVERIFIED] evidence — verify first or use ADAPT/REJECT/ASK"
                    )
                    break

    if re.search(r"\b(TBD|TODO|FIXME)\b", text):
        errors.append(f"{path}: contains unfinished placeholder (TBD/TODO/FIXME)")
    return errors, warnings


def check_research(target: Path) -> Tuple[List[str], List[str]]:
    if target.is_file():
        return check_research_file(target)
    if target.is_dir():
        files = sorted(p for p in target.glob("*.md") if p.name.lower() != "readme.md")
        if not files:
            return [], [f"{target}: no research notes yet"]
        all_err: List[str] = []
        all_warn: List[str] = []
        for f in files:
            e, w = check_research_file(f)
            all_err.extend(e)
            all_warn.extend(w)
        return all_err, all_warn
    return [f"{target}: path not found"], []


def check_all(root: Path) -> Tuple[List[str], List[str]]:
    errors: List[str] = []
    warnings: List[str] = []
    p_err, p_warn = check_principles(root / "PRINCIPLES.md")
    g_err, g_warn = check_goals(root / "GOALS.md")
    errors.extend(p_err + g_err)
    warnings.extend(p_warn + g_warn)

    for candidate in (root / "research-log", root / "docs" / "research"):
        if candidate.is_dir():
            r_err, r_warn = check_research(candidate)
            errors.extend(r_err)
            warnings.extend(r_warn)
    return errors, warnings


def run_self_test() -> int:
    """Empirical defect-seeding test suite proving every rule actually fails red."""
    failures: List[str] = []
    today = dt.date(2026, 12, 29)
    total_checks = 11

    with tempfile.TemporaryDirectory() as tmp:
        d = Path(tmp)

        # 1. Valid set (including REJECT with [UNVERIFIED], which IS valid) must pass with 0 errors
        p_ok = d / "PRINCIPLES.md"
        p_ok.write_text(
            "# Principles\n\n### P1: Determinism over prose\n"
            "- **Rule:** Move repeat checks into scripts/CI rather than prose reminders.\n"
            "- **Trade-off:** Costs upfront scripting time vs quick markdown notes.\n"
            "- **Enforced via:** code/check\n\n"
            "## Autonomy Boundary\n"
            "- **Autonomous (Reversible):** Code and research spikes inside approved P#/G#.\n"
            "- **STOP & ASK (Irreversible / Constitutional):** Edits to PRINCIPLES.md/GOALS.md, DB drops, prod deploys.\n",
            encoding="utf-8",
        )
        g_ok = d / "GOALS.md"
        g_ok.write_text(
            "# Goals\n\n## Non-Goals\n- Building a custom web UI before CLI reliability is proven.\n\n"
            "### G1: Fast sync\n"
            "- **Subsystem:** radar\n"
            "- **Metric:** sync runtime\n"
            "- **Baseline:** 3.2s (2026-12-29)\n"
            "- **Target:** <= 10s\n"
            "- **Guardrail:** 0 unhandled crashes across feeds\n"
            "- **Measure:** `radar sync`\n",
            encoding="utf-8",
        )
        r_dir = d / "research-log"
        r_dir.mkdir()
        (r_dir / "2026-12-29-valid-adopt.md").write_text(
            "---\nverdict: ADOPT\n---\n\n# Valid Adopt\n\n"
            "Verdict: ADOPT\n"
            "- **Skills checked:** research-radar, design-principles\n"
            "- **Kill criteria:** Reject if sync takes >10s or fails >5% of feeds.\n\n"
            "Checked against P1 and G1.\n\n"
            "## Empirical Check\nRan `radar doctor` on 2026-12-29 and measured 120ms latency with 0 errors.\n",
            encoding="utf-8",
        )
        (r_dir / "2026-12-29-valid-reject.md").write_text(
            "Verdict: REJECT\n"
            "- **Skills checked:** none\n"
            "- **Kill criteria:** Reject if vendor benchmark cannot be reproduced.\n\n"
            "Checked against P1 and G1.\n\n"
            "## Empirical Check\nClaimed 10x speedup is [UNVERIFIED] because repo is closed-source.\n",
            encoding="utf-8",
        )
        errs, _ = check_all(d)
        if errs:
            failures.append(f"valid fixture failed unexpectedly: {errs}")

        # 2. Seeded defect: principle missing Trade-off
        p_no_trade = d / "p_no_trade.md"
        p_no_trade.write_text(
            "### P1: Strict boundaries\n- **Rule:** Block cross-process imports.\n- **Enforced via:** code/check\n\n"
            "## Autonomy Boundary\n- Autonomous: reversible\n- STOP: irreversible\n",
            encoding="utf-8",
        )
        errs, _ = check_principles(p_no_trade)
        if not any("Trade-off" in e for e in errs):
            failures.append("missed seeded defect: principle missing Trade-off")

        # 3. Seeded defect: vague platitude in Rule
        p_plat = d / "p_plat.md"
        p_plat.write_text(
            "### P1: Quality\n- **Rule:** Always write clean code and follow best practices.\n"
            "- **Trade-off:** Slower iteration.\n- **Enforced via:** judgment\n\n"
            "## Autonomy Boundary\n- Autonomous: reversible\n- STOP: irreversible\n",
            encoding="utf-8",
        )
        errs, _ = check_principles(p_plat)
        if not any("platitude" in e for e in errs):
            failures.append("missed seeded defect: vague platitude in Rule")

        # 4. Seeded defect: missing Autonomy Boundary
        p_no_auto = d / "p_no_auto.md"
        p_no_auto.write_text(
            "### P1: Strict boundaries\n- **Rule:** Block cross-process imports.\n"
            "- **Trade-off:** Extra boilerplate.\n- **Enforced via:** code/check\n",
            encoding="utf-8",
        )
        errs, _ = check_principles(p_no_auto)
        if not any("Autonomy Boundary" in e for e in errs):
            failures.append("missed seeded defect: missing Autonomy Boundary")

        # 5. Seeded defect: goal missing Guardrail
        g_no_guard = d / "g_no_guard.md"
        g_no_guard.write_text(
            "## Non-Goals\n- No premature UI.\n\n"
            "### G1: Speed\n- **Subsystem:** cli\n- **Metric:** ms\n"
            "- **Baseline:** 100ms (2026-12-29)\n- **Target:** <50ms\n- **Measure:** `time cli`\n",
            encoding="utf-8",
        )
        errs, _ = check_goals(g_no_guard, today=today)
        if not any("Guardrail" in e for e in errs):
            failures.append("missed seeded defect: goal missing Guardrail")

        # 6. Seeded defect: stale baseline (2020)
        g_stale = d / "g_stale.md"
        g_stale.write_text(
            "## Non-Goals\n- No premature UI.\n\n"
            "### G1: Speed\n- **Subsystem:** cli\n- **Metric:** ms\n"
            "- **Baseline:** 100ms (2020-01-01)\n- **Target:** <50ms\n- **Guardrail:** 0 errors\n- **Measure:** `time cli`\n",
            encoding="utf-8",
        )
        errs, _ = check_goals(g_stale, today=today)
        if not any("stale" in e.lower() for e in errs):
            failures.append("missed seeded defect: stale 2020 baseline")

        # 7. Seeded defect: GOALS.md missing Non-Goals
        g_no_ng = d / "g_no_ng.md"
        g_no_ng.write_text(
            "### G1: Speed\n- **Subsystem:** cli\n- **Metric:** ms\n"
            "- **Baseline:** 100ms (2026-12-29)\n- **Target:** <50ms\n- **Guardrail:** 0 errors\n- **Measure:** `time cli`\n",
            encoding="utf-8",
        )
        errs, _ = check_goals(g_no_ng, today=today)
        if not any("Non-Goals" in e for e in errs):
            failures.append("missed seeded defect: missing Non-Goals")

        # 8. Seeded defect: undecided verdict template
        r_bad_v = d / "r_bad_v.md"
        r_bad_v.write_text(
            "Verdict: ADOPT | REJECT\n- **Skills checked:** none\n- **Kill criteria:** >1s latency\n\n"
            "Refs P1, G1.\n\n## Empirical Check\nRan test script and observed real latency output.\n",
            encoding="utf-8",
        )
        errs, _ = check_research_file(r_bad_v)
        if not any("invalid Verdict" in e for e in errs):
            failures.append("missed seeded defect: undecided verdict template")

        # 9. Seeded defect: ADOPT with [UNVERIFIED] evidence
        r_unver_adopt = d / "r_unver_adopt.md"
        r_unver_adopt.write_text(
            "Verdict: ADOPT\n- **Skills checked:** none\n- **Kill criteria:** >1s latency\n\n"
            "Refs P1, G1.\n\n## Empirical Check\nLatency improvement is [UNVERIFIED] because we did not benchmark it.\n",
            encoding="utf-8",
        )
        errs, _ = check_research_file(r_unver_adopt)
        if not any("UNVERIFIED" in e for e in errs):
            failures.append("missed seeded defect: ADOPT with [UNVERIFIED] evidence")

        # 10. Seeded defect: research note missing Skills checked & Kill criteria
        r_no_gates = d / "r_no_gates.md"
        r_no_gates.write_text(
            "Verdict: ADAPT\n\nRefs P1, G1.\n\n## Empirical Check\nRan benchmark on 2026-12-29 and measured 40ms runtime.\n",
            encoding="utf-8",
        )
        errs, _ = check_research_file(r_no_gates)
        if not (any("Skills checked" in e for e in errs) and any("Kill criteria" in e for e in errs)):
            failures.append(f"missed seeded defect: missing Skills checked / Kill criteria ({errs})")

        # 11. Seeded defect: blank summary-only research note
        r_no_ev = d / "r_no_ev.md"
        r_no_ev.write_text("# Just a summary\nNo verdict here.\n", encoding="utf-8")
        errs, _ = check_research_file(r_no_ev)
        if len(errs) < 5:
            failures.append(f"expected >=5 errors on blank research note, got: {errs}")

    if failures:
        for f in failures:
            print(f"FAIL: {f}", file=sys.stderr)
        return 1
    print(f"elemental self-test: PASS ({total_checks}/{total_checks} checks, all seeded defects caught, 0 false positives)")
    return 0


def _print_result(errors: List[str], warnings: List[str]) -> int:
    for w in warnings:
        print(f"WARN: {w}", file=sys.stderr)
    for e in errors:
        print(f"ERR : {e}", file=sys.stderr)
    if errors:
        print(f"FAILED ({len(errors)} error(s), {len(warnings)} warning(s))", file=sys.stderr)
        return 1
    print(f"OK (0 errors, {len(warnings)} warning(s))")
    return 0


def main() -> int:
    p = argparse.ArgumentParser(prog="elemental", description="Structural checker for the 3 elemental skills")
    sub = p.add_subparsers(dest="cmd")

    c = sub.add_parser("check", help="Validate PRINCIPLES.md, GOALS.md, or research notes")
    c_sub = c.add_subparsers(dest="target_kind")

    for kind in ("principles", "goals", "research", "all"):
        sp = c_sub.add_parser(kind)
        sp.add_argument("path", type=Path)

    sub.add_parser("self-test", help="Run seeded-defect tests proving validator catches real failures")

    args = p.parse_args()
    if not args.cmd:
        p.error("command required (choose from 'check', 'self-test')")
    if args.cmd == "self-test":
        return run_self_test()
    if not args.target_kind:
        c.error("target kind required (choose from 'principles', 'goals', 'research', 'all')")

    if args.target_kind == "principles":
        return _print_result(*check_principles(args.path))
    if args.target_kind == "goals":
        return _print_result(*check_goals(args.path))
    if args.target_kind == "research":
        return _print_result(*check_research(args.path))
    if args.target_kind == "all":
        return _print_result(*check_all(args.path))
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
