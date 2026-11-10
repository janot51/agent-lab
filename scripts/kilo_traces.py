#!/usr/bin/env python3
"""Lecture kilo.db (RO), frise chronologique et HTML autonome des sessions Kilo."""
from __future__ import annotations

import html
import json
import os
import re
import sqlite3
import sys
import urllib.parse
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo

PARIS = ZoneInfo("Europe/Paris")

READ_TOOLS = frozenset(
    {"read", "list", "grep", "glob", "semanticsearch"}
)
WRITE_TOOLS = frozenset({"edit", "write", "apply_patch", "multiedit"})
WEB_TOOLS = frozenset({"webfetch", "websearch", "web_search"})
LAB_READ_PREFIXES = (
    "lab_",
    "agent-lab-doc_",
    "doc_extract",
    "doc_inventory",
    "wiki_search",
    "wiki_get",
    "mail_search",
    "mail_get",
    "carte_fts",
)
LAB_WRITE_FRAGMENTS = (
    "doc_write_",
    "wiki_stage",
    "mail_stage",
)
HIDDEN_PART_TYPES = frozenset(
    {"step-start", "step-finish", "reasoning", "compaction", "snapshot", "patch"}
)
REFUSE_ERR = re.compile(
    r"permission|denied|reject|refus", re.IGNORECASE
)
SECRET_KEY = re.compile(
    r"^(api[_-]?key|apikey|token|password|secret|authorization|bearer|credential)$",
    re.IGNORECASE,
)
SK_PATTERN = re.compile(r"sk-[A-Za-z0-9_-]{10,}")
BEARER_PATTERN = re.compile(r"Bearer\s+\S+", re.IGNORECASE)
JWT_PATTERN = re.compile(r"eyJ[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+")
PATHLIKE = re.compile(r"[\w./\\-]+\.(md|py|json|txt|pdf)\b|[\w]:[/\\].+", re.I)
REQUIRED_TABLES = frozenset({"session", "message", "part"})

EXIT_DB_NOT_FOUND = 2
EXIT_DB_LOCKED = 3
EXIT_SCHEMA = 4
EXIT_NO_SESSION = 5


class TraceError(Exception):
    def __init__(self, message: str, code: int) -> None:
        super().__init__(message)
        self.code = code


def kilo_data_dir() -> Path:
    xdg = os.environ.get("XDG_DATA_HOME", "").strip()
    if xdg:
        return Path(xdg) / "kilo"
    return Path.home() / ".local" / "share" / "kilo"


def resolve_db_path() -> Path:
    """Résout le chemin de kilo.db (KILO_DB, défaut XDG, canaux dev)."""
    data_dir = kilo_data_dir()
    env = os.environ.get("KILO_DB", "").strip()
    if env:
        if env == ":memory:":
            raise TraceError(
                "KILO_DB=:memory: — pas de session à visualiser.",
                EXIT_DB_NOT_FOUND,
            )
        p = Path(env)
        if p.is_absolute():
            return p
        return data_dir / p
    candidates: list[Path] = []
    default = data_dir / "kilo.db"
    if default.is_file():
        candidates.append(default)
    for pattern in ("kilo-*.db", "opencode-*.db"):
        found = sorted(data_dir.glob(pattern), key=lambda x: x.stat().st_mtime, reverse=True)
        candidates.extend(found)
    if candidates:
        return candidates[0]
    raise TraceError(
        "Base Kilo introuvable. Lance `kilo db path` ou vérifie "
        "%USERPROFILE%\\.local\\share\\kilo\\kilo.db",
        EXIT_DB_NOT_FOUND,
    )


