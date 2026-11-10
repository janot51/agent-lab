#!/usr/bin/env python3
"""
MCP mémoire personnelle — séparé de agent_lab_doc (aucun case_dir).

Mutations persistantes : uniquement via personal_memory_control.py --apply.
Ce serveur n'expose pas memory_apply_review.
"""
from __future__ import annotations

import json
import os
import sys
from pathlib import Path
from typing import Any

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

# Kilo lance le serveur dans la racine du workspace (voir config/kilo.base.jsonc).
if not os.environ.get("AGENT_LAB_MEMORY_PROJECT_ROOT", "").strip():
    os.environ["AGENT_LAB_MEMORY_PROJECT_ROOT"] = str(Path.cwd().resolve())

from scripts.personal_memory.constants import MAX_CONTEXT_ENTRIES, MEMORY_MCP_TOOL_NAMES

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


def _fail_exception(exc: BaseException) -> str:
    from scripts.personal_memory.errors import CodedMemoryError

    if isinstance(exc, CodedMemoryError):
        return _fail(str(exc))
    return _fail(str(exc))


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


def _affair_names_fields() -> dict[str, Any]:
    from scripts.personal_memory.affair_registry import affair_names_diagnostic

    return affair_names_diagnostic().as_dict()


def _normalize_origin_actor(actor: str) -> str:
    a = (actor or "eliza").strip().casefold()
    if a in {"chef"}:
        return "chef"
    if a in {"user", "utilisateur", "vivian"}:
        return "user"
    return "eliza"


def _entry_from_scalars(
    kind: str,
    statement: str,
    entry_id: str,
    domain: str,
    context_summary: str,
    *,
    origin_mode: str,
    origin_actor: str,
    source_sentence: str,
) -> dict[str, Any]:
    from scripts.personal_memory.ids import entry_id_for_candidate, source_fingerprint
    from scripts.personal_memory.store import utc_now

    now = utc_now()
    stmt = statement.strip()
    eid = entry_id_for_candidate(kind, stmt, entry_id)
    actor = _normalize_origin_actor(origin_actor)
    if actor not in {"eliza", "chef"}:
        fallback = os.environ.get("AGENT_LAB_MEMORY_AGENT", "eliza").strip().casefold()
        actor = fallback if fallback in {"eliza", "chef"} else "eliza"
    # origin_mode MCP non honoré (y compris « declared ») : seul un flux hors MCP
    # peut poser actor=user et mode=declared.
    mode = "observed"
    del origin_mode
    evidence: list[dict[str, Any]] = [
        {
            "summary": "proposition agent MCP",
            "assistance": actor if actor in {"eliza", "chef"} else "eliza",
            "independent_of_memory_reuse": True,
        }
    ]
    src = (source_sentence or "").strip()
    if src:
        evidence.append(
            {
                "summary": "empreinte source affaire (pas le texte)",
                "assistance": actor if actor in {"eliza", "chef"} else "eliza",
                "independent_of_memory_reuse": False,
                "source": source_fingerprint(src),
            }
        )
    return {
        "id": eid,
        "kind": kind,
        "statement": stmt,
        "origin": {"mode": mode, "actor": actor, "event_ref": "event-demo-mcp"},
        "epistemic": {"state": "hypothesis", "reason": "proposition agent"},
        "created_at": now,
        "updated_at": now,
        "domain": domain.strip() or "demo",
        "context_summary": context_summary.strip() or "contexte démo",
        "uncertainty": "medium",
        "links": [],
        "review_after": "2026-12-01",
        "revisions": [],
        "evidence": evidence,
    }


def _candidate_preview(entry: dict[str, Any], *, access_granted: bool) -> dict[str, Any]:
    keys = ("id", "kind", "statement", "domain") if access_granted else ("id", "kind", "domain")
    out: dict[str, Any] = {}
    for key in keys:
        if key in entry:
            out[key] = entry[key]
    return out


def _operation_public(op: dict[str, Any], *, access_granted: bool) -> dict[str, Any]:
    if access_granted:
        return op
    out: dict[str, Any] = {}
    if "op" in op:
        out["op"] = op["op"]
    if "id" in op:
        out["id"] = op["id"]
    if "entry_id" in op:
        out["entry_id"] = op["entry_id"]
    elif "id" in op and op.get("op") in {"update", "delete"}:
        out["entry_id"] = op["id"]
    if "kind" in op:
        out["kind"] = op["kind"]
    entry = op.get("entry")
    if isinstance(entry, dict):
        if "entry_id" not in out and "id" in entry:
            out["entry_id"] = entry["id"]
        if "kind" not in out and "kind" in entry:
            out["kind"] = entry["kind"]
    return out


