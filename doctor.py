#!/usr/bin/env python3
"""
agent-lab :: doctor.py  v2.0.0

Diagnostic de l'installation. C'est la piece qui rend « cloner puis installer »
realiste sur une machine ou personne ne peut venir deboguer : chaque controle en
echec affiche la commande exacte qui le repare, au lieu de laisser un agent
improviser.

Usage
-----
  python doctor.py              # controles rapides
  python doctor.py --self-test  # ajoute la suite pytest complete
  python doctor.py --json

Codes de sortie
---------------
  0 tout est operationnel | 1 au moins un controle critique en echec
"""
from __future__ import annotations

import argparse
import json
import os
import platform
import shutil
import subprocess
import sys
import urllib.error
import urllib.request
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable

HOME = Path(__file__).resolve().parent
_SCRIPTS = HOME / "scripts"
if str(_SCRIPTS) not in sys.path:
    sys.path.insert(0, str(_SCRIPTS))
from lab_env import env_value  # noqa: E402
VERSION = "2.0.0"


@dataclass
class Check:
    name: str
    ok: bool
    detail: str = ""
    fix: str = ""
    critical: bool = True

    def as_dict(self) -> dict[str, Any]:
        return {
            "name": self.name,
            "ok": self.ok,
            "detail": self.detail,
            "fix": self.fix,
            "critical": self.critical,
        }


@dataclass
class Doctor:
    checks: list[Check] = field(default_factory=list)

    def add(self, *args: Any, **kwargs: Any) -> Check:
        check = Check(*args, **kwargs)
        self.checks.append(check)
        return check

    @property
    def failed(self) -> list[Check]:
        return [c for c in self.checks if not c.ok and c.critical]


def venv_python() -> Path:
    return HOME / ".venv" / ("Scripts/python.exe" if os.name == "nt" else "bin/python")


def venv_web_python() -> Path:
    return HOME / ".venv-web" / ("Scripts/python.exe" if os.name == "nt" else "bin/python")


def venv_zotero_python() -> Path:
    return HOME / ".venv-zotero" / (
        "Scripts/python.exe" if os.name == "nt" else "bin/python"
    )


def _subprocess_output_text(stderr: Any, stdout: Any) -> str:
    """Decode stderr/stdout (bytes ou str) pour affichage doctor."""
    parts: list[str] = []
    for raw in (stderr, stdout):
        if raw is None:
            continue
        if isinstance(raw, bytes):
            parts.append(raw.decode("utf-8", errors="replace"))
        else:
            parts.append(str(raw))
    return "\n".join(parts).strip()


# --------------------------------------------------------------------------- #
# Controles
# --------------------------------------------------------------------------- #
def check_python(doc: Doctor) -> None:
    version = sys.version_info
    doc.add(
        "Python >= 3.11",
        version >= (3, 11),
        f"{platform.python_version()} ({platform.machine()})",
        fix="Installer Python 3.11 ou plus recent, puis relancer install.",
    )
    expected = venv_python()
    running = Path(sys.executable).resolve()
    doc.add(
        "Interpreteur du venv agent-lab",
        expected.is_file() and running == expected.resolve(),
        f"lance : {running}",
        fix=f'Relancer avec "{expected}" doctor.py, ou creer le venv via install.',
    )


DEPENDENCIES = (
    ("pymupdf", "moteur PDF unique"),
    ("pymupdf4llm", "PDF -> Markdown"),
    ("python_calamine", "lecture xlsx/xls/ods"),
    ("openpyxl", "ecriture xlsx"),
    ("docx", "lecture/ecriture docx"),
    ("pptx", "lecture pptx"),
    ("charset_normalizer", "detection d'encodage"),
    ("mcp", "serveur MCP"),
    ("yaml", "frontmatter des agents"),
    ("jsonschema", "validation de la config"),
    ("matplotlib", "formules display -> PNG"),
    ("playwright", "diagrammes mermaid -> PNG"),
    ("requests", "client REST wiki Confluence"),
    ("bs4", "HTML storage Confluence"),
)


def check_dependencies(doc: Doctor) -> None:
    import importlib

    missing = []
    for module, role in DEPENDENCIES:
        try:
            importlib.import_module(module)
        except Exception as exc:
            missing.append(f"{module} ({role}) : {type(exc).__name__}")
    doc.add(
        "Dependances Python",
        not missing,
        "toutes presentes" if not missing else " | ".join(missing),
        fix=f'"{venv_python()}" -m pip install -r requirements.txt',
    )


