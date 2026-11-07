#!/usr/bin/env python3
"""CLI : visualiseur local des traces Kilo (SQLite → HTML)."""
from __future__ import annotations

import argparse
import os
import sys
import webbrowser
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from agentlab_cli import find_case, state_dir  # noqa: E402

HOME = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(HOME / "scripts"))
import kilo_traces  # noqa: E402


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(description="Visualiseur local des traces Kilo")
    p.add_argument("--db", type=Path, help="Chemin kilo.db (sinon résolution auto)")
    p.add_argument("--session", help="Id de session")
    p.add_argument("--list", action="store_true", help="Lister les sessions")
    p.add_argument("--directory", type=Path, help="Filtrer sur le dossier d'affaire")
    p.add_argument("--limit", type=int, default=50)
    p.add_argument("--no-open", action="store_true")
    p.add_argument("--out", type=Path, help="Fichier HTML de sortie")
    p.add_argument(
        "--no-alerts",
        action="store_true",
        help="Désactiver les alertes déterministes (debug)",
    )
    p.add_argument(
        "--config",
        type=Path,
        help="kilo.jsonc pour alertes OUTIL_EN_DENY (défaut ~/.config/kilo/kilo.jsonc)",
    )
    return p


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        db_path = args.db if args.db else kilo_traces.resolve_db_path()
    except kilo_traces.TraceError as exc:
        print(exc, file=sys.stderr)
        return exc.code

    try:
        conn = kilo_traces.connect_ro(db_path)
    except kilo_traces.TraceError as exc:
        print(exc, file=sys.stderr)
        return exc.code

    try:
        kilo_traces.ensure_schema(conn)
    except kilo_traces.TraceError as exc:
        print(exc, file=sys.stderr)
        return exc.code

    directory: str | None = None
    if args.directory:
        directory = str(args.directory.resolve())
    elif case := find_case(Path.cwd()):
        directory = str(case.resolve())

    sessions = kilo_traces.list_sessions(conn, directory=directory, limit=args.limit)

    if args.list:
        for s in sessions:
            print(
                f"{s['time_updated_local']}\t{s['id']}\t{s['agent']}\t"
                f"{s['model_id']}\t{s['directory']}"
            )
        return 0

    if not sessions:
        print("Aucune session dans la base.", file=sys.stderr)
        return kilo_traces.EXIT_NO_SESSION

    session_id = args.session or sessions[0]["id"]
    config = kilo_traces.load_kilo_config(args.config)
    mcp_names = kilo_traces.mcp_tool_names(config)

    sessions_detail: dict[str, dict] = {}
    for s in sessions:
        try:
            sessions_detail[s["id"]] = kilo_traces.load_session(
                conn, s["id"], mcp_names=mcp_names
            )
        except kilo_traces.TraceError:
            continue
    if session_id not in sessions_detail:
        print(f"Session inconnue : {session_id}", file=sys.stderr)
        return kilo_traces.EXIT_NO_SESSION
    detail = sessions_detail[session_id]

    alerts: list[dict] = []
    permissions_note: str | None = None
    if not args.no_alerts:
        if config is None:
            permissions_note = "permissions non chargées — alerte OUTIL_EN_DENY ignorée"
        alert_objs = kilo_traces.detect_alerts(
            detail["events"],
            config=config,
            session_meta=detail["meta"],
        )
        alerts = [a.as_dict() for a in alert_objs]
        if alerts:
            print(f"{len(alerts)} alerte(s)", file=sys.stderr)

    html_text = kilo_traces.render_html(
        sessions,
        detail,
        sessions_detail=sessions_detail,
        alerts=alerts or None,
        permissions_note=permissions_note,
    )

    if args.out:
        out_path = args.out
    else:
        out_dir = state_dir() / "traces"
        out_dir.mkdir(parents=True, exist_ok=True)
        out_path = out_dir / f"{session_id}.html"

    out_path.write_text(html_text, encoding="utf-8")
    print(out_path)
    if not args.no_open:
        webbrowser.open(out_path.as_uri())
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
