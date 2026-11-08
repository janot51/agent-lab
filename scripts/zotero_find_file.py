#!/usr/bin/env python3
"""Demande à Zotero de télécharger le PDF d'une fiche.

Le client HTTP du serveur MCP est bloqué par les éditeurs (403). Zotero,
lui, cherche le fichier à partir du DOI (Find Available PDF). Ce module
enregistre l'outil ``zotero_find_file`` et pose le plugin qui expose
``POST http://127.0.0.1:23119/agent-lab/find-file``.
"""

from __future__ import annotations

import configparser
import json
import os
import shutil
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any, Callable

ADDON_ID = "agent-lab-find-file@agent-lab"
FIND_FILE_URL = "http://127.0.0.1:23119/agent-lab/find-file"
FIND_FILE_TIMEOUT = 150
_KEY_CHARS = set("ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789")
_TOOL_DESCRIPTION = (
    "Ask the running Zotero app to download the PDF of an EXISTING item "
    "that already has a DOI (Find Available PDF). item_key: the parent "
    "item key, 8 characters. Zotero resolves the DOI itself and attaches "
    "the file. Do not pass a publisher PDF URL to zotero_attach_file: "
    "that HTTP client is blocked (403) by arXiv, Cambridge, MDPI and "
    "similar hosts. One call per item. If this tool says the module is "
    "not loaded, the user must quit and reopen Zotero once."
)
# Zotero ne reparcourt pas extensions/ à chaque démarrage
# (extensions.startupScanScopes vaut 0). Sans le bit profil (1),
# le proxy est ignoré et l'endpoint répond 404.
_USER_PREFS = (
    'user_pref("extensions.autoDisableScopes", 0);\n',
    'user_pref("extensions.startupScanScopes", 1);\n',
)


def plugin_dir() -> Path:
    return Path(__file__).resolve().parent.parent / "plugins" / "zotero-find-file"


def normalize_key(value: str) -> str | None:
    text = (value or "").strip().upper()
    if len(text) == 8 and all(ch in _KEY_CHARS for ch in text):
        return text
    return None


def profile_dir_from_ini(ini: Path) -> Path | None:
    """Profil par défaut déclaré dans ``profiles.ini``."""
    if not ini.is_file():
        return None
    parser = configparser.ConfigParser()
    try:
        parser.read(ini, encoding="utf-8")
    except configparser.Error:
        return None
    chosen = None
    for section in parser.sections():
        if not section.lower().startswith("profile"):
            continue
        if parser.get(section, "Default", fallback="0") == "1":
            chosen = section
            break
        if chosen is None:
            chosen = section
    if chosen is None:
        return None
    raw = parser.get(chosen, "Path", fallback="").strip()
    if not raw:
        return None
    path = Path(raw)
    if parser.get(chosen, "IsRelative", fallback="1") == "1":
        path = ini.parent / raw
    return path


def zotero_profile_dir() -> Path | None:
    appdata = os.environ.get("APPDATA", "").strip()
    if not appdata:
        return None
    return profile_dir_from_ini(Path(appdata) / "Zotero" / "Zotero" / "profiles.ini")


def install_plugin(profile: Path, plugin: Path | None = None) -> Path:
    """Copie le plugin dans le profil. Un chemin avec des espaces n'est pas suivi."""
    source = plugin or plugin_dir()
    extensions = profile / "extensions"
    extensions.mkdir(parents=True, exist_ok=True)
    dest = extensions / ADDON_ID
    if dest.is_file():
        dest.unlink()
    dest.mkdir(parents=True, exist_ok=True)
    for name in ("manifest.json", "bootstrap.js"):
        src = source / name
        if src.is_file():
            shutil.copy2(src, dest / name)
    user_js = profile / "user.js"
    existing = user_js.read_text(encoding="utf-8") if user_js.is_file() else ""
    extra = "".join(line for line in _USER_PREFS if line.split('"')[1] not in existing)
    if extra:
        user_js.write_text(existing + extra, encoding="utf-8")
    return dest


def clear_addon_cache(profile: Path) -> None:
    """À appeler Zotero fermé : force un parcours complet au prochain démarrage."""
    for name in ("addonStartup.json.lz4", "extensions.json"):
        path = profile / name
        if path.is_file():
            path.unlink()


def ensure_plugin(profile: Path | None = None) -> Path | None:
    """Pose le plugin si le profil Zotero est là. Ne lève pas."""
    source = plugin_dir()
    if not (source / "manifest.json").is_file():
        return None
    target = profile if profile is not None else zotero_profile_dir()
    if target is None:
        return None
    try:
        return install_plugin(target, source)
    except OSError:
        return None


