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
from lab_env import env_value, prepare_native_dll_search  # noqa: E402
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


def venv_sitecustomize_path() -> Path:
    return Path(sys.prefix) / "Lib" / "site-packages" / "sitecustomize.py"


def install_venv_sitecustomize() -> Path | None:
    """Pose sitecustomize dans le venv. Sans ca, Kilo charge onnxruntime trop tot."""
    src = HOME / "scripts" / "venv_sitecustomize.py"
    dest = venv_sitecustomize_path()
    if not src.is_file() or not dest.parent.is_dir():
        return None
    text = src.read_text(encoding="utf-8")
    if dest.is_file() and dest.read_text(encoding="utf-8") == text:
        return dest
    dest.write_text(text, encoding="utf-8")
    return dest


def check_sitecustomize(doc: Doctor) -> None:
    """Anaconda + pip onnxruntime : les DLL doivent etre visibles des le demarrage."""
    if os.name != "nt":
        return
    src = HOME / "scripts" / "venv_sitecustomize.py"
    dest = venv_sitecustomize_path()
    try:
        installed = install_venv_sitecustomize()
    except OSError as exc:
        doc.add(
            "sitecustomize DLL Anaconda/onnxruntime",
            False,
            str(exc),
            fix=f'copy "{src}" "{dest}"',
            critical=False,
        )
        return
    conda = Path(getattr(sys, "base_prefix", sys.prefix) or sys.prefix)
    detail = str(installed or dest)
    if conda != Path(sys.prefix).resolve() and "conda" in str(conda).casefold():
        detail += f" ; base {conda}"
    doc.add(
        "sitecustomize DLL Anaconda/onnxruntime",
        installed is not None,
        detail,
        fix=f'copy "{src}" "{dest}"',
        critical=False,
    )


def _pymupdf_line_fix() -> str:
    """Purge la ligne 1.x/2.x melangee, puis reprend pymupdf4llm <2.

    pymupdf4llm 2.0 est un stub vide. Un force-reinstall sans borne haute
    re-resout ce stub tant que pymupdf reste <2.
    """
    py = venv_python()
    return (
        f'"{py}" -m pip uninstall -y pymupdf-layout pymupdf4llm pymupdf && '
        f'"{py}" -m pip install "pymupdf4llm>=0.0.17,<2"'
    )


def check_pymupdf_pairing(doc: Doctor) -> None:
    """pymupdf4llm refuse de s'importer si sa version ne correspond pas
    EXACTEMENT a celle de pymupdf. C'est le piege d'installation le plus
    probable : un pip install --upgrade partiel suffit a tout casser.
    L'autre piege : pymupdf4llm sans borne haute resolu en stub 2.0."""
    try:
        prepare_native_dll_search()
        import pymupdf
        import pymupdf4llm

        same = pymupdf.__version__ == pymupdf4llm.VERSION
        doc.add(
            "Versions pymupdf et pymupdf4llm identiques",
            same,
            f"pymupdf {pymupdf.__version__} / pymupdf4llm {pymupdf4llm.VERSION}",
            fix=_pymupdf_line_fix(),
        )
    except Exception as exc:
        msg = str(exc)
        fix = _pymupdf_line_fix()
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
            fix=_pymupdf_line_fix(),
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
        len(skills) >= 6 and "vision" in skills and "memoire-personnelle" in skills,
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


KILO_GLOBAL_CONFIG_FILES = (
    "config.json",
    "kilo.json",
    "kilo.jsonc",
    "opencode.json",
    "opencode.jsonc",
)
KILO_HOME_CONFIG_FILES = (
    "kilo.jsonc",
    "kilo.json",
    "opencode.jsonc",
    "opencode.json",
)


def _paths_equal(a: Path, b: Path) -> bool:
    try:
        return a.resolve() == b.resolve()
    except OSError:
        return str(a) == str(b)


def _kilo_runtime_config_dir() -> Path:
    xdg = os.environ.get("XDG_CONFIG_HOME", "").strip()
    if xdg:
        return Path(xdg) / "kilo"
    return Path.home() / ".config" / "kilo"


def _is_zotero_key(key: str) -> bool:
    return "zotero" in key.lower()