def check_pymupdf_pairing(doc: Doctor) -> None:
    """pymupdf4llm refuse de s'importer si sa version ne correspond pas
    EXACTEMENT a celle de pymupdf. C'est le piege d'installation le plus
    probable : un pip install --upgrade partiel suffit a tout casser."""
    try:
        import pymupdf
        import pymupdf4llm

        same = pymupdf.__version__ == pymupdf4llm.VERSION
        doc.add(
            "Versions pymupdf et pymupdf4llm identiques",
            same,
            f"pymupdf {pymupdf.__version__} / pymupdf4llm {pymupdf4llm.VERSION}",
            fix=(
                f'"{venv_python()}" -m pip install --force-reinstall '
                '"pymupdf==<version>" "pymupdf4llm==<meme version>"'
            ),
        )
    except Exception as exc:
        msg = str(exc)
        fix = f'"{venv_python()}" -m pip install -r requirements.txt'
        if "onnxruntime" in msg or "DLL load" in msg:
            fix = (
                f'fermer Kilo et Cursor, puis "{venv_python()}" '
                "-m pip install --force-reinstall onnxruntime"
            )
        doc.add(
            "Versions pymupdf et pymupdf4llm identiques",
            False,
            f"import impossible : {exc}",
            fix=fix,
        )


def check_onnx_models(doc: Doctor) -> None:
    """Le moteur de mise en page a besoin de ses modeles ONNX. Ils sont livres
    dans le wheel : s'ils manquent, l'installation est tronquee."""
    try:
        import pymupdf

        root = Path(pymupdf.__file__).parent / "layout" / "resources" / "onnx"
        models = sorted(root.glob("*.onnx")) if root.is_dir() else []
        size = sum(p.stat().st_size for p in models) // (1024 * 1024)
        doc.add(
            "Modeles de mise en page ONNX embarques",
            len(models) >= 5,
            f"{len(models)} modeles, {size} Mo dans {root}" if models else "absents",
            fix=f'"{venv_python()}" -m pip install --force-reinstall pymupdf pymupdf4llm',
            critical=False,
        )
    except Exception as exc:
        doc.add("Modeles de mise en page ONNX embarques", False, str(exc), critical=False)


def check_mermaid(doc: Doctor) -> None:
    js = HOME / "scripts" / "vendor" / "mermaid.min.js"
    size = js.stat().st_size if js.is_file() else 0
    doc.add(
        "mermaid.min.js vendorise",
        js.is_file() and size > 100_000,
        f"{size // 1024} Ko" if js.is_file() else "absent",
        fix="git pull, depot incomplet",
    )
    scripts = str(HOME / "scripts")
    if scripts not in sys.path:
        sys.path.insert(0, scripts)
    try:
        import write_office as wo

        channel = wo.probe_mermaid_browser()
    except Exception as exc:
        channel = None
        detail = str(exc)
    else:
        detail = channel or "aucun (msedge / chrome / chromium)"
    doc.add(
        "Navigateur Mermaid",
        bool(channel),
        detail,
        fix=f'"{venv_python()}" -m playwright install chromium   (si TLS d entreprise : $env:NODE_TLS_REJECT_UNAUTHORIZED=0)',
        critical=False,
    )


def check_vscode_cite_extension(doc: Doctor) -> None:
    if os.name != "nt":
        doc.add(
            "Extension VS Code cite",
            True,
            "hors Windows — installation manuelle si besoin",
            critical=False,
        )
        return
    ext_root = Path.home() / ".vscode" / "extensions"
    matches = sorted(ext_root.glob("agent-lab.cite-*"))
    pkg = HOME / "editors" / "vscode-cite" / "package.json"
    expected_ver = ""
    if pkg.is_file():
        try:
            expected_ver = json.loads(pkg.read_text(encoding="utf-8")).get("version", "")
        except json.JSONDecodeError:
            expected_ver = ""
    if not matches:
        doc.add(
            "Extension VS Code cite",
            False,
            "absente sous %USERPROFILE%\\.vscode\\extensions",
            fix=f'"{HOME / "install.ps1"}"   puis fermer rouvrir VS Code',
            critical=False,
        )
        return
    name = matches[-1].name
    ok = bool(expected_ver) and name == f"agent-lab.cite-{expected_ver}"
    doc.add(
        "Extension VS Code cite",
        ok,
        name if ok else f"{name} (attendu agent-lab.cite-{expected_ver or '?'})",
        fix=f'"{HOME / "install.ps1"}"   puis fermer rouvrir VS Code',
        critical=False,
    )