def interpret(status: int, payload: dict[str, Any] | None, *, key: str) -> str:
    """Phrase renvoyée à l'agent. ``status`` 0 : Zotero injoignable."""
    data = payload or {}
    if status == 0:
        return "Zotero n'est pas lancé (ou le port 23119 est fermé)."
    if status == 404 and not data.get("error"):
        return (
            "Le module de téléchargement n'est pas chargé dans Zotero. "
            "Fermer puis rouvrir Zotero."
        )
    if status == 404:
        return f"Error: {data.get('error')}."
    if status == 400:
        return f"Error: {data.get('error') or 'requête refusée'}."
    if status != 200:
        return f"Error: Zotero HTTP {status}."
    title = data.get("title") or "PDF"
    attachment = data.get("attachmentKey") or ""
    suffix = f" (clé `{attachment}`)" if attachment else ""
    if data.get("already"):
        return f"PDF déjà présent sur `{key}` : {title}{suffix}."
    if data.get("found"):
        return f"Zotero a attaché le PDF à `{key}` : {title}{suffix}."
    doi = data.get("doi") or ""
    doi_bit = f" (DOI {doi})" if doi else ""
    return f"Zotero n'a pas trouvé de PDF pour `{key}`{doi_bit}."


def request_find_file(
    item_key: str,
    *,
    opener: Callable[..., Any] | None = None,
    timeout: float = FIND_FILE_TIMEOUT,
) -> str:
    key = normalize_key(item_key)
    if key is None:
        return "Error: item_key must be an 8-character Zotero key."
    open_url = opener or _open
    body = json.dumps({"key": key}).encode("utf-8")
    request = urllib.request.Request(
        FIND_FILE_URL,
        data=body,
        headers={"Content-Type": "application/json", "Accept": "application/json"},
        method="POST",
    )
    try:
        with open_url(request, timeout=timeout) as response:
            status = getattr(response, "status", 200)
            raw = response.read().decode("utf-8", errors="replace")
    except TimeoutError:
        return (
            "Zotero n'a pas répondu à temps. Le téléchargement peut continuer "
            "dans Zotero : relire les enfants de la fiche, sans relancer "
            "un téléchargement par URL d'éditeur."
        )
    except urllib.error.HTTPError as exc:
        raw = exc.read().decode("utf-8", errors="replace") if exc.fp else ""
        return interpret(exc.code, _payload(raw), key=key)
    except urllib.error.URLError:
        return interpret(0, None, key=key)
    return interpret(status, _payload(raw), key=key)


def ping_find_file(timeout: float = 3) -> tuple[bool, str]:
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    request = urllib.request.Request(
        FIND_FILE_URL,
        data=b'{"ping": true}',
        headers={"Content-Type": "application/json", "Accept": "application/json"},
        method="POST",
    )
    try:
        with opener.open(request, timeout=timeout) as response:
            raw = response.read().decode("utf-8", errors="replace")
            status = getattr(response, "status", 200)
    except urllib.error.HTTPError as exc:
        if exc.code == 404:
            return False, "module Find PDF non chargé"
        return False, f"HTTP {exc.code}"
    except urllib.error.URLError:
        return False, "Zotero n'est pas lancé"
    except Exception as exc:
        return False, str(exc)[:200]
    if status != 200:
        return False, f"HTTP {status}"
    payload = _payload(raw)
    if payload.get("ready") is True:
        return True, "module Find PDF chargé"
    return False, "module Find PDF absent"


def _payload(raw: str) -> dict[str, Any]:
    try:
        data = json.loads(raw) if raw else {}
    except json.JSONDecodeError:
        return {}
    return data if isinstance(data, dict) else {}


def _open(request: urllib.request.Request, timeout: float) -> Any:
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    return opener.open(request, timeout=timeout)


def _registered(mcp: Any) -> Any:
    for tool in mcp._local_provider._components.values():
        if getattr(tool, "name", None) == "zotero_find_file":
            return tool
    return None


def install() -> None:
    """Enregistre l'outil. À appeler avant ``serve``, après les tools du paquet."""
    from zotero_mcp._app import mcp
    from zotero_mcp._context import Context

    # L'annotation est évaluée dans ce module, pas dans zotero_mcp.
    globals()["Context"] = Context
    if _registered(mcp) is not None:
        return

    def find_file(item_key: str, *, ctx: Context) -> str:
        if ctx is not None and hasattr(ctx, "info"):
            ctx.info(f"Zotero cherche le PDF de {item_key}")
        return request_find_file(item_key)

    find_file._lab_find_file = True  # type: ignore[attr-defined]
    mcp.tool(name="zotero_find_file", description=_TOOL_DESCRIPTION)(find_file)
