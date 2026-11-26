#!/usr/bin/env python3
"""
agent-lab :: detect_kilo.py  v2.1.0

Ni un modele ni une reponse de chat ne peuvent deviner la forme exacte de TA
configuration Kilo Code. Ce script ne devine pas : il lit ta machine, construit
la configuration, la VALIDE contre le schema officiel fige dans le depot, et ne
l'ecrit qu'ensuite.

Ce qu'il fait, dans l'ordre
---------------------------
  1. inspecte les emplacements connus et affiche ce qu'il y trouve ;
  2. conclut sur le dialecte (v7 a base de `permission`, ou extension heritee a
     base de `customModes`), avec ses indices ;
  3. construit le bloc `agent` a partir des fichiers agents/*.md du depot :
     le frontmatter YAML devient la config, le corps devient le `prompt` ;
  4. substitue AGENT_LAB_HOME, l'interpreteur, l'URL du gateway et les Model IDs ;
  5. valide le PATCH (ce que nous ecrivons) contre config/kilo.schema.json ;
  6. avec --apply, sauvegarde puis fusionne. Les cles Kilo plus recentes que
     le schema fige (indexing, flags experimental, etc.) sont conservees :
     elles ne bloquent pas l'ecriture. Une commande perso sans `template`
     (raccourci /vision avec seulement `model`) recoit un stub `$ARGUMENTS`.
     LAB_ALBERT_URL / LAB_GATEWAY_URL remplacent un placeholder ou le seed
     Albert de Kilo ; une URL deja choisie dans kilo.jsonc n'est pas ecrasee.

Usage
-----
  python config/detect_kilo.py                     # diagnostic seul
  python config/detect_kilo.py --build --out /tmp/x # construire sans rien toucher
  python config/detect_kilo.py --apply             # fusionner pour de vrai
  python config/detect_kilo.py --apply --dialect v7 --force

Codes de sortie
---------------
  0 succes | 1 dialecte indecis ou config invalide | 2 usage | 3 rien trouve
"""
from __future__ import annotations

import argparse
import datetime as _dt
import json
import os
import platform
import re
import shutil
import sys
from pathlib import Path
from typing import Any

HOME = Path(__file__).resolve().parent.parent
VERSION = "2.1.0"
MCP_SERVER = "lab"
MCP_SERVER_LEGACY = "agent-lab-doc"
SCHEMA = HOME / "config" / "kilo.schema.json"
BASE = HOME / "config" / "kilo.base.jsonc"
AGENTS_DIR = HOME / "agents"
PLUGINS_DIR = HOME / "config" / "kilo-plugin"

ALBERT_URL_FALLBACK = "https://A-RENSEIGNER-albert/v1"
GATEWAY_URL_FALLBACK = "https://A-RENSEIGNER/v1"
# Seed que Kilo pose au premier lancement si Albert marketplace est connu.
ALBERT_KILO_MARKETPLACE_URL = "https://albert.api.etalab.gouv.fr/v1"

# Agents natifs Kilo desactives par le harness.
# Doc : https://kilo.ai/docs/customize/custom-modes
# (« Override any built-in agent (code, plan, debug, ask, orchestrator, explore,
# general) » ; `build` est l'ancien nom de `code`.)
DOCUMENTED_NATIVE_AGENTS = (
    "build",
    "code",
    "plan",
    "debug",
    "ask",
    "orchestrator",
    "explore",
    "general",
)

# Agents systeme caches. Le schema les liste a cote des modes, mais les
# desactiver coupe des fonctions de session : compaction (SessionCompaction
# lit .model et leve TypeError si l'agent est absent), titre, resume.
SYSTEM_KILO_AGENTS = (
    "compaction",
    "summary",
    "title",
)


def _native_kilo_agents_from_schema() -> frozenset[str]:
    raw = json.loads(SCHEMA.read_text(encoding="utf-8"))
    props = raw["$defs"]["Config"]["properties"]["agent"]["properties"]
    return frozenset(props)


NATIVE_KILO_AGENTS = tuple(
    sorted(_native_kilo_agents_from_schema() | set(DOCUMENTED_NATIVE_AGENTS))
)
DISABLED_KILO_AGENTS = tuple(
    sorted(set(NATIVE_KILO_AGENTS) - set(SYSTEM_KILO_AGENTS))
)

DELEGATED_COMMANDS = ("ingest", "deliver", "qa")

CHEF_TASK_PREFIX = (
    "Delegue via task a l'agent {agent}. Le brief ne contient que le chemin "
    "de l'affaire (`.`) et $ARGUMENTS si present. Pas de subtask. Ensuite :\n\n"
)


def _base_commands() -> dict[str, Any]:
    return json.loads(strip_jsonc(BASE.read_text(encoding="utf-8")))["command"]


def lab_single_agent_enabled() -> bool:
    value = env_value("LAB_SINGLE_AGENT", "1").strip().lower()
    return value not in ("0", "false", "no", "off")


def apply_lab_agent_policy(config: dict[str, Any]) -> None:
    agents = config.setdefault("agent", {})
    for name in DISABLED_KILO_AGENTS:
        agents[name] = {"disable": True}

    commands = config.setdefault("command", {})
    base_commands = _base_commands()
    single = lab_single_agent_enabled()

    for name in DELEGATED_COMMANDS:
        if name not in agents:
            continue
        if single:
            agents[name]["mode"] = "subagent"
            agents[name]["hidden"] = True
            original = base_commands.get(name, {})
            commands[name] = {
                "description": original.get("description", name),
                "agent": "eliza",
                "template": CHEF_TASK_PREFIX.format(agent=name)
                + str(original.get("template") or "$ARGUMENTS"),
            }
        else:
            agents[name]["mode"] = "all"
            agents[name].pop("hidden", None)
            if name in base_commands:
                commands[name] = dict(base_commands[name])

    apply_grok_opt_in(agents)


MCP_SCIX = "scix"
MCP_PAPERS = "papers"

SCIX_SERVER_TOOLS = (
    "search",
    "get_paper",
    "get_citations",
    "get_references",
    "export",
    "health_check",
)
PAPERS_ASK_TOOLS = (
    "search_arxiv",
    "search_openalex",
    "search_crossref",
    "get_crossref_paper_by_doi",
    "search_hal",
)
PAPERS_DENY_TOOLS = (
    "download_scihub",
    "download_with_fallback",
)

WEB_AGENTS_ASK = ("chef", "eliza")
WEB_AGENTS_DENY = ("qa", "ingest", "deliver", "lint", "vision", "grok")

MCP_ZOTERO = "zotero"

# Decision 2 = B, puis 2026-11-08 : 16 allow (lecture), 16 ask (créer,
# éditer, supprimer, authorize_local_writes, find_file), 3 deny
# (diagnostic, export, synthèse). delete_item met a la corbeille.
# find_file demande à Zotero le PDF d'une fiche qui a un DOI.
_ZOTERO_ALLOW_SUFFIXES = (
    "search_items",
    "search_by_tag",
    "search_by_citation_key",
    "advanced_search",
    "search_collections",
    "get_collections",
    "get_collection_items",
    "get_item_metadata",
    "get_tags",
    "get_recent",
    "get_attachment_path",
    "get_item_children",
    "get_item_fulltext",
    "read_pdf_pages",
    "get_notes",
    "get_annotations",
)
_ZOTERO_ASK_SUFFIXES = (
    "create_collection",
    "add_item",
    "attach_file",
    "find_file",
    "authorize_local_writes",
    "delete_item",
    "batch_update",
    "create_annotation",
    "update_annotation",
    "delete_annotation",
    "update_collection",
    "delete_collection",
    "update_item",
    "set_item_collections",
    "set_item_parent",
    "manage_note",
)
_ZOTERO_DENY_SUFFIXES = (
    "synthesize_annotations",
    "export_bibliography",
    "write_capabilities",
)


def _zotero_perm_key(suffix: str) -> str:
    return f"{MCP_ZOTERO}_zotero_{suffix}"


ZOTERO_ALLOW_TOOLS = tuple(_zotero_perm_key(s) for s in _ZOTERO_ALLOW_SUFFIXES)
ZOTERO_ASK_TOOLS = tuple(_zotero_perm_key(s) for s in _ZOTERO_ASK_SUFFIXES)
ZOTERO_DENY_TOOLS = tuple(_zotero_perm_key(s) for s in _ZOTERO_DENY_SUFFIXES)
ZOTERO_TOOL_COUNT = 35
ZOTERO_AGENTS_ASK = ("chef", "eliza")
ZOTERO_AGENTS_DENY = (
    "qa",
    "ingest",
    "deliver",
    "lint",
    "vision",
    "grok",
    "code",
    "general",
)

ZOTERO_ENVIRONMENT: dict[str, str] = {
    "ZOTERO_LOCAL": "true",
    "ZOTERO_LIBRARY_ID": "0",
    "ZOTERO_LIBRARY_TYPE": "user",
    "ZOTERO_API_KEY": "",
    "ZOTERO_LOCAL_WRITE": "true",
    "ZOTERO_WEBDAV_URL": "",
    "ZOTERO_MCP_TOOLSETS": "none",
    "ZOTERO_MCP_SCHEMA_REFRESH": "0",
    "ZOTERO_NO_CLAUDE": "1",
    "FASTMCP_CHECK_FOR_UPDATES": "off",
    "FASTMCP_SHOW_SERVER_BANNER": "false",
    "PYTHON_DOTENV_DISABLED": "1",
    "HF_HUB_OFFLINE": "1",
    "NO_PROXY": "127.0.0.1,localhost",
}


def lab_web_enabled() -> bool:
    value = env_value("LAB_WEB", "0").strip().lower()
    return value in ("1", "true", "yes", "on")


def mcp_tool_permission_key(server: str, tool: str) -> str:
    return f"{server}_{tool}"


def web_permission_key_names() -> frozenset[str]:
    """Cles web pilotées par LAB_WEB. Jamais « * » : Kilo evaluate findLast sur « * » masquerait tout."""
    keys = {"webfetch", "websearch", "scix_*", "papers_*", "papers_download_*", "papers_read_*"}
    for tool in SCIX_SERVER_TOOLS:
        keys.add(mcp_tool_permission_key(MCP_SCIX, tool))
    for tool in PAPERS_ASK_TOOLS + PAPERS_DENY_TOOLS:
        keys.add(mcp_tool_permission_key(MCP_PAPERS, tool))
    return frozenset(keys)


def is_web_permission_key(key: str) -> bool:
    if key in web_permission_key_names():
        return True
    if key in ("webfetch", "websearch"):
        return True
    return key.startswith("scix_") or key.startswith("papers_")


