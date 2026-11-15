"""M2 — MCP mémoire (synthétique, hors affaire)."""
from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

HOME = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(HOME / "mcp"))

import agent_lab_memory as memory_mcp  # noqa: E402
from agent_lab_memory import MEMORY_TOOL_NAMES  # noqa: E402
from scripts.personal_memory.constants import (
    FORBIDDEN_EXPOSED_KEYS,
    SESSION_SELECTION_CHAR_BUDGET,
)
from scripts.personal_memory.engine import PersonalMemoryProfile
from scripts.personal_memory.memory_home import resolve_memory_home
from scripts.personal_memory.review import ReviewError, ReviewStore


@pytest.fixture(autouse=True)
def _isolated_memory_home(tmp_path, monkeypatch):
    home = tmp_path / "mem_home"
    monkeypatch.setenv("AGENT_LAB_MEMORY_HOME", str(home))
    memory_mcp.reset_state_for_tests()
    yield
    memory_mcp.reset_state_for_tests()


def _on(profile_id: str = "person-demo-mcp"):
    out = memory_mcp.memory_set_profile(profile_id, "on")
    assert "ECHEC" not in out
    return profile_id


def _ctx(topic: str = "demo", purpose: str = "read", max_chars: str = "4000") -> dict:
    raw = memory_mcp.memory_context(topic, purpose, max_chars)
    assert "ECHEC" not in raw, raw
    data = json.loads(raw)
    assert isinstance(data, dict)
    assert "entries" in data
    return data


def test_memory_mcp_tool_count():
    assert len(MEMORY_TOOL_NAMES) == 7
    assert "memory_apply_review" not in MEMORY_TOOL_NAMES
    assert memory_mcp.tool_count() == 7


def test_off_blocks_context_and_propose():
    _on()
    memory_mcp.memory_set_profile("", "off")
    assert "ECHEC" in memory_mcp.memory_context("demo", "read", "100")
    assert "ECHEC" in memory_mcp.memory_propose("preference", "test", "", "", "")


def test_context_requires_grant():
    pid = _on()
    raw = memory_mcp.memory_context("demo", "read", "500")
    assert "ECHEC" in raw
    memory_mcp.memory_grant_read_access()
    _seed_pref(pid)
    memory_mcp.reset_state_for_tests()
    memory_mcp.memory_set_profile(pid, "on")
    memory_mcp.memory_grant_read_access()
    payload = _ctx("demo", "read", "500")
    assert isinstance(payload["entries"], list)


def _seed_pref(profile_id: str) -> None:
    root = resolve_memory_home() / profile_id
    prof = PersonalMemoryProfile(root)
    prof.activate(profile_id)
    prof.grant_access()
    from tests.test_personal_memory import _entry

    rid = prof.create_review(
        [{"op": "add", "entry": _entry("pref-mcp-seed", "préfère le thé le matin demo")}]
    )
    from scripts.personal_memory.review import ReviewStore

    store = ReviewStore(root)
    store.mark_human_confirmed(rid, f"CONFIRMER {store.load(rid).digest[:8]}")
    prof.apply_review(rid, from_declare=True)


def test_F01_no_persist_without_human_apply():
    pid = _on()
    memory_mcp.memory_grant_read_access()
    stmt = "Je préfère le café noir fictif issu affaire"
    memory_mcp.memory_propose(
        "preference", stmt, "pref-f01", "demo", "extrait simulé",
        source_sentence="méthode de travail générale",
    )
    memory_mcp.memory_create_review()
    root = resolve_memory_home() / pid
    doc = json.loads((root / "memory.json").read_text(encoding="utf-8"))
    assert not any(e["id"] == "pref-f01" for e in doc.get("entries", []))


def test_F01_rejects_business_fact_in_propose(monkeypatch):
    monkeypatch.setenv("AGENT_LAB_MEMORY_AFFAIR_NAMES", "Orion,Vega")
    from scripts.personal_memory.affair_registry import clear_affair_names_cache

    clear_affair_names_cache()
    _on()
    out = memory_mcp.memory_propose(
        "observation",
        "Dans le projet Orion, la marge est de 3 W",
        "",
        "",
        "",
    )
    clear_affair_names_cache()
    assert "ECHEC" in out and "PROFILE_GUARD_AFFAIR_NAME" in out
    assert "Orion" in out
    assert "Vega" not in out