def _pending_for_status(
    prof: Any, revision: int | None, *, access_granted: bool
) -> list[dict[str, Any]]:
    from scripts.personal_memory.review import ReviewStore

    rows: list[dict[str, Any]] = []
    for item in ReviewStore(prof.root).list_pending(current_revision=revision):
        rows.append(
            {
                "review_id": item["review_id"],
                "digest_prefix": item["digest"][:8],
                "expires_at": item["expires_at"],
                "expected_revision": item["expected_revision"],
                "expired": item["expired"],
                "stale": item["stale"],
                "actionable": not item["expired"] and not item["stale"],
                "confirmed": item["confirmed"],
                "operations": [
                    _operation_public(o, access_granted=access_granted)
                    for o in item["operations"]
                ],
            }
        )
    return rows


TOPIC_EMPTY_HINT = (
    "topic_code est une aiguille dans statement/domain/context_summary ; "
    "chaîne vide = tout le profil autorisé"
)

STATUS_HINT_GRANTED = (
    "entry_previews est le profil persisté : répondre avec ces statements. "
    "pending_ignored compte les revues expirées ou stale : une ligne au plus, "
    "ce n'est pas la mémoire. memory_status seulement si pending_actionable > 0. "
    "memory_context seulement pour filtrer."
)
STATUS_HINT_LOCKED = "memory_grant_read_access pour remplir entry_previews"


def _visible_entries(doc: dict[str, Any]) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    for entry in doc.get("entries") or []:
        state = (entry.get("epistemic") or {}).get("state")
        if state in {"contested", "obsolete"}:
            continue
        if (entry.get("retention") or {}).get("authorization") != "authorized":
            continue
        rows.append(entry)
    rows.sort(key=lambda item: item.get("updated_at", ""), reverse=True)
    return rows


def _profile_view(prof: Any) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    """Compteurs et previews. Les statements persistés n'apparaissent qu'après grant."""
    revision = None
    profile_id = None
    visible: list[dict[str, Any]] = []
    try:
        doc = prof.load()
        profile_id = doc.get("profile_id")
        revision = doc.get("revision")
        visible = _visible_entries(doc)
    except Exception:
        pass
    granted = bool(prof.access_granted)
    pending = _pending_for_status(prof, revision, access_granted=granted)
    previews = (
        [_candidate_preview(entry, access_granted=True) for entry in visible[:MAX_CONTEXT_ENTRIES]]
        if granted
        else []
    )
    view: dict[str, Any] = {
        "profile_id": profile_id,
        "profile_entries_total": len(visible),
        "entry_previews": previews,
        "pending_actionable": sum(1 for row in pending if row["actionable"]),
        "pending_ignored": sum(1 for row in pending if not row["actionable"]),
    }
    if granted and len(visible) > MAX_CONTEXT_ENTRIES:
        view["entry_previews_truncated"] = True
    if granted:
        view["hint"] = STATUS_HINT_GRANTED
    elif visible:
        view["hint"] = STATUS_HINT_LOCKED
    return view, pending


