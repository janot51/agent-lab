"""Commande /noter et prompts."""
from __future__ import annotations

import sys
from pathlib import Path

import pytest

HOME = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(HOME / "config"))

import detect_kilo  # noqa: E402


def paragraphe(text: str) -> str:
    lines = text.splitlines()
    start = None
    for i, line in enumerate(lines):
        if line.startswith("Point en attente :"):
            start = i
            break
    assert start is not None, "Point en attente manquant"
    block: list[str] = []
    for line in lines[start:]:
        if not line.strip() and block:
            break
        block.append(line)
    return " ".join(" ".join(block).split())


@pytest.mark.parametrize("lab_single", ("1", "0"))
def test_noter_command(lab_single: str, monkeypatch):
    monkeypatch.setenv("LAB_SINGLE_AGENT", lab_single)
    config, _ = detect_kilo.build_config()
    cmd = config["command"]["noter"]
    assert cmd["agent"] == "eliza"
    assert cmd.get("subtask") is not True
    assert "model" not in cmd
    tpl = cmd["template"]
    assert 'files="noter:$ARGUMENTS"' in tpl
    assert "UNE SEULE FOIS" in tpl
    assert "Je le traite maintenant ou je le garde pour plus tard ?" in tpl
    assert "ARRETE-TOI" in tpl
    assert "todo" in tpl.lower()
    assert "livrable" in tpl
    assert "sans choisir" in tpl
    assert "subtask" not in tpl
    assert "--auto" not in tpl
    assert "kilo run" not in tpl
    assert "question(" not in tpl


def test_noter_prompts_passent_par_le_script():
    for rel in ("agents/chef.md", "agents/eliza.md"):
        text = (HOME / rel).read_text(encoding="utf-8")
        p = paragraphe(text)
        assert 'files="noter:<nom>|<le point>"' in p
        assert "sans `edit`" in p
        assert "Avec `edit`, ajoute" not in p


def test_doc_write_noter():
    flat = " ".join((HOME / "skills/doc-write/SKILL.md").read_text(encoding="utf-8").split())
    assert 'files="noter:<nom>|<point>")' in flat
    assert "/noter <nom> <point>" in flat


def test_usage_documente_noter():
    usage = (HOME / "docs/usage.md").read_text(encoding="utf-8")
    assert "/noter toto revoir les marges du chapitre 3" in usage
    assert "Noté dans output/reprise/toto.md (A1)." in usage
    ref = (HOME / "docs/reference.md").read_text(encoding="utf-8")
    assert "| `/noter` |" in ref


@pytest.mark.parametrize("lab_single", ("1", "0"))
def test_sortie_dossier_ouvre_le_depot(lab_single: str, monkeypatch):
    monkeypatch.setenv("LAB_SINGLE_AGENT", lab_single)
    config, _ = detect_kilo.build_config()
    perm = config["permission"]
    bash = perm["bash"]
    first_key = next(iter(bash))
    assert first_key == "*"
    assert bash[first_key] == "deny"
    ext = perm["external_directory"]
    cles = list(ext)
    depot = detect_kilo.HOME.as_posix() + "/**"
    assert cles[0] == "*"
    assert ext["*"] == "deny"
    assert ext[depot] == "allow"
    assert cles.index("*") < cles.index(depot)
