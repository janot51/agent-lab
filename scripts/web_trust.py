#!/usr/bin/env python3
"""Racines du magasin Windows, pour les MCP qui ne le lisent pas.

Node (SciX) et requests (papers) vérifient TLS avec leur propre liste
d'autorités. Le navigateur et Kilo utilisent le magasin du système. Derrière
une inspection d'entreprise, le second fait confiance à une racine que les
deux premiers ignorent. On recopie les racines Windows dans un PEM local,
sans désactiver la vérification.
"""

from __future__ import annotations

import base64
import os
import ssl
from pathlib import Path

_X509 = ("x509_asn", 1)


def cache_dir() -> Path:
    base = os.environ.get("LOCALAPPDATA")
    if base:
        path = Path(base) / "agent-lab" / "ca"
    else:
        path = Path.home() / ".cache" / "agent-lab" / "ca"
    path.mkdir(parents=True, exist_ok=True)
    return path


def der_to_pem(der: bytes) -> str:
    body = base64.encodebytes(der).decode("ascii")
    return f"-----BEGIN CERTIFICATE-----\n{body}-----END CERTIFICATE-----\n"


def pem_from_entries(rows: list[tuple[object, object, object]]) -> str:
    """Garde les certificats X.509 du magasin ROOT, une fois chacun."""
    seen: set[bytes] = set()
    parts: list[str] = []
    for cert, encoding, _trust in rows:
        if encoding not in _X509:
            continue
        if not isinstance(cert, (bytes, bytearray)):
            continue
        raw = bytes(cert)
        if raw in seen:
            continue
        seen.add(raw)
        parts.append(der_to_pem(raw))
    return "".join(parts)


def windows_root_entries() -> list[tuple[object, object, object]]:
    enum = getattr(ssl, "enum_certificates", None)
    if enum is None:
        return []
    try:
        rows = enum("ROOT")
    except OSError:
        return []
    return list(rows)


def write_windows_roots() -> Path | None:
    text = pem_from_entries(windows_root_entries())
    if not text:
        return None
    path = cache_dir() / "windows-roots.pem"
    path.write_text(text, encoding="ascii")
    return path


def write_requests_bundle() -> Path | None:
    """certifi plus les racines Windows. requests remplace tout le magasin."""
    extra = write_windows_roots()
    if extra is None:
        return None
    try:
        import certifi
    except ImportError:
        return None
    base = Path(certifi.where()).read_text(encoding="utf-8")
    if not base.endswith("\n"):
        base += "\n"
    path = cache_dir() / "requests-ca.pem"
    path.write_text(base + extra.read_text(encoding="ascii"), encoding="utf-8")
    return path
