from __future__ import annotations

import json
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
from uuid import uuid4

from scripts.personal_memory.atomic_io import atomic_write_text
from scripts.personal_memory.canon import digest_sha256
from scripts.personal_memory.constants import REVIEWS_DIR, SNAPSHOT_TTL_SECONDS, STATE_DIR
from scripts.personal_memory.paths import MemoryError


class ReviewError(Exception):
    pass


def _origin_is_declared(origin: object) -> bool:
    if not isinstance(origin, dict):
        return False
    mode = str(origin.get("mode") or "").casefold()
    actor = str(origin.get("actor") or "").casefold()
    return mode == "declared" or actor == "user"


def _add_is_declared(op: dict[str, Any]) -> bool:
    """Ajout declared/user. Un replace_document n'est pas une déclaration."""
    if op.get("op") != "add":
        return False
    if _origin_is_declared(op.get("origin")):
        return True
    entry = op.get("entry")
    return isinstance(entry, dict) and _origin_is_declared(entry.get("origin"))


def snapshot_is_declared(data: dict[str, Any]) -> bool:
    """Revue issue de declare, ou ajout d'origine declared/user.

    Un import ou une restauration (replace_document) n'est pas purgé pour
    cela, même si le document contient une préférence déjà déclarée.
    """
    if data.get("origin_channel") == "declare":
        return True
    for op in data.get("operations") or []:
        if isinstance(op, dict) and _add_is_declared(op):
            return True
    return False


def _entry_comparable(entry: dict[str, Any]) -> dict[str, Any]:
    """Ligne comparable : retention et updated_at ne comptent pas."""
    row = json.loads(json.dumps(entry))
    row.pop("retention", None)
    row.pop("updated_at", None)
    return row


def declared_entries_missing(
    operations: list[dict[str, Any]], current: dict[str, Any]
) -> list[dict[str, Any]]:
    """Préférences declared qu'un replace_document ne doit pas appliquer.

    Un id oublié reste bloqué. Une ligne qui devient declared ou user alors
    que le profil ne la tient pas pour telle est bloquée. Une préférence
    déclarée déjà présente est bloquée si un champ autre que retention ou
    updated_at change. Un id declared ou user absent du profil n'est admis
    que si le profil n'a ni entrée ni deleted_ids.
    """
    deleted = {
        str(row.get("id"))
        for row in (current.get("deleted_ids") or [])
        if isinstance(row, dict) and row.get("id")
    }
    by_id = {
        row.get("id"): row
        for row in (current.get("entries") or [])
        if isinstance(row, dict)
    }
    blocked: list[dict[str, Any]] = []
    for op in operations:
        if not isinstance(op, dict) or op.get("op") != "replace_document":
            continue
        document = op.get("document")
        if not isinstance(document, dict):
            continue
        for row in document.get("entries") or []:
            if not isinstance(row, dict):
                continue
            current_row = by_id.get(row.get("id"))
            incoming_declared = _origin_is_declared(row.get("origin"))
            current_declared = isinstance(current_row, dict) and _origin_is_declared(
                current_row.get("origin")
            )
            if incoming_declared and str(row.get("id") or "") in deleted:
                blocked.append(row)
                continue
            if current_row is None:
                has_entries = any(
                    isinstance(item, dict) for item in (current.get("entries") or [])
                )
                fresh = not has_entries and not deleted
                if incoming_declared and not fresh:
                    blocked.append(row)
                continue
            if incoming_declared and not current_declared:
                blocked.append(row)
                continue
            if current_declared and _entry_comparable(row) != _entry_comparable(current_row):
                blocked.append(row)
    return blocked


THREAT_MODEL = """
Menace modèle M1 : un acteur disposant des droits OS sur le répertoire profil
peut modifier ou supprimer librement memory.json, snapshots et marqueurs.
Les marqueurs .confirmed / .consumed et l'empreinte liant created_at/expires_at
protègent contre les mutations accidentelles et les erreurs de processus/tests,
pas contre un attaquant même compte qui édite les fichiers à volonté.
"""


