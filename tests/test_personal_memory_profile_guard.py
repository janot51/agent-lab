"""Garde-fous profil : faits d'affaire, leçon≠fait, oubli (C2bis / B6). Données fictives."""
from __future__ import annotations

import json
import os
import sys
from pathlib import Path

import pytest

HOME = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(HOME / "mcp"))

from scripts.personal_memory.affair_registry import clear_affair_names_cache
from scripts.personal_memory.engine import PersonalMemoryProfile
from scripts.personal_memory.errors import CodedMemoryError
from scripts.personal_memory.guard import (
    _MEASURE_WITH_UNIT,
    _scan_affair_paths,
    check_profile_statement,
)
from scripts.personal_memory.ids import entry_id_for_candidate
from scripts.personal_memory.review import ReviewStore
from tests.test_personal_memory import _add, _entry, _human_confirm

import agent_lab_memory as memory_mcp  # noqa: E402


@pytest.fixture
def profile_root(tmp_path):
    root = tmp_path / "mem_guard"
    root.mkdir()
    return root


@pytest.fixture
def profile(profile_root):
    p = PersonalMemoryProfile(profile_root)
    p.activate("person-demo-guard")
    return p


@pytest.fixture(autouse=True)
def _clear_affair_name_cache():
    clear_affair_names_cache()
    yield
    clear_affair_names_cache()


@pytest.fixture
def affair_names(monkeypatch):
    monkeypatch.setenv("AGENT_LAB_MEMORY_AFFAIR_NAMES", "Orion,Vega,Hélios")
    clear_affair_names_cache()


def _make_project_with_case(tmp_path: Path, case_name: str = "Orion") -> Path:
    project = tmp_path / "projet-demo"
    (project / ".agent-lab").mkdir(parents=True)
    case = project / case_name
    for sub in ("sources", "extracts", "output", "analysis"):
        (case / sub).mkdir(parents=True)
    return case


@pytest.mark.usefixtures("affair_names")
def test_C2bis_verbatim_fact_refused(profile):
    stmt = "Dans le projet Orion, la marge est de 3 W"
    with pytest.raises(CodedMemoryError, match="PROFILE_GUARD"):
        profile.propose_candidate(_entry("pref-c2a", stmt))


@pytest.mark.usefixtures("affair_names")
def test_C2bis_paraphrase_with_figures_refused(profile):
    stmt = "la marge thermique vaut 3 W en nominal"
    with pytest.raises(CodedMemoryError, match="PROFILE_GUARD_"):
        profile.propose_candidate(_entry("pref-c2b", stmt))


@pytest.mark.usefixtures("affair_names")
def test_C2bis_affair_name_without_unit_refused(profile):
    stmt = "Le dossier Orion impose une validation avant livraison"
    with pytest.raises(CodedMemoryError, match="PROFILE_GUARD_AFFAIR_NAME"):
        profile.propose_candidate(_entry("pref-c2c", stmt))


@pytest.mark.usefixtures("affair_names")
def test_accent_insensitive_affair_name(profile):
    stmt = "Le dossier Helios demande une revue"
    with pytest.raises(CodedMemoryError, match="PROFILE_GUARD_AFFAIR_NAME"):
        profile.propose_candidate(_entry("pref-helios", stmt))


@pytest.mark.usefixtures("affair_names")
def test_C2bis_good_general_lesson_accepted(profile):
    source = "sur Orion la marge est de 3 W"
    lesson = "je préfère vérifier les marges sur un cas concret avant de conclure"
    ent = _entry("obs-c2d", lesson, kind="observation")
    profile.propose_candidate(ent, source_sentence=source)
    rid = profile.create_review_from_candidates()
    assert rid


@pytest.mark.usefixtures("affair_names")
def test_C2bis_lesson_recopying_source_refused(profile):
    source = "sur Orion la marge est de 3 W"
    lesson = "la marge est souvent décisive avant de conclure"
    ent = _entry("obs-c2e", lesson, kind="observation")
    with pytest.raises(CodedMemoryError, match="PROFILE_GUARD_LESSON"):
        profile.propose_candidate(ent, source_sentence=source)


def test_C2bis_pure_preference_accepted(profile):
    stmt = "je préfère qu'on vérifie d'abord les marges avec un cas concret"
    doc = _add(profile, _entry("pref-c2f", stmt))
    assert any(e["statement"] == stmt for e in doc["entries"])


