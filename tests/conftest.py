"""Fixtures partagees : les documents de test sont fabriques une seule fois."""
from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

import pytest

# Avant tout sous-processus : une console Windows cp1252 decode mal COHÉRENT
# et refuse →. Les tests qui n'utilisent pas run_script heritent quand meme.
os.environ.setdefault("PYTHONUTF8", "1")
os.environ.setdefault("PYTHONIOENCODING", "utf-8")

HOME = Path(__file__).resolve().parent.parent
GENERATED = HOME / "tests" / "fixtures" / "generated"


@pytest.fixture(scope="session")
def sources() -> Path:
    """Documents de test, fabriques si absents."""
    src = GENERATED / "sources"
    if not (src / "table_borderless.pdf").is_file():
        subprocess.run(
            [sys.executable, str(HOME / "tests" / "fixtures" / "make_fixtures.py")],
            check=True,
            capture_output=True,
        )
    return src


@pytest.fixture(scope="session")
def extracted(sources: Path, tmp_path_factory) -> Path:
    """Une affaire extraite une fois pour toute la session."""
    case = tmp_path_factory.mktemp("affaire")
    (case / "sources").mkdir()
    for path in sources.rglob("*"):
        if path.is_file():
            target = case / "sources" / path.relative_to(sources)
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(path.read_bytes())
    run_script("extract.py", ["--in", "sources", "--out", "extracts", "--root", "."], case)
    return case


def run_script(
    name: str, args: list[str], cwd: Path, env: dict[str, str] | None = None
) -> subprocess.CompletedProcess:
    merged = {**os.environ, "PYTHONIOENCODING": "utf-8", "PYTHONUTF8": "1"}
    if env:
        merged.update(env)
    return subprocess.run(
        [sys.executable, str(HOME / "scripts" / name), *args],
        cwd=str(cwd),
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        env=merged,
    )
