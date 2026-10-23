"""Raccourcis clavier : candidats d'affaire et assistant Python."""
from __future__ import annotations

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


def test_candidate_cases_priority_order(tmp_path: Path, monkeypatch):
    explicit = make_case(tmp_path / "explicit")
    from_file = make_case(tmp_path / "from-file")
    from_hint = make_case(tmp_path / "from-hint")
    from_env = make_case(tmp_path / "from-env")
    from_log = make_case(tmp_path / "from-log")
    cli.append_log(from_log, "a.pdf", "extrait", 0)
    monkeypatch.setenv("AGENT_LAB_CASE", str(from_env))
    file_in_case = from_file / "sources" / "y.pdf"
    file_in_case.parent.mkdir(parents=True, exist_ok=True)
    file_in_case.write_bytes(b"y")
    ordered = cli.candidate_cases(explicit, [from_hint], [file_in_case], recent_limit=5)
    keys = [p.resolve() for p in ordered]
    assert keys == [
        explicit.resolve(),
        from_file.resolve(),
        from_hint.resolve(),
        from_env.resolve(),
        from_log.resolve(),
    ]


def test_candidate_cases_no_duplicates(tmp_path: Path):
    case = make_case(tmp_path / "unique")
    file_in = case / "sources" / "a.pdf"
    file_in.parent.mkdir(parents=True, exist_ok=True)
    file_in.write_bytes(b"a")
    cli.append_log(case, "a.pdf", "extrait", 0)
    ordered = cli.candidate_cases(case, [case], [file_in], recent_limit=5)
    assert len(ordered) == 1
    assert ordered[0].resolve() == case.resolve()


def test_candidate_cases_ignores_non_case_paths(tmp_path: Path):
    junk = tmp_path / "not-a-case"
    junk.mkdir()
    ordered = cli.candidate_cases(None, [junk], [junk / "file.txt"], recent_limit=5)
    assert ordered == []


def test_candidate_cases_file_outside_case_uses_hint(tmp_path: Path):
    case = make_case(tmp_path / "affaire")
    outside = tmp_path / "downloads" / "doc.pdf"
    outside.parent.mkdir(parents=True)
    outside.write_bytes(b"%PDF")
    ordered = cli.candidate_cases(None, [case], [outside], recent_limit=5)
    assert len(ordered) == 1
    assert ordered[0].resolve() == case.resolve()


def test_candidate_cases_recent_log_is_last_resort(tmp_path: Path):
    case = make_case(tmp_path / "logged")
    cli.trace("ligne de trace sans affaire")
    cli.append_log(case, "z.pdf", "extrait", 0)
    outside = tmp_path / "hors" / "f.pdf"
    outside.parent.mkdir(parents=True)
    outside.write_bytes(b"f")
    ordered = cli.candidate_cases(None, [], [outside], recent_limit=5)
    assert ordered == [case.resolve()]


def test_picker_cases_includes_unlogged_project_case(tmp_path: Path):
    project = tmp_path / "PROJ"
    (project / ".agent-lab").mkdir(parents=True)
    logged = make_case(project / "logged")
    missing = make_case(project / "not-logged")
    cli.append_log(logged, "a.pdf", "ok", 0)
    ordered = cli.picker_cases(None, [], None, [])
    names = {path.name for path in ordered}
    assert "not-logged" in names
    assert "logged" in names


import agentlab_ahk as ahk  # noqa: E402


def _handoff(
    active: str | Path | None = None,
    other: list[str | Path] | None = None,
    items: str = "",
) -> ahk.Handoff:
    active_dir = Path(active) if active else None
    other_dirs = [Path(item) for item in (other or [])]
    return ahk.Handoff(active_dir, other_dirs, items)


def _write_handoff(
    tmp_path: Path,
    hints: list[str] | None = None,
    items: str = "",
    *,
    active: str = "",
    other: list[str] | None = None,
) -> Path:
    if hints is not None:
        active = hints[0] if hints else ""
        other = hints[1:] if len(hints) > 1 else []
    path = ahk.handoff_dir() / "exchange.txt"
    body = f"{ahk.ACTIVE_MARK}\n{active}\n{ahk.OTHER_MARK}\n"
    for line in other or []:
        body += f"{line}\n"
    body += f"{ahk.SEP}\n{items}"
    path.write_text(body, encoding="utf-8")
    return path


