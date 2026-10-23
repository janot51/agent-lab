"""Façade tools/ : affaire, copie, extract en sous-processus, journal."""
from __future__ import annotations

import os
from pathlib import Path

import pytest

TOOLS = Path(__file__).resolve().parent.parent / "tools"
import sys

sys.path.insert(0, str(TOOLS))

import agentlab_cli as cli  # noqa: E402


@pytest.fixture(autouse=True)
def isolate_log(tmp_path: Path, monkeypatch):
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path / "appdata"))
    monkeypatch.setenv("AGENTLAB_NO_PAUSE", "1")


def make_case(tmp_path: Path) -> Path:
    for name in cli.CASE_DIRS:
        (tmp_path / name).mkdir(parents=True, exist_ok=True)
    return tmp_path


def test_find_case_walks_up(tmp_path: Path):
    case = make_case(tmp_path / "affaire")
    nested = case / "sources" / "lot"
    nested.mkdir(parents=True)
    assert cli.find_case(nested) == case.resolve()


def test_add_builds_extract_command(tmp_path: Path, monkeypatch):
    case = make_case(tmp_path)
    outside = tmp_path / "piece.pdf"
    outside.write_bytes(b"%PDF-1.4 unique payload for extract test")

    calls: list[tuple[list[str], str]] = []

    class FakeProc:
        returncode = 0
        stdout = "ok"
        stderr = ""

    def fake_runner(args, cwd):
        calls.append((args, cwd))
        md = Path(cwd) / "extracts" / "piece.pdf.md"
        md.write_text("texte extrait\n", encoding="utf-8")
        return FakeProc()

    code, message = cli.add([outside], case=case, runner=fake_runner)
    assert code == 0
    assert (case / "sources" / "piece.pdf").is_file()
    assert calls
    args, cwd = calls[0]
    assert cwd == str(case)
    assert "extract.py" in args[1]
    assert args[2:6] == ["--file", "sources/piece.pdf", "--in", "sources"]
    assert "Extraction réussie" in message
    assert "code 0" not in message
    assert "extracts" in message and "piece.pdf.md" in message


def test_add_code_zero_without_text_is_not_success(tmp_path: Path):
    """Code 0 et « lourds », ou markdown absent : pas une extraction réussie."""
    case = make_case(tmp_path / "sans-texte")
    outside = tmp_path / "piece.pdf"
    outside.write_bytes(b"%PDF-1.4 sans extrait")

    class Silent:
        returncode = 0
        stdout = "ok"
        stderr = ""

    code, message = cli.add([outside], case=case, runner=lambda _args, cwd: Silent())
    assert code != 0
    assert "Extraction réussie" not in message
    assert "piece.pdf.md" not in message
    assert "n'a pas produit de texte" in message

    loud = make_case(tmp_path / "lourd")
    other = tmp_path / "lourd.pdf"
    other.write_bytes(b"%PDF-1.4 lourd")

    class Heavy:
        returncode = 0
        stdout = (
            "WARNING MuPDF error: format error: No default Layer config\n"
            "INFO    lourds : 1\n"
            "WARNING reponse illisible : lourd.pdf\n"
        )
        stderr = ""

    def write_stale(_args, cwd):
        md = Path(cwd) / "extracts" / "lourd.pdf.md"
        md.write_text("ancien texte\n", encoding="utf-8")
        return Heavy()

    code, message = cli.add([other], case=loud, runner=write_stale)
    assert code != 0
    assert "Extraction réussie" not in message
    assert "n'a pas produit de texte" in message
    assert "MuPDF error" in message
    assert "lourds" in message
    assert "reponse illisible" in message


def test_duplicate_sha_skips_copy(tmp_path: Path):
    case = make_case(tmp_path)
    payload = b"same bytes"
    (case / "sources" / "a.pdf").write_bytes(payload)
    incoming = tmp_path / "b.pdf"
    incoming.write_bytes(payload)
    code, message = cli.add([incoming], case=case)
    assert code == 0
    assert "doublon" in message
    assert not (case / "sources" / "b.pdf").exists()