@server.tool(
    description=(
        "État mémoire. Après memory_grant_read_access, entry_previews est le "
        "profil persisté. pending_reviews : revues non consommées ; "
        "actionable false = expirée ou stale, ce n'est pas la mémoire. "
        "candidate_previews : candidats volatils en RAM."
    ),
)
def memory_status() -> str:
    if _active is None:
        return json.dumps(
            {
                "enabled": False,
                "profile_id": None,
                "access_granted": False,
                "profile_entries_total": 0,
                "entry_previews": [],
                "pending_actionable": 0,
                "pending_ignored": 0,
                "candidates": 0,
                "candidate_previews": [],
                "pending_reviews": [],
                **_affair_names_fields(),
            },
            ensure_ascii=False,
        )
    view, pending = _profile_view(_active)
    return json.dumps(
        {
            "enabled": bool(_active.enabled),
            "access_granted": bool(_active.access_granted),
            "session_new_chars": _active._session_new_chars,
            "candidates": len(_active._candidates),
            "candidate_previews": [
                _candidate_preview(c, access_granted=bool(_active.access_granted))
                for c in _active._candidates
            ],
            "pending_reviews": pending,
            **view,
            **_affair_names_fields(),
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
        {
            "enabled": True,
            "profile_id": doc["profile_id"],
            "root": str(root),
            **_affair_names_fields(),
        },
        ensure_ascii=False,
    )


@server.tool(
    description=(
        "Accorde la lecture et renvoie le profil : entry_previews (statements "
        "persistés), profile_entries_total, pending_actionable, pending_ignored. "
        "Répondre avec entry_previews. Une revue ignored n'est pas la mémoire."
    ),
)
def memory_grant_read_access() -> str:
    prof, err = _require_profile()
    if err:
        return err
    prof.grant_access()
    view, _pending = _profile_view(prof)
    view["access_granted"] = True
    return json.dumps(view, ensure_ascii=False)


@server.tool(
    description=(
        "Fragments mémoire. topic_code = aiguille de texte dans "
        "statement/domain/context_summary (pas une liste fermée) ; "
        "chaîne vide = tout le profil autorisé. purpose_code liste fermée : "
        "read, preference, observation, recall. Réponse objet "
        "(entries, profile_entries_total, matched), jamais une liste nue. "
        "Requiert grant_read_access."
    ),
)
def memory_context(
    topic_code: str = "",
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
        doc = prof.load()
        rows = prof.read_context(topic_code, purpose_code, max_chars=limit)
    except Exception as exc:
        return _fail(str(exc))
    total = len(_visible_entries(doc))
    payload: dict[str, Any] = {
        "entries": rows,
        "topic_code": topic_code,
        "purpose_code": purpose_code,
        "profile_entries_total": total,
        "matched": len(rows),
    }
    if not rows and total > 0:
        payload["hint"] = TOPIC_EMPTY_HINT
    elif not rows and total == 0:
        payload["hint"] = (
            "profil sans entrée persistée ; voir memory_status.candidate_previews "
            "et pending_reviews"
        )
    return json.dumps(payload, ensure_ascii=False)


@server.tool(
    description="Propose un candidat volatil (sans persistance). kind=preference|observation.",
)
def memory_propose(
    kind: str,
    statement: str,
    entry_id: str = "",
    domain: str = "",
    context_summary: str = "",
    origin_mode: str = "observed",
    origin_actor: str = "",
    source_sentence: str = "",
) -> str:
    prof, err = _require_profile()
    if err:
        return err
    actor = origin_actor.strip() or os.environ.get("AGENT_LAB_MEMORY_AGENT", "eliza")
    try:
        entry = _entry_from_scalars(
            kind,
            statement,
            entry_id,
            domain,
            context_summary,
            origin_mode=origin_mode,
            origin_actor=actor,
            source_sentence=source_sentence,
        )
        cand = prof.propose_candidate(
            entry,
            source_sentence=(source_sentence or "").strip() or None,
            via_mcp=True,
        )
    except Exception as exc:
        return _fail_exception(exc)
    return json.dumps(
        {
            "candidate_id": cand["id"],
            "volatile": True,
            "origin": cand.get("origin"),
        },
        ensure_ascii=False,
    )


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
                "Appliquer depuis la racine du dépôt, hors MCP : "
                f'python scripts/personal_memory_control.py "{prof.root}" '
                f"{rid} --apply"
            ),
        },
        ensure_ascii=False,
    )


@server.tool(description="Prépare une revue d'oubli (sans apply).")
def memory_forget_prepare(entry_id: str) -> str:
    prof, err = _require_profile()
    if err:
        return err
    if not prof.access_granted:
        return _fail("accès non autorisé explicitement : memory_grant_read_access d'abord")
    try:
        rid = prof.forget_entry_prepare(entry_id.strip())
    except Exception as exc:
        return _fail_exception(exc)
    payload: dict[str, Any] = {
        "review_id": rid,
        "op": "delete",
        "entry_id": entry_id.strip(),
        "apply_hint": (
            "Le texte oublié n'est affiché que dans personal_memory_control.py après accord."
        ),
    }
    return json.dumps(payload, ensure_ascii=False)


def tool_count() -> int:
    return len(MEMORY_TOOL_NAMES)


def _warn_affair_names_at_startup() -> None:
    """Avertit sur stderr si aucun nom d'affaire n'est résolu (pas d'échec silencieux)."""
    from scripts.personal_memory.affair_registry import affair_names_diagnostic

    diag = affair_names_diagnostic()
    if diag.warning:
        print(diag.warning, file=sys.stderr)


if __name__ == "__main__":
    _warn_affair_names_at_startup()
    server.run("stdio")