def test_read_handoff_splits_hints_and_items(tmp_path: Path):
    path = _write_handoff(tmp_path, ["/a/hint", "/b/hint"], "ligne1\nligne2")
    handoff = ahk.read_handoff(path, keep=True)
    assert handoff.active_dir == Path("/a/hint")
    assert handoff.other_dirs == [Path("/b/hint")]
    assert handoff.items_text == "ligne1\nligne2"


def test_read_handoff_deletes_file_after_read(tmp_path: Path):
    path = _write_handoff(tmp_path, [], "contenu")
    ahk.read_handoff(path)
    assert not path.is_file()


def test_read_handoff_refuses_outside_handoff_dir(tmp_path: Path):
    outside = tmp_path / "outside.txt"
    outside.write_text("x", encoding="utf-8")
    with pytest.raises(ValueError):
        ahk.read_handoff(outside)


def test_read_handoff_keeps_long_add_payload(tmp_path: Path):
    long_paths = "\n".join(f"/tmp/{'a' * 2000}_{i}.pdf" for i in range(3))
    assert len(long_paths) > ahk.MAX_TEXT
    path = _write_handoff(tmp_path, [], long_paths)
    handoff = ahk.read_handoff(path, keep=True)
    assert handoff.items_text == long_paths


def test_do_cite_truncates_long_citation_text(tmp_path: Path, monkeypatch):
    case = make_case(tmp_path / "affaire")
    cite = "z" * (ahk.MAX_TEXT + 100)
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
    import open_source as osrc  # noqa: E402

    seen: list[int] = []

    def fake_parse(raw):
        seen.append(len(raw))
        return None, None

    monkeypatch.setattr(osrc, "parse_cite", fake_parse)
    ahk.do_cite(_handoff(case, items=cite))
    assert seen == [ahk.MAX_TEXT]


def test_handoff_keeps_special_filenames(tmp_path: Path):
    name = "pièce & (1) ; $x %PATH% é.pdf"
    path = _write_handoff(tmp_path, [], name)
    handoff = ahk.read_handoff(path, keep=True)
    assert handoff.items_text == name


def test_add_other_explorer_window_triggers_picker(tmp_path: Path, monkeypatch):
    project = tmp_path / "PROJ"
    (project / ".agent-lab").mkdir(parents=True)
    case_y = make_case(project / "affaireY")
    cli.append_log(case_y, "a.pdf", "ok", 0)
    downloads = tmp_path / "downloads"
    downloads.mkdir()
    fichier = downloads / "doc.pdf"
    fichier.write_bytes(b"x")
    picker_used = []

    def fake_picker(ordered, root, preselect):
        picker_used.append(True)
        return ordered[0]

    monkeypatch.setattr(ahk, "pick_case", fake_picker)
    monkeypatch.setattr(ahk, "add", lambda *args, **kwargs: (0, "ok"))
    code, _ = ahk.do_add(
        _handoff(active=downloads, other=[case_y], items=str(fichier)),
    )
    assert picker_used
    assert code == 0


def test_add_active_explorer_on_case_resolves_without_picker(tmp_path: Path, monkeypatch):
    project = tmp_path / "PROJ"
    (project / ".agent-lab").mkdir(parents=True)
    case = make_case(project / "affaireX")
    ref = project / "reference"
    ref.mkdir()
    fichier = ref / "doc.pdf"
    fichier.write_bytes(b"x")

    def fail_picker(*_args):
        raise AssertionError("picker should not run")

    monkeypatch.setattr(ahk, "pick_case", fail_picker)
    monkeypatch.setattr(ahk, "add", lambda *args, **kwargs: (0, "ok"))
    code, _ = ahk.do_add(_handoff(active=case, other=[project], items=str(fichier)))
    assert code == 0


