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
    rows = json.loads(memory_mcp.memory_context("demo", "read", "500"))
    assert isinstance(rows, list)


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
    prof.apply_review(rid)


def test_F01_no_persist_without_human_apply():
    pid = _on()
    memory_mcp.memory_grant_read_access()
    stmt = "Je préfère le café noir fictif issu affaire"
    memory_mcp.memory_propose("preference", stmt, "pref-f01", "demo", "extrait simulé")
    memory_mcp.memory_create_review()
    root = resolve_memory_home() / pid
    doc = json.loads((root / "memory.json").read_text(encoding="utf-8"))
    assert not any(e["id"] == "pref-f01" for e in doc.get("entries", []))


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
    memory_mcp.memory_propose("observation", extract, "obs-f01b", "calibration", "reformulation")
    memory_mcp.memory_create_review()
    root = resolve_memory_home() / pid
    doc = json.loads((root / "memory.json").read_text(encoding="utf-8"))
    assert doc.get("entries") == []
    snap_dir = root / ".memory_state" / "reviews"
    assert list(snap_dir.glob("*.snapshot.json")), "snapshot attendu"


def test_create_review_no_apply_tool():
    pid = _on()
    memory_mcp.memory_propose("observation", "obs test", "obs-f01", "", "")
    out = memory_mcp.memory_create_review()
    data = json.loads(out)
    assert data.get("review_id")
    assert "apply_hint" in data
    assert "personal_memory_control" in data["apply_hint"]
    root = resolve_memory_home() / pid
    assert (root / ".memory_state" / "reviews").is_dir()


def test_multi_context_requests_not_empty():
    pid = _on()
    _seed_pref(pid)
    memory_mcp.reset_state_for_tests()
    memory_mcp.memory_set_profile(pid, "on")
    memory_mcp.memory_grant_read_access()
    for topic in ("demo", "thé", "matin", "préf", "vivian", "café"):
        rows = json.loads(memory_mcp.memory_context(topic, "read", "800"))
        assert isinstance(rows, list)


def test_memory_home_default_documented():
    from scripts.personal_memory import memory_home

    assert hasattr(memory_home, "default_memory_home")


def test_human_apply_via_control_only(tmp_path, monkeypatch):
    """Contrôleur seul peut persister après create_review MCP."""
    monkeypatch.setenv("AGENT_LAB_MEMORY_HOME", str(tmp_path / "mh"))
    memory_mcp.reset_state_for_tests()
    pid = "person-demo-ctrl"
    memory_mcp.memory_set_profile(pid, "on")
    memory_mcp.memory_propose("preference", "via contrôle", "pref-ctrl", "", "")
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
    memory_mcp.memory_propose("preference", "volatil", "pref-vol", "", "")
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
    rows = json.loads(memory_mcp.memory_context("demo", "read", "4000"))
    assert rows
    for item in rows:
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
        prof.apply_review(rid)
    memory_mcp.reset_state_for_tests()
    memory_mcp.memory_set_profile(pid, "on")
    memory_mcp.memory_grant_read_access()
    new_chars = 0
    seen: set[str] = set()
    for topic in topics:
        chunk = json.loads(memory_mcp.memory_context(topic, "read", "800"))
        assert chunk
        for item in chunk:
            if item["id"] not in seen:
                new_chars += len(json.dumps(item, ensure_ascii=False))
            seen.add(item["id"])
    assert new_chars <= SESSION_SELECTION_CHAR_BUDGET
