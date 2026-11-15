from __future__ import annotations

from pathlib import Path
from typing import Any


def render_markdown_view(doc: dict[str, Any], dest: Path) -> None:
    lines = [
        "# Vue mémoire (régénérable)",
        "",
        "> Ne jamais importer ce fichier. Source : memory.json uniquement.",
        "",
        f"- profile_id interne : (non affiché)",
        f"- revision : {doc.get('revision')}",
        "",
    ]
    for e in doc.get("entries", []):
        lines.append(f"## {e.get('id')}")
        lines.append(f"- kind : {e.get('kind')}")
        lines.append(f"- statement : {e.get('statement')}")
        ep = e.get("epistemic") or {}
        lines.append(f"- epistemic : {ep.get('state')}")
        lines.append("")
    dest.write_text("\n".join(lines) + "\n", encoding="utf-8")