def check_home(doc: Doctor) -> None:
    value = os.environ.get("AGENT_LAB_HOME", "")
    ok = bool(value) and Path(value).resolve() == HOME
    setter = (
        f'setx AGENT_LAB_HOME "{HOME}"'
        if os.name == "nt"
        else f'echo \'export AGENT_LAB_HOME="{HOME}"\' >> ~/.profile'
    )
    doc.add(
        "Variable AGENT_LAB_HOME",
        ok,
        value or "non definie",
        fix=f"{setter}   puis rouvrir le terminal et VS Code",
    )


def check_scripts(doc: Doctor) -> None:
    for name in ("extract.py", "write_office.py", "case_lint.py", "wiki.py"):
        script = HOME / "scripts" / name
        if not script.is_file():
            doc.add(f"Script {name}", False, "absent", fix="git pull, depot incomplet")
            continue
        result = subprocess.run(
            [sys.executable, str(script), "--version"],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
        )
        output = (result.stdout + result.stderr).strip().splitlines()
        doc.add(
            f"Script {name}",
            result.returncode == 0,
            output[-1] if output else "aucune sortie",
            fix=f'"{venv_python()}" "{script}" --version   pour voir l\'erreur',
        )


def check_templates(doc: Doctor) -> None:
    missing = [
        name
        for name in ("AGENTS.case.md", "NOTES.case.md")
        if not (HOME / "templates" / name).is_file()
    ]
    doc.add(
        "Gabarits d'affaire",
        not missing,
        "presents" if not missing else f"manquants : {missing}",
        fix="git pull, depot incomplet",
    )
    doc.add(
        "Gabarit de styles reference.docx",
        (HOME / "templates" / "reference.docx").is_file(),
        "present" if (HOME / "templates" / "reference.docx").is_file() else "absent",
        fix=(
            "Optionnel. Deposer ton modele Word maison dans "
            f'"{HOME / "templates" / "reference.docx"}" pour que les livrables '
            "prennent la charte de la boite."
        ),
        critical=False,
    )


def check_skills_and_agents(doc: Doctor) -> None:
    skills = sorted(p.parent.name for p in (HOME / "skills").glob("*/SKILL.md"))
    doc.add(
        "Skills",
        len(skills) >= 6 and "vision" in skills,
        ", ".join(skills) or "aucune",
        fix="git pull, depot incomplet",
    )
    agents = sorted(p.stem for p in (HOME / "agents").glob("*.md"))
    doc.add(
        "Agents",
        len(agents) >= 5 and "vision" in agents,
        ", ".join(agents) or "aucun",
        fix="git pull, depot incomplet",
    )


def check_generated_config(doc: Doctor) -> None:
    sys.path.insert(0, str(HOME / "config"))
    try:
        import detect_kilo
    except Exception as exc:
        doc.add("Construction de la config Kilo", False, str(exc), fix="voir ci-dessus")
        return
    try:
        config, todo = detect_kilo.build_config()
        blocking, _ = detect_kilo.validate(config)
    except Exception as exc:
        doc.add(
            "Construction de la config Kilo",
            False,
            f"{type(exc).__name__}: {exc}",
            fix=f'"{venv_python()}" config/detect_kilo.py --build',
        )
        return
    doc.add(
        "Config Kilo conforme au schema officiel",
        not blocking,
        "conforme" if not blocking else " | ".join(blocking[:3]),
        fix=f'"{venv_python()}" config/detect_kilo.py --build   pour le detail',
    )
    visible = sorted(
        name
        for name, spec in config.get("agent", {}).items()
        if not spec.get("disable") and not spec.get("hidden")
    )
    doc.add(
        "Interrupteur LAB_SINGLE_AGENT",
        True,
        detect_kilo.env_value("LAB_SINGLE_AGENT", "1"),
        critical=False,
    )
    doc.add(
        "Agents visibles dans le menu Kilo",
        "eliza" in visible and "chef" in visible and "vision" in visible,
        ", ".join(visible) or "aucun",
        critical=False,
    )
    doc.add(
        "Model IDs et gateway renseignes",
        not todo,
        "renseignes" if not todo else "a renseigner : " + ", ".join(sorted(set(todo))),
        fix=(
            "Copier .env.example en .env, renseigner, puis relancer "
            "detect_kilo.py --apply (le .env n'est lu qu'a ce moment-la). "
            "Les Model IDs dependent de ton gateway."
        ),
        critical=False,
    )

    report = detect_kilo.inspect()
    dialect, confidence, _ = detect_kilo.decide(report)
    doc.add(
        "Dialecte de configuration Kilo detecte",
        dialect != "inconnu",
        f"{dialect} (confiance {confidence}/3)",
        fix=f'"{venv_python()}" config/detect_kilo.py   pour le diagnostic detaille',
        critical=False,
    )

    installed = False
    for entry in report["roots"]:
        target = Path(entry["path"]) / "kilo.jsonc"
        data = detect_kilo.read_jsonc(target) if target.is_file() else None
        mcp = (data or {}).get("mcp") if isinstance(data, dict) else None
        if isinstance(mcp, dict) and detect_kilo.MCP_SERVER in mcp:
            installed = True
            break
    doc.add(
        f"Serveur {detect_kilo.MCP_SERVER} declare dans Kilo",
        installed,
        "declare" if installed else "pas encore installe",
        fix=f'"{venv_python()}" config/detect_kilo.py --apply',
        critical=False,
    )


