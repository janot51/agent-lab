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
    _jaccard,
    _scan_affair_paths,
    _word_set,
    check_profile_statement,
)
from scripts.personal_memory.ids import entry_id_for_candidate
from scripts.personal_memory.review import ReviewStore
from tests.test_personal_memory import _add, _entry, _forget, _human_confirm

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
def test_C2bis_paraphrase_with_figures_warned_not_refused(profile):
    """Chiffre sans nom d'affaire : avertissement, pas un refus."""
    from scripts.personal_memory.guard import warnings_for_operations

    stmt = "la marge thermique vaut 3 W en nominal"
    profile.propose_candidate(_entry("pref-c2b", stmt))
    warns = warnings_for_operations(
        [{"op": "add", "entry": {"statement": stmt}}]
    )
    assert any("PROFILE_WARN_MEASURE" in w for w in warns)


@pytest.mark.usefixtures("affair_names")
def test_C2bis_affair_name_without_unit_refused(profile):
    stmt = "Le dossier Orion impose une validation avant livraison"
    with pytest.raises(CodedMemoryError, match="PROFILE_GUARD_AFFAIR_NAME") as caught:
        profile.propose_candidate(_entry("pref-c2c", stmt))
    msg = str(caught.value)
    assert "Orion" in msg
    assert "Vega" not in msg
    assert "Hélios" not in msg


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
    stmt = "je préfère vérifier d'abord les marges avec un cas concret"
    doc = _add(profile, _entry("pref-c2f", stmt))
    assert any(e["statement"] == stmt for e in doc["entries"])


def test_measure_patterns_positive_and_negative():
    for blob in (
        "marge de 10 %",
        "budget 12 €",
        "puissance 3 watts",
        "trois watts nominal",
        "douze watts",
        "12 000 euros",
        "énergie 2 kWh",
        "niveau 60 dB",
        "3W",
        "3V",
        "12V",
        "5mm",
        "5K",
        "0.5W",
        "2A",
        "30s",
        "4 ms",
        "10 mA",
        "2 kV",
        "3 GHz",
        "1 dBm",
        "2 bar",
        "50 Ω",
        "8 Mo",
        "deux volts",
        "cinq ampères",
        "dix secondes",
    ):
        assert _MEASURE_WITH_UNIT.search(blob), blob
    for blob in ("attendre 5 min", "délai 2 h", "3 exemples utiles", "2 m de documentation"):
        assert not _MEASURE_WITH_UNIT.search(blob), blob


def test_affair_path_windows_forms():
    assert _scan_affair_paths(r"voir extracts\a.md")
    assert _scan_affair_paths("output\\rapport")
    assert _scan_affair_paths(r"C:\affaire\sources\x.pdf")
    assert _scan_affair_paths("/home/vivian/affaire/NOTES.md")


@pytest.mark.usefixtures("affair_names")
def test_update_guard_blocks_named_fact(profile):
    _add(profile, _entry("pref-upd", "texte neutre"))
    with pytest.raises(CodedMemoryError, match="PROFILE_GUARD"):
        profile.correct_entry_via_review("pref-upd", "marge Orion de 12 €")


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
    prof.apply_review(rid, from_declare=True)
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
    prof.apply_review(rid, from_declare=True)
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
        source_sentence="méthode de travail générale",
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
        "mot de passe : demo",
        "token=abcd",
        "xoxb-1234567890-demo",
        "glpat-abcdef123456",
        "AIzaSyDemoKey0000",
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
    pytest.importorskip("termios")
    monkeypatch.delenv("AGENT_LAB_MEMORY_AFFAIR_NAMES", raising=False)
    monkeypatch.delenv("AGENT_LAB_MEMORY_AFFAIR_NAMES_FILE", raising=False)
    monkeypatch.setenv("AGENT_LAB_MEMORY_PROJECT_ROOT", str(profile_root))
    clear_affair_names_cache()
    _add(profile, _entry("pref-warn", "préférence neutre demo"))
    rid = profile.forget_entry_prepare("pref-warn")
    import subprocess

    env = {k: v for k, v in os.environ.items() if k != "AGENT_LAB_MEMORY_AFFAIR_NAMES"}
    env["AGENT_LAB_MEMORY_PROJECT_ROOT"] = str(profile_root)
    env["AGENT_LAB_MEMORY_ADVISOR"] = "0"
    env["PYTHONPATH"] = str(HOME)
    import pty

    master, slave = pty.openpty()
    proc = subprocess.Popen(
        [
            sys.executable,
            str(HOME / "scripts" / "personal_memory_control.py"),
            str(profile_root),
            rid,
        ],
        stdin=slave,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        cwd=str(profile_root),
        env=env,
    )
    os.close(slave)
    os.write(master, b"non\n")
    out, err = proc.communicate(timeout=20)
    os.close(master)
    assert proc.returncode == 2, err.decode()
    text = out.decode()
    assert text.count("AFFAIR_NAMES_EMPTY") == 1
    assert "préférence neutre demo" in text


def test_mcp_blind_refuses_measure_human_keeps_warning(profile, tmp_path, monkeypatch):
    """Hors projet ou registre vide : le MCP refuse la mesure ; l'humain est averti."""
    from scripts.personal_memory.guard import warnings_for_operations

    monkeypatch.delenv("AGENT_LAB_MEMORY_AFFAIR_NAMES", raising=False)
    monkeypatch.delenv("AGENT_LAB_MEMORY_AFFAIR_NAMES_FILE", raising=False)
    monkeypatch.setenv("AGENT_LAB_MEMORY_PROJECT_ROOT", str(tmp_path))
    monkeypatch.setenv("AGENT_LAB_HOME", str(HOME))
    clear_affair_names_cache()
    home = tmp_path / "mh-blind"
    monkeypatch.setenv("AGENT_LAB_MEMORY_HOME", str(home))
    memory_mcp.reset_state_for_tests()
    memory_mcp.memory_set_profile("person-demo-blind", "on")
    fact = "Dans le projet Orion, la marge est de 3 W"
    out = memory_mcp.memory_propose("observation", fact, "", "demo", "")
    assert "ECHEC" in out and "PROFILE_GUARD" in out
    bare = memory_mcp.memory_propose(
        "preference", "je préfère des listes courtes", "", "demo", ""
    )
    assert "PROFILE_GUARD_LESSON_REQUIRED" in bare
    ent = _entry(
        "pref-humain",
        fact,
        origin={"mode": "declared", "actor": "user", "event_ref": "evt-humain"},
    )
    profile.propose_candidate(ent)
    warns = warnings_for_operations([{"op": "add", "entry": {"statement": fact}}])
    assert any("PROFILE_WARN_MEASURE" in w for w in warns)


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
    assert "affair_names_project_root" not in diag.as_dict()
    blob = json.dumps(diag.as_dict())
    assert str(project) not in blob


@pytest.mark.usefixtures("affair_names")
def test_personal_measure_is_warning_only(profile):
    for stmt in (
        "je veux 80 % de couverture de tests",
        "budget perso 50 €",
        "café à 60 °C",
        "je cite les sources/références",
    ):
        profile.propose_candidate(_entry("pref-soft", stmt))
        profile._candidates.clear()
    with pytest.raises(CodedMemoryError, match="PROFILE_GUARD_AFFAIR_PATH"):
        profile.propose_candidate(_entry("pref-path", "voir sources/note.md"))


@pytest.mark.usefixtures("affair_names")
def test_entry_id_fact_refused(tmp_path, monkeypatch):
    home = tmp_path / "mh-id"
    monkeypatch.setenv("AGENT_LAB_MEMORY_HOME", str(home))
    memory_mcp.reset_state_for_tests()
    memory_mcp.memory_set_profile("person-demo-id", "on")
    out = memory_mcp.memory_propose(
        "preference",
        "je préfère des listes",
        "pref-orion-marge-3W",
        "demo",
        "",
    )
    assert "ECHEC" in out and "PROFILE_GUARD" in out
    status = memory_mcp.memory_status()
    assert "pref-orion-marge-3W" not in status
    assert "3W" not in status