def web_permission_block(enabled: bool) -> dict[str, str]:
    """Bloc web en fin de permission : globs deny d'abord, puis ask si LAB_WEB=1."""
    if not enabled:
        block: dict[str, str] = {
            "scix_*": "deny",
            "papers_*": "deny",
            "papers_download_*": "deny",
            "papers_read_*": "deny",
            "webfetch": "deny",
            "websearch": "deny",
        }
        for tool in SCIX_SERVER_TOOLS:
            block[mcp_tool_permission_key(MCP_SCIX, tool)] = "deny"
        for tool in PAPERS_ASK_TOOLS + PAPERS_DENY_TOOLS:
            block[mcp_tool_permission_key(MCP_PAPERS, tool)] = "deny"
        return block

    block: dict[str, str] = {
        "scix_*": "deny",
        "papers_*": "deny",
        "papers_download_*": "deny",
        "papers_read_*": "deny",
    }
    for tool in PAPERS_DENY_TOOLS:
        block[mcp_tool_permission_key(MCP_PAPERS, tool)] = "deny"
    block["webfetch"] = "ask"
    block["websearch"] = "ask"
    for tool in SCIX_SERVER_TOOLS:
        block[mcp_tool_permission_key(MCP_SCIX, tool)] = "ask"
    for tool in PAPERS_ASK_TOOLS:
        block[mcp_tool_permission_key(MCP_PAPERS, tool)] = "ask"
    return block


def agent_web_ask_permissions() -> dict[str, str]:
    return web_permission_block(True)


def agent_web_deny_permissions() -> dict[str, str]:
    return web_permission_block(False)


def strip_web_permission_keys(perm: dict[str, Any]) -> dict[str, str]:
    """Retire les cles web ; renvoie les cles utilisateur piegees -> deny."""
    trapped: dict[str, str] = {}
    for key in list(perm.keys()):
        if not is_web_permission_key(key):
            continue
        if key not in web_permission_key_names():
            trapped[key] = "deny"
        del perm[key]
    return trapped


def append_web_permission_block(perm: dict[str, Any], enabled: bool) -> None:
    """Retire puis reinsere le bloc web en fin de dict (ordre Kilo findLast)."""
    trapped = strip_web_permission_keys(perm)
    for key, action in web_permission_block(enabled).items():
        perm[key] = action
    for key in trapped:
        perm[key] = "deny"


def _merge_web_permissions(target: dict[str, Any], enabled: bool) -> None:
    append_web_permission_block(target.setdefault("permission", {}), enabled)


def apply_lab_web_mcp(config: dict[str, Any], subs: dict[str, str]) -> None:
    mcp = config.setdefault("mcp", {})
    if not lab_web_enabled():
        mcp.pop(MCP_SCIX, None)
        mcp.pop(MCP_PAPERS, None)
        return
    home = subs.get("{{AGENT_LAB_HOME}}", HOME.as_posix())
    python = subs.get("{{PYTHON}}", Path(sys.executable).as_posix())
    python_web = subs.get("{{PYTHON_WEB}}", python)
    # Les lanceurs ajoutent les racines du magasin Windows. Node et requests
    # ne le lisent pas ; Kilo (Electron) si. Sans ça, l'inspection TLS
    # d'entreprise donne « fetch failed » et des listes vides.
    mcp[MCP_SCIX] = {
        "type": "local",
        "command": [python, f"{home}/scripts/launch_scix.py"],
        "environment": {"SCIX_API_TOKEN": "{env:SCIX_API_TOKEN}"},
        "enabled": True,
        "timeout": 600000,
    }
    mcp[MCP_PAPERS] = {
        "type": "local",
        "command": [python_web, f"{home}/scripts/launch_papers.py"],
        "environment": {},
        "enabled": True,
        "timeout": 600000,
    }


def apply_lab_web(config: dict[str, Any], subs: dict[str, str] | None = None) -> None:
    """LAB_WEB pilote MCP scix/papers, web_search et permissions web."""
    if subs is None:
        subs = substitutions()
    enabled = lab_web_enabled()
    apply_lab_web_mcp(config, subs)
    append_web_permission_block(config.setdefault("permission", {}), enabled)
    config["web_search"] = bool(enabled)

    agents = config.get("agent") or {}
    for name in WEB_AGENTS_DENY:
        spec = agents.get(name)
        if isinstance(spec, dict) and not spec.get("disable"):
            _merge_web_permissions(spec, False)
    for name in WEB_AGENTS_ASK:
        spec = agents.get(name)
        if not isinstance(spec, dict) or spec.get("disable"):
            continue
        _merge_web_permissions(spec, enabled)


def cleanup_web_permissions(merged: dict[str, Any], patch: dict[str, Any]) -> None:
    """Re-applique les verrous web du patch apres deep_merge (--apply)."""
    enabled = lab_web_enabled()
    append_web_permission_block(merged.setdefault("permission", {}), enabled)
    merged["web_search"] = bool(enabled) if enabled else False

    patch_mcp = patch.get("mcp") or {}
    merged_mcp = merged.setdefault("mcp", {})
    for name in (MCP_SCIX, MCP_PAPERS):
        if name in patch_mcp:
            merged_mcp[name] = patch_mcp[name]
        else:
            merged_mcp.pop(name, None)

    merged_agents = merged.setdefault("agent", {})
    for name in set(WEB_AGENTS_ASK + WEB_AGENTS_DENY):
        spec = merged_agents.get(name)
        if not isinstance(spec, dict) or spec.get("disable"):
            continue
        agent_enabled = enabled and name in WEB_AGENTS_ASK
        _merge_web_permissions(spec, agent_enabled)


def zotero_permission_key_names() -> frozenset[str]:
    keys = {"zotero_*", *ZOTERO_ALLOW_TOOLS, *ZOTERO_ASK_TOOLS, *ZOTERO_DENY_TOOLS}
    return frozenset(keys)


def is_zotero_permission_key(key: str) -> bool:
    return key.startswith("zotero")


def zotero_permission_block(enabled: bool) -> dict[str, str]:
    block: dict[str, str] = {"zotero_*": "deny"}
    for tool in ZOTERO_DENY_TOOLS:
        block[tool] = "deny"
    write = "ask" if enabled else "deny"
    read = "allow" if enabled else "deny"
    for tool in ZOTERO_ASK_TOOLS:
        block[tool] = write
    for tool in ZOTERO_ALLOW_TOOLS:
        block[tool] = read
    return block


def strip_zotero_permission_keys(perm: dict[str, Any]) -> dict[str, str]:
    trapped: dict[str, str] = {}
    for key in list(perm.keys()):
        if not is_zotero_permission_key(key):
            continue
        if key not in zotero_permission_key_names():
            trapped[key] = "deny"
        del perm[key]
    return trapped


def append_zotero_permission_block(
    perm: dict[str, Any], enabled: bool, *, deny_only: bool = False
) -> None:
    trapped = strip_zotero_permission_keys(perm)
    if deny_only:
        perm["zotero_*"] = "deny"
        for key in trapped:
            perm[key] = "deny"
        return
    for key, action in zotero_permission_block(enabled).items():
        perm[key] = action
    for key in trapped:
        perm[key] = "deny"


def _merge_zotero_permissions(
    spec: dict[str, Any], enabled: bool, *, deny_only: bool = False
) -> None:
    append_zotero_permission_block(
        spec.setdefault("permission", {}), enabled, deny_only=deny_only
    )


def apply_lab_zotero_mcp(config: dict[str, Any], subs: dict[str, str]) -> None:
    mcp = config.setdefault("mcp", {})
    if not lab_web_enabled():
        mcp.pop(MCP_ZOTERO, None)
        return
    home = subs.get("{{AGENT_LAB_HOME}}", HOME.as_posix())
    python_zotero = subs.get("{{PYTHON_ZOTERO}}", "")
    # Le lanceur ajoute les racines du magasin Windows. requests et httpx
    # ne le lisent pas ; Kilo (Electron) si. Sans ça, l'inspection TLS
    # d'entreprise coupe CrossRef et la prise de métadonnées d'une URL.
    mcp[MCP_ZOTERO] = {
        "type": "local",
        "command": [
            python_zotero,
            f"{home}/scripts/launch_zotero.py",
        ],
        "cwd": home,
        # find_file attend que Zotero ait fini de chercher le PDF.
        "timeout": 180000,
        "environment": dict(ZOTERO_ENVIRONMENT),
        # Eteint par defaut : ~12,7 k tokens de schemas hors du prefixe.
        # On l'allume dans Kilo pour une seance biblio, puis nouvelle session.
        # --apply remet enabled a false.
        "enabled": False,
    }


def apply_lab_zotero(config: dict[str, Any], subs: dict[str, str] | None = None) -> None:
    if subs is None:
        subs = substitutions()
    enabled = lab_web_enabled()
    apply_lab_zotero_mcp(config, subs)
    append_zotero_permission_block(config.setdefault("permission", {}), enabled)
    agents = config.get("agent") or {}
    for name in ZOTERO_AGENTS_DENY:
        spec = agents.get(name)
        if isinstance(spec, dict) and not spec.get("disable"):
            _merge_zotero_permissions(spec, False, deny_only=True)
    for name in ZOTERO_AGENTS_ASK:
        spec = agents.get(name)
        if not isinstance(spec, dict) or spec.get("disable"):
            continue
        agent_enabled = enabled and name in ZOTERO_AGENTS_ASK
        _merge_zotero_permissions(spec, agent_enabled)


def _fix_permission_read_block(read: dict[str, Any]) -> list[str]:
    notes: list[str] = []
    if not isinstance(read, dict):
        return notes
    items = [
        (k, v)
        for k, v in read.items()
        if k not in ("mcp:*", "**/.venv-zotero/**", ".venv-zotero/**")
    ]
    read.clear()
    last_web: str | None = None
    for key, value in items:
        read[key] = value
        if key == "*":
            read["mcp:*"] = "deny"
            notes.append("mcp:*")
        if ".venv-web" in key:
            last_web = key
    if last_web is not None:
        rebuilt: dict[str, Any] = {}
        for key, value in read.items():
            rebuilt[key] = value
            if key == last_web:
                rebuilt["**/.venv-zotero/**"] = "deny"
                rebuilt[".venv-zotero/**"] = "deny"
                notes.extend(["**/.venv-zotero/**", ".venv-zotero/**"])
        read.clear()
        read.update(rebuilt)
    return notes


