"""Contrôles doctor Zotero (mocks, pas de réseau ni Zotero réel)."""
from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest

HOME = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(HOME / "config"))
sys.path.insert(0, str(HOME))

import doctor as dr  # noqa: E402
import detect_kilo  # noqa: E402


def _env_value(name: str, fallback: str = "") -> str:
    return os.environ.get(name, "").strip() or fallback


@pytest.fixture(autouse=True)
def _neutral_env(monkeypatch, tmp_path):
    monkeypatch.setattr(dr, "env_value", _env_value)
    monkeypatch.setattr(detect_kilo, "env_value", _env_value)
    for key in (
        "LAB_WEB",
        "XDG_CONFIG_HOME",
        "KILO_CONFIG",
        "KILO_CONFIG_DIR",
        "KILO_CONFIG_CONTENT",
        "ZOTERO_API_KEY",
    ):
        monkeypatch.delenv(key, raising=False)
    monkeypatch.setattr(dr, "HOME", tmp_path)
    monkeypatch.setattr(dr.subprocess, "run", _fake_subprocess_run)
    monkeypatch.setattr(dr, "_mcp_list_tools", lambda *a, **k: list(_TOOL_NAMES))
    monkeypatch.setattr(dr.urllib.request, "build_opener", _fake_build_opener)


_TOOL_NAMES = [f"zotero_{s}" for s in (
    *(t.removeprefix("zotero_zotero_") for t in detect_kilo.ZOTERO_ALLOW_TOOLS),
    *(t.removeprefix("zotero_zotero_") for t in detect_kilo.ZOTERO_ASK_TOOLS),
    *(t.removeprefix("zotero_zotero_") for t in detect_kilo.ZOTERO_DENY_TOOLS),
)]


def _fake_subprocess_run(args, **kwargs):
    cmd = " ".join(str(a) for a in args)
    if "zotero_mcp" in cmd and kwargs.get("timeout") == 60:
        raise subprocess.TimeoutExpired(
            cmd=args, timeout=60, stderr=b"ligne une\nligne deux\n"
        )
    if "import zotero_mcp" in cmd:
        return subprocess.CompletedProcess(args, 0, stdout="0.2.0 2.0.0\n", stderr="")
    return subprocess.CompletedProcess(args, 0, stdout="", stderr="")


class _FakeHTTPResponse:
    def __init__(self, status: int):
        self.status = status

    def read(self):
        return b'{"ok": true, "ready": true}'

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False


def _fake_build_opener(_handler):
    class _Opener:
        def open(self, request, timeout=3):
            return _FakeHTTPResponse(200)

    return _Opener()


def _stub_inspect_target(monkeypatch, cfg_root: Path):
    report = {"roots": [{"label": "v7 (XDG)", "path": str(cfg_root)}]}

    def fake_inspect():
        return report

    def fake_decide(rep):
        return "v7", None, None

    def fake_target(rep, dialect):
        return cfg_root

    monkeypatch.setattr(detect_kilo, "inspect", fake_inspect)
    monkeypatch.setattr(detect_kilo, "decide", fake_decide)
    monkeypatch.setattr(detect_kilo, "target_root", fake_target)


def _minimal_zotero_config(zpy: Path) -> dict:
    home = zpy.parent.parent.as_posix()
    return {
        "mcp": {
            detect_kilo.MCP_ZOTERO: {
                "type": "local",
                "command": [
                    zpy.as_posix(),
                    f"{home}/scripts/launch_zotero.py",
                ],
                "cwd": home,
                "timeout": 60000,
                "environment": dict(detect_kilo.ZOTERO_ENVIRONMENT),
                "enabled": True,
            }
        },
        "permission": {"read": {"*": "allow", "mcp:*": "deny"}},
    }


def _venv_python(tmp_path: Path) -> Path:
    if os.name == "nt":
        zpy = tmp_path / ".venv-zotero" / "Scripts" / "python.exe"
    else:
        zpy = tmp_path / ".venv-zotero" / "bin" / "python"
    zpy.parent.mkdir(parents=True, exist_ok=True)
    zpy.write_text("", encoding="utf-8")
    return zpy


def _run_check(monkeypatch, tmp_path, lab_web: str = "1", **kwargs):
    monkeypatch.setenv("LAB_WEB", lab_web)
    cfg_root = tmp_path / "kilo_cfg"
    cfg_root.mkdir(parents=True, exist_ok=True)
    _stub_inspect_target(monkeypatch, cfg_root)
    zpy = _venv_python(tmp_path) if lab_web == "1" and kwargs.get("with_venv", True) else None
    config = _minimal_zotero_config(zpy or tmp_path / "missing" / "python")
    if lab_web == "0":
        config["mcp"] = {}
    monkeypatch.setattr(
        detect_kilo, "build_config", lambda: (config, [])
    )
    if zpy:
        monkeypatch.setattr(dr, "venv_zotero_python", lambda: zpy)
    (tmp_path / "requirements-zotero.txt").write_text(
        "zotero-mcp-server==0.0.0\nfastmcp==0.0.0\n", encoding="utf-8"
    )
    home = tmp_path / "user_home"
    home.mkdir()
    monkeypatch.setattr(Path, "home", lambda: home)
    doc = dr.Doctor()
    dr.check_zotero(doc)
    return doc, cfg_root, home