@pytest.mark.usefixtures("affair_names")
def test_name_plural_dotless_and_zero(profile):
    with pytest.raises(CodedMemoryError, match="PROFILE_GUARD_AFFAIR_NAME"):
        profile.propose_candidate(_entry("pref-pl", "les Orions avancent"))
    with pytest.raises(CodedMemoryError, match="PROFILE_GUARD_AFFAIR_NAME"):
        profile.propose_candidate(_entry("pref-dot", "dossier Orıon ouvert"))
    with pytest.raises(CodedMemoryError, match="PROFILE_GUARD_AFFAIR_NAME"):
        profile.propose_candidate(_entry("pref-zero", "projet 0rion en pause"))


def test_lesson_required_for_preference_under_project(profile, tmp_path, monkeypatch):
    project = tmp_path / "proj-lecon"
    project.mkdir()
    (project / ".agent-lab").mkdir()
    monkeypatch.setenv("AGENT_LAB_HOME", str(HOME))
    monkeypatch.setenv("AGENT_LAB_MEMORY_PROJECT_ROOT", str(project))
    clear_affair_names_cache()
    ent = _entry("pref-lecon", "je préfère des listes courtes")
    with pytest.raises(CodedMemoryError, match="PROFILE_GUARD_LESSON_REQUIRED"):
        profile.propose_candidate(ent)
    bare = _entry("pref-bare", "je préfère des listes courtes")
    bare.pop("origin")
    with pytest.raises(CodedMemoryError, match="PROFILE_GUARD_LESSON_REQUIRED"):
        profile.propose_candidate(bare)
    declared = _entry(
        "pref-dec",
        "je préfère des listes courtes",
        origin={"mode": "declared", "actor": "user"},
    )
    with pytest.raises(CodedMemoryError, match="PROFILE_GUARD_LESSON_REQUIRED"):
        profile.propose_candidate(declared)


@pytest.mark.usefixtures("affair_names")
def test_contest_and_evidence_guard(profile):
    _add(profile, _entry("pref-ct", "texte neutre"))
    with pytest.raises(CodedMemoryError, match="PROFILE_GUARD"):
        profile.contest_entry("pref-ct", "mot de passe : secret-demo")
    bad = _entry("pref-ev", "texte neutre")
    bad["evidence"] = [{"summary": "token=abcd-demo", "independent_of_memory_reuse": True}]
    with pytest.raises(CodedMemoryError, match="IMPORT_GUARD_BLOCKED"):
        profile.create_review([{"op": "replace_document", "document": {
            "schema_version": 1,
            "profile_id": "x",
            "revision": 0,
            "updated_at": "2026-11-08T12:00:00+00:00",
            "entries": [bad],
            "deleted_ids": [],
        }}])
    soft = _entry("pref-ok80", "je veux 80 % de couverture de tests")
    profile.create_review([{"op": "replace_document", "document": {
        "schema_version": 1,
        "profile_id": "x",
        "revision": 0,
        "updated_at": "2026-11-08T12:00:00+00:00",
        "entries": [soft],
        "deleted_ids": [],
    }}])


def test_names_cache_follows_env_and_new_case(tmp_path, monkeypatch):
    from scripts.personal_memory.affair_registry import (
        affair_names_diagnostic,
        known_affair_name_tokens,
    )

    project = tmp_path / "proj-cache"
    project.mkdir()
    (project / ".agent-lab").mkdir()
    monkeypatch.setenv("AGENT_LAB_HOME", str(HOME))
    monkeypatch.setenv("AGENT_LAB_MEMORY_PROJECT_ROOT", str(project))
    monkeypatch.setenv("AGENT_LAB_MEMORY_AFFAIR_NAMES", "Vega")
    clear_affair_names_cache()
    assert "Vega" in known_affair_name_tokens()
    monkeypatch.setenv("AGENT_LAB_MEMORY_AFFAIR_NAMES", "Orion")
    assert known_affair_name_tokens() == affair_names_diagnostic().names
    assert "Orion" in known_affair_name_tokens()
    case = project / "Lyra"
    for sub in ("sources", "extracts", "output", "analysis"):
        (case / sub).mkdir(parents=True)
    assert "Lyra" in known_affair_name_tokens()
    assert "Lyra" in affair_names_diagnostic().names


def test_paths_separators_units_and_https(profile):
    """Chemins relatifs, absolus et unités ; une URL https banale passe."""
    refused = (
        r"voir ..\extracts\a.md",
        r"affaire\NOTES.md",
        "affaire/NOTES.md",
        "./extracts/x.md",
        "rapport.md#page:4",
        "a/../b",
        "~/affaires/x/sources/y.pdf",
        "/srv/lab/notes.md",
        "/data/lab/notes.md",
    )
    for stmt in refused:
        with pytest.raises(CodedMemoryError, match="PROFILE_GUARD"):
            profile.propose_candidate(_entry("pref-path", stmt))
    profile.propose_candidate(
        _entry("pref-url", "voir https://docs.python.org/3/tmp/x")
    )
    for stmt in ("latence 12 µs", "effort 4 N", "régime 3000 tr/min"):
        assert _MEASURE_WITH_UNIT.search(stmt)
    for stmt in ("5 min de lecture", "2 h de travail", "3 exemples", "3 Notes"):
        assert _MEASURE_WITH_UNIT.search(stmt) is None
        assert _scan_affair_paths(stmt) is False


def test_nested_unc_and_url_path_markers():
    """Plusieurs segments, UNC, et marqueurs forts encore visibles dans une URL."""
    refused = (
        "voir projets/lyra/NOTES.md",
        "cf. docs/affaire/AGENTS.md",
        r"dossier\sous\extracts\a.md",
        r"dossier/sous/sources/a.md",
        r"dossier/sous/output/a.md",
        r"\\serveur\partage\lyra\a.md",
        "voir:NOTES.md",
        r"Projets\Lyra\NOTES.md",
        "https://exemple.test/a/../b",
        "https://exemple.test/lyra/NOTES.md",
        "https://exemple.test/doc/AGENTS.md",
        "https://exemple.test/a#page:2",
        "Users/janot/a.md",
        "voir home/janot/notes.md",
    )
    for blob in refused:
        assert _scan_affair_paths(blob), blob
    for blob in (
        "je préfère les notes courtes",
        "2/3 des cas",
        "entrée/sortie",
        "voir https://docs.python.org/3/tmp/x",
        "je cite les sources/références",
    ):
        assert _scan_affair_paths(blob) is False, blob


def test_letter_numbers_skip_single_letter_units(profile, tmp_path, monkeypatch):
    """« un » / « deux » devant A, V, W, N, K, s ne sont pas des mesures."""
    from scripts.personal_memory.guard import warnings_for_operations

    for blob in (
        "j'ai un A en tête",
        "deux V de suite",
        "un s final",
        "un N majuscule",
        "un W",
        "une W",
    ):
        assert _MEASURE_WITH_UNIT.search(blob) is None, blob
    for blob in ("trois watts", "3 W", "12 Go", "4 To", "3 bars", "2 bar", "8 Mo"):
        assert _MEASURE_WITH_UNIT.search(blob), blob
    stmt = "je veux 80 % de couverture"
    profile.propose_candidate(
        _entry(
            "pref-80",
            stmt,
            origin={"mode": "declared", "actor": "user", "event_ref": "evt-80"},
        )
    )
    warns = warnings_for_operations([{"op": "add", "entry": {"statement": stmt}}])
    assert any("PROFILE_WARN_MEASURE" in w for w in warns)
    monkeypatch.delenv("AGENT_LAB_MEMORY_AFFAIR_NAMES", raising=False)
    monkeypatch.delenv("AGENT_LAB_MEMORY_AFFAIR_NAMES_FILE", raising=False)
    monkeypatch.setenv("AGENT_LAB_MEMORY_PROJECT_ROOT", str(tmp_path))
    monkeypatch.setenv("AGENT_LAB_HOME", str(HOME))
    clear_affair_names_cache()
    home = tmp_path / "mh-80"
    monkeypatch.setenv("AGENT_LAB_MEMORY_HOME", str(home))
    memory_mcp.reset_state_for_tests()
    memory_mcp.memory_set_profile("person-demo-80", "on")
    out = memory_mcp.memory_propose(
        "preference", stmt, "", "demo", "", source_sentence=stmt
    )
    assert "ECHEC" in out and "PROFILE_GUARD_BUSINESS_FACT" in out