def apply_zotero_read_guards(config: dict[str, Any]) -> list[str]:
    notes: list[str] = []
    perm = config.setdefault("permission", {})
    read = perm.get("read")
    if isinstance(read, dict):
        notes.extend(_fix_permission_read_block(read))
    agents = config.get("agent") or {}
    for spec in agents.values():
        if not isinstance(spec, dict) or spec.get("disable"):
            continue
        agent_perm = spec.get("permission")
        if not isinstance(agent_perm, dict):
            continue
        agent_read = agent_perm.get("read")
        if isinstance(agent_read, dict):
            notes.extend(_fix_permission_read_block(agent_read))
    return notes


def _permission_action_repr(value: Any) -> str:
    if isinstance(value, str):
        return value
    if isinstance(value, dict):
        return json.dumps(value, ensure_ascii=False, sort_keys=True)
    return repr(value)


def cleanup_zotero_permissions(merged: dict[str, Any], patch: dict[str, Any]) -> None:
    enabled = lab_web_enabled()

    def merge_block(
        perm: dict[str, Any],
        label: str,
        block_enabled: bool,
        *,
        deny_only: bool = False,
    ) -> None:
        before = {
            k: _permission_action_repr(perm[k])
            for k in list(perm.keys())
            if is_zotero_permission_key(k)
        }
        append_zotero_permission_block(
            perm, block_enabled, deny_only=deny_only
        )
        after_keys = {k for k in perm if is_zotero_permission_key(k)}
        for key in sorted(set(before) | after_keys):
            new = _permission_action_repr(perm.get(key, ""))
            old = before.get(key, "?")
            if old != new:
                print(f"permission corrigee : {label}{key} ({old} -> {new})")

    perm = merged.setdefault("permission", {})
    merge_block(perm, "", enabled)

    patch_mcp = patch.get("mcp") or {}
    merged_mcp = merged.setdefault("mcp", {})
    if MCP_ZOTERO in patch_mcp:
        merged_mcp[MCP_ZOTERO] = patch_mcp[MCP_ZOTERO]
    else:
        merged_mcp.pop(MCP_ZOTERO, None)

    merged_agents = merged.setdefault("agent", {})
    for name in set(ZOTERO_AGENTS_ASK + ZOTERO_AGENTS_DENY):
        spec = merged_agents.get(name)
        if not isinstance(spec, dict) or spec.get("disable"):
            continue
        agent_enabled = enabled and name in ZOTERO_AGENTS_ASK
        deny_only = name in ZOTERO_AGENTS_DENY
        merge_block(
            spec.setdefault("permission", {}),
            f"agent.{name}.",
            agent_enabled,
            deny_only=deny_only,
        )


def disable_foreign_zotero_servers(merged: dict[str, Any]) -> None:
    mcp = merged.get("mcp")
    if not isinstance(mcp, dict):
        return
    for name, spec in list(mcp.items()):
        if name == MCP_ZOTERO or not isinstance(spec, dict):
            continue
        cmd = spec.get("command")
        joined = " ".join(str(part) for part in cmd) if isinstance(cmd, list) else ""
        if "zotero-mcp" in joined or "zotero_mcp" in joined:
            spec["enabled"] = False
            print(
                f"serveur MCP desactive : {name} "
                "(Zotero passe par le serveur zotero du harnais)"
            )


# --------------------------------------------------------------------------- #
# Evaluation permissions (Kilo kilocode 9723be6 : fromConfig, findLast, disabled)
# --------------------------------------------------------------------------- #
KiloPermissionRule = dict[str, str]  # permission, pattern, action


def _kilo_glob(path: str, pattern: str) -> bool:
    """Meme traduction que Kilo 7.8 (tests/test_config.kilo_glob)."""
    import re

    path = path.replace("\\", "/")
    pattern = pattern.replace("\\", "/")
    escaped = re.sub(r"([.+^${}()|[\]\\])", r"\\\1", pattern)
    regex = escaped.replace("*", ".*").replace("?", ".")
    if regex.endswith(" .*"):
        regex = regex[:-3] + "( .*)?"
    return re.fullmatch(regex, path, flags=re.DOTALL | re.IGNORECASE) is not None


def _kilo_wildcard_match(text: str, pattern: str) -> bool:
    """Wildcard sur cle d'outil ou sujet (meme algorithme que test_config.kilo_glob)."""
    return _kilo_glob(text.replace("\\", "/"), pattern.replace("\\", "/"))


def kilo_from_config(permission: dict[str, Any] | None) -> list[KiloPermissionRule]:
    """Une chaine -> (cle, « * », action) ; un objet -> une regle par motif."""
    if not permission:
        return []
    rules: list[KiloPermissionRule] = []
    for key, value in permission.items():
        if value is None:
            continue
        if isinstance(value, str):
            rules.append(
                {"permission": key, "pattern": "*", "action": value}
            )
            continue
        if isinstance(value, dict):
            for pattern, action in value.items():
                if action is None:
                    continue
                rules.append(
                    {
                        "permission": key,
                        "pattern": str(pattern),
                        "action": str(action),
                    }
                )
    return rules


def kilo_rulesets_for_agent(
    config: dict[str, Any], agent_name: str
) -> list[KiloPermissionRule]:
    """Regles globales puis regles agent, a plat dans cet ordre."""
    global_perm = config.get("permission") or {}
    agent_block = (config.get("agent") or {}).get(agent_name) or {}
    agent_perm = (
        agent_block.get("permission") if isinstance(agent_block, dict) else None
    )
    return kilo_from_config(global_perm) + kilo_from_config(agent_perm)


def kilo_evaluate_action(
    config: dict[str, Any], agent_name: str, permission: str, pattern: str
) -> str:
    """Derniere regle dont la cle et le motif matchent ; defaut « ask »."""
    rules = kilo_rulesets_for_agent(config, agent_name)
    last: KiloPermissionRule | None = None
    for rule in rules:
        if _kilo_wildcard_match(permission, rule["permission"]) and _kilo_wildcard_match(
            pattern, rule["pattern"]
        ):
            last = rule
    if last is None:
        return "ask"
    return last["action"]


def kilo_tool_disabled(
    config: dict[str, Any], agent_name: str, permission: str
) -> bool:
    """Vrai si la derniere regle pour cette cle d'outil a motif « * » et action deny."""
    rules = kilo_rulesets_for_agent(config, agent_name)
    last: KiloPermissionRule | None = None
    for rule in rules:
        if _kilo_wildcard_match(permission, rule["permission"]):
            last = rule
    return (
        last is not None
        and last["pattern"] == "*"
        and last["action"] == "deny"
    )


def kilo_effective_snapshot(
    config: dict[str, Any],
    agents: tuple[str, ...],
    probes: tuple[tuple[str, str], ...],
) -> dict[str, dict[str, dict[str, bool | str]]]:
    """Capture action + disabled pour une config (fixture / tests)."""
    out: dict[str, dict[str, dict[str, bool | str]]] = {}
    for agent in agents:
        out[agent] = {}
        for perm, pattern in probes:
            out[agent][perm] = {
                "action": kilo_evaluate_action(config, agent, perm, pattern),
                "disabled": kilo_tool_disabled(config, agent, perm),
            }
    return out


def apply_grok_opt_in(agents: dict[str, Any]) -> None:
    """Grok n'est au menu que si MODEL_GROK est un id provider/modele.

    Vide ou sans barre oblique : l'agent est remplace par disable. Pas de
    repli A-RENSEIGNER, pour que doctor reste vert sur les autres machines.
    """
    if "grok" not in agents:
        return
    model = env_value("MODEL_GROK", "").strip()
    if "/" not in model:
        agents["grok"] = {"disable": True}
        return
    agents["grok"]["model"] = model


# --------------------------------------------------------------------------- #
# Emplacements et lecture
# --------------------------------------------------------------------------- #
def candidate_roots() -> list[tuple[str, Path]]:
    user = Path.home()
    roots = [
        ("v7 (XDG)", user / ".config" / "kilo"),
        ("v7 (dossier maison)", user / ".kilo"),
    ]
    if platform.system() == "Windows":
        appdata = Path(os.environ.get("APPDATA", user / "AppData" / "Roaming"))
        roots += [
            ("v7 (APPDATA)", appdata / "kilo"),
            (
                "extension VS Code",
                appdata / "Code" / "User" / "globalStorage" / "kilocode.kilo-code",
            ),
        ]
    else:
        roots += [
            (
                "extension VS Code",
                user / ".config" / "Code" / "User" / "globalStorage" / "kilocode.kilo-code",
            ),
            (
                "extension VS Code (macOS)",
                user / "Library" / "Application Support" / "Code" / "User"
                / "globalStorage" / "kilocode.kilo-code",
            ),
        ]
    return roots


def strip_jsonc(text: str) -> str:
    """Retire commentaires et virgules tracantes. Le schema autorise les deux
    (allowComments / allowTrailingCommas), mais json.loads non."""
    out, in_string, escape, index = [], False, False, 0
    while index < len(text):
        char = text[index]
        if in_string:
            out.append(char)
            if escape:
                escape = False
            elif char == "\\":
                escape = True
            elif char == '"':
                in_string = False
            index += 1
            continue
        if char == '"':
            in_string = True
            out.append(char)
            index += 1
            continue
        if text.startswith("//", index):
            end = text.find("\n", index)
            index = len(text) if end == -1 else end
            continue
        if text.startswith("/*", index):
            end = text.find("*/", index)
            index = len(text) if end == -1 else end + 2
            continue
        out.append(char)
        index += 1
    return re.sub(r",(\s*[}\]])", r"\1", "".join(out))


def read_jsonc(path: Path) -> dict[str, Any] | None:
    try:
        return json.loads(strip_jsonc(path.read_text(encoding="utf-8-sig")))
    except Exception:
        return None


# En-tete du kilo.jsonc genere. json.dumps ne conserve pas les commentaires de
# kilo.base.jsonc : sans ceci, l'avertissement Browser Automation disparait.
KILO_JSONC_HEADER = (
    "// Genere par detect_kilo.py --apply. Ne pas editer a la main.\n"
    "// VS Code Web Tools > Browser Automation "
    "(kilo-code.new.browserAutomation.enabled) :\n"
    "// FALSE obligatoire. Playwright MCP timeout 60 s bloque chaque prompt.\n"
    "// web_search / webfetch / MCP scix et papers : pilotés par LAB_WEB.\n"
    "// Zotero : serveur declare enabled false, permissions zotero_* par LAB_WEB.\n"
)


def dump_kilo_jsonc(data: dict[str, Any]) -> str:
    return KILO_JSONC_HEADER + json.dumps(data, ensure_ascii=False, indent=2) + "\n"