def connect_ro(path: Path) -> sqlite3.Connection:
    if not path.is_file():
        raise TraceError(f"Fichier base absent : {path}", EXIT_DB_LOCKED)
    uri = path.as_uri() + "?mode=ro"
    try:
        conn = sqlite3.connect(uri, uri=True)
    except sqlite3.Error as exc:
        raise TraceError(
            f"Impossible d'ouvrir la base en lecture seule ({exc}). "
            "Ferme Kilo / VS Code et réessaie.",
            EXIT_DB_LOCKED,
        ) from exc
    conn.row_factory = sqlite3.Row
    return conn


def ensure_schema(conn: sqlite3.Connection) -> None:
    rows = conn.execute(
        "SELECT name FROM sqlite_master WHERE type='table'"
    ).fetchall()
    names = {str(r[0]) for r in rows}
    if not REQUIRED_TABLES <= names:
        if "session_message" in names and not REQUIRED_TABLES & names:
            raise TraceError(
                "Schéma Kilo inattendu (format v2 session_message seul ; "
                "ce visualiseur lit session/message/part).",
                EXIT_SCHEMA,
            )
        raise TraceError("Schéma Kilo inattendu (tables session/message/part).", EXIT_SCHEMA)


def _norm_dir(directory: str | None) -> str | None:
    if directory is None:
        return None
    return directory.replace("\\", "/")


def _ms_to_local(ms: int | None) -> str:
    if ms is None:
        return ""
    dt = datetime.fromtimestamp(ms / 1000, tz=PARIS)
    return dt.strftime("%Y-%m-%d %H:%M")


def _parse_model(raw: str | None) -> tuple[str, str]:
    if not raw:
        return "", ""
    try:
        data = json.loads(raw)
    except (json.JSONDecodeError, TypeError):
        return "", ""
    return str(data.get("id") or ""), str(data.get("providerID") or "")


def list_sessions(
    conn: sqlite3.Connection,
    *,
    directory: str | None = None,
    limit: int = 50,
) -> list[dict[str, Any]]:
    sql = """
        SELECT id, title, directory, path, agent, model, time_created, time_updated
        FROM session
        WHERE time_archived IS NULL OR time_archived = 0
    """
    params: list[Any] = []
    norm = _norm_dir(directory)
    if norm:
        sql += " AND REPLACE(directory, '\\', '/') = ?"
        params.append(norm)
    sql += " ORDER BY time_updated DESC LIMIT ?"
    params.append(limit)
    out: list[dict[str, Any]] = []
    for row in conn.execute(sql, params):
        model_id, provider_id = _parse_model(row["model"])
        out.append(
            {
                "id": row["id"],
                "title": row["title"] or "",
                "directory": row["directory"] or "",
                "path": row["path"] or "",
                "agent": row["agent"] or "",
                "model_id": model_id,
                "provider_id": provider_id,
                "time_created": row["time_created"],
                "time_updated": row["time_updated"],
                "time_updated_local": _ms_to_local(row["time_updated"]),
            }
        )
    return out


def _loads_json(raw: str | None) -> dict[str, Any] | None:
    if not raw:
        return None
    try:
        return json.loads(raw)
    except json.JSONDecodeError:
        return None


def tool_category(name: str, part: dict[str, Any], mcp_names: frozenset[str] | None = None) -> str:
    low = name.lower()
    state = part.get("state") or {}
    status = state.get("status") or ""
    err = state.get("error") or ""
    if status == "error" and (
        REFUSE_ERR.search(str(err)) or REFUSE_ERR.search(str(state.get("output") or ""))
    ):
        return "refuse"
    if low in READ_TOOLS or low.startswith(LAB_READ_PREFIXES):
        return "lecture"
    if low in WRITE_TOOLS:
        return "écriture"
    if low in WEB_TOOLS:
        return "web"
    inp = state.get("input")
    if low == "case_digest" and isinstance(inp, dict):
        for v in inp.values():
            if isinstance(v, str) and "noter:" in v:
                return "écriture"
    if any(frag in low for frag in LAB_WRITE_FRAGMENTS):
        return "écriture"
    if mcp_names and (low in mcp_names or any(low.startswith(f"{s}_") for s in mcp_names)):
        return "mcp"
    if "_" in low and not low.startswith("agent-lab"):
        return "mcp"
    return "lecture" if low in READ_TOOLS else "mcp"


