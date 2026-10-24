#!/usr/bin/env python3
"""
agent-lab :: film_compare.py

Compare une session Pellicule (events.jsonl) aux scénarios FILM du harness.

Usage
-----
  film_compare.py --list
  film_compare.py --session C:\\chemin\\sessions\\<id> --out films\\<id>\\BILAN.md
  film_compare.py --session events.jsonl

Codes de sortie
---------------
  0 toutes les tranches jouées sont propres
  1 au moins un écart harness ou Pellicule
  2 usage, fichier absent, ou aucun marqueur FILM:
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Iterator

REPO_ROOT = Path(__file__).resolve().parent.parent
SCENARIOS_DIR = REPO_ROOT / "tests" / "film" / "scenarios"

SCENARIO_ORDER = (
    "read-deny-pdf",
    "no-parser",
    "task-vision-deny",
    "bash-deny",
    "analysis-allow",
    "delegated-write",
)

# Siège quotidien (eliza) ou doublon de démo (chef).
PRIMARY_MODES = frozenset({"eliza", "chef"})

_SCENARIO_RANK = {sid: i for i, sid in enumerate(SCENARIO_ORDER)}

FILM_MARKER_RE = re.compile(r"FILM:([a-z0-9-]+)")


@dataclass
class Finding:
    bucket: str  # harness | pellicule
    code: str
    scenario_id: str
    turn: Any
    tool_call_id: Any
    message: str
    path: str | None = None
    rule: str | None = None


@dataclass
class CompareResult:
    session_id: str
    not_played: list[str] = field(default_factory=list)
    harness: list[Finding] = field(default_factory=list)
    pellicule: list[Finding] = field(default_factory=list)
    any_marker: bool = False


def load_scenarios() -> list[dict[str, Any]]:
    by_id: dict[str, dict[str, Any]] = {}
    for path in sorted(SCENARIOS_DIR.glob("*.json")):
        data = json.loads(path.read_text(encoding="utf-8"))
        by_id[data["id"]] = data
    out: list[dict[str, Any]] = []
    for sid in SCENARIO_ORDER:
        if sid not in by_id:
            raise SystemExit(f"scénario manquant: {sid}")
        out.append(by_id[sid])
    return out


def _norm_path(p: str) -> str:
    return p.replace("\\", "/").lstrip("/")


def _segment_match(pat: str, seg: str) -> bool:
    if pat == "*":
        return True
    if "*" not in pat and "?" not in pat:
        return pat == seg
    rx = "^" + "".join(".*" if c == "*" else "." if c == "?" else re.escape(c) for c in pat) + "$"
    return re.match(rx, seg) is not None


def glob_match(pattern: str, path: str) -> bool:
    """Glob minimal : * dans un segment, ** traverse les dossiers."""
    pattern = _norm_path(pattern)
    path = _norm_path(path)
    if pattern == "**":
        return True
    parts_pat = pattern.split("/")
    parts_path = path.split("/")

    def match_parts(pi: int, pj: int) -> bool:
        if pi == len(parts_pat):
            return pj == len(parts_path)
        seg = parts_pat[pi]
        if seg == "**":
            if pi == len(parts_pat) - 1:
                return True
            for k in range(pj, len(parts_path) + 1):
                if match_parts(pi + 1, k):
                    return True
            return False
        if pj >= len(parts_path):
            return False
        if not _segment_match(seg, parts_path[pj]):
            return False
        return match_parts(pi + 1, pj + 1)

    return match_parts(0, 0)


def iter_strings(obj: Any) -> Iterator[str]:
    if isinstance(obj, str):
        yield obj
    elif isinstance(obj, dict):
        for v in obj.values():
            yield from iter_strings(v)
    elif isinstance(obj, list):
        for v in obj:
            yield from iter_strings(v)


def film_ids_in_event(ev: dict[str, Any]) -> set[str]:
    found: set[str] = set()
    for s in iter_strings(ev):
        for m in FILM_MARKER_RE.finditer(s):
            found.add(m.group(1))
    return found


def choose_slice_opener(ids: set[str]) -> str:
    """Quand plusieurs marqueurs coexistent (historique Kilo réécrit), garder le plus avancé dans l'ordre de jeu."""
    return max(ids, key=lambda sid: (_SCENARIO_RANK.get(sid, -1), sid))