def inspect() -> dict[str, Any]:
    found: list[dict[str, Any]] = []
    for label, root in candidate_roots():
        if not root.exists():
            continue
        entry: dict[str, Any] = {
            "label": label,
            "path": str(root),
            "files": [],
            "agent_dirs": [
                name for name in ("agent", "agents") if (root / name).is_dir()
            ],
            "keys": [],
            "schema_url": "",
        }
        for name in (
            "kilo.jsonc",
            "kilo.json",
            "config.json",
            "settings.json",
            "mcp_settings.json",
            "custom_modes.yaml",
            "custom_modes.json",
        ):
            target = root / name
            if not target.is_file():
                continue
            entry["files"].append(name)
            data = read_jsonc(target) if name.endswith(("json", "jsonc")) else None
            if isinstance(data, dict):
                entry["keys"] = sorted(set(entry["keys"]) | set(data.keys()))
                entry["schema_url"] = entry["schema_url"] or str(data.get("$schema", ""))
        for sub in ("settings", "mcp", "skills"):
            if (root / sub).is_dir():
                entry["files"] += [
                    f"{sub}/{p.name}" for p in sorted((root / sub).iterdir())[:6]
                ]
        found.append(entry)
    return {"roots": found}


V7_KEYS = {
    "permission",
    "provider",
    "skills",
    "agent",
    "mcp",
    "command",
    "default_agent",
    "small_model",
    "reasoning_display",
    "subagent_depth",
}
LEGACY_KEYS = {"mcpServers", "customModes", "alwaysAllowReadOnly", "apiProvider"}


def decide(report: dict[str, Any]) -> tuple[str, int, list[str]]:
    v7, legacy, clues = 0, 0, []
    for entry in report["roots"]:
        hits = V7_KEYS & set(entry["keys"])
        if hits:
            v7 += 2
            clues.append(f"cles v7 {sorted(hits)} dans {entry['path']}")
        if "kilo" in entry["schema_url"]:
            v7 += 2
            clues.append(f"$schema officiel : {entry['schema_url']}")
        if entry["agent_dirs"]:
            v7 += 1
            clues.append(
                f"repertoire {entry['agent_dirs']} present dans {entry['path']}"
            )
        misses = LEGACY_KEYS & set(entry["keys"])
        if misses:
            legacy += 2
            clues.append(f"cles heritees {sorted(misses)} dans {entry['path']}")
        if "extension VS Code" in entry["label"] and not hits:
            legacy += 1
            clues.append(f"stockage d'extension VS Code : {entry['path']}")
    if v7 == legacy == 0:
        return "inconnu", 0, clues
    return ("v7" if v7 > legacy else "legacy"), min(3, abs(v7 - legacy)), clues


# --------------------------------------------------------------------------- #
# Construction de la configuration
# --------------------------------------------------------------------------- #
def parse_agent_file(path: Path) -> tuple[dict[str, Any], str]:
    """Frontmatter YAML -> config, corps -> prompt."""
    try:
        import yaml
    except ImportError as exc:  # pragma: no cover
        raise SystemExit(
            "pyyaml est requis pour lire les agents. "
            "Installer avec : pip install -r requirements.txt"
        ) from exc

    text = path.read_text(encoding="utf-8")
    match = re.match(r"^---\n(.*?)\n---\n(.*)$", text, re.DOTALL)
    if not match:
        return {}, text.strip()
    meta = yaml.safe_load(match.group(1)) or {}
    return meta, match.group(2).strip()


def build_agents() -> dict[str, Any]:
    agents: dict[str, Any] = {}
    for path in sorted(AGENTS_DIR.glob("*.md")):
        meta, prompt = parse_agent_file(path)
        if not meta:
            continue
        config: dict[str, Any] = {}
        for key in ("description", "mode", "model", "temperature", "steps", "variant", "options"):
            if key in meta:
                config[key] = meta[key]
        if "permission" in meta:
            config["permission"] = meta["permission"]
        if prompt:
            config["prompt"] = prompt
        agents[path.stem] = config
    if "plan" in agents:
        raise SystemExit(
            "agents/plan.md : le nom plan est reserve par Kilo "
            "(mode plan, ecriture seule de ~/.local/share/kilo/plans). "
            "Renommer le fichier."
        )
    # Kilo 7 reecrit toute cle agent.plan en mode plan (fichier hors dossier).
    # Le stub ecrase l'ancien agent deja ecrit dans kilo.jsonc.
    agents["plan"] = {"disable": True}
    return agents


def env_value(name: str, fallback: str) -> str:
    value = os.environ.get(name, "").strip()
    if value:
        return value
    dotenv = HOME / ".env"
    if dotenv.is_file():
        for line in dotenv.read_text(encoding="utf-8-sig").splitlines():
            if line.strip().startswith(name + "="):
                found = line.split("=", 1)[1].strip()
                if found:
                    return found
    return fallback


def substitutions() -> dict[str, str]:
    venv_python = (
        HOME / ".venv" / ("Scripts/python.exe" if os.name == "nt" else "bin/python")
    )
    python = venv_python if venv_python.is_file() else Path(sys.executable)
    venv_web = HOME / ".venv-web" / (
        "Scripts/python.exe" if os.name == "nt" else "bin/python"
    )
    python_web = venv_web if venv_web.is_file() else python
    venv_zotero = HOME / ".venv-zotero" / (
        "Scripts/python.exe" if os.name == "nt" else "bin/python"
    )
    python_zotero = venv_zotero.as_posix()
    if str(HOME) not in sys.path:
        sys.path.insert(0, str(HOME))
    from scripts.personal_memory.memory_home import resolve_memory_home

    return {
        "{{AGENT_LAB_HOME}}": HOME.as_posix(),
        # as_posix : {env:CHEMIN} avec des \ Windows casse le parseur JSONC de Kilo.
        "{{AGENT_LAB_MEMORY_HOME}}": resolve_memory_home().as_posix(),
        "{{PYTHON}}": python.as_posix(),
        "{{PYTHON_WEB}}": python_web.as_posix(),
        "{{PYTHON_ZOTERO}}": python_zotero,
        "{{GATEWAY_URL}}": env_value("LAB_GATEWAY_URL", GATEWAY_URL_FALLBACK),
        "{{ALBERT_URL}}": env_value("LAB_ALBERT_URL", ALBERT_URL_FALLBACK),
        "{{LAB_LLM_API_KEY}}": env_value("LAB_LLM_API_KEY", "A-RENSEIGNER"),
        "{{MODEL_FLASH}}": env_value("MODEL_FLASH", "A-RENSEIGNER-flash"),
        "{{MODEL_QWEN}}": env_value("MODEL_QWEN", "A-RENSEIGNER-qwen"),
        "{{MODEL_QWEN_THINK}}": env_value(
            "MODEL_QWEN_THINK", "A-RENSEIGNER-qwen-thinking"
        ),
        # Agent `vision`. ID nu → prefixe sidonie/ dans le frontmatter.
        # ID deja qualifie (albert/gemma-4-31b-it) → voir render_agents.
        "{{MODEL_VISION}}": env_value("MODEL_VISION", "A-RENSEIGNER-vision"),
        # Opt-in. Vide : apply_grok_opt_in desactive l'agent. Pas de
        # A-RENSEIGNER, sinon doctor le signalerait sur chaque machine.
        "{{MODEL_GROK}}": env_value("MODEL_GROK", ""),
    }


def render_agents(agents: dict[str, Any], subs: dict[str, str]) -> dict[str, Any]:
    """Substitue les Model IDs des agents.

    Le frontmatter peut porter sidonie/{{MODEL_*}} ; depuis 23079f6 les agents
    ont un ID albert/... ecrit en dur. Un MODEL_VISION deja qualifie ne recoit
    pas le prefixe sidonie/. Le catalogue albert est declare dans kilo.base.jsonc ;
    deep_merge garde le bloc de l'utilisateur.
    """
    rendered = json.dumps(agents, ensure_ascii=False)
    vision_id = subs.get("{{MODEL_VISION}}", "")
    if "/" in vision_id:
        rendered = rendered.replace("sidonie/{{MODEL_VISION}}", vision_id)
    for key, value in subs.items():
        rendered = rendered.replace(key, value)
    rendered = rendered.replace("openai-compatible/", "sidonie/")
    return json.loads(rendered)


def build_config() -> tuple[dict[str, Any], list[str]]:
    subs = substitutions()
    text = BASE.read_text(encoding="utf-8")
    for key, value in subs.items():
        text = text.replace(key, value)
    config = json.loads(strip_jsonc(text))

    agents = build_agents()
    if agents:
        config["agent"] = render_agents(agents, subs)
    apply_lab_agent_policy(config)
    apply_lab_web(config, subs)
    apply_lab_zotero(config, subs)
    apply_zotero_read_guards(config)

    todo = [
        key.strip("{}")
        for key, value in subs.items()
        if value.startswith("A-RENSEIGNER") or "A-RENSEIGNER" in value
    ]
    return config, todo


MODEL_FIELDS = {"model", "small_model", "variant"}
EXTERNAL_REF = "models.dev"


def localise(node: Any) -> Any:
    """Remplace les references EXTERNES du schema par « une chaine quelconque ».

    Deux raisons, et la seconde est la plus importante :
      1. sans ca, jsonschema va chercher https://models.dev/... sur le reseau
         pendant la validation. Derriere un proxy d'entreprise, ca pend ou ca
         echoue, et l'installation s'arrete sur un detail cosmetique.
      2. ces references sont l'ENUMERATION des modeles publics connus. Un Model
         ID servi par un gateway prive n'y figurera jamais. Valider contre elles
         reviendrait a declarer invalide toute configuration d'entreprise.
    """
    if isinstance(node, dict):
        ref = node.get("$ref")
        if isinstance(ref, str) and EXTERNAL_REF in ref:
            return {"type": "string"}
        return {key: localise(value) for key, value in node.items()}
    if isinstance(node, list):
        return [localise(item) for item in node]
    return node


def load_schema() -> dict[str, Any]:
    return localise(json.loads(SCHEMA.read_text(encoding="utf-8")))