def check_lab_web(doc: Doctor) -> None:
    sys.path.insert(0, str(HOME / "config"))
    import detect_kilo

    lab_web = detect_kilo.env_value("LAB_WEB", "0")
    doc.add("Interrupteur LAB_WEB", True, lab_web, critical=False)
    config, _ = detect_kilo.build_config()
    perm = config.get("permission") or {}
    web_keys = detect_kilo.web_permission_key_names()
    allows = [key for key in web_keys if perm.get(key) == "allow"]
    agent_allows: list[str] = []
    for name, spec in (config.get("agent") or {}).items():
        if not isinstance(spec, dict):
            continue
        agent_perm = spec.get("permission") or {}
        for key in web_keys:
            if agent_perm.get(key) == "allow":
                agent_allows.append(f"{name}:{key}")
    doc.add(
        "Permissions web jamais en allow dans la config generee",
        not allows and not agent_allows,
        "conforme"
        if not allows and not agent_allows
        else "allow : " + ", ".join(allows + agent_allows[:5]),
        critical=detect_kilo.lab_web_enabled(),
    )
    mcp = config.get("mcp") or {}
    if detect_kilo.lab_web_enabled():
        scix = mcp.get(detect_kilo.MCP_SCIX) or {}
        cmd = scix.get("command") if isinstance(scix, dict) else None
        cmd_list = cmd if isinstance(cmd, list) else []
        doc.add(
            "MCP scix via launch_scix (pas npx -y)",
            bool(cmd_list)
            and "npx" not in cmd_list
            and any(str(part).endswith("launch_scix.py") for part in cmd_list),
            " ".join(str(x) for x in cmd_list) if cmd_list else "absent",
            critical=False,
        )
        papers = mcp.get(detect_kilo.MCP_PAPERS) or {}
        pcmd = papers.get("command") if isinstance(papers, dict) else None
        plist = pcmd if isinstance(pcmd, list) else []
        doc.add(
            "MCP papers via launch_papers.py",
            len(plist) >= 2 and str(plist[1]).endswith("launch_papers.py"),
            " ".join(str(x) for x in plist) if plist else "absent",
            critical=False,
        )
        token = env_value("SCIX_API_TOKEN").strip()
        doc.add(
            "SCIX_API_TOKEN (LAB_WEB=1)",
            bool(token),
            "present" if token else "absent",
            fix="setx SCIX_API_TOKEN <cle> puis rouvrir VS Code",
            critical=False,
        )
        provider = env_value("KILO_WEBSEARCH_PROVIDER").strip().lower()
        doc.add(
            "KILO_WEBSEARCH_PROVIDER = exa",
            provider == "exa",
            provider or "(vide)",
            fix="setx KILO_WEBSEARCH_PROVIDER exa puis fermer et rouvrir VS Code",
            critical=True,
        )
        home = detect_kilo.HOME
        scix_js = (
            home
            / "node_modules-web"
            / "node_modules"
            / "scix-mcp"
            / "build"
            / "index.js"
        )
        doc.add(
            "MCP scix index.js installe (node_modules-web)",
            scix_js.is_file(),
            str(scix_js) if scix_js.is_file() else "absent",
            fix=rf'"{HOME / "install.ps1"}" -InstallWeb',
            critical=False,
        )
        doc.add(
            "Node.js pour MCP scix",
            shutil.which("node") is not None,
            shutil.which("node") or "node introuvable",
            fix="Installer Node.js LTS",
            critical=False,
        )
        import subprocess

        web_py = venv_web_python()
        papers = mcp.get(detect_kilo.MCP_PAPERS) or {}
        pcmd = papers.get("command") if isinstance(papers, dict) else None
        plist = pcmd if isinstance(pcmd, list) else []
        cmd_ok = False
        if plist and web_py.is_file():
            try:
                cmd_ok = Path(plist[0]).resolve() == web_py.resolve()
            except OSError:
                cmd_ok = plist[0] == str(web_py)
        elif plist:
            cmd_ok = plist[0] == str(web_py)
        doc.add(
            "MCP papers lance le python .venv-web",
            cmd_ok,
            " ".join(str(x) for x in plist) if plist else "absent",
            fix=f'"{HOME / "install.ps1"}" -InstallWeb puis -ApplyConfig',
            critical=detect_kilo.lab_web_enabled(),
        )
        papers_ok = False
        papers_detail = "absent (.venv-web)"
        if web_py.is_file():
            try:
                proc = subprocess.run(
                    [str(web_py), "-c", "import paper_search_mcp.server"],
                    capture_output=True,
                    text=True,
                    timeout=30,
                )
                papers_ok = proc.returncode == 0
                if papers_ok:
                    papers_detail = "ok"
                else:
                    err = _subprocess_output_text(proc.stderr, proc.stdout) or "echec"
                    tail = err.splitlines()[-5:]
                    papers_detail = "\n".join(tail) if tail else err[:200]
            except subprocess.TimeoutExpired as exc:
                err = _subprocess_output_text(exc.stderr, exc.stdout)
                tail = err.splitlines()[-5:]
                papers_detail = "timeout (30s)\n" + (
                    "\n".join(tail) if tail else "(pas de stderr)"
                )
        doc.add(
            "Module paper_search_mcp (.venv-web)",
            papers_ok,
            papers_detail,
            fix=f'"{HOME / "install.ps1"}" -InstallWeb',
            critical=True,
        )
    else:
        for name in (detect_kilo.MCP_SCIX, detect_kilo.MCP_PAPERS):
            doc.add(
                f"MCP {name} absent (LAB_WEB=0)",
                name not in mcp,
                "absent" if name not in mcp else "encore declare",
                critical=False,
            )
        doc.add(
            "web_search desactive (LAB_WEB=0)",
            config.get("web_search") is False,
            str(config.get("web_search")),
            critical=False,
        )