def _find_zotero_allows_in_data(data: dict[str, Any]) -> list[str]:
    found: list[str] = []
    perm = data.get("permission")
    if isinstance(perm, dict):
        for key, val in perm.items():
            if _is_zotero_key(key) and _zotero_allow_in_value(val):
                found.append(key)
    agents = data.get("agent")
    if isinstance(agents, dict):
        for name, spec in agents.items():
            if not isinstance(spec, dict):
                continue
            agent_perm = spec.get("permission")
            if isinstance(agent_perm, dict):
                for key, val in agent_perm.items():
                    if _is_zotero_key(key) and _zotero_allow_in_value(val):
                        found.append(f"agent.{name}.{key}")
            tools = spec.get("tools")
            if isinstance(tools, dict):
                for key, val in tools.items():
                    if _is_zotero_key(key) and val is True:
                        found.append(f"agent.{name}.tools.{key}")
    return found


def _data_has_zotero_key(data: Any) -> bool:
    if isinstance(data, dict):
        for key, val in data.items():
            if _is_zotero_key(key):
                return True
            if _data_has_zotero_key(val):
                return True
    return False


def _scan_kilo_json_file(path: Path) -> tuple[list[str], bool]:
    sys.path.insert(0, str(HOME / "config"))
    import detect_kilo

    data = detect_kilo.read_jsonc(path) if path.is_file() else None
    if not isinstance(data, dict):
        return [], False
    allows = _find_zotero_allows_in_data(data)
    has_zotero = _data_has_zotero_key(data)
    mcp = data.get("mcp")
    if isinstance(mcp, dict) and detect_kilo.MCP_ZOTERO in mcp:
        has_zotero = True
    return allows, has_zotero and not allows


def _scan_home_markdown_for_zotero(home_dir: Path) -> list[str]:
    hits: list[str] = []
    patterns = (
        "agent/**/*.md",
        "agents/**/*.md",
        "mode/*.md",
        "modes/*.md",
    )
    for pattern in patterns:
        for path in home_dir.glob(pattern):
            try:
                text = path.read_text(encoding="utf-8", errors="replace")
            except OSError:
                continue
            if "zotero" in text.lower():
                hits.append(str(path))
                if len(hits) >= 5:
                    return hits
    return hits


def _target_root_label(report: dict[str, Any], target: Path) -> str:
    for entry in report.get("roots", []):
        try:
            if Path(entry["path"]).resolve() == target.resolve():
                return str(entry.get("label", ""))
        except OSError:
            if entry.get("path") == str(target):
                return str(entry.get("label", ""))
    return ""


def _read_installed_kilo_jsonc(
    dirs: list[Path],
) -> tuple[Path | None, dict[str, Any] | None]:
    sys.path.insert(0, str(HOME / "config"))
    import detect_kilo

    for directory in dirs:
        path = directory / "kilo.jsonc"
        if not path.is_file():
            continue
        data = detect_kilo.read_jsonc(path)
        if isinstance(data, dict):
            return path, data
    return None, None


def _allow_fix_suffix(config_path: Path) -> str:
    home = Path.home()
    for parent in (".kilocode", ".kilo"):
        try:
            if config_path.resolve().is_relative_to(home / parent):
                return (
                    f"retirer la cle a la main dans {config_path} : "
                    "--apply n'y ecrit pas"
                )
        except (OSError, ValueError):
            if str(config_path).replace("\\", "/").startswith(
                f"{home.as_posix()}/{parent}/"
            ):
                return (
                    f"retirer la cle a la main dans {config_path} : "
                    "--apply n'y ecrit pas"
                )
    if config_path.name == "kilo.jsonc":
        return r".\install.ps1 -ApplyConfig, puis fermer et rouvrir VS Code"
    return (
        f"retirer la cle a la main dans {config_path} : "
        "--apply n'ecrit que kilo.jsonc"
    )


