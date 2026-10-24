"""Tests cite_render : fixtures figees et numerotation des citations."""
from __future__ import annotations

import json
import shutil
import sys
from pathlib import Path

from conftest import HOME

FIXTURE = HOME / "tests" / "fixtures" / "cite_render"


def _copy_fixture(tmp_path: Path) -> Path:
    dest = tmp_path / "affaire"
    shutil.copytree(FIXTURE, dest)
    return dest


def test_check_findings_frozen_on_fixtures(tmp_path: Path):
    case = _copy_fixture(tmp_path)
    sys.path.insert(0, str(HOME / "scripts"))
    from check_citations import check  # noqa: WPS433

    expected = json.loads((FIXTURE / "check_findings.json").read_text(encoding="utf-8"))
    for rel, want in expected.items():
        report, code, _msg = check(case, rel)
        assert code == 0, rel
        got = sorted(
            [f.as_dict() for f in report.findings],
            key=lambda x: (x["path"], x["line"], x["code"], x["value"]),
        )
        assert got == want, rel


def test_expected_json_lists_numbers_only():
    data = json.loads((FIXTURE / "expected.json").read_text(encoding="utf-8"))
    for rel, entry in data["notes"].items():
        assert isinstance(entry.get("js_scan"), bool), rel
        for cite in entry["cites"]:
            assert set(cite) == {"raw", "num", "key"}, rel
            assert cite["raw"].startswith("[") and cite["raw"].endswith("]"), rel