def _mcp_list_tools(
    client_python: str | Path,
    server_command: list[str],
    *,
    env: dict[str, str] | None = None,
    cwd: str | Path | None = None,
    timeout: int = 120,
) -> list[str]:
    """Liste triee des outils MCP via stdio (leve sur echec reseau ou timeout)."""
    if not server_command:
        raise RuntimeError("commande serveur vide")
    code = (
        "import asyncio,sys,json\n"
        "from mcp import ClientSession, StdioServerParameters\n"
        "from mcp.client.stdio import stdio_client\n"
        "async def go():\n"
        "    cmd=sys.argv[1]\n"
        "    args=json.loads(sys.argv[2])\n"
        "    env=json.loads(sys.argv[3]) if sys.argv[3] else None\n"
        "    cwd=sys.argv[4] or None\n"
        "    p=StdioServerParameters(command=cmd,args=args,env=env,cwd=cwd)\n"
        "    async with stdio_client(p) as (r,w):\n"
        "        async with ClientSession(r,w) as s:\n"
        "            await s.initialize()\n"
        "            t=await s.list_tools()\n"
        "            print(json.dumps(sorted(x.name for x in t.tools)))\n"
        "asyncio.run(go())\n"
    )
    env_payload = json.dumps(env or {})
    result = subprocess.run(
        [
            str(client_python),
            "-c",
            code,
            server_command[0],
            json.dumps(server_command[1:]),
            env_payload,
            str(cwd) if cwd else "",
        ],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=timeout,
    )
    if result.returncode != 0 or not result.stdout.strip():
        err = _subprocess_output_text(result.stderr, result.stdout) or "echec handshake"
        raise RuntimeError(err)
    line = result.stdout.strip().splitlines()[-1]
    return json.loads(line)


