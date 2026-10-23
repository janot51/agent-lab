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


def test_case_digest_rejects_dash_in_files():
    mod = _load_mcp()
    out = mod.case_digest(
        "suggest",
        files="extracts/z.md,--root,/tmp/autre",
        case_dir=str(HOME),
    )
    assert "ECHEC" in out or "chemin refuse" in out.lower()
    assert "suggest.py" not in out or "ECHEC" in out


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