def test_add_uses_resolved_case_not_file_location(tmp_path: Path, monkeypatch):
    case = make_case(tmp_path / "affaire-cible")
    outside = tmp_path / "downloads" / "doc.pdf"
    outside.parent.mkdir(parents=True)
    outside.write_bytes(b"%PDF-unique")
    calls: list[tuple[list[str], str]] = []

    class FakeProc:
        returncode = 0
        stdout = ""
        stderr = ""

    def fake_runner(args, cwd):
        calls.append((args, cwd))
        md = Path(cwd) / "extracts" / "doc.pdf.md"
        md.write_text("texte\n", encoding="utf-8")
        return FakeProc()

    code, _message = ahk.do_add(_handoff(case, items=str(outside)), runner=fake_runner)
    assert code == 0
    assert (case / "sources" / "doc.pdf").is_file()
    assert calls
    assert calls[0][0][2:6] == ["--file", "sources/doc.pdf", "--in", "sources"]


def test_add_refuses_more_than_max_files(tmp_path: Path):
    case = make_case(tmp_path / "affaire")
    count = ahk.MAX_FILES + 1
    for i in range(count):
        p = tmp_path / f"f{i}.txt"
        p.write_text("x", encoding="utf-8")
    lines = "\n".join(str(tmp_path / f"f{i}.txt") for i in range(count))
    code, message = ahk.do_add(_handoff(case, items=lines))
    assert code == 6
    assert "Trop de fichiers sélectionnés" in message
    assert str(count) in message


def test_add_keeps_many_long_paths_intact(tmp_path: Path, monkeypatch):
    case = make_case(tmp_path / "affaire-cible")
    lines = [f"/tmp/{'d' * 1800}_{i}.pdf" for i in range(3)]
    assert sum(len(line) for line in lines) > ahk.MAX_TEXT
    captured: list[Path] = []

    def fake_add(files, case=None, runner=None, refresh_inventory=None):
        captured.extend(files)
        return 0, str(len(files))

    monkeypatch.setattr(ahk, "_resolve_add_case", lambda *_a: (case, None))
    monkeypatch.setattr(
        ahk,
        "expand_inputs",
        lambda argv: [Path(arg) for arg in argv],
    )
    monkeypatch.setattr(ahk, "add", fake_add)
    code, message = ahk.do_add(_handoff(case, items="\n".join(lines)))
    assert len(captured) == 3
    assert len(str(captured[0])) > 1800
    assert code == 0
    assert message == "3"


def test_add_without_case_returns_3(tmp_path: Path):
    code, message = ahk.do_add(_handoff(items="fichier.pdf"))
    assert code == 3
    assert "Explorateur" in message


def test_add_cancelled_by_picker_returns_message(tmp_path: Path, monkeypatch):
    downloads = tmp_path / "downloads"
    downloads.mkdir()
    fichier = downloads / "doc.pdf"
    fichier.write_bytes(b"x")
    case = make_case(tmp_path / "affaire")
    monkeypatch.setattr(ahk, "picker_cases", lambda *_a: [case])
    monkeypatch.setattr(ahk, "pick_case", lambda *_a: None)
    code, message = ahk.do_add(_handoff(active=downloads, items=str(fichier)))
    assert code == 3
    assert message == "Ajout annulé."


def test_do_chat_without_case_shows_report(tmp_path: Path, monkeypatch):
    calls: list[tuple[str, str]] = []
    monkeypatch.setattr(
        ahk,
        "show_report",
        lambda message, title="agent-lab": calls.append((message, title)),
    )
    code = ahk.do_chat(_handoff())
    assert code == 3
    assert calls
    assert "Explorateur" in calls[0][0]


def test_main_invalid_handoff_cite_shows_box(tmp_path: Path, monkeypatch):
    boxes: list[str] = []
    monkeypatch.setattr(ahk, "show_box", lambda message, title="agent-lab": boxes.append(message))
    code = ahk.main(["cite", "--from-file", str(tmp_path / "missing.txt")])
    assert code == 7
    assert boxes


def test_main_cite_unexpected_error_shows_box(tmp_path: Path, monkeypatch):
    path = _write_handoff(tmp_path, [str(make_case(tmp_path / "a"))], "cite")
    monkeypatch.setattr(ahk, "do_cite", lambda *_a, **_k: (_ for _ in ()).throw(RuntimeError("boom")))
    boxes: list[str] = []
    monkeypatch.setattr(ahk, "show_box", lambda message, title="agent-lab": boxes.append(message))
    code = ahk.main(["cite", "--from-file", str(path)])
    assert code == 1
    assert boxes and "boom" in boxes[0]


