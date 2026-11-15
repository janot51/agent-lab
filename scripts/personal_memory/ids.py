from __future__ import annotations

from scripts.personal_memory.canon import digest_sha256, nfc


def entry_id_for_candidate(kind: str, statement: str, explicit_id: str = "") -> str:
    """Identifiant d'entrée stable (SHA-256 du contenu canonique) si non fourni."""
    eid = (explicit_id or "").strip()
    if eid:
        return eid
    payload = {"kind": kind, "statement": nfc(statement.strip())}
    digest = digest_sha256(payload)
    prefix = "pref" if kind == "preference" else "obs"
    return f"{prefix}-{digest[:16]}"


def source_fingerprint(sentence: str) -> str:
    """Empreinte de la phrase source (jamais stocker la phrase elle-même)."""
    return digest_sha256({"source_sentence": nfc(sentence.strip())})