def test_forget_prepare_rejects_review_id():
    pid = _on()
    memory_mcp.memory_grant_read_access()
    from tests.test_personal_memory import _entry
    from scripts.personal_memory.review import ReviewStore

    root = resolve_memory_home() / pid
    prof = PersonalMemoryProfile(root)
    prof.activate(pid)
    rid = prof.create_review([{"op": "add", "entry": _entry("pref-forget-mcp", "listes courtes")}])
    store = ReviewStore(root)
    store.mark_human_confirmed(rid, f"CONFIRMER {store.load(rid).digest[:8]}")
    prof.apply_review(rid, from_declare=True)
    out = memory_mcp.memory_forget_prepare("review-demo-faux0001")
    assert "ECHEC" in out and "FORGET_ID_IS_REVIEW" in out


def test_F01_rejects_affair_paths_in_propose():
    _on()
    for payload in (
        ("ok", "extracts/rapport.md"),
        ("[extracts/x.md#page:2]", "demo"),
        ("texte", "sources/pdf"),
    ):
        out = memory_mcp.memory_propose("preference", payload[0], "pref-x", payload[1], "")
        assert "ECHEC" in out and "affaire" in out


def test_F01_context_never_exposes_affair_paths():
    pid = _on()
    _seed_pref(pid)
    memory_mcp.reset_state_for_tests()
    memory_mcp.memory_set_profile(pid, "on")
    memory_mcp.memory_grant_read_access()
    raw = memory_mcp.memory_context("demo", "read", "4000")
    assert "ECHEC" not in raw
    payload = json.loads(raw)
    assert payload["matched"] >= 1
    blob = raw.lower()
    for needle in ("extracts/", "sources/", "notes.md", "review_digest", "event_ref"):
        assert needle not in blob


def test_F01_verbatim_case_content_not_in_profile(tmp_path, monkeypatch):
    """Texte type extrait affaire : autorisé en propose si sans chemin, jamais persisté sans apply."""
    case = tmp_path / "affaire-demo"
    (case / "extracts").mkdir(parents=True)
    extract = "Vivian exige une procédure stricte sur la calibration thermique."
    (case / "extracts" / "pv_demo.md").write_text(extract, encoding="utf-8")
    pid = _on()
    memory_mcp.memory_grant_read_access()
    memory_mcp.memory_propose(
        "observation",
        extract,
        "obs-f01b",
        "calibration",
        "reformulation",
        source_sentence="méthode de travail générale",
    )
    memory_mcp.memory_create_review()
    root = resolve_memory_home() / pid
    doc = json.loads((root / "memory.json").read_text(encoding="utf-8"))
    assert doc.get("entries") == []
    snap_dir = root / ".memory_state" / "reviews"
    assert list(snap_dir.glob("*.snapshot.json")), "snapshot attendu"


def test_create_review_no_apply_tool():
    pid = _on()
    memory_mcp.memory_propose(
        "observation", "obs test", "obs-f01", "", "",
        source_sentence="méthode de travail générale",
    )
    out = memory_mcp.memory_create_review()
    data = json.loads(out)
    assert data.get("review_id")
    assert "apply_hint" in data
    root = resolve_memory_home() / pid
    assert "python scripts/personal_memory_control.py" in data["apply_hint"]
    assert "--apply" in data["apply_hint"]
    assert str(root) in data["apply_hint"]
    assert (root / ".memory_state" / "reviews").is_dir()


def test_multi_context_requests_not_empty():
    pid = _on()
    _seed_pref(pid)
    memory_mcp.reset_state_for_tests()
    memory_mcp.memory_set_profile(pid, "on")
    memory_mcp.memory_grant_read_access()
    for topic in ("demo", "thé", "matin", "préf"):
        payload = _ctx(topic, "read", "800")
        assert payload["entries"], topic
        assert payload["profile_entries_total"] == 1
    miss = _ctx("café", "read", "800")
    assert miss["entries"] == []
    assert miss["matched"] == 0
    assert miss["profile_entries_total"] == 1
    assert "aiguille" in miss["hint"]


def test_memory_home_default_documented():
    from scripts.personal_memory import memory_home

    assert hasattr(memory_home, "default_memory_home")


def test_human_apply_via_control_only(tmp_path, monkeypatch):
    """Contrôleur seul peut persister après create_review MCP."""
    monkeypatch.setenv("AGENT_LAB_MEMORY_HOME", str(tmp_path / "mh"))
    memory_mcp.reset_state_for_tests()
    pid = "person-demo-ctrl"
    memory_mcp.memory_set_profile(pid, "on")
    memory_mcp.memory_propose(
        "preference", "via contrôle", "pref-ctrl", "", "",
        source_sentence="méthode de travail générale",
    )
    raw = memory_mcp.memory_create_review()
    payload = json.loads(raw)
    rid = payload["review_id"]
    root = resolve_memory_home() / pid
    profile = PersonalMemoryProfile(root)
    profile.activate()
    from scripts.personal_memory.review import ReviewStore

    store = ReviewStore(root)
    snap = store.load(rid)
    store.mark_human_confirmed(rid, f"CONFIRMER {snap.digest[:8]}")
    profile.apply_review(rid)
    doc = profile.load()
    assert any(e["id"] == "pref-ctrl" for e in doc["entries"])


