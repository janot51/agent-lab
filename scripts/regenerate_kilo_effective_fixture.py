#!/usr/bin/env python3
"""Regénère tests/fixtures/kilo_effective_7a2cf83.json depuis le commit 7a2cf83."""
from __future__ import annotations

import json
import os
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
WORKTREE = Path("/tmp/al-7a2cf83")
COMMIT = "7a2cf83"

PROBES = (
    ("read", "Users/x/affaire/output/note.md"),
    ("edit", "Users/x/affaire/output/note.md"),
    ("bash", "python C:/Users/x/agent-lab/scripts/extract.py foo"),
    ("task", "ingest"),
    ("glob", "*"),
    ("grep", "pattern"),
    ("list", "*"),
    ("skill", "biblio"),
    ("todowrite", "*"),
    ("question", "*"),
    ("lab_doc_extract", "sources/foo.pdf"),
    ("lab_wiki_stage", "page"),
    ("lab_doc_check_citations", "output/note.md"),
)
AGENTS = ("chef", "eliza", "qa", "grok")


def main() -> int:
    if not WORKTREE.is_dir():
        print(f"Manque {WORKTREE} : git worktree add {WORKTREE} {COMMIT}", file=sys.stderr)
        return 1
    sys.path.insert(0, str(REPO / "config"))
    import detect_kilo  # noqa: WPS433

    detect_kilo.HOME = WORKTREE
    detect_kilo.AGENTS_DIR = WORKTREE / "agents"
    os.environ["LAB_SINGLE_AGENT"] = "0"
    os.environ["LAB_WEB"] = "0"
    os.environ["MODEL_GROK"] = "xai/x"
    config, _ = detect_kilo.build_config()
    snap = detect_kilo.kilo_effective_snapshot(config, AGENTS, PROBES)
    payload = {
        "source_commit": COMMIT,
        "probes": {p[0]: p[1] for p in PROBES},
        "agents": snap,
    }
    out = REPO / "tests" / "fixtures" / "kilo_effective_7a2cf83.json"
    out.write_text(json.dumps(payload, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"ecrit {out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