def test_add_duplicate_is_reported_not_copied(tmp_path: Path):
    case = make_case(tmp_path / "affaire")
    payload = b"same"
    (case / "sources" / "a.pdf").write_bytes(payload)
    incoming = tmp_path / "b.pdf"
    incoming.write_bytes(payload)
    code, message = ahk.do_add(_handoff(case, items=str(incoming)))
    assert code == 0
    assert "doublon" in message
    assert not (case / "sources" / "b.pdf").exists()


def test_cite_launches_acrobat_with_exact_arguments(tmp_path: Path, monkeypatch):
    import json

    import pymupdf

    case = make_case(tmp_path / "affaire")
    pdf = case / "sources" / "spec.pdf"
    doc = pymupdf.open()
    doc.new_page().insert_text((72, 72), "x")
    doc.save(pdf)
    doc.close()
    (case / "extracts" / "spec.pdf.md").write_text(
        "<!-- page:2 method:native -->\n",
        encoding="utf-8",
    )
    fake_acrobat = tmp_path / "AcroRd32.exe"
    fake_acrobat.write_bytes(b"")
    launched: list[list[str]] = []

    def popen(args):
        launched.append(list(args))

    sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
    import open_source as osrc  # noqa: E402

    monkeypatch.delenv("LAB_SUMATRA", raising=False)
    monkeypatch.setattr(osrc, "sumatra_exe", lambda: None)
    monkeypatch.setattr(osrc, "acrobat_exe", lambda: fake_acrobat)
    code, _ = ahk.do_cite(_handoff(case, items="[extracts/spec.pdf.md#page:2]"), popen=popen)
    assert code == 0
    assert launched == [[str(fake_acrobat), "/n", "/A", "page=2", str(pdf.resolve())]]


def test_cite_launches_sumatra_with_exact_arguments(tmp_path: Path, monkeypatch):
    import pymupdf

    case = make_case(tmp_path / "affaire")
    pdf = case / "sources" / "spec.pdf"
    doc = pymupdf.open()
    doc.new_page().insert_text((72, 72), "x")
    doc.save(pdf)
    doc.close()
    (case / "extracts" / "spec.pdf.md").write_text(
        "<!-- page:2 method:native -->\n",
        encoding="utf-8",
    )
    fake_sumatra = tmp_path / "SumatraPDF.exe"
    fake_sumatra.write_bytes(b"")
    launched: list[list[str]] = []

    def popen(args):
        launched.append(list(args))

    sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
    import open_source as osrc  # noqa: E402

    monkeypatch.setattr(osrc, "sumatra_exe", lambda: fake_sumatra)
    monkeypatch.setattr(osrc, "acrobat_exe", lambda: None)
    code, _ = ahk.do_cite(_handoff(case, items="[extracts/spec.pdf.md#page:2]"), popen=popen)
    assert code == 0
    assert launched == [
        [str(fake_sumatra), "-reuse-instance", "-page", "2", str(pdf.resolve())]
    ]


@pytest.mark.parametrize(
    "cite",
    [
        "[../extracts/a.pdf.md#page:3]",
        "[../extracts/Spec v2.pdf.md#page:3]",
        "extracts/a.pdf.md#page:3",
        r"..\extracts\a.pdf.md#page:3",
        "sources/a.pdf#page:3",
        "voir [extracts/a.pdf.md#page:3] ici",
        "ligne1\n[extracts/a.pdf.md#page:3]\nligne2",
    ],
)
def test_cite_accepts_variants(tmp_path: Path, cite: str, monkeypatch):
    import pymupdf

    case = make_case(tmp_path / "affaire")
    if "Spec v2" in cite:
        pdf = case / "sources" / "Spec v2.pdf"
        doc = pymupdf.open()
        doc.new_page().insert_text((72, 72), "x")
        doc.save(pdf)
        doc.close()
        (case / "extracts" / "Spec v2.pdf.md").write_text(
            "<!-- page:3 method:native -->\n",
            encoding="utf-8",
        )
    else:
        pdf = case / "sources" / "a.pdf"
        doc = pymupdf.open()
        doc.new_page().insert_text((72, 72), "x")
        doc.save(pdf)
        doc.close()
        (case / "extracts" / "a.pdf.md").write_text(
            "<!-- page:3 method:native -->\n",
            encoding="utf-8",
        )
    fake_acrobat = tmp_path / "AcroRd32.exe"
    fake_acrobat.write_bytes(b"")
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
    import open_source as osrc  # noqa: E402

    monkeypatch.setattr(osrc, "sumatra_exe", lambda: None)
    monkeypatch.setattr(osrc, "acrobat_exe", lambda: fake_acrobat)

    def popen(_args):
        return None

    code, _ = ahk.do_cite(_handoff(case, items=cite), popen=popen)
    assert code == 0