def _chk(doc, name: str):
    return next(c for c in doc.checks if c.name == name)


def test_zotero_off_single_line(monkeypatch, tmp_path):
    doc, _, _ = _run_check(monkeypatch, tmp_path, lab_web="0")
    assert _chk(doc, "Zotero").detail == "desactive (LAB_WEB=0)"


def test_venv_absent_no_mcp_or_api_checks(monkeypatch, tmp_path):
    monkeypatch.setenv("LAB_WEB", "1")
    cfg_root = tmp_path / "kilo_cfg"
    cfg_root.mkdir()
    _stub_inspect_target(monkeypatch, cfg_root)
    config = _minimal_zotero_config(tmp_path / "nope" / "python")
    monkeypatch.setattr(detect_kilo, "build_config", lambda: (config, []))
    monkeypatch.setattr(
        dr, "venv_zotero_python", lambda: tmp_path / ".venv-zotero" / "bin" / "python"
    )
    monkeypatch.setattr(Path, "home", lambda: tmp_path / "home")
    doc = dr.Doctor()
    dr.check_zotero(doc)
    names = {c.name for c in doc.checks}
    assert "Python .venv-zotero" in names
    assert _chk(doc, "Python .venv-zotero").critical is False
    assert "InstallWeb" in (_chk(doc, "Python .venv-zotero").fix or "")
    assert "MCP zotero lance le python .venv-zotero" not in names
    assert "MCP zotero via launch_zotero.py" not in names
    assert "API locale Zotero (127.0.0.1:23119)" not in names
    assert "Handshake MCP zotero" not in names


def test_zotero_command_uses_launch_script(monkeypatch, tmp_path):
    doc, _, _ = _run_check(monkeypatch, tmp_path)
    chk = _chk(doc, "MCP zotero via launch_zotero.py")
    assert chk.ok is True
    assert chk.critical is False
    assert "launch_zotero.py" in (chk.detail or "")


def test_zotero_import_timeout_is_reported(monkeypatch, tmp_path):
    doc, _, _ = _run_check(monkeypatch, tmp_path)
    chk = _chk(doc, "Module zotero_mcp (.venv-zotero)")
    assert "timeout (60s)" in chk.detail
    assert "ligne deux" in chk.detail
    assert "b'" not in chk.detail


def test_opencode_allow_fix_mentions_exact_file(monkeypatch, tmp_path):
    doc, cfg_root, _ = _run_check(monkeypatch, tmp_path, lab_web="0")
    path = cfg_root / "opencode.json"
    path.write_text(
        json.dumps({"permission": {"zotero_zotero_search_items": "allow"}}),
        encoding="utf-8",
    )
    doc = dr.Doctor()
    dr.check_zotero(doc)
    chk = _chk(doc, "Permissions zotero allow dans config Kilo")
    assert chk.critical is True
    assert "opencode.json" in chk.detail
    assert str(path) in (chk.fix or "")
    assert "retirer la cle a la main" in (chk.fix or "")
    assert "kilo.jsonc" not in (chk.fix or "").split("retirer")[0]


def test_home_kilo_allow_and_apply_suffix(monkeypatch, tmp_path):
    doc, cfg_root, home = _run_check(monkeypatch, tmp_path, lab_web="0")
    kilo_home = home / ".kilo"
    kilo_home.mkdir(parents=True)
    hpath = kilo_home / "kilo.jsonc"
    hpath.write_text(
        json.dumps({"permission": {"zotero_*": "allow"}}), encoding="utf-8"
    )
    doc = dr.Doctor()
    dr.check_zotero(doc)
    chk = _chk(doc, "Permissions zotero allow dans config Kilo")
    assert str(hpath) in chk.detail
    assert "--apply n'y ecrit pas" in (chk.fix or "")


def test_home_config_json_not_scanned(monkeypatch, tmp_path):
    doc, cfg_root, home = _run_check(monkeypatch, tmp_path, lab_web="0")
    kilocode = home / ".kilocode"
    kilocode.mkdir(parents=True)
    (kilocode / "config.json").write_text(
        json.dumps({"permission": {"zotero_zotero_search_items": "allow"}}),
        encoding="utf-8",
    )
    doc = dr.Doctor()
    dr.check_zotero(doc)
    hit = next(
        (c for c in doc.checks if c.name == "Permissions zotero allow dans config Kilo"),
        None,
    )
    assert hit is None or "config.json" not in (hit.detail or "")


