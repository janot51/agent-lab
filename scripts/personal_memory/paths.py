from __future__ import annotations

import os
from pathlib import Path

from scripts.personal_memory.constants import MEMORY_FILENAME


class MemoryError(Exception):
    """Erreur noyau mémoire."""


def repo_home() -> Path:
    return Path(__file__).resolve().parent.parent.parent


def assert_profile_root_allowed(root: Path) -> None:
    root = root.resolve()
    home = repo_home().resolve()
    if home in root.parents or root == home:
        if " " in root.name:
            raise MemoryError(
                "racine profil interdite : sous le dépôt agent-lab "
                "(l'argument ressemble à une phrase : declare <profile_id>, "
                "ex. person-demo-vivian, puis saisir la phrase au clavier)"
            )
        raise MemoryError("racine profil interdite : sous le dépôt agent-lab")
    lab_home = os.environ.get("AGENT_LAB_HOME", "").strip()
    if lab_home:
        lab = Path(lab_home).expanduser().resolve()
        if lab in root.parents or root == lab:
            raise MemoryError("racine profil interdite : sous AGENT_LAB_HOME")
    if (root / "NOTES.md").is_file() and (root / "sources").is_dir():
        raise MemoryError("racine profil interdite : ressemble à une affaire")
    if (root / MEMORY_FILENAME).is_file():
        return
    root.mkdir(parents=True, exist_ok=True)