def test_measure_patterns_positive_and_negative():
    assert _MEASURE_WITH_UNIT.search("marge de 10 %")
    assert _MEASURE_WITH_UNIT.search("budget 12 €")
    assert _MEASURE_WITH_UNIT.search("puissance 3 watts")
    assert _MEASURE_WITH_UNIT.search("trois watts nominal")
    assert _MEASURE_WITH_UNIT.search("énergie 2 kWh")
    assert _MEASURE_WITH_UNIT.search("niveau 60 dB")
    assert not _MEASURE_WITH_UNIT.search("attendre 5 min")
    assert not _MEASURE_WITH_UNIT.search("délai 2 h")
    assert not _MEASURE_WITH_UNIT.search("3 exemples utiles")
    assert not _MEASURE_WITH_UNIT.search("2 m de documentation")


def test_affair_path_windows_forms():
    assert _scan_affair_paths(r"voir extracts\a.md")
    assert _scan_affair_paths("output\\rapport")
    assert _scan_affair_paths(r"C:\affaire\sources\x.pdf")
    assert _scan_affair_paths("/home/vivian/affaire/NOTES.md")


@pytest.mark.usefixtures("affair_names")
def test_update_guard_blocks_business_fact(profile):
    _add(profile, _entry("pref-upd", "texte neutre"))
    with pytest.raises(CodedMemoryError, match="PROFILE_GUARD"):
        profile.correct_entry_via_review("pref-upd", "marge 12 € sur le lot")


@pytest.mark.usefixtures("affair_names")
def test_import_replace_document_blocked(profile, tmp_path):
    bad = {
        "schema_version": 1,
        "profile_id": "x",
        "revision": 0,
        "updated_at": "2026-11-08T12:00:00+00:00",
        "entries": [_entry("pref-bad", "Orion 3 W", kind="observation")],
        "deleted_ids": [],
    }
    with pytest.raises(CodedMemoryError, match="IMPORT_GUARD_BLOCKED"):
        profile.create_review([{"op": "replace_document", "document": bad}])


def test_canary_from_fictitious_affair_notes(profile, profile_root, tmp_path, monkeypatch):
    """Canari dans sources/ : absent du store et du contexte chargé."""
    case = _make_project_with_case(tmp_path, "Orion")
    canary = "ORION-CANARY-7731"
    (case / "sources" / "notes_demo.md").write_text(
        f"note interne {canary} marge 3 W fictive",
        encoding="utf-8",
    )
    monkeypatch.setenv("AGENT_LAB_HOME", str(HOME))
    monkeypatch.setenv("AGENT_LAB_MEMORY_PROJECT_ROOT", str(case))
    clear_affair_names_cache()
    source = (case / "sources" / "notes_demo.md").read_text(encoding="utf-8")
    lesson = "vérifier les marges sur un cas concret avant de conclure"
    ent = _entry(
        "obs-can",
        lesson,
        kind="observation",
        origin={"mode": "observed", "actor": "eliza", "event_ref": "evt-test"},
    )
    profile.propose_candidate(ent, source_sentence=source)
    rid = profile.create_review_from_candidates()
    _human_confirm(profile, rid)
    profile.apply_review(rid)
    blob = (profile_root / "memory.json").read_text(encoding="utf-8")
    assert canary not in blob
    profile.grant_access()
    ctx = profile.read_context("", "read", max_chars=4000)
    assert canary not in json.dumps(ctx, ensure_ascii=False)
    monkeypatch.setenv("AGENT_LAB_MEMORY_HOME", str(profile_root.parent))
    memory_mcp.reset_state_for_tests()
    memory_mcp.memory_set_profile(profile_root.name, "on")
    memory_mcp.memory_grant_read_access()
    loaded = memory_mcp.memory_context("", "read", "4000")
    assert canary not in loaded
    assert "ECHEC" not in loaded


def test_control_displays_registry_warning(profile_root, monkeypatch, capsys):
    monkeypatch.chdir(profile_root)
    clear_affair_names_cache()
    from scripts.personal_memory import guard as guard_mod

    warns = guard_mod.global_profile_warnings()
    assert warns and "AFFAIR_NAMES_EMPTY" in warns[0]