def test_allow_object_and_tools_true(monkeypatch, tmp_path):
    doc, cfg_root, _ = _run_check(monkeypatch, tmp_path, lab_web="0")
    (cfg_root / "kilo.jsonc").write_text(
        json.dumps(
            {
                "agent": {
                    "chef": {
                        "permission": {"zotero_zotero_delete_item": {"*": "allow"}},
                        "tools": {"zotero_search_items": True},
                    }
                }
            }
        ),
        encoding="utf-8",
    )
    doc = dr.Doctor()
    dr.check_zotero(doc)
    chk = _chk(doc, "Permissions zotero allow dans config Kilo")
    assert "delete_item" in chk.detail
    assert "tools" in chk.detail


def test_five_global_config_files_scanned(monkeypatch, tmp_path):
    doc, cfg_root, _ = _run_check(monkeypatch, tmp_path, lab_web="0")
    hits = []
    for fname in dr.KILO_GLOBAL_CONFIG_FILES:
        p = cfg_root / fname
        p.write_text(
            json.dumps({"permission": {f"zotero_zotero_{fname}": "allow"}}),
            encoding="utf-8",
        )
        hits.append(str(p))
    doc = dr.Doctor()
    dr.check_zotero(doc)
    chk = _chk(doc, "Permissions zotero allow dans config Kilo")
    for fragment in hits[:5]:
        assert fragment in chk.detail


def test_env_kilo_config_content_secret_hidden(monkeypatch, tmp_path):
    secret = "top-secret-zotero-allow"
    monkeypatch.setenv("KILO_CONFIG_CONTENT", json.dumps({"permission": {secret: "allow"}}))
    doc, _, _ = _run_check(monkeypatch, tmp_path, lab_web="0")
    chk = _chk(doc, "Variable KILO_CONFIG_CONTENT")
    assert secret not in (chk.detail or "")
    assert secret not in (chk.fix or "")
    assert "definie" in (chk.detail or "")


def test_api_uses_proxy_handler_empty(monkeypatch, tmp_path):
    captured: list = []

    def grab(handler):
        captured.append(handler)
        return _fake_build_opener(handler)

    monkeypatch.setattr(dr.urllib.request, "build_opener", grab)
    doc, _, _ = _run_check(monkeypatch, tmp_path)
    assert captured
    assert isinstance(captured[0], dr.urllib.request.ProxyHandler)
    assert _chk(doc, "API locale Zotero (127.0.0.1:23119)").ok is True


def test_handshake_reports_tool_count(monkeypatch, tmp_path):
    doc, _, _ = _run_check(monkeypatch, tmp_path)
    chk = _chk(doc, "Handshake MCP zotero")
    assert f"{detect_kilo.ZOTERO_TOOL_COUNT} tools" in chk.detail


def test_mismatch_reads_kilo_jsonc_only(monkeypatch, tmp_path):
    doc, cfg_root, _ = _run_check(monkeypatch, tmp_path, lab_web="1")
    (cfg_root / "config.json").write_text(
        json.dumps({"mcp": {detect_kilo.MCP_ZOTERO: {"type": "local"}}}),
        encoding="utf-8",
    )
    (cfg_root / "kilo.jsonc").write_text(json.dumps({"mcp": {}}) + "\n", encoding="utf-8")
    doc = dr.Doctor()
    dr.check_zotero(doc)
    chk = next(
        (c for c in doc.checks if c.name == "Ecart .env / kilo.jsonc (Zotero)"),
        None,
    )
    assert chk is not None
    assert "kilo.jsonc" in (chk.detail or "")


def test_markdown_home_mode_note(monkeypatch, tmp_path):
    doc, _, home = _run_check(monkeypatch, tmp_path, lab_web="0")
    modes = home / ".kilo" / "modes"
    modes.mkdir(parents=True)
    (modes / "biblio.md").write_text("mode zotero_zotero_search", encoding="utf-8")
    doc = dr.Doctor()
    dr.check_zotero(doc)
    chk = next(
        (c for c in doc.checks if c.name == "Agents markdown .kilo"),
        None,
    )
    assert chk is not None
    assert "biblio.md" in (chk.detail or "")


def test_doctor_never_imports_zotero_mcp_in_main_venv():
    text = (HOME / "doctor.py").read_text(encoding="utf-8")
    assert "import zotero_mcp" not in text.split('"""', 1)[-1].replace(
        "import zotero_mcp.cli", ""
    )