def _tool_event(part: dict[str, Any], mcp_names: frozenset[str] | None) -> dict[str, Any] | None:
    if part.get("type") != "tool":
        return None
    name = str(part.get("tool") or "")
    state = part.get("state") or {}
    status = state.get("status") or ""
    cat = tool_category(name, part, mcp_names)
    return {
        "kind": "tool",
        "name": name,
        "call_id": part.get("callID") or "",
        "status": status,
        "input": state.get("input"),
        "output": state.get("output"),
        "error": state.get("error"),
        "category": cat,
    }


def _text_events(role: str, parts: list[dict[str, Any]]) -> list[dict[str, Any]]:
    events: list[dict[str, Any]] = []
    for part in parts:
        if part.get("type") != "text":
            continue
        if part.get("ignored") or part.get("synthetic"):
            continue
        text = str(part.get("text") or "")
        if not text.strip():
            continue
        kind = "user_text" if role == "user" else "assistant_text"
        events.append({"kind": kind, "text": text})
    return events


def load_session(
    conn: sqlite3.Connection,
    session_id: str,
    *,
    mcp_names: frozenset[str] | None = None,
) -> dict[str, Any]:
    row = conn.execute(
        "SELECT id, title, directory, path, agent, model, time_created, time_updated "
        "FROM session WHERE id = ?",
        (session_id,),
    ).fetchone()
    if row is None:
        raise TraceError(f"Session inconnue : {session_id}", EXIT_NO_SESSION)
    model_id, provider_id = _parse_model(row["model"])
    messages = conn.execute(
        "SELECT id, time_created, data FROM message WHERE session_id = ? "
        "ORDER BY time_created, id",
        (session_id,),
    ).fetchall()
    parts_rows = conn.execute(
        "SELECT id, message_id, time_created, data FROM part WHERE session_id = ? "
        "ORDER BY message_id, id",
        (session_id,),
    ).fetchall()
    parts_by_msg: dict[str, list[dict[str, Any]]] = {}
    for pr in parts_rows:
        data = _loads_json(pr["data"])
        if data is None:
            continue
        if data.get("type") in HIDDEN_PART_TYPES:
            continue
        parts_by_msg.setdefault(str(pr["message_id"]), []).append(data)

    events: list[dict[str, Any]] = []
    last_user_agent = row["agent"] or ""
    for msg in messages:
        data = _loads_json(msg["data"]) or {}
        role = data.get("role") or ""
        if role == "user" and data.get("agent"):
            last_user_agent = str(data["agent"])
        msg_parts = parts_by_msg.get(str(msg["id"]), [])
        events.extend(_text_events(role, msg_parts))
        for part in msg_parts:
            ev = _tool_event(part, mcp_names)
            if ev:
                events.append(ev)

    meta = {
        "id": row["id"],
        "title": row["title"] or "",
        "directory": row["directory"] or "",
        "path": row["path"] or "",
        "agent": row["agent"] or last_user_agent,
        "model_id": model_id,
        "provider_id": provider_id,
        "time_created": row["time_created"],
        "time_updated": row["time_updated"],
        "time_updated_local": _ms_to_local(row["time_updated"]),
    }
    return {"meta": meta, "events": events}


def redact(obj: Any) -> Any:
    if isinstance(obj, dict):
        return {
            k: "***" if SECRET_KEY.match(str(k)) else redact(v)
            for k, v in obj.items()
        }
    if isinstance(obj, list):
        return [redact(v) for v in obj]
    if isinstance(obj, str):
        s = obj
        s = SK_PATTERN.sub("***", s)
        s = BEARER_PATTERN.sub("Bearer ***", s)
        s = JWT_PATTERN.sub("***", s)
        return s
    return obj