def _zotero_allow_in_value(value: Any) -> bool:
    if value == "allow":
        return True
    if isinstance(value, dict):
        return any(v == "allow" for v in value.values())
    return value is True


def _iter_zotero_allow_paths(node: Any, prefix: str = "") -> list[str]:
    found: list[str] = []
    if isinstance(node, dict):
        for key, val in node.items():
            path = f"{prefix}{key}" if prefix else key
            if "zotero" in key.lower() and _zotero_allow_in_value(val):
                found.append(path)
            found.extend(_iter_zotero_allow_paths(val, f"{path}."))
    return found


def check_zotero(doc: Doctor) -> None:
    sys.path.insert(0, str(HOME / "config"))
    import detect_kilo

    enabled = detect_kilo.lab_web_enabled()
    doc.add(
        "Zotero",
        True,
        "active (LAB_WEB=1)" if enabled else "desactive (LAB_WEB=0)",
        critical=False,
    )
    config, _ = detect_kilo.build_config()
    allows = _iter_zotero_allow_paths(config.get("permission") or {})
    for name, spec in (config.get("agent") or {}).items():
        if isinstance(spec, dict):
            allows.extend(
                f"agent.{name}.{p}"
                for p in _iter_zotero_allow_paths(spec.get("permission") or {})
            )
            allows.extend(
                f"agent.{name}.tools.{k}"
                for k, v in (spec.get("tools") or {}).items()
                if "zotero" in k.lower() and v is True
            )
    read_ok = all(
        detect_kilo.kilo_evaluate_action(config, agent, "read", "mcp:zotero:zotero://collections")
        == "deny"
        for agent in ("chef", "eliza", "code")
    )
    doc.add(
        "Ressource MCP zotero refusée (config generee)",
        read_ok,
        "conforme" if read_ok else "lecture MCP possible",
        critical=True,
    )
    doc.add(
        "Permissions zotero jamais en allow (config generee)",
        not allows,
        "conforme" if not allows else ", ".join(allows[:5]),
        critical=bool(allows),
    )
    mcp_block = (config.get("mcp") or {}).get(detect_kilo.MCP_ZOTERO)
    if enabled and not mcp_block:
        doc.add(
            "Ecart .env / kilo.jsonc (Zotero)",
            False,
            "LAB_WEB=1 sans serveur zotero dans la config generee",
            fix=r".\install.ps1 -ApplyConfig",
            critical=False,
        )
    elif not enabled and mcp_block:
        doc.add(
            "Ecart .env / kilo.jsonc (Zotero)",
            False,
            "LAB_WEB=0 avec serveur zotero dans la config generee",
            fix=r".\install.ps1 -ApplyConfig",
            critical=False,
        )
    if not enabled:
        return
    zpy = venv_zotero_python()
    doc.add(
        "Python .venv-zotero",
        zpy.is_file(),
        str(zpy) if zpy.is_file() else "absent",
        fix=f'"{HOME / "install.ps1"}" -InstallWeb',
        critical=False,
    )
    spec = mcp_block if isinstance(mcp_block, dict) else {}
    cmd = spec.get("command") if isinstance(spec.get("command"), list) else []
    cmd_ok = False
    if cmd and zpy.is_file():
        try:
            cmd_ok = Path(cmd[0]).resolve() == zpy.resolve()
        except OSError:
            cmd_ok = cmd[0] == str(zpy)
    doc.add(
        "MCP zotero lance le python .venv-zotero",
        cmd_ok,
        " ".join(str(x) for x in cmd) if cmd else "absent",
        fix=f'"{HOME / "install.ps1"}" -InstallWeb puis -ApplyConfig',
        critical=True,
    )
    if zpy.is_file():
        try:
            proc = subprocess.run(
                [str(zpy), "-c", "import zotero_mcp.cli"],
                capture_output=True,
                text=True,
                timeout=60,
            )
            ok = proc.returncode == 0
            detail = (proc.stdout or "").strip() or _subprocess_output_text(
                proc.stderr, proc.stdout
            )
        except subprocess.TimeoutExpired as exc:
            ok = False
            detail = "timeout (60s)\n" + _subprocess_output_text(exc.stderr, exc.stdout)
        doc.add(
            "Module zotero_mcp (.venv-zotero)",
            ok,
            detail[:400] if detail else "echec",
            fix=f'"{HOME / "install.ps1"}" -InstallWeb',
            critical=False,
        )
    try:
        with urllib.request.urlopen(
            urllib.request.Request("http://127.0.0.1:23119/api/"), timeout=3
        ) as resp:
            api_ok = resp.status == 200
            api_detail = f"HTTP {resp.status}"
    except urllib.error.HTTPError as exc:
        api_ok = exc.code in (403, 404)
        api_detail = f"HTTP {exc.code}"
    except Exception as exc:
        api_ok = False
        api_detail = str(exc)
    doc.add(
        "API locale Zotero (127.0.0.1:23119)",
        api_ok,
        api_detail,
        critical=False,
    )
    if cmd and zpy.is_file():
        try:
            tools = _mcp_list_tools(
                zpy,
                [str(x) for x in cmd],
                env=spec.get("environment"),
                cwd=spec.get("cwd"),
                timeout=60,
            )
            missing = [
                k.removeprefix("zotero_")
                for k in detect_kilo.ZOTERO_ASK_TOOLS
                if k.removeprefix("zotero_zotero_") not in tools
                and f"zotero_{k.removeprefix('zotero_zotero_')}" not in tools
            ]
            hand_ok = len(tools) == detect_kilo.ZOTERO_TOOL_COUNT
            detail = f"{len(tools)} tools"
            if missing:
                hand_ok = False
                detail += f" ; manque : {', '.join(missing[:3])}"
            doc.add(
                "Handshake MCP zotero",
                hand_ok,
                detail,
                critical=False,
            )
        except Exception as exc:
            doc.add(
                "Handshake MCP zotero",
                False,
                str(exc)[:300],
                critical=False,
            )