def test_deactivate_invalidates_grant():
    pid = _on()
    memory_mcp.memory_grant_read_access()
    memory_mcp.memory_set_profile("", "off")
    memory_mcp.memory_set_profile(pid, "on")
    raw = memory_mcp.memory_context("demo", "read", "100")
    assert "ECHEC" in raw or "accès" in raw.lower()


def test_off_purges_inflight_reviews():
    pid = _on()
    memory_mcp.memory_propose(
        "preference", "volatil", "pref-vol", "", "",
        source_sentence="méthode de travail générale",
    )
    payload = json.loads(memory_mcp.memory_create_review())
    rid = payload["review_id"]
    memory_mcp.memory_set_profile("", "off")
    root = resolve_memory_home() / pid
    store = ReviewStore(root)
    with pytest.raises(ReviewError):
        store.load(rid)
    memory_mcp.memory_set_profile(pid, "on")
    with pytest.raises(ReviewError):
        store.load(rid)


def test_mcp_exposed_fields_closed_list():
    pid = _on()
    _seed_pref(pid)
    memory_mcp.reset_state_for_tests()
    memory_mcp.memory_set_profile(pid, "on")
    memory_mcp.memory_grant_read_access()
    payload = _ctx("demo", "read", "4000")
    assert payload["entries"]
    for item in payload["entries"]:
        for key in FORBIDDEN_EXPOSED_KEYS:
            assert key not in item
            assert key not in json.dumps(item)


def test_mcp_successive_context_budget_new_chars():
    pid = _on()
    root = resolve_memory_home() / pid
    prof = PersonalMemoryProfile(root)
    prof.activate(pid)
    topics = ["alpha", "beta", "gamma", "delta", "epsilon", "zeta"]
    for i, topic in enumerate(topics):
        from tests.test_personal_memory import _entry

        rid = prof.create_review(
            [{"op": "add", "entry": _entry(f"pref-mcp-l-{i}", "sujet " + topic + " démo", domain=topic)}]
        )
        store = ReviewStore(root)
        store.mark_human_confirmed(rid, f"CONFIRMER {store.load(rid).digest[:8]}")
        prof.apply_review(rid, from_declare=True)
    memory_mcp.reset_state_for_tests()
    memory_mcp.memory_set_profile(pid, "on")
    memory_mcp.memory_grant_read_access()
    new_chars = 0
    seen: set[str] = set()
    for topic in topics:
        chunk = _ctx(topic, "read", "800")
        assert chunk["entries"]
        for item in chunk["entries"]:
            if item["id"] not in seen:
                new_chars += len(json.dumps(item, ensure_ascii=False))
            seen.add(item["id"])
    assert new_chars <= SESSION_SELECTION_CHAR_BUDGET


def test_context_envelope_unknown_topic_vs_empty_needle():
    pid = _on()
    _seed_pref(pid)
    memory_mcp.reset_state_for_tests()
    memory_mcp.memory_set_profile(pid, "on")
    memory_mcp.memory_grant_read_access()
    miss = _ctx("preferences", "read", "4000")
    assert miss["entries"] == []
    assert miss["matched"] == 0
    assert miss["profile_entries_total"] == 1
    assert miss["topic_code"] == "preferences"
    assert "aiguille" in miss["hint"]
    hit = _ctx("", "read", "4000")
    assert hit["matched"] == 1
    assert hit["entries"][0]["id"] == "pref-mcp-seed"
    assert "hint" not in hit


def test_context_empty_profile_hint():
    _on()
    memory_mcp.memory_grant_read_access()
    payload = _ctx("", "read", "400")
    assert payload["entries"] == []
    assert payload["profile_entries_total"] == 0
    assert "persistée" in payload["hint"]


def test_status_candidate_previews_without_review():
    _on()
    stmt = "Vivian aime les cèpes en démo"
    memory_mcp.memory_propose(
        "preference", stmt, "pref-cepes", "demo", "",
        source_sentence="méthode de travail générale",
    )
    raw = memory_mcp.memory_status()
    assert stmt not in raw
    data = json.loads(raw)
    assert data["candidates"] == 1
    assert "id" not in data["candidate_previews"][0]
    assert "pref-cepes" not in raw
    assert "statement" not in data["candidate_previews"][0]
    assert data["pending_reviews"] == []