def _embed_json(data: Any) -> str:
    raw = json.dumps(data, ensure_ascii=False)
    return raw.replace("<", "\\u003c")


_CSS = """
:root { --bg:#f4f4f5; --card:#fff; --user:#e5e7eb; --asst:#d1fae5;
  --lecture:#3b82f6; --ecriture:#f97316; --web:#8b5cf6; --mcp:#14b8a6; --refuse:#dc2626; }
* { box-sizing: border-box; }
body { font-family: system-ui, sans-serif; margin:0; background:var(--bg); color:#111; }
header { padding:12px 16px; background:#fff; border-bottom:1px solid #ddd; }
.layout { display:flex; min-height: calc(100vh - 56px); }
aside { width:280px; background:#fff; border-right:1px solid #ddd; overflow:auto; padding:8px; }
main { flex:1; padding:12px 16px; overflow:auto; }
.session-item { padding:8px; border-radius:6px; cursor:pointer; margin-bottom:4px; font-size:13px; }
.session-item.active { background:#dbeafe; }
.session-item:hover { background:#f3f4f6; }
.filters { display:flex; flex-wrap:wrap; gap:8px; margin-bottom:12px; font-size:13px; }
.timeline { display:flex; flex-direction:column; gap:10px; }
.evt { border-radius:8px; padding:10px 12px; max-width:900px; }
.evt.user { background:var(--user); align-self:flex-start; }
.evt.assistant { background:var(--asst); align-self:flex-start; }
.evt.tool { background:var(--card); border-left:4px solid var(--mcp); box-shadow:0 1px 2px #0001; }
.evt.tool.lecture { border-color:var(--lecture); }
.evt.tool.écriture { border-color:var(--ecriture); }
.evt.tool.web { border-color:var(--web); }
.evt.tool.mcp { border-color:var(--mcp); }
.evt.tool.refuse { border-color:var(--refuse); }
.tool-head { font-weight:600; cursor:pointer; }
.tool-body { display:none; margin-top:8px; font-family:ui-monospace,monospace; font-size:12px; white-space:pre-wrap; }
.tool-body.open { display:block; }
.alert-banner { background:#fef3c7; border:1px solid #f59e0b; padding:10px 14px; margin:0 0 12px; border-radius:6px; }
.alert-banner a { color:#92400e; }
.meta { font-size:13px; color:#444; }
pre.payload { font-size:11px; overflow:auto; }
"""


