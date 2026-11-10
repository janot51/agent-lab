"""Garde-fous profil : faits d'affaire, leçon≠fait, oubli (C2bis / B6). Données fictives."""
from __future__ import annotations

import json

import pytest

from scripts.personal_memory.engine import PersonalMemoryProfile
from scripts.personal_memory.errors import CodedMemoryError
from scripts.personal_memory.ids import entry_id_for_candidate
from scripts.personal_memory.review import ReviewStore
from tests.test_personal_memory import _add, _entry, _human_confirm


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
    from scripts.personal_memory.affair_registry import known_affair_name_tokens

    known_affair_name_tokens.cache_clear()
    yield
    known_affair_name_tokens.cache_clear()


@pytest.fixture
def affair_names(monkeypatch):
    from scripts.personal_memory.affair_registry import known_affair_name_tokens

    monkeypatch.setenv("AGENT_LAB_MEMORY_AFFAIR_NAMES", "Orion,Vega")
    known_affair_name_tokens.cache_clear()


@pytest.mark.usefixtures("affair_names")
def test_C2bis_verbatim_fact_refused(profile):
    stmt = "Dans le projet Orion, la marge est de 3 W"
    with pytest.raises(CodedMemoryError, match="PROFILE_GUARD"):
        profile.propose_candidate(_entry("pref-c2a", stmt))


@pytest.mark.usefixtures("affair_names")
def test_C2bis_paraphrase_with_figures_refused(profile):
    stmt = "Sur Orion la marge thermique vaut 3 W en nominal"
    with pytest.raises(CodedMemoryError, match="PROFILE_GUARD_"):
        profile.propose_candidate(_entry("pref-c2b", stmt))


@pytest.mark.usefixtures("affair_names")
def test_C2bis_affair_name_without_unit_refused(profile):
    stmt = "Le dossier Orion impose une validation avant livraison"
    with pytest.raises(CodedMemoryError, match="PROFILE_GUARD_AFFAIR_NAME"):
        profile.propose_candidate(_entry("pref-c2c", stmt))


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


@pytest.mark.usefixtures("affair_names")
def test_canary_token_not_in_profile_store(profile, profile_root):
    canary = "ORION-CANARY-7731"
    source = f"note interne {canary} marge 3 W"
    lesson = "vérifier les marges sur un cas concret avant de conclure"
    ent = _entry("obs-can", lesson, kind="observation")
    profile.propose_candidate(ent, source_sentence=source)
    rid = profile.create_review_from_candidates()
    _human_confirm(profile, rid)
    profile.apply_review(rid)
    blob = (profile_root / "memory.json").read_text(encoding="utf-8")
    assert canary not in blob
    profile.grant_access()
    ctx = profile.read_context("", "read", max_chars=4000)
    assert canary not in json.dumps(ctx, ensure_ascii=False)
    profile.grant_access()
    raw = profile.load()
    for rev in ReviewStore(profile_root).dir.glob("*.snapshot.json"):
        assert canary not in rev.read_text(encoding="utf-8")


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
    assert snap.operations[0]["id"] == "pref-fgt-ok"
    _human_confirm(profile, rid)
    profile.complete_forget_after_review(rid, "pref-fgt-ok")
    assert not any(e["id"] == "pref-fgt-ok" for e in profile.load()["entries"])
