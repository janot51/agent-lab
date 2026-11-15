"""Index mail local : faux lecteur, pas de PST reel."""
from __future__ import annotations

import json
import os
import re
import sys
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

import pytest

HOME = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(HOME / "scripts"))

from mail import (  # noqa: E402
    MAX_STAGED,
    MailError,
    allowed_pst_paths,
    bound_to_utc,
    archive_year,
    cmd_diagnose,
    cmd_search,
    connect,
    decode_text,
    excerpt_of,
    export_attachment,
    format_search,
    freshness_report,
    preview_href,
    index_paths,
    insert_record,
    message_body,
    make_id,
    mark_indexed,
    search_rows,
    select_pst_paths,
    settle_open_touches,
    stage_message,
    unstage_message,
)


@pytest.fixture
def pst(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    path = tmp_path / "boite.pst"
    path.write_bytes(b"pst")
    monkeypatch.setenv("MAIL_PST", str(path))
    monkeypatch.setenv("MAIL_INDEX_DIR", str(tmp_path / "index"))
    return path.resolve()


def record(pst: Path, **overrides) -> dict:
    subject = overrides.pop("subject", "Point carte EP")
    sent = overrides.pop("sent_utc", "2026-09-26T22:30:00Z")
    sender = overrides.pop("sender_name", "Pierre Martin")
    folder = overrides.pop("folder", "Boite / Inbox")
    message_id = overrides.pop("message_id", "<carte-ep@cnes.fr>")
    body = overrides.pop(
        "body",
        "La carte EP tient 3,2 V sur le banc.\nSuite du message.",
    )
    short, stable = make_id(pst.name, message_id, sent, sender, subject, folder)
    base = {
        "id": short,
        "stable_key": stable,
        "pst": str(pst),
        "pst_name": pst.name,
        "folder": folder,
        "identifier": 7,
        "msg_index": 0,
        "message_id": message_id,
        "sent_utc": sent,
        "sender_name": sender,
        "sender_address": "pierre.martin@cnes.fr",
        "recipients": "Bernard <b@cnes.fr>",
        "subject": subject,
        "body": body,
        "excerpt": excerpt_of(body),
        "attachments": [{"name": "schema.pdf", "size": 1200, "index": 0}],
    }
    base.update(overrides)
    return base


def test_preview_escapes_html(pst: Path, tmp_path: Path):
    conn = connect()
    rec = record(pst, body="voir <script>alert(1)</script>", message_id="<script@cnes.fr>")
    insert_record(conn, rec)
    conn.commit()
    rows = search_rows(conn, "carte", "", "", "", 8, [pst])
    case = tmp_path / "affaire"
    format_search(rows, root=case)
    page = (case / "extracts" / "mail" / "_preview" / f"{rec['id']}.txt").read_text(encoding="utf-8")
    assert "voir <script>alert(1)</script>" in page
    assert "<!DOCTYPE" not in page


def test_paris_civil_day_bounds():
    assert bound_to_utc("2026-09-27") == "2026-09-26T22:00:00Z"
    assert bound_to_utc("2026-01-15") == "2026-01-14T23:00:00Z"


SCOPE_NOW = datetime(2026, 9, 28, 12, tzinfo=ZoneInfo("Europe/Paris"))


def test_allowlist_rejects_past_the_ceiling(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    names = [str(tmp_path / f"{index}.pst") for index in range(17)]
    monkeypatch.setenv("MAIL_PST", ";".join(names))
    monkeypatch.setenv("MAIL_INDEX_DIR", str(tmp_path / "index"))
    with pytest.raises(MailError) as exc:
        allowed_pst_paths()
    assert exc.value.code == 5


def _named_pst_layout(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> dict[str, Path]:
    names = (
        "Archive_2019.pst",
        "Archive_2025.pst",
        "Archive_2026.pst",
        "Courrier-recent.pst",
        "boite.pst",
    )
    layout: dict[str, Path] = {}
    for name in names:
        path = tmp_path / name
        path.write_bytes(name.encode())
        layout[name] = path.resolve()
    monkeypatch.setenv("MAIL_PST", ";".join(str(path) for path in layout.values()))
    monkeypatch.setenv("MAIL_INDEX_DIR", str(tmp_path / "index"))
    return layout


def test_recent_scope_keeps_current_previous_and_hot(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
):
    layout = _named_pst_layout(tmp_path, monkeypatch)
    paths = list(layout.values())
    recent = select_pst_paths(paths, "recent", now=SCOPE_NOW)
    assert [path.name for path in recent] == [
        "Archive_2025.pst",
        "Archive_2026.pst",
        "Courrier-recent.pst",
    ]
    past = select_pst_paths(paths, year="2019", now=SCOPE_NOW)
    assert [path.name for path in past] == ["Archive_2019.pst"]
    current = select_pst_paths(paths, "all", "2026", now=SCOPE_NOW)
    assert [path.name for path in current] == ["Archive_2026.pst", "Courrier-recent.pst"]
    everyone = select_pst_paths(paths, "all", now=SCOPE_NOW)
    assert [path.name for path in everyone] == [path.name for path in paths]
    assert archive_year(tmp_path / "ARCHIVE_2024.PST") == 2024
    report = cmd_diagnose()
    assert "portee recente : Archive_2025.pst, Archive_2026.pst, Courrier-recent.pst" in report


def test_search_skips_a_stale_archive_outside_the_scope(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
):
    layout = _named_pst_layout(tmp_path, monkeypatch)
    conn = connect()
    old = record(
        layout["Archive_2019.pst"],
        message_id="<old@cnes.fr>",
        subject="carte EP 2019",
        body="carte EP ancienne",
        identifier=1,
    )
    current = record(
        layout["Archive_2026.pst"],
        message_id="<now@cnes.fr>",
        subject="carte EP 2026",
        body="carte EP actuelle",
        identifier=2,
    )
    stray = record(
        layout["boite.pst"],
        message_id="<stray@cnes.fr>",
        subject="carte EP boite",
        body="carte EP ailleurs",
        identifier=3,
    )
    for rec, path in (
        (old, layout["Archive_2019.pst"]),
        (current, layout["Archive_2026.pst"]),
        (stray, layout["boite.pst"]),
    ):
        insert_record(conn, rec)
        mark_indexed(conn, path, 1)
    for name in ("Archive_2025.pst", "Courrier-recent.pst"):
        mark_indexed(conn, layout[name], 0)
    conn.commit()
    layout["Archive_2019.pst"].write_bytes(b"changed")
    text = cmd_search("carte EP", "", "", "", "8", now=SCOPE_NOW, root=tmp_path / "affaire")
    assert current["id"] in text
    assert old["id"] not in text
    assert stray["id"] not in text
    assert "INDEX PERIME :" not in text
    assert "Archive_2019.pst" not in text
    assert "Portee recent : Archive_2025.pst, Archive_2026.pst, Courrier-recent.pst" in text
    wide = cmd_search(
        "carte EP", "", "", "", "8", scope="all", now=SCOPE_NOW, root=tmp_path / "affaire"
    )
    assert current["id"] in wide
    assert stray["id"] in wide
    assert old["id"] in wide
    assert "INDEX PERIME : Archive_2019.pst" in wide
    assert "viennent quand meme de SQLite" in wide


def test_search_sender_date_and_excerpt(pst: Path, tmp_path: Path):
    conn = connect()
    today = record(pst)
    later = record(
        pst,
        sent_utc="2026-09-27T22:30:00Z",
        message_id="<autre@cnes.fr>",
        subject="Autre sujet",
        body="Rien a voir.",
        sender_name="Alice",
        sender_address="alice@cnes.fr",
        identifier=8,
    )
    insert_record(conn, today)
    insert_record(conn, later)
    conn.commit()
    rows = search_rows(
        conn,
        "carte EP",
        "pierre",
        "2026-09-27",
        "2026-09-28",
        8,
        [pst],
    )
    assert [row["id"] for row in rows] == [today["id"]]
    assert rows[0]["excerpt"] == "La carte EP tient 3,2 V sur le banc."
    assert "Suite" not in rows[0]["excerpt"]
    case = tmp_path / "affaire"
    text = format_search(rows, root=case)
    assert "un seul hit" in text
    assert today["id"] in text
    found = re.search(r"\]\(([^)]+)\)", text)
    assert found, text
    href = found.group(1)
    assert href == f"extracts/mail/_preview/{today['id']}.txt"
    assert "tool question" not in text
    assert "en repondant dans le chat" in text
    assert "://" not in href
    assert ":" not in href
    assert not href.startswith("/")
    assert f"[{today['subject']}]({href})" in text
    # Meme allowlist que DOMPurify 3.4.13 dans le webview Kilo.
    # C:/ et file: sont retires. Un chemin relatif du workspace passe,
    # et Kilo l'ouvre. Le modele reecrit </C: en <C: : ce href n'a pas de lecteur.
    kept = re.compile(
        r"^(?:(?:(?:f|ht)tps?|mailto|tel|callto|sms|cid|xmpp|matrix):"
        r"|[^a-z]|[a-z+.\-]+(?:[^a-z+.\-:]|$))",
        re.I,
    )
    scheme = re.compile(r"^[a-zA-Z][a-zA-Z0-9+.\-]+:")
    assert kept.match(href)
    assert scheme.match(href) is None
    assert scheme.match("file:")
    assert kept.match("C:/" + href) is None
    assert kept.match("file:///" + href) is None
    disk = case / href
    assert disk.is_file()
    assert "." in disk.name
    page = disk.read_text(encoding="utf-8")
    assert "3,2 V" in page


def test_winter_day_excludes_the_previous_evening(pst: Path):
    conn = connect()
    inside = record(
        pst,
        sent_utc="2026-01-14T23:30:00Z",
        message_id="<hiver@cnes.fr>",
        subject="carte EP hiver",
        body="Carte EP en hiver.",
    )
    outside = record(
        pst,
        sent_utc="2026-01-14T22:30:00Z",
        message_id="<veille@cnes.fr>",
        subject="carte EP veille",
        body="Carte EP la veille.",
        identifier=9,
    )
    insert_record(conn, inside)
    insert_record(conn, outside)
    conn.commit()
    rows = search_rows(conn, "carte", "", "2026-01-15", "2026-01-16", 8, [pst])
    assert [row["id"] for row in rows] == [inside["id"]]


def test_absent_index_is_reported(pst: Path):
    conn = connect()
    report = freshness_report(conn, [pst])
    assert "INDEX ABSENT" in report
    assert "mail.py" in report


def test_stage_is_idempotent_and_capped(pst: Path, tmp_path: Path):
    conn = connect()
    rec = record(pst)
    insert_record(conn, rec)
    mark_indexed(conn, pst, 1)
    conn.commit()
    case = tmp_path / "affaire"
    case.mkdir()
    first = stage_message(conn, case, rec["id"], "memoire")
    assert "Ancre :" in first
    assert "#mail" in first
    second = stage_message(conn, case, rec["id"], "memoire")
    assert "Deja ancre" in second
    staged = list((case / "extracts" / "mail").glob("*.md"))
    assert len(staged) == 1
    text = staged[0].read_text(encoding="utf-8")
    assert "layer: memoire" in text
    assert "schema.pdf" in text
    data = json.loads((case / "extracts" / "mail" / "_index.json").read_text(encoding="utf-8"))
    data["messages"] = [
        {"id": f"pad{i:03d}", "path": "extracts/mail/x.md", "layer": "memoire"}
        for i in range(MAX_STAGED)
    ]
    (case / "extracts" / "mail" / "_index.json").write_text(
        json.dumps(data), encoding="utf-8"
    )
    other = record(pst, message_id="<centieme@cnes.fr>", identifier=99, subject="Encore")
    insert_record(conn, other)
    conn.commit()
    with pytest.raises(MailError) as exc:
        stage_message(conn, case, other["id"], "memoire")
    assert exc.value.code == 5


def test_export_links_the_attachment_and_refuses_before_stage(pst: Path, tmp_path: Path):
    conn = connect()
    rec = record(pst)
    insert_record(conn, rec)
    mark_indexed(conn, pst, 1)
    conn.commit()
    case = tmp_path / "affaire"
    case.mkdir()
    with pytest.raises(MailError) as exc:
        export_attachment(conn, case, rec["id"], "schema.pdf", read_bytes=lambda _r, _a: b"pdf")
    assert exc.value.code == 5
    stage_message(conn, case, rec["id"], "piece")
    out = export_attachment(conn, case, rec["id"], "schema.pdf", read_bytes=lambda _r, _a: b"%PDF")
    assert "sources/" in out
    written = list((case / "sources").glob("*.pdf"))
    assert written and written[0].read_bytes() == b"%PDF"
    staged = next((case / "extracts" / "mail").glob("*.md"))
    assert "fichier: sources/" in staged.read_text(encoding="utf-8")
    again = export_attachment(conn, case, rec["id"], "schema.pdf", read_bytes=lambda _r, _a: b"nope")
    assert "Deja exportee" in again


def test_index_skips_an_unchanged_file(pst: Path):
    conn = connect()
    rec = record(pst)
    opened: list[str] = []

    class Store:
        def open_file(self, path: Path):
            opened.append(path.name)

            class Handle:
                def close(self) -> None:
                    return None

            return Handle()

        def iter_records(self, path: Path):
            yield rec

    summary = index_paths([pst], conn, store=Store())
    assert "1 messages" in summary
    assert freshness_report(conn, [pst]) == ""
    opened.clear()
    again = index_paths([pst], conn, store=Store())
    assert opened == []
    assert "inchange" in again
    left = conn.execute("SELECT COUNT(*) AS n FROM messages").fetchone()["n"]
    assert left == 1


def test_index_prints_each_step(pst: Path, capsys: pytest.CaptureFixture[str]):
    conn = connect()

    class Store:
        def open_file(self, path: Path):
            class Handle:
                def close(self) -> None:
                    return None

            return Handle()

        def iter_records(self, path: Path):
            yield {"_skip": True}
            yield record(pst)

    summary = index_paths([pst], conn, store=Store())
    err = capsys.readouterr().err
    assert "index : 1 fichier(s)" in err
    assert f"index 1/1 {pst.name} : lecture, {pst.stat().st_size} o" in err
    assert f"index {pst.name} : 1 messages, 1 ignores," in err
    assert f"index 1/1 {pst.name} : 1 messages, 1 ignores," in err
    assert "index termine :" in err
    assert "1 messages, 1 ignores," in summary
    capsys.readouterr()
    again = index_paths([pst], conn, store=Store())
    skipped = capsys.readouterr().err
    assert f"index 1/1 {pst.name} : inchange, 1 messages" in skipped
    assert "lecture" not in skipped
    assert "inchange, 1 messages" in again


def test_changed_file_locked_keeps_its_rows(pst: Path):
    conn = connect()
    calls = {"n": 0}

    class Store:
        def open_file(self, path: Path):
            calls["n"] += 1
            if calls["n"] > 1:
                raise MailError(5, f"PST illisible ou verrouille : {path.name}")

            class Handle:
                def close(self) -> None:
                    return None

            return Handle()

        def iter_records(self, path: Path):
            yield record(pst)

    index_paths([pst], conn, store=Store())
    pst.write_bytes(b"pst-changed")
    with pytest.raises(MailError) as exc:
        index_paths([pst], conn, store=Store())
    assert "verrouille" in exc.value.message
    left = conn.execute("SELECT COUNT(*) AS n FROM messages").fetchone()["n"]
    assert left == 1
    assert "INDEX PERIME" in freshness_report(conn, [pst])


def test_index_rereads_only_the_changed_file(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    archive = tmp_path / "archive.pst"
    recent = tmp_path / "recent.pst"
    archive.write_bytes(b"a")
    recent.write_bytes(b"b")
    archive = archive.resolve()
    recent = recent.resolve()
    monkeypatch.setenv("MAIL_PST", f"{archive};{recent}")
    monkeypatch.setenv("MAIL_INDEX_DIR", str(tmp_path / "index"))
    conn = connect()
    walked: list[str] = []

    class Store:
        def open_file(self, path: Path):
            class Handle:
                def close(self) -> None:
                    return None

            return Handle()

        def iter_records(self, path: Path):
            walked.append(path.name)
            yield record(path, message_id=f"<{path.stem}@cnes.fr>", identifier=1)

    index_paths([archive, recent], conn, store=Store())
    walked.clear()
    recent.write_bytes(b"bb")
    summary = index_paths([archive, recent], conn, store=Store())
    assert walked == ["recent.pst"]
    assert "inchange" in summary
    assert "archive.pst" in summary


def test_search_keeps_the_fresh_pst_when_the_other_is_stale(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
):
    archive = tmp_path / "archive.pst"
    recent = tmp_path / "recent.pst"
    archive.write_bytes(b"a")
    recent.write_bytes(b"b")
    archive = archive.resolve()
    recent = recent.resolve()
    monkeypatch.setenv("MAIL_PST", f"{archive};{recent}")
    monkeypatch.setenv("MAIL_INDEX_DIR", str(tmp_path / "index"))
    conn = connect()
    archived = record(
        archive,
        message_id="<archive@cnes.fr>",
        subject="carte EP archive",
        body="carte EP dans l archive",
        identifier=1,
    )
    hot = record(
        recent,
        message_id="<recent@cnes.fr>",
        subject="carte EP recent",
        body="carte EP du jour",
        identifier=2,
    )
    insert_record(conn, archived)
    insert_record(conn, hot)
    mark_indexed(conn, archive, 1)
    mark_indexed(conn, recent, 1)
    conn.commit()
    recent.write_bytes(b"changed")
    text = cmd_search("carte EP", "", "", "", "8", scope="all", root=tmp_path / "affaire")
    assert archived["id"] in text
    assert hot["id"] in text
    assert "INDEX PERIME" in text
    assert "viennent quand meme de SQLite" in text
    assert recent.name in text
    empty = cmd_search("absent-total", "", "", "", "8", scope="all", root=tmp_path / "affaire")
    assert "Aucun hit" in empty
    assert "INDEX PERIME" in empty
    archive.write_bytes(b"also-changed")
    both = cmd_search("carte", "", "", "", "8", scope="all", root=tmp_path / "affaire")
    assert archived["id"] in both
    assert hot["id"] in both
    assert "INDEX PERIME" in both


def test_stage_refuses_the_stale_pst_and_anchors_the_fresh_one(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
):
    archive = tmp_path / "archive.pst"
    recent = tmp_path / "recent.pst"
    archive.write_bytes(b"a")
    recent.write_bytes(b"b")
    archive = archive.resolve()
    recent = recent.resolve()
    monkeypatch.setenv("MAIL_PST", f"{archive};{recent}")
    monkeypatch.setenv("MAIL_INDEX_DIR", str(tmp_path / "index"))
    conn = connect()
    archived = record(archive, message_id="<archive@cnes.fr>", identifier=1)
    hot = record(recent, message_id="<recent@cnes.fr>", identifier=2, subject="Du jour")
    insert_record(conn, archived)
    insert_record(conn, hot)
    mark_indexed(conn, archive, 1)
    mark_indexed(conn, recent, 1)
    conn.commit()
    recent.write_bytes(b"changed")
    case = tmp_path / "affaire"
    case.mkdir()
    anchored_hot = stage_message(conn, case, hot["id"], "memoire")
    assert "Ancre :" in anchored_hot
    assert "INDEX PERIME" in anchored_hot
    assert list((case / "extracts" / "mail").glob("*.md"))
    anchored = stage_message(conn, case, archived["id"], "memoire")
    assert "Ancre :" in anchored
    assert "INDEX PERIME" not in anchored


def test_export_does_not_open_a_stale_pst(pst: Path, tmp_path: Path):
    conn = connect()
    rec = record(pst)
    insert_record(conn, rec)
    mark_indexed(conn, pst, 1)
    conn.commit()
    case = tmp_path / "affaire"
    case.mkdir()
    stage_message(conn, case, rec["id"], "piece")
    pst.write_bytes(b"pst-changed")

    def opened(_row, _attachment):
        raise AssertionError("PST ouvert")

    with pytest.raises(MailError) as exc:
        export_attachment(conn, case, rec["id"], "schema.pdf", read_bytes=opened)
    assert exc.value.code == 5
    assert "INDEX PERIME" in exc.value.message


def test_windows1258_label_is_read_as_cp1252():
    body = "pour régler l’oscillation, ça venait du heat switch.".encode("cp1252")
    raw = (
        b'<html><head><meta http-equiv=Content-Type content="text/html; charset=windows-1258">'
        b"</head><body>"
        + body
        + b"</body></html>"
    )

    class Msg:
        plain_text_body = None
        html_body = raw

    text = message_body(Msg())
    assert "régler" in text
    assert "ça" in text
    assert "\ufffd" not in text


def test_cp1252_bytes_without_charset():
    assert decode_text("réglage".encode("cp1252")) == "réglage"
    assert decode_text("équipe".encode("utf-8")) == "équipe"


def test_force_rereads_an_unchanged_file(pst: Path):
    conn = connect()
    opened: list[str] = []

    class Store:
        def open_file(self, path: Path):
            opened.append(path.name)

            class Handle:
                def close(self) -> None:
                    return None

            return Handle()

        def iter_records(self, path: Path):
            yield record(pst)

    index_paths([pst], conn, store=Store())
    opened.clear()
    index_paths([pst], conn, store=Store(), force=True)
    assert opened == [pst.name]


def test_same_size_and_same_count_is_not_stale(pst: Path):
    conn = connect()
    insert_record(conn, record(pst))
    mark_indexed(conn, pst, 1)
    conn.commit()
    stat = pst.stat()
    os.utime(pst, ns=(stat.st_atime_ns, stat.st_mtime_ns + 5_000_000_000))
    assert "INDEX PERIME" in freshness_report(conn, [pst])

    class Store:
        def count_messages(self, path: Path) -> int:
            return 1

    settle_open_touches(conn, [pst], store=Store())
    assert freshness_report(conn, [pst]) == ""


def test_same_size_but_different_count_stays_stale(pst: Path):
    conn = connect()
    insert_record(conn, record(pst))
    mark_indexed(conn, pst, 1)
    conn.commit()
    stat = pst.stat()
    os.utime(pst, ns=(stat.st_atime_ns, stat.st_mtime_ns + 5_000_000_000))

    class Store:
        def count_messages(self, path: Path) -> int:
            return 2

    settle_open_touches(conn, [pst], store=Store())
    assert "INDEX PERIME" in freshness_report(conn, [pst])


def test_size_change_is_not_treated_as_an_outlook_touch(pst: Path):
    conn = connect()
    insert_record(conn, record(pst))
    mark_indexed(conn, pst, 1)
    conn.commit()
    pst.write_bytes(b"pst-grown")
    called = {"n": 0}

    class Store:
        def count_messages(self, path: Path) -> int:
            called["n"] += 1
            return 1

    settle_open_touches(conn, [pst], store=Store())
    assert called["n"] == 0
    assert "INDEX PERIME" in freshness_report(conn, [pst])


def test_preview_href_stays_relative_when_the_case_path_has_a_space(tmp_path: Path):
    root = tmp_path / "Mes documents"
    dest = root / "extracts" / "mail" / "_preview" / "id.txt"
    dest.parent.mkdir(parents=True)
    dest.write_text("x", encoding="utf-8")
    href = preview_href(dest, root)
    assert href == "extracts/mail/_preview/id.txt"
    assert "://" not in href
    assert "file:" not in href.lower()
    assert ":" not in href
    assert "Mes documents" not in href
    assert not href.startswith("/")


def _staged_case(pst: Path, tmp_path: Path, **overrides):
    conn = connect()
    rec = record(pst, **overrides)
    insert_record(conn, rec)
    mark_indexed(conn, pst, 1)
    conn.commit()
    case = tmp_path / "affaire"
    case.mkdir(exist_ok=True)
    stage_message(conn, case, rec["id"], "memoire")
    return conn, rec, case


def test_unstage_removes_the_anchor_and_allows_a_new_stage(pst: Path, tmp_path: Path):
    conn, rec, case = _staged_case(pst, tmp_path)
    text = unstage_message(case, rec["id"])
    assert text.startswith("Desancre : extracts/mail/")
    assert list((case / "extracts" / "mail").glob("*.md")) == []
    data = json.loads((case / "extracts" / "mail" / "_index.json").read_text(encoding="utf-8"))
    assert data["messages"] == []
    again = stage_message(conn, case, rec["id"], "memoire")
    assert "Ancre :" in again
    assert len(list((case / "extracts" / "mail").glob("*.md"))) == 1


def test_unstage_unknown_id_changes_nothing(tmp_path: Path):
    case = tmp_path / "affaire"
    case.mkdir()
    with pytest.raises(MailError) as exc:
        unstage_message(case, "absent")
    assert exc.value.code == 5
    assert not (case / "extracts" / "mail" / "_index.json").exists()


def test_unstage_deletes_export_extract_and_lists_citations(pst: Path, tmp_path: Path):
    conn, rec, case = _staged_case(pst, tmp_path)
    export_attachment(conn, case, rec["id"], "schema.pdf", read_bytes=lambda _r, _a: b"%PDF")
    written = next((case / "sources").glob("*.pdf"))
    rel = written.relative_to(case).as_posix()
    under = rel[len("sources/") :]
    extract = case / "extracts" / f"{under}.md"
    meta = case / "extracts" / f"{under}.meta.json"
    png = case / "extracts" / f"{under}.p1.png"
    extract.write_text("extrait", encoding="utf-8")
    meta.write_text("{}", encoding="utf-8")
    png.write_bytes(b"png")
    images = case / "sources" / "images"
    images.mkdir()
    (images / "crop.png").write_bytes(b"png")
    (images / "crop.png.meta.json").write_text(
        json.dumps({"kind": "excerpt", "parent": rel}),
        encoding="utf-8",
    )
    mail_rel = next((case / "extracts" / "mail").glob("*.md")).relative_to(case).as_posix()
    notes = case / "NOTES.md"
    notes.write_text(f"voir {mail_rel}#mail\n", encoding="utf-8")
    before = notes.read_text(encoding="utf-8")
    text = unstage_message(case, rec["id"])
    assert not written.exists()
    assert not extract.exists()
    assert not meta.exists()
    assert not png.exists()
    assert (images / "crop.png").is_file()
    assert "sources/images/crop.png" in text
    assert notes.read_text(encoding="utf-8") == before
    assert "Citations restantes : NOTES.md" in text
    assert "ne les reecrit pas" in text


def test_unstage_refuses_an_escaping_path_before_any_delete(pst: Path, tmp_path: Path):
    _conn, rec, case = _staged_case(pst, tmp_path)
    secret = tmp_path / "secret.pdf"
    secret.write_bytes(b"keep")
    index = case / "extracts" / "mail" / "_index.json"
    data = json.loads(index.read_text(encoding="utf-8"))
    data["messages"][0]["attachments"] = [{"name": "x.pdf", "fichier": "../secret.pdf"}]
    index.write_text(json.dumps(data), encoding="utf-8")
    mail_md = next((case / "extracts" / "mail").glob("*.md"))
    with pytest.raises(MailError) as exc:
        unstage_message(case, rec["id"])
    assert exc.value.code == 5
    assert secret.read_bytes() == b"keep"
    assert mail_md.is_file()
    still = json.loads(index.read_text(encoding="utf-8"))
    assert still["messages"][0]["id"] == rec["id"]


def test_unstage_leaves_a_source_shared_with_another_mail(pst: Path, tmp_path: Path):
    conn, rec, case = _staged_case(pst, tmp_path)
    other = record(pst, message_id="<autre@cnes.fr>", identifier=8, subject="Autre")
    insert_record(conn, other)
    conn.commit()
    stage_message(conn, case, other["id"], "memoire")
    export_attachment(conn, case, rec["id"], "schema.pdf", read_bytes=lambda _r, _a: b"%PDF")
    index = case / "extracts" / "mail" / "_index.json"
    data = json.loads(index.read_text(encoding="utf-8"))
    fichier = data["messages"][0]["attachments"][0]["fichier"]
    data["messages"][1]["attachments"] = [{"name": "schema.pdf", "fichier": fichier}]
    index.write_text(json.dumps(data), encoding="utf-8")
    text = unstage_message(case, rec["id"])
    assert (case / fichier).is_file()
    assert f"Laisse : {fichier}" in text
    assert other["id"] in text
    left = json.loads(index.read_text(encoding="utf-8"))
    assert [item["id"] for item in left["messages"]] == [other["id"]]


def test_unstage_clears_the_journal_when_the_file_is_already_gone(pst: Path, tmp_path: Path):
    _conn, rec, case = _staged_case(pst, tmp_path)
    mail_md = next((case / "extracts" / "mail").glob("*.md"))
    mail_md.unlink()
    text = unstage_message(case, rec["id"])
    assert "Deja absent :" in text
    assert "Journal retire." in text
    data = json.loads((case / "extracts" / "mail" / "_index.json").read_text(encoding="utf-8"))
    assert data["messages"] == []


def test_unstage_does_not_open_the_pst(pst: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    import mail as mail_mod

    _conn, rec, case = _staged_case(pst, tmp_path)

    def boom(*_args, **_kwargs):
        raise AssertionError("PST ouvert")

    monkeypatch.setattr(mail_mod, "allowed_pst_paths", boom)
    monkeypatch.setattr(mail_mod, "connect", boom)
    text = unstage_message(case, rec["id"])
    assert "Desancre :" in text


def test_skill_describes_the_designation():
    text = (HOME / "skills" / "mail" / "SKILL.md").read_text(encoding="utf-8")
    assert "Pierre" in text
    assert "carte EP" in text
    assert "Europe/Paris" in text
    assert "Un seul hit" in text
    assert "mail_get" in text
    assert "sans un oui" in text
    assert "Plusieurs hits" in text
    assert "Aucun hit" in text
    assert "n'élargit pas" in text
    assert "16" in text
    assert "dans la réponse du tool" in text
    assert "Tu ne lances pas l'index" in text
    assert "pas à lancer" in text