def _ping_zotero_find_file() -> tuple[bool, str]:
    """Le plugin répond-il sur le port local. Pas de téléchargement."""
    from zotero_find_file import FIND_FILE_URL

    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    request = urllib.request.Request(
        FIND_FILE_URL,
        data=b'{"ping": true}',
        headers={"Content-Type": "application/json", "Accept": "application/json"},
        method="POST",
    )
    try:
        with opener.open(request, timeout=3) as response:
            raw = response.read().decode("utf-8", errors="replace")
            status = getattr(response, "status", 200)
    except urllib.error.HTTPError as exc:
        if exc.code == 404:
            return False, "module Find PDF non charge"
        return False, f"HTTP {exc.code}"
    except urllib.error.URLError:
        return False, "Zotero n'est pas lance"
    except Exception as exc:
        return False, str(exc)[:200]
    if status != 200:
        return False, f"HTTP {status}"
    try:
        payload = json.loads(raw)
    except json.JSONDecodeError:
        return False, "module Find PDF absent"
    if isinstance(payload, dict) and payload.get("ready") is True:
        return True, "module Find PDF charge"
    return False, "module Find PDF absent"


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

    report = detect_kilo.inspect()
    dialect, _, _ = detect_kilo.decide(report)
    target = detect_kilo.target_root(report, dialect)
    kilo_dir = _kilo_runtime_config_dir()
    config_dirs: list[Path] = []
    for directory in (target, kilo_dir):
        if directory.exists() and not any(
            _paths_equal(directory, seen) for seen in config_dirs
        ):
            config_dirs.append(directory)

    allow_hits: list[str] = []
    for directory in config_dirs:
        for fname in KILO_GLOBAL_CONFIG_FILES:
            path = directory / fname
            if not path.is_file():
                continue
            keys, _ = _scan_kilo_json_file(path)
            for key in keys:
                allow_hits.append(f"{path}: {key}")
                if len(allow_hits) >= 5:
                    break
            if len(allow_hits) >= 5:
                break

    for home_name in (".kilocode", ".kilo"):
        home_dir = Path.home() / home_name
        if not home_dir.is_dir():
            continue
        if any(_paths_equal(home_dir, seen) for seen in config_dirs):
            continue
        noted_files: set[str] = set()
        for fname in KILO_HOME_CONFIG_FILES:
            path = home_dir / fname
            if not path.is_file():
                continue
            keys, note_only = _scan_kilo_json_file(path)
            for key in keys:
                allow_hits.append(f"{path}: {key}")
            if note_only and str(path) not in noted_files:
                doc.add(
                    f"Config maison {home_name}",
                    True,
                    f"{fname} : config chargee apres la globale, --apply n'y ecrit pas",
                    critical=False,
                )
                noted_files.add(str(path))
        md_hits = _scan_home_markdown_for_zotero(home_dir)
        if md_hits:
            doc.add(
                f"Agents markdown {home_name}",
                True,
                "agent ou mode markdown charge apres la globale : "
                + ", ".join(md_hits[:5]),
                critical=False,
            )

    if allow_hits:
        fixes: list[str] = []
        for hit in allow_hits[:5]:
            path_str, _key = hit.split(": ", 1)
            fixes.append(_allow_fix_suffix(Path(path_str)))
        doc.add(
            "Permissions zotero allow dans config Kilo",
            False,
            "; ".join(allow_hits[:5]),
            fix=" ; ".join(dict.fromkeys(fixes)),
            critical=True,
        )

    xdg = os.environ.get("XDG_CONFIG_HOME", "").strip()
    default_xdg = Path.home() / ".config"
    if xdg:
        try:
            xdg_diff = Path(xdg).resolve() != default_xdg.resolve()
        except OSError:
            xdg_diff = xdg != str(default_xdg)
        if xdg_diff:
            doc.add(
                "Dossier config Kilo (XDG)",
                True,
                f"--apply ecrit un fichier que Kilo ne lit pas ; Kilo lit {kilo_dir}",
                fix="signaler a l'equipe harnais (detect_kilo ne suit pas XDG_CONFIG_HOME)",
                critical=False,
            )
    label = _target_root_label(report, target)
    if label == "v7 (APPDATA)":
        doc.add(
            "Dossier config Kilo (APPDATA)",
            True,
            f"--apply ecrit un fichier que Kilo ne lit pas ; Kilo lit {kilo_dir}",
            fix="signaler a l'equipe harnais (detect_kilo ne suit pas XDG_CONFIG_HOME)",
            critical=False,
        )

    for var in ("KILO_CONFIG", "KILO_CONFIG_DIR", "KILO_CONFIG_CONTENT"):
        if os.environ.get(var, "").strip():
            detail = (
                "definie"
                if var == "KILO_CONFIG_CONTENT"
                else os.environ.get(var, "").strip()
            )
            doc.add(
                f"Variable {var}",
                True,
                f"{var} : config chargee apres la config globale, "
                f"elle peut changer les permissions zotero ({detail})",
                critical=False,
            )

    _installed_path, installed = _read_installed_kilo_jsonc(config_dirs)
    installed_mcp = None
    if isinstance(installed, dict):
        installed_mcp = (installed.get("mcp") or {}).get(detect_kilo.MCP_ZOTERO)
    gen_mcp = (config.get("mcp") or {}).get(detect_kilo.MCP_ZOTERO)
    if enabled and _installed_path is not None and not installed_mcp and gen_mcp:
        doc.add(
            "Ecart .env / kilo.jsonc (Zotero)",
            False,
            f"LAB_WEB=1 sans serveur zotero dans {_installed_path}",
            fix=r".\install.ps1 -ApplyConfig, puis fermer et rouvrir VS Code",
            critical=False,
        )
    elif not enabled and installed_mcp:
        doc.add(
            "Ecart .env / kilo.jsonc (Zotero)",
            False,
            f"LAB_WEB=0 avec serveur zotero dans {_installed_path or 'kilo.jsonc'}",
            fix=r".\install.ps1 -ApplyConfig, puis fermer et rouvrir VS Code",
            critical=False,
        )
    elif enabled and _installed_path is None and gen_mcp:
        doc.add(
            "Ecart .env / kilo.jsonc (Zotero)",
            False,
            "LAB_WEB=1 mais aucun kilo.jsonc installe trouve",
            fix=r".\install.ps1 -ApplyConfig, puis fermer et rouvrir VS Code",
            critical=False,
        )

    zotero_cfg = Path.home() / ".config" / "zotero-mcp" / "config.json"
    if zotero_cfg.is_file():
        doc.add(
            "Config zotero-mcp",
            True,
            "config.json present : son client_env est ignore pour les variables "
            "du harnais ; son bloc semantic_search peut lancer une mise a jour "
            "au demarrage, a retirer dans Zotero MCP",
            critical=False,
        )

    api_key = os.environ.get("ZOTERO_API_KEY", "").strip()
    if api_key:
        doc.add(
            "ZOTERO_API_KEY dans l'environnement",
            True,
            "ZOTERO_API_KEY est definie dans ton environnement ; "
            "le harnais l'ignore (mode local)",
            critical=False,
        )

    if not enabled:
        return

    mcp_block = gen_mcp
    zpy = venv_zotero_python()
    venv_present = zpy.is_file()
    doc.add(
        "Python .venv-zotero",
        venv_present,
        str(zpy) if venv_present else "absent",
        fix=f'"{HOME / "install.ps1"}" -InstallWeb',
        critical=False,
    )
    if not venv_present:
        return
    spec = mcp_block if isinstance(mcp_block, dict) else {}
    cmd = spec.get("command") if isinstance(spec.get("command"), list) else []
    cmd_ok = False
    if cmd:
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
    doc.add(
        "MCP zotero via launch_zotero.py",
        len(cmd) >= 2 and str(cmd[1]).endswith("launch_zotero.py"),
        " ".join(str(x) for x in cmd) if cmd else "absent",
        fix=f'"{HOME / "install.ps1"}" -ApplyConfig',
        critical=False,
    )
    req_path = HOME / "requirements-zotero.txt"
    want_versions: dict[str, str] = {}
    if req_path.is_file():
        for line in req_path.read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if not line or line.startswith("#") or "==" not in line:
                continue
            name, ver = line.split("==", 1)
            want_versions[name.strip()] = ver.strip()

    if venv_present:
        try:
            proc = subprocess.run(
                [
                    str(zpy),
                    "-c",
                    "import zotero_mcp.cli, importlib.metadata as m; "
                    "print(m.version('zotero-mcp-server'), m.version('fastmcp'))",
                ],
                capture_output=True,
                text=True,
                timeout=60,
            )
            ok = proc.returncode == 0
            if ok:
                parts = (proc.stdout or "").strip().split()
                detail = " ".join(parts)
                if len(parts) >= 2:
                    zm, fm = parts[0], parts[1]
                    if want_versions.get("zotero-mcp-server") and zm != want_versions[
                        "zotero-mcp-server"
                    ]:
                        ok = False
                        detail += " (zotero-mcp-server attendu)"
                    if want_versions.get("fastmcp") and fm != want_versions["fastmcp"]:
                        ok = False
                        detail += " (fastmcp attendu)"
            else:
                err = _subprocess_output_text(proc.stderr, proc.stdout) or "echec"
                tail = err.splitlines()[-5:]
                detail = "\n".join(tail) if tail else err[:200]
        except subprocess.TimeoutExpired as exc:
            ok = False
            err = _subprocess_output_text(exc.stderr, exc.stdout)
            tail = err.splitlines()[-5:]
            detail = "timeout (60s)\n" + (
                "\n".join(tail) if tail else "(pas de stderr)"
            )
        doc.add(
            "Module zotero_mcp (.venv-zotero)",
            ok,
            detail[:400] if detail else "echec",
            fix=f'"{HOME / "install.ps1"}" -InstallWeb',
            critical=False,
        )

    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    try:
        with opener.open(
            urllib.request.Request("http://127.0.0.1:23119/api/"), timeout=3
        ) as resp:
            api_ok = resp.status == 200
            api_detail = "API locale Zotero joignable" if api_ok else f"HTTP {resp.status}"
            api_fix = "ouvrir Zotero"
    except urllib.error.HTTPError as exc:
        api_ok = False
        if exc.code == 403:
            api_detail = "API locale desactivee"
            api_fix = (
                "Zotero > Reglages > Avances > Autoriser les autres applications "
                "de cet ordinateur a communiquer avec Zotero"
            )
        elif exc.code == 404:
            api_detail = "Zotero 7 requis (pas d'API locale)"
            api_fix = "mettre a jour Zotero"
        else:
            api_detail = f"HTTP {exc.code}"
            api_fix = "ouvrir Zotero"
    except urllib.error.URLError:
        api_ok = False
        api_detail = "Zotero n'est pas lance (ou port 23119 ferme)"
        api_fix = "ouvrir Zotero"
    except Exception as exc:
        api_ok = False
        api_detail = str(exc)
        api_fix = "ouvrir Zotero"
    doc.add(
        "API locale Zotero (127.0.0.1:23119)",
        api_ok,
        api_detail,
        fix=api_fix,
        critical=False,
    )
    if api_ok:
        ready, ready_detail = _ping_zotero_find_file()
        doc.add(
            "Module Zotero Find PDF",
            ready,
            ready_detail,
            fix="Fermer puis rouvrir Zotero. Le lanceur pose le module au démarrage.",
            critical=False,
        )

    if cmd and zpy.is_file():
        try:
            env = spec.get("environment") if isinstance(spec.get("environment"), dict) else {}
            tools = _mcp_list_tools(
                zpy,
                [str(x) for x in cmd],
                env=env,
                cwd=spec.get("cwd") or HOME,
                timeout=120,
            )
            expected = {
                k.removeprefix("zotero_")
                for k in (
                    detect_kilo.ZOTERO_ALLOW_TOOLS
                    + detect_kilo.ZOTERO_ASK_TOOLS
                    + detect_kilo.ZOTERO_DENY_TOOLS
                )
            }
            tool_set = set(tools)
            missing = sorted(expected - tool_set)
            hand_ok = len(tools) == detect_kilo.ZOTERO_TOOL_COUNT and not missing
            detail = f"{len(tools)} tools"
            if missing:
                detail += (
                    " ; la liste des outils Zotero a change : "
                    "revoir ZOTERO_ASK_TOOLS avant d'activer"
                )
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
                f"handshake non verifie : {str(exc)[:200]}",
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
        "doc_cover",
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
    check_sitecustomize(doc)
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