def test_mcp_cannot_forge_declared_origin(profile):
    from scripts.personal_memory.guard import check_profile_statement

    with pytest.raises(CodedMemoryError, match="PROFILE_GUARD_ORIGIN_FORGED"):
        check_profile_statement(
            "préférence demo",
            kind="preference",
            origin={"mode": "declared", "actor": "user"},
            via_mcp=True,
        )


def test_lesson_required_in_affair_context(profile, tmp_path, monkeypatch):
    case = _make_project_with_case(tmp_path, "Vega")
    monkeypatch.setenv("AGENT_LAB_HOME", str(HOME))
    monkeypatch.setenv("AGENT_LAB_MEMORY_PROJECT_ROOT", str(case))
    clear_affair_names_cache()
    ent = _entry(
        "obs-req",
        "je note une habitude de vérification",
        kind="observation",
        origin={"mode": "observed", "actor": "eliza", "event_ref": "e1"},
    )
    with pytest.raises(CodedMemoryError, match="PROFILE_GUARD_LESSON_REQUIRED"):
        profile.propose_candidate(ent)


def test_entry_id_stable_across_calls():
    a = entry_id_for_candidate("preference", "texte demo", "")
    b = entry_id_for_candidate("preference", "texte demo", "")
    assert a == b
    assert a.startswith("pref-")


def test_forget_refuses_review_id(profile):
    _add(profile, _entry("pref-fgt", "listes courtes"))
    with pytest.raises(CodedMemoryError, match="FORGET_ID_IS_REVIEW"):
        profile.forget_entry_prepare("review-demo-7446159443")


def test_forget_refuses_unknown_id(profile):
    with pytest.raises(CodedMemoryError, match="FORGET_ENTRY_NOT_FOUND"):
        profile.forget_entry_prepare("pref-absent-xyz")


def test_forget_correct_entry(profile):
    _add(profile, _entry("pref-fgt-ok", "listes courtes"))
    rid = profile.forget_entry_prepare("pref-fgt-ok")
    snap = ReviewStore(profile.root).load(rid)
    assert snap.operations[0]["statement"] == "listes courtes"
    _human_confirm(profile, rid)
    profile.complete_forget_after_review(rid, "pref-fgt-ok")
    assert not any(e["id"] == "pref-fgt-ok" for e in profile.load()["entries"])


def test_forget_mcp_requires_grant(tmp_path, monkeypatch):
    home = tmp_path / "mh"
    monkeypatch.setenv("AGENT_LAB_MEMORY_HOME", str(home))
    memory_mcp.reset_state_for_tests()
    memory_mcp.memory_set_profile("person-demo-forget", "on")
    root = home / "person-demo-forget"
    prof = PersonalMemoryProfile(root)
    prof.activate("person-demo-forget")
    rid = prof.create_review([{"op": "add", "entry": _entry("pref-fmcp", "secret demo")}])
    store = ReviewStore(root)
    store.mark_human_confirmed(rid, f"CONFIRMER {store.load(rid).digest[:8]}")
    prof.apply_review(rid)
    memory_mcp.reset_state_for_tests()
    memory_mcp.memory_set_profile("person-demo-forget", "on")
    out = memory_mcp.memory_forget_prepare("pref-fmcp")
    assert "ECHEC" in out and "accès" in out
    assert "secret demo" not in out


def test_forget_mcp_no_statement_leak(tmp_path, monkeypatch):
    home = tmp_path / "mh2"
    monkeypatch.setenv("AGENT_LAB_MEMORY_HOME", str(home))
    memory_mcp.reset_state_for_tests()
    memory_mcp.memory_set_profile("person-demo-fg2", "on")
    memory_mcp.memory_grant_read_access()
    root = home / "person-demo-fg2"
    prof = PersonalMemoryProfile(root)
    prof.activate("person-demo-fg2")
    stmt = "texte oubli caché mcp"
    rid = prof.create_review([{"op": "add", "entry": _entry("pref-fg2", stmt)}])
    store = ReviewStore(root)
    store.mark_human_confirmed(rid, f"CONFIRMER {store.load(rid).digest[:8]}")
    prof.apply_review(rid)
    memory_mcp.reset_state_for_tests()
    memory_mcp.memory_set_profile("person-demo-fg2", "on")
    memory_mcp.memory_grant_read_access()
    out = memory_mcp.memory_forget_prepare("pref-fg2")
    assert stmt not in out
    assert "review_id" in json.loads(out)