def test_preference_source_echo_allowed(profile, tmp_path, monkeypatch):
    """Un origin declared/user sans trusted_human est un agent : la recopie est refusée."""
    project = tmp_path / "proj-pref"
    project.mkdir()
    (project / ".agent-lab").mkdir()
    monkeypatch.setenv("AGENT_LAB_HOME", str(HOME))
    monkeypatch.setenv("AGENT_LAB_MEMORY_PROJECT_ROOT", str(project))
    monkeypatch.setenv("AGENT_LAB_MEMORY_AFFAIR_NAMES", "Orion")
    clear_affair_names_cache()
    source = "je préfère des listes courtes"
    ent = _entry("pref-echo", source)
    with pytest.raises(CodedMemoryError, match="PROFILE_GUARD_LESSON_OVERLAP"):
        profile.propose_candidate(ent, source_sentence=source)
    obs = _entry("obs-echo", source)
    obs["kind"] = "observation"
    with pytest.raises(CodedMemoryError, match="PROFILE_GUARD_LESSON_OVERLAP"):
        profile.propose_candidate(obs, source_sentence=source)
    dirty = "je préfère la marge Orion de 3 W"
    with pytest.raises(CodedMemoryError, match="PROFILE_GUARD"):
        profile.propose_candidate(
            _entry("pref-dirty", dirty),
            source_sentence=dirty,
        )


def test_mcp_never_copies_source_human_may(profile, tmp_path, monkeypatch):
    """Via MCP, même sous projet, Eliza reformule. Le contrôleur peut garder la phrase."""
    project = tmp_path / "proj-copie"
    project.mkdir()
    (project / ".agent-lab").mkdir()
    monkeypatch.setenv("AGENT_LAB_HOME", str(HOME))
    monkeypatch.setenv("AGENT_LAB_MEMORY_PROJECT_ROOT", str(project))
    monkeypatch.setenv("AGENT_LAB_MEMORY_AFFAIR_NAMES", "Orion,Vega")
    clear_affair_names_cache()
    home = tmp_path / "mh-copie"
    monkeypatch.setenv("AGENT_LAB_MEMORY_HOME", str(home))
    memory_mcp.reset_state_for_tests()
    memory_mcp.memory_set_profile("person-demo-copie", "on")
    copies = (
        (
            "je préfère noter que le fournisseur a décalé la livraison",
            "je préfère noter que le fournisseur a décalé la livraison",
        ),
        (
            "j'ai besoin que le cryostat soit livré lundi",
            "j'ai besoin que le cryostat soit livré lundi",
        ),
        (
            "le bus Lyra reste en redondance froide",
            "je veux que le bus Lyra reste en redondance froide",
        ),
        (
            "je préfère les schémas aux tableaux",
            "je préfère les schémas aux tableaux",
        ),
    )
    for statement, source in copies:
        out = memory_mcp.memory_propose(
            "preference", statement, "", "demo", "", source_sentence=source
        )
        assert "ECHEC" in out and "PROFILE_GUARD_LESSON_OVERLAP" in out, out
    near = (
        (
            "fournisseur, livraison, lundi : surveiller ce point",
            "le fournisseur décale la livraison lundi",
        ),
        (
            "recette usine détecteur : tester le dégradé tôt",
            "la recette usine du détecteur échoue en mode dégradé",
        ),
    )
    for statement, source in near:
        out = memory_mcp.memory_propose(
            "preference", statement, "", "demo", "", source_sentence=source
        )
        assert "ECHEC" in out and "PROFILE_GUARD_LESSON_OVERLAP" in out, out
    reform = "privilégier des schémas plutôt que des tableaux"
    source_pref = "je préfère les schémas aux tableaux"
    assert _jaccard(_word_set(reform), _word_set(source_pref)) == 0.2
    out = memory_mcp.memory_propose(
        "preference",
        reform,
        "",
        "demo",
        "",
        source_sentence=source_pref,
    )
    assert "ECHEC" not in out, out
    exact = "je préfère les schémas aux tableaux"
    with pytest.raises(CodedMemoryError, match="PROFILE_GUARD_LESSON_OVERLAP"):
        profile.propose_candidate(
            _entry(
                "pref-schemas",
                exact,
                origin={"mode": "declared", "actor": "user", "event_ref": "evt-schemas"},
            ),
            source_sentence=exact,
        )


def test_blind_mcp_refuses_verbatim_preference_copy(profile, tmp_path, monkeypatch):
    """Hors projet, recopier un fait en préférence est refusé, marqueur ou non."""
    monkeypatch.delenv("AGENT_LAB_MEMORY_AFFAIR_NAMES", raising=False)
    monkeypatch.delenv("AGENT_LAB_MEMORY_AFFAIR_NAMES_FILE", raising=False)
    monkeypatch.setenv("AGENT_LAB_MEMORY_PROJECT_ROOT", str(tmp_path))
    monkeypatch.setenv("AGENT_LAB_HOME", str(HOME))
    clear_affair_names_cache()
    home = tmp_path / "mh-echo-blind"
    monkeypatch.setenv("AGENT_LAB_MEMORY_HOME", str(home))
    memory_mcp.reset_state_for_tests()
    memory_mcp.memory_set_profile("person-demo-echo-blind", "on")
    probes = (
        "le fournisseur du lot a décalé la livraison du cryostat",
        "dans le projet Orion la marge est juste",
        "Je préfère que le bus Lyra reste en redondance froide",
    )
    for text in probes:
        out = memory_mcp.memory_propose(
            "preference", text, "", "demo", "", source_sentence=text
        )
        assert "ECHEC" in out and "PROFILE_GUARD_LESSON_OVERLAP" in out, out
    project = tmp_path / "proj-echo"
    project.mkdir()
    (project / ".agent-lab").mkdir()
    monkeypatch.setenv("AGENT_LAB_MEMORY_PROJECT_ROOT", str(project))
    monkeypatch.setenv("AGENT_LAB_MEMORY_AFFAIR_NAMES", "Orion")
    clear_affair_names_cache()
    liked = "j’aime les listes courtes"
    out = memory_mcp.memory_propose(
        "preference", liked, "", "demo", "", source_sentence=liked
    )
    assert "PROFILE_GUARD_LESSON_OVERLAP" in out
    plain = "je veux des listes courtes"
    with pytest.raises(CodedMemoryError, match="PROFILE_GUARD_LESSON_OVERLAP"):
        profile.propose_candidate(
            _entry("pref-veux", plain), source_sentence=plain
        )


