#!/usr/bin/env python3
"""Regénère tests/fixtures/kilo_effective_7a2cf83.json depuis un worktree git.

Usage :
  git worktree add ../agent-lab-7a2cf83 7a2cf83
  python3 scripts/regenerate_kilo_effective_fixture.py ../agent-lab-7a2cf83

Le worktree fournit detect_kilo.build_config() à l'état 7a2cf83 ; l'évaluateur
Kilo (kilo_effective_snapshot) vient du dépôt courant (config/detect_kilo.py).
"""
from __future__ import annotations

import argparse
import importlib.util
import json
import os
import sys
from pathlib import Path
from types import ModuleType

REPO = Path(__file__).resolve().parent.parent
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


def _load_detect_kilo(module_name: str, repo_root: Path) -> ModuleType:
    path = repo_root / "config" / "detect_kilo.py"
    if not path.is_file():
        raise FileNotFoundError(path)
    spec = importlib.util.spec_from_file_location(module_name, path)
    if spec is None or spec.loader is None:
        raise ImportError(f"impossible de charger {path}")
    mod = importlib.util.module_from_spec(spec)
    sys.modules[module_name] = mod
    config_dir = str(repo_root / "config")
    if config_dir not in sys.path:
        sys.path.insert(0, config_dir)
    spec.loader.exec_module(mod)
    return mod


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "worktree",
        type=Path,
        help="Chemin du worktree git (commit 7a2cf83)",
    )
    args = parser.parse_args()
    worktree = args.worktree.resolve()
    if not (worktree / "config" / "detect_kilo.py").is_file():
        print(f"Worktree invalide : {worktree}", file=sys.stderr)
        return 1

    dk_eval = _load_detect_kilo("detect_kilo_eval", REPO)
    dk_wt = _load_detect_kilo("detect_kilo_wt", worktree)
    dk_wt.HOME = worktree
    dk_wt.AGENTS_DIR = worktree / "agents"

    os.environ["LAB_SINGLE_AGENT"] = "0"
    os.environ["LAB_WEB"] = "0"
    os.environ["MODEL_GROK"] = "xai/x"
    config, _ = dk_wt.build_config()
    snap = dk_eval.kilo_effective_snapshot(config, AGENTS, PROBES)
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
