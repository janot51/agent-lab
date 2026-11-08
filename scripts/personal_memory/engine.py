from __future__ import annotations

import json
import os
from copy import deepcopy
from pathlib import Path
from typing import Any

from scripts.personal_memory.constants import (
    MAX_CONTEXT_CHARS,
    MAX_STATEMENT_LEN,
    SESSION_SELECTION_CHAR_BUDGET,
)
from scripts.personal_memory.export_import import export_minimal, import_preview
from scripts.personal_memory.md_view import render_markdown_view
from scripts.personal_memory.paths import MemoryError, assert_profile_root_allowed
from scripts.personal_memory.review import ReviewError, ReviewStore, apply_operations
from scripts.personal_memory.selection import SelectionError, assert_exposed_only, select_entries
from scripts.personal_memory.store import (
    MemoryStore,
    backup_path,
    empty_document,
    incomplete_purge_flag,
    memory_path,
    state_path,
    utc_now,
    view_path,
)
from scripts.personal_memory.validate import validate_document

# Permissions simulées (M1) — jamais modifiées par des préférences mémoire.
_FAKE_KILO_PERMISSIONS: dict[str, str] = {"lab_wiki_stage": "ask", "edit": "deny"}


class PersonalMemoryProfile:
    def __init__(self, root: Path):
        assert_profile_root_allowed(root)
        self.root = root.resolve()
        self.store = MemoryStore(self.root)
        self.reviews = ReviewStore(self.root)
        self.enabled = True
        self.access_granted = False
        self.session_chars_used = 0
        self._candidates: list[dict[str, Any]] = []
        self._purge_incomplete = False

    def permissions_snapshot(self) -> dict[str, str]:
        return dict(_FAKE_KILO_PERMISSIONS)

    def activate(self, profile_id: str | None = None) -> None:
        self.enabled = True
        if not memory_path(self.root).is_file():
            doc = empty_document(profile_id)
            self.store.save(doc, expected_revision=None)

    def deactivate(self) -> None:
        self.enabled = False
        self.access_granted = False
        self._candidates.clear()
        self.reviews.clear_volatile()

    def _require_on(self) -> None:
        if not self.enabled:
            raise MemoryError("mémoire désactivée")

    def load(self) -> dict[str, Any]:
        self._require_on()
        return self.store.load()

    def grant_access(self) -> None:
        self._require_on()
        self.access_granted = True
        self.session_chars_used = 0

    def revoke_access(self) -> None:
        self.access_granted = False

    def read_context(self, topic_code: str, purpose_code: str, max_chars: int = MAX_CONTEXT_CHARS) -> list[dict[str, Any]]:
        self._require_on()
        if not self.access_granted:
            raise SelectionError("accès non autorisé explicitement")
        remaining = SESSION_SELECTION_CHAR_BUDGET - self.session_chars_used
        if remaining <= 0:
            return []
        doc = self.load()
        entries, used = select_entries(
            doc["entries"],
            topic_code=topic_code,
            purpose_code=purpose_code,
            max_chars=max_chars,
            session_budget_remaining=remaining,
        )
        assert_exposed_only(entries)
        self.session_chars_used += used
        return entries

    def propose_candidate(self, entry: dict[str, Any]) -> dict[str, Any]:
        self._require_on()
        cand = deepcopy(entry)
        cand.setdefault("retention", {})["authorization"] = "not_authorized"
        if cand.get("kind") not in {"preference", "observation"}:
            raise MemoryError("kind invalide")
        if len(cand.get("statement", "")) > MAX_STATEMENT_LEN:
            raise MemoryError("statement trop long")
        self._candidates.append(cand)
        return cand

    def create_review_from_candidates(self) -> str:
        self._require_on()
        doc = self.load()
        ops = []
        for c in self._candidates:
            item = deepcopy(c)
            item.pop("retention", None)
            ops.append({"op": "add", "entry": item})
        if not ops:
            raise ReviewError("aucun candidat")
        snap = self.reviews.create(
            profile_id=doc["profile_id"],
            expected_revision=doc["revision"],
            operations=ops,
        )
        return snap.review_id

    def create_review(self, operations: list[dict[str, Any]]) -> str:
        self._require_on()
        doc = self.load()
        snap = self.reviews.create(
            profile_id=doc["profile_id"],
            expected_revision=doc["revision"],
            operations=operations,
        )
        return snap.review_id

    def human_confirm_review(self, review_id: str) -> None:
        self.reviews.mark_human_confirmed(review_id)

    def apply_review(self, review_id: str, *, approved: bool | None = None) -> dict[str, Any]:
        self._require_on()
        doc = self.load()
        snap = self.reviews.load(review_id)
        self.reviews.assert_applyable(snap, doc, approved_flag=approved)
        new_doc = apply_operations(
            doc, snap.operations, review_ref=snap.review_id, review_digest=snap.digest
        )
        self.store.save(new_doc, expected_revision=doc["revision"])
        self.reviews.mark_consumed(review_id)
        self._candidates.clear()
        render_markdown_view(new_doc, view_path(self.root))
        return new_doc

    def contest_entry(self, entry_id: str, reason: str) -> None:
        self._require_on()
        doc = self.load()
        base_rev = doc["revision"]
        for e in doc["entries"]:
            if e["id"] == entry_id:
                e["epistemic"] = {"state": "contested", "reason": reason[:500]}
                e["updated_at"] = utc_now()
                doc["revision"] = base_rev + 1
                doc["updated_at"] = utc_now()
                self.store.save(doc, expected_revision=base_rev)
                return
        raise MemoryError("entrée absente")

    def correct_entry_via_review(self, entry_id: str, statement: str) -> str:
        self._require_on()
        ops = [
            {
                "op": "update",
                "id": entry_id,
                "statement": statement,
                "epistemic": {"state": "hypothesis", "reason": "correction revue"},
                "revision_kind": "correction",
            }
        ]
        return self.create_review(ops)

    def forget_entry(self, entry_id: str) -> None:
        self._require_on()
        rid = self.create_review([{"op": "delete", "id": entry_id}])
        self.human_confirm_review(rid)
        doc = self.apply_review(rid)
        self._purge_managed_copies(entry_id)
        render_markdown_view(doc, view_path(self.root))

    def _purge_managed_copies(self, entry_id: str) -> None:
        self.store.remove_view()
        bak = backup_path(self.root)
        flag = incomplete_purge_flag(self.root)
        try:
            if bak.is_file():
                data = json.loads(bak.read_text(encoding="utf-8"))
                data["entries"] = [e for e in data.get("entries", []) if e.get("id") != entry_id]
                bak.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
            for rev in self.reviews.dir.glob("*.json"):
                if entry_id in rev.read_text(encoding="utf-8"):
                    rev.unlink()
        except OSError:
            flag.parent.mkdir(parents=True, exist_ok=True)
            flag.write_text(entry_id, encoding="utf-8")
            raise MemoryError("effacement incomplet") from None
        if flag.is_file():
            flag.unlink(missing_ok=True)
        doc = self.load()
        render_markdown_view(doc, view_path(self.root))

    def restore_from_backup_prepare(
        self, *, allow_deleted_ids: frozenset[str] | None = None
    ) -> str:
        self._require_on()
        bak = backup_path(self.root)
        if not bak.is_file():
            raise MemoryError("backup géré absent")
        incoming = json.loads(bak.read_text(encoding="utf-8"))
        current = self.load()
        deleted = {d["id"] for d in current.get("deleted_ids", [])}
        allow = allow_deleted_ids or frozenset()
        blocked = {e["id"] for e in incoming.get("entries", []) if e["id"] in deleted} - set(allow)
        if blocked:
            raise MemoryError(f"restauration bloque IDs supprimés : {sorted(blocked)}")
        for e in incoming.get("entries", []):
            e.pop("retention", None)
        incoming["profile_id"] = current["profile_id"]
        incoming["revision"] = current["revision"]
        return self.create_review([{"op": "replace_document", "document": incoming}])

    def export_bundle(self, dest: Path) -> dict[str, Any]:
        self._require_on()
        return export_minimal(self.root, dest)

    def prepare_import_review(self, src_dir: Path, *, allow_resurrect_ids: frozenset[str] | None = None) -> str:
        self._require_on()
        current = self.load()
        preview = import_preview(src_dir, current)
        allow = allow_resurrect_ids or frozenset()
        blocked = set(preview["blocked_deleted_ids"]) - set(allow)
        if blocked:
            raise MemoryError(f"import bloque : {sorted(blocked)}")
        incoming = json.loads((src_dir / "memory.json").read_text(encoding="utf-8"))
        incoming.setdefault("entries", [])
        incoming.setdefault("deleted_ids", [])
        incoming.setdefault("updated_at", utc_now())
        incoming["profile_id"] = current["profile_id"]
        try:
            validate_document(incoming)
        except MemoryError as exc:
            raise MemoryError(f"import invalide : {exc}") from exc
        merged_deleted = {d["id"]: d for d in current.get("deleted_ids", [])}
        for d in incoming.get("deleted_ids", []):
            merged_deleted.setdefault(d["id"], d)
        incoming["deleted_ids"] = list(merged_deleted.values())
        incoming["profile_id"] = current["profile_id"]
        incoming["revision"] = current["revision"]
        for e in incoming.get("entries", []):
            e.pop("retention", None)
        ops = [{"op": "replace_document", "document": incoming}]
        return self.create_review(ops)

    def apply_review_replace(self, review_id: str, *, approved: bool | None = None) -> dict[str, Any]:
        snap = self.reviews.load(review_id)
        doc = self.load()
        self.reviews.assert_applyable(snap, doc, approved_flag=approved)
        new_doc = apply_operations(
            doc, snap.operations, review_ref=snap.review_id, review_digest=snap.digest
        )
        validate_document(new_doc)
        self.store.save(new_doc, expected_revision=doc["revision"])
        self.reviews.mark_consumed(review_id)
        render_markdown_view(new_doc, view_path(self.root))
        return new_doc

    def import_bundle(self, src_dir: Path, *, allow_resurrect_ids: frozenset[str] | None = None) -> str:
        return self.prepare_import_review(src_dir, allow_resurrect_ids=allow_resurrect_ids)

    def simulate_crash_mid_write(self) -> None:
        path = memory_path(self.root)
        tmp = path.with_suffix(".json.tmp")
        path.unlink(missing_ok=True)
        tmp.write_text("{", encoding="utf-8")

    def complete_purge_after_crash(self) -> None:
        flag = incomplete_purge_flag(self.root)
        if flag.is_file():
            flag.unlink()
        self.store.load()
