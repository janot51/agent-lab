"""Prompts et modèle /reprendre — points en attente."""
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


def test_point_en_attente_dans_chef_et_eliza():
    for rel in ("agents/chef.md", "agents/eliza.md"):
        text = (HOME / rel).read_text(encoding="utf-8")
        p = paragraphe(text)
        assert "En attente :" in p
        assert "Statut : en cours" in p
        assert "un point par ligne" in p
        assert "Je le traite maintenant ou je le garde pour plus tard ?" in p
        assert "puis arrête-toi : plus aucun outil dans ce tour" in p
        assert "todo de session" in p
        assert "A<n>" in p
        assert "sans choisir" in p
        assert 'case_digest(kind="reprise", files="verifier:<nom>")' in p
        assert "que sur COHÉRENT" in p


def test_paragraphe_identique():
    chef = paragraphe((HOME / "agents/chef.md").read_text(encoding="utf-8"))
    eliza = paragraphe((HOME / "agents/eliza.md").read_text(encoding="utf-8"))
    assert chef == eliza


def test_doc_write_en_attente():
    skill = (HOME / "skills/doc-write/SKILL.md").read_text(encoding="utf-8")
    assert skill.count("En attente :") >= 2
    flat = " ".join(skill.split())
    assert "Je le traite maintenant ou je le garde pour plus tard ?" in flat
    assert "ligne non indentée" in skill
    assert "une seule ligne" in skill


def test_deliver_ne_touche_pas_en_attente():
    deliver = (HOME / "agents/deliver.md").read_text(encoding="utf-8")
    flat = " ".join(deliver.split())
    assert "Les cases sous « En attente : » ne sont pas des sections" in flat


def test_pas_d_outil_question():
    for rel in (
        "agents/chef.md",
        "agents/eliza.md",
        "skills/doc-write/SKILL.md",
        "agents/deliver.md",
    ):
        text = (HOME / rel).read_text(encoding="utf-8")
        assert "tool `question`" not in text
        assert "outil `question`" not in text
        assert "outil question" not in text


@pytest.mark.parametrize("lab_single", ("1", "0"))
def test_reprendre_template_en_attente(lab_single: str, monkeypatch):
    monkeypatch.setenv("LAB_SINGLE_AGENT", lab_single)
    config, _ = detect_kilo.build_config()
    tpl = config["command"]["reprendre"]["template"]
    assert "En attente A<n>" in tpl
    idx = tpl.index("En attente A<n>")
    after = tpl[idx:]
    assert "tu ne choisis jamais" in after
    assert "ARRETE-TOI" in after
    assert after.index("tu ne choisis jamais") < after.index("sans ligne En attente")
    assert after.index("ARRETE-TOI") < after.index("sans ligne En attente")
    assert "todo" in tpl.lower()


@pytest.mark.parametrize("lab_single", ("1", "0"))
def test_reprendre_ne_force_pas_de_modele(monkeypatch, lab_single: str):
    monkeypatch.setenv("LAB_SINGLE_AGENT", lab_single)
    config, _ = detect_kilo.build_config()
    cmd = config["command"]["reprendre"]
    assert cmd.get("subtask") is not True
    assert "agent" not in cmd
    assert "model" not in cmd