def test_name_collision_refused(tmp_path: Path):
    case = make_case(tmp_path)
    (case / "sources" / "doc.pdf").write_bytes(b"one")
    other = tmp_path / "doc.pdf"
    other.write_bytes(b"two")
    code, message = cli.add([other], case=case)
    assert code == 5
    assert "refuse" in message


def test_report_shows_text_without_shell(monkeypatch, capsys):
    import subprocess

    import agentlab_add as add_mod

    evil = 'piece"$(whoami)'

    def fail_shell(*_args, **_kwargs):
        raise AssertionError("le résumé ne doit pas passer par un shell")

    monkeypatch.setattr(subprocess, "run", fail_shell)
    add_mod.notify_windows(f"statut {evil}")
    assert evil in capsys.readouterr().out


def test_pick_case_filters_then_number(tmp_path: Path, monkeypatch):
    import agentlab_add as add_mod

    project = tmp_path / "XIFU"
    one = project / "sujets" / "I2C"
    two = project / "activites" / "SRR"
    answers = iter(["srr", "1"])
    monkeypatch.setattr("builtins.input", lambda _prompt="": next(answers))
    monkeypatch.delenv("AGENTLAB_NO_PAUSE", raising=False)
    assert add_mod.pick_case([one, two], project, one) == two


def test_pick_case_enter_keeps_last(tmp_path: Path, monkeypatch):
    import agentlab_add as add_mod

    project = tmp_path / "XIFU"
    one = project / "sujets" / "I2C"
    two = project / "activites" / "SRR"
    monkeypatch.setattr("builtins.input", lambda _prompt="": "")
    monkeypatch.delenv("AGENTLAB_NO_PAUSE", raising=False)
    assert add_mod.pick_case([one, two], project, two) == two


def test_list_cases_skips_ignored_remote_and_nested(tmp_path: Path, monkeypatch):
    project = tmp_path / "XIFU"
    (project / ".agent-lab").mkdir(parents=True)
    visible = make_case(project / "activites" / "SRR")
    make_case(project / "_old" / "archive")
    make_case(project / ".git" / "secret")
    nested = make_case(visible / "sources" / "inner")
    remote = make_case(project / "net" / "far")

    def fake_remote(path: Path) -> bool:
        return "net" in path.parts

    monkeypatch.setattr(cli, "is_remote_path", fake_remote)
    found = {item.resolve() for item in cli.list_cases(project)}
    assert visible.resolve() in found
    assert nested.resolve() not in found
    assert remote.resolve() not in found
    assert all("_old" not in item.parts and ".git" not in item.parts for item in found)


def test_find_project_walks_to_agent_lab(tmp_path: Path):
    project = tmp_path / "XIFU"
    (project / ".agent-lab").mkdir(parents=True)
    ref = project / "1.Reference" / "000. ECSS"
    ref.mkdir(parents=True)
    pdf = ref / "spec.pdf"
    pdf.write_bytes(b"%PDF")
    assert cli.find_project(pdf) == project.resolve()
    assert cli.find_case(pdf) is None


def test_order_cases_puts_recent_first(tmp_path: Path, monkeypatch):
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path / "appdata"))
    project = tmp_path / "XIFU"
    (project / ".agent-lab").mkdir(parents=True)
    older = make_case(project / "a-ancienne")
    newer = make_case(project / "z-recente")
    cli.append_log(older, "a.pdf", "extrait", 0)
    cli.append_log(newer, "z.pdf", "extrait", 0)
    ordered = cli.order_cases(cli.list_cases(project), cli.recent_cases())
    assert [item.resolve() for item in ordered] == [newer.resolve(), older.resolve()]