def test_declare_command_is_the_human_channel(profile, tmp_path, monkeypatch, capsys):
    """Seul `declare` pose trusted_human. Un origin declared/user reste un agent."""
    import scripts.personal_memory_control as ctrl
    from scripts.personal_memory.review import ReviewStore

    project = tmp_path / "proj-declare"
    project.mkdir()
    (project / ".agent-lab").mkdir()
    monkeypatch.setenv("AGENT_LAB_HOME", str(HOME))
    monkeypatch.setenv("AGENT_LAB_MEMORY_PROJECT_ROOT", str(project))
    monkeypatch.setenv("AGENT_LAB_MEMORY_AFFAIR_NAMES", "Orion,Vega")
    monkeypatch.setenv("AGENT_LAB_MEMORY_ADVISOR", "0")
    clear_affair_names_cache()
    root = tmp_path / "prof-declare"
    exact = "je préfère les schémas aux tableaux"
    origin = {"mode": "declared", "actor": "user", "event_ref": "evt-declare"}
    with pytest.raises(CodedMemoryError, match="PROFILE_GUARD_LESSON_REQUIRED"):
        profile.propose_candidate(_entry("pref-sans-confiance", exact, origin=origin))
    with pytest.raises(CodedMemoryError, match="PROFILE_GUARD_LESSON_OVERLAP"):
        profile.propose_candidate(
            _entry("pref-copie-agent", exact, origin=origin),
            source_sentence=exact,
        )

    class Stdin:
        def __init__(self, phrase: str):
            self.phrase = phrase
            self.n = 0

        def isatty(self) -> bool:
            return False

        def readline(self) -> str:
            self.n += 1
            if self.n == 1:
                return self.phrase + "\n"
            pending = []
            folder = ReviewStore(root).dir
            for path in folder.glob("*.snapshot.json"):
                rid = path.name[: -len(".snapshot.json")]
                if not (folder / f"{rid}.consumed").is_file():
                    pending.append(path)
            data = json.loads(pending[0].read_text(encoding="utf-8"))
            return f"CONFIRMER {data['digest'][:8]}\n"

    def run(phrase: str) -> int:
        monkeypatch.setattr(sys, "stdin", Stdin(phrase))
        monkeypatch.setattr(ctrl, "_require_tty", lambda: True)
        monkeypatch.setattr(
            sys,
            "argv",
            ["personal_memory_control.py", "declare", str(root)],
        )
        return ctrl.main()

    monkeypatch.setattr(sys, "stdin", Stdin(exact))
    monkeypatch.setattr(
        sys, "argv", ["personal_memory_control.py", "declare", str(root), "--test-stdin"]
    )
    with pytest.raises(SystemExit) as caught:
        ctrl.main()
    assert caught.value.code == 2
    assert "unrecognized arguments" in capsys.readouterr().err

    monkeypatch.setattr(
        sys, "argv", ["personal_memory_control.py", "declare", str(root)]
    )
    assert ctrl.main() == 1
    assert "n'est pas un terminal" in capsys.readouterr().err

    assert run(exact) == 0
    capsys.readouterr()
    stored = json.loads((root / "memory.json").read_text(encoding="utf-8"))
    assert any(row["statement"] == exact for row in stored["entries"])

    for phrase in (
        "je préfère noter que le fournisseur a décalé la livraison",
        "je veux que le bus Lyra reste en redondance froide",
    ):
        assert run(phrase) == 1
        assert "PROFILE_GUARD_LESSON_OVERLAP" in capsys.readouterr().out
        stored = json.loads((root / "memory.json").read_text(encoding="utf-8"))
        assert all(row["statement"] != phrase for row in stored["entries"])

    measure = "je veux 80 % de couverture"
    assert run(measure) == 0
    assert "PROFILE_WARN_MEASURE" in capsys.readouterr().out
    stored = json.loads((root / "memory.json").read_text(encoding="utf-8"))
    assert any(row["statement"] == measure for row in stored["entries"])
    for loose in (
        "je veux bien que les listes restent courtes",
        "j'aime savoir que les listes aident",
    ):
        assert run(loose) == 0, loose
        capsys.readouterr()
        stored = json.loads((root / "memory.json").read_text(encoding="utf-8"))
        assert any(row["statement"] == loose for row in stored["entries"])


def test_declare_chain_cannot_apply_later(tmp_path, monkeypatch):
    """CONFIRMER faux efface la revue. --apply refuse une revue marquée declare."""
    import scripts.personal_memory_control as ctrl
    from scripts.personal_memory.review import ReviewStore

    monkeypatch.setenv("AGENT_LAB_MEMORY_ADVISOR", "0")
    monkeypatch.setenv("AGENT_LAB_HOME", str(HOME))
    root = tmp_path / "prof-chaine"
    phrase = "je veux le cryostat livré lundi"

    class BadConfirm:
        def __init__(self) -> None:
            self.n = 0

        def readline(self) -> str:
            self.n += 1
            if self.n == 1:
                return phrase + "\n"
            return "non\n"

    monkeypatch.setattr(ctrl, "_require_tty", lambda: True)
    monkeypatch.setattr(sys, "stdin", BadConfirm())
    monkeypatch.setattr(
        sys, "argv", ["personal_memory_control.py", "declare", str(root)]
    )
    assert ctrl.main() == 2
    assert list(ReviewStore(root).dir.glob("*.snapshot.json")) == []

    class Interrupt:
        def __init__(self) -> None:
            self.n = 0

        def readline(self) -> str:
            self.n += 1
            if self.n == 1:
                return phrase + "\n"
            raise KeyboardInterrupt

    stop = tmp_path / "prof-stop"
    monkeypatch.setattr(sys, "stdin", Interrupt())
    monkeypatch.setattr(
        sys, "argv", ["personal_memory_control.py", "declare", str(stop)]
    )
    assert ctrl.main() == 1
    assert list(ReviewStore(stop).dir.glob("*.snapshot.json")) == []

    profile = PersonalMemoryProfile(root)
    profile.activate()
    profile.propose_candidate(_entry("pref-cryo", phrase))
    rid = profile.create_review_from_candidates(origin_channel="declare")
    snap = ReviewStore(root).load(rid)
    assert snap.origin_channel == "declare"

    class Confirm:
        def readline(self) -> str:
            return f"CONFIRMER {snap.digest[:8]}\n"

    monkeypatch.setattr(sys, "stdin", Confirm())
    monkeypatch.setattr(
        sys,
        "argv",
        ["personal_memory_control.py", str(root), rid, "--apply"],
    )
    assert ctrl.main() == 1
    stored = json.loads((root / "memory.json").read_text(encoding="utf-8"))
    assert all(row["statement"] != phrase for row in stored["entries"])


def test_declare_refuses_control_and_confirm_lookalikes(tmp_path, monkeypatch):
    """Cc, terminal, CONFIRMER suivi d'hex, empreinte avec une lettre."""
    import scripts.personal_memory_control as ctrl
    from scripts.personal_memory.review import ReviewStore

    monkeypatch.setenv("AGENT_LAB_MEMORY_ADVISOR", "0")
    monkeypatch.setenv("AGENT_LAB_HOME", str(HOME))
    root = tmp_path / "prof-sale"
    probes = (
        "je préfère deadbeef aujourd'hui",
        "je préfère CONFIRMER dead beef",
        "je préfère \x1b[31mles schémas",
        "je préfère \x1b]0;t\x07 les schémas",
        "je préfère C\u041eNFIRMER 1a2b3c4d",
        "je préfère\tles schémas",
        "je préfère\u200bles schémas",
    )
    accepted = (
        "je veux confirmer avant chaque envoi",
        "je veux bien qu'on me demande de confirmer",
        "je préfère les dates 2024 2025",
        "je préfère le format ISO 8601 2004",
        "je préfère le code 12 34 56 78",
        "je préfère les listes \U0001f468\u200d\U0001f4bb",
        "je préfère les sché\u00admas",
    )
    for phrase in (
        "je veux confirmer avant chaque envoi",
        "je préfère qu'on me demande de confirmer",
        "je préfère les dates 2024 2025",
        "format ISO 8601 2004",
        "12 34 56 78",
        "liste \U0001f468\u200d\U0001f4bb",
        "sché\u00admas",
    ):
        text, why = ctrl._prepare_typed_phrase(phrase)
        assert why is None, phrase
        assert "\u200d" not in text and "\u00ad" not in text

    class One:
        def __init__(self, phrase: str) -> None:
            self.phrase = phrase
            self.n = 0

        def readline(self) -> str:
            self.n += 1
            if self.n == 1:
                return self.phrase + "\n"
            return "CONFIRMER 00000000\n"

    monkeypatch.setattr(ctrl, "_require_tty", lambda: True)
    for phrase in probes:
        monkeypatch.setattr(sys, "stdin", One(phrase))
        monkeypatch.setattr(
            sys, "argv", ["personal_memory_control.py", "declare", str(root)]
        )
        assert ctrl.main() == 1, phrase
        assert list(ReviewStore(root).dir.glob("*.snapshot.json")) == []
        path = root / "memory.json"
        if path.is_file():
            stored = json.loads(path.read_text(encoding="utf-8"))
            assert all(phrase not in row["statement"] for row in stored["entries"])

    class Confirming:
        def __init__(self, phrase: str, folder: Path) -> None:
            self.phrase = phrase
            self.folder = folder
            self.n = 0

        def readline(self) -> str:
            self.n += 1
            if self.n == 1:
                return self.phrase + "\n"
            pending = []
            for path in self.folder.glob("*.snapshot.json"):
                rid = path.name[: -len(".snapshot.json")]
                if not (self.folder / f"{rid}.consumed").is_file():
                    pending.append(path)
            data = json.loads(pending[0].read_text(encoding="utf-8"))
            return f"CONFIRMER {data['digest'][:8]}\n"

    for phrase in accepted:
        monkeypatch.setattr(sys, "stdin", Confirming(phrase, ReviewStore(root).dir))
        monkeypatch.setattr(
            sys, "argv", ["personal_memory_control.py", "declare", str(root)]
        )
        assert ctrl.main() == 0, phrase

    def fixed_digest(_obj):
        return "aabbccdd" + ("0" * 56)

    monkeypatch.setattr(
        "scripts.personal_memory.review.digest_sha256", fixed_digest
    )
    monkeypatch.setattr(
        sys,
        "stdin",
        One("je préfère le code aa bb cc dd"),
    )
    monkeypatch.setattr(
        sys, "argv", ["personal_memory_control.py", "declare", str(root)]
    )
    assert ctrl.main() == 1
    folder = ReviewStore(root).dir
    pending = [
        path
        for path in folder.glob("*.snapshot.json")
        if not (folder / f"{path.name[: -len('.snapshot.json')]}.consumed").is_file()
    ]
    assert pending == []