def test_cite_rejects_plain_text(tmp_path: Path):
    case = make_case(tmp_path / "affaire")
    code, message = ahk.do_cite(_handoff(case, items="pas une citation"))
    assert code == 2
    assert "non reconnue" in message


def test_cite_rejects_page_zero(tmp_path: Path):
    case = make_case(tmp_path / "affaire")
    code, message = ahk.do_cite(_handoff(case, items="[extracts/a.pdf.md#page:0]"))
    assert code == 2
    assert "invalide" in message


def test_cite_mail_citation_is_not_opened(tmp_path: Path, monkeypatch):
    case = make_case(tmp_path / "affaire")
    launched: list[object] = []

    def popen(args):
        launched.append(args)

    code, _ = ahk.do_cite(_handoff(case, items="[output/note.md#mail]"), popen=popen)
    assert code == 2
    assert not launched


def test_cite_failure_leaves_journal_unchanged(tmp_path: Path, monkeypatch):
    case1 = make_case(tmp_path / "one")
    case2 = make_case(tmp_path / "two")
    case3 = make_case(tmp_path / "three")
    log_path = cli.log_file()
    before = log_path.read_text(encoding="utf-8") if log_path.is_file() else ""
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
    import open_source as osrc  # noqa: E402

    monkeypatch.setattr(osrc, "open_citation", lambda *_a, **_k: (3, "absent"))
    ahk.do_cite(
        _handoff(active=case1, other=[case2, case3], items="[extracts/a.pdf.md#page:1]"),
    )
    after = log_path.read_text(encoding="utf-8") if log_path.is_file() else ""
    assert before == after


def test_cite_refuses_traversal(tmp_path: Path):
    case = make_case(tmp_path / "affaire")
    code, message = ahk.do_cite(_handoff(case, items="[../extracts/x.pdf.md#page:1]"))
    assert code != 0


def test_cite_tries_next_case_when_first_fails(tmp_path: Path, monkeypatch):
    import pymupdf

    case1 = make_case(tmp_path / "one")
    case2 = make_case(tmp_path / "two")
    pdf = case2 / "sources" / "a.pdf"
    doc = pymupdf.open()
    doc.new_page().insert_text((72, 72), "x")
    doc.save(pdf)
    doc.close()
    (case2 / "extracts" / "a.pdf.md").write_text(
        "<!-- page:1 method:native -->\n",
        encoding="utf-8",
    )
    fake_acrobat = tmp_path / "AcroRd32.exe"
    fake_acrobat.write_bytes(b"")
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
    import open_source as osrc  # noqa: E402

    monkeypatch.setattr(osrc, "sumatra_exe", lambda: None)
    monkeypatch.setattr(osrc, "acrobat_exe", lambda: fake_acrobat)
    calls: list[Path] = []

    def popen(_args):
        calls.append(1)

    code, message = ahk.do_cite(_handoff(other=[case1, case2], items="[extracts/a.pdf.md#page:1]"), popen=popen)
    assert code == 0
    assert case2.name in message
    assert len(calls) == 1


def test_cite_message_names_case_and_pdf(tmp_path: Path, monkeypatch):
    import pymupdf

    case = make_case(tmp_path / "MonAffaire")
    pdf = case / "sources" / "a.pdf"
    doc = pymupdf.open()
    doc.new_page().insert_text((72, 72), "x")
    doc.save(pdf)
    doc.close()
    (case / "extracts" / "a.pdf.md").write_text(
        "<!-- page:1 method:native -->\n",
        encoding="utf-8",
    )
    fake_acrobat = tmp_path / "AcroRd32.exe"
    fake_acrobat.write_bytes(b"")
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
    import open_source as osrc  # noqa: E402

    monkeypatch.setattr(osrc, "sumatra_exe", lambda: None)
    monkeypatch.setattr(osrc, "acrobat_exe", lambda: fake_acrobat)
    code, message = ahk.do_cite(_handoff(case, items="[extracts/a.pdf.md#page:1]"), popen=lambda _a: None)
    assert code == 0
    assert "MonAffaire" in message
    assert "a.pdf" in message