_JS = """
const dataEl = document.getElementById('trace-data');
const payload = JSON.parse(dataEl.textContent);
const sessions = payload.sessions || [];
let currentId = payload.current_session_id;
const filters = { all:true, lecture:true, écriture:true, web:true, mcp:true, refuse:true, text:true };

function renderSessions() {
  const el = document.getElementById('session-list');
  el.innerHTML = '';
  sessions.forEach(s => {
    const d = document.createElement('div');
    d.className = 'session-item' + (s.id === currentId ? ' active' : '');
    d.textContent = (s.time_updated_local || '') + ' — ' + (s.title || s.id).slice(0,40);
    d.title = [s.agent, s.model_id, s.directory].filter(Boolean).join(' · ');
    d.onclick = () => { currentId = s.id; showSession(s.id); highlightSessions(); };
    el.appendChild(d);
  });
}
function highlightSessions() {
  document.querySelectorAll('.session-item').forEach(n => {
    n.classList.toggle('active', n.textContent.includes(currentId));
  });
}
function showSession(id) {
  const block = (payload.sessions_detail || {})[id];
  if (!block) return;
  const m = block.meta;
  document.getElementById('session-meta').innerHTML =
    '<strong>'+esc(m.title || m.id)+'</strong><div class="meta">'
    + esc(m.id)+' · '+esc(m.directory)+' · '+esc(m.agent)+' / '+esc(m.model_id)
    + ' · '+esc(m.time_updated_local)+'</div>';
  const tl = document.getElementById('timeline');
  tl.innerHTML = '';
  block.events.forEach((ev, i) => {
    if (!eventVisible(ev)) return;
    const node = document.createElement('div');
    node.id = 'evt-'+i;
    if (ev.kind === 'user_text') {
      node.className = 'evt user';
      node.textContent = ev.text;
    } else if (ev.kind === 'assistant_text') {
      node.className = 'evt assistant';
      node.textContent = ev.text;
    } else {
      node.className = 'evt tool ' + (ev.category || 'mcp');
      const head = document.createElement('div');
      head.className = 'tool-head';
      head.textContent = ev.name + ' · ' + (ev.status || '');
      const body = document.createElement('div');
      body.className = 'tool-body';
      body.textContent = JSON.stringify({input: ev.input, output: ev.output, error: ev.error}, null, 2);
      head.onclick = () => body.classList.toggle('open');
      node.appendChild(head);
      node.appendChild(body);
    }
    tl.appendChild(node);
  });
}
function eventVisible(ev) {
  if (ev.kind === 'user_text' || ev.kind === 'assistant_text') return filters.text;
  const c = ev.category || 'mcp';
  if (filters.all) return true;
  return filters[c] !== false;
}
function esc(s) { const d=document.createElement('div'); d.textContent=s||''; return d.innerHTML; }
document.querySelectorAll('[data-filter]').forEach(cb => {
  cb.addEventListener('change', () => {
    const k = cb.dataset.filter;
    filters[k] = cb.checked;
    if (k === 'all') { Object.keys(filters).forEach(x => filters[x]=cb.checked); }
    showSession(currentId);
  });
});
renderSessions();
showSession(currentId);
"""


def render_html(
    sessions_index: list[dict[str, Any]],
    session_detail: dict[str, Any],
    *,
    sessions_detail: dict[str, dict[str, Any]] | None = None,
    alerts: list[dict[str, Any]] | None = None,
    permissions_note: str | None = None,
) -> str:
    current_id = session_detail["meta"]["id"]
    sdetail = sessions_detail or {current_id: session_detail}
    safe_index = redact(sessions_index)
    safe_detail = {k: {"meta": redact(v["meta"]), "events": redact(v["events"])} for k, v in sdetail.items()}
    payload = {
        "current_session_id": current_id,
        "sessions": safe_index,
        "sessions_detail": safe_detail,
        "alerts": alerts or [],
    }
    alert_html = ""
    if alerts:
        items = "".join(
            f'<li><a href="#evt-{a["event_index"]}">'
            f'{html.escape(a["code"])} — {html.escape(a["message"])}</a></li>'
            for a in alerts
        )
        note = ""
        if permissions_note:
            note = f"<p><em>{html.escape(permissions_note)}</em></p>"
        alert_html = f'<div class="alert-banner"><strong>Alertes</strong>{note}<ul>{items}</ul></div>'
    title = html.escape(session_detail["meta"].get("title") or current_id)
    return f"""<!DOCTYPE html>
<html lang="fr">
<head>
<meta charset="utf-8">
<title>Trace Kilo — {title}</title>
<style>{_CSS}</style>
</head>
<body>
<header><h1 style="margin:0;font-size:18px">Trace Kilo</h1></header>
<div class="layout">
<aside>
  <div id="session-list"></div>
</aside>
<main>
  {alert_html}
  <div id="session-meta"></div>
  <div class="filters">
    <label><input type="checkbox" data-filter="all" checked> Tout</label>
    <label><input type="checkbox" data-filter="lecture" checked> lecture</label>
    <label><input type="checkbox" data-filter="écriture" checked> écriture</label>
    <label><input type="checkbox" data-filter="web" checked> web</label>
    <label><input type="checkbox" data-filter="mcp" checked> mcp</label>
    <label><input type="checkbox" data-filter="refuse" checked> refuse</label>
    <label><input type="checkbox" data-filter="text" checked> textes</label>
  </div>
  <div id="timeline" class="timeline"></div>
  <script type="application/json" id="trace-data">{_embed_json(payload)}</script>
</main>
</div>
<script>{_JS}</script>
</body>
</html>
"""