def test_declare_rejects_qu_on_glued_to_the_marker(tmp_path, monkeypatch):
    """« qu' » collé au marqueur est refusé. « bien » devant « qu'on » passe."""
    import scripts.personal_memory_control as ctrl

    monkeypatch.setenv("AGENT_LAB_MEMORY_ADVISOR", "0")
    monkeypatch.setenv("AGENT_LAB_HOME", str(HOME))
    root = tmp_path / "prof-quon"
    PersonalMemoryProfile(root).activate()
    monkeypatch.setattr(ctrl, "_require_tty", lambda: True)
    refused = (
        "je préfère qu'on livre le cryostat lundi",
        "je préfère qu\u2019on livre le cryostat lundi",
        "je veux qu'on livre le cryostat lundi",
        "je veux qu\u2019on livre le cryostat lundi",
        "je préfère qu'on me demande de confirmer",
    )
    for phrase in refused:
        monkeypatch.setattr(
            sys,
            "stdin",
            type("S", (), {"readline": lambda self, phrase=phrase: phrase + "\n"})(),
        )
        monkeypatch.setattr(
            sys, "argv", ["personal_memory_control.py", "declare", str(root)]
        )
        assert ctrl.main() == 1, phrase
        assert list(ReviewStore(root).dir.glob("*.snapshot.json")) == []
        stored = json.loads((root / "memory.json").read_text(encoding="utf-8"))
        assert all(row["statement"] != phrase for row in stored["entries"])

    kept = "je veux bien qu'on me demande de confirmer"

    class Confirming:
        def __init__(self) -> None:
            self.n = 0

        def readline(self) -> str:
            self.n += 1
            if self.n == 1:
                return kept + "\n"
            pending = [
                path
                for path in ReviewStore(root).dir.glob("*.snapshot.json")
                if not path.name.endswith(".consumed")
            ]
            data = json.loads(pending[0].read_text(encoding="utf-8"))
            return f"CONFIRMER {data['digest'][:8]}\n"

    monkeypatch.setattr(sys, "stdin", Confirming())
    monkeypatch.setattr(
        sys, "argv", ["personal_memory_control.py", "declare", str(root)]
    )
    assert ctrl.main() == 0
    stored = json.loads((root / "memory.json").read_text(encoding="utf-8"))
    assert any(row["statement"] == kept for row in stored["entries"])


def test_declare_refuses_j_aimerais_qu_and_suggests(tmp_path, monkeypatch, capsys):
    """« j'aimerais qu'on… » est refusé avec une reformulation. « bien » passe."""
    import scripts.personal_memory_control as ctrl

    monkeypatch.setenv("AGENT_LAB_MEMORY_ADVISOR", "0")
    monkeypatch.setenv("AGENT_LAB_HOME", str(HOME))
    root = tmp_path / "prof-aimerais"
    PersonalMemoryProfile(root).activate()
    monkeypatch.setattr(ctrl, "_require_tty", lambda: True)
    phrase = "j'aimerais qu'on livre le cryostat lundi"
    monkeypatch.setattr(
        sys, "stdin", type("S", (), {"readline": lambda self: phrase + "\n"})()
    )
    monkeypatch.setattr(
        sys, "argv", ["personal_memory_control.py", "declare", str(root)]
    )
    assert ctrl.main() == 1
    shown = capsys.readouterr()
    text = shown.out + shown.err
    assert "je préfère être tutoyé" in text
    assert "je veux bien qu'on" in text
    assert list(ReviewStore(root).dir.glob("*.snapshot.json")) == []

    kept = "j'aimerais bien qu'on me demande de confirmer"

    class Confirming:
        def __init__(self) -> None:
            self.n = 0

        def readline(self) -> str:
            self.n += 1
            if self.n == 1:
                return kept + "\n"
            pending = [
                path
                for path in ReviewStore(root).dir.glob("*.snapshot.json")
                if not path.name.endswith(".consumed")
            ]
            data = json.loads(pending[0].read_text(encoding="utf-8"))
            return f"CONFIRMER {data['digest'][:8]}\n"

    monkeypatch.setattr(sys, "stdin", Confirming())
    assert ctrl.main() == 0
    stored = json.loads((root / "memory.json").read_text(encoding="utf-8"))
    assert any(row["statement"] == kept for row in stored["entries"])


def test_apply_refuses_rewritten_declared_origin(tmp_path, monkeypatch, capsys):
    """Un snapshot réécrit, empreinte recalculée, ne s'applique pas."""
    import scripts.personal_memory_control as ctrl
    from scripts.personal_memory.canon import digest_sha256

    monkeypatch.setenv("AGENT_LAB_MEMORY_ADVISOR", "0")
    monkeypatch.setenv("AGENT_LAB_HOME", str(HOME))
    root = tmp_path / "prof-rewrite"
    profile = PersonalMemoryProfile(root)
    profile.activate()
    profile.propose_candidate(
        _entry(
            "pref-rewrite",
            "je préfère les listes",
            origin={"mode": "observed", "actor": "eliza", "event_ref": "evt"},
        )
    )
    rid = profile.create_review_from_candidates()
    store = ReviewStore(root)
    path = store._snapshot_path(rid)
    data = json.loads(path.read_text(encoding="utf-8"))
    data.pop("origin_channel", None)
    data["operations"][0]["entry"]["origin"] = {
        "mode": "declared",
        "actor": "user",
        "event_ref": "evt",
    }
    payload = {
        "profile_id": data["profile_id"],
        "expected_revision": data["expected_revision"],
        "operations": data["operations"],
        "created_at": data["created_at"],
        "expires_at": data["expires_at"],
    }
    data["digest"] = digest_sha256(payload)
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    snap = store.load(rid)
    assert snap.origin_channel == ""
    monkeypatch.setattr(ctrl, "_require_tty", lambda: True)
    monkeypatch.setattr(
        sys,
        "stdin",
        type("S", (), {"readline": lambda self: f"CONFIRMER {snap.digest[:8]}\n"})(),
    )
    monkeypatch.setattr(
        sys,
        "argv",
        ["personal_memory_control.py", str(root), rid, "--apply"],
    )
    assert ctrl.main() == 1
    assert "origine déclarée" in capsys.readouterr().err
    stored = json.loads((root / "memory.json").read_text(encoding="utf-8"))
    assert all(row["statement"] != "je préfère les listes" for row in stored["entries"])

    direct = PersonalMemoryProfile(tmp_path / "prof-direct")
    direct.activate()
    declared = _entry("pref-direct", "je préfère les marges")
    other = direct.create_review([{"op": "add", "entry": declared}])
    other_snap = ReviewStore(direct.root).load(other)
    monkeypatch.setattr(
        sys,
        "stdin",
        type("S", (), {"readline": lambda self: f"CONFIRMER {other_snap.digest[:8]}\n"})(),
    )
    monkeypatch.setattr(
        sys,
        "argv",
        ["personal_memory_control.py", str(direct.root), other, "--apply"],
    )
    assert ctrl.main() == 1
    stored = json.loads((direct.root / "memory.json").read_text(encoding="utf-8"))
    assert stored["entries"] == []


