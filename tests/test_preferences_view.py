"""Génération de preferences.md."""
from __future__ import annotations

import hashlib
import json
from pathlib import Path

from scripts.personal_memory.constants import (
    PREFERENCES_CHAR_BUDGET,
    PREFERENCES_MAX_COUNT,
)
from scripts.personal_memory.preferences_view import (
    body_chars,
    count_overflow_after,
    excluded_measure_entries,
    fit_statements,
    overflow_after,
    preferences_refusal,
    preferences_status,
    refresh_if_stale,
    render_preferences,
    selected_preferences,
    set_preferences_power,
    write_preferences_view,
)


def _entry(eid: str, statement: str, **extra) -> dict:
    now = extra.pop("created_at", "2026-11-08T12:00:00+00:00")
    base = {
        "id": eid,
        "kind": "preference",
        "origin": {"mode": "declared", "actor": "user"},
        "statement": statement,
        "epistemic": {"state": "hypothesis", "reason": "test"},
        "created_at": now,
        "updated_at": now,
        "domain": "domaine demo",
        "context_summary": "contexte demo",
        "uncertainty": "medium",
        "evidence": [{"summary": "preuve demo", "independent_of_memory_reuse": True}],
        "retention": {"authorization": "authorized"},
    }
    base.update(extra)
    return base


def _doc(entries: list[dict], *, revision: int = 3) -> dict:
    return {
        "schema_version": 1,
        "profile_id": "person-demo-test",
        "revision": revision,
        "updated_at": "2026-11-08T12:00:00+00:00",
        "entries": entries,
        "deleted_ids": [],
    }


def test_keeps_only_authorized_preferences():
    doc = _doc(
        [
            _entry("pref-ok", "Réponses courtes."),
            _entry("obs-1", "une observation", kind="observation"),
            _entry(
                "pref-c",
                "contestée",
                epistemic={"state": "contested", "reason": "non"},
            ),
            _entry(
                "pref-o",
                "obsolète",
                epistemic={"state": "obsolete", "reason": "non"},
            ),
            _entry("pref-na", "pas autorisée"),
        ]
    )
    doc["entries"][4]["retention"] = {"authorization": "nope"}
    assert selected_preferences(doc) == ["Réponses courtes."]


def test_declared_user_first_then_created_at():
    first = _doc(
        [
            _entry(
                "pref-obs",
                "vue par Eliza",
                origin={"mode": "observed", "actor": "eliza"},
                created_at="2026-01-01T00:00:00+00:00",
            ),
            _entry(
                "pref-late",
                "dite plus tard",
                created_at="2026-06-01T00:00:00+00:00",
            ),
            _entry(
                "pref-early",
                "dite plus tôt",
                created_at="2026-03-01T00:00:00+00:00",
            ),
        ]
    )
    assert selected_preferences(first) == [
        "dite plus tôt",
        "dite plus tard",
        "vue par Eliza",
    ]
    added = _doc(
        first["entries"]
        + [
            _entry(
                "pref-new",
                "toute nouvelle",
                created_at="2026-02-01T00:00:00+00:00",
            )
        ]
    )
    assert selected_preferences(added) == [
        "toute nouvelle",
        "dite plus tôt",
        "dite plus tard",
        "vue par Eliza",
    ]


def test_statement_only_no_id_no_source():
    doc = _doc(
        [
            _entry(
                "pref-secret-id",
                "Dire bonjour.",
                domain="DOMAINE-SECRET",
                context_summary="CONTEXTE-SECRET",
                evidence=[
                    {
                        "summary": "PREUVE-SECRETE-XYZ",
                        "source": "SOURCE-SECRETE",
                        "independent_of_memory_reuse": True,
                    }
                ],
            )
        ]
    )
    text = render_preferences(doc, source_sha256="ab" * 32)
    assert "Dire bonjour." in text
    for hidden in (
        "pref-secret-id",
        "DOMAINE-SECRET",
        "CONTEXTE-SECRET",
        "PREUVE-SECRETE-XYZ",
        "SOURCE-SECRETE",
    ):
        assert hidden not in text


def test_header_mentions_priority_and_scope():
    text = render_preferences(
        _doc([_entry("pref-h", "Tutoyer dans le chat.")]),
        source_sha256="cd" * 32,
    )
    assert "forme et méthode" in text
    assert "zéro persona" in text
    assert "Dans output/, AGENTS.md, et tout livrable client : zéro persona." in text
    assert "Les préférences de ton et de style cèdent" in text
    assert "contradiction de chiffres" in text
    assert "demander avant de figer une valeur" in text
    assert "sans jamais lever une règle de preuve ou de citation" in text
    assert "aucune permission" in text
    assert "pas des faits d'affaire" in text
    assert "tous les agents" in text