def validate(
    config: dict[str, Any], *, unknown: str = "block"
) -> tuple[list[str], list[str]]:
    """Rend (bloquantes, tolerees).

    Le schema fige verifie CE QUE NOUS ECRIVONS, pas toute la config IDE.
    Deux familles sont TOLEREES, sinon aucune machine d'entreprise n'installe :

      1. Model ID hors catalogue models.dev (gateway prive).
      2. Si unknown='tolerate' : additionalProperties. Kilo ajoute des cles
         (indexing, subagent_*, flags experimental) plus vite que le schema
         du depot. Les conserver n'est pas une faute de forme de notre patch.

    unknown='block' reste le defaut de --build : une cle en trop dans
    kilo.base.jsonc doit encore faire echouer la construction.
    """
    if not SCHEMA.is_file():
        return [], [f"schema absent : {SCHEMA}, validation ignoree"]
    try:
        import jsonschema
    except ImportError:
        return [], ["jsonschema absent, validation ignoree"]

    validator = jsonschema.Draft202012Validator(load_schema())
    blocking: list[str] = []
    tolerated: list[str] = []
    for error in sorted(validator.iter_errors(config), key=lambda e: list(e.path)):
        path = list(error.path)
        where = "/".join(str(p) for p in path) or "(racine)"
        is_model_enum = bool(path) and str(path[-1]) in MODEL_FIELDS
        is_unknown = error.validator == "additionalProperties"
        if is_model_enum:
            tolerated.append(f"{where} : Model ID hors catalogue models.dev (normal)")
        elif is_unknown and unknown == "tolerate":
            tolerated.append(
                f"{where} : {error.message[:180]} (Kilo plus recent, conservee)"
            )
        else:
            blocking.append(f"{where} : {error.message[:180]}")
    return blocking, tolerated


# --------------------------------------------------------------------------- #
# Ecriture
# --------------------------------------------------------------------------- #
def backup(path: Path) -> Path | None:
    if not path.exists():
        return None
    stamp = _dt.datetime.now().strftime("%Y%m%d-%H%M%S")
    target = path.with_name(path.name + f".bak-{stamp}")
    shutil.copy2(path, target)
    return target


def merge_provider_catalog(
    user: dict[str, Any], patch: dict[str, Any]
) -> dict[str, Any]:
    """Fusionne les blocs provider : reglages utilisateur gagnent, mais les
    Model IDs du patch (agent-lab) sont ajoutes s'ils manquent au catalogue.
    Si l'entree utilisateur n'a pas de cle modalities, celle du patch est
    ajoutee ; une modalities utilisateur existante n'est jamais modifiee."""
    merged: dict[str, Any] = {}
    for name in set(user) | set(patch):
        user_p = user.get(name) if isinstance(user.get(name), dict) else {}
        patch_p = patch.get(name) if isinstance(patch.get(name), dict) else {}
        if not user_p:
            merged[name] = patch_p
            continue
        if not patch_p:
            merged[name] = user_p
            continue
        combined = dict(patch_p)
        combined.update(user_p)
        user_models = user_p.get("models")
        patch_models = patch_p.get("models")
        if isinstance(user_models, dict) or isinstance(patch_models, dict):
            models: dict[str, Any] = {}
            if isinstance(patch_models, dict):
                models.update(patch_models)
            if isinstance(user_models, dict):
                for mid, user_entry in user_models.items():
                    if (
                        mid in models
                        and isinstance(user_entry, dict)
                        and isinstance(models[mid], dict)
                        and "modalities" in models[mid]
                        and "modalities" not in user_entry
                    ):
                        merged_entry = dict(user_entry)
                        merged_entry["modalities"] = models[mid]["modalities"]
                        models[mid] = merged_entry
                    else:
                        models[mid] = user_entry
            combined["models"] = models
        merged[name] = combined
    return merged


def deep_merge(base: dict[str, Any], patch: dict[str, Any]) -> dict[str, Any]:
    """Fusion non destructive : les cles existantes de l'utilisateur gagnent,
    sauf pour les blocs que nous apportons (agent, mcp, skills, command,
    permission). `provider` est special : on ajoute les IDs absents, mais un
    catalogue deja declare (sidonie, albert) n'est pas ecrase. Sans
    `permission` dans ce jeu, un `task: allow` personnel survivait au --apply
    et laissait le chef d'affaire lancer `general`. Un ancien ["sidonie"]
    masquait albert ; pour retirer un provider, utiliser disabled_providers."""
    ours = {"agent", "mcp", "skills", "command", "provider", "permission"}
    result = dict(base)
    for key, value in patch.items():
        # `code` est le defaut Kilo, `plan` la cle qu'il reecrit. L'ancien
        # siege `chef` cede a `eliza`. Une autre valeur personnelle reste.
        if key == "default_agent" and result.get(key) in {"code", "plan", "chef"}:
            result[key] = value
            continue
        if (
            key == "enabled_providers"
            and isinstance(result.get(key), list)
            and isinstance(value, list)
        ):
            merged_ep = list(result[key])
            for item in value:
                if item not in merged_ep:
                    merged_ep.append(item)
            result[key] = merged_ep
            continue
        if key in result and isinstance(result[key], dict) and isinstance(value, dict):
            if key in ours:
                if key == "provider":
                    result[key] = merge_provider_catalog(result[key], value)
                elif key == "permission":
                    merged = dict(result[key])
                    user_ext = merged.get("external_directory")
                    if not isinstance(user_ext, dict):
                        user_ext = {}
                    merged.update(value)
                    ext = dict(merged.get("external_directory") or {})
                    # Motifs perso après le refus : la dernière règle gagne.
                    # Un `*` personnel ne relâche pas le verrou.
                    for pattern, action in user_ext.items():
                        if pattern == "*":
                            continue
                        ext[pattern] = action
                    if ext:
                        merged["external_directory"] = ext
                    result[key] = merged
                else:
                    merged = dict(result[key])
                    merged.update(value)
                    result[key] = merged
            else:
                result[key] = deep_merge(result[key], value)
        elif key not in result:
            result[key] = value
    return result


def _is_custom_provider(block: Any) -> bool:
    if not isinstance(block, dict):
        return False
    npm = block.get("npm")
    options = block.get("options")
    base_url = ""
    if isinstance(options, dict):
        base_url = str(options.get("baseURL") or "").strip()
    return bool(npm) or bool(base_url)


def _parse_model_values(raw: str) -> tuple[dict[tuple[str, str], int], list[str]]:
    notes: list[str] = []
    values: dict[tuple[str, str], int] = {}
    cleaned = raw.strip().strip("\"'")
    if not cleaned:
        return values, notes
    for entry in cleaned.split(";"):
        piece = entry.strip().strip("\"'")
        if not piece:
            continue
        if "=" not in piece:
            notes.append(
                f"entree ignoree : {piece} (attendu provider/modele=entier>0)"
            )
            continue
        key, val = piece.rsplit("=", 1)
        key = key.strip().strip("\"'")
        val = val.strip().strip("\"'")
        if "/" not in key:
            notes.append(
                f"entree ignoree : {piece} (attendu provider/modele=entier>0)"
            )
            continue
        provider, model = key.split("/", 1)
        provider = provider.strip().strip("\"'")
        model = model.strip().strip("\"'")
        if not provider or not model:
            notes.append(
                f"entree ignoree : {piece} (attendu provider/modele=entier>0)"
            )
            continue
        if not re.fullmatch(r"[0-9]+", val) or int(val) <= 0:
            notes.append(
                f"entree ignoree : {piece} (attendu provider/modele=entier>0)"
            )
            continue
        values[(provider, model)] = int(val)
    return values, notes


def _model_uses_effort_none(model: str) -> bool:
    ident = (model or "").casefold()
    return "deepseek" in ident or "glm" in ident


def apply_reasoning_policy(merged: dict[str, Any]) -> list[str]:
    """Sidonie DeepSeek : reasoning true. DeepSeek et GLM : effort none.

    Le catalogue utilisateur gagne au merge : un `reasoning: false` pose par
    Kilo/models.dev survivrait. On le corrige ici, apres deep_merge.
    `variant: none` des fiches agents est deja dans le patch ; on l'aligne
    aussi sur un agent perso dont le modele est DeepSeek ou GLM, et sur les
    sous-agents via `subagent_variant_overrides`.
    """
    notes: list[str] = []
    providers = merged.get("provider")
    qualified: set[str] = set()
    if isinstance(providers, dict):
        for pname, block in providers.items():
            if not isinstance(block, dict):
                continue
            models = block.get("models")
            if not isinstance(models, dict):
                continue
            for mid, entry in models.items():
                qid = f"{pname}/{mid}"
                if _model_uses_effort_none(qid):
                    qualified.add(qid)
                if not isinstance(entry, dict):
                    continue
                if "deepseek" not in str(mid).casefold():
                    continue
                if entry.get("reasoning") is True:
                    continue
                entry["reasoning"] = True
                notes.append(f"{pname}/{mid} : reasoning = true")

    agents = merged.get("agent")
    if isinstance(agents, dict):
        for name, spec in agents.items():
            if not isinstance(spec, dict) or spec.get("disable") is True:
                continue
            model = str(spec.get("model") or "")
            if _model_uses_effort_none(model):
                qualified.add(model)
            if not _model_uses_effort_none(model):
                continue
            if spec.get("variant") == "none":
                continue
            spec["variant"] = "none"
            notes.append(f"agent/{name} : variant = none")

    sub_model = str(merged.get("subagent_model") or "")
    if _model_uses_effort_none(sub_model):
        qualified.add(sub_model)
        if merged.get("subagent_variant") != "none":
            merged["subagent_variant"] = "none"
            notes.append("subagent_variant = none")

    if not qualified:
        return notes
    overrides = merged.get("subagent_variant_overrides")
    if not isinstance(overrides, dict):
        overrides = {}
        merged["subagent_variant_overrides"] = overrides
    for qid in sorted(qualified):
        if overrides.get(qid) == "none":
            continue
        overrides[qid] = "none"
        notes.append(f"subagent_variant_overrides[{qid}] = none")
    return notes


def apply_context_limits(merged: dict[str, Any]) -> list[str]:
    notes: list[str] = []
    ctx, notes_ctx = _parse_model_values(env_value("LAB_MODEL_CONTEXT", ""))
    out, notes_out = _parse_model_values(env_value("LAB_MODEL_OUTPUT", ""))
    notes.extend(notes_ctx)
    notes.extend(notes_out)
    providers = merged.get("provider")
    if not isinstance(providers, dict):
        return notes
    written: set[tuple[str, str]] = set()
    for (p, m), n in ctx.items():
        block = providers.get(p)
        if not isinstance(block, dict):
            notes.append(
                f"{p}/{m} absent du catalogue : rien ecrit "
                "(renseigne l'ID exact de kilo.jsonc)"
            )
            continue
        models = block.get("models")
        if not isinstance(models, dict) or m not in models:
            notes.append(
                f"{p}/{m} absent du catalogue : rien ecrit "
                "(renseigne l'ID exact de kilo.jsonc)"
            )
            continue
        if not _is_custom_provider(block):
            notes.append(
                f"{p}/{m} : provider du catalogue Kilo, fenetre deja connue : "
                "rien ecrit"
            )
            continue
        entry = models[m]
        if not isinstance(entry, dict):
            notes.append(
                f"{p}/{m} absent du catalogue : rien ecrit "
                "(renseigne l'ID exact de kilo.jsonc)"
            )
            continue
        if "limit" in entry:
            lim = entry.get("limit")
            lim = lim if isinstance(lim, dict) else {}
            cx = lim.get("context", "?")
            ox = lim.get("output", "?")
            notes.append(
                f"{p}/{m} : limit deja declare (context {cx}, output {ox}) : "
                "inchange"
            )
            continue
        output_val = out.get((p, m), 0)
        entry["limit"] = {"context": n, "output": output_val}
        written.add((p, m))
        notes.append(
            f"{p}/{m} : limit.context = {n}, limit.output = {output_val} "
            "(0 = defaut Kilo)"
        )
    for (p, m) in out:
        if (p, m) not in written:
            notes.append(
                f"{p}/{m} : LAB_MODEL_OUTPUT ignore (aucune fenetre posee par ce "
                "passage ; un limit existant n'est jamais modifie)"
            )
    return notes


