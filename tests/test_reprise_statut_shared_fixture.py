"""Cas Statut partagés Python / Node (tests/fixtures/reprise_statut_cases.json)."""
from __future__ import annotations

import json
from pathlib import Path

from conftest import HOME

from test_reprise import load_reprise_module, make_case

FIXTURE = Path(__file__).resolve().parent / "fixtures" / "reprise_statut_cases.json"


def load_cases():
    return json.loads(FIXTURE.read_text(encoding="utf-8"))


def write_body(case, nom: str, body: str) -> None:
    rep = case / "output" / "reprise"
    rep.mkdir(parents=True, exist_ok=True)
    (rep / f"{nom}.md").write_text(body, encoding="utf-8")


def test_reprise_statut_shared_cases_python(tmp_path):
    mod = load_reprise_module()
    for row in load_cases():
        case = make_case(tmp_path / row["id"])
        write_body(case, "x", row["body"])
        r = mod.collect(case)[0]
        assert mod.in_progress(r) == row["en_cours"], row["id"]