def test_empty_when_no_preference():
    assert render_preferences(_doc([]), source_sha256="aa" * 32) == ""
    only_obs = _doc([_entry("obs-1", "vu", kind="observation")])
    assert render_preferences(only_obs, source_sha256="aa" * 32) == ""


def test_affair_path_excluded_from_view():
    doc = _doc(
        [
            _entry("pref-ok", "Réponses courtes."),
            _entry("pref-path", "voir extracts/note.md"),
        ]
    )
    assert selected_preferences(doc) == ["Réponses courtes."]
    text = render_preferences(doc, source_sha256="aa" * 32)
    assert "extracts/note.md" not in text


def test_affair_name_excluded_from_view(monkeypatch, tmp_path: Path):
    from scripts.personal_memory.affair_registry import clear_affair_names_cache

    monkeypatch.setenv("AGENT_LAB_MEMORY_AFFAIR_NAMES", "Orion")
    monkeypatch.delenv("AGENT_LAB_MEMORY_AFFAIR_NAMES_FILE", raising=False)
    monkeypatch.setenv("AGENT_LAB_MEMORY_PROJECT_ROOT", str(tmp_path))
    clear_affair_names_cache()
    doc = _doc(
        [
            _entry("pref-ok", "Réponses courtes."),
            _entry("pref-name", "toujours relire Orion"),
        ]
    )
    assert selected_preferences(doc) == ["Réponses courtes."]
    text = render_preferences(doc, source_sha256="aa" * 32)
    assert "Orion" not in text


def test_secret_excluded_from_view():
    doc = _doc(
        [
            _entry("pref-ok", "Réponses courtes."),
            _entry("pref-sec", "mot de passe : nepasdire"),
        ]
    )
    assert selected_preferences(doc) == ["Réponses courtes."]
    text = render_preferences(doc, source_sha256="aa" * 32)
    assert "nepasdire" not in text


def test_measure_statement_excluded_from_view():
    doc = _doc(
        [
            _entry("pref-ok", "Réponses courtes."),
            _entry("pref-w", "je préfère retenir 1,08 W"),
        ]
    )
    assert selected_preferences(doc) == ["Réponses courtes."]
    assert len(excluded_measure_entries(doc)) == 1
    text = render_preferences(doc, source_sha256="aa" * 32)
    assert "1,08" not in text
    assert "Réponses courtes." in text


def test_newlines_collapsed_and_heading_neutralised():
    doc = _doc(
        [
            _entry("pref-nl", "ligne une\r\nligne deux"),
            _entry("pref-h", "# Titre interdit"),
            _entry("pref-c", "<!-- cache -->"),
            _entry("pref-e", "--> fin"),
        ]
    )
    chosen = selected_preferences(doc)
    assert "ligne une ligne deux" in chosen
    assert "\\# Titre interdit" in chosen
    assert "\\<!-- cache \\-->" in chosen
    assert "\\--> fin" in chosen


def test_comment_marker_escaped_anywhere():
    chosen = selected_preferences(_doc([_entry("pref-mid", "a <!-- b")]))
    assert chosen == ["a \\<!-- b"]


def test_defensive_cut_at_budget_with_notice():
    entries = []
    for i in range(40):
        entries.append(
            _entry(
                f"pref-{i:02d}",
                "x" * 60,
                created_at=f"2026-01-01T00:{i:02d}:00+00:00",
            )
        )
    text = render_preferences(_doc(entries), source_sha256="ab" * 32)
    body = text.split("## Préférences\n\n", 1)[1]
    assert len(body) <= PREFERENCES_CHAR_BUDGET
    assert "Liste coupée :" in body
    assert "préférence(s)" in body
    for line in body.splitlines():
        if line.startswith("- ") and "Liste coupée" not in line:
            assert line[2:] == "x" * 60


def test_count_cap_drops_the_end_of_the_list():
    entries = [
        _entry(
            f"pref-{i:02d}",
            f"phrase {i:02d}",
            created_at=f"2026-04-01T00:{i:02d}:00+00:00",
        )
        for i in range(PREFERENCES_MAX_COUNT + 1)
    ]
    chosen = selected_preferences(_doc(entries))
    kept, cut = fit_statements(chosen)
    assert cut == 1
    assert kept[-1] == f"phrase {PREFERENCES_MAX_COUNT - 1:02d}"
    assert f"phrase {PREFERENCES_MAX_COUNT:02d}" not in kept
    text = render_preferences(_doc(entries), source_sha256="ab" * 32)
    assert f"phrase {PREFERENCES_MAX_COUNT:02d}" not in text
    assert "Liste coupée : 1 préférence(s)" in text