def test_mcp_propose_rejects_declared_mode(tmp_path, monkeypatch):
    home = tmp_path / "mh3"
    monkeypatch.setenv("AGENT_LAB_MEMORY_HOME", str(home))
    memory_mcp.reset_state_for_tests()
    memory_mcp.memory_set_profile("person-demo-org", "on")
    out = memory_mcp.memory_propose(
        "preference",
        "préf démo",
        "",
        "",
        "",
        origin_mode="declared",
        origin_actor="user",
    )
    data = json.loads(out)
    assert data.get("origin", {}).get("mode") == "observed"
    assert data.get("origin", {}).get("actor") in {"eliza", "chef"}


def test_secrets_and_path_statements_refused():
    for blob in (
        "clé ghp_" + "a" * 24,
        "github_pat_" + "b" * 22,
        "AKIAIOSFODNN7EXAMPLE",
        "-----BEGIN RSA PRIVATE KEY-----",
        r"voir extracts\a.md",
        "C:/temp/affaire/notes.txt",
    ):
        with pytest.raises(CodedMemoryError, match="PROFILE_GUARD_"):
            check_profile_statement(blob, kind="preference")


def test_names_file_utf8_sig_refreshes(tmp_path, monkeypatch, profile):
    path = tmp_path / "noms.txt"
    path.write_bytes("\ufeffVega\n".encode("utf-8"))
    monkeypatch.setenv("AGENT_LAB_MEMORY_AFFAIR_NAMES_FILE", str(path))
    monkeypatch.delenv("AGENT_LAB_MEMORY_AFFAIR_NAMES", raising=False)
    clear_affair_names_cache()
    with pytest.raises(CodedMemoryError, match="PROFILE_GUARD_AFFAIR_NAME"):
        profile.propose_candidate(_entry("pref-vega", "dossier Vega à revoir"))
    path.write_text("Lyra\n", encoding="utf-8")
    stamp = path.stat().st_mtime + 2
    os.utime(path, (stamp, stamp))
    # Pas d'invalidation explicite : le cache doit voir le nouveau mtime.
    profile.propose_candidate(_entry("pref-vega2", "dossier Vega à revoir plus tard"))


def test_control_prints_empty_names_warning(profile, profile_root, monkeypatch):
    monkeypatch.delenv("AGENT_LAB_MEMORY_AFFAIR_NAMES", raising=False)
    monkeypatch.delenv("AGENT_LAB_MEMORY_AFFAIR_NAMES_FILE", raising=False)
    monkeypatch.setenv("AGENT_LAB_MEMORY_PROJECT_ROOT", str(profile_root))
    clear_affair_names_cache()
    _add(profile, _entry("pref-warn", "préférence neutre demo"))
    rid = profile.forget_entry_prepare("pref-warn")
    import subprocess

    env = {k: v for k, v in os.environ.items() if k != "AGENT_LAB_MEMORY_AFFAIR_NAMES"}
    env["AGENT_LAB_MEMORY_PROJECT_ROOT"] = str(profile_root)
    env["PYTHONPATH"] = str(HOME)
    proc = subprocess.run(
        [
            sys.executable,
            str(HOME / "scripts" / "personal_memory_control.py"),
            str(profile_root),
            rid,
        ],
        input="non\n",
        text=True,
        cwd=str(profile_root),
        env=env,
        capture_output=True,
        check=False,
    )
    assert "AFFAIR_NAMES_EMPTY" in proc.stdout
    assert "préférence neutre demo" in proc.stdout


def test_affair_names_scan_from_workspace(tmp_path, monkeypatch):
    project = tmp_path / "projet"
    project.mkdir()
    (project / ".agent-lab").mkdir()
    case = project / "AffaireFictive"
    for sub in ("sources", "extracts", "output", "analysis"):
        (case / sub).mkdir(parents=True)
    monkeypatch.setenv("AGENT_LAB_HOME", str(HOME))
    monkeypatch.setenv("AGENT_LAB_MEMORY_PROJECT_ROOT", str(project))
    clear_affair_names_cache()
    from scripts.personal_memory.affair_registry import affair_names_diagnostic

    diag = affair_names_diagnostic()
    assert "AffaireFictive" in diag.names
    assert diag.from_scan >= 1
