"""Lancement du chat Kilo : collage TUI et Console Host."""
from __future__ import annotations

import json
import os
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

TOOLS = Path(__file__).resolve().parent.parent / "tools"
sys.path.insert(0, str(TOOLS))

import agentlab_chat as chat  # noqa: E402
import agentlab_cli as cli  # noqa: E402


@pytest.fixture(autouse=True)
def isolate_home(tmp_path: Path, monkeypatch):
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path / "appdata"))
    monkeypatch.setattr(chat, "kilo_config_path", lambda: tmp_path / "kilo" / "kilo.jsonc")


def make_case(tmp_path: Path) -> Path:
    case = tmp_path / "affaire"
    for name in cli.CASE_DIRS:
        (case / name).mkdir(parents=True)
    return case


def test_launch_kilo_reopens_in_conhost_under_windows_terminal(
    tmp_path: Path, monkeypatch,
):
    kilo = tmp_path / "kilo.exe"
    kilo.write_bytes(b"")
    case = make_case(tmp_path)
    conhost = tmp_path / "conhost.exe"
    conhost.write_bytes(b"")
    monkeypatch.setattr(chat.os, "name", "nt")
    monkeypatch.setattr(chat, "conhost_exe", lambda: conhost)
    seen: list[list[str]] = []

    def fake_popen(args, cwd=None, env=None):
        seen.append(list(args))
        assert cwd == str(case)
        assert env["AGENTLAB_KILO_CONHOST"] == "1"
        assert "WT_SESSION" not in env
        return SimpleNamespace(returncode=0)

    def boom(*_a, **_k):
        raise AssertionError("subprocess.run must not run in the WT tab")

    code = chat.launch_kilo(
        kilo,
        case,
        env={"WT_SESSION": "abc", "SystemRoot": str(tmp_path)},
        runner=boom,
        popen=fake_popen,
    )
    assert code == 0
    assert seen == [[str(conhost), "--", str(kilo), "-c"]]


def test_launch_kilo_stays_in_place_outside_windows_terminal(tmp_path: Path, monkeypatch):
    kilo = tmp_path / "kilo.exe"
    kilo.write_bytes(b"")
    case = make_case(tmp_path)
    monkeypatch.setattr(chat.os, "name", "nt")
    seen: list[list[str]] = []

    def fake_run(args, cwd=None):
        seen.append(list(args))
        assert cwd == str(case)
        return SimpleNamespace(returncode=0)

    def boom(*_a, **_k):
        raise AssertionError("conhost must not start when not in WT")

    code = chat.launch_kilo(
        kilo,
        case,
        env={"AGENTLAB_KILO_CONHOST": "1", "WT_SESSION": "abc"},
        runner=fake_run,
        popen=boom,
    )
    assert code == 0
    assert seen == [[str(kilo), "-c"]]


def test_main_writes_tui_and_launches(tmp_path: Path, monkeypatch):
    case = make_case(tmp_path)
    kilo = tmp_path / "kilo.exe"
    kilo.write_bytes(b"")
    cfg = chat.kilo_config_path()
    cfg.parent.mkdir(parents=True)
    cfg.write_text(
        json.dumps({"mcp": {"lab": {"enabled": True, "command": ["x"]}}}),
        encoding="utf-8",
    )
    monkeypatch.setattr(chat, "find_kilo_exe", lambda: kilo)
    launched: list[tuple[Path, Path]] = []
    monkeypatch.setattr(
        chat,
        "launch_kilo",
        lambda exe, folder: launched.append((exe, folder)) or 0,
    )
    assert chat.main([str(case)]) == 0
    assert launched == [(kilo, case.resolve())]
    tui = json.loads((cfg.parent / "tui.jsonc").read_text(encoding="utf-8"))
    assert "ctrl+shift+v" in tui["keybinds"]["input_paste"]
    assert "shift+insert" in tui["keybinds"]["input_paste"]


def _prepare_main(tmp_path: Path, monkeypatch):
    case = make_case(tmp_path)
    kilo = tmp_path / "kilo.exe"
    kilo.write_bytes(b"")
    cfg = chat.kilo_config_path()
    cfg.parent.mkdir(parents=True, exist_ok=True)
    cfg.write_text(json.dumps({"mcp": {"lab": {"enabled": True, "command": ["x"]}}}), encoding="utf-8")
    monkeypatch.setattr(chat, "find_kilo_exe", lambda: kilo)
    monkeypatch.delenv(chat.FORCER_ENV, raising=False)
    return case


def test_une_seule_eliza_par_affaire(tmp_path: Path, monkeypatch, capsys):
    case = _prepare_main(tmp_path, monkeypatch)
    vus: list[dict | None] = []
    # Pendant que Kilo tourne, le verrou est tenu par ce processus.
    monkeypatch.setattr(chat, "launch_kilo", lambda exe, folder: vus.append(chat.lire_verrou(folder)) or 0)
    assert chat.main([str(case)]) == 0
    assert vus and vus[0]["pid"] == os.getpid()
    assert not chat.verrou_path(case).exists()          # libere a la sortie

    # Une Eliza deja ouverte (processus vivant) : refus, rien n'est lance.
    chat.ecrire_verrou(case.resolve(), os.getpid())
    lances: list[Path] = []
    monkeypatch.setattr(chat, "launch_kilo", lambda exe, folder: lances.append(folder) or 0)
    assert chat.main([str(case / "sources")]) == 6
    assert lances == []
    assert "déjà ouverte" in capsys.readouterr().err

    # Forcer reste possible.
    monkeypatch.setenv(chat.FORCER_ENV, "1")
    assert chat.main([str(case)]) == 0
    assert lances == [case.resolve()]


def test_verrou_d_un_processus_mort_ignore(tmp_path: Path, monkeypatch):
    case = _prepare_main(tmp_path, monkeypatch)
    chat.ecrire_verrou(case.resolve(), 999999)
    monkeypatch.setattr(chat, "processus_vivant", lambda pid: False)
    lances: list[Path] = []
    monkeypatch.setattr(chat, "launch_kilo", lambda exe, folder: lances.append(folder) or 0)
    assert chat.main([str(case)]) == 0
    assert lances == [case.resolve()]


def test_processus_vivant_reel():
    assert chat.processus_vivant(os.getpid())
    assert not chat.processus_vivant(0)


def test_console_host_garde_le_verrou(tmp_path: Path, monkeypatch):
    kilo = tmp_path / "kilo.exe"
    kilo.write_bytes(b"")
    case = make_case(tmp_path)
    conhost = tmp_path / "conhost.exe"
    conhost.write_bytes(b"")
    monkeypatch.setattr(chat.os, "name", "nt")
    monkeypatch.setattr(chat, "conhost_exe", lambda: conhost)
    chat.ecrire_verrou(case, os.getpid())
    chat.launch_kilo(kilo, case, env={"WT_SESSION": "x"}, runner=None,
                     popen=lambda *a, **k: SimpleNamespace(pid=4242))
    chat.liberer_verrou(case, os.getpid())               # ce que fait main a la sortie
    data = json.loads(chat.verrou_path(case).read_text(encoding="utf-8"))
    assert data["pid"] == 4242                            # la fenetre Kilo tient le verrou
