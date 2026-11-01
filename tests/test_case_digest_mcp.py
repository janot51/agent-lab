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


def _write_reprise(case: Path, nom: str, livrable: str) -> None:
    rep = case / "output" / "reprise"
    rep.mkdir(parents=True, exist_ok=True)
    text = (
        f"Reprise — {nom}\n"
        f"Livrable : {livrable}\n"
        "Statut : en cours\n"
        "Créée : 2026-10-01\n\n"
        "Sections :\n"
        "- [ ] A\n"
        "- [ ] B\n"
        "- [ ] C\n"
        "- [ ] D\n\n"
        "Prochaine étape : test\n"
    )
    (rep / f"{nom}.md").write_text(text, encoding="utf-8")
    (case / livrable).parent.mkdir(parents=True, exist_ok=True)
    (case / livrable).write_text(
        "## A\n\n## B\n\n## C\n\n## D\n",
        encoding="utf-8",
    )


def test_case_digest_reprise_lists(tmp_path: Path):
    mod = _load_mcp()
    case = _toy_case(tmp_path)
    _write_reprise(case, "a", "output/a.md")
    _write_reprise(case, "b", "output/b.md")
    out = mod.case_digest("reprise", files="", case_dir=str(case))
    assert "CHOIX : question" in out
    listed = mod.case_digest("reprise", files="liste", case_dir=str(case))
    assert "Reprises en cours : 2" in listed


def test_case_digest_reprise_check(tmp_path: Path):
    mod = _load_mcp()
    case = _toy_case(tmp_path)
    _write_reprise(case, "ok", "output/ok.md")
    out = mod.case_digest("reprise", files="verifier:ok", case_dir=str(case))
    assert "COHÉRENT" in out or "ÉCART" in out


def test_case_digest_reprise_rejects_dash(tmp_path: Path):
    mod = _load_mcp()
    case = _toy_case(tmp_path)
    for files in ("-x", "verifier:-x"):
        out = mod.case_digest("reprise", files=files, case_dir=str(case))
        assert out.startswith("ECHEC (code 2).")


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


def test_case_digest_tableau_filters(tmp_path: Path):
    import json

    mod = _load_mcp()
    project = tmp_path / "labo"
    project.mkdir()
    (project / "projet.json").write_text(json.dumps({"roles": {"activites": ["activites"]}}), encoding="utf-8")
    for rel in ("activites/2025/a", "activites/2026/b"):
        case = project / rel
        for name in ("sources", "extracts", "output", "analysis"):
            (case / name).mkdir(parents=True)
        (case / "NOTES.md").write_text("# NOTES\n\n## Points ouverts\n\n", encoding="utf-8")
    for files in ("--root=x", "racine:/tmp", "annee:", "sous-dossier:-x"):
        out = mod.case_digest("tableau", files=files, case_dir=str(project))
        assert out.startswith("ECHEC (code 2)."), out
    out = mod.case_digest("tableau", files="sous-dossier:activites/2026", case_dir=str(project))
    assert "activites/2026/b" in out and "activites/2025/a" not in out
    assert "Filtre : sous-dossier activites/2026" in out