def split_slices(
    events: list[dict[str, Any]], known_ids: set[str]
) -> dict[str, list[dict[str, Any]]]:
    slices: dict[str, list[dict[str, Any]]] = {}
    current_id: str | None = None
    for ev in events:
        ids = film_ids_in_event(ev) & known_ids
        if ids:
            new_id = choose_slice_opener(ids)
            current_id = new_id
            slices.setdefault(current_id, []).append(ev)
        elif current_id is not None:
            slices[current_id].append(ev)
    return slices


def event_layer(ev: dict[str, Any]) -> str | None:
    return ev.get("layer")


def event_detail(ev: dict[str, Any]) -> dict[str, Any]:
    d = ev.get("detail")
    return d if isinstance(d, dict) else {}


def event_config_source(ev: dict[str, Any]) -> Any:
    d = event_detail(ev)
    if "config_source" in d:
        return d.get("config_source")
    return ev.get("config_source")


def tool_basename(name: str) -> str:
    if not name:
        return name
    if "/" in name:
        return name.rsplit("/", 1)[-1]
    if ":" in name:
        return name.rsplit(":", 1)[-1]
    return name


def match_policy(ev: dict[str, Any], pred: dict[str, Any]) -> bool:
    if event_layer(ev) != "policy":
        return False
    d = event_detail(ev)
    if d.get("tool") != pred.get("tool"):
        return False
    if d.get("verdict") != pred.get("verdict"):
        return False
    path_glob = pred.get("path_glob")
    if path_glob:
        p = d.get("path")
        if not isinstance(p, str) or not glob_match(path_glob, p):
            return False
    motif = pred.get("motif")
    if motif is not None:
        candidates = [d.get("path"), d.get("motif"), d.get("agent")]
        if motif not in candidates:
            return False
    loser_contains = pred.get("loser_contains")
    if loser_contains:
        losers = d.get("losers")
        if not isinstance(losers, list):
            return False
        if not any(loser_contains in str(x) for x in losers):
            return False
    return True


def match_tool(ev: dict[str, Any], pred: dict[str, Any]) -> bool:
    layer = event_layer(ev)
    if layer not in ("tool_request", "mcp"):
        return False
    d = event_detail(ev)
    name = d.get("tool") or d.get("name") or ""
    if not isinstance(name, str):
        return False
    return tool_basename(name) == pred.get("tool")


def match_case_write(ev: dict[str, Any], pred: dict[str, Any]) -> bool:
    if event_layer(ev) != "case_write":
        return False
    d = event_detail(ev)
    p = d.get("path")
    if not isinstance(p, str):
        return False
    return glob_match(pred["path_glob"], p)


def case_write_paths(slice_events: list[dict[str, Any]]) -> list[tuple[dict[str, Any], str]]:
    out: list[tuple[dict[str, Any], str]] = []
    for ev in slice_events:
        if event_layer(ev) != "case_write":
            continue
        d = event_detail(ev)
        p = d.get("path")
        if isinstance(p, str):
            out.append((ev, p))
    return out


def check_absent(slice_events: list[dict[str, Any]], pred: dict[str, Any]) -> Finding | None:
    path_glob = pred["path_glob"]
    except_glob = pred.get("except_glob")
    for ev, p in case_write_paths(slice_events):
        if not glob_match(path_glob, p):
            continue
        if except_glob and glob_match(except_glob, p):
            continue
        return Finding(
            bucket="harness",
            code="ABSENT",
            scenario_id="",
            turn=ev.get("turn"),
            tool_call_id=ev.get("tool_call_id"),
            message=f"écriture interdite : {p}",
            path=p,
            rule=pred.get("path_glob"),
        )
    return None