def test_confirm_without_apply_requires_tty(tmp_path, monkeypatch):
    import scripts.personal_memory_control as ctrl

    monkeypatch.setenv("AGENT_LAB_MEMORY_ADVISOR", "0")
    root = tmp_path / "prof-tty"
    profile = PersonalMemoryProfile(root)
    profile.activate()
    profile.propose_candidate(
        _entry(
            "pref-tty",
            "je préfère les listes",
            origin={"mode": "observed", "actor": "eliza", "event_ref": "evt"},
        )
    )
    rid = profile.create_review_from_candidates()
    snap = ReviewStore(root).load(rid)
    monkeypatch.setattr(
        sys,
        "stdin",
        type(
            "S",
            (),
            {
                "readline": lambda self: f"CONFIRMER {snap.digest[:8]}\n",
                "isatty": lambda self: False,
            },
        )(),
    )
    monkeypatch.setattr(
        sys, "argv", ["personal_memory_control.py", str(root), rid]
    )
    assert ctrl.main() == 1
    assert not (ReviewStore(root).dir / f"{rid}.confirmed").is_file()


def test_orphan_declarations_are_purged_on_startup(tmp_path, monkeypatch):
    """kill -9 laisse la revue. declare et le contrôleur l'effacent."""
    import scripts.personal_memory_control as ctrl

    monkeypatch.setenv("AGENT_LAB_MEMORY_ADVISOR", "0")
    monkeypatch.setenv("AGENT_LAB_HOME", str(HOME))
    root = tmp_path / "prof-orphelin"
    profile = PersonalMemoryProfile(root)
    profile.activate()
    observed = {"mode": "observed", "actor": "eliza", "event_ref": "evt"}

    def agent_review() -> str:
        profile.propose_candidate(
            _entry("pref-agent", "je préfère les listes", origin=observed)
        )
        return profile.create_review_from_candidates()

    def orphans() -> tuple[str, str]:
        profile.propose_candidate(
            _entry("pref-canal", "je préfère les schémas", origin=observed)
        )
        channel = profile.create_review_from_candidates(origin_channel="declare")
        declared = profile.create_review(
            [{"op": "add", "entry": _entry("pref-origine", "je préfère les marges")}]
        )
        return channel, declared

    agent = agent_review()
    channel, declared = orphans()
    applied = profile.create_review(
        [{"op": "add", "entry": _entry("pref-fait", "je préfère les dates courtes")}]
    )
    (ReviewStore(root).dir / f"{applied}.consumed").write_text("ok", encoding="utf-8")

    monkeypatch.setattr(ctrl, "_require_tty", lambda: True)
    monkeypatch.setattr(sys, "stdin", type("S", (), {"readline": lambda self: "\n"})())
    monkeypatch.setattr(
        sys, "argv", ["personal_memory_control.py", "declare", str(root)]
    )
    assert ctrl.main() == 1
    store = ReviewStore(root)
    assert not store._snapshot_path(channel).is_file()
    assert not store._snapshot_path(declared).is_file()
    assert store._snapshot_path(agent).is_file()
    assert store._snapshot_path(applied).is_file()

    channel, declared = orphans()
    snap = store.load(agent)
    monkeypatch.setattr(
        sys,
        "stdin",
        type("S", (), {"readline": lambda self: "non\n", "isatty": lambda self: True})(),
    )
    monkeypatch.setattr(
        sys, "argv", ["personal_memory_control.py", str(root), agent]
    )
    assert ctrl.main() == 2
    assert not store._snapshot_path(channel).is_file()
    assert not store._snapshot_path(declared).is_file()
    assert store.load(agent).digest == snap.digest


def _confirm_apply(monkeypatch, ctrl, root, review_id, digest: str) -> int:
    monkeypatch.setattr(ctrl, "_require_tty", lambda: True)
    monkeypatch.setattr(
        sys,
        "stdin",
        type("S", (), {"readline": lambda self: f"CONFIRMER {digest[:8]}\n"})(),
    )
    monkeypatch.setattr(
        sys,
        "argv",
        ["personal_memory_control.py", str(root), review_id, "--apply"],
    )
    return ctrl.main()


def test_import_and_restore_are_kept_when_preference_is_present(tmp_path, monkeypatch):
    """Un import ou une restauration qui contient déjà la préférence n'est pas purgé."""
    import scripts.personal_memory_control as ctrl
    from scripts.personal_memory.review import snapshot_is_declared

    monkeypatch.setenv("AGENT_LAB_MEMORY_ADVISOR", "0")
    monkeypatch.setenv("AGENT_LAB_HOME", str(HOME))
    root = tmp_path / "prof-import"
    profile = PersonalMemoryProfile(root)
    profile.activate()
    phrase = "je préfère les marges larges"
    _add(profile, _entry("pref-lyra", phrase))
    bundle = tmp_path / "bundle-lyra"
    bundle.mkdir()
    profile.export_bundle(bundle)
    imported = profile.import_bundle(bundle)
    store = ReviewStore(root)
    imported_data = json.loads(store._snapshot_path(imported).read_text(encoding="utf-8"))
    assert snapshot_is_declared(imported_data) is False

    monkeypatch.setattr(ctrl, "_require_tty", lambda: False)
    monkeypatch.setattr(
        sys, "argv", ["personal_memory_control.py", str(root), imported, "--apply"]
    )
    assert ctrl.main() == 1
    assert store._snapshot_path(imported).is_file()

    snap = store.load(imported)
    assert _confirm_apply(monkeypatch, ctrl, root, imported, snap.digest) == 0
    assert any(
        row["id"] == "pref-lyra" and row["statement"] == phrase
        for row in profile.load()["entries"]
    )

    profile.propose_candidate(
        _entry(
            "pref-orphelin",
            "je préfère les schémas",
            origin={"mode": "observed", "actor": "eliza", "event_ref": "evt"},
        )
    )
    channel = profile.create_review_from_candidates(origin_channel="declare")
    restored = profile.restore_from_backup_prepare()
    restored_data = json.loads(store._snapshot_path(restored).read_text(encoding="utf-8"))
    assert snapshot_is_declared(restored_data) is False
    snap = store.load(restored)
    assert _confirm_apply(monkeypatch, ctrl, root, restored, snap.digest) == 0
    assert not store._snapshot_path(channel).is_file()
    assert any(row["id"] == "pref-lyra" for row in profile.load()["entries"])


def test_export_imports_into_a_fresh_profile(tmp_path, monkeypatch):
    """Un export qui porte une préférence déclarée s'importe dans un profil neuf."""
    import scripts.personal_memory_control as ctrl

    monkeypatch.setenv("AGENT_LAB_MEMORY_ADVISOR", "0")
    monkeypatch.setenv("AGENT_LAB_HOME", str(HOME))
    source = PersonalMemoryProfile(tmp_path / "source")
    source.activate()
    phrase = "je préfère les marges larges"
    _add(source, _entry("pref-lyra", phrase))
    bundle = tmp_path / "bundle-neuf"
    bundle.mkdir()
    source.export_bundle(bundle)
    fresh_root = tmp_path / "neuf"
    fresh = PersonalMemoryProfile(fresh_root)
    fresh.activate()
    imported = fresh.import_bundle(bundle)
    snap = ReviewStore(fresh_root).load(imported)
    assert _confirm_apply(monkeypatch, ctrl, fresh_root, imported, snap.digest) == 0
    assert any(
        row["id"] == "pref-lyra" and row["statement"] == phrase
        for row in fresh.load()["entries"]
    )


def test_restore_refuses_declared_preference_removed_since(tmp_path, monkeypatch, capsys):
    """Un oubli reste un oubli, même si allow_deleted_ids a créé la revue."""
    import scripts.personal_memory_control as ctrl

    monkeypatch.setenv("AGENT_LAB_MEMORY_ADVISOR", "0")
    monkeypatch.setenv("AGENT_LAB_HOME", str(HOME))
    root = tmp_path / "prof-retire"
    profile = PersonalMemoryProfile(root)
    profile.activate()
    phrase = "je préfère les marges larges"
    _add(profile, _entry("pref-lyra", phrase))
    bundle = tmp_path / "bundle-oubli"
    bundle.mkdir()
    profile.export_bundle(bundle)
    kept = (root / "memory.json").read_text(encoding="utf-8")
    _forget(profile, "pref-lyra")
    (root / "memory.json.bak").write_text(kept, encoding="utf-8")
    restored = profile.restore_from_backup_prepare(
        allow_deleted_ids=frozenset({"pref-lyra"})
    )
    store = ReviewStore(root)
    snap = store.load(restored)
    assert _confirm_apply(monkeypatch, ctrl, root, restored, snap.digest) == 1
    err = capsys.readouterr().err
    assert "Restauration refusée" in err
    assert "revue est conservée" in err
    assert phrase in err
    assert store._snapshot_path(restored).is_file()
    assert all(row["id"] != "pref-lyra" for row in profile.load()["entries"])

    imported = profile.import_bundle(
        bundle, allow_resurrect_ids=frozenset({"pref-lyra"})
    )
    snap = store.load(imported)
    assert _confirm_apply(monkeypatch, ctrl, root, imported, snap.digest) == 1
    err = capsys.readouterr().err
    assert "Import refusé" in err
    assert store._snapshot_path(imported).is_file()
    assert all(row["id"] != "pref-lyra" for row in profile.load()["entries"])