def check_mcp_handshake(doc: Doctor) -> None:
    """Le seul controle qui prouve vraiment que le MCP fonctionne : on parle au
    serveur et on lui demande sa liste de tools."""
    try:
        tools = _mcp_list_tools(
            sys.executable,
            [sys.executable, str(HOME / "mcp" / "agent_lab_doc.py")],
            env={"AGENT_LAB_HOME": str(HOME)},
            cwd=HOME,
        )
    except Exception as exc:
        tools = []
        result_err = str(exc)
    else:
        result_err = ""
    expected = {
        "case_init",
        "case_lint",
        "doc_extract",
        "doc_extract_annot",
        "doc_inventory",
        "doc_stage_image",
        "doc_render_pages",
        "doc_write_docx",
        "doc_write_pdf",
        "doc_write_xlsx",
        "doc_open_source",
        "wiki_search",
        "wiki_get",
        "wiki_stage",
        "wiki_unstage",
        "mail_search",
        "mail_get",
        "mail_stage",
        "mail_unstage",
        "mail_export_attachment",
        "carte_search",
        "carte_get",
        "carte_stage",
        "carte_unstage",
        "carte_report",
        "carte_fts",
        "case_digest",
    }
    doc.add(
        "Handshake MCP et liste des tools",
        expected <= set(tools),
        f"{len(tools)} tools : {', '.join(tools)}"
        if tools
        else result_err[:200],
        fix=f'"{venv_python()}" "{HOME / "mcp" / "agent_lab_doc.py"}"   pour voir l\'erreur au demarrage',
    )


def check_gateway(doc: Doctor) -> None:
    """Uniquement si le tier VLM est configure : sinon il n'y a rien a joindre,
    et c'est le cas par defaut."""
    base = env_value("LAB_GATEWAY_URL").strip()
    if not base:
        doc.add(
            "Gateway d'inference (tier VLM)",
            True,
            "non configure : le tier VLM est desactive, c'est le defaut",
            critical=False,
        )
        return
    import urllib.error
    import urllib.request

    url = base.rstrip("/") + "/models"
    request = urllib.request.Request(url)
    key = env_value("LAB_LLM_API_KEY")
    if key:
        request.add_header("Authorization", f"Bearer {key}")
    try:
        with urllib.request.urlopen(request, timeout=20) as response:
            payload = json.loads(response.read().decode())
        ids = [m.get("id") for m in payload.get("data", [])][:6]
        doc.add(
            "Gateway d'inference (tier VLM)",
            True,
            f"{url} repond ; modeles vus : {', '.join(str(i) for i in ids)}",
            critical=False,
        )
    except Exception as exc:
        doc.add(
            "Gateway d'inference (tier VLM)",
            False,
            f"{url} : {exc}",
            fix=(
                "Verifier LAB_GATEWAY_URL et LAB_LLM_API_KEY. Le reste de la "
                "toolbox fonctionne sans : seul le tier VLM est concerne."
            ),
            critical=False,
        )