def test_chat_logs_case_and_calls_launcher(tmp_path: Path, monkeypatch):
    case = make_case(tmp_path / "affaire-chat")
    seen: list[list[str]] = []

    def fake_main(argv):
        seen.append(list(argv))
        return 0

    import agentlab_chat

    monkeypatch.setattr(agentlab_chat, "main", fake_main)
    code = ahk.do_chat(_handoff(case))
    assert code == 0
    assert seen == [[str(case)]]
    assert cli.recent_cases() == [case.resolve()]
    text = cli.log_file().read_text(encoding="utf-8")
    assert "ahk:chat" in text


def test_chat_without_case_returns_3(tmp_path: Path):
    assert ahk.do_chat(_handoff()) == 3


@pytest.mark.parametrize("exit_code", [3, 4, 5])
def test_chat_agentlab_chat_errors_only_pause(
    tmp_path: Path, monkeypatch, exit_code: int,
):
    case = make_case(tmp_path / "affaire")
    import agentlab_chat

    monkeypatch.setattr(agentlab_chat, "main", lambda _argv: exit_code)
    monkeypatch.setattr(ahk, "_chat_error_in_console", lambda: True)
    pauses: list[str] = []
    reports: list[tuple[str, str]] = []

    monkeypatch.setattr(ahk, "_pause", lambda prompt: pauses.append(prompt) or "")
    monkeypatch.setattr(
        ahk,
        "show_report",
        lambda message, title="agent-lab": reports.append((message, title)),
    )
    code = ahk.do_chat(_handoff(case))
    assert code == exit_code
    assert pauses
    assert not reports


def test_chat_kilo_exit_code_shows_message_not_startup(tmp_path: Path, monkeypatch):
    case = make_case(tmp_path / "affaire")
    import agentlab_chat

    monkeypatch.setattr(agentlab_chat, "main", lambda _argv: 42)
    monkeypatch.setattr(ahk, "_chat_error_in_console", lambda: True)
    reports: list[tuple[str, str]] = []
    monkeypatch.setattr(
        ahk,
        "show_report",
        lambda message, title="agent-lab": reports.append((message, title)),
    )
    code = ahk.do_chat(_handoff(case))
    assert code == 42
    assert reports == [("Kilo s'est terminé avec le code 42.", "agent-lab — chat")]
    assert "n'a pas pu démarrer" not in reports[0][0]


def test_chat_success_is_silent(tmp_path: Path, monkeypatch):
    case = make_case(tmp_path / "affaire")
    import agentlab_chat

    monkeypatch.setattr(agentlab_chat, "main", lambda _argv: 0)
    monkeypatch.setattr(ahk, "_chat_error_in_console", lambda: True)

    def boom(*_a, **_k):
        raise AssertionError("unexpected UI")

    monkeypatch.setattr(ahk, "show_report", boom)
    monkeypatch.setattr(ahk, "_pause", boom)
    assert ahk.do_chat(_handoff(case)) == 0


def test_chat_uses_journal_not_other_explorer_window(tmp_path: Path, monkeypatch):
    project = tmp_path / "PROJ"
    (project / ".agent-lab").mkdir(parents=True)
    case_x = make_case(project / "affaireX")
    case_y = make_case(project / "affaireY")
    cli.append_log(case_y, "a.pdf", "ok", 0)
    seen: list[list[str]] = []

    def fake_main(argv):
        seen.append(list(argv))
        return 0

    import agentlab_chat

    monkeypatch.setattr(agentlab_chat, "main", fake_main)

    def fail_picker(*_args):
        raise AssertionError("picker should not run when journal gives one case")

    monkeypatch.setattr(ahk, "pick_case", fail_picker)
    downloads = tmp_path / "downloads"
    downloads.mkdir()
    code = ahk.do_chat(_handoff(active=downloads, other=[case_x]))
    assert code == 0
    assert seen == [[str(case_y.resolve())]]