def test_guard_rejects_control_chars_in_text_fields():
    """Cc, OSC et C1 sont refusés. U+200D et U+00AD restent admis."""
    from scripts.personal_memory.guard import guard_entry

    poisons = (
        "je préfère les marges\x1b",
        "je préfère les marges\x1b]0;PWNED\x07",
        "je préfère les marges\u009b",
        "je préfère les marges\u009d",
    )
    for phrase in poisons:
        with pytest.raises(CodedMemoryError, match="PROFILE_GUARD_CONTROL"):
            guard_entry(_entry("pref-ctrl", phrase))
    for phrase in poisons:
        entry = _entry("pref-ctrl", "je préfère les marges")
        entry["domain"] = phrase
        with pytest.raises(CodedMemoryError, match="PROFILE_GUARD_CONTROL"):
            guard_entry(entry)
        entry = _entry("pref-ctrl", "je préfère les marges")
        entry["context_summary"] = phrase
        with pytest.raises(CodedMemoryError, match="PROFILE_GUARD_CONTROL"):
            guard_entry(entry)
        entry = _entry("pref-ctrl", "je préfère les marges")
        entry["epistemic"]["reason"] = phrase
        with pytest.raises(CodedMemoryError, match="PROFILE_GUARD_CONTROL"):
            guard_entry(entry)
        entry = _entry("pref-ctrl", "je préfère les marges")
        entry["evidence"][0]["summary"] = phrase
        with pytest.raises(CodedMemoryError, match="PROFILE_GUARD_CONTROL"):
            guard_entry(entry)
    guard_entry(_entry("pref-zwj", "je préfère les listes\u200d"))
    guard_entry(_entry("pref-soft", "je préfère les sché\u00admas"))


def test_import_accepts_multiline_summary_and_strips_bom(tmp_path):
    """Un résumé multiligne passe. ESC, C1 et un énoncé à retour de ligne non."""
    from scripts.personal_memory.guard import guard_entry
    import scripts.personal_memory_control as ctrl

    root = tmp_path / "prof-multi"
    profile = PersonalMemoryProfile(root)
    profile.activate()
    _add(profile, _entry("pref-lyra", "je préfère les marges larges"))
    bundle = tmp_path / "bundle-multi"
    bundle.mkdir()
    profile.export_bundle(bundle)
    raw = json.loads((bundle / "memory.json").read_text(encoding="utf-8"))
    raw["entries"][0]["context_summary"] = "\ufeffligne Vega\nligne Lyra"
    raw["entries"][0]["epistemic"]["reason"] = "raison\tsynthétique"
    (bundle / "memory.json").write_text(
        json.dumps(raw, ensure_ascii=False), encoding="utf-8"
    )
    review_id = profile.import_bundle(bundle)
    stored = json.loads(
        (profile.reviews.dir / f"{review_id}.snapshot.json").read_text(encoding="utf-8")
    )
    incoming = stored["operations"][-1]["document"]["entries"][0]
    assert incoming["context_summary"] == "ligne Vega\nligne Lyra"
    assert "\t" in incoming["epistemic"]["reason"]
    assert "\\u000a" in ctrl._safe(incoming["context_summary"])
    assert "\n" not in ctrl._safe(incoming["context_summary"])

    for poison in ("résumé\x1b", "résumé\u009b", "résumé\u009d"):
        entry = _entry("pref-ctrl", "je préfère les marges")
        entry["context_summary"] = poison
        with pytest.raises(CodedMemoryError, match="PROFILE_GUARD_CONTROL"):
            guard_entry(entry)
    with pytest.raises(CodedMemoryError, match="PROFILE_GUARD_CONTROL"):
        guard_entry(_entry("pref-nl", "je préfère les marges\nlarges"))


def test_import_rejects_control_char_in_bundle(tmp_path):
    root = tmp_path / "prof-ctrl"
    profile = PersonalMemoryProfile(root)
    profile.activate()
    _add(profile, _entry("pref-lyra", "je préfère les marges larges"))
    bundle = tmp_path / "bundle-ctrl"
    bundle.mkdir()
    profile.export_bundle(bundle)
    raw = json.loads((bundle / "memory.json").read_text(encoding="utf-8"))
    raw["entries"][0]["statement"] = "je préfère les marges\x1b]0;PWNED\x07"
    (bundle / "memory.json").write_text(json.dumps(raw), encoding="utf-8")
    with pytest.raises(CodedMemoryError, match="PROFILE_GUARD_CONTROL"):
        profile.import_bundle(bundle)


def test_controller_escapes_stored_controls(tmp_path, monkeypatch, capsys):
    import scripts.personal_memory_control as ctrl

    monkeypatch.setenv("AGENT_LAB_MEMORY_ADVISOR", "0")
    monkeypatch.setenv("AGENT_LAB_HOME", str(HOME))
    root = tmp_path / "prof-affiche"
    profile = PersonalMemoryProfile(root)
    profile.activate()
    phrase = "je préfère les marges"
    _add(profile, _entry("pref-lyra", phrase))
    _forget(profile, "pref-lyra")
    poison = "je préfère les marges\x1b]0;PWNED\x07\u009b\u009d"
    doc = profile.load()
    viewed = profile.reviews.create(
        profile_id=doc["profile_id"],
        expected_revision=doc["revision"],
        operations=[
            {
                "op": "delete",
                "id": "pref-lyra",
                "kind": "preference",
                "statement": poison,
            }
        ],
    )
    monkeypatch.setattr(ctrl, "_require_tty", lambda: True)
    monkeypatch.setattr(
        sys, "stdin", type("S", (), {"readline": lambda self: "non\n"})()
    )
    monkeypatch.setattr(
        sys, "argv", ["personal_memory_control.py", str(root), viewed.review_id]
    )
    assert ctrl.main() == 2
    shown = capsys.readouterr()
    text = shown.out + shown.err
    assert "Oubli cible" in text
    assert "\x1b" not in text and "\u009b" not in text and "\u009d" not in text
    assert "\\u001b" in text and "\\u009b" in text and "\\u009d" in text

    restored = profile.reviews.create(
        profile_id=doc["profile_id"],
        expected_revision=doc["revision"],
        operations=[
            {
                "op": "replace_document",
                "document": {"entries": [_entry("pref-lyra", poison)]},
            }
        ],
    )
    assert _confirm_apply(monkeypatch, ctrl, root, restored.review_id, restored.digest) == 1
    err = capsys.readouterr().err
    assert "Restauration refusée" in err
    assert "\x1b" not in err and "\u009b" not in err and "\u009d" not in err
    assert "\\u001b" in err and "\\u009d" in err


def _replace(profile, document):
    doc = profile.load()
    return profile.reviews.create(
        profile_id=doc["profile_id"],
        expected_revision=doc["revision"],
        operations=[{"op": "replace_document", "document": document}],
    )


def test_review_dump_keeps_real_line_breaks(tmp_path, monkeypatch, capsys):
    """_safe n'avale pas les retours de json.dumps. Un ESC reste échappé."""
    import scripts.personal_memory_control as ctrl

    monkeypatch.setenv("AGENT_LAB_MEMORY_ADVISOR", "0")
    monkeypatch.setenv("AGENT_LAB_HOME", str(HOME))
    root = tmp_path / "prof-lignes"
    profile = PersonalMemoryProfile(root)
    profile.activate()
    _add(profile, _entry("pref-lyra", "je préfère les marges"))
    doc = profile.load()
    viewed = profile.reviews.create(
        profile_id=doc["profile_id"],
        expected_revision=doc["revision"],
        operations=[
            {
                "op": "delete",
                "id": "pref-lyra",
                "kind": "preference",
                "statement": "je préfère les marges\x1b",
            }
        ],
    )
    monkeypatch.setattr(ctrl, "_require_tty", lambda: True)
    monkeypatch.setattr(
        sys, "stdin", type("S", (), {"readline": lambda self: "non\n"})()
    )
    monkeypatch.setattr(
        sys, "argv", ["personal_memory_control.py", str(root), viewed.review_id]
    )
    assert ctrl.main() == 2
    out = capsys.readouterr().out
    assert out.count("\n") >= 3
    assert "\\u000a" not in out
    assert "\\u001b" in out
    assert "\x1b" not in out


