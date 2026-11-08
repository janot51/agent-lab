"""Passage a l'echelle de la carte et de la FTS (PR19). Seuils provisoires.

60 affaires x 10 extraits x 20 pages. Lancer seul : pytest -m slow -s
"""
from __future__ import annotations

import json
import time
from pathlib import Path

import pytest

from test_carte_fts_v2 import make_case, page, write_extract
from conftest import run_script

CASES = 60
EXTRACTS = 10
PAGES = 20
WARM_FTS_S = 1.5
WARM_CARTE_S = 3.0


def _timed(case: Path, *args: str) -> tuple[float, str]:
    t0 = time.perf_counter()
    res = run_script("carte.py", ["--root", ".", *args], case)
    elapsed = time.perf_counter() - t0
    assert res.returncode == 0, res.stderr
    return elapsed, res.stdout


@pytest.mark.slow
def test_carte_and_fts_scale(tmp_path: Path):
    project = tmp_path / "labo"
    (project / "ref").mkdir(parents=True)
    (project / "projet.json").write_text(
        json.dumps({"roles": {"reference": ["ref"], "activites": ["activites"]}}),
        encoding="utf-8",
    )
    cases = []
    for c in range(CASES):
        case = make_case(project / "activites" / f"c{c:02d}")
        cases.append(case)
        for e in range(EXTRACTS):
            body = "".join(
                page(p, f"Essai {c} document {e} page {p}. Mesure thermique REQ-{c}-{e} "
                f"tension alimentation boitier capteur vibration {'motrare' if (c, e, p) == (42, 3, 7) else ''}")
                for p in range(1, PAGES + 1)
            )
            write_extract(case, f"extracts/doc{e}.md", body)
    here = cases[0]
    measures = {}
    measures["fts affaire a froid"], out = _timed(here, "fts", "--query", "thermique")
    assert "[extracts/doc" in out and "sur 200 resultats" in out, out[:400]
    measures["fts affaire a chaud"], _ = _timed(here, "fts", "--query", "thermique")
    measures["fts toutes a froid"], out = _timed(
        here, "fts", "--query", "motrare", "--portee", "toutes"
    )
    assert "activites/c42" in out
    measures["fts toutes a chaud"], _ = _timed(
        here, "fts", "--query", "thermique", "--portee", "toutes"
    )
    measures["carte a froid"], _ = _timed(here, "search", "--query", "thermique capteur")
    measures["carte a chaud"], out = _timed(here, "search", "--query", "thermique capteur")
    assert "c00/extracts/doc" in out or "activites/c" in out, out[:400]
    print()
    for name, value in measures.items():
        print(f"  {name:22s} {value:6.2f} s")
    assert measures["fts affaire a chaud"] < WARM_FTS_S
    assert measures["fts toutes a chaud"] < WARM_FTS_S
    assert measures["carte a chaud"] < WARM_CARTE_S