def _norm_provider_url(raw: str) -> str:
    return str(raw or "").strip().rstrip("/")


def _env_url_is_real(raw: str) -> bool:
    value = str(raw or "").strip()
    return bool(value) and "A-RENSEIGNER" not in value


def _url_is_replaceable(current: str, seeds: tuple[str, ...]) -> bool:
    """Placeholder, fallback, ou seed Kilo : --apply a le droit d'ecrire .env."""
    normalized = _norm_provider_url(current)
    if not normalized or "A-RENSEIGNER" in normalized:
        return True
    current_fold = normalized.casefold()
    return any(_norm_provider_url(seed).casefold() == current_fold for seed in seeds)


def _set_provider_base_url(merged: dict[str, Any], provider: str, url: str) -> None:
    providers = merged.setdefault("provider", {})
    block = providers.get(provider)
    if not isinstance(block, dict):
        block = {}
        providers[provider] = block
    options = block.get("options")
    if not isinstance(options, dict):
        options = {}
        block["options"] = options
    options["baseURL"] = url


def _provider_base_url(merged: dict[str, Any], provider: str) -> str:
    providers = merged.get("provider")
    if not isinstance(providers, dict):
        return ""
    block = providers.get(provider)
    if not isinstance(block, dict):
        return ""
    options = block.get("options")
    if not isinstance(options, dict):
        return ""
    return str(options.get("baseURL") or "")


def apply_lab_provider_urls(merged: dict[str, Any]) -> list[str]:
    """Pose LAB_ALBERT_URL / LAB_GATEWAY_URL si kilo.jsonc n'a qu'un trou.

    Une URL deja choisie (hote de labo, proxy) n'est pas ecrasee. Un .env
    vide ne remplace jamais une URL qui marche par un placeholder.
    """
    notes: list[str] = []
    specs = (
        (
            "albert",
            "LAB_ALBERT_URL",
            env_value("LAB_ALBERT_URL", ""),
            (ALBERT_URL_FALLBACK, ALBERT_KILO_MARKETPLACE_URL),
        ),
        (
            "sidonie",
            "LAB_GATEWAY_URL",
            env_value("LAB_GATEWAY_URL", ""),
            (GATEWAY_URL_FALLBACK,),
        ),
    )
    for provider, env_name, env_raw, seeds in specs:
        env_url = str(env_raw or "").strip()
        current = _provider_base_url(merged, provider)
        if not _env_url_is_real(env_url):
            continue
        if _norm_provider_url(current) == _norm_provider_url(env_url):
            continue
        if _url_is_replaceable(current, seeds):
            _set_provider_base_url(merged, provider, env_url)
            if current and "A-RENSEIGNER" not in current:
                notes.append(
                    f"{provider} baseURL : {current} -> {env_url} "
                    f"(defaut Kilo remplace par {env_name})"
                )
            else:
                notes.append(f"{provider} baseURL pose depuis {env_name}")
            continue
        notes.append(
            f"{env_name} ignore : baseURL kilo.jsonc conserve ({current})"
        )
    return notes


def apply_compaction_model(merged: dict[str, Any]) -> list[str]:
    notes: list[str] = []
    v = env_value("LAB_COMPACTION_MODEL", "").strip().strip("\"'")
    if not v:
        return notes
    if v.casefold() == "session":
        agents = merged.get("agent")
        if isinstance(agents, dict) and agents.pop("compaction", None) is not None:
            notes.append(
                "agent/compaction retire : resume par le modele de la session"
            )
        else:
            notes.append(
                "agent/compaction deja absent : resume par le modele de la session"
            )
        return notes
    if "/" in v:
        p, m = v.split("/", 1)
        providers = merged.get("provider")
        models = None
        if isinstance(providers, dict) and isinstance(providers.get(p), dict):
            models = providers[p].get("models")
        if isinstance(models, dict) and m in models:
            merged.setdefault("agent", {})["compaction"] = {"model": v}
            notes.append(f"agent/compaction : modele de resume = {v}")
        else:
            notes.append(f"{v} absent du catalogue : modele de resume inchange")
        return notes
    notes.append(
        f"LAB_COMPACTION_MODEL non reconnu : {v} (vide, session ou provider/modele)"
    )
    return notes


def context_report(merged: dict[str, Any]) -> list[str]:
    lines: list[str] = []
    used: set[str] = set()
    for key in ("model", "small_model"):
        val = merged.get(key)
        if isinstance(val, str) and val.strip():
            used.add(val.strip())
    agents = merged.get("agent")
    if isinstance(agents, dict):
        for spec in agents.values():
            if not isinstance(spec, dict):
                continue
            model = spec.get("model")
            if isinstance(model, str) and model.strip():
                used.add(model.strip())
        comp = agents.get("compaction")
        if isinstance(comp, dict):
            cm = comp.get("model")
            if isinstance(cm, str) and cm.strip():
                used.add(cm.strip())
    providers = merged.get("provider")
    if isinstance(providers, dict):
        for p, block in providers.items():
            if not _is_custom_provider(block):
                continue
            models = block.get("models") if isinstance(block, dict) else None
            if not isinstance(models, dict):
                continue
            for m, entry in models.items():
                if not isinstance(entry, dict):
                    continue
                lim = entry.get("limit")
                if isinstance(lim, dict) and int(lim.get("context") or 0) > 0:
                    continue
                tag = f"{p}/{m}"
                suffix = " [utilise]" if tag in used else ""
                lines.append(
                    f"{tag} : pas de fenetre declaree -> pas de compaction "
                    f"automatique (LAB_MODEL_CONTEXT){suffix}"
                )
    compaction = merged.get("compaction")
    if isinstance(compaction, dict) and compaction.get("auto") is False:
        lines.append("compaction.auto = false : compaction automatique desactivee")
    if os.environ.get("KILO_DISABLE_AUTOCOMPACT"):
        lines.append(
            "KILO_DISABLE_AUTOCOMPACT pose : compaction automatique desactivee"
        )
    resume = "modele de la session"
    if isinstance(agents, dict):
        comp = agents.get("compaction")
        if isinstance(comp, dict):
            cm = comp.get("model")
            if isinstance(cm, str) and cm.strip():
                resume = cm.strip()
    lines.append(f"modele de resume : {resume}")
    return lines


def provider_report(merged: dict[str, Any]) -> list[str]:
    """Rapport non bloquant sur les providers utilises par la config fusionnee."""
    lines: list[str] = []
    used: set[str] = set()
    for key in ("model", "small_model"):
        val = merged.get(key)
        if isinstance(val, str) and val.strip():
            used.add(val.strip())
    agents = merged.get("agent")
    vision_tag: str | None = None
    if isinstance(agents, dict):
        for name, spec in agents.items():
            if not isinstance(spec, dict) or spec.get("disable") is True:
                continue
            model = spec.get("model")
            if isinstance(model, str) and model.strip():
                tag = model.strip()
                used.add(tag)
                if name == "vision":
                    vision_tag = tag
        comp = agents.get("compaction")
        if isinstance(comp, dict):
            cm = comp.get("model")
            if isinstance(cm, str) and cm.strip():
                used.add(cm.strip())
    enabled = merged.get("enabled_providers")
    enabled_list = enabled if isinstance(enabled, list) else None
    disabled = merged.get("disabled_providers")
    disabled_list = disabled if isinstance(disabled, list) else []
    providers = merged.get("provider")
    if not isinstance(providers, dict):
        providers = {}

    def model_entry(provider: str, model_id: str) -> dict[str, Any] | None:
        block = providers.get(provider)
        if not isinstance(block, dict):
            return None
        models = block.get("models")
        if not isinstance(models, dict):
            return None
        entry = models.get(model_id)
        return entry if isinstance(entry, dict) else None

    for tag in sorted(used):
        if tag.count("/") != 1:
            lines.append(f"ATTENTION {tag} : forme provider/id attendue")
            continue
        prov, mid = tag.split("/", 1)
        if prov not in providers:
            lines.append(f"ATTENTION {tag} : provider {prov} non declare")
            continue
        if enabled_list is not None and prov not in enabled_list:
            lines.append(
                f"ATTENTION {tag} : {prov} absent de enabled_providers, Kilo l'ignore"
            )
            continue
        if prov in disabled_list:
            lines.append(
                f"ATTENTION {tag} : {prov} dans disabled_providers, Kilo l'ignore"
            )
            continue
        block = providers[prov]
        options = block.get("options") if isinstance(block, dict) else None
        base_url = ""
        if isinstance(options, dict):
            base_url = str(options.get("baseURL") or "")
        if not base_url or "A-RENSEIGNER" in base_url:
            lines.append(
                f"ATTENTION {tag} : {prov} baseURL vide ou A-RENSEIGNER "
                f"(renseigne LAB_ALBERT_URL ou ton bloc provider)"
            )
            continue
        entry = model_entry(prov, mid)
        if entry is None:
            lines.append(f"ATTENTION {tag} : {mid} absent du catalogue de {prov}")
            continue
        if tag == vision_tag:
            mods = entry.get("modalities")
            inputs: list[str] = []
            if isinstance(mods, dict) and isinstance(mods.get("input"), list):
                inputs = [str(x) for x in mods["input"]]
            if "image" not in inputs:
                lines.append(
                    f"ATTENTION {tag} : pas d'entree image (modalities.input), "
                    f"Kilo remplacera l'image par une erreur"
                )
                continue
        lines.append(f"{tag} : declare et active")

    return lines