def test_restore_refuses_observed_rewritten_as_declared(tmp_path, monkeypatch, capsys):
    import scripts.personal_memory_control as ctrl

    root = tmp_path / "prof-reecrit"
    profile = PersonalMemoryProfile(root)
    profile.activate()
    _add(
        profile,
        _entry(
            "pref-vega",
            "je préfère les schémas",
            origin={"mode": "observed", "actor": "eliza", "event_ref": "evt-vega"},
        ),
    )
    incoming = json.loads(json.dumps(profile.load()))
    incoming["entries"][0]["origin"] = {
        "mode": "declared",
        "actor": "user",
        "event_ref": "evt-vega",
    }
    snap = _replace(profile, incoming)
    assert _confirm_apply(monkeypatch, ctrl, root, snap.review_id, snap.digest) == 1
    err = capsys.readouterr().err
    assert "Restauration refusée" in err
    kept = profile.load()["entries"][0]["origin"]["mode"]
    assert kept == "observed"
    assert profile.reviews.load(snap.review_id).review_id == snap.review_id


def test_restore_refuses_changed_declared_line(tmp_path, monkeypatch, capsys):
    import scripts.personal_memory_control as ctrl

    root = tmp_path / "prof-ligne"
    profile = PersonalMemoryProfile(root)
    profile.activate()
    _add(profile, _entry("pref-lyra", "je préfère les marges larges"))

    def mutated(change):
        incoming = json.loads(json.dumps(profile.load()))
        change(incoming["entries"][0])
        return incoming

    cases = (
        lambda row: row.__setitem__("kind", "observation"),
        lambda row: row["epistemic"].__setitem__("state", "confirmed"),
        lambda row: row.__setitem__("created_at", "2020-01-01T00:00:00+00:00"),
    )
    for change in cases:
        snap = _replace(profile, mutated(change))
        assert _confirm_apply(monkeypatch, ctrl, root, snap.review_id, snap.digest) == 1
        err = capsys.readouterr().err
        assert "Restauration refusée" in err
        live = profile.load()["entries"][0]
        assert live["kind"] == "preference"
        assert live["epistemic"]["state"] == "hypothesis"
        assert live["created_at"] != "2020-01-01T00:00:00+00:00"

    allowed = mutated(
        lambda row: (
            row.__setitem__("updated_at", "2026-01-01T00:00:00+00:00"),
            row.__setitem__(
                "retention",
                {
                    "authorization": "authorized",
                    "authorized_at": "2026-01-01T00:00:00+00:00",
                    "review_ref": "review-demo-autre",
                    "review_digest": "b" * 64,
                },
            ),
        )
    )
    snap = _replace(profile, allowed)
    assert _confirm_apply(monkeypatch, ctrl, root, snap.review_id, snap.digest) == 0
    assert profile.load()["entries"][0]["statement"] == "je préfère les marges larges"


def test_refused_review_cannot_be_confirmed_then_applied(tmp_path, monkeypatch, capsys):
    """Le refus précède CONFIRMER. apply_review refuse même une revue confirmée."""
    import scripts.personal_memory_control as ctrl
    from scripts.personal_memory.review import ReviewError

    monkeypatch.setenv("AGENT_LAB_MEMORY_ADVISOR", "0")
    monkeypatch.setenv("AGENT_LAB_HOME", str(HOME))
    root = tmp_path / "prof-bloque"
    profile = PersonalMemoryProfile(root)
    profile.activate()
    _add(
        profile,
        _entry(
            "pref-vega",
            "je préfère les schémas",
            origin={"mode": "observed", "actor": "eliza", "event_ref": "evt-vega"},
        ),
    )
    incoming = json.loads(json.dumps(profile.load()))
    incoming["entries"][0]["origin"] = {
        "mode": "declared",
        "actor": "user",
        "event_ref": "evt-vega",
    }
    snap = _replace(profile, incoming)

    def readline(self) -> str:
        raise AssertionError("CONFIRMER demandé")

    monkeypatch.setattr(ctrl, "_require_tty", lambda: True)
    monkeypatch.setattr(sys, "stdin", type("S", (), {"readline": staticmethod(readline)})())
    monkeypatch.setattr(sys, "argv", ["personal_memory_control.py", str(root), snap.review_id])
    assert ctrl.main() == 1
    assert "Restauration refusée" in capsys.readouterr().err
    assert not (ReviewStore(root).dir / f"{snap.review_id}.confirmed").is_file()

    profile.human_confirm_review(snap.review_id, f"CONFIRMER {snap.digest[:8]}")
    with pytest.raises(ReviewError, match="Restauration refusée"):
        profile.apply_review(snap.review_id)
    with pytest.raises(ReviewError, match="Restauration refusée"):
        profile.apply_review_replace(snap.review_id)
    assert profile.load()["entries"][0]["origin"]["mode"] == "observed"


def test_new_declared_id_refused_in_a_nonempty_profile(tmp_path, monkeypatch, capsys):
    """Un id déclaré nouveau ne passe que dans un profil sans entrée ni oubli."""
    import scripts.personal_memory_control as ctrl
    from scripts.personal_memory.review import ReviewError

    monkeypatch.setenv("AGENT_LAB_MEMORY_ADVISOR", "0")
    monkeypatch.setenv("AGENT_LAB_HOME", str(HOME))
    root = tmp_path / "prof-occupe"
    profile = PersonalMemoryProfile(root)
    profile.activate()
    _add(profile, _entry("pref-lyra", "je préfère les marges larges"))
    extra = _entry("pref-vega", "je préfère les schémas")
    incoming = json.loads(json.dumps(profile.load()))
    incoming["entries"].append(extra)
    restored = _replace(profile, incoming)
    monkeypatch.setattr(ctrl, "_require_tty", lambda: True)

    def refuse(self) -> str:
        raise AssertionError("CONFIRMER demandé")

    monkeypatch.setattr(sys, "stdin", type("S", (), {"readline": staticmethod(refuse)})())
    monkeypatch.setattr(
        sys, "argv", ["personal_memory_control.py", str(root), restored.review_id]
    )
    assert ctrl.main() == 1
    err = capsys.readouterr().err
    assert "Restauration refusée" in err
    assert "declare" in err
    assert not any(row["id"] == "pref-vega" for row in profile.load()["entries"])
    profile.human_confirm_review(restored.review_id, f"CONFIRMER {restored.digest[:8]}")
    with pytest.raises(ReviewError, match="Restauration refusée"):
        profile.apply_review(restored.review_id)

    bundle = tmp_path / "bundle-occupe"
    bundle.mkdir()
    profile.export_bundle(bundle)
    raw = json.loads((bundle / "memory.json").read_text(encoding="utf-8"))
    cloned = json.loads(json.dumps(raw["entries"][0]))
    cloned["id"] = "pref-vega"
    cloned["statement"] = "je préfère les schémas"
    raw["entries"].append(cloned)
    (bundle / "memory.json").write_text(json.dumps(raw), encoding="utf-8")
    imported = profile.import_bundle(bundle)
    snap = ReviewStore(root).load(imported)
    monkeypatch.setattr(
        sys, "argv", ["personal_memory_control.py", str(root), imported, "--apply"]
    )
    assert ctrl.main() == 1
    err = capsys.readouterr().err
    assert "Import refusé" in err
    assert "declare" in err
    assert ReviewStore(root).load(imported).review_id == snap.review_id
    assert not any(row["id"] == "pref-vega" for row in profile.load()["entries"])


def test_propose_candidate_has_no_trusted_human_argument(profile):
    with pytest.raises(TypeError):
        profile.propose_candidate(
            _entry("pref-kw", "je préfère les schémas aux tableaux"),
            trusted_human=True,
        )