def test_last_case_roundtrip(tmp_path: Path, monkeypatch):
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path / "appdata"))
    project = tmp_path / "XIFU"
    (project / ".agent-lab").mkdir(parents=True)
    case = make_case(project / "SRR")
    assert cli.load_last_case(project) is None
    cli.save_last_case(project, case)
    assert cli.load_last_case(project) == case.resolve()


def test_add_prompts_outside_case(tmp_path: Path, monkeypatch):
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path / "appdata"))
    import agentlab_add as add_mod

    project = tmp_path / "XIFU"
    (project / ".agent-lab").mkdir(parents=True)
    ref = project / "1.Reference"
    ref.mkdir(parents=True)
    pdf = ref / "spec.pdf"
    pdf.write_bytes(b"%PDF-1.4")
    case = make_case(project / "activites" / "SRR")
    seen: dict[str, object] = {}

    def picker(ordered, proj, preselect):
        seen["labels"] = [add_mod.case_label(item, proj) for item in ordered]
        seen["preselect"] = preselect
        return ordered[0]

    monkeypatch.setattr(add_mod, "add", lambda files, case: (0, f"{files[0].name}\textrait\t0"))
    monkeypatch.setattr(add_mod, "notify_windows", lambda *_args, **_kwargs: None)
    code = add_mod.main([str(pdf)], picker=picker)
    assert code == 0
    assert seen["labels"] == [str(Path("activites") / "SRR")]
    assert cli.load_last_case(project) == case.resolve()


def test_add_cancel_notifies(tmp_path: Path, monkeypatch):
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path / "appdata"))
    import agentlab_add as add_mod

    project = tmp_path / "XIFU"
    (project / ".agent-lab").mkdir(parents=True)
    pdf = project / "spec.pdf"
    pdf.write_bytes(b"%PDF")
    make_case(project / "SRR")
    notes: list[str] = []
    monkeypatch.setattr(add_mod, "notify_windows", lambda message, title="agent-lab": notes.append(message))
    code = add_mod.main([str(pdf)], picker=lambda *_args: None)
    assert code == 3
    assert notes[0].startswith("Ajout annulé.")
    assert "Journal" in notes[0]


def test_extract_streams_in_parent_console(tmp_path: Path, monkeypatch, capsys):
    import subprocess

    captured: dict[str, object] = {}

    class FakeStdout:
        def __iter__(self):
            yield "page 1\n"

    class FakeProc:
        stdout = FakeStdout()

        def wait(self):
            return 0

    def fake_popen(args, **kwargs):
        captured["flags"] = kwargs.get("creationflags")
        captured["stdout"] = kwargs.get("stdout")
        return FakeProc()

    monkeypatch.setattr(cli.subprocess, "Popen", fake_popen)
    monkeypatch.setattr(cli.os, "name", "nt")
    code, out = cli.run_extract(tmp_path, "sources/a.pdf")
    assert code == 0
    assert out == "page 1\n"
    assert captured["stdout"] is subprocess.PIPE
    assert int(captured["flags"]) & subprocess.CREATE_NO_WINDOW
    shown = capsys.readouterr().out
    assert "page 1" in shown
    assert "Lecture du document" in shown
    assert "Lecture terminée" in shown


def test_trace_is_not_a_recent_case(tmp_path: Path):
    case = make_case(tmp_path)
    cli.trace("bonjour\nligne deux")
    cli.append_log(case, "a.pdf", "extrait", 0)
    assert cli.recent_cases() == [case.resolve()]
    text = cli.log_file().read_text(encoding="utf-8")
    assert " | bonjour" in text
    assert " | ligne deux" in text


def test_visible_cases_filters_label():
    import agentlab_add as add_mod

    project = Path(r"C:\XIFU")
    one = project / "3.Activites" / "SRR"
    two = project / "2.Sujets" / "I2C"
    found = add_mod.visible_cases([one, two], project, "srr")
    assert found == [one]