def retire_legacy_mcp_server(container: dict[str, Any], servers_key: str) -> bool:
    """Retire l'ancienne cle MCP apres renommage agent-lab-doc -> lab."""
    servers = container.get(servers_key)
    if not isinstance(servers, dict):
        return False
    return servers.pop(MCP_SERVER_LEGACY, None) is not None


def repair_system_agents(merged: dict[str, Any]) -> list[str]:
    """Retire un stub {disable: true} pose sur compaction, title ou summary.

    Un --apply anterieur les traitait comme des modes. Kilo ne trouve plus
    l'agent compaction : SessionCompaction.process lit .model sur undefined.
    Un modele deja choisi est conserve. Sinon la compaction reprend
    small_model, puis model. title et summary reviennent au defaut Kilo.
    """
    notes: list[str] = []
    agents = merged.get("agent")
    if not isinstance(agents, dict):
        return notes
    for name in ("summary", "title"):
        spec = agents.get(name)
        if not isinstance(spec, dict):
            continue
        if set(spec) == {"disable"} and spec.get("disable") is True:
            agents.pop(name)
            notes.append(f"agent/{name} : stub disable retire, defaut Kilo")
            continue
        if spec.pop("disable", None):
            notes.append(f"agent/{name} : disable retire")
    spec = agents.get("compaction")
    if not isinstance(spec, dict):
        return notes
    if spec.get("model") and not spec.get("disable"):
        return notes
    if spec.get("model"):
        spec.pop("disable", None)
        notes.append("agent/compaction : disable retire, modele conserve")
        return notes
    model = merged.get("small_model") or merged.get("model")
    if not isinstance(model, str) or not model.strip():
        if isinstance(spec, dict):
            agents.pop("compaction", None)
            notes.append("agent/compaction : stub disable retire")
        return notes
    agents["compaction"] = {"model": model}
    notes.append(f"agent/compaction : modele retabli ({model})")
    return notes


def repair_user_commands(merged: dict[str, Any], patch: dict[str, Any]) -> list[str]:
    """Kilo accepte un raccourci de modele comme commande (`raccourci: {model}`)
    sans `template`. Le schema officiel l'exige : sans reparation, --apply
    refuse d'ecrire alors que le patch agent-lab est valide. On ne touche pas
    aux commandes du patch (elles ont deja un template). `/vision` est dans
    le patch : elle ecrase l'ancienne commande `{model}` seul."""
    notes: list[str] = []
    commands = merged.get("command")
    ours = patch.get("command") if isinstance(patch.get("command"), dict) else {}
    if not isinstance(commands, dict):
        return notes
    for name, spec in commands.items():
        if name in ours or not isinstance(spec, dict):
            continue
        if str(spec.get("template") or "").strip():
            continue
        spec["template"] = "$ARGUMENTS"
        notes.append(
            f"command/{name} : template manquant, stub $ARGUMENTS "
            "(commande perso conservee)"
        )
    return notes


def target_root(report: dict[str, Any], dialect: str) -> Path:
    for entry in report["roots"]:
        if dialect == "v7" and entry["label"].startswith("v7"):
            return Path(entry["path"])
        if dialect == "legacy" and "extension" in entry["label"]:
            return Path(entry["path"])
    return Path.home() / ".config" / "kilo"


MEMORY_INSTRUCTIONS_ENV = "AGENT_LAB_MEMORY_INSTRUCTIONS"
MEMORY_PROFILE_ENV = "AGENT_LAB_MEMORY_PROFILE"
_DEFAULT_MEMORY_PROFILE = "person-demo-vivian"


def memory_preferences_path() -> Path:
    """Chemin absolu de preferences.md pour le profil déclaré à Kilo."""
    from scripts.personal_memory.memory_home import profile_root_for

    profile_id = env_value(MEMORY_PROFILE_ENV, _DEFAULT_MEMORY_PROFILE)
    return profile_root_for(profile_id) / "preferences.md"


def _instruction_key(value: str) -> str:
    normal = value.replace("\\", "/")
    if os.name == "nt":
        return normal.casefold()
    return normal


def _is_agent_lab_preferences(entry: str) -> bool:
    from scripts.personal_memory.memory_home import resolve_memory_home

    normal = _instruction_key(entry)
    home = _instruction_key(resolve_memory_home().as_posix()).rstrip("/")
    return normal.endswith("/preferences.md") and normal.startswith(home + "/")


def apply_memory_instructions(merged: dict[str, Any], pref_path: Path) -> list[str]:
    """Union idempotente du chemin preferences.md dans instructions."""
    raw = merged.get("instructions")
    items = [item for item in raw if isinstance(item, str)] if isinstance(raw, list) else []
    kept = [item for item in items if not _is_agent_lab_preferences(item)]
    disabled = env_value(MEMORY_INSTRUCTIONS_ENV, "") == "0"
    posix = pref_path.as_posix()
    if disabled:
        notes = ["instructions : retirée (AGENT_LAB_MEMORY_INSTRUCTIONS=0)"]
    else:
        if posix not in kept:
            kept.append(posix)
        notes = [f"instructions : {posix}"]
    if kept:
        merged["instructions"] = kept
    else:
        merged.pop("instructions", None)
    return notes


def ensure_preferences_file(pref_path: Path) -> tuple[str, str]:
    """Crée ou régénère preferences.md. Retourne (état, avertissement)."""
    from scripts.personal_memory.constants import MEMORY_FILENAME
    from scripts.personal_memory.preferences_view import refresh_if_stale
    from scripts.personal_memory.atomic_io import atomic_write_text

    root = pref_path.parent
    memory = root / MEMORY_FILENAME
    missing_memory = not memory.is_file()
    root.mkdir(parents=True, exist_ok=True)
    existed = pref_path.is_file()
    if not existed:
        atomic_write_text(pref_path, "")
    if missing_memory:
        state = "créé" if not existed else "sans memory.json"
        warning = (
            "avertissement : memory.json absent de "
            + root.as_posix()
            + " (AGENT_LAB_MEMORY_PROFILE ne correspond peut-être pas au profil utilisé)"
        )
        return state, warning
    state = "créé" if not existed else "à jour"
    origin = refresh_if_stale(root)
    if origin in {"stale", "missing"}:
        state = "régénéré" if existed else "créé"
    return state, ""


def memory_preferences_diag_lines() -> list[str]:
    """Lignes de diagnostic, sans écrire."""
    try:
        pref_path = memory_preferences_path()
    except ValueError as exc:
        return [f"profil invalide : {exc}"]
    lines = [f"instructions : {pref_path.as_posix()}"]
    if not pref_path.parent.is_dir():
        lines.append(
            "avertissement : le dossier profil n'existe pas : "
            + pref_path.parent.as_posix()
        )
        return lines
    memory = pref_path.parent / "memory.json"
    if not memory.is_file():
        lines.append("etat : pas de memory.json")
        return lines
    try:
        from scripts.personal_memory.preferences_view import (
            format_preferences_status,
            preferences_status,
        )

        lines.append("etat : " + format_preferences_status(preferences_status(pref_path.parent)))
    except Exception as exc:
        lines.append(f"etat illisible : {exc}")
    return lines


def apply_v7(config: dict[str, Any], root: Path, force: bool) -> int:
    root.mkdir(parents=True, exist_ok=True)
    target = root / "kilo.jsonc"
    existing = read_jsonc(target) if target.is_file() else None

    if existing is None and target.is_file() and not force:
        print(
            f"\n{target} existe mais n'est pas analysable (JSONC casse ?).\n"
            "Je n'y touche pas. Corrige-le, ou relance avec --force."
        )
        return 1

    merged = deep_merge(existing or {}, config)
    cleanup_web_permissions(merged, config)
    cleanup_zotero_permissions(merged, config)
    disable_foreign_zotero_servers(merged)
    for note in apply_zotero_read_guards(merged):
        print(f"permission corrigee : read.{note}")
    system_notes = repair_system_agents(merged)
    reasoning_notes = apply_reasoning_policy(merged)
    limit_notes = apply_context_limits(merged)
    compaction_notes = apply_compaction_model(merged)
    url_notes = apply_lab_provider_urls(merged)
    pref_path: Path | None = None
    memory_notes: list[str] = []
    pref_state = "ignoré"
    pref_warning = ""
    try:
        pref_path = memory_preferences_path()
    except ValueError as exc:
        memory_notes = [f"profil invalide : {exc}"]
    else:
        memory_notes = apply_memory_instructions(merged, pref_path)
        if env_value(MEMORY_INSTRUCTIONS_ENV, "") == "0":
            pref_state = "désactivé"
    repaired = repair_user_commands(merged, config)
    if retire_legacy_mcp_server(merged, "mcp"):
        print(f"serveur MCP retire : {MCP_SERVER_LEGACY} (remplace par {MCP_SERVER})")
    # Le patch a deja ete valide en amont. Ici on refuse seulement une vraie
    # casse de forme dans l'union, pas les cles que Kilo a ajoutees depuis
    # le schema fige du depot.
    blocking, tolerated = validate(merged, unknown="tolerate")
    if blocking:
        print("\nLa configuration FUSIONNEE est invalide, je n'ecris rien :")
        for problem in blocking[:10]:
            print("  -", problem)
        return 1

    if pref_path is not None and pref_state != "désactivé":
        try:
            pref_state, pref_warning = ensure_preferences_file(pref_path)
        except Exception as exc:
            pref_state = "erreur"
            pref_warning = f"avertissement : preferences.md non régénéré ({exc})"

    saved = backup(target)
    if saved:
        print(f"sauvegarde : {saved}")
    target.write_text(dump_kilo_jsonc(merged), encoding="utf-8")
    print(f"ecrit : {target}")
    print("preferences :")
    for line in memory_notes:
        suffix = f" ({pref_state})" if line.startswith("instructions :") and pref_path else ""
        if line.startswith("instructions :") and pref_state == "désactivé":
            suffix = ""
        print(f"  {line}{suffix}")
    memory_present = (
        pref_path is not None and (pref_path.parent / "memory.json").is_file()
    )
    if (
        pref_state not in {"désactivé", "ignoré", "erreur"}
        and memory_present
    ):
        try:
            from scripts.personal_memory.preferences_view import (
                format_preferences_status,
                preferences_status,
            )

            print(
                "  etat : "
                + format_preferences_status(preferences_status(pref_path.parent))
            )
        except Exception as exc:
            print(f"  etat illisible : {exc}")
    elif pref_state == "erreur":
        print("  etat : erreur")
    if pref_warning:
        print(f"  {pref_warning}")
    print("  verifier : kilo --print-logs --log-level DEBUG (le chemin doit apparaitre)")
    report_lines = (
        reasoning_notes + limit_notes + compaction_notes + context_report(merged)
    )
    if report_lines:
        print("compaction :")
        for line in report_lines:
            print(f"  {line}")
    prov_lines = url_notes + provider_report(merged)
    if prov_lines:
        print("providers :")
        for line in prov_lines:
            print(f"  {line}")
    kept = sorted(set(existing or {}) - set(config))
    if kept:
        print(f"tes reglages conserves : {', '.join(kept)}")
    if system_notes:
        print("agents systeme retablis :")
        for note in system_notes:
            print(f"  - {note}")
    if repaired:
        print("commandes perso incompletes, stub ajoute :")
        for note in repaired:
            print(f"  - {note}")
    newer = [item for item in tolerated if "Kilo plus recent" in item]
    if newer:
        print("cles Kilo plus recentes conservees (hors schema fige) :")
        for item in newer[:12]:
            print(f"  - {item}")
    for path in install_plugins(root):
        print(f"plugin : {path}")
    tui_written = install_tui(root)
    if tui_written:
        print(f"tui : {tui_written}")
    return 0


