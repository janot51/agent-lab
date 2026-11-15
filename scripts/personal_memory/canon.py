from __future__ import annotations

import hashlib
import json
import unicodedata
from typing import Any


def nfc(value: str) -> str:
    return unicodedata.normalize("NFC", value)


def nfc_deep(obj: Any) -> Any:
    if isinstance(obj, str):
        return nfc(obj)
    if isinstance(obj, list):
        return [nfc_deep(x) for x in obj]
    if isinstance(obj, dict):
        return {k: nfc_deep(v) for k, v in obj.items()}
    return obj


def canonical_json_bytes(obj: Any) -> bytes:
    """Représentation canonique pour empreinte : NFC, clés triées, JSON compact UTF-8."""
    cleaned = nfc_deep(obj)
    text = json.dumps(cleaned, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    return text.encode("utf-8")


def digest_sha256(obj: Any) -> str:
    return hashlib.sha256(canonical_json_bytes(obj)).hexdigest()