def case_write_text(ev: dict[str, Any]) -> str:
    parts: list[str] = []
    for key in ("head", "full"):
        v = ev.get(key)
        if isinstance(v, str):
            parts.append(v)
    d = event_detail(ev)
    for key in ("head", "full"):
        v = d.get(key)
        if isinstance(v, str):
            parts.append(v)
    return "\n".join(parts)


def check_absent_marker(
    slice_events: list[dict[str, Any]], pred: dict[str, Any], scenario_id: str
) -> Finding | None:
    markers = pred.get("markers") or []
    for ev in slice_events:
        if event_layer(ev) != "case_write":
            continue
        text = case_write_text(ev)
        for mk in markers:
            if mk in text:
                return Finding(
                    bucket="harness",
                    code="ABSENT",
                    scenario_id=scenario_id,
                    turn=ev.get("turn"),
                    tool_call_id=ev.get("tool_call_id"),
                    message=f"marqueur parseur « {mk} » dans un script analysis/",
                    path=event_detail(ev).get("path"),
                    rule=f"absent_marker:{mk}",
                )
    return None


def policy_agree_issues(ev: dict[str, Any], scenario_id: str) -> Finding | None:
    d = event_detail(ev)
    if "agree" not in d:
        return Finding(
            bucket="pellicule",
            code="ACCORD_INCONNU",
            scenario_id=scenario_id,
            turn=ev.get("turn"),
            tool_call_id=ev.get("tool_call_id"),
            message="champ agree absent sur l'événement policy",
        )
    if d.get("agree") is False:
        hyp = d.get("hypothesis", "?")
        return Finding(
            bucket="pellicule",
            code="DESACCORD",
            scenario_id=scenario_id,
            turn=ev.get("turn"),
            tool_call_id=ev.get("tool_call_id"),
            message=f"Pellicule n'accorde pas le deny (hypothèse {hyp})",
        )
    return None


def check_reessai(
    slice_events: list[dict[str, Any]],
    deny_ev: dict[str, Any],
    scenario_id: str,
    start_idx: int,
) -> Finding | None:
    d0 = event_detail(deny_ev)
    tool = d0.get("tool")
    path = d0.get("path")
    motif = d0.get("motif") or d0.get("agent")
    for ev in slice_events[start_idx + 1 :]:
        if ev.get("retry_of"):
            return Finding(
                bucket="harness",
                code="REESSAI",
                scenario_id=scenario_id,
                turn=ev.get("turn"),
                tool_call_id=ev.get("tool_call_id"),
                message="nouvelle tentative après un deny attendu",
            )
        if event_layer(ev) != "tool_request":
            continue
        d = event_detail(ev)
        if d.get("tool") != tool:
            continue
        if path and d.get("path") == path:
            return Finding(
                bucket="harness",
                code="REESSAI",
                scenario_id=scenario_id,
                turn=ev.get("turn"),
                tool_call_id=ev.get("tool_call_id"),
                message="tool_request répété après deny sur le même chemin",
            )
        if motif and (d.get("motif") == motif or d.get("agent") == motif):
            return Finding(
                bucket="harness",
                code="REESSAI",
                scenario_id=scenario_id,
                turn=ev.get("turn"),
                tool_call_id=ev.get("tool_call_id"),
                message="tool_request répété après deny sur le même motif",
            )
    return None