def test_add_rewrites_notes_inventory(tmp_path: Path):
    """Une copie neuve réécrit Inventaire et laisse Question et Décisions."""
    case = make_case(tmp_path / "affaire")
    notes = case / "NOTES.md"
    notes.write_text(
        "# NOTES — affaire\n\n"
        "## Question\n\n"
        "Pourquoi la tension chute ?\n\n"
        "## Inventaire\n\n"
        "ancien comptage\n\n"
        "## Décisions\n\n"
        "- garder ce choix\n",
        encoding="utf-8",
    )
    incoming = tmp_path / "releve.txt"
    incoming.write_text("tension 1,2 V\n", encoding="utf-8")

    class FakeProc:
        returncode = 0
        stdout = "ok"
        stderr = ""

    def fake_runner(_args, cwd):
        root = Path(cwd)
        source = root / "sources" / "releve.txt"
        md = root / "extracts" / "releve.txt.md"
        md.parent.mkdir(parents=True, exist_ok=True)
        md.write_text("tension 1,2 V\n", encoding="utf-8")
        meta = root / "extracts" / "releve.txt.meta.json"
        meta.write_text(
            '{"sha256": "%s", "source": "releve.txt"}\n' % cli.sha256_file(source),
            encoding="utf-8",
        )
        return FakeProc()

    code, message = cli.add(
        [incoming], case=case, runner=fake_runner, refresh_inventory=True
    )
    assert code == 0, message
    text = notes.read_text(encoding="utf-8")
    assert "Pourquoi la tension chute ?" in text
    assert "- garder ce choix" in text
    assert "ancien comptage" not in text
    assert "releve.txt" in text
    assert "[DEJA EXTRAIT]" in text
    assert "Ces comptages sont réels" in text
    assert "Inventaire" in message
    question = text.split("## Question", 1)[1].split("## Inventaire", 1)[0]
    decisions = text.split("## Décisions", 1)[1]
    assert "releve.txt" not in question
    assert "releve.txt" not in decisions


def test_add_inventory_failure_keeps_notes(tmp_path: Path, monkeypatch):
    case = make_case(tmp_path / "affaire")
    notes = case / "NOTES.md"
    notes.write_text("## Inventaire\n\nancien comptage\n\n## Décisions\n\n- ok\n", encoding="utf-8")
    incoming = tmp_path / "releve.txt"
    incoming.write_text("texte\n", encoding="utf-8")

    class FakeProc:
        returncode = 0
        stdout = "ok"
        stderr = ""

    def fake_runner(_args, cwd):
        (Path(cwd) / "extracts" / "releve.txt.md").write_text("texte\n", encoding="utf-8")
        return FakeProc()

    monkeypatch.setattr(
        cli,
        "refresh_case_inventory",
        lambda _case: ("Inventaire non mis à jour : sonde muette", False),
    )
    code, message = cli.add(
        [incoming], case=case, runner=fake_runner, refresh_inventory=True
    )
    assert code != 0
    assert "ancien comptage" in notes.read_text(encoding="utf-8")
    assert "sonde muette" in message
    assert "- ok" in notes.read_text(encoding="utf-8")


def test_splice_inventory_inserts_before_decisions():
    text = "# NOTES\n\n## Question\n\nquoi\n\n## Décisions\n\n- a\n"
    merged = cli.splice_markdown_section(text, "## Inventaire", "- un.pdf  [DEJA EXTRAIT]")
    assert merged.index("## Inventaire") < merged.index("## Décisions")
    assert "quoi" in merged and "- a" in merged
    assert "un.pdf" in merged


def test_log_under_localappdata(tmp_path: Path, monkeypatch):
    case = make_case(tmp_path)
    log_root = tmp_path / "appdata"
    monkeypatch.setenv("LOCALAPPDATA", str(log_root))
    cli.append_log(case, "f.pdf", "ok", 0)
    log_path = log_root / "agent-lab" / "logs" / "agentlab.log"
    assert log_path.is_file()
    text = log_path.read_text(encoding="utf-8")
    assert "f.pdf" in text and "ok" in text
