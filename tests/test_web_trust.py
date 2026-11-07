"""Les lanceurs web recopient les racines Windows, sans couper TLS."""

from __future__ import annotations

import importlib.util
from pathlib import Path

HOME = Path(__file__).resolve().parent.parent


def _load():
    path = HOME / "scripts" / "web_trust.py"
    spec = importlib.util.spec_from_file_location("web_trust", path)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_pem_from_entries_skips_duplicates_and_non_x509():
    trust = _load()
    der = b"\x30\x03\x01\x01\xff"
    rows = [
        (der, "x509_asn", True),
        (der, "x509_asn", True),
        (b"\x30\x00", "pkcs_7_asn", True),
        ("pas-des-octets", "x509_asn", True),
    ]
    text = trust.pem_from_entries(rows)
    assert text.count("-----BEGIN CERTIFICATE-----") == 1
    assert text.strip().endswith("-----END CERTIFICATE-----")


def test_windows_roots_file_is_pem_when_the_store_exists():
    trust = _load()
    if not trust.windows_root_entries():
        return
    path = trust.write_windows_roots()
    assert path is not None and path.is_file()
    text = path.read_text(encoding="ascii")
    assert "-----BEGIN CERTIFICATE-----" in text
    assert "BEGIN PRIVATE" not in text
