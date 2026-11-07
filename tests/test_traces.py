"""Visualiseur traces Kilo (lot 7)."""
from __future__ import annotations

import json
import os
import sqlite3
import subprocess
import sys
from pathlib import Path

import pytest

HOME = Path(__file__).resolve().parent.parent
SCRIPTS = HOME / "scripts"
TOOLS = HOME / "tools"
FIXTURE_SQL = HOME / "tests" / "fixtures" / "kilo_session_mini.sql"

sys.path.insert(0, str(SCRIPTS))
sys.path.insert(0, str(TOOLS))
import kilo_traces  # noqa: E402


@pytest.fixture
def mini_db(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    db = tmp_path / "kilo.db"
    conn = sqlite3.connect(db)
    kilo_traces.apply_sql_file(conn, FIXTURE_SQL)
    conn.close()
    monkeypatch.setenv("KILO_DB", str(db))
    return db


@pytest.fixture
def deny_config(tmp_path: Path) -> Path:
    cfg = tmp_path / "kilo.jsonc"
    cfg.write_text(
        json.dumps({"permission": {"bash": "deny", "webfetch": "deny"}}),
        encoding="utf-8",
    )
    return cfg


@pytest.fixture
def wildcard_config(tmp_path: Path) -> Path:
    cfg = tmp_path / "kilo.jsonc"
    cfg.write_text(
        json.dumps({"permission": {"*": "deny", "bash": "allow"}}),
        encoding="utf-8",
    )
    return cfg


def test_resolve_db_path_prefers_kilo_db_env(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    p = tmp_path / "custom.db"
    p.write_bytes(b"")
    monkeypatch.setenv("KILO_DB", str(p))
    assert kilo_traces.resolve_db_path() == p


def test_resolve_db_path_default_xdg(monkeypatch: pytest.MonkeyPatch, tmp_path: Path):
    home = tmp_path / "home"
    home.mkdir()
    monkeypatch.setenv("HOME", str(home))
    monkeypatch.delenv("KILO_DB", raising=False)
    monkeypatch.delenv("XDG_DATA_HOME", raising=False)
    expected = home / ".local" / "share" / "kilo" / "kilo.db"
    expected.parent.mkdir(parents=True)
    expected.write_bytes(b"")
    assert kilo_traces.resolve_db_path() == expected


def test_resolve_db_path_memory(monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setenv("KILO_DB", ":memory:")
    with pytest.raises(kilo_traces.TraceError) as ei:
        kilo_traces.resolve_db_path()
    assert ei.value.code == 2


def test_connect_ro_does_not_create_file(tmp_path: Path):
    missing = tmp_path / "nope.db"
    with pytest.raises(kilo_traces.TraceError):
        kilo_traces.connect_ro(missing)
    assert not missing.exists()


def test_connect_ro_rejects_write(tmp_path: Path, mini_db: Path):
    weird = tmp_path / "weird path #1.db"
    weird.write_bytes(mini_db.read_bytes())
    conn = kilo_traces.connect_ro(weird)
    with pytest.raises(sqlite3.OperationalError):
        conn.execute("CREATE TABLE x (id INT)")
    conn.close()
    assert sqlite3.connect(str(weird)).execute(
        "SELECT name FROM sqlite_master WHERE type='table' AND name='x'"
    ).fetchone() is None


def test_schema_v2_only_exits_4(tmp_path: Path):
    db = tmp_path / "v2.db"
    conn = sqlite3.connect(db)
    conn.execute("CREATE TABLE session_message (id TEXT)")
    conn.commit()
    conn.close()
    conn = kilo_traces.connect_ro(db)
    with pytest.raises(kilo_traces.TraceError) as ei:
        kilo_traces.ensure_schema(conn)
    assert ei.value.code == 4
    assert "inattendu" in str(ei.value).lower()


def test_list_sessions_order_and_fields(mini_db: Path):
    conn = kilo_traces.connect_ro(mini_db)
    kilo_traces.ensure_schema(conn)
    rows = kilo_traces.list_sessions(conn)
    assert [r["id"] for r in rows] == ["ses_test2", "ses_test1"]
    assert rows[0]["agent"] == "eliza"
    assert rows[0]["model_id"] == "deepseek-v4-flash"
    assert rows[0]["directory"].startswith("C:")


def test_load_session_timeline_categories(mini_db: Path):
    conn = kilo_traces.connect_ro(mini_db)
    kilo_traces.ensure_schema(conn)
    data = kilo_traces.load_session(conn, "ses_test1")
    kinds = [e["kind"] for e in data["events"]]
    assert "user_text" in kinds
    cats = {e.get("category") for e in data["events"] if e["kind"] == "tool"}
    assert "écriture" in cats
    assert "lecture" in cats
    assert "web" in cats or "mcp" in cats


def test_redact_masks_api_key_and_bearer():
    raw = {
        "api_key": "sk-secret-demo-key",
        "note": "Bearer abc.def.ghi",
    }
    out = kilo_traces.redact(raw)
    assert out["api_key"] == "***"
    assert "Bearer" in out["note"] and "abc" not in out["note"]


def test_render_html_is_self_contained(mini_db: Path):
    conn = kilo_traces.connect_ro(mini_db)
    kilo_traces.ensure_schema(conn)
    sessions = kilo_traces.list_sessions(conn)
    detail = kilo_traces.load_session(conn, "ses_test1")
    html_text = kilo_traces.render_html(sessions, detail)
    assert "<style" in html_text and "<script" in html_text
    assert "cdn." not in html_text.lower()
    assert "sk-secret" not in html_text


def test_cli_writes_under_state_traces(mini_db: Path, monkeypatch: pytest.MonkeyPatch, tmp_path: Path):
    state_root = tmp_path / "state"
    monkeypatch.setenv("LOCALAPPDATA", str(state_root))
    env = {**os.environ, "KILO_DB": str(mini_db), "LOCALAPPDATA": str(state_root)}
    proc = subprocess.run(
        [sys.executable, str(TOOLS / "agentlab_trace.py"), "--no-open", "--session", "ses_test1"],
        cwd=str(HOME),
        capture_output=True,
        text=True,
        env=env,
    )
    assert proc.returncode == 0, proc.stderr
    out = Path(proc.stdout.strip())
    assert "traces" in out.parts
    assert out.name == "ses_test1.html"
    assert out.is_file()


def test_cli_defaults_to_latest_session(mini_db: Path, monkeypatch: pytest.MonkeyPatch, tmp_path: Path):
    state_root = tmp_path / "state2"
    monkeypatch.setenv("LOCALAPPDATA", str(state_root))
    env = {**os.environ, "KILO_DB": str(mini_db), "LOCALAPPDATA": str(state_root)}
    proc = subprocess.run(
        [sys.executable, str(TOOLS / "agentlab_trace.py"), "--no-open"],
        cwd=str(HOME),
        capture_output=True,
        text=True,
        env=env,
    )
    assert proc.returncode == 0
    assert "ses_test2.html" in proc.stdout


def test_alert_note_then_livrable(mini_db: Path):
    conn = kilo_traces.connect_ro(mini_db)
    detail = kilo_traces.load_session(conn, "ses_test1")
    alerts = kilo_traces.detect_alerts(detail["events"], config={})
    codes = [a.code for a in alerts]
    assert "NOTE_THEN_LIVRABLE" in codes


def test_alert_dit_sans_fait_cherche(mini_db: Path):
    conn = kilo_traces.connect_ro(mini_db)
    detail = kilo_traces.load_session(conn, "ses_test1")
    alerts = kilo_traces.detect_alerts(detail["events"], config={})
    assert any(a.code == "DIT_SANS_FAIT" and "web" in a.message.lower() for a in alerts)


def test_alert_wn_sans_web(mini_db: Path):
    conn = kilo_traces.connect_ro(mini_db)
    detail = kilo_traces.load_session(conn, "ses_test1")
    alerts = kilo_traces.detect_alerts(detail["events"], config={})
    assert any(a.code == "WN_SANS_WEB" for a in alerts)


def test_alert_outil_en_deny(mini_db: Path, deny_config: Path):
    conn = kilo_traces.connect_ro(mini_db)
    detail = kilo_traces.load_session(conn, "ses_test1")
    cfg = json.loads(deny_config.read_text())
    alerts = kilo_traces.detect_alerts(detail["events"], config=cfg, session_meta=detail["meta"])
    assert any(a.code == "OUTIL_EN_DENY" and "bash" in a.message for a in alerts)


def test_alert_outil_en_deny_wildcard_then_allow(wildcard_config: Path):
    cfg = json.loads(wildcard_config.read_text())
    events = [
        {
            "kind": "tool",
            "name": "bash",
            "status": "completed",
            "category": "mcp",
            "input": {"command": "echo hi"},
        },
        {
            "kind": "tool",
            "name": "websearch",
            "status": "completed",
            "category": "web",
            "input": {"q": "x"},
        },
    ]
    alerts = kilo_traces.detect_alerts(
        events, config=cfg, session_meta={"agent": "eliza"}
    )
    deny_names = [a.message for a in alerts if a.code == "OUTIL_EN_DENY"]
    assert not any("bash" in m for m in deny_names)
    assert any("websearch" in m for m in deny_names)


def test_alert_negative_with_webfetch_and_wn(mini_db: Path):
    conn = kilo_traces.connect_ro(mini_db)
    detail = kilo_traces.load_session(conn, "ses_test2")
    alerts = kilo_traces.detect_alerts(detail["events"], config={})
    assert not any(a.code == "WN_SANS_WEB" for a in alerts)
