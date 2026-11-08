from __future__ import annotations

import json
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
from uuid import uuid4

from scripts.personal_memory.canon import digest_sha256
from scripts.personal_memory.constants import REVIEWS_DIR, SNAPSHOT_TTL_SECONDS, STATE_DIR
from scripts.personal_memory.paths import MemoryError


class ReviewError(Exception):
    pass


@dataclass
class ReviewSnapshot:
    review_id: str
    profile_id: str
    expected_revision: int
    operations: list[dict[str, Any]]
    digest: str
    created_at: str
    expires_at: str
    human_confirmed: bool = False
    consumed: bool = False

    def canonical_payload(self) -> dict[str, Any]:
        return {
            "profile_id": self.profile_id,
            "expected_revision": self.expected_revision,
            "operations": self.operations,
        }

    def verify_digest(self) -> None:
        if digest_sha256(self.canonical_payload()) != self.digest:
            raise ReviewError("empreinte invalide")


class ReviewStore:
    def __init__(self, root: Path):
        self.dir = root / STATE_DIR / REVIEWS_DIR
        self.dir.mkdir(parents=True, exist_ok=True)

    def _path(self, review_id: str) -> Path:
        return self.dir / f"{review_id}.json"

    def create(
        self,
        *,
        profile_id: str,
        expected_revision: int,
        operations: list[dict[str, Any]],
    ) -> ReviewSnapshot:
        now = datetime.now(timezone.utc)
        exp = now.timestamp() + SNAPSHOT_TTL_SECONDS
        payload = {
            "profile_id": profile_id,
            "expected_revision": expected_revision,
            "operations": operations,
        }
        snap = ReviewSnapshot(
            review_id=f"review-demo-{uuid4().hex[:10]}",
            profile_id=profile_id,
            expected_revision=expected_revision,
            operations=json.loads(json.dumps(operations)),
            digest=digest_sha256(payload),
            created_at=now.replace(microsecond=0).isoformat(),
            expires_at=datetime.fromtimestamp(exp, timezone.utc).replace(microsecond=0).isoformat(),
        )
        path = self._path(snap.review_id)
        if path.exists():
            raise ReviewError("collision review_id")
        path.write_text(json.dumps(snap.__dict__, ensure_ascii=False, indent=2), encoding="utf-8")
        return snap

    def load(self, review_id: str) -> ReviewSnapshot:
        path = self._path(review_id)
        if not path.is_file():
            raise ReviewError("review introuvable")
        data = json.loads(path.read_text(encoding="utf-8"))
        snap = ReviewSnapshot(**data)
        snap.verify_digest()
        return snap

    def mark_human_confirmed(self, review_id: str) -> ReviewSnapshot:
        snap = self.load(review_id)
        if self._expired(snap):
            raise ReviewError("review expirée")
        snap.human_confirmed = True
        self._path(review_id).write_text(
            json.dumps(snap.__dict__, ensure_ascii=False, indent=2), encoding="utf-8"
        )
        return snap

    def mark_consumed(self, review_id: str) -> None:
        snap = self.load(review_id)
        snap.consumed = True
        self._path(review_id).write_text(
            json.dumps(snap.__dict__, ensure_ascii=False, indent=2), encoding="utf-8"
        )

    def _expired(self, snap: ReviewSnapshot) -> bool:
        exp = datetime.fromisoformat(snap.expires_at)
        return datetime.now(timezone.utc) > exp

    def assert_applyable(self, snap: ReviewSnapshot, doc: dict[str, Any], *, approved_flag: bool | None = None) -> None:
        if approved_flag is not None:
            raise ReviewError("approbation booléenne interdite")
        if snap.consumed:
            raise ReviewError("review déjà consommée")
        if not snap.human_confirmed:
            raise ReviewError("approbation humaine absente")
        if self._expired(snap):
            raise ReviewError("review expirée")
        if snap.profile_id != doc.get("profile_id"):
            raise ReviewError("profil différent")
        if snap.expected_revision != doc.get("revision"):
            raise ReviewError("révision différente")
        snap.verify_digest()

    def clear_volatile(self) -> None:
        if self.dir.is_dir():
            for p in self.dir.glob("*.json"):
                p.unlink()


def apply_operations(doc: dict[str, Any], operations: list[dict[str, Any]], *, review_ref: str, review_digest: str) -> dict[str, Any]:
    from scripts.personal_memory.store import utc_now

    doc = json.loads(json.dumps(doc))
    now = utc_now()
    for op in operations:
        kind = op.get("op")
        if kind == "add":
            entry = op["entry"]
            entry["retention"] = {
                "authorization": "authorized",
                "authorized_at": now,
                "review_ref": review_ref,
                "review_digest": review_digest,
            }
            if "revisions" not in entry:
                entry["revisions"] = []
            doc["entries"].append(entry)
        elif kind == "update":
            entry_id = op["id"]
            for e in doc["entries"]:
                if e["id"] == entry_id:
                    if op.get("statement") is not None:
                        e["statement"] = op["statement"]
                    if op.get("epistemic") is not None:
                        e["epistemic"] = op["epistemic"]
                    e["updated_at"] = now
                    e.setdefault("revisions", []).append(
                        {"at": now, "kind": op.get("revision_kind", "correction"), "review_ref": review_ref}
                    )
                    break
            else:
                raise MemoryError(f"entrée absente : {entry_id}")
        elif kind == "delete":
            entry_id = op["id"]
            doc["entries"] = [e for e in doc["entries"] if e["id"] != entry_id]
            doc["deleted_ids"].append({"id": entry_id, "deleted_at": now})
        elif kind == "replace_document":
            incoming = json.loads(json.dumps(op["document"]))
            incoming["updated_at"] = now
            for e in incoming.get("entries", []):
                e["retention"] = {
                    "authorization": "authorized",
                    "authorized_at": now,
                    "review_ref": review_ref,
                    "review_digest": review_digest,
                }
            doc.clear()
            doc.update(incoming)
        else:
            raise MemoryError(f"opération inconnue : {kind}")
    doc["revision"] = int(doc.get("revision", 0)) + 1
    doc["updated_at"] = now
    return doc
