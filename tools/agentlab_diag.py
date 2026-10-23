#!/usr/bin/env python3
"""Mesures ponctuelles de latence locale (sondes CLI, sans écriture dans l'affaire)."""
from __future__ import annotations

import argparse
import ast
import os
import subprocess
import sys
import time
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from agentlab_cli import log_file  # noqa: E402

HOME = Path(__file__).resolve().parent.parent
PYTHON = sys.executable
SCRIPTS = HOME / "scripts"


def _run_probe(label: str, argv: list[str], cwd: Path, timeout: float = 120.0) -> tuple[int, int]:
    started = time.perf_counter()
    try:
        proc = subprocess.run(
            argv,
            cwd=str(cwd),
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=timeout,
        )
        code = proc.returncode
    except (subprocess.TimeoutExpired, OSError):
        code = 124
    ms = int((time.perf_counter() - started) * 1000)
    return ms, code


def _log_probe(label: str, ms: int, code: int) -> None:
    try:
        stamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        line = f"{stamp}\tdiag\t{label}\t{ms}\t{code}\n"
        path = log_file()
        with path.open("a", encoding="utf-8") as handle:
            handle.write(line)
    except OSError:
        pass


def _probe_table(rows: list[tuple[str, int, int]]) -> str:
    lines = ["sonde\tms\tcode"]
    for label, ms, code in rows:
        lines.append(f"{label}\t{ms}\t{code}")
    lines.append("")
    lines.append("Mesure ponctuelle, à répéter trois fois.")
    return "\n".join(lines)


def run_case_probes(case: Path, cite_file: str | None) -> int:
    rows: list[tuple[str, int, int]] = []
    probes = [
        ("python-demarrage", [PYTHON, "-c", "pass"]),
        ("python-import-mcp", [PYTHON, "-c", "import mcp.server.fastmcp"]),
        ("extract-aide", [PYTHON, str(SCRIPTS / "extract.py"), "--help"]),
        (
            "carte-fts",
            [PYTHON, str(SCRIPTS / "carte.py"), "--root", ".", "fts", "--query", "test", "--limit", "1"],
        ),
        ("case-lint", [PYTHON, str(SCRIPTS / "case_lint.py"), "--root", "."]),
    ]
    for label, argv in probes:
        ms, code = _run_probe(label, argv, case)
        rows.append((label, ms, code))
        _log_probe(label, ms, code)
    if (case / ".git").is_dir():
        ms, code = _run_probe("git-status", ["git", "status", "--porcelain"], case)
    else:
        ms, code = 0, 0
    rows.append(("git-status", ms, code))
    _log_probe("git-status", ms, code)
    from agentlab_chat import find_kilo_exe  # noqa: E402

    if find_kilo_exe():
        ms, code = _run_probe("kilo-version", [str(find_kilo_exe()), "--version"], case)
    else:
        ms, code = 0, 0
        print("kilo-version : non trouvé", file=sys.stderr)
    rows.append(("kilo-version", ms, code))
    _log_probe("kilo-version", ms, code)
    if cite_file:
        ms, code = _run_probe(
            "check-citations",
            [PYTHON, str(SCRIPTS / "check_citations.py"), "--file", cite_file, "--root", "."],
            case,
        )
        rows.append(("check-citations", ms, code))
        _log_probe("check-citations", ms, code)
    print(_probe_table(rows))
    return 0


def run_tools_count() -> int:
    mcp_path = HOME / "mcp" / "agent_lab_doc.py"
    tree = ast.parse(mcp_path.read_text(encoding="utf-8"))
    count = 0
    desc_len = 0
    param_names = 0
    for node in ast.walk(tree):
        if not isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            continue
        for dec in node.decorator_list:
            if not isinstance(dec, ast.Call):
                continue
            func = dec.func
            if isinstance(func, ast.Attribute) and func.attr == "tool":
                count += 1
                for kw in dec.keywords:
                    if kw.arg == "description" and isinstance(kw.value, ast.Constant):
                        desc_len += len(str(kw.value.value))
                param_names += sum(1 for a in node.args.args if a.arg != "self")
    print(f"tools MCP : {count}")
    print(f"longueur totale description= : {desc_len}")
    print(f"noms de paramètres (somme) : {param_names}")
    return 0


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--case", default=".", help="dossier d'affaire")
    ap.add_argument("--file", default="", help="output/x.md pour check-citations")
    ap.add_argument("--tools", action="store_true", help="compte les tools MCP")
    args = ap.parse_args(argv)
    if args.tools:
        return run_tools_count()
    case = Path(args.case).resolve()
    cite = args.file.strip() or None
    return run_case_probes(case, cite)


if __name__ == "__main__":
    raise SystemExit(main())