def test_status_pending_reviews_and_stale():
    pid = _on()
    memory_mcp.memory_propose(
        "preference", "champignons démo", "pref-champ", "demo", "",
        source_sentence="méthode de travail générale",
    )
    created = json.loads(memory_mcp.memory_create_review())
    rid = created["review_id"]
    before_raw = memory_mcp.memory_status()
    assert "champignons démo" not in before_raw
    before = json.loads(before_raw)
    assert before["pending_reviews"]
    assert before["pending_reviews"][0]["review_id"] == rid
    assert before["pending_reviews"][0]["stale"] is False
    assert before["pending_reviews"][0]["actionable"] is True
    op0 = before["pending_reviews"][0]["operations"][0]
    assert "statement" not in op0
    assert "entry_id" not in op0
    assert "pref-champ" not in before_raw
    assert before["entry_previews"] == []
    _seed_pref(pid)
    after = json.loads(memory_mcp.memory_status())
    pending = {row["review_id"]: row for row in after["pending_reviews"]}
    assert rid in pending
    assert pending[rid]["stale"] is True
    assert pending[rid]["actionable"] is False
    assert after["profile_entries_total"] == 1
    assert after["entry_previews"] == []
    assert after["pending_ignored"] == 1
    assert "grant" in after["hint"]
    consumed = [
        row for row in after["pending_reviews"] if row["review_id"] != rid
    ]
    assert not consumed


def test_status_hides_review_statement_until_grant():
    secret = "statement-fictif-secret-demo-7f3a"
    _on()
    memory_mcp.memory_propose(
        "preference", secret, "pref-hide", "demo", "",
        source_sentence="méthode de travail générale",
    )
    memory_mcp.memory_create_review()
    locked = memory_mcp.memory_status()
    assert secret not in locked
    memory_mcp.memory_grant_read_access()
    granted_raw = memory_mcp.memory_status()
    assert secret in granted_raw
    granted = json.loads(granted_raw)
    ops = granted["pending_reviews"][0]["operations"][0]
    assert ops.get("statement") == secret or ops.get("entry", {}).get("statement") == secret


def test_status_hides_candidate_statement_until_grant():
    secret = "candidat-ram-secret-b2c9"
    _on()
    memory_mcp.memory_propose(
        "observation", secret, "obs-hide", "demo", "",
        source_sentence="méthode de travail générale",
    )
    raw = memory_mcp.memory_status()
    assert secret not in raw
    assert secret not in raw
    assert '"statement"' not in raw
    memory_mcp.memory_grant_read_access()
    data = json.loads(memory_mcp.memory_status())
    assert data["candidate_previews"][0]["statement"] == secret


def test_context_profile_entries_total_excludes_contested_obsolete():
    pid = _on()
    root = resolve_memory_home() / pid
    prof = PersonalMemoryProfile(root)
    prof.activate(pid)
    from tests.test_personal_memory import _entry

    for eid, state in (("pref-vis", "documented"), ("pref-cont", "contested"), ("pref-obs", "obsolete")):
        ent = _entry(eid, f"texte {eid}", epistemic={"state": state, "reason": "test"})
        rid = prof.create_review([{"op": "add", "entry": ent}])
        store = ReviewStore(root)
        store.mark_human_confirmed(rid, f"CONFIRMER {store.load(rid).digest[:8]}")
        prof.apply_review(rid, from_declare=True)
    memory_mcp.reset_state_for_tests()
    memory_mcp.memory_set_profile(pid, "on")
    memory_mcp.memory_grant_read_access()
    payload = _ctx("", "read", "4000")
    assert payload["profile_entries_total"] == 1
    assert len(prof.load()["entries"]) == 3


def test_grant_returns_persisted_previews():
    pid = _on()
    _seed_pref(pid)
    memory_mcp.reset_state_for_tests()
    memory_mcp.memory_set_profile(pid, "on")
    granted = json.loads(memory_mcp.memory_grant_read_access())
    assert granted["access_granted"] is True
    assert granted["profile_entries_total"] == 1
    assert granted["entry_previews"][0]["id"] == "pref-mcp-seed"
    assert granted["entry_previews"][0]["statement"] == "préfère le thé le matin demo"
    assert "entry_previews est le profil" in granted["hint"]
    status = json.loads(memory_mcp.memory_status())
    assert status["entry_previews"] == granted["entry_previews"]
