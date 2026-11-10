#!/usr/bin/env python3
"""Client minimal hors Kilo — export / import / validate / dry-run (M1)."""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

_HOME = Path(__file__).resolve().parent.parent
if str(_HOME) not in sys.path:
    sys.path.insert(0, str(_HOME))

from scripts.personal_memory.engine import PersonalMemoryProfile  # noqa: E402
from scripts.personal_memory.export_import import export_minimal, import_preview  # noqa: E402
from scripts.personal_memory.paths import MemoryError  # noqa: E402
from scripts.personal_memory.validate import validate_document  # noqa: E402


def cmd_export(root: Path, dest: Path) -> int:
    export_minimal(root, dest)
    print(dest)
    return 0


def cmd_validate(root: Path) -> int:
    path = root / "memory.json"
    raw = path.read_bytes()
    doc = json.loads(raw.decode("utf-8"))
    validate_document(doc, raw_bytes=len(raw))
    print("OK")
    return 0


def cmd_dry_run(src: Path, profile_root: Path) -> int:
    if not profile_root.joinpath("memory.json").is_file():
        doc = {"schema_version": 1, "profile_id": "x", "revision": 0, "updated_at": "2020-01-01T00:00:00+00:00", "entries": [], "deleted_ids": []}
    else:
        doc = json.loads(profile_root.joinpath("memory.json").read_text(encoding="utf-8"))
    preview = import_preview(src, doc)
    print(json.dumps(preview, ensure_ascii=False, indent=2))
    return 0


def cmd_import_prepare(profile_root: Path, src: Path) -> int:
    p = PersonalMemoryProfile(profile_root)
    rid = p.import_bundle(src)
    print(rid)
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description="Client mémoire personnelle M1")
    sub = parser.add_subparsers(dest="command", required=True)
    ex = sub.add_parser("export")
    ex.add_argument("profile_root", type=Path)
    ex.add_argument("dest", type=Path)
    val = sub.add_parser("validate")
    val.add_argument("profile_root", type=Path)
    dr = sub.add_parser("dry-run")
    dr.add_argument("src_bundle", type=Path)
    dr.add_argument("profile_root", type=Path)
    imp = sub.add_parser("import-prepare")
    imp.add_argument("profile_root", type=Path)
    imp.add_argument("src_bundle", type=Path)
    args = parser.parse_args()
    try:
        if args.command == "export":
            return cmd_export(args.profile_root, args.dest)
        if args.command == "validate":
            return cmd_validate(args.profile_root)
        if args.command == "dry-run":
            return cmd_dry_run(args.src_bundle, args.profile_root)
        if args.command == "import-prepare":
            return cmd_import_prepare(args.profile_root, args.src_bundle)
    except MemoryError as exc:
        print(f"ECHEC : {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