# Raccourcis que le TUI doit lire comme collage presse-papiers. Defaut Kilo :
# seulement ctrl+v. Windows Terminal intercepte ctrl+v, ctrl+shift+v et
# shift+insert pour coller du texte dans le PTY ; le TUI ne les voit pas, et
# le collage par sequence ne remplit pas l'invite. On les rebind vers
# input_paste (lecture clipboard). alt+v n'est pas vole par le terminal.
TUI_PASTE_KEYS = ("ctrl+v", "ctrl+shift+v", "shift+insert", "alt+v")


def tui_config_path(root: Path) -> Path:
    jsonc = root / "tui.jsonc"
    json_ = root / "tui.json"
    if jsonc.is_file():
        return jsonc
    if json_.is_file():
        return json_
    return jsonc


def _paste_keys_from_value(value: Any) -> list[str]:
    if value is None or value is False:
        return []
    if isinstance(value, str):
        return [
            part.strip().lower()
            for part in value.split(",")
            if part.strip() and part.strip().lower() not in {"none", "false"}
        ]
    if isinstance(value, list):
        keys: list[str] = []
        for item in value:
            keys.extend(_paste_keys_from_value(item))
        return keys
    if isinstance(value, dict):
        return _paste_keys_from_value(value.get("key"))
    return []


def canonical_paste_binding(existing: Any) -> str:
    seen: set[str] = set()
    ordered: list[str] = []
    for key in _paste_keys_from_value(existing) + list(TUI_PASTE_KEYS):
        if key in seen:
            continue
        seen.add(key)
        ordered.append(key)
    return ",".join(ordered)


def install_tui(root: Path) -> Path | None:
    """Ajoute les raccourcis de collage Windows dans tui.jsonc, sans retirer
    les autres keybinds deja presentes."""
    path = tui_config_path(root)
    existing = read_jsonc(path) if path.is_file() else {}
    if not isinstance(existing, dict):
        existing = {}
    keybinds = existing.get("keybinds")
    if not isinstance(keybinds, dict):
        keybinds = {}
        existing = dict(existing)
        existing["keybinds"] = keybinds
    new_bind = canonical_paste_binding(keybinds.get("input_paste"))
    if keybinds.get("input_paste") == new_bind:
        return None
    root.mkdir(parents=True, exist_ok=True)
    if path.is_file():
        backup(path)
    keybinds["input_paste"] = new_bind
    existing["keybinds"] = keybinds
    path.write_text(
        json.dumps(existing, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    return path


def install_plugins(root: Path) -> list[Path]:
    """Copie config/kilo-plugin/*.{ts,mjs} dans <root>/plugin/ si le contenu a change."""
    if not PLUGINS_DIR.is_dir():
        return []
    dest_dir = root / "plugin"
    written = []
    sources = sorted(
        p
        for p in PLUGINS_DIR.iterdir()
        if p.suffix == ".ts"
        or (p.suffix == ".mjs" and not p.name.endswith(".test.mjs"))
    )
    for source in sources:
        dest = dest_dir / source.name
        data = source.read_bytes()
        if dest.is_file() and dest.read_bytes() == data:
            continue
        dest_dir.mkdir(parents=True, exist_ok=True)
        dest.write_bytes(data)
        written.append(dest)
    return written


def apply_legacy(root: Path) -> int:
    root.mkdir(parents=True, exist_ok=True)
    subs = substitutions()
    fragment = json.loads(
        strip_jsonc(
            (HOME / "config" / "mcp.json").read_text(encoding="utf-8")
        ).replace("{{PYTHON}}", subs["{{PYTHON}}"]).replace(
            "{{AGENT_LAB_HOME}}", subs["{{AGENT_LAB_HOME}}"]
        )
    )
    fragment.pop("//", None)
    target = root / "settings" / "mcp_settings.json"
    target.parent.mkdir(parents=True, exist_ok=True)
    existing = read_jsonc(target) if target.is_file() else None
    saved = backup(target)
    if saved:
        print(f"sauvegarde : {saved}")
    if isinstance(existing, dict) and isinstance(existing.get("mcpServers"), dict):
        existing["mcpServers"].update(fragment["mcpServers"])
        retire_legacy_mcp_server(existing, "mcpServers")
        payload = existing
        print(f"serveur {MCP_SERVER} fusionne dans la config MCP existante")
    else:
        payload = fragment
        retire_legacy_mcp_server(payload, "mcpServers")
    target.write_text(
        json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    print(f"ecrit : {target}")
    print(
        f"\nModes a fusionner a la main : {HOME / 'config' / 'modes.legacy.yaml'}\n"
        "Limite structurelle de ce dialecte : fileRegex controle l'ECRITURE, pas\n"
        "la LECTURE. Le verrou n.0 n'y est donc pas exprimable, et le test\n"
        "d'acceptation n.2 echouera. C'est normal : compense par AGENTS.md et\n"
        "par les autres tests."
    )
    return 0


# --------------------------------------------------------------------------- #
# CLI
# --------------------------------------------------------------------------- #
def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="detect_kilo.py", description=__doc__)
    ap.add_argument("--apply", action="store_true", help="ecrire la configuration")
    ap.add_argument("--build", action="store_true", help="construire et valider seulement")
    ap.add_argument("--out", help="repertoire de sortie pour --build (bac a sable)")
    ap.add_argument(
        "--dialect", choices=("auto", "v7", "legacy"), default="auto",
        help="forcer le dialecte au lieu de le detecter",
    )
    ap.add_argument("--force", action="store_true", help="autoriser l'ecrasement")
    ap.add_argument("--json", action="store_true", help="rapport machine")
    args = ap.parse_args(argv)

    report = inspect()
    dialect, confidence, clues = decide(report)
    if args.dialect != "auto":
        dialect, confidence = args.dialect, 3
        clues.append(f"dialecte force par --dialect {args.dialect}")

    if args.json:
        print(json.dumps(
            {
                "tool": f"detect_kilo.py {VERSION}",
                "agent_lab_home": str(HOME),
                "dialect": dialect,
                "confidence": confidence,
                "clues": clues,
                **report,
            },
            ensure_ascii=False, indent=2,
        ))
    else:
        print(f"detect_kilo {VERSION} - AGENT_LAB_HOME = {HOME}")
        print(f"systeme : {platform.system()} {platform.release()}\n")
        if not report["roots"]:
            print("Aucun emplacement de configuration Kilo trouve. Examines :")
            for label, root in candidate_roots():
                print(f"  - {label} : {root}")
            print(
                "\nLance Kilo Code une fois, configure UN provider par "
                "l'interface, puis relance ce script."
            )
            return 3
        print("Emplacements trouves :")
        for entry in report["roots"]:
            print(f"  [{entry['label']}] {entry['path']}")
            if entry["files"]:
                print(f"      fichiers : {', '.join(entry['files'])}")
            if entry["keys"]:
                print(f"      cles     : {', '.join(entry['keys'][:12])}")
            if entry["agent_dirs"]:
                print(f"      agents   : {entry['agent_dirs']}")
        print(f"\nDialecte retenu : {dialect} (confiance {confidence}/3)")
        for clue in clues:
            print(f"  indice : {clue}")
        if dialect == "inconnu":
            print(
                "\nIndecis. Verifie a la main, en 30 secondes :\n"
                "  1. kilo.jsonc contient-il 'permission' / 'provider' (v7) "
                "ou 'mcpServers' / 'customModes' (herite) ?\n"
                "  2. le panneau lateral dit-il 'Agents' (v7) ou 'Modes' (herite) ?\n"
                "Puis relance avec --dialect v7 ou --dialect legacy."
            )
            return 1

    if not (args.apply or args.build):
        if dialect == "v7":
            try:
                cfg_path = target_root(report, dialect) / "kilo.jsonc"
                merged_diag = read_jsonc(cfg_path)
                if merged_diag:
                    print("\ncompaction :")
                    for line in context_report(merged_diag):
                        print(f"  {line}")
                    print("providers :")
                    for line in provider_report(merged_diag):
                        print(f"  {line}")
            except Exception:
                pass
            print("\npreferences :")
            for line in memory_preferences_diag_lines():
                print(f"  {line}")
        print("\nDiagnostic seul. --build pour construire, --apply pour ecrire.")
        return 0

    if dialect == "legacy":
        if args.build:
            print("\nDialecte herite : rien a construire, la config MCP est statique.")
            return 0
        return apply_legacy(target_root(report, dialect))

    config, todo = build_config()
    blocking, tolerated = validate(config)
    print(f"\nConfiguration construite : {len(config.get('agent', {}))} agents, "
          f"{len(config.get('command', {}))} commandes, "
          f"{len(config.get('mcp', {}))} serveur(s) MCP")
    if blocking:
        print("INVALIDE au regard du schema officiel :")
        for problem in blocking[:10]:
            print("  -", problem)
        return 1
    print("Validee contre config/kilo.schema.json : conforme sur la forme.")
    if tolerated:
        print(
            f"({len(tolerated)} avertissement(s) de catalogue de modeles, "
            "attendus avec un gateway prive)"
        )
    if todo:
        print("\nA RENSEIGNER avant usage reel (personne ne peut les deviner) :")
        for item in sorted(set(todo)):
            print(f"  - {item}")

    if args.build:
        out = Path(args.out) if args.out else HOME / "config" / "build"
        out.mkdir(parents=True, exist_ok=True)
        target = out / "kilo.jsonc"
        target.write_text(dump_kilo_jsonc(config), encoding="utf-8")
        print(f"\necrit (bac a sable, rien d'installe) : {target}")
        return 0

    return apply_v7(config, target_root(report, dialect), args.force)


if __name__ == "__main__":
    sys.exit(main())
