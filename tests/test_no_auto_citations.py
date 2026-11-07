"""Le contrôle des citations ne doit pas être déclenché automatiquement hors /qa."""
from __future__ import annotations

import ast
import re
import sys
from pathlib import Path

import pytest
import yaml

HOME = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(HOME / "config"))

import detect_kilo  # noqa: E402

_AGENT_FRONTMATTER_RE = re.compile(r"^---\n(.*?)\n---", re.DOTALL)

ALLOWED_NEAR_CHECK = (
    "sur demande",
    "/qa",
    "`qa`",
    "explicite",
    "pas lancé",
)

SURFACE_AGENTS = ("eliza", "chef", "deliver", "ingest", "lint", "grok")
SURFACE_SKILLS = ("doc-write", "case-intake", "doc-read", "carte", "mail", "biblio")


def _iter_surfaces():
    for name in SURFACE_AGENTS:
        yield HOME / "agents" / f"{name}.md"
    for name in SURFACE_SKILLS:
        yield HOME / "skills" / name / "SKILL.md"
    yield HOME / "templates" / "AGENTS.case.md"
    config, _ = detect_kilo.build_config()
    for cmd_name, cmd in config["command"].items():
        if cmd_name == "qa":
            continue
        template = cmd.get("template") or ""
        yield f"command:{cmd_name}", template


def _lines_with_context(text: str) -> list[tuple[int, str, list[str]]]:
    lines = text.splitlines()
    out: list[tuple[int, str, list[str]]] = []
    for i, line in enumerate(lines):
        if re.search(r"check_citations", line, re.IGNORECASE):
            prev_nonempty: list[str] = []
            for j in range(i - 1, -1, -1):
                if lines[j].strip():
                    prev_nonempty.append(lines[j])
                    if len(prev_nonempty) == 2:
                        break
            out.append((i + 1, line, prev_nonempty))
    return out


def test_prompts_never_order_the_check():
    for item in _iter_surfaces():
        if isinstance(item, tuple):
            label, text = item
            path_for_msg = label
        else:
            path_for_msg = str(item.relative_to(HOME))
            text = item.read_text(encoding="utf-8")
        assert "avant tout binaire" not in text.lower(), path_for_msg
        for lineno, line, prev in _lines_with_context(text):
            window = [line] + prev
            blob = "\n".join(window).lower()
            if not any(tok.lower() in blob for tok in ALLOWED_NEAR_CHECK):
                pytest.fail(
                    f"{path_for_msg}:{lineno}: ligne sans contexte « sur demande » / /qa :\n{line}"
                )


def test_only_qa_surfaces_call_the_check():
    qa_md = (HOME / "agents" / "qa.md").read_text(encoding="utf-8")
    lab_qa = (HOME / "skills" / "lab-qa" / "SKILL.md").read_text(encoding="utf-8")
    config, _ = detect_kilo.build_config()
    qa_tpl = config["command"]["qa"]["template"]
    assert "check_citations" in qa_md
    assert "check_citations" in lab_qa
    assert "check_citations" in qa_tpl


def test_mcp_runs_the_check_only_in_its_own_tool():
    mcp_path = HOME / "mcp" / "agent_lab_doc.py"
    tree = ast.parse(mcp_path.read_text(encoding="utf-8"))
    hits: list[str] = []
    for node in ast.walk(tree):
        if isinstance(node, ast.FunctionDef) and node.name == "doc_check_citations":
            fn = node
            break
    else:
        pytest.fail("doc_check_citations introuvable")
    for node in ast.walk(tree):
        if isinstance(node, ast.Constant) and isinstance(node.value, str):
            if "check_citations.py" in node.value:
                parent = node
                for anc in ast.walk(tree):
                    pass
                hits.append(node.value)
    # Parcours plus simple : toutes les constantes dans le module
    all_hits = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Constant) and isinstance(node.value, str):
            if "check_citations.py" in node.value:
                all_hits.append(node)
    for node in all_hits:
        # doit être dans le corps de doc_check_citations
        in_fn = False
        for child in ast.walk(fn):
            if child is node:
                in_fn = True
                break
        assert in_fn, "check_citations.py hors doc_check_citations"
    for rel in ("scripts/write_office.py", "config/kilo-plugin/lab-versions.ts"):
        assert "check_citations.py" not in (HOME / rel).read_text(encoding="utf-8")


def test_no_cli_fallback_for_the_check():
    doc_write = (HOME / "skills" / "doc-write" / "SKILL.md").read_text(encoding="utf-8")
    deliver = (HOME / "agents" / "deliver.md").read_text(encoding="utf-8")
    assert "check_citations.py" not in doc_write
    assert "check_citations.py" not in deliver
    config, _ = detect_kilo.build_config()
    bash = config["agent"]["deliver"]["permission"]["bash"]
    assert not any("check_citations" in k for k in bash)


def test_deliver_surfaces_have_no_blocking_verdict():
    config, _ = detect_kilo.build_config()
    deliver_tpl = config["command"]["deliver"]["template"]
    deliver_md = (HOME / "agents" / "deliver.md").read_text(encoding="utf-8")
    doc_write = (HOME / "skills" / "doc-write" / "SKILL.md").read_text(encoding="utf-8")
    low = deliver_md.lower()
    assert "sans_valeur" not in low
    assert "sans_valeur" not in doc_write.lower()
    assert "sans_valeur" not in deliver_tpl.lower()
    assert "a reprendre" not in doc_write.lower()
    assert "à reprendre" not in doc_write.lower()
    assert "a reprendre" not in deliver_tpl.lower()
    assert "à reprendre" not in deliver_tpl.lower()
    for line in deliver_md.splitlines():
        if re.search(r"a\s*reprendre|à\s*reprendre", line, re.IGNORECASE):
            assert "aucune question bloquante" in line.lower()
