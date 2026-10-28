"""case_dir reste sous le dossier ouvert quand le serveur MCP tourne."""
from __future__ import annotations

import importlib.util
import inspect
import os
import sys
from pathlib import Path

import pytest

HOME = Path(__file__).resolve().parent.parent
SOURCE = HOME / "mcp" / "agent_lab_doc.py"


def _load():
    spec = importlib.util.spec_from_file_location("agent_lab_doc_case_root", SOURCE)
    mod = importlib.util.module_from_spec(spec)
    assert spec and spec.loader
    sys.modules["agent_lab_doc_case_root"] = mod
    spec.loader.exec_module(mod)
    return mod


def _arm(mod, root: Path):
    mod.ENFORCE_CASE_ROOT = True
    mod.CASE_ROOT = root.resolve()


def test_import_laisse_le_controle_eteint(tmp_path: Path):
    mod = _load()
    assert mod.ENFORCE_CASE_ROOT is False
    assert mod.resolve_case(str(tmp_path)) == tmp_path.resolve()


def test_vide_et_enfant_restent_dans_le_dossier(tmp_path: Path, monkeypatch):
    affaire = tmp_path / "affaire"
    (affaire / "lot").mkdir(parents=True)
    monkeypatch.chdir(affaire)
    mod = _load()
    _arm(mod, affaire)
    assert mod.resolve_case("") == affaire.resolve()
    assert mod.resolve_case(".") == affaire.resolve()
    assert mod.resolve_case("lot") == (affaire / "lot").resolve()


def test_parent_et_dossier_exterieur_sont_refuses(tmp_path: Path, monkeypatch):
    affaire = tmp_path / "affaire"
    dehors = tmp_path / "dehors"
    affaire.mkdir()
    dehors.mkdir()
    monkeypatch.chdir(affaire)
    mod = _load()
    _arm(mod, affaire)
    with pytest.raises(mod.CaseDirRefused, match="hors du dossier ouvert"):
        mod.resolve_case("..")
    with pytest.raises(mod.CaseDirRefused, match="hors du dossier ouvert"):
        mod.resolve_case(str(dehors))
    with pytest.raises(mod.CaseDirRefused, match="hors du dossier ouvert"):
        mod.resolve_case(str(affaire / "lot" / ".." / ".." / "dehors"))


def test_tool_renvoie_le_refus_sans_toucher_au_disque(tmp_path: Path):
    affaire = tmp_path / "affaire"
    dehors = tmp_path / "dehors"
    affaire.mkdir()
    dehors.mkdir()
    mod = _load()
    _arm(mod, affaire)
    text = mod.doc_inventory(case_dir=str(dehors))
    assert text.startswith("case_dir hors du dossier ouvert")
    assert "Laisse case_dir vide." in text
    assert not (dehors / "extracts").exists()
    assert not (dehors / "sources").exists()


def test_schema_des_tools_garde_case_dir():
    mod = _load()
    assert "case_dir" in inspect.signature(mod.doc_inventory).parameters
    tools = {tool.name: tool for tool in mod.server._tool_manager.list_tools()}
    assert len(tools) == 28
    for name, tool in tools.items():
        assert "case_dir" in tool.parameters.get("properties", {}), name


def test_lien_qui_sort_est_refuse(tmp_path: Path):
    affaire = tmp_path / "affaire"
    dehors = tmp_path / "dehors"
    affaire.mkdir()
    dehors.mkdir()
    lien = affaire / "sortie"
    try:
        lien.symlink_to(dehors, target_is_directory=True)
    except OSError:
        pytest.skip("symlink refuse par le systeme")
    mod = _load()
    _arm(mod, affaire)
    with pytest.raises(mod.CaseDirRefused, match="hors du dossier ouvert"):
        mod.resolve_case(str(lien))


@pytest.mark.skipif(os.name != "nt", reason="casse NTFS")
def test_casse_windows_reste_acceptee(tmp_path: Path):
    affaire = tmp_path / "Affaire"
    affaire.mkdir()
    mod = _load()
    _arm(mod, affaire)
    assert mod.resolve_case(str(affaire).swapcase()) == affaire.resolve()


def test_le_serveur_allume_le_controle():
    text = SOURCE.read_text(encoding="utf-8")
    main = text.split('if __name__ == "__main__":', 1)[1]
    assert "ENFORCE_CASE_ROOT = True" in main
    assert "CASE_ROOT = Path.cwd().resolve()" in main
