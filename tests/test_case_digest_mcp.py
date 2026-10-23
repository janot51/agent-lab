"""Sécurité et plomberie du tool case_digest."""
from __future__ import annotations

import ast
import importlib.util
import sys
from pathlib import Path

HOME = Path(__file__).resolve().parent.parent


def _load_mcp():
    path = HOME / "mcp" / "agent_lab_doc.py"
    spec = importlib.util.spec_from_file_location("agent_lab_doc", path)
    mod = importlib.util.module_from_spec(spec)
    assert spec and spec.loader
    sys.modules["agent_lab_doc"] = mod
    spec.loader.exec_module(mod)
    return mod


def _toy_case(tmp_path: Path) -> Path:
    case = tmp_path / "affaire"
    for name in ("sources", "extracts", "output", "analysis"):
        (case / name).mkdir(parents=True)
    (case / "extracts" / "z.md").write_text(
        "<!-- page:1 method:native -->\n\nREQ-01A1 texte\n",
        encoding="utf-8",
    )
    return case


def test_case_digest_rejects_dash_in_files(tmp_path: Path):
    mod = _load_mcp()
    case = _toy_case(tmp_path)
    autre = tmp_path / "autre"
    autre.mkdir()
    payloads = (
        f"extracts/z.md,--root,{autre}",
        "--new=x",
        "-h",
    )
    for files in payloads:
        out = mod.case_digest("suggest", files=files, case_dir=str(case))
        assert out.startswith("ECHEC (code 2).")
        assert "chemin refuse" in out.lower()
        assert not list(autre.rglob("*.sqlite"))


def test_case_digest_single_resolve_case():
    tree = ast.parse((HOME / "mcp" / "agent_lab_doc.py").read_text(encoding="utf-8"))
    for node in ast.walk(tree):
        if isinstance(node, ast.FunctionDef) and node.name == "case_digest":
            body = ast.get_source_segment(
                (HOME / "mcp" / "agent_lab_doc.py").read_text(encoding="utf-8"),
                node,
            )
            assert body is not None
            assert body.count("resolve_case(") == 1
            return
    raise AssertionError("case_digest introuvable")


def test_no_import_dunder_in_trace_helpers():
    text = (HOME / "mcp" / "agent_lab_doc.py").read_text(encoding="utf-8")
    assert "__import__" not in text