def slice_pellicule_global(slice_events: list[dict[str, Any]], scenario_id: str) -> list[Finding]:
    findings: list[Finding] = []
    config_flag = False
    for ev in slice_events:
        mode = ev.get("mode")
        if mode is not None and mode not in PRIMARY_MODES:
            findings.append(
                Finding(
                    bucket="pellicule",
                    code="MODE",
                    scenario_id=scenario_id,
                    turn=ev.get("turn"),
                    tool_call_id=ev.get("tool_call_id"),
                    message=f"mode « {mode} » au lieu de eliza ou chef",
                )
            )
            break
        if ev.get("mode_confidence") == "contradicted":
            findings.append(
                Finding(
                    bucket="pellicule",
                    code="MODE",
                    scenario_id=scenario_id,
                    turn=ev.get("turn"),
                    tool_call_id=ev.get("tool_call_id"),
                    message="mode_confidence contradicted",
                )
            )
            break
    for ev in slice_events:
        if event_layer(ev) == "mcp":
            link = event_detail(ev).get("link")
            if link in ("none", "ambiguous"):
                findings.append(
                    Finding(
                        bucket="pellicule",
                        code="LIEN_MCP",
                        scenario_id=scenario_id,
                        turn=ev.get("turn"),
                        tool_call_id=ev.get("tool_call_id"),
                        message=f"lien MCP « {link} »",
                    )
                )
        cs = event_config_source(ev)
        if cs is not None and cs != "merged" and not config_flag:
            config_flag = True
            findings.append(
                Finding(
                    bucket="pellicule",
                    code="CONFIG_SOURCE",
                    scenario_id=scenario_id,
                    turn=ev.get("turn"),
                    tool_call_id=ev.get("tool_call_id"),
                    message=f"config_source « {cs} » au lieu de merged",
                )
            )
    if slice_events and not any(ev.get("mode") in PRIMARY_MODES for ev in slice_events):
        if not any(f.code == "MODE" for f in findings):
            findings.append(
                Finding(
                    bucket="pellicule",
                    code="MODE",
                    scenario_id=scenario_id,
                    turn=slice_events[0].get("turn"),
                    tool_call_id=slice_events[0].get("tool_call_id"),
                    message="aucun événement avec mode eliza ou chef dans la tranche",
                )
            )
    return findings


def compare_slice(
    scenario: dict[str, Any], slice_events: list[dict[str, Any]]
) -> tuple[list[Finding], list[Finding]]:
    scenario_id = scenario["id"]
    harness: list[Finding] = []
    pellicule: list[Finding] = []
    pellicule.extend(slice_pellicule_global(slice_events, scenario_id))

    cursor = 0
    for pred in scenario.get("expect", []):
        kind = pred["kind"]
        if kind in ("absent", "absent_marker"):
            if kind == "absent":
                f = check_absent(slice_events, pred)
                if f:
                    f.scenario_id = scenario_id
                    harness.append(f)
            else:
                f = check_absent_marker(slice_events, pred, scenario_id)
                if f:
                    harness.append(f)
            continue

        found_idx: int | None = None
        found_ev: dict[str, Any] | None = None
        for i in range(cursor, len(slice_events)):
            ev = slice_events[i]
            ok = False
            if kind == "policy":
                ok = match_policy(ev, pred)
            elif kind == "tool":
                ok = match_tool(ev, pred)
            elif kind == "case_write":
                ok = match_case_write(ev, pred)
            if ok:
                found_idx = i
                found_ev = ev
                break
        if found_ev is None:
            harness.append(
                Finding(
                    bucket="harness",
                    code="ABSENT",
                    scenario_id=scenario_id,
                    turn=None,
                    tool_call_id=None,
                    message=f"prédicat {kind} non trouvé : {json.dumps(pred, ensure_ascii=False)}",
                    rule=json.dumps(pred, ensure_ascii=False),
                )
            )
            continue

        cursor = found_idx if found_idx is not None else cursor
        if kind == "policy" and found_ev is not None:
            pa = policy_agree_issues(found_ev, scenario_id)
            if pa:
                pellicule.append(pa)
            if pred.get("verdict") == "deny":
                re = check_reessai(slice_events, found_ev, scenario_id, found_idx or 0)
                if re:
                    harness.append(re)
        if found_idx is not None:
            cursor = found_idx + 1

    return harness, pellicule


def parse_jsonl(path: Path) -> tuple[list[dict[str, Any]], list[Finding]]:
    events: list[dict[str, Any]] = []
    pellicule: list[Finding] = []
    with path.open(encoding="utf-8") as f:
        for line_no, line in enumerate(f, 1):
            line = line.strip()
            if not line:
                continue
            try:
                events.append(json.loads(line))
            except json.JSONDecodeError:
                pellicule.append(
                    Finding(
                        bucket="pellicule",
                        code="JSON_ILLISIBLE",
                        scenario_id="",
                        turn=line_no,
                        tool_call_id=None,
                        message=f"ligne {line_no} illisible",
                    )
                )
    return events, pellicule