@dataclass(frozen=True)
class ReviewSnapshot:
    review_id: str
    profile_id: str
    expected_revision: int
    operations: list[dict[str, Any]]
    created_at: str
    expires_at: str
    digest: str
    origin_channel: str = ""

    def canonical_payload(self) -> dict[str, Any]:
        payload = {
            "profile_id": self.profile_id,
            "expected_revision": self.expected_revision,
            "operations": self.operations,
            "created_at": self.created_at,
            "expires_at": self.expires_at,
        }
        if self.origin_channel:
            payload["origin_channel"] = self.origin_channel
        return payload

    def verify_digest(self) -> None:
        if digest_sha256(self.canonical_payload()) != self.digest:
            raise ReviewError("empreinte invalide ou snapshot altéré")


class ReviewStore:
    def __init__(self, root: Path):
        self.dir = root / STATE_DIR / REVIEWS_DIR
        self.dir.mkdir(parents=True, exist_ok=True)

    def _snapshot_path(self, review_id: str) -> Path:
        return self.dir / f"{review_id}.snapshot.json"

    def _confirmed_path(self, review_id: str) -> Path:
        return self.dir / f"{review_id}.confirmed"

    def _consumed_path(self, review_id: str) -> Path:
        return self.dir / f"{review_id}.consumed"

    def create(
        self,
        *,
        profile_id: str,
        expected_revision: int,
        operations: list[dict[str, Any]],
        origin_channel: str = "",
    ) -> ReviewSnapshot:
        now = datetime.now(timezone.utc)
        exp = now.timestamp() + SNAPSHOT_TTL_SECONDS
        created_at = now.replace(microsecond=0).isoformat()
        expires_at = (
            datetime.fromtimestamp(exp, timezone.utc).replace(microsecond=0).isoformat()
        )
        ops = json.loads(json.dumps(operations))
        payload = {
            "profile_id": profile_id,
            "expected_revision": expected_revision,
            "operations": ops,
            "created_at": created_at,
            "expires_at": expires_at,
        }
        if origin_channel:
            payload["origin_channel"] = origin_channel
        digest = digest_sha256(payload)
        review_id = f"review-demo-{uuid4().hex[:10]}"
        snap = ReviewSnapshot(
            review_id=review_id,
            profile_id=profile_id,
            expected_revision=expected_revision,
            operations=ops,
            created_at=created_at,
            expires_at=expires_at,
            digest=digest,
            origin_channel=origin_channel,
        )
        path = self._snapshot_path(review_id)
        if path.exists():
            raise ReviewError("collision review_id")
        atomic_write_text(path, json.dumps(snap.__dict__, ensure_ascii=False, indent=2) + "\n")
        return snap

    def purge_unapplied_declarations(self) -> list[str]:
        """Efface les revues declare et les ajouts declared non appliqués.

        L'appelant doit avoir vérifié le terminal avant. Un import ou une
        restauration n'est pas effacé ici.
        """
        removed: list[str] = []
        for path in list(self.dir.glob("*.snapshot.json")):
            rid = path.name[: -len(".snapshot.json")]
            if self._consumed_path(rid).is_file():
                continue
            try:
                data = json.loads(path.read_text(encoding="utf-8"))
            except (OSError, json.JSONDecodeError):
                continue
            if isinstance(data, dict) and snapshot_is_declared(data):
                self.delete(rid)
                removed.append(rid)
        return removed

    def delete(self, review_id: str) -> None:
        for path in (
            self._snapshot_path(review_id),
            self._confirmed_path(review_id),
            self._consumed_path(review_id),
        ):
            path.unlink(missing_ok=True)

    def load(self, review_id: str) -> ReviewSnapshot:
        path = self._snapshot_path(review_id)
        if not path.is_file():
            raise ReviewError("review introuvable")
        data = json.loads(path.read_text(encoding="utf-8"))
        snap = ReviewSnapshot(**data)
        snap.verify_digest()
        return snap

    def list_pending(self, *, current_revision: int | None = None) -> list[dict[str, Any]]:
        rows: list[dict[str, Any]] = []
        for path in sorted(self.dir.glob("*.snapshot.json")):
            rid = path.name[: -len(".snapshot.json")]
            if self._consumed_path(rid).is_file():
                continue
            try:
                snap = self.load(rid)
            except ReviewError:
                continue
            ops: list[dict[str, Any]] = []
            for op in snap.operations:
                item: dict[str, Any] = {"op": op.get("op")}
                if isinstance(op.get("id"), str):
                    item["id"] = op["id"]
                entry = op.get("entry") if isinstance(op.get("entry"), dict) else {}
                if entry.get("id"):
                    item["entry_id"] = entry["id"]
                if entry.get("kind"):
                    item["kind"] = entry["kind"]
                if entry.get("statement"):
                    item["statement"] = entry["statement"]
                ops.append(item)
            try:
                confirmed = self.is_confirmed(rid)
            except ReviewError:
                confirmed = False
            rows.append(
                {
                    "review_id": rid,
                    "digest": snap.digest,
                    "expires_at": snap.expires_at,
                    "expected_revision": snap.expected_revision,
                    "expired": self._expired(snap),
                    "stale": (
                        current_revision is not None
                        and snap.expected_revision != current_revision
                    ),
                    "confirmed": confirmed,
                    "operations": ops,
                }
            )
        return rows

    def pending_summaries(self) -> list[str]:
        rows: list[str] = []
        for item in self.list_pending():
            status = "expirée" if item["expired"] else "en attente"
            rows.append(f"{item['review_id']} ({status}, digest {item['digest'][:8]})")
        return rows

    def _missing_message(self) -> str:
        rows = self.pending_summaries()
        if not rows:
            return "review introuvable ; aucune revue en attente"
        return "review introuvable ; en attente : " + " ; ".join(rows)

    def resolve(self, token: str) -> ReviewSnapshot:
        """Accepte le review_id exact, un préfixe unique du digest (≥ 8), ou le suffixe uuid."""
        needle = (token or "").strip()
        if not needle:
            raise ReviewError(self._missing_message())
        if self._snapshot_path(needle).is_file():
            return self.load(needle)
        if len(needle) < 8:
            raise ReviewError(
                "identifiant trop court (review_id ou ≥ 8 caractères du digest). "
                + self._missing_message()
            )
        needle_cf = needle.casefold()
        hits: list[str] = []
        for path in sorted(self.dir.glob("*.snapshot.json")):
            rid = path.name[: -len(".snapshot.json")]
            try:
                snap = self.load(rid)
            except ReviewError:
                continue
            suffix = rid.rsplit("-", 1)[-1]
            if snap.digest.casefold().startswith(needle_cf) or suffix.casefold().startswith(
                needle_cf
            ):
                hits.append(rid)
        if len(hits) == 1:
            return self.load(hits[0])
        if len(hits) > 1:
            raise ReviewError("review ambiguë : " + ", ".join(hits) + ". " + self._missing_message())
        raise ReviewError(self._missing_message())

    def _expired(self, snap: ReviewSnapshot) -> bool:
        exp = datetime.fromisoformat(snap.expires_at)
        return datetime.now(timezone.utc) > exp

    def is_confirmed(self, review_id: str) -> bool:
        snap = self.load(review_id)
        path = self._confirmed_path(review_id)
        if not path.is_file():
            return False
        return path.read_text(encoding="utf-8").strip() == snap.digest

    def is_consumed(self, review_id: str) -> bool:
        return self._consumed_path(review_id).is_file()

    def mark_human_confirmed(self, review_id: str, confirmation: str) -> ReviewSnapshot:
        snap = self.load(review_id)
        if self._expired(snap):
            raise ReviewError("review expirée")
        if self.is_consumed(review_id):
            raise ReviewError("review déjà consommée")
        token_short = f"CONFIRMER {snap.digest[:8]}"
        conf = (confirmation or "").strip()
        if conf not in {token_short, snap.digest}:
            raise ReviewError("confirmation humaine invalide")
        atomic_write_text(self._confirmed_path(review_id), snap.digest + "\n")
        return snap

    def mark_consumed(self, review_id: str) -> None:
        snap = self.load(review_id)
        if not self.is_confirmed(review_id):
            raise ReviewError("approbation humaine absente")
        atomic_write_text(self._consumed_path(review_id), snap.digest[:16] + "\n")

    def block_reason(
        self,
        snap: ReviewSnapshot,
        doc: dict[str, Any],
        *,
        from_declare: bool = False,
    ) -> str | None:
        """Refus d'une revue declare ou d'une ligne déclarée qui ne correspond pas.

        from_declare ne couvre que l'enregistrement de la commande declare,
        dans la même exécution. La comparaison de ligne reste active.
        """
        if not from_declare and snapshot_is_declared(
            {
                "origin_channel": snap.origin_channel,
                "operations": snap.operations,
            }
        ):
            return (
                "Revue d'origine déclarée : --apply ne l'applique pas. "
                "Seule la commande declare, dans la même exécution, "
                "enregistre cette phrase."
            )
        missing = declared_entries_missing(snap.operations, doc)
        if not missing:
            return None
        labels = [
            str(row.get("statement") or row.get("id") or "entrée") for row in missing
        ]
        shown = " ; ".join(labels[:3])
        if len(labels) > 3:
            shown += f" ; et {len(labels) - 3} autre(s)"
        kind = (
            "Import refusé"
            if any(
                isinstance(op, dict) and op.get("op") == "import_metadata"
                for op in snap.operations
            )
            else "Restauration refusée"
        )
        known = {
            row.get("id")
            for row in (doc.get("entries") or [])
            if isinstance(row, dict)
        }
        new_declared = any(row.get("id") not in known for row in missing)
        declare = (
            " Une préférence déclarée nouvelle doit passer par declare."
            if new_declared
            else ""
        )
        return (
            f"{kind} : la préférence déclarée « {shown} » ne correspond pas "
            f"au profil.{declare} La revue est conservée."
        )

    def assert_applyable(
        self,
        snap: ReviewSnapshot,
        doc: dict[str, Any],
        *,
        approved_flag: bool | None = None,
        review_id: str | None = None,
        from_declare: bool = False,
    ) -> None:
        if approved_flag is not None:
            raise ReviewError("approbation booléenne interdite")
        rid = review_id or snap.review_id
        if self.is_consumed(rid):
            raise ReviewError("review déjà consommée")
        if not self.is_confirmed(rid):
            raise ReviewError("approbation humaine absente")
        if self._expired(snap):
            raise ReviewError("review expirée")
        if snap.profile_id != doc.get("profile_id"):
            raise ReviewError("profil différent")
        if snap.expected_revision != doc.get("revision"):
            raise ReviewError("révision différente")
        snap.verify_digest()
        reason = self.block_reason(snap, doc, from_declare=from_declare)
        if reason:
            raise ReviewError(reason)

    def clear_volatile(self) -> None:
        if not self.dir.is_dir():
            return
        for pattern in ("*.snapshot.json", "*.confirmed", "*.consumed", "*.json"):
            for p in self.dir.glob(pattern):
                p.unlink(missing_ok=True)