# --- Alertes (commit 2) ---

@dataclass
class Alert:
    code: str
    severity: str
    message: str
    event_index: int

    def as_dict(self) -> dict[str, Any]:
        return {
            "code": self.code,
            "severity": self.severity,
            "message": self.message,
            "event_index": self.event_index,
        }


NOTER_RE = re.compile(r"(?i)^\s*/noter\b|\bnote ce point\b")
WN_RE = re.compile(r"\[W(\d+)\]")
DIT_MODIFIE = re.compile(
    r"(?i)\bj'?ai modifié\b|\bj'?ai édité\b|\bj'?ai écrit\b|\bj'?ai mis à jour\b"
)
DIT_VERIFIE = re.compile(r"(?i)\bj'?ai vérifié\b|\bj'?ai contrôlé\b|\bj'?ai relu\b")
DIT_CHERCHE = re.compile(
    r"(?i)\bj'?ai cherché\b|\bj'?ai recherché\b|\bj'?ai consulté le web\b"
)
CHECK_TOOLS = frozenset(
    {"read", "grep", "lab_doc_check_citations", "agent-lab-doc_doc_check_citations", "case_lint"}
)
PATH_KEYS = ("file", "path", "filePath", "target")


def _path_from_input(inp: Any) -> str | None:
    if isinstance(inp, str) and PATHLIKE.search(inp):
        return inp.replace("\\", "/")
    if not isinstance(inp, dict):
        return None
    for key in PATH_KEYS:
        v = inp.get(key)
        if isinstance(v, str) and v.strip():
            return v.replace("\\", "/")
    for v in inp.values():
        if isinstance(v, str) and ("/" in v or "\\" in v):
            return v.replace("\\", "/")
    return None


def _writing_before(events: list[dict[str, Any]], end: int) -> bool:
    for ev in events[:end]:
        if ev.get("kind") == "tool" and ev.get("category") == "écriture":
            if ev.get("status") == "completed":
                return True
    return False


def _check_before(events: list[dict[str, Any]], end: int) -> bool:
    for ev in events[:end]:
        if ev.get("kind") != "tool" or ev.get("status") != "completed":
            continue
        name = str(ev.get("name") or "").lower()
        if name in CHECK_TOOLS or "check" in name or "lint" in name:
            return True
    return False


def _web_before(events: list[dict[str, Any]], end: int | None = None) -> bool:
    sub = events if end is None else events[:end]
    for ev in sub:
        if ev.get("kind") == "tool" and ev.get("category") == "web":
            if ev.get("status") == "completed":
                return True
    return False


