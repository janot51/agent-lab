"""Contrôles doctor Zotero (mocks, pas de réseau ni Zotero réel)."""
from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

HOME = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(HOME / "config"))
sys.path.insert(0, str(HOME))

import doctor as dr  # noqa: E402
import detect_kilo  # noqa: E402


@pytest.fixture(autouse=True)
def _neutral_env(monkeypatch):
    def env_value(name: str, fallback: str = "") -> str:
        return os.environ.get(name, "").strip() or fallback

    monkeypatch.setattr(dr, "env_value", env_value)
    monkeypatch.setattr(detect_kilo, "env_value", env_value)
    for key in (
        "LAB_WEB",
        "XDG_CONFIG_HOME",
        "KILO_CONFIG",
        "KILO_CONFIG_DIR",
        "KILO_CONFIG_CONTENT",
        "ZOTERO_API_KEY",
    ):
        monkeypatch.delenv(key, raising=False)
    monkeypatch.setattr(dr, "HOME", HOME)


def test_zotero_off_single_line(monkeypatch):
    monkeypatch.setenv("LAB_WEB", "0")
    doc = dr.Doctor()
    dr.check_zotero(doc)
    line = next(c for c in doc.checks if c.name == "Zotero")
    assert line.detail == "desactive (LAB_WEB=0)"


def test_zotero_import_timeout_is_reported(monkeypatch, tmp_path):
    monkeypatch.setenv("LAB_WEB", "1")
    monkeypatch.setattr(dr, "HOME", tmp_path)
    zpy = tmp_path / ".venv-zotero" / (
        "Scripts/python.exe" if os.name == "nt" else "bin/python"
    )
    zpy.parent.mkdir(parents=True, exist_ok=True)
    zpy.write_text("", encoding="utf-8")

    real_run = subprocess.run

    def fake_run(args, **kwargs):
        if args and "zotero_mcp" in " ".join(str(a) for a in args):
            raise subprocess.TimeoutExpired(
                cmd=args, timeout=60, stderr=b"ligne une\nligne deux\n"
            )
        return real_run(args, **kwargs)

    monkeypatch.setattr(dr.subprocess, "run", fake_run)
    doc = dr.Doctor()
    dr.check_zotero(doc)
    chk = next(c for c in doc.checks if c.name == "Module zotero_mcp (.venv-zotero)")
    assert "timeout (60s)" in chk.detail
    assert "ligne deux" in chk.detail
    assert "b'" not in chk.detail


def test_zotero_allow_in_opencode_json_is_critical(monkeypatch, tmp_path):
    monkeypatch.setenv("LAB_WEB", "0")
    monkeypatch.setattr(dr, "HOME", tmp_path)
    cfg_dir = tmp_path / ".config" / "kilo"
    cfg_dir.mkdir(parents=True)
    (cfg_dir / "opencode.json").write_text(
        json.dumps({"permission": {"zotero_zotero_search_items": "allow"}}),
        encoding="utf-8",
    )

    report = detect_kilo.inspect()
    dialect, _, _ = detect_kilo.decide(report)

    def fake_target(report_in, dialect_in):
        return cfg_dir

    monkeypatch.setattr(detect_kilo, "target_root", fake_target)
    doc = dr.Doctor()
    dr.check_zotero(doc)
    chk = next(c for c in doc.checks if c.name == "Permissions zotero allow dans config Kilo")
    assert chk.critical is True
    assert "opencode.json" in chk.detail
    assert "retirer la cle a la main" in (chk.fix or "")


def test_doctor_never_imports_zotero_mcp_in_main_venv():
    text = (HOME / "doctor.py").read_text(encoding="utf-8")
    assert "import zotero_mcp" not in text.split('"""', 1)[-1].replace(
        'import zotero_mcp.cli', ""
    )