def test_show_box_off_windows_writes_stderr(tmp_path: Path, monkeypatch, capsys):
    monkeypatch.setattr(ahk.os, "name", "posix")
    ahk.show_box("hello", title="titre")
    err = capsys.readouterr().err
    assert "hello" in err
    assert "titre" in err


def test_main_add_reports_in_console(tmp_path: Path, monkeypatch):
    case = make_case(tmp_path / "affaire")
    outside = tmp_path / "f.pdf"
    outside.write_bytes(b"%PDF")
    path = _write_handoff(tmp_path, [str(case)], str(outside))
    notes: list[tuple[str, str]] = []
    monkeypatch.setattr(ahk, "notify_windows", lambda message, title="agent-lab": notes.append((message, title)))
    monkeypatch.setattr(ahk, "show_box", lambda *_a, **_k: (_ for _ in ()).throw(AssertionError("show_box")))
    monkeypatch.setattr(
        ahk,
        "add",
        lambda files, case=None, runner=None, refresh_inventory=None: (0, "ok"),
    )
    code = ahk.main(["add", "--from-file", str(path)])
    assert code == 0
    assert notes and notes[0][1] == "agent-lab — ajout"


def test_main_cite_failure_shows_box_not_console(tmp_path: Path, monkeypatch):
    case = make_case(tmp_path / "affaire")
    path = _write_handoff(tmp_path, [str(case)], "pas une citation")
    boxes: list[tuple[str, str]] = []
    monkeypatch.setattr(ahk, "show_box", lambda message, title="agent-lab": boxes.append((message, title)))
    monkeypatch.setattr(ahk, "notify_windows", lambda *_a, **_k: (_ for _ in ()).throw(AssertionError("notify")))
    monkeypatch.setattr(ahk, "show_report", lambda *_a, **_k: (_ for _ in ()).throw(AssertionError("report")))
    code = ahk.main(["cite", "--from-file", str(path)])
    assert code == 2
    assert boxes


def test_main_cite_success_is_silent(tmp_path: Path, monkeypatch):
    case = make_case(tmp_path / "affaire")
    path = _write_handoff(tmp_path, [str(case)], "[extracts/a.pdf.md#page:1]")
    monkeypatch.setattr(ahk, "do_cite", lambda *_a, **_k: (0, "ok"))

    def boom(*_a, **_k):
        raise AssertionError("unexpected UI")

    monkeypatch.setattr(ahk, "show_box", boom)
    monkeypatch.setattr(ahk, "notify_windows", boom)
    monkeypatch.setattr(ahk, "show_report", boom)
    assert ahk.main(["cite", "--from-file", str(path)]) == 0


def test_log_written_outside_case_dirs(tmp_path: Path, monkeypatch):
    case = make_case(tmp_path / "affaire")

    def fake_cite(handoff, explicit=None, popen=None):
        cli.append_log(case, "ahk:cite", "ok", 0)
        return 0, "ok"

    monkeypatch.setattr(ahk, "do_cite", fake_cite)
    monkeypatch.setattr(ahk, "show_box", lambda *_a, **_k: None)
    import agentlab_chat

    monkeypatch.setattr(agentlab_chat, "main", lambda _argv: 0)
    before = {
        name: set((case / name).rglob("*"))
        for name in cli.CASE_DIRS
    }
    path_cite = _write_handoff(tmp_path, [str(case)], "[extracts/a.pdf.md#page:1]")
    ahk.main(["cite", "--from-file", str(path_cite)])
    path_chat = _write_handoff(tmp_path, [str(case)], "")
    ahk.main(["chat", "--from-file", str(path_chat)])
    after = {
        name: set((case / name).rglob("*"))
        for name in cli.CASE_DIRS
    }
    assert before == after


def test_main_unknown_action_exit_2():
    with pytest.raises(SystemExit) as exc:
        ahk.main(["inconnu", "--from-file", "x"])
    assert exc.value.code == 2


def test_helper_source_is_clean():
    text = (TOOLS / "agentlab_ahk.py").read_text(encoding="utf-8")
    forbidden = (
        "shell=True",
        "os.system",
        "eval(",
        "exec(",
        "pymupdf",
        "fitz",
        "pdfplumber",
        "urllib",
        "requests",
        "http://",
        "https://",
        "subprocess",
        "powershell",
    )
    for token in forbidden:
        assert token not in text
