#!/usr/bin/env python3
"""
agent-lab :: mail.py  v1.2.0

Index local des PST en allowlist, hors de l'affaire. Lecture seule, aucun
appel reseau. La recherche tape SQLite FTS. Seul un message designe est
ecrit dans extracts/mail/.

Usage
-----
  mail.py diagnose
  mail.py index          # relit seulement les PST dont la taille ou la date a change
  mail.py search --query "carte EP" [--sender Pierre] [--after YYYY-MM-DD] [--before YYYY-MM-DD] [--limit 8] [--scope recent|all] [--year YYYY] [--root .]
  mail.py get --id <id> [--max-chars 4000] [--root .]
  mail.py stage --id <id> --layer memoire|piece --root .
  mail.py unstage --id <id> --root .
  mail.py export --id <id> --name fichier.pdf --root .

Codes de sortie
---------------
  0 ok | 2 usage | 4 dependance | 5 refuse (allowlist, verrou, plafond, index absent)
"""
from __future__ import annotations

import argparse
import hashlib
import html
import json
import os
import re
import sqlite3
import sys
import time
import unicodedata
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable, Iterator
from zoneinfo import ZoneInfo

SCRIPTS = Path(__file__).resolve().parent
TOOL = "agent-lab/mail.py"
VERSION = "1.2.0"
PREVIEW_REL = Path("extracts") / "mail" / "_preview"
PARIS = ZoneInfo("Europe/Paris")
DEFAULT_HITS = 8
MAX_HITS = 25
MAX_PST = 16
INDEX_PROGRESS_EVERY = 500
INDEX_PROGRESS_SECONDS = 15
MAX_STAGED = 100
EXCERPT_LEN = 180
GET_CHARS = 4000
LAYER_NOTE = (
    "Mail = ce qui a ete ecrit, PAS une mesure. "
    "Un chiffre de mail est a confirmer tant que NOTES.md ne l'adopte pas. "
    "PJ listees : octets dans sources/ seulement sur demande."
)
SEARCH_RENDER_RULE = (
    "RESTITUE CETTE LISTE TELLE QUELLE dans le message de chat. "
    "Le sujet est un lien markdown. Son href est un chemin relatif de l'affaire : "
    "il commence par extracts/mail/_preview/ et finit par .txt. "
    "Garde ce href tel quel. "
    "Pas de barre initiale, pas de chevrons, pas de C:, pas de /C:, "
    "pas de file:///, pas de vscode://, pas de outlook:, pas de .md, "
    "pas un chemin seul en code span : ces formes ne s'ouvrent pas. "
    "Un apercu .txt n'est pas un ancrage : pas de journal, on ne le cite pas. "
    "Le tool question n'affiche que du texte brut : colle la liste dans le chat "
    "AVANT de l'appeler. Une liste seulement dans question laisse l'utilisateur "
    "sans lien. Ne reecris pas les lignes, ne retire pas les URL. "
    "Consigne qui designe un message (personne, jour, sujet) : "
    "un seul hit → mail_get, reponds a partir du corps, demande si on ancre. "
    "Pas de mail_stage sans un oui. "
    "Plusieurs hits → liste, pas de get ni de stage, attends le choix. "
    "Aucun hit → dis-le, n'elargis pas la date, l'expediteur, ni la portee. "
    "Question ouverte → liste, get seulement apres un choix, stage seulement apres un oui. "
    "Un avis INDEX PERIME en fin de message : les hits de ce fichier sont deja dans le resultat. "
    "Montre-les. Nomme l'avertissement, donne la commande, ne lance pas l'index. "
    "Ce n'est pas une exclusion : Outlook change souvent la date ou la taille en ouvrant le PST. "
    "Un avis INDEX ABSENT ou PST ABSENT : ce fichier n'a pas de lignes, dis-le. "
    f"Plafond d'affichage {MAX_HITS}."
)

WORD_RE = re.compile(r"\w+", re.UNICODE)
DATE_ONLY_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
ARCHIVE_NAME_RE = re.compile(r"^archive_(\d{4})\.pst$", re.IGNORECASE)
RECENT_PST_NAME = "courrier-recent.pst"
YEAR_RE = re.compile(r"^\d{4}$")
MESSAGE_ID_RE = re.compile(r"^Message-ID:\s*(.+)$", re.IGNORECASE | re.MULTILINE)
FROM_RE = re.compile(r"^From:\s*(.+)$", re.IGNORECASE | re.MULTILINE)
TAG_RE = re.compile(r"<[^>]+>")
SCRIPT_RE = re.compile(r"(?is)<(script|style).*?>.*?</\1>")
CHARSET_RE = re.compile(br"charset\s*=\s*[\"']?\s*([A-Za-z0-9._+-]+)", re.I)
# Outlook etiquette souvent windows-1258 un corps qui est du Windows-1252.
CHARSET_ALIASES = {"windows-1258": "cp1252", "cp1258": "cp1252"}


class MailError(Exception):
    def __init__(self, code: int, message: str):
        super().__init__(message)
        self.code = code
        self.message = message


def home_dir() -> Path:
    return Path(os.environ.get("AGENT_LAB_HOME") or SCRIPTS.parent)


def env_value(name: str, fallback: str = "") -> str:
    value = os.environ.get(name, "").strip()
    if value:
        return value
    dotenv = home_dir() / ".env"
    if dotenv.is_file():
        for line in dotenv.read_text(encoding="utf-8-sig").splitlines():
            stripped = line.strip()
            if not stripped or stripped.startswith("#"):
                continue
            if stripped.startswith(name + "="):
                found = stripped.split("=", 1)[1].strip().strip('"').strip("'")
                if found:
                    return found
    return fallback


def index_db_path() -> Path:
    override = env_value("MAIL_INDEX_DIR")
    if override:
        return Path(override).expanduser().resolve() / "mail.sqlite"
    local = os.environ.get("LOCALAPPDATA") or str(Path.home() / "AppData" / "Local")
    return Path(local) / "agent-lab" / "mail-index" / "mail.sqlite"


def allowed_pst_paths() -> list[Path]:
    raw = env_value("MAIL_PST")
    if not raw:
        raise MailError(
            5,
            f"MAIL_PST vide. Renseigne au plus {MAX_PST} chemins PST dans "
            "$AGENT_LAB_HOME/.env, separes par des points-virgules.",
        )
    parts = [part.strip().strip('"').strip("'") for part in raw.split(";")]
    paths: list[Path] = []
    seen: set[str] = set()
    for part in parts:
        if not part:
            continue
        resolved = str(Path(part).expanduser().resolve())
        key = resolved.casefold()
        if key in seen:
            continue
        seen.add(key)
        paths.append(Path(resolved))
    if not paths:
        raise MailError(5, "MAIL_PST ne contient aucun chemin.")
    if len(paths) > MAX_PST:
        raise MailError(
            5,
            f"MAIL_PST : {len(paths)} fichiers, plafond {MAX_PST}.",
        )
    return paths


def assert_allowed(pst: str) -> Path:
    target = str(Path(pst).expanduser().resolve())
    for path in allowed_pst_paths():
        if str(path).casefold() == target.casefold():
            return path
    raise MailError(5, "PST hors allowlist MAIL_PST. Pas de lecture hors liste.")


def current_civil_year(now: datetime | None = None) -> int:
    moment = now if now is not None else datetime.now(PARIS)
    if moment.tzinfo is None:
        moment = moment.replace(tzinfo=PARIS)
    else:
        moment = moment.astimezone(PARIS)
    return moment.year


def archive_year(path: Path) -> int | None:
    match = ARCHIVE_NAME_RE.match(path.name)
    if match is None:
        return None
    return int(match.group(1))


def is_recent_pst(path: Path) -> bool:
    return path.name.casefold() == RECENT_PST_NAME


