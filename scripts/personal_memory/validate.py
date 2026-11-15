from __future__ import annotations

import json
from functools import lru_cache
from pathlib import Path
from typing import Any

import jsonschema

from scripts.personal_memory.constants import MAX_ENTRIES, MAX_FILE_BYTES, SCHEMA_VERSION
from scripts.personal_memory.paths import MemoryError, repo_home


@lru_cache(maxsize=1)
def load_schema() -> dict[str, Any]:
    path = repo_home() / "schemas" / "personal-memory-v1.schema.json"
    return json.loads(path.read_text(encoding="utf-8"))


def validate_document(doc: dict[str, Any], *, raw_bytes: int | None = None) -> None:
    if doc.get("schema_version") != SCHEMA_VERSION:
        raise MemoryError(f"schema_version non supportée : {doc.get('schema_version')}")
    if raw_bytes is not None and raw_bytes > MAX_FILE_BYTES:
        raise MemoryError("fichier mémoire trop volumineux")
    if len(doc.get("entries", [])) > MAX_ENTRIES:
        raise MemoryError("trop d'entrées")
    for entry in doc.get("entries", []):
        if entry.get("retention", {}).get("authorization") != "authorized":
            raise MemoryError("entrée non autorisée non persistable")
    validator = jsonschema.Draft202012Validator(load_schema())
    errors = sorted(validator.iter_errors(doc), key=lambda e: e.path)
    if errors:
        first = errors[0]
        raise MemoryError(f"contrat invalide : {first.message}")
