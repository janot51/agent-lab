#!/usr/bin/env python3
"""
MCP mémoire personnelle — séparé de agent_lab_doc (aucun case_dir).

Mutations persistantes : uniquement via personal_memory_control.py --apply.
Ce serveur n'expose pas memory_apply_review.
"""
from __future__ import annotations

import json
import os
import re
import sys
from pathlib import Path
from typing import Any

_AFFAIR_LEAK = re.compile(
    r"(extracts/|sources/|NOTES\.md|output/|AGENTS\.md|\.\./|\\\\|#page:)",
    re.I,
)

try:
    from mcp.server import MCPServer
except ImportError:  # pragma: no cover
    try:
        from mcp.server.fastmcp import FastMCP as MCPServer
    except ImportError:

        class MCPServer:  # type: ignore[no-redef]
            """Substitut tests CI sans paquet mcp installé."""

            def __init__(self, name: str, instructions: str = ""):
                self.name = name
                self.instructions = instructions

            def tool(self, *args, **kwargs):
                def decorate(fn):
                    return fn

                if args and callable(args[0]):
                    return args[0]
                return decorate

            def run(self, transport: str) -> None:
                print(
                    "Le paquet 'mcp' est absent. Installer : pip install 'mcp>=1.9'",
                    file=sys.stderr,
                )
                raise SystemExit(4)

HOME = Path(os.environ.get("AGENT_LAB_HOME") or Path(__file__).resolve().parent.parent)
if str(HOME) not in sys.path:
    sys.path.insert(0, str(HOME))

from scripts.personal_memory.constants import MEMORY_MCP_TOOL_NAMES

# Comptage harness test_memory_mcp_tool_count
MEMORY_TOOL_NAMES = MEMORY_MCP_TOOL_NAMES

server = MCPServer(
    name="memoire",
    instructions=(
        "Mémoire personnelle hors affaire. Accès lecture après memory_grant_read_access. "
        "Persistance uniquement via revue + contrôleur humain local (pas d'apply ici). "
        "Ne jamais recopier verbatim une affaire dans le profil sans revue."
    ),
)

_active: Any | None = None


def reset_state_for_tests() -> None:
    global _active
    _active = None


def _fail(msg: str) -> str:
    return f"ECHEC mémoire. {msg}"


def _reject_affair_paths(*parts: str) -> str | None:
    for part in parts:
        text = (part or "").strip()
        if text and _AFFAIR_LEAK.search(text):
            return _fail("contenu ou chemin d'affaire interdit")
    return None


def _require_profile():
    from scripts.personal_memory.engine import PersonalMemoryProfile
    from scripts.personal_memory.paths import MemoryError

    if _active is None:
        return None, _fail("profil non initialisé : memory_set_profile d'abord")
    if not isinstance(_active, PersonalMemoryProfile):
        return None, _fail("état interne invalide")
    if not _active.enabled:
        return None, _fail("mémoire désactivée (off)")
    return _active, None


def _entry_from_scalars(
    kind: str,
    statement: str,
    entry_id: str,
    domain: str,
    context_summary: str,
) -> dict[str, Any]:
    from scripts.personal_memory.store import utc_now

    now = utc_now()
    eid = entry_id.strip() or (
        f"{'pref' if kind == 'preference' else 'obs'}-"
        f"{abs(hash(statement)) % 10**8:08d}"
    )
    return {
        "id": eid,
        "kind": kind,
        "statement": statement.strip(),
        "origin": {"mode": "declared", "actor": "user", "event_ref": "event-demo-mcp"},
        "epistemic": {"state": "hypothesis", "reason": "proposition agent"},
        "created_at": now,
        "updated_at": now,
        "domain": domain.strip() or "demo",
        "context_summary": context_summary.strip() or "contexte démo",
        "uncertainty": "medium",
        "links": [],
        "review_after": "2026-12-01",
        "revisions": [],
        "evidence": [
            {
                "summary": "proposition MCP",
                "assistance": "eliza",
                "independent_of_memory_reuse": True,
            }
        ],
    }


@server.tool(
    description="État mémoire : on/off, profil, accès lecture, budget session.",
)
def memory_status() -> str:
    if _active is None:
        return json.dumps(
            {"enabled": False, "profile_id": None, "access_granted": False},
            ensure_ascii=False,
        )
    try:
        doc = _active.load()
        pid = doc.get("profile_id")
    except Exception:
        pid = None
    return json.dumps(
        {
            "enabled": bool(_active.enabled),
            "profile_id": pid,
            "access_granted": bool(_active.access_granted),
            "session_new_chars": _active._session_new_chars,
            "candidates": len(_active._candidates),
        },
        ensure_ascii=False,
    )