def apply_operations(
    doc: dict[str, Any],
    operations: list[dict[str, Any]],
    *,
    review_ref: str,
    review_digest: str,
) -> dict[str, Any]:
    from scripts.personal_memory.store import utc_now

    doc = json.loads(json.dumps(doc))
    now = utc_now()
    for op in operations:
        kind = op.get("op")
        if kind == "import_metadata":
            continue
        if kind == "add":
            from scripts.personal_memory.guard import guard_entry

            entry = op["entry"]
            guard_entry(entry, enforce_lesson=False)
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
            from scripts.personal_memory.guard import check_profile_statement

            entry_id = op["id"]
            for e in doc["entries"]:
                if e["id"] == entry_id:
                    if op.get("statement") is not None:
                        check_profile_statement(
                            op["statement"],
                            kind=str(e.get("kind") or "preference"),
                            extra_text="",
                        )
                        e["statement"] = op["statement"]
                    if op.get("epistemic") is not None:
                        e["epistemic"] = op["epistemic"]
                    e["updated_at"] = now
                    e.setdefault("revisions", []).append(
                        {
                            "at": now,
                            "kind": op.get("revision_kind", "correction"),
                            "review_ref": review_ref,
                        }
                    )
                    break
            else:
                raise MemoryError(f"entrée absente : {entry_id}")
        elif kind == "delete":
            entry_id = op["id"]
            if not any(e.get("id") == entry_id for e in doc.get("entries", [])):
                raise MemoryError(f"entrée absente : {entry_id}")
            doc["entries"] = [e for e in doc["entries"] if e["id"] != entry_id]
            doc["deleted_ids"].append({"id": entry_id, "deleted_at": now})
        elif kind == "replace_document":
            from scripts.personal_memory.guard import validate_import_document

            incoming = json.loads(json.dumps(op["document"]))
            validate_import_document(incoming)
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