def select_pst_paths(
    paths: list[Path],
    scope: str = "recent",
    year: str = "",
    now: datetime | None = None,
) -> list[Path]:
    """Fichiers de la portee. year gagne sur scope. Defaut : annee courante,
    annee precedente, et Courrier-recent.pst.
    """
    wanted = (year or "").strip()
    chosen = (scope or "").strip().lower()
    if wanted:
        if not YEAR_RE.fullmatch(wanted):
            raise MailError(2, "year : quatre chiffres, ex. 2021.")
        if chosen not in {"", "recent", "all", "year"}:
            raise MailError(2, "scope : recent ou all.")
        return _paths_for_year(paths, int(wanted), now)
    if chosen in {"", "recent"}:
        return _paths_for_recent(paths, now)
    if chosen == "all":
        return list(paths)
    raise MailError(2, "scope : recent ou all.")


def _paths_for_year(paths: list[Path], target: int, now: datetime | None) -> list[Path]:
    civil = current_civil_year(now)
    selected = [
        path
        for path in paths
        if archive_year(path) == target or (target == civil and is_recent_pst(path))
    ]
    if selected:
        return selected
    expected = f"Archive_{target}.pst"
    if target == civil:
        expected += ", Courrier-recent.pst"
    raise MailError(5, f"Portee annee {target} : aucun {expected} dans MAIL_PST.")


def _paths_for_recent(paths: list[Path], now: datetime | None) -> list[Path]:
    civil = current_civil_year(now)
    keep = {civil, civil - 1}
    selected = [
        path for path in paths if is_recent_pst(path) or archive_year(path) in keep
    ]
    if selected:
        return selected
    raise MailError(
        5,
        "Portee recente : aucun Courrier-recent.pst, "
        f"Archive_{civil}.pst ni Archive_{civil - 1}.pst dans MAIL_PST. "
        "scope=all interroge toute la liste.",
    )


def scope_note(paths: list[Path], scope: str, year: str) -> str:
    wanted = (year or "").strip()
    label = f"annee {wanted}" if wanted else ((scope or "recent").strip().lower() or "recent")
    names = ", ".join(path.name for path in paths)
    return f"Portee {label} : {names}."


def decode_bytes(raw: bytes) -> str:
    if raw.startswith(b"\xff\xfe") or raw.startswith(b"\xfe\xff"):
        return raw.decode("utf-16", "replace")
    try:
        return raw.decode("utf-8")
    except UnicodeDecodeError:
        return raw.decode("cp1252", "replace")


def decode_text(raw: Any) -> str:
    if raw is None:
        return ""
    if isinstance(raw, str):
        return raw
    if isinstance(raw, bytes):
        return decode_bytes(raw)
    return str(raw)


def decode_html_bytes(raw: bytes) -> str:
    if raw.startswith(b"\xff\xfe") or raw.startswith(b"\xfe\xff"):
        return raw.decode("utf-16", "replace")
    match = CHARSET_RE.search(raw[:4000])
    if match:
        name = match.group(1).decode("ascii", "ignore").strip().lower()
        name = CHARSET_ALIASES.get(name, name)
        try:
            return raw.decode(name)
        except (LookupError, UnicodeDecodeError):
            pass
    return decode_bytes(raw)


def html_to_text(raw: str) -> str:
    text = SCRIPT_RE.sub(" ", raw)
    text = re.sub(r"(?i)<br\s*/?>", "\n", text)
    text = re.sub(r"(?i)</p>", "\n", text)
    text = re.sub(r"(?i)</div>", "\n", text)
    text = TAG_RE.sub(" ", text)
    return html.unescape(text).replace("\xa0", " ")


def excerpt_of(body: str, limit: int = EXCERPT_LEN) -> str:
    for line in body.splitlines():
        flat = " ".join(line.split())
        if flat:
            return flat[:limit]
    flat = " ".join(body.split())
    return flat[:limit]


def bound_to_utc(value: str) -> str:
    text = (value or "").strip()
    if not text:
        raise MailError(2, "date vide")
    if DATE_ONLY_RE.fullmatch(text):
        local = datetime.fromisoformat(text).replace(tzinfo=PARIS)
        return local.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    try:
        parsed = datetime.fromisoformat(text.replace("Z", "+00:00"))
    except ValueError as exc:
        raise MailError(2, f"date illisible : {text}") from exc
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=timezone.utc)
    return parsed.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def fts_query(text: str) -> str:
    tokens = WORD_RE.findall(text or "")
    if not tokens:
        return ""
    return " AND ".join('"' + token.replace('"', "") + '"' for token in tokens)


def slugify(value: str, limit: int = 48) -> str:
    text = unicodedata.normalize("NFKD", value or "")
    text = "".join(ch for ch in text if not unicodedata.combining(ch))
    text = re.sub(r"[^A-Za-z0-9]+", "-", text).strip("-").lower()
    return (text or "message")[:limit]


def yaml_quote(value: str) -> str:
    text = str(value or "").replace("\n", " ").strip()
    if not text:
        return '""'
    if re.search(r'[:#\[\]{}"\']', text) or text != text.strip():
        return '"' + text.replace("\\", "\\\\").replace('"', '\\"') + '"'
    return text


def safe_filename(name: str) -> str:
    base = Path(name or "").name
    base = re.sub(r'[<>:"/\\|?*\x00-\x1f]', "_", base).strip(" .")
    return (base or "piece-jointe")[:120]


def make_id(
    pst_name: str,
    message_id: str,
    sent: str,
    sender: str,
    subject: str,
    folder: str,
) -> tuple[str, str]:
    base = message_id.strip() or "\n".join([sent, sender, subject, folder])
    digest = hashlib.sha256(f"{pst_name}\n{base}".encode("utf-8")).hexdigest()[:12]
    return digest, base


def as_utc(value: Any) -> str:
    if not isinstance(value, datetime):
        return ""
    if value.tzinfo is None:
        value = value.replace(tzinfo=timezone.utc)
    else:
        value = value.astimezone(timezone.utc)
    return value.strftime("%Y-%m-%dT%H:%M:%SZ")


def entry_string(record: Any, entry_type: int) -> str:
    try:
        entry = record.get_entry_by_type(entry_type)
    except Exception:
        return ""
    if entry is None:
        return ""
    try:
        return decode_text(entry.get_data_as_string()).strip()
    except Exception:
        return ""


def message_body(msg: Any) -> str:
    plain = decode_text(getattr(msg, "plain_text_body", None)).strip()
    raw_html = getattr(msg, "html_body", None)
    if isinstance(raw_html, bytes):
        html_text = html_to_text(decode_html_bytes(raw_html)).strip()
    else:
        html_text = html_to_text(decode_text(raw_html)).strip()
    if plain and "\ufffd" not in plain:
        return plain
    if html_text:
        return html_text
    return plain


def message_id_of(msg: Any, headers: str) -> str:
    try:
        record_set = msg.get_record_set(0)
        found = entry_string(record_set, 0x1035)
        if found:
            return found.strip()
    except Exception:
        pass
    match = MESSAGE_ID_RE.search(headers or "")
    return match.group(1).strip() if match else ""


def sender_address_of(msg: Any, headers: str) -> str:
    try:
        record_set = msg.get_record_set(0)
        found = entry_string(record_set, 0x0C1F)
        if found:
            return found.strip()
    except Exception:
        pass
    match = FROM_RE.search(headers or "")
    return match.group(1).strip() if match else ""


def recipients_of(msg: Any) -> str:
    try:
        recs = msg.recipients
        count = recs.number_of_recipients
    except Exception:
        return ""
    parts: list[str] = []
    for index in range(count):
        try:
            rec = recs.get_recipient(index)
        except Exception:
            continue
        name = entry_string(rec, 0x3001)
        smtp = entry_string(rec, 0x39FE) or entry_string(rec, 0x3003)
        if name and smtp:
            parts.append(f"{name} <{smtp}>")
        elif name or smtp:
            parts.append(name or smtp)
    return "; ".join(parts)[:500]


