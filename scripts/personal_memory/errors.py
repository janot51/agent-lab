from __future__ import annotations

from scripts.personal_memory.paths import MemoryError


class CodedMemoryError(MemoryError):
    """Erreur mémoire avec code stable (parseable par tests et contrôleur)."""

    def __init__(self, code: str, message: str) -> None:
        self.code = code
        super().__init__(f"{code}: {message}")
