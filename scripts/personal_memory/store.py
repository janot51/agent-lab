from __future__ import annotations

import hashlib
import json
import os
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
from uuid import uuid4

from scripts.personal_memory.atomic_io import atomic_write_bytes, atomic_write_text
from scripts.personal_memory.constants import (
    BACKUP_FILENAME,
    MEMORY_FILENAME,
    SCHEMA_VERSION,
    STATE_DIR,
    VIEW_FILENAME,
)
from scripts.personal_memory.lockfile import profile_lock
from scripts.personal_memory.paths import MemoryError
from scripts.personal_memory.validate import validate_document


def utc_now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def new_profile_id() -> str:
    return f"person-demo-{uuid4().hex[:12]}"


def empty_document(profile_id: str | None = None) -> dict[str, Any]:
    pid = profile_id or new_profile_id()
    now = utc_now()
    return {
        "schema_version": SCHEMA_VERSION,
        "profile_id": pid,
        "revision": 0,
        "updated_at": now,
        "entries": [],
        "deleted_ids": [],
    }


def memory_path(root: Path) -> Path:
    return root / MEMORY_FILENAME


def backup_path(root: Path) -> Path:
    return root / BACKUP_FILENAME


def view_path(root: Path) -> Path:
    return root / VIEW_FILENAME


def state_path(root: Path) -> Path:
    return root / STATE_DIR


def incomplete_purge_flag(root: Path) -> Path:
    return state_path(root) / "incomplete_purge"


class MemoryStore:
    def __init__(self, root: Path):
        self.root = root
        self.lock_path = root / ".memory.lock"
        self.last_preferences_error: str | None = None

    def load(self, *, ignore_incomplete_purge: bool = False) -> dict[str, Any]:
        if (
            not ignore_incomplete_purge
            and incomplete_purge_flag(self.root).is_file()
        ):
            raise MemoryError("effacement incomplet : profil bloqué")
        path = memory_path(self.root)
        tmp = path.with_suffix(".json.tmp")
        if tmp.is_file() and not path.is_file():
            raise MemoryError("écriture interrompue : recovery requis")
        if tmp.is_file():
            tmp.unlink(missing_ok=True)
        if not path.is_file():
            if backup_path(self.root).is_file():
                raise MemoryError(
                    "fichier principal absent : pas de restauration automatique du backup"
                )
            doc = empty_document()
            self.save(doc, expected_revision=None)
            return doc
        raw = path.read_bytes()
        if not raw:
            raise MemoryError("fichier mémoire vide")
        try:
            doc = json.loads(raw.decode("utf-8"))
        except json.JSONDecodeError as exc:
            raise MemoryError("fichier mémoire illisible") from exc
        validate_document(doc, raw_bytes=len(raw))
        return doc

    def save(self, doc: dict[str, Any], *, expected_revision: int | None) -> None:
        validate_document(doc)
        if expected_revision is not None and doc.get("revision", 0) != expected_revision + 1:
            raise MemoryError("conflit de révision")
        path = memory_path(self.root)
        with profile_lock(self.lock_path):
            if expected_revision is not None and path.is_file():
                current = json.loads(path.read_text(encoding="utf-8"))
                if current.get("revision") != expected_revision:
                    raise MemoryError(
                        f"révision périmée : attendu {expected_revision}, "
                        f"actuel {current.get('revision')}"
                    )
            if path.is_file():
                atomic_write_bytes(backup_path(self.root), path.read_bytes())
            tmp = path.with_suffix(".json.tmp")
            payload = json.dumps(doc, ensure_ascii=False, indent=2) + "\n"
            payload_bytes = payload.encode("utf-8")
            if len(payload_bytes) > 2 * 1024 * 1024:
                raise MemoryError("fichier mémoire trop volumineux")
            atomic_write_bytes(tmp, payload_bytes)
            os.replace(tmp, path)
            try:
                from scripts.personal_memory.preferences_view import write_preferences_view

                write_preferences_view(
                    self.root,
                    doc,
                    source_sha256=hashlib.sha256(payload_bytes).hexdigest(),
                )
            except Exception as exc:
                # memory.json est déjà remplacé : la copie dérivée ne doit pas
                # faire croire que la revue n'est pas appliquée.
                self.last_preferences_error = str(exc)
            else:
                self.last_preferences_error = None

    def atomic_rewrite_backup(self, data: dict[str, Any]) -> None:
        payload = json.dumps(data, ensure_ascii=False, indent=2) + "\n"
        atomic_write_bytes(backup_path(self.root), payload.encode("utf-8"))

    def remove_view(self) -> None:
        view = view_path(self.root)
        if view.is_file():
            view.unlink()

    def remove_stale_tmp(self) -> None:
        tmp = memory_path(self.root).with_suffix(".json.tmp")
        tmp.unlink(missing_ok=True)