def attachments_of(msg: Any) -> list[dict[str, Any]]:
    try:
        count = msg.number_of_attachments
    except Exception:
        return []
    items: list[dict[str, Any]] = []
    for index in range(count):
        try:
            att = msg.get_attachment(index)
            name = (att.long_filename or "").strip() or f"piece-jointe-{index}"
            size = int(att.size or 0)
        except Exception:
            continue
        items.append({"name": name, "size": size, "index": index})
    return items


def record_from_message(msg: Any, pst: Path, folder: str, msg_index: int) -> dict[str, Any]:
    headers = decode_text(getattr(msg, "transport_headers", None))
    subject = decode_text(getattr(msg, "subject", None)).replace("\n", " ").strip()
    sender_name = decode_text(getattr(msg, "sender_name", None)).replace("\n", " ").strip()
    sender_address = sender_address_of(msg, headers)
    sent = as_utc(getattr(msg, "client_submit_time", None)) or as_utc(
        getattr(msg, "delivery_time", None)
    )
    body = message_body(msg)
    message_id = message_id_of(msg, headers)
    pst_name = pst.name
    short_id, stable = make_id(pst_name, message_id, sent, sender_name, subject, folder)
    return {
        "id": short_id,
        "stable_key": stable,
        "pst": str(pst),
        "pst_name": pst_name,
        "folder": folder,
        "identifier": int(msg.identifier),
        "msg_index": msg_index,
        "message_id": message_id,
        "sent_utc": sent,
        "sender_name": sender_name,
        "sender_address": sender_address,
        "recipients": recipients_of(msg),
        "subject": subject,
        "body": body,
        "excerpt": excerpt_of(body),
        "attachments": attachments_of(msg),
    }


def connect(path: Path | None = None) -> sqlite3.Connection:
    db = path or index_db_path()
    db.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(db)
    conn.row_factory = sqlite3.Row
    conn.executescript(
        """
        CREATE TABLE IF NOT EXISTS messages (
            id TEXT PRIMARY KEY,
            stable_key TEXT NOT NULL,
            pst TEXT NOT NULL,
            pst_name TEXT NOT NULL,
            folder TEXT NOT NULL,
            identifier INTEGER NOT NULL,
            msg_index INTEGER NOT NULL,
            message_id TEXT NOT NULL,
            sent_utc TEXT NOT NULL,
            sender_name TEXT NOT NULL,
            sender_address TEXT NOT NULL,
            recipients TEXT NOT NULL,
            subject TEXT NOT NULL,
            body TEXT NOT NULL,
            excerpt TEXT NOT NULL,
            attachments_json TEXT NOT NULL
        );
        CREATE VIRTUAL TABLE IF NOT EXISTS messages_fts USING fts5(
            id UNINDEXED,
            subject,
            sender,
            body,
            attachments,
            tokenize = "unicode61 remove_diacritics 2"
        );
        CREATE TABLE IF NOT EXISTS pst_state (
            path TEXT PRIMARY KEY,
            size INTEGER NOT NULL,
            mtime_ns INTEGER NOT NULL,
            indexed_at TEXT NOT NULL,
            count INTEGER NOT NULL
        );
        """
    )
    return conn


def delete_pst_rows(conn: sqlite3.Connection, pst: str) -> None:
    rows = conn.execute("SELECT id FROM messages WHERE pst = ?", (pst,)).fetchall()
    for row in rows:
        conn.execute("DELETE FROM messages_fts WHERE id = ?", (row["id"],))
    conn.execute("DELETE FROM messages WHERE pst = ?", (pst,))
    conn.execute("DELETE FROM pst_state WHERE path = ?", (pst,))