@server.tool(
    description=(
        "Active ou désactive un profil démo sous AGENT_LAB_MEMORY_HOME/profile_id. "
        "power=on|off."
    ),
)
def memory_set_profile(profile_id: str = "", power: str = "on") -> str:
    global _active
    power = power.strip().lower()
    if power in {"off", "0", "false", "no"}:
        if _active is not None:
            _active.deactivate()
        _active = None
        return json.dumps({"enabled": False}, ensure_ascii=False)
    if power not in {"on", "1", "true", "yes"}:
        return _fail("power doit être on ou off")
    if not profile_id.strip():
        return _fail("profile_id requis pour power=on")
    from scripts.personal_memory.engine import PersonalMemoryProfile
    from scripts.personal_memory.memory_home import profile_root_for

    try:
        root = profile_root_for(profile_id)
    except ValueError as exc:
        return _fail(str(exc))
    _active = PersonalMemoryProfile(root)
    _active.activate(profile_id)
    doc = _active.load()
    return json.dumps(
        {"enabled": True, "profile_id": doc["profile_id"], "root": str(root)},
        ensure_ascii=False,
    )


@server.tool(
    description="Accorde explicitement la lecture contexte pour cette session.",
)
def memory_grant_read_access() -> str:
    prof, err = _require_profile()
    if err:
        return err
    prof.grant_access()
    return json.dumps({"access_granted": True}, ensure_ascii=False)


@server.tool(
    description=(
        "Fragments mémoire selon topic_code et purpose_code (liste fermée). "
        "Requiert grant_read_access."
    ),
)
def memory_context(
    topic_code: str,
    purpose_code: str = "read",
    max_chars: str = "4000",
) -> str:
    prof, err = _require_profile()
    if err:
        return err
    try:
        limit = int(max_chars.strip())
    except ValueError:
        return _fail("max_chars entier requis")
    try:
        rows = prof.read_context(topic_code, purpose_code, max_chars=limit)
    except Exception as exc:
        return _fail(str(exc))
    return json.dumps(rows, ensure_ascii=False)


@server.tool(
    description="Propose un candidat volatil (sans persistance). kind=preference|observation.",
)
def memory_propose(
    kind: str,
    statement: str,
    entry_id: str = "",
    domain: str = "",
    context_summary: str = "",
) -> str:
    prof, err = _require_profile()
    if err:
        return err
    err = _reject_affair_paths(statement, domain, context_summary, entry_id)
    if err:
        return err
    entry = _entry_from_scalars(kind, statement, entry_id, domain, context_summary)
    try:
        cand = prof.propose_candidate(entry)
    except Exception as exc:
        return _fail(str(exc))
    return json.dumps({"candidate_id": cand["id"], "volatile": True}, ensure_ascii=False)


@server.tool(
    description="Crée un snapshot de revue depuis les candidats volatils.",
)
def memory_create_review() -> str:
    prof, err = _require_profile()
    if err:
        return err
    from scripts.personal_memory.review import ReviewError, ReviewStore

    try:
        rid = prof.create_review_from_candidates()
        snap = ReviewStore(prof.root).load(rid)
    except (ReviewError, Exception) as exc:
        return _fail(str(exc))
    return json.dumps(
        {
            "review_id": rid,
            "digest": snap.digest,
            "expires_at": snap.expires_at,
            "apply_hint": (
                "Appliquer : personal_memory_control.py <profil> "
                f"{rid} --apply (hors MCP)"
            ),
        },
        ensure_ascii=False,
    )


@server.tool(description="Prépare une revue d'oubli (sans apply).")
def memory_forget_prepare(entry_id: str) -> str:
    prof, err = _require_profile()
    if err:
        return err
    try:
        rid = prof.forget_entry_prepare(entry_id.strip())
    except Exception as exc:
        return _fail(str(exc))
    return json.dumps(
        {"review_id": rid, "op": "delete", "entry_id": entry_id.strip()},
        ensure_ascii=False,
    )


def tool_count() -> int:
    return len(MEMORY_TOOL_NAMES)


if __name__ == "__main__":
    server.run("stdio")
