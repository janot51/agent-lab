"""Repli Envoyer vers : affaires récentes hors projet."""
from __future__ import annotations

from pathlib import Path

import pytest

TOOLS = Path(__file__).resolve().parent.parent / "tools"
import sys

sys.path.insert(0, str(TOOLS))

import agentlab_add as add_mod  # noqa: E402
import agentlab_cli as cli  # noqa: E402


@pytest.fixture(autouse=True)
def isolate_log(tmp_path: Path, monkeypatch):
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path / "appdata"))
    monkeypatch.setenv("AGENTLAB_NO_PAUSE", "1")


def make_case(tmp_path: Path) -> Path:
    for name in cli.CASE_DIRS:
        (tmp_path / name).mkdir(parents=True, exist_ok=True)
    return tmp_path


def test_outside_project_offers_recent_cases(tmp_path: Path, monkeypatch):
    case = make_case(tmp_path / "affaire-journal")
    cli.append_log(case, "x.pdf", "extrait", 0)
    outside_dir = tmp_path / "hors-projet"
    outside_dir.mkdir()
    fichier = outside_dir / "doc.pdf"
    fichier.write_bytes(b"%PDF")
    seen: dict[str, object] = {}

    def picker(ordered, label_root, preselect):
        seen["ordered"] = [item.resolve() for item in ordered]
        seen["preselect"] = preselect.resolve()
        return ordered[0]

    monkeypatch.setattr(add_mod, "add", lambda files, case: (0, "ok"))
    monkeypatch.setattr(add_mod, "notify_windows", lambda *_args, **_kwargs: None)
    code = add_mod.main([str(fichier)], picker=picker)
    assert code == 0
    assert seen["ordered"][0] == case.resolve()
    assert seen["preselect"] == case.resolve()


def test_outside_project_without_recent_still_returns_3(tmp_path: Path, monkeypatch):
    outside_dir = tmp_path / "hors-projet"
    outside_dir.mkdir()
    fichier = outside_dir / "doc.pdf"
    fichier.write_bytes(b"%PDF")
    notes: list[str] = []
    monkeypatch.setattr(
        add_mod,
        "notify_windows",
        lambda message, title="agent-lab": notes.append(message),
    )
    code = add_mod.main([str(fichier)])
    assert code == 3
    assert notes
    assert "Ce dossier n'est pas dans un projet agent-lab" in notes[0]


def test_outside_project_cancel_returns_3(tmp_path: Path, monkeypatch):
    case = make_case(tmp_path / "affaire-journal")
    cli.append_log(case, "x.pdf", "extrait", 0)
    outside_dir = tmp_path / "hors-projet"
    outside_dir.mkdir()
    fichier = outside_dir / "doc.pdf"
    fichier.write_bytes(b"%PDF")
    notes: list[str] = []
    monkeypatch.setattr(add_mod, "notify_windows", lambda message, title="agent-lab": notes.append(message))
    code = add_mod.main([str(fichier)], picker=lambda *_args: None)
    assert code == 3
    assert notes and notes[0].startswith("Ajout annulé.")