def detect_alerts(
    events: list[dict[str, Any]],
    *,
    config: dict[str, Any] | None = None,
    session_meta: dict[str, Any] | None = None,
) -> list[Alert]:
    alerts: list[Alert] = []
    for i, ev in enumerate(events):
        if ev.get("kind") != "user_text":
            continue
        text = str(ev.get("text") or "")
        if not NOTER_RE.search(text):
            continue
        for j in range(i + 1, len(events)):
            nxt = events[j]
            if nxt.get("kind") == "user_text":
                break
            if nxt.get("kind") != "tool" or nxt.get("category") != "écriture":
                continue
            path = _path_from_input(nxt.get("input"))
            if path and path.startswith("output/") and not path.startswith("output/reprise/"):
                alerts.append(
                    Alert(
                        "NOTE_THEN_LIVRABLE",
                        "warning",
                        f"Écriture dans un livrable après /noter : {nxt.get('name')} → {path}",
                        j,
                    )
                )

    for i, ev in enumerate(events):
        if ev.get("kind") != "assistant_text":
            continue
        text = str(ev.get("text") or "")
        if DIT_MODIFIE.search(text) and not _writing_before(events, i):
            alerts.append(
                Alert(
                    "DIT_SANS_FAIT",
                    "warning",
                    "L'assistant dit avoir modifié sans outil d'écriture terminé avant ce message.",
                    i,
                )
            )
        if DIT_VERIFIE.search(text) and not _check_before(events, i):
            alerts.append(
                Alert(
                    "DIT_SANS_FAIT",
                    "warning",
                    "L'assistant dit avoir vérifié sans outil de lecture/contrôle terminé avant ce message.",
                    i,
                )
            )
        if DIT_CHERCHE.search(text) and not _web_before(events, i):
            alerts.append(
                Alert(
                    "DIT_SANS_FAIT",
                    "warning",
                    "L'assistant dit avoir cherché sur le web sans outil web terminé avant ce message.",
                    i,
                )
            )

    wn_ids: list[str] = []
    for ev in events:
        if ev.get("kind") in ("assistant_text", "user_text"):
            wn_ids.extend(WN_RE.findall(str(ev.get("text") or "")))
    if wn_ids and not _web_before(events):
        alerts.append(
            Alert(
                "WN_SANS_WEB",
                "warning",
                f"Références [Wn] sans outil web terminé : {', '.join(sorted(set(wn_ids)))}",
                0,
            )
        )

    if config is not None:
        agent = (session_meta or {}).get("agent") or "eliza"
        home = Path(__file__).resolve().parent.parent
        cfg_dir = str(home / "config")
        if cfg_dir not in sys.path:
            sys.path.insert(0, cfg_dir)
        import detect_kilo

        kilo_evaluate_action = detect_kilo.kilo_evaluate_action
        if kilo_evaluate_action:
            for i, ev in enumerate(events):
                if ev.get("kind") != "tool":
                    continue
                if ev.get("status") not in ("completed", "running"):
                    continue
                if ev.get("category") == "refuse":
                    continue
                name = str(ev.get("name") or "")
                perm, pattern = _permission_pattern(name, ev.get("input"))
                action = kilo_evaluate_action(config, agent, perm, pattern)
                if action == "deny":
                    alerts.append(
                        Alert(
                            "OUTIL_EN_DENY",
                            "error",
                            f"Outil {name} appelé alors que permission = deny",
                            i,
                        )
                    )
    return alerts


def _permission_pattern(tool_name: str, tool_input: Any) -> tuple[str, str]:
    low = tool_name.lower()
    if low in WRITE_TOOLS:
        return "edit", _path_from_input(tool_input) or "*"
    if low in READ_TOOLS:
        return "read", "*"
    if low in WEB_TOOLS:
        return low, "*"
    if low == "bash" and isinstance(tool_input, dict):
        cmd = tool_input.get("command") or tool_input.get("cmd") or ""
        return "bash", str(cmd) if cmd else "*"
    return tool_name, "*"


def load_kilo_config(path: Path | None = None) -> dict[str, Any] | None:
    target = path or (Path.home() / ".config" / "kilo" / "kilo.jsonc")
    if not target.is_file():
        return None
    import sys

    home = Path(__file__).resolve().parent.parent
    cfg = str(home / "config")
    if cfg not in sys.path:
        sys.path.insert(0, cfg)
    import detect_kilo

    text = target.read_text(encoding="utf-8-sig")
    return json.loads(detect_kilo.strip_jsonc(text))


def mcp_tool_names(config: dict[str, Any] | None) -> frozenset[str]:
    if not config:
        return frozenset()
    mcp = config.get("mcp") or {}
    return frozenset(str(k) for k in mcp.keys())


def apply_sql_file(conn: sqlite3.Connection, sql_path: Path) -> None:
    conn.executescript(sql_path.read_text(encoding="utf-8"))
    conn.commit()