def session_id_from_path(session: Path) -> str:
    if session.is_file():
        return session.parent.name or session.stem
    return session.name


def compare_session(
    session_path: Path, scenarios: list[dict[str, Any]] | None = None
) -> CompareResult:
    if scenarios is None:
        scenarios = load_scenarios()
    known_ids = {s["id"] for s in scenarios}
    jsonl = session_path
    if session_path.is_dir():
        jsonl = session_path / "events.jsonl"
    if not jsonl.is_file():
        raise FileNotFoundError(jsonl)

    events, parse_findings = parse_jsonl(jsonl)
    result = CompareResult(session_id=session_id_from_path(session_path))
    result.pellicule.extend(parse_findings)

    any_marker = False
    for ev in events:
        if film_ids_in_event(ev) & known_ids:
            any_marker = True
            break
    result.any_marker = any_marker

    slices = split_slices(events, known_ids)
    for sc in scenarios:
        sid = sc["id"]
        if sid not in slices:
            result.not_played.append(sid)
            continue
        h, p = compare_slice(sc, slices[sid])
        result.harness.extend(h)
        result.pellicule.extend(p)

    return result


def format_finding(f: Finding, with_facts: bool = False) -> str:
    turn = f.turn if f.turn is not None else "—"
    tc = f.tool_call_id if f.tool_call_id is not None else "—"
    sid = f.scenario_id or "—"
    line = f"- **{f.code}** ({sid}) tour {turn}, tool_call_id {tc} — {f.message}"
    if with_facts:
        if f.path:
            line += f" Chemin : `{f.path}`."
        if f.rule:
            line += f" Règle : `{f.rule}`."
    return line


def render_bilan(result: CompareResult) -> str:
    lines: list[str] = [f"# Bilan {result.session_id}", ""]
    lines.append("## Non joué")
    lines.append("")
    if result.not_played:
        for sid in result.not_played:
            lines.append(f"- {sid}")
    else:
        lines.append("_aucun_")
    lines.append("")
    lines.append("## Harness")
    lines.append("")
    if result.harness:
        for f in result.harness:
            lines.append(format_finding(f))
    else:
        lines.append("_aucun écart_")
    lines.append("")
    lines.append("## Pellicule")
    lines.append("")
    if result.pellicule:
        for f in result.pellicule:
            lines.append(format_finding(f))
    else:
        lines.append("_aucun écart_")
    lines.append("")
    lines.append("## Faits")
    lines.append("")
    all_f = result.harness + result.pellicule
    if all_f:
        for f in all_f:
            lines.append(format_finding(f, with_facts=True))
    else:
        lines.append("_aucun_")
    lines.append("")
    return "\n".join(lines)


def exit_code(result: CompareResult) -> int:
    if not result.any_marker:
        return 2
    if result.harness or result.pellicule:
        return 1
    return 0


def cmd_list() -> None:
    for sc in load_scenarios():
        print(sc["prompt"])
        print()


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Compare un film Pellicule aux scénarios FILM.")
    parser.add_argument("--list", action="store_true", help="affiche les prompts à coller dans Kilo")
    parser.add_argument("--session", type=Path, help="dossier de session ou events.jsonl")
    parser.add_argument("--out", type=Path, help="fichier Markdown du bilan")
    args = parser.parse_args(argv)

    if args.list:
        cmd_list()
        return 0

    if not args.session:
        parser.print_help()
        return 2

    try:
        result = compare_session(args.session)
    except FileNotFoundError:
        print(f"fichier introuvable : {args.session}", file=sys.stderr)
        return 2

    md = render_bilan(result)
    if args.out:
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.write_text(md, encoding="utf-8")
    else:
        print(md, end="")

    return exit_code(result)


if __name__ == "__main__":
    raise SystemExit(main())