def check_wiki(doc: Doctor) -> None:
    """Optionnel : toolbox utilisable sans token Confluence."""
    script = HOME / "scripts" / "wiki.py"
    result = subprocess.run(
        [sys.executable, str(script), "diagnose"],
        cwd=str(HOME),
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=40,
        env={**os.environ, "AGENT_LAB_HOME": str(HOME)},
    )
    out = (result.stdout or result.stderr or "").strip()
    line = (out.splitlines() or ["aucune sortie"])[-1][:200]
    if result.returncode == 4:
        doc.add(
            "Wiki Confluence ATHENA-XIFU",
            False,
            "non configure : CONFLUENCE_USER / TOKEN absents (optionnel)",
            fix=(
                f'Renseigner CONFLUENCE_USER et CONFLUENCE_TOKEN dans "{HOME / ".env"}" '
                "(compte personnel, lecture seule). Jamais dans l'affaire."
            ),
            critical=False,
        )
        return
    doc.add(
        "Wiki Confluence ATHENA-XIFU",
        result.returncode == 0,
        line if result.returncode == 0 else (out.splitlines() or [line])[0][:200],
        fix=f'"{venv_python()}" "{script}" diagnose',
        critical=False,
    )


def run_self_test(doc: Doctor) -> None:
    result = subprocess.run(
        [sys.executable, "-m", "pytest", "tests", "-q", "-p", "no:cacheprovider"],
        cwd=str(HOME),
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
    )
    summary = [
        line
        for line in (result.stdout + result.stderr).splitlines()
        if "passed" in line or "failed" in line or "error" in line
    ]
    doc.add(
        "Suite de tests complete",
        result.returncode == 0,
        summary[-1].strip() if summary else "aucune sortie",
        fix=f'"{venv_python()}" -m pytest tests -q   pour le detail des echecs',
    )


# --------------------------------------------------------------------------- #
# Rendu
# --------------------------------------------------------------------------- #
def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="doctor.py", description=__doc__)
    ap.add_argument("--self-test", action="store_true", help="lancer aussi pytest")
    ap.add_argument("--json", action="store_true", help="rapport machine")
    args = ap.parse_args(argv)

    doc = Doctor()
    check_python(doc)
    check_dependencies(doc)
    check_pymupdf_pairing(doc)
    check_onnx_models(doc)
    check_mermaid(doc)
    check_home(doc)
    check_vscode_cite_extension(doc)
    check_scripts(doc)
    check_templates(doc)
    check_skills_and_agents(doc)
    check_generated_config(doc)
    check_lab_web(doc)
    check_zotero(doc)
    check_mcp_handshake(doc)
    check_gateway(doc)
    check_wiki(doc)
    if args.self_test:
        run_self_test(doc)

    if args.json:
        print(
            json.dumps(
                {
                    "tool": f"doctor.py {VERSION}",
                    "agent_lab_home": str(HOME),
                    "checks": [c.as_dict() for c in doc.checks],
                    "ok": not doc.failed,
                },
                ensure_ascii=False,
                indent=2,
            )
        )
        return 1 if doc.failed else 0

    width = max(len(c.name) for c in doc.checks) + 2
    print(f"agent-lab doctor {VERSION} - {HOME}\n")
    for check in doc.checks:
        state = "  OK  " if check.ok else ("ECHEC " if check.critical else " NOTE ")
        print(f"[{state}] {check.name.ljust(width)} {check.detail}")
        if not check.ok and check.fix:
            print(f"{' ' * (width + 11)}correctif : {check.fix}")
    print()
    if doc.failed:
        print(f"{len(doc.failed)} controle(s) critique(s) en echec. Corrige-les dans l'ordre.")
        return 1
    notes = [c for c in doc.checks if not c.ok]
    if notes:
        print(
            f"Operationnel. {len(notes)} point(s) non bloquant(s) restent a "
            "regler quand tu voudras."
        )
    else:
        print("Tout est operationnel.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