def insert_record(conn: sqlite3.Connection, rec: dict[str, Any]) -> None:
    attachments = rec.get("attachments") or []
    conn.execute(
        """
        INSERT OR REPLACE INTO messages (
            id, stable_key, pst, pst_name, folder, identifier, msg_index,
            message_id, sent_utc, sender_name, sender_address, recipients,
            subject, body, excerpt, attachments_json
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            rec["id"],
            rec["stable_key"],
            rec["pst"],
            rec["pst_name"],
            rec["folder"],
            int(rec["identifier"]),
            int(rec["msg_index"]),
            rec.get("message_id") or "",
            rec.get("sent_utc") or "",
            rec.get("sender_name") or "",
            rec.get("sender_address") or "",
            rec.get("recipients") or "",
            rec.get("subject") or "",
            rec.get("body") or "",
            rec.get("excerpt") or excerpt_of(rec.get("body") or ""),
            json.dumps(attachments, ensure_ascii=False),
        ),
    )
    names = " ".join(item.get("name") or "" for item in attachments)
    sender = " ".join(
        part for part in (rec.get("sender_name") or "", rec.get("sender_address") or "") if part
    )
    conn.execute("DELETE FROM messages_fts WHERE id = ?", (rec["id"],))
    conn.execute(
        """
        INSERT INTO messages_fts (id, subject, sender, body, attachments)
        VALUES (?, ?, ?, ?, ?)
        """,
        (rec["id"], rec.get("subject") or "", sender, rec.get("body") or "", names),
    )


def mark_indexed(conn: sqlite3.Connection, path: Path, count: int) -> None:
    stat = path.stat()
    conn.execute(
        """
        INSERT OR REPLACE INTO pst_state (path, size, mtime_ns, indexed_at, count)
        VALUES (?, ?, ?, ?, ?)
        """,
        (
            str(path),
            stat.st_size,
            stat.st_mtime_ns,
            datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
            count,
        ),
    )


INDEX_COMMAND = 'Lance : python "$AGENT_LAB_HOME/scripts/mail.py" index'


def pst_status(conn: sqlite3.Connection, path: Path) -> str:
    if not path.is_file():
        return "absent"
    row = conn.execute(
        "SELECT size, mtime_ns FROM pst_state WHERE path = ?",
        (str(path),),
    ).fetchone()
    if row is None:
        return "unindexed"
    stat = path.stat()
    if int(row["size"]) != stat.st_size or int(row["mtime_ns"]) != stat.st_mtime_ns:
        return "stale"
    return "fresh"


def status_line(path: Path, status: str) -> str:
    if status == "absent":
        return f"PST ABSENT : {path.name}"
    if status == "unindexed":
        return f"INDEX ABSENT : {path.name}"
    if status == "stale":
        return f"INDEX PERIME : {path.name}"
    return ""


def partition_paths(
    conn: sqlite3.Connection, paths: list[Path]
) -> tuple[list[Path], list[str]]:
    """Fichiers deja indexes, meme perimes, plus les avertissements.

    Un PST perime reste cherchable : les lignes sont dans SQLite. Outlook
    change souvent la date ou la taille en ouvrant le fichier. Seuls un
    index absent et un fichier absent n'ont rien a interroger.
    """
    searchable: list[Path] = []
    gaps: list[str] = []
    for path in paths:
        status = pst_status(conn, path)
        if status in {"fresh", "stale"}:
            searchable.append(path)
        line = status_line(path, status)
        if line:
            gaps.append(line)
    return searchable, gaps


def gap_message(gaps: list[str], *, partial: bool) -> str:
    stale = [line for line in gaps if line.startswith("INDEX PERIME")]
    blocked = [line for line in gaps if line not in stale]
    lines: list[str] = []
    if stale:
        lines.extend(stale)
        lines.append(
            "Ces fichiers ont change depuis le dernier index. "
            "Les hits viennent quand meme de SQLite. "
            "Outlook suffit souvent a changer la date ou la taille, sans nouveau message. "
            "Nomme cet avertissement. Donne la commande. Ne lance pas l'index. "
            "N'elargis pas la date, l'expediteur, ni la portee."
        )
    if blocked:
        lines.extend(blocked)
        lines.append("Ces fichiers n'ont pas de lignes dans l'index : ils sont exclus.")
        if not partial:
            lines.append("La recherche ne reindexe pas toute seule.")
    if stale or blocked:
        lines.append(INDEX_COMMAND)
    return "\n".join(lines)


def settle_open_touches(
    conn: sqlite3.Connection,
    paths: list[Path],
    store: Any | None = None,
) -> None:
    """Outlook met a jour la date du PST en le montant, sans ajouter de message.

    Si seule la date a change et que le nombre de messages est le meme,
    l'index reste valable. Une taille differente, ou un nombre different,
    laisse le fichier perime.
    """
    pending: list[tuple[Path, int]] = []
    for path in paths:
        if pst_status(conn, path) != "stale":
            continue
        row = conn.execute(
            "SELECT size, count FROM pst_state WHERE path = ?",
            (str(path),),
        ).fetchone()
        if row is None:
            continue
        if int(row["size"]) != path.stat().st_size:
            continue
        pending.append((path, int(row["count"])))
    if not pending:
        return
    reader = store if store is not None else PffStore()
    for path, indexed in pending:
        try:
            found = reader.count_messages(path)
        except MailError:
            continue
        if found == indexed:
            mark_indexed(conn, path, indexed)
    conn.commit()


def freshness_report(conn: sqlite3.Connection, paths: list[Path]) -> str:
    _searchable, gaps = partition_paths(conn, paths)
    return gap_message(gaps, partial=True)


def pst_on_allowlist(pst: str) -> Path:
    target = str(Path(pst)).casefold()
    for path in allowed_pst_paths():
        if str(path).casefold() == target:
            return path
    raise MailError(5, "message hors allowlist MAIL_PST.")


def index_lag_note(conn: sqlite3.Connection, pst: str) -> str:
    """Avertissement si le fichier a bouge. N'empeche pas de lire SQLite."""
    match = pst_on_allowlist(pst)
    status = pst_status(conn, match)
    if status == "fresh":
        return ""
    if status == "stale":
        return (
            f"{status_line(match, status)}\n"
            "Le texte vient de l'index SQLite, pas d'une relecture du PST.\n"
            + INDEX_COMMAND
        )
    return gap_message([status_line(match, status)], partial=False)


def require_fresh_pst(conn: sqlite3.Connection, pst: str) -> None:
    """Reserve a l'export : les octets viennent du fichier, pas de SQLite."""
    match = pst_on_allowlist(pst)
    status = pst_status(conn, match)
    if status == "fresh":
        return
    raise MailError(
        5,
        f"{status_line(match, status)}\n"
        "Export refuse : les octets viennent du PST, pas de SQLite. "
        "Relance l'index, Outlook ferme.\n"
        + INDEX_COMMAND,
    )


def parse_limit(raw: str) -> int:
    try:
        value = int(str(raw).strip() or DEFAULT_HITS)
    except ValueError:
        value = DEFAULT_HITS
    return max(1, min(value, MAX_HITS))


def search_rows(
    conn: sqlite3.Connection,
    query: str,
    sender: str,
    after: str,
    before: str,
    limit: int,
    paths: list[Path],
) -> list[sqlite3.Row]:
    fts = fts_query(query)
    if not fts and not sender.strip() and not after.strip() and not before.strip():
        raise MailError(2, "precise query, sender, after ou before. Pas de parcours de toute la boite.")
    where = ["m.pst IN (%s)" % ",".join("?" for _ in paths)]
    params: list[Any] = [str(path) for path in paths]
    if fts:
        where.append(
            "m.id IN (SELECT id FROM messages_fts WHERE messages_fts MATCH ?)"
        )
        params.append(fts)
    if sender.strip():
        where.append(
            "(instr(lower(m.sender_name), lower(?)) > 0 "
            "OR instr(lower(m.sender_address), lower(?)) > 0)"
        )
        params.extend([sender.strip(), sender.strip()])
    if after.strip():
        where.append("m.sent_utc >= ?")
        params.append(bound_to_utc(after))
    if before.strip():
        where.append("m.sent_utc < ? AND m.sent_utc != ''")
        params.append(bound_to_utc(before))
    params.append(limit)
    sql = (
        "SELECT m.* FROM messages m WHERE "
        + " AND ".join(where)
        + " ORDER BY m.sent_utc DESC LIMIT ?"
    )
    return list(conn.execute(sql, params))


def preview_dir(root: Path) -> Path:
    path = root.resolve() / PREVIEW_REL
    path.mkdir(parents=True, exist_ok=True)
    return path


def link_label(value: str) -> str:
    text = (value or "(sans sujet)").replace("[", "").replace("]", "").strip()
    return text or "(sans sujet)"


def preview_href(path: Path, root: Path) -> str:
    # Le webview retire un href file:, vscode: ou C: avant le clic.
    # Un /C: passe DOMPurify, mais le modele le reecrit en C: (</C: ressemble
    # a une balise) et le clic ne mene nulle part. Un chemin relatif du
    # workspace, avec un point dans le nom, est ouvert par Kilo.
    # Un code span du meme chemin hors workspace est refuse : validateFiles
    # n'accepte que l'affaire.
    rel = path.resolve().relative_to(root.resolve()).as_posix()
    if rel.startswith("/") or ":" in rel or rel.startswith("."):
        raise MailError(5, f"href d'apercu inutilisable : {rel}")
    return rel


def write_preview(row: sqlite3.Row, root: Path) -> str:
    sender = row["sender_name"] or "?"
    if row["sender_address"]:
        sender = f"{sender} <{row['sender_address']}>"
    try:
        attachments = json.loads(row["attachments_json"] or "[]")
    except json.JSONDecodeError:
        attachments = []
    names = ", ".join(item.get("name") or "" for item in attachments if item.get("name")) or "-"
    page = "\n".join(
        [
            link_label(row["subject"]),
            "",
            "Apercu local, pas une piece de l'affaire.",
            f"date: {row['sent_utc'] or '?'}",
            f"de: {sender}",
            f"a: {row['recipients'] or '-'}",
            f"pst: {row['pst_name'] or ''}",
            f"pj: {names}",
            "",
            row["body"] or "",
            "",
        ]
    )
    dest = preview_dir(root) / f"{row['id']}.txt"
    dest.write_text(page, encoding="utf-8")
    return preview_href(dest, root)


def format_hit(row: sqlite3.Row, index: int, root: Path) -> str:
    try:
        attachments = json.loads(row["attachments_json"] or "[]")
    except json.JSONDecodeError:
        attachments = []
    names = ", ".join(item.get("name") or "" for item in attachments if item.get("name")) or "-"
    sender = row["sender_name"] or row["sender_address"] or "?"
    link = f"[{link_label(row['subject'])}]({write_preview(row, root)})"
    return (
        f"{index}. {link}  id={row['id']}  date={row['sent_utc'] or '?'} "
        f"de={sender}  pst={row['pst_name']}  pj={names}\n"
        f"   extrait: {row['excerpt'] or '(vide)'}"
    )


def format_search(
    rows: list[sqlite3.Row],
    scope_note_text: str = "",
    root: Path | None = None,
) -> str:
    note = f"{scope_note_text}\n\n" if scope_note_text else ""
    if not rows:
        return (
            f"{LAYER_NOTE}\n\n"
            f"{note}"
            "Aucun hit.\n"
            "Ne pas elargir la date, l'expediteur, ni la portee en silence."
        )
    lines = [LAYER_NOTE, ""]
    if scope_note_text:
        lines.extend([scope_note_text, ""])
    case = (root or Path.cwd()).resolve()
    lines.extend([SEARCH_RENDER_RULE, "", f"{len(rows)} hit(s)"])
    for index, row in enumerate(rows, start=1):
        lines.append(format_hit(row, index, case))
    return "\n".join(lines)


def fetch_message(conn: sqlite3.Connection, short_id: str, paths: list[Path]) -> sqlite3.Row:
    row = conn.execute("SELECT * FROM messages WHERE id = ?", (short_id.strip(),)).fetchone()
    if row is None:
        raise MailError(5, f"id introuvable dans l'index : {short_id}")
    allowed = {str(path).casefold() for path in paths}
    if str(row["pst"]).casefold() not in allowed:
        raise MailError(5, "message hors allowlist MAIL_PST.")
    return row


def format_get(row: sqlite3.Row, max_chars: int, staged: str = "") -> str:
    cap = max(200, max_chars or GET_CHARS)
    body = row["body"] or ""
    truncated = body[:cap]
    marker = ""
    if len(body) > cap:
        marker = "\n\n[tronque — mail_get avec un max_chars plus haut]\n"
    try:
        attachments = json.loads(row["attachments_json"] or "[]")
    except json.JSONDecodeError:
        attachments = []
    pj = ", ".join(
        f"{item.get('name')} ({item.get('size')} octets)" for item in attachments
    ) or "-"
    head = ""
    if staged:
        head = f"Deja ancre : {staged}\nLis ce fichier pour le texte complet.\n\n"
    sender = row["sender_name"] or "?"
    if row["sender_address"]:
        sender = f"{sender} <{row['sender_address']}>"
    return (
        f"{LAYER_NOTE}\n\n"
        f"{head}"
        f"produced_by: {TOOL} {VERSION}\n"
        f"id: {row['id']}\n"
        f"date: {row['sent_utc'] or '?'}\n"
        f"from: {sender}\n"
        f"to: {row['recipients'] or '-'}\n"
        f"subject: {row['subject'] or '(sans sujet)'}\n"
        f"folder: {row['folder'] or '?'}\n"
        f"pst: {row['pst_name']}\n"
        f"message_id: {row['message_id'] or '-'}\n"
        f"attachments: {pj}\n\n"
        f"{truncated}{marker}"
    )


def mail_dir(root: Path) -> Path:
    return root / "extracts" / "mail"


def index_path(root: Path) -> Path:
    return mail_dir(root) / "_index.json"


def load_case_index(root: Path) -> dict[str, Any]:
    path = index_path(root)
    if not path.is_file():
        return {"produced_by": f"{TOOL} {VERSION}", "messages": []}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError:
        return {"produced_by": f"{TOOL} {VERSION}", "messages": []}
    if not isinstance(data, dict):
        return {"produced_by": f"{TOOL} {VERSION}", "messages": []}
    data.setdefault("messages", [])
    return data


def write_case_index(root: Path, data: dict[str, Any]) -> None:
    path = index_path(root)
    path.parent.mkdir(parents=True, exist_ok=True)
    data["produced_by"] = f"{TOOL} {VERSION}"
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def staged_entry(root: Path, short_id: str) -> dict[str, Any] | None:
    for entry in load_case_index(root).get("messages") or []:
        if str(entry.get("id")) == short_id:
            return entry
    return None


def attachment_lines(attachments: list[dict[str, Any]]) -> list[str]:
    if not attachments:
        return ["- (aucune)"]
    lines = []
    for item in attachments:
        name = item.get("name") or "piece-jointe"
        size = item.get("size") or 0
        fichier = item.get("fichier") or ""
        line = f"- {name} — {size} octets"
        if fichier:
            line += f" — fichier: {fichier}"
        lines.append(line)
    return lines


def staged_markdown(row: sqlite3.Row, layer: str, attachments: list[dict[str, Any]]) -> str:
    sender = row["sender_name"] or ""
    if row["sender_address"]:
        sender = f"{sender} <{row['sender_address']}>".strip()
    front = [
        "---",
        f"produced_by: {TOOL} {VERSION}",
        f"layer: {layer}",
        f"id: {yaml_quote(row['id'])}",
        f"date: {yaml_quote(row['sent_utc'])}",
        f"from: {yaml_quote(sender)}",
        f"to: {yaml_quote(row['recipients'])}",
        f"subject: {yaml_quote(row['subject'])}",
        f"folder: {yaml_quote(row['folder'])}",
        f"pst: {yaml_quote(row['pst_name'])}",
        f"message_id: {yaml_quote(row['message_id'])}",
        "---",
        "",
        f"# {row['subject'] or '(sans sujet)'}",
        "",
        "## Pieces jointes",
        "",
        *attachment_lines(attachments),
        "",
        row["body"] or "",
        "",
    ]
    return "\n".join(front)


def notes_line(row: sqlite3.Row, layer: str, rel: str) -> str:
    day = (row["sent_utc"] or "")[:10] or "?"
    sender = row["sender_name"] or row["sender_address"] or "?"
    subject = row["subject"] or "(sans sujet)"
    label = "mémoire" if layer == "memoire" else "pièce"
    return f"{day} — {sender} — {subject} — {label} — {rel}#mail"


def stage_message(conn: sqlite3.Connection, root: Path, short_id: str, layer: str) -> str:
    chosen = (layer or "").strip().lower()
    if chosen not in {"memoire", "piece"}:
        raise MailError(2, "layer obligatoire : memoire ou piece.")
    paths = allowed_pst_paths()
    row = fetch_message(conn, short_id, paths)
    data = load_case_index(root)
    messages = list(data.get("messages") or [])
    current = next((item for item in messages if str(item.get("id")) == row["id"]), None)
    if current:
        rel = str(current.get("path") or "")
        return (
            f"{LAYER_NOTE}\n\n"
            f"Deja ancre : {rel}\n"
            "Lis ce fichier. Ne rappelle pas mail_get ni mail_stage.\n"
            f"A coller dans NOTES.md : {notes_line(row, str(current.get('layer') or chosen), rel)}"
        )
    if len(messages) >= MAX_STAGED:
        raise MailError(5, f"plafond {MAX_STAGED} messages stages dans cette affaire.")
    lag = index_lag_note(conn, row["pst"])
    try:
        attachments = json.loads(row["attachments_json"] or "[]")
    except json.JSONDecodeError:
        attachments = []
    day = (row["sent_utc"] or "sans-date")[:10]
    dest_dir = mail_dir(root)
    dest_dir.mkdir(parents=True, exist_ok=True)
    dest = dest_dir / f"{day}_{slugify(row['subject'] or '')}.md"
    if dest.exists():
        dest = dest_dir / f"{day}_{slugify(row['subject'] or '')}_{row['id']}.md"
    dest.write_text(staged_markdown(row, chosen, attachments), encoding="utf-8")
    rel = dest.relative_to(root).as_posix()
    messages.append(
        {
            "id": row["id"],
            "layer": chosen,
            "date": row["sent_utc"],
            "sender": row["sender_name"],
            "subject": row["subject"],
            "pst": row["pst_name"],
            "path": rel,
            "attachments": attachments,
            "staged_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        }
    )
    data["messages"] = messages
    write_case_index(root, data)
    notice = f"\n\n{lag}" if lag else ""
    return (
        f"{LAYER_NOTE}\n\n"
        f"Ancre : {rel}\n"
        "Lis ce fichier. Ne rappelle pas mail_get ni mail_stage.\n"
        f"A coller dans NOTES.md : {notes_line(row, chosen, rel)}"
        f"{notice}"
    )


def find_attachment(attachments: list[dict[str, Any]], name: str) -> dict[str, Any]:
    target = name.strip()
    if not target:
        raise MailError(2, "name vide")
    exact = [item for item in attachments if item.get("name") == target]
    if len(exact) == 1:
        return exact[0]
    folded = [item for item in attachments if str(item.get("name") or "").casefold() == target.casefold()]
    if len(folded) == 1:
        return folded[0]
    listed = ", ".join(str(item.get("name") or "") for item in attachments) or "(aucune)"
    raise MailError(5, f"piece jointe introuvable ou ambigue : {target}. Presentes : {listed}")


def export_attachment(
    conn: sqlite3.Connection,
    root: Path,
    short_id: str,
    name: str,
    read_bytes: Callable[[sqlite3.Row, dict[str, Any]], bytes] | None = None,
) -> str:
    paths = allowed_pst_paths()
    entry = staged_entry(root, short_id.strip())
    if entry is None:
        raise MailError(5, "message non stage. mail_stage d'abord, puis export.")
    row = fetch_message(conn, short_id, paths)
    attachments = list(entry.get("attachments") or [])
    if not attachments:
        try:
            attachments = json.loads(row["attachments_json"] or "[]")
        except json.JSONDecodeError:
            attachments = []
    chosen = find_attachment(attachments, name)
    if chosen.get("fichier"):
        return (
            f"Deja exportee : {chosen['fichier']}\n"
            f"Liee au mail {entry.get('path')}"
        )
    require_fresh_pst(conn, row["pst"])
    reader = read_bytes or read_attachment_bytes
    payload = reader(row, chosen)
    day = (row["sent_utc"] or "sans-date")[:10]
    filename = f"{day}_{safe_filename(str(chosen.get('name') or name))}"
    dest_dir = root / "sources"
    dest_dir.mkdir(parents=True, exist_ok=True)
    dest = dest_dir / filename
    if dest.exists():
        dest = dest_dir / f"{day}_{row['id']}_{safe_filename(str(chosen.get('name') or name))}"
    dest.write_bytes(payload)
    rel_file = dest.relative_to(root).as_posix()
    for item in attachments:
        if int(item.get("index", -1)) == int(chosen.get("index", -2)) and item.get("name") == chosen.get("name"):
            item["fichier"] = rel_file
    rel_mail = str(entry.get("path") or "")
    mail_path = root / rel_mail
    if mail_path.is_file():
        text = mail_path.read_text(encoding="utf-8")
        needle = f"- {chosen.get('name')} — {chosen.get('size') or 0} octets"
        replacement = needle + f" — fichier: {rel_file}"
        if needle in text and f"fichier: {rel_file}" not in text:
            text = text.replace(needle, replacement, 1)
            mail_path.write_text(text, encoding="utf-8")
    data = load_case_index(root)
    for item in data.get("messages") or []:
        if str(item.get("id")) == row["id"]:
            item["attachments"] = attachments
    write_case_index(root, data)
    return (
        f"Exportee : {rel_file}\n"
        f"Liee au mail {rel_mail}\n"
        "Ensuite doc_extract sur ce fichier s'il doit devenir une piece lue."
    )


def confined_file(root: Path, rel: str, prefix: str, *, suffix: str = "") -> Path:
    """Chemin relatif sous prefix. Refuse absolu, .., _index.json, ou une sortie."""
    text = (rel or "").strip().replace("\\", "/")
    if not text or text.startswith("/") or re.match(r"^[A-Za-z]:", text):
        raise MailError(5, f"chemin hors affaire : {rel}")
    path = Path(text)
    if path.is_absolute() or ".." in path.parts:
        raise MailError(5, f"chemin hors affaire : {text}")
    prefix_norm = prefix.strip("/")
    if not text.startswith(prefix_norm + "/"):
        raise MailError(5, f"chemin hors affaire : {text}")
    if path.name == "_index.json":
        raise MailError(5, f"chemin hors affaire : {text}")
    if suffix and not text.endswith(suffix):
        raise MailError(5, f"chemin hors affaire : {text}")
    resolved_root = root.resolve()
    target = (resolved_root / path).resolve()
    base = (resolved_root / prefix_norm).resolve()
    try:
        target.relative_to(base)
        target.relative_to(resolved_root)
    except ValueError as exc:
        raise MailError(5, f"chemin hors affaire : {text}") from exc
    if target.is_dir():
        raise MailError(5, f"chemin hors affaire : {text}")
    return target


def citation_files(root: Path, needles: list[str]) -> list[str]:
    wanted = [item for item in needles if item]
    if not wanted:
        return []
    candidates: list[Path] = []
    notes = root / "NOTES.md"
    if notes.is_file():
        candidates.append(notes)
    for folder in ("output", "analysis"):
        base = root / folder
        if base.is_dir():
            candidates.extend(sorted(base.rglob("*.md")))
    hits: list[str] = []
    resolved_root = root.resolve()
    for path in candidates:
        try:
            path.resolve().relative_to(resolved_root)
        except ValueError:
            continue
        try:
            text = path.read_text(encoding="utf-8")
        except OSError:
            continue
        if any(needle in text for needle in wanted):
            hits.append(path.resolve().relative_to(resolved_root).as_posix())
    return hits


def mirror_targets(root: Path, fichier: str) -> list[tuple[str, Path]]:
    under = fichier[len("sources/") :]
    targets = [
        (f"extracts/{under}.md", confined_file(root, f"extracts/{under}.md", "extracts")),
        (
            f"extracts/{under}.meta.json",
            confined_file(root, f"extracts/{under}.meta.json", "extracts"),
        ),
    ]
    stem = Path(under).name
    parent = (root / "extracts" / Path(under)).parent
    if parent.is_dir():
        for child in sorted(parent.iterdir()):
            if (
                child.is_file()
                and child.name.startswith(stem + ".p")
                and child.name.endswith(".png")
            ):
                rel = "extracts/" + child.relative_to(root / "extracts").as_posix()
                targets.append((rel, confined_file(root, rel, "extracts", suffix=".png")))
    return targets


def excerpt_images(root: Path, sources_rels: set[str]) -> list[str]:
    if not sources_rels:
        return []
    sources = root / "sources"
    if not sources.is_dir():
        return []
    found: list[str] = []
    resolved_root = root.resolve()
    for sidecar in sorted(sources.rglob("*.meta.json")):
        try:
            sidecar.resolve().relative_to(resolved_root)
            meta = json.loads(sidecar.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError, ValueError):
            continue
        if not isinstance(meta, dict):
            continue
        parent = str(meta.get("parent") or "").strip().replace("\\", "/")
        if parent not in sources_rels:
            continue
        image = sidecar.name[: -len(".meta.json")]
        found.append((sidecar.parent / image).resolve().relative_to(resolved_root).as_posix())
    return found


def other_fichier_owners(
    messages: list[dict[str, Any]], short_id: str, fichier: str
) -> list[str]:
    owners: list[str] = []
    for other in messages:
        oid = str(other.get("id") or "")
        if oid == short_id or not oid:
            continue
        attachments = other.get("attachments") or []
        if not isinstance(attachments, list):
            continue
        for item in attachments:
            if not isinstance(item, dict):
                continue
            other_file = str(item.get("fichier") or "").strip().replace("\\", "/")
            if other_file == fichier and oid not in owners:
                owners.append(oid)
    return owners


def format_unstage(
    rel_mail: str,
    removed: list[str],
    missing: list[str],
    kept: list[tuple[str, list[str]]],
    crops: list[str],
    cites: list[str],
) -> str:
    lines: list[str] = []
    if rel_mail in removed:
        lines.append(f"Desancre : {rel_mail}")
    else:
        lines.append(f"Deja absent : {rel_mail}")
        lines.append("Journal retire.")
    for rel in removed:
        if rel != rel_mail:
            lines.append(f"Efface : {rel}")
    for rel in missing:
        if rel != rel_mail:
            lines.append(f"Deja absent : {rel}")
    for fichier, owners in kept:
        lines.append(f"Laisse : {fichier} — aussi lie au mail {', '.join(owners)}")
    if crops:
        lines.append("Images extraites encore presentes : " + ", ".join(crops))
    if cites:
        lines.append("Citations restantes : " + ", ".join(cites))
        lines.append("Retire ces lignes. Ce tool ne les reecrit pas.")
    else:
        lines.append("Aucune citation dans NOTES.md, output/, analysis/.")
    return "\n".join(lines)


def unstage_message(root: Path, short_id: str) -> str:
    """Retire l'ancrage local. N'ouvre pas le PST."""
    wanted = (short_id or "").strip()
    if not wanted:
        raise MailError(2, "id vide")
    data = load_case_index(root)
    messages = [item for item in (data.get("messages") or []) if isinstance(item, dict)]
    current = next((item for item in messages if str(item.get("id")) == wanted), None)
    if current is None:
        raise MailError(5, "message non ancre.")

    rel_mail = str(current.get("path") or "").strip()
    mail_path = confined_file(root, rel_mail, "extracts/mail", suffix=".md")

    kept: list[tuple[str, list[str]]] = []
    drop_sources: list[tuple[str, Path]] = []
    drop_mirrors: list[tuple[str, Path]] = []
    attachments = current.get("attachments") or []
    if isinstance(attachments, list):
        for item in attachments:
            if not isinstance(item, dict):
                continue
            fichier = str(item.get("fichier") or "").strip().replace("\\", "/")
            if not fichier:
                continue
            owners = other_fichier_owners(messages, wanted, fichier)
            if owners:
                kept.append((fichier, owners))
                continue
            drop_sources.append((fichier, confined_file(root, fichier, "sources")))
            drop_mirrors.extend(mirror_targets(root, fichier))

    needles = [rel_mail]
    for fichier, _path in drop_sources:
        needles.append(fichier)
        needles.append("extracts/" + fichier[len("sources/") :] + ".md")
    cites = citation_files(root, needles)
    crops = excerpt_images(root, {fichier for fichier, _path in drop_sources})

    removed: list[str] = []
    missing: list[str] = []

    def take(rel: str, path: Path, *, report_missing: bool) -> None:
        if path.is_file():
            path.unlink()
            removed.append(rel)
        elif report_missing:
            missing.append(rel)

    take(rel_mail, mail_path, report_missing=True)
    for rel, path in drop_sources:
        take(rel, path, report_missing=True)
    for rel, path in drop_mirrors:
        take(rel, path, report_missing=False)

    data["messages"] = [item for item in messages if str(item.get("id")) != wanted]
    write_case_index(root, data)
    return format_unstage(rel_mail, removed, missing, kept, crops, cites)


def read_attachment_bytes(row: sqlite3.Row, attachment: dict[str, Any]) -> bytes:
    pst = assert_allowed(row["pst"])
    return PffStore().read_attachment(
        pst,
        str(row["folder"] or ""),
        int(row["msg_index"]),
        int(row["identifier"]),
        int(attachment.get("index") or 0),
    )


class PffStore:
    """Lecture fichier via libpff. Pas d'ecriture, pas de reseau."""

    def open_file(self, path: Path) -> Any:
        try:
            import pypff
        except ImportError as exc:
            raise MailError(
                4,
                "libpff-python absent. pip install -r requirements.txt",
            ) from exc
        handle = pypff.file()
        try:
            handle.open(str(path))
        except Exception as exc:
            raise MailError(
                5,
                f"PST illisible ou verrouille : {path.name}. "
                "Ferme Outlook s'il tient le fichier. Pas de copie.",
            ) from exc
        return handle

    def count_messages(self, path: Path) -> int:
        handle = self.open_file(path)
        try:
            return self._count_folder(handle.get_root_folder())
        finally:
            handle.close()

    def _count_folder(self, folder: Any) -> int:
        try:
            total = int(folder.number_of_sub_messages)
        except Exception:
            total = 0
        try:
            folders = int(folder.number_of_sub_folders)
        except Exception:
            folders = 0
        for index in range(folders):
            try:
                child = folder.get_sub_folder(index)
            except Exception:
                continue
            total += self._count_folder(child)
        return total

    def iter_records(self, path: Path) -> Iterator[dict[str, Any]]:
        handle = self.open_file(path)
        try:
            root = handle.get_root_folder()
            yield from self._walk(root, path, [])
        finally:
            handle.close()

    def _walk(self, folder: Any, path: Path, parts: list[str]) -> Iterator[dict[str, Any]]:
        name = decode_text(getattr(folder, "name", None)).strip()
        here = parts + ([name] if name else [])
        label = " / ".join(here)
        try:
            count = int(folder.number_of_sub_messages)
        except Exception:
            count = 0
        for index in range(count):
            try:
                msg = folder.get_sub_message(index)
                yield record_from_message(msg, path, label, index)
            except MailError:
                raise
            except Exception:
                yield {"_skip": True}
        try:
            folders = int(folder.number_of_sub_folders)
        except Exception:
            folders = 0
        for index in range(folders):
            try:
                child = folder.get_sub_folder(index)
            except Exception:
                continue
            yield from self._walk(child, path, here)

    def _locate(self, handle: Any, folder_label: str, msg_index: int, identifier: int) -> Any:
        root = handle.get_root_folder()
        found = self._find(root, [], folder_label, msg_index, identifier)
        if found is None:
            raise MailError(5, "message introuvable dans le PST. Relance mail.py index.")
        return found

    def _find(
        self,
        folder: Any,
        parts: list[str],
        folder_label: str,
        msg_index: int,
        identifier: int,
    ) -> Any:
        name = decode_text(getattr(folder, "name", None)).strip()
        here = parts + ([name] if name else [])
        label = " / ".join(here)
        if label == folder_label:
            try:
                count = int(folder.number_of_sub_messages)
            except Exception:
                count = 0
            if 0 <= msg_index < count:
                msg = folder.get_sub_message(msg_index)
                if int(msg.identifier) == identifier:
                    return msg
            for index in range(count):
                msg = folder.get_sub_message(index)
                if int(msg.identifier) == identifier:
                    return msg
        try:
            folders = int(folder.number_of_sub_folders)
        except Exception:
            folders = 0
        for index in range(folders):
            found = self._find(
                folder.get_sub_folder(index), here, folder_label, msg_index, identifier
            )
            if found is not None:
                return found
        return None

    def read_attachment(
        self,
        path: Path,
        folder: str,
        msg_index: int,
        identifier: int,
        att_index: int,
    ) -> bytes:
        handle = self.open_file(path)
        try:
            msg = self._locate(handle, folder, msg_index, identifier)
            att = msg.get_attachment(att_index)
            size = int(att.size or 0)
            if size <= 0:
                raise MailError(5, "piece jointe de taille nulle, non exportee.")
            if size > 80 * 1024 * 1024:
                raise MailError(5, "piece jointe trop volumineuse (plafond 80 Mo).")
            try:
                att.seek_offset(0)
            except Exception:
                pass
            chunks: list[bytes] = []
            remaining = size
            while remaining > 0:
                chunk = att.read_buffer(min(1024 * 1024, remaining))
                if not chunk:
                    break
                chunks.append(chunk)
                remaining -= len(chunk)
            payload = b"".join(chunks)
            if len(payload) != size:
                raise MailError(5, "lecture incomplete de la piece jointe. Pas de fichier partiel.")
            return payload
        finally:
            handle.close()


def index_note(message: str) -> None:
    print(message, file=sys.stderr, flush=True)


def format_size(size: int) -> str:
    if size < 1024:
        return f"{size} o"
    if size < 1024 * 1024:
        return f"{size / 1024:.1f} Ko"
    if size < 1024 * 1024 * 1024:
        return f"{size / (1024 * 1024):.1f} Mo"
    return f"{size / (1024 * 1024 * 1024):.1f} Go"


def format_elapsed(seconds: float) -> str:
    whole = max(0, int(seconds))
    if whole < 60:
        return f"{whole} s"
    minutes, secs = divmod(whole, 60)
    return f"{minutes} min {secs} s"


def index_paths(
    paths: list[Path],
    conn: sqlite3.Connection,
    store: PffStore | None = None,
    force: bool = False,
) -> str:
    reader = store or PffStore()
    lines = [f"{TOOL} {VERSION}"]
    total = len(paths)
    index_note(f"index : {total} fichier(s)")
    for ordinal, path in enumerate(paths, start=1):
        if not path.is_file():
            raise MailError(5, f"PST ABSENT : {path}")
        if not force and pst_status(conn, path) == "fresh":
            count = conn.execute(
                "SELECT COUNT(*) AS n FROM messages WHERE pst = ?",
                (str(path),),
            ).fetchone()["n"]
            line = f"{path.name} : inchange, {count} messages"
            lines.append(line)
            index_note(f"index {ordinal}/{total} {line}")
            continue
        size = path.stat().st_size
        index_note(f"index {ordinal}/{total} {path.name} : lecture, {format_size(size)}")
        probe = reader.open_file(path)
        probe.close()
        delete_pst_rows(conn, str(path))
        conn.commit()
        count = 0
        skipped = 0
        batch = 0
        started = time.monotonic()
        last_note = started
        for rec in reader.iter_records(path):
            if rec.get("_skip"):
                skipped += 1
                continue
            insert_record(conn, rec)
            count += 1
            batch += 1
            now = time.monotonic()
            due = (
                count == 1
                or batch >= INDEX_PROGRESS_EVERY
                or now - last_note >= INDEX_PROGRESS_SECONDS
            )
            if batch >= INDEX_PROGRESS_EVERY:
                conn.commit()
                batch = 0
            if due:
                index_note(
                    f"index {path.name} : {count} messages, "
                    f"{skipped} ignores, {format_elapsed(now - started)}"
                )
                last_note = now
        mark_indexed(conn, path, count)
        conn.commit()
        line = (
            f"{path.name} : {count} messages, {skipped} ignores, "
            f"{format_elapsed(time.monotonic() - started)}"
        )
        lines.append(line)
        index_note(f"index {ordinal}/{total} {line}")
    done = f"index termine : {index_db_path()}"
    lines.append(done)
    index_note(done)
    return "\n".join(lines)


def cmd_diagnose(conn: sqlite3.Connection | None = None) -> str:
    paths = allowed_pst_paths()
    own = conn is None
    db = conn or connect()
    try:
        lines = [
            f"{TOOL} {VERSION}",
            f"index : {index_db_path()}",
            f"allowlist : {len(paths)}",
        ]
        try:
            recent = select_pst_paths(paths, "recent")
            lines.append("portee recente : " + ", ".join(path.name for path in recent))
        except MailError as exc:
            lines.append(exc.message)
        try:
            import pypff  # noqa: F401

            lines.append("libpff : ok")
        except ImportError:
            lines.append("libpff : ABSENT")
        settle_open_touches(db, paths)
        report = freshness_report(db, paths)
        if report:
            lines.append(report)
        else:
            lines.append("index a jour")
        return "\n".join(lines)
    finally:
        if own:
            db.close()


def cmd_search(
    query: str,
    sender: str,
    after: str,
    before: str,
    limit: str,
    scope: str = "recent",
    year: str = "",
    now: datetime | None = None,
    root: Path | None = None,
) -> str:
    selected = select_pst_paths(allowed_pst_paths(), scope, year, now)
    note = scope_note(selected, scope, year)
    conn = connect()
    try:
        settle_open_touches(conn, selected)
        searchable, gaps = partition_paths(conn, selected)
        if not searchable:
            raise MailError(5, note + "\n" + gap_message(gaps, partial=False))
        rows = search_rows(
            conn, query, sender, after, before, parse_limit(limit), searchable
        )
        text = format_search(rows, note, root)
        notice = gap_message(gaps, partial=True)
        if notice:
            text += "\n\n" + notice
        return text
    finally:
        conn.close()


def cmd_get(short_id: str, max_chars: str, root: Path) -> str:
    paths = allowed_pst_paths()
    conn = connect()
    try:
        settle_open_touches(conn, paths)
        row = fetch_message(conn, short_id, paths)
        lag = index_lag_note(conn, row["pst"])
        entry = staged_entry(root, row["id"])
        staged = str(entry.get("path")) if entry else ""
        try:
            cap = int(max_chars)
        except ValueError:
            cap = GET_CHARS
        text = format_get(row, cap, staged)
        if lag:
            text += "\n\n" + lag
        return text
    finally:
        conn.close()


def cmd_stage(short_id: str, layer: str, root: Path) -> str:
    conn = connect()
    try:
        settle_open_touches(conn, allowed_pst_paths())
        return stage_message(conn, root, short_id, layer)
    finally:
        conn.close()


def cmd_unstage(short_id: str, root: Path) -> str:
    return unstage_message(root, short_id)


def cmd_export(short_id: str, name: str, root: Path) -> str:
    conn = connect()
    try:
        settle_open_touches(conn, allowed_pst_paths())
        return export_attachment(conn, root, short_id, name)
    finally:
        conn.close()


def build_parser() -> argparse.ArgumentParser:
    ap = argparse.ArgumentParser(prog="mail.py", description=__doc__)
    ap.add_argument("--version", action="version", version=f"{TOOL} {VERSION}")
    sub = ap.add_subparsers(dest="command", required=True)
    sub.add_parser("diagnose", help="allowlist, libpff, fraicheur de l'index")
    p_index = sub.add_parser("index", help="relit les PST modifies de MAIL_PST, sans reseau")
    p_index.add_argument("--force", action="store_true", help="relit aussi les PST deja a jour")
    p_search = sub.add_parser("search", help="hits sans corps complet")
    p_search.add_argument("--query", default="")
    p_search.add_argument("--sender", default="")
    p_search.add_argument("--after", default="")
    p_search.add_argument("--before", default="")
    p_search.add_argument("--limit", default=str(DEFAULT_HITS))
    p_search.add_argument("--scope", default="recent", help="recent ou all")
    p_search.add_argument("--year", default="", help="Archive_YYYY, et Courrier-recent si annee en cours")
    p_search.add_argument("--root", default=".", help="affaire : apercu extracts/mail/_preview/")
    p_get = sub.add_parser("get", help="corps tronque, sans ecrire")
    p_get.add_argument("--id", required=True)
    p_get.add_argument("--max-chars", default=str(GET_CHARS))
    p_get.add_argument("--root", default=".")
    p_stage = sub.add_parser("stage", help="ecrit extracts/mail/")
    p_stage.add_argument("--id", required=True)
    p_stage.add_argument("--layer", required=True)
    p_stage.add_argument("--root", default=".")
    p_unstage = sub.add_parser("unstage", help="retire extracts/mail/ et les PJ exportees")
    p_unstage.add_argument("--id", required=True)
    p_unstage.add_argument("--root", default=".")
    p_export = sub.add_parser("export", help="copie une PJ deja stagee vers sources/")
    p_export.add_argument("--id", required=True)
    p_export.add_argument("--name", required=True)
    p_export.add_argument("--root", default=".")
    return ap


def main(argv: list[str] | None = None) -> int:
    ap = build_parser()
    args = ap.parse_args(argv)
    try:
        if args.command == "diagnose":
            print(cmd_diagnose())
            return 0
        if args.command == "index":
            paths = allowed_pst_paths()
            conn = connect()
            try:
                print(index_paths(paths, conn, force=bool(getattr(args, "force", False))))
            finally:
                conn.close()
            return 0
        if args.command == "search":
            print(
                cmd_search(
                    args.query,
                    args.sender,
                    args.after,
                    args.before,
                    args.limit,
                    args.scope,
                    args.year,
                    root=Path(args.root).expanduser().resolve(),
                )
            )
            return 0
        if args.command == "get":
            root = Path(args.root).expanduser().resolve()
            print(cmd_get(args.id, args.max_chars, root))
            return 0
        if args.command == "stage":
            root = Path(args.root).expanduser().resolve()
            print(cmd_stage(args.id, args.layer, root))
            return 0
        if args.command == "unstage":
            root = Path(args.root).expanduser().resolve()
            print(cmd_unstage(args.id, root))
            return 0
        if args.command == "export":
            root = Path(args.root).expanduser().resolve()
            print(cmd_export(args.id, args.name, root))
            return 0
        ap.error("commande inconnue")
        return 2
    except MailError as exc:
        print(exc.message, file=sys.stderr)
        return exc.code
    except ModuleNotFoundError as exc:
        print(f"dependance absente : {exc}. pip install -r requirements.txt", file=sys.stderr)
        return 4
    except Exception as exc:
        print(f"echec mail : {exc}", file=sys.stderr)
        return 5


if __name__ == "__main__":
    sys.exit(main())