def test_overflow_after_counts_excess():
    long = "m" * 500
    entries = [
        _entry(f"pref-{i}", long, created_at=f"2026-05-0{i}T00:00:00+00:00")
        for i in range(1, 5)
    ]
    doc = _doc(entries)
    assert overflow_after(doc) == body_chars(selected_preferences(doc)) - PREFERENCES_CHAR_BUDGET
    many = _doc([_entry(f"p{i:02d}", f"courte {i}") for i in range(31)])
    assert count_overflow_after(many) == 1


def test_overflow_ignores_shrinking_review():
    long = "m" * 500
    before = _doc(
        [
            _entry(f"pref-{i}", long, created_at=f"2026-05-0{i}T00:00:00+00:00")
            for i in range(1, 5)
        ]
    )
    after = _doc(before["entries"][:-1])
    assert overflow_after(after, before) == 0
    assert count_overflow_after(after, before) == 0


def test_replace_document_warns_without_refusal():
    entries = [_entry(f"pref-{i:02d}", f"phrase {i}") for i in range(PREFERENCES_MAX_COUNT + 2)]
    after = _doc(entries)
    gate = preferences_refusal(
        after,
        _doc([]),
        [{"op": "replace_document", "document": {}}],
    )
    assert gate["refuse"] is False
    assert gate["warn"] is True
    assert gate["excess_count"] == 2


def test_add_over_count_is_refused():
    before_entries = [
        _entry(f"pref-{i:02d}", f"phrase {i}") for i in range(PREFERENCES_MAX_COUNT)
    ]
    before = _doc(before_entries)
    after = _doc(before_entries + [_entry("pref-extra", "une de trop")])
    gate = preferences_refusal(after, before, [{"op": "add"}])
    assert gate["refuse"] is True
    assert gate["excess_count"] == 1
    shrink = preferences_refusal(before, after, [{"op": "delete"}])
    assert shrink["refuse"] is False


def test_write_is_utf8_without_bom_and_atomic(tmp_path: Path):
    doc = _doc([_entry("pref-acc", "Réponses courtes d'abord.")])
    path = write_preferences_view(tmp_path, doc, source_sha256="ab" * 32)
    data = path.read_bytes()
    assert not data.startswith(b"\xef\xbb\xbf")
    assert "Réponses courtes d'abord." in data.decode("utf-8")
    assert not list(tmp_path.glob("*.tmp"))


def test_off_writes_empty_file_and_keeps_it(tmp_path: Path):
    doc = _doc([_entry("pref-1", "Rester bref.")])
    (tmp_path / "preferences.off").write_text("2026-11-15T00:00:00+00:00\n", encoding="utf-8")
    path = write_preferences_view(tmp_path, doc, source_sha256="ab" * 32)
    assert path.is_file()
    assert path.stat().st_size == 0
    assert (tmp_path / "preferences.off").is_file()


def test_status_detects_stale_copy(tmp_path: Path):
    doc = _doc([_entry("pref-1", "Rester bref.")])
    blob = (json.dumps(doc, ensure_ascii=False, indent=2) + "\n").encode("utf-8")
    (tmp_path / "memory.json").write_bytes(blob)
    write_preferences_view(tmp_path, doc, source_sha256=hashlib.sha256(blob).hexdigest())
    assert preferences_status(tmp_path)["state"] == "fresh"
    (tmp_path / "preferences.md").write_text("modifié à la main\n", encoding="utf-8")
    assert preferences_status(tmp_path)["state"] == "stale"
    assert refresh_if_stale(tmp_path) == "stale"
    assert preferences_status(tmp_path)["state"] == "fresh"


def test_fingerprint_matches_memory_json_bytes(tmp_path: Path):
    doc = _doc([_entry("pref-1", "Rester bref.")])
    blob = (json.dumps(doc, ensure_ascii=False, indent=2) + "\n").encode("utf-8")
    (tmp_path / "memory.json").write_bytes(blob)
    sha = hashlib.sha256(blob).hexdigest()
    write_preferences_view(tmp_path, doc, source_sha256=sha)
    text = (tmp_path / "preferences.md").read_text(encoding="utf-8")
    assert f"source-sha256={sha}" in text
    assert preferences_status(tmp_path)["source_sha256"] == sha


def test_off_status_and_power_roundtrip(tmp_path: Path):
    doc = _doc([_entry("pref-1", "Rester bref.")])
    blob = (json.dumps(doc, ensure_ascii=False, indent=2) + "\n").encode("utf-8")
    (tmp_path / "memory.json").write_bytes(blob)
    off = set_preferences_power(tmp_path, on=False)
    assert off["off"] is True
    assert (tmp_path / "preferences.md").stat().st_size == 0
    on = set_preferences_power(tmp_path, on=True)
    assert on["off"] is False
    assert on["state"] == "fresh"
    assert "Rester bref." in (tmp_path / "preferences.md").read_text(encoding="utf-8")
