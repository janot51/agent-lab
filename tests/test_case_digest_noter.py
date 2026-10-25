"""case_digest noter: (MCP)."""
from __future__ import annotations

import sys
from pathlib import Path

HOME = Path(__file__).resolve().parent.parent


def _load_mcp():
    import importlib.util

    path = HOME / "mcp" / "agent_lab_doc.py"
    spec = importlib.util.spec_from_file_location("agent_lab_doc_noter", path)
    mod = importlib.util.module_from_spec(spec)
    assert spec and spec.loader
    sys.modules["agent_lab_doc_noter"] = mod
    spec.loader.exec_module(mod)
    return mod


def _toy_case(tmp_path: Path) -> Path:
    case = tmp_path / "affaire"
    for name in ("sources", "extracts", "output", "analysis"):
        (case / name).mkdir(parents=True)
    return case


def test_case_digest_noter_forme_espace(tmp_path: Path):
    mod = _load_mcp()
    case = _toy_case(tmp_path)
    (case / "output/toto.md").write_text("# t\n", encoding="utf-8")
    (case / "output/reprise").mkdir(parents=True)
    (case / "output/reprise/toto.md").write_text(
        "Livrable : output/toto.md\nStatut : en cours\n\nEn attente :\n\nProchaine étape : x\n",
        encoding="utf-8",
    )
    out = mod.case_digest(
        "reprise",
        files="noter:toto revoir les marges du chapitre 3",
        case_dir=str(case),
    )
    assert "Noté dans output/reprise/toto.md (A1)." in out
    text = (case / "output/reprise/toto.md").read_text(encoding="utf-8")
    assert "revoir les marges du chapitre 3" in text


def test_case_digest_noter_forme_pipe(tmp_path: Path):
    mod = _load_mcp()
    case = _toy_case(tmp_path)
    (case / "output/note srr.md").write_text("# n\n", encoding="utf-8")
    (case / "output/reprise").mkdir(parents=True)
    (case / "output/reprise/note srr.md").write_text(
        "Livrable : output/note srr.md\nStatut : en cours\n\nEn attente :\n\nProchaine étape : x\n",
        encoding="utf-8",
    )
    out = mod.case_digest(
        "reprise",
        files="noter:note srr|revoir la conclusion",
        case_dir=str(case),
    )
    assert "Noté dans output/reprise/note srr.md (A1)." in out


def test_case_digest_noter_rejette_tiret(tmp_path: Path):
    mod = _load_mcp()
    case = _toy_case(tmp_path)
    (case / "output/toto.md").write_text("# t\n", encoding="utf-8")
    for files in ("noter:-x revoir", "noter:-x|y"):
        out = mod.case_digest("reprise", files=files, case_dir=str(case))
        assert out.startswith("ECHEC (code 2).")
        assert not (case / "output/reprise").exists() or not list((case / "output/reprise").glob("*.md"))


def test_case_digest_noter_sans_nom(tmp_path: Path):
    mod = _load_mcp()
    case = _toy_case(tmp_path)
    out = mod.case_digest("reprise", files="noter:", case_dir=str(case))
    assert "Nom de note manquant" in out


def test_case_digest_noter_nom_inconnu(tmp_path: Path):
    mod = _load_mcp()
    case = _toy_case(tmp_path)
    (case / "output/a.md").write_text("# a\n", encoding="utf-8")
    out = mod.case_digest("reprise", files="noter:zz p", case_dir=str(case))
    assert "Note inconnue" in out
    assert "a" in out


def test_case_digest_noter_point_tiret(tmp_path: Path):
    mod = _load_mcp()
    case = _toy_case(tmp_path)
    (case / "output/toto.md").write_text("# t\n", encoding="utf-8")
    (case / "output/reprise").mkdir(parents=True)
    (case / "output/reprise/toto.md").write_text(
        "Livrable : output/toto.md\nStatut : en cours\n\nEn attente :\n\nProchaine étape : x\n",
        encoding="utf-8",
    )
    out = mod.case_digest("reprise", files="noter:toto -x en tete", case_dir=str(case))
    assert "Noté" in out
    assert "-x en tete" in (case / "output/reprise/toto.md").read_text(encoding="utf-8")


def test_case_digest_verifier_et_liste_inchanges(tmp_path: Path):
    mod = _load_mcp()
    case = _toy_case(tmp_path)
    (case / "output/toto.md").write_text("## A\n", encoding="utf-8")
    (case / "output/reprise").mkdir(parents=True)
    (case / "output/reprise/toto.md").write_text(
        "Livrable : output/toto.md\nStatut : en cours\n\nSections :\n- [x] A\n\n"
        "En attente :\n\nProchaine étape : x\n",
        encoding="utf-8",
    )
    mod.case_digest("reprise", files="noter:toto point ouvert", case_dir=str(case))
    listed = mod.case_digest("reprise", files="liste", case_dir=str(case))
    assert "En attente A1" in listed
    ver = mod.case_digest("reprise", files="verifier:toto", case_dir=str(case))
    assert "ÉCART : point en attente non traité" in ver
