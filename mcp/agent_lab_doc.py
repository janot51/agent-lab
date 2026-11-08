#!/usr/bin/env python3
"""
agent-lab :: agent_lab_doc.py  v2.3.0

Facade MCP sur les scripts de la toolbox. Sa raison d'etre est une seule
phrase : un script global reste INVISIBLE dans le schema de tools d'un agent,
donc le modele prefere reecrire un parser plutot que de se souvenir du script.
Un tool MCP, lui, est dans le schema a chaque tour.

L'implementation reelle vit dans scripts/. Ce fichier n'est qu'une porte.

Conventions
-----------
- Arguments SCALAIRES uniquement : aucun dict ni JSON en ligne, parce que les
  modeles open-weight se trompent une fois sur trois sur un argument structure.
- `case_dir` est OPTIONNEL : par defaut, le repertoire de travail du serveur,
  que le client MCP positionne sur la racine du workspace. Le modele n'a donc
  rien a savoir des chemins absolus. Un chemin qui sort de ce repertoire est
  refuse : le message revient au modele, le processus reste.
- Toute sortie est un texte court et dense, pas un dump : c'est du contexte.

Lancement
---------
  python mcp/agent_lab_doc.py                  # stdio, pour Kilo Code / Cline
  AGENT_LAB_HOME=/chemin python mcp/agent_lab_doc.py
"""
from __future__ import annotations

import functools
import hashlib
import json
import os
import re
import subprocess
import sys
import time
from datetime import datetime
from pathlib import Path
from typing import Any

try:
    from mcp.server import MCPServer          # mcp >= 2.0
except ImportError:  # pragma: no cover
    try:
        from mcp.server.fastmcp import FastMCP as MCPServer  # mcp 1.x
    except ImportError as exc:
        print(
            "Le paquet 'mcp' est absent ou trop ancien. Installer avec :\n"
            "  pip install 'mcp>=1.9'",
            file=sys.stderr,
        )
        raise SystemExit(4) from exc

HOME = Path(os.environ.get("AGENT_LAB_HOME") or Path(__file__).resolve().parent.parent)
SCRIPTS = HOME / "scripts"
TEMPLATES = HOME / "templates"
PYTHON = sys.executable

server = MCPServer(
    name="lab",
    instructions=(
        "I/O documentaire des dossiers d'affaire. On n'appelle ces outils que si "
        "Vivian demande de lire, d'inventorier ou de normaliser. Pas sur une "
        "salutation. Lire extracts/ quand le miroir de la source est là ; PERIME veut "
        "doc_extract sur ce seul fichier. Jamais de parseur. Page de garde "
        "hors affaire : doc_cover, chemin absolu, pages 1 et 2, rien n'est écrit. "
        "Image du chat : "
        "doc_stage_image. Page ou figure PDF nommée : doc_render_pages. "
        "Description d'un PNG : doc_describe_image. Wiki, mail et carte sont "
        "du contexte, ancrés seulement après un oui explicite."
    ),
)


# --------------------------------------------------------------------------- #
# Plomberie
# --------------------------------------------------------------------------- #
class CaseDirRefused(Exception):
    """case_dir resolu hors du dossier ouvert au demarrage du serveur."""


# Racine figee au lancement. L'import (les tests) laisse le controle eteint :
# un dossier temporaire hors du depot resterait sinon refuse. Kilo lance ce
# fichier comme programme, et le bloc __main__ allume le controle.
CASE_ROOT = Path.cwd().resolve()
ENFORCE_CASE_ROOT = False


def _under(path: Path, root: Path) -> bool:
    try:
        path.relative_to(root)
        return True
    except ValueError:
        if os.name != "nt":
            return False
    folded = [part.casefold() for part in path.parts]
    root_folded = [part.casefold() for part in root.parts]
    return folded[: len(root_folded)] == root_folded


def _under_case_root(path: Path) -> bool:
    return _under(path, CASE_ROOT)


def _case_rel(root: Path, raw: str, *, prefix: str = "") -> tuple[str, str]:
    """Chemin relatif a l'affaire. Erreur vide = accepte.

    `prefix` exige un fichier sous ce dossier (`output` pour un livrable).
    Un absolu, un lecteur ou un `..` est refuse avant toute lecture.
    """
    text = (raw or "").strip()
    posix = text.replace("\\", "/")
    if not posix or posix.startswith("/") or Path(text).is_absolute():
        return "", f"chemin hors affaire : {raw}"
    if os.name == "nt" and len(posix) >= 2 and posix[0].isalpha() and posix[1] == ":":
        return "", f"chemin hors affaire : {raw}"
    if ".." in Path(posix).parts:
        return "", f"chemin hors affaire : {raw}"
    base = root.resolve()
    resolved = (base / posix).resolve()
    if not _under(resolved, base):
        return "", f"chemin hors affaire : {raw}"
    try:
        rel = resolved.relative_to(base)
    except ValueError:
        rel = Path(*resolved.parts[len(base.parts) :])
    rel_txt = rel.as_posix()
    folder = prefix.strip("/")
    if folder and not rel_txt.startswith(folder + "/"):
        return "", f"chemin hors {folder}/ : {raw}"
    return rel_txt, ""


def resolve_case(case_dir: str) -> Path:
    """Dossier d'affaire. Vide = repertoire courant, ou CASE_ROOT si le controle est actif.

    Un chemin qui ne resout pas sous CASE_ROOT leve CaseDirRefused. Le garde
    des tools renvoie ce texte au modele. Le processus MCP reste lance.
    """
    if case_dir:
        path = Path(case_dir).expanduser().resolve()
    elif ENFORCE_CASE_ROOT:
        path = CASE_ROOT
    else:
        path = Path.cwd().resolve()
    if ENFORCE_CASE_ROOT and not _under_case_root(path):
        raise CaseDirRefused(
            "case_dir hors du dossier ouvert : "
            f"{path}. Laisse case_dir vide."
        )
    return path


def _install_case_guard() -> None:
    """Intercepte CaseDirRefused sur chaque tool, sans changer son schema."""
    register = server.tool

    def tool(*args, **kwargs):
        decorate = register(*args, **kwargs)

        def wrap(fn):
            @functools.wraps(fn)
            def guarded(*a, **kw):
                try:
                    return fn(*a, **kw)
                except CaseDirRefused as exc:
                    return str(exc)

            return decorate(guarded)

        return wrap

    server.tool = tool


_install_case_guard()


def _trace_enabled() -> bool:
    return os.environ.get("LAB_TRACE", "").strip().lower() in ("1", "true", "yes")


def _trace_log_path() -> Path:
    local = os.environ.get("LOCALAPPDATA") or str(Path.home() / ".local" / "share")
    path = Path(local) / "agent-lab" / "logs" / "mcp-timing.log"
    path.parent.mkdir(parents=True, exist_ok=True)
    return path


def _trace_rotate(path: Path, max_bytes: int = 1_048_576) -> None:
    try:
        if path.is_file() and path.stat().st_size > max_bytes:
            backup = path.with_suffix(path.suffix + ".1")
            if backup.is_file():
                backup.unlink()
            path.rename(backup)
    except OSError:
        pass


def _trace_write(name: str, code: int, ms: int, cwd: Path) -> None:
    if not _trace_enabled():
        return
    try:
        log_path = _trace_log_path()
        _trace_rotate(log_path)
        stamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        line = f"{stamp} {name} code={code} ms={ms} case={cwd.name}\n"
        with log_path.open("a", encoding="utf-8") as handle:
            handle.write(line)
    except OSError:
        pass


def run_script(name: str, args: list[str], cwd: Path) -> tuple[int, str, str]:
    script = SCRIPTS / name
    if not script.is_file():
        return 4, "", f"script absent : {script}"
    started = time.perf_counter()
    proc = subprocess.run(
        [PYTHON, str(script), *args],
        cwd=str(cwd),
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=3600,
        env={**os.environ, "PYTHONIOENCODING": "utf-8", "PYTHONUTF8": "1"},
    )
    elapsed_ms = int((time.perf_counter() - started) * 1000)
    _trace_write(name, proc.returncode, elapsed_ms, cwd)
    return proc.returncode, proc.stdout or "", proc.stderr or ""


def tail(text: str, lines: int = 12) -> str:
    kept = [ln for ln in text.splitlines() if ln.strip()][-lines:]
    return "\n".join(kept)


def fail(code: int, stderr: str, remedy: str) -> str:
    return (
        f"ECHEC (code {code}).\n{tail(stderr)}\n\n"
        f"Correctif suggere : {remedy}\n"
        "N'ecris PAS de script de remplacement : remonte cette erreur."
    )


# --------------------------------------------------------------------------- #
# Lecture
# --------------------------------------------------------------------------- #
def file_sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


_STRAY_DOCS = {".pdf", ".docx", ".xlsx", ".pptx", ".xls", ".doc"}
_STRAY_IMAGES = {
    ".png", ".jpg", ".jpeg", ".webp", ".gif", ".tif", ".tiff", ".bmp",
}


def stray_root_files(root: Path) -> tuple[list[str], list[str]]:
    """Binaires et images poses a la racine de l'affaire, pas dans sources/."""
    docs: list[str] = []
    images: list[str] = []
    try:
        entries = list(root.iterdir())
    except OSError:
        return docs, images
    for path in entries:
        if not path.is_file():
            continue
        suffix = path.suffix.lower()
        if suffix in _STRAY_DOCS:
            docs.append(path.name)
        elif suffix in _STRAY_IMAGES:
            images.append(path.name)
    docs.sort()
    images.sort()
    return docs, images


def root_hold_lines(docs: list[str], images: list[str]) -> list[str]:
    """Le rangement est le geste de l'utilisateur. Pas d'inventaire avant range."""
    lines: list[str] = []
    if docs:
        lines.append("A la racine, pour sources/ : " + ", ".join(docs))
    if images:
        lines.append("A la racine, pour sources/images/ : " + ", ".join(images))
    lines.append(
        "Tu ne copies pas ces fichiers et tu ne les deplaces pas. "
        "Dis a Vivian de ranger dans sources/ ce qu'il veut inventorier, "
        "les images dans sources/images/. Il peut en laisser a la racine. "
        "Puis il ecrit : range."
    )
    lines.append("Pas de doc_inventory dans ce tour.")
    return lines


def root_left_line(docs: list[str], images: list[str]) -> str:
    names = docs + images
    return (
        "Encore a la racine (hors inventaire, ne pas redemander) : "
        + ", ".join(names)
    )


def _inventory_sources(subdir: str) -> bool:
    return subdir.strip().strip("/\\") in ("", "sources")


def mirror_state(root: Path, subdir: str, source: str) -> str:
    """A EXTRAIRE, DEJA EXTRAIT, ou PERIME si le sha256 du meta ne matche plus."""
    md_path = root / "extracts" / f"{source}.md"
    meta_path = root / "extracts" / f"{source}.meta.json"
    if not md_path.is_file() or not meta_path.is_file():
        return "A EXTRAIRE"
    origin = root / subdir / source
    try:
        payload = json.loads(meta_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return "DEJA EXTRAIT"
    recorded = payload.get("sha256") if isinstance(payload, dict) else None
    if not isinstance(recorded, str) or not recorded or not origin.is_file():
        return "DEJA EXTRAIT"
    if file_sha256(origin) != recorded:
        return "PERIME"
    return "DEJA EXTRAIT"


@server.tool(
    description=(
        "Inventorie sources/ d'une affaire, avant doc_extract. "
        "Pas un listage de PDF hors affaire, pas un catalogue Zotero : "
        "pour ça, glob. Par fichier : "
        "chemin relatif, extension, taille, nombre réel de pages, feuilles ou "
        "diapositives, besoin d'OCR, extrait frais ou PERIME. Peu coûteux. "
        "À appeler avant de décider un doc_extract. Un fichier qui ne répond "
        "pas à temps reste dans la liste comme LOURD et sort du lot. "
        "sources/ vide et fichiers à la racine : attendre le mot range, "
        "ne pas relancer. Ligne « Encore a la racine » : hors inventaire. "
        "subdir défaut : sources/."
    )
)
def doc_inventory(case_dir: str = "", subdir: str = "sources") -> str:
    """Inventaire reel et peu couteux d'un dossier d'affaire."""
    root = resolve_case(case_dir)
    code, stdout, stderr = run_script(
        "extract.py",
        ["--inventory-only", "--in", subdir, "--root", ".", "--json-report", "-"],
        root,
    )
    if code == 3:
        lines = [f"Aucune source trouvee dans {root / subdir}."]
        if _inventory_sources(subdir):
            docs, images = stray_root_files(root)
            if docs or images:
                lines.extend(root_hold_lines(docs, images))
            else:
                lines.append(
                    "Rien a la racine. Depose les pieces dans sources/, "
                    "puis ecris : range."
                )
        return "\n".join(lines)
    if code != 0 or not stdout.strip():
        return fail(code, stderr, "verifier le chemin, puis relancer doc_inventory")

    report = json.loads(stdout)
    states = {
        item["source"]: mirror_state(root, subdir, item["source"])
        for item in report["files"]
    }
    lines = [f"Inventaire de {root.name} ({len(report['files'])} fichiers)", ""]
    for item in report["files"]:
        unit = f"{item['units']} {item['unit_name']}" if item["units"] else "-"
        flags = []
        if item["needs_ocr"]:
            flags.append("NEEDS_OCR")
        if item.get("heavy"):
            flags.append("LOURD")
        if not item["supported"]:
            flags.append("NON PRIS EN CHARGE")
        suffix = f"  [{' '.join(flags)}]" if flags else ""
        note = f"  ({item['note']})" if item["note"] else ""
        state = states[item["source"]]
        lines.append(
            f"- {item['source']}  {item['extension']}  "
            f"{item['bytes'] // 1024} Ko  {unit}  [{state}]{note}{suffix}"
        )
    totals = ", ".join(f"{v} {k}" for k, v in sorted(report["totals"].items()))
    lines += ["", f"Totaux : {totals or 'aucune unite comptee'}"]
    if report["needs_ocr"]:
        lines.append(
            "A OCR / sans texte natif : " + ", ".join(report["needs_ocr"])
        )
    if report["unsupported"]:
        lines.append("Non pris en charge : " + ", ".join(report["unsupported"]))
    pending = [
        name
        for name, state in states.items()
        if state == "A EXTRAIRE" and name not in set(report.get("heavy") or [])
    ]
    stale = [name for name, state in states.items() if state == "PERIME"]
    heavy = list(report.get("heavy") or [])
    lines.append("\nCes comptages sont reels, pas estimes.")
    if heavy:
        lines.append(
            "LOURD : sonde interrompue, ces fichiers ne partent pas dans une "
            "extraction groupee. doc_extract(file=..., allow_heavy=true) "
            "seulement apres accord sur ce fichier : "
            + ", ".join(heavy)
            + "."
        )
    if stale:
        lines.append(
            "PERIME : les octets ont change, relire l'extrait est faux. "
            "doc_extract(file=..., force=true) sur ce seul fichier : "
            + ", ".join(stale)
            + "."
        )
    if not pending and not stale and not heavy:
        lines.append(
            "Tous les extraits sont deja la. Prochaine etape : lire extracts/ "
            "par tranches. Ne rappelle pas doc_extract."
        )
    elif pending and len(pending) < len(report["files"]):
        lines.append(
            "Sans miroir : "
            + ", ".join(pending)
            + ". Les fichiers DEJA EXTRAIT se lisent. Ne passe pas force, "
            "layout ni vlm sur eux."
        )
    elif pending:
        lines.append("Prochaine etape : doc_extract, sans force.")
    if _inventory_sources(subdir):
        left_docs, left_images = stray_root_files(root)
        if left_docs or left_images:
            lines.append(root_left_line(left_docs, left_images))
    return "\n".join(lines)


@server.tool(
    description=(
        "Extrait PDF, DOCX, XLSX, XLS, XLSB, ODS, PPTX, CSV ou texte vers "
        "extracts/, un miroir par source, méthode par page. N'appelle pas cet "
        "outil si extracts/ a déjà le .md : lis ce fichier. PERIME à "
        "l'inventaire, ou contenu faux : force=true sur ce seul fichier. "
        "LOURD : allow_heavy=true seulement après un oui, sur ce fichier. "
        "Laisse layout et vlm à leur défaut. section= est un titre du sommaire "
        "PDF : il ne limite pas l'extraction et ne découpe pas le markdown. "
        "Un numéro de figure n'est pas une page : doc_render_pages avec figure=. "
        "file=sources/nom.ext, ou le nom seul dans subdir (défaut sources/). "
        "Pas de parseur."
    )
)
def doc_extract(
    case_dir: str = "",
    subdir: str = "sources",
    file: str = "",
    layout: str = "auto",
    force: bool = False,
    vlm: str = "off",
    vlm_verify: bool = False,
    vlm_max_pages: int = 20,
    section: str = "",
    allow_heavy: bool = False,
) -> str:
    """Extraction vers extracts/. `file` : `sources/a.pdf` ou le nom seul dans `subdir`."""
    root = resolve_case(case_dir)
    if layout not in ("auto", "on", "off"):
        return "Argument invalide : layout doit valoir 'auto', 'on' ou 'off'."
    if vlm not in ("off", "auto"):
        return "Argument invalide : vlm doit valoir 'off' ou 'auto'."

    args = [
        "--in", subdir,
        "--out", "extracts",
        "--root", ".",
        "--layout", layout,
        "--vlm", vlm,
        "--vlm-max-pages", str(vlm_max_pages),
        "--json-report", "-",
    ]
    if file:
        args += ["--file", file]
    if force:
        args.append("--force")
    if vlm_verify:
        args.append("--vlm-verify")
    if allow_heavy:
        args.append("--allow-heavy")

    code, stdout, stderr = run_script("extract.py", args, root)
    if code == 4:
        return fail(
            code, stderr, "installer la toolbox : pip install -r requirements.txt"
        )
    if code == 3:
        return (
            f"Aucune source dans {root / subdir}. Verifie le rangement des documents."
        )
    if code == 2:
        return fail(
            code,
            stderr,
            "file='sources/<nom>' (relatif a la racine de l'affaire). "
            "Un nom seul est aussi accepte. Ne pas relancer avec force=true.",
        )
    if not stdout.strip():
        return fail(code, stderr, "remonter l'erreur. Ne pas relancer avec force=true.")

    report = json.loads(stdout)
    counts = report.get("counts", {})
    labels = {
        "ok": "extrait(s)",
        "skipped": "inchange(s)",
        "unsupported": "non pris en charge",
        "failed": "echec(s)",
        "heavy": "lourd(s)",
    }
    lines = [
        f"Extraction de {root.name} : "
        + ", ".join(f"{v} {labels.get(k, k)}" for k, v in counts.items() if v),
        "",
    ]
    if counts.get("skipped") and not counts.get("ok"):
        lines.insert(
            0,
            "Aucun fichier reextrait. Lis extracts/. Ne rappelle pas doc_extract.",
        )
    for item in report["files"]:
        if item["status"] == "skipped":
            for warning in item.get("warnings", [])[:2]:
                lines.append(f"- {item['source']} inchange. {warning}")
            continue
        methods = " ".join(f"{k}={v}" for k, v in sorted(item["methods"].items()))
        marks = []
        if item["needs_ocr"]:
            marks.append("NEEDS_OCR")
        if item.get("vlm_disputed_pages"):
            marks.append(f"VLM_DISPUTED:{item['vlm_disputed_pages']}")
        if item["status"] != "ok":
            marks.append(item["status"].upper())
        tag = f"  [{' '.join(marks)}]" if marks else ""
        lines.append(f"- {item['source']} -> {item['extract']}  {methods}{tag}")
        for warning in item.get("warnings", [])[:2]:
            lines.append(f"    ! {warning}")
        if item.get("error"):
            lines.append(f"    ECHEC : {item['error']}")

    heavy = [item["source"] for item in report["files"] if item.get("status") == "heavy"]
    if heavy:
        lines.append(
            "LOURD : extraction interrompue. Pas de second essai automatique. "
            "doc_extract(file=..., allow_heavy=true) apres accord, sur ce seul fichier : "
            + ", ".join(heavy)
            + "."
        )

    if counts.get("skipped"):
        lines.append(f"({counts['skipped']} fichier(s) inchange(s), non reextraits)")
    lines += [
        "",
        "Rappel de confiance : method=native/layout vient des coordonnees du "
        "document. method=vlm est une TRANSCRIPTION : un nombre peut etre "
        "plausible et faux, a verifier avant tout livrable. Les pages listees en "
        "VLM_DISPUTED ont diverge entre deux lectures : cite-les 'a confirmer'.",
        "Lis maintenant les fichiers de extracts/ par tranches, avec des offsets.",
    ]
    if report.get("needs_ocr"):
        lines.append(
            "Sans texte natif : "
            + ", ".join(report["needs_ocr"])
            + ". Relancer avec vlm='auto', vlm_verify=true si le gateway accepte "
            "les images."
        )
    summary = quality_summary(root)
    if summary:
        lines += ["", summary]
    if (section or "").strip():
        if not (file or "").strip():
            lines.append("section exige file= un PDF. L'extrait n'est pas decoupe.")
        else:
            _code, out_s, err_s = run_script(
                "pdf_toc.py",
                [
                    "--file",
                    file.strip(),
                    "--section",
                    section.strip(),
                    "--in",
                    subdir,
                    "--root",
                    ".",
                ],
                root,
            )
            lines.append((out_s or err_s).strip() or "pas de toc")
    return "\n".join(lines)


@server.tool(
    description=(
        "Extrait les annotations PDF (notes, surlignages, FreeText) vers "
        "extracts/<même chemin>.annot.md. Ne réécrit pas l'extrait de pages "
        "extracts/<même chemin>.md. Seulement si l'on demande les commentaires "
        "ou la revue. file obligatoire : sources/nom.pdf ou le nom seul. "
        "force=true réécrit ce seul fichier. Le sidecar est une revue, rien "
        "n'est tranché. Citation [extracts/<fichier>.annot.md], sans #page et "
        "sans #annot. Pas une mesure."
    )
)
def doc_extract_annot(
    case_dir: str = "",
    subdir: str = "sources",
    file: str = "",
    force: bool = False,
) -> str:
    """Sidecar des annotations. Ne réécrit pas l'extrait des pages."""
    root = resolve_case(case_dir)
    if not (file or "").strip():
        return (
            "file est obligatoire : sources/nom.pdf. "
            "N'appelle pas cet outil pour lire le rapport."
        )
    args = [
        "--annots",
        "--in",
        subdir,
        "--out",
        "extracts",
        "--root",
        ".",
        "--file",
        file.strip(),
        "--json-report",
        "-",
    ]
    if force:
        args.append("--force")
    code, stdout, stderr = run_script("extract.py", args, root)
    if code == 4:
        return fail(
            code, stderr, "installer la toolbox : pip install -r requirements.txt"
        )
    if code == 2:
        return fail(
            code,
            stderr,
            "file='sources/<nom>.pdf' (relatif a la racine). "
            "Ne pas relancer avec force=true.",
        )
    if not stdout.strip():
        return fail(code, stderr, "remonter l'erreur. Ne pas relancer avec force=true.")
    report = json.loads(stdout)
    counts = report.get("counts", {})
    labels = {
        "ok": "extrait(s)",
        "skipped": "inchange(s)",
        "unsupported": "non pris en charge",
        "failed": "echec(s)",
    }
    lines = [
        f"Annotations de {root.name} : "
        + ", ".join(f"{v} {labels.get(k, k)}" for k, v in counts.items() if v),
        "",
        "Revue, rien n'est tranche. Ce fichier n'est pas le rapport. "
        "Cite [extracts/<meme chemin>.annot.md] sans #page et sans #annot.",
    ]
    for item in report.get("files", []):
        methods = " ".join(f"{k}={v}" for k, v in sorted(item.get("methods", {}).items()))
        lines.append(f"- {item.get('source')} -> {item.get('extract')}  {methods}  {item.get('status')}")
        if item.get("error"):
            lines.append(f"    ECHEC : {item['error']}")
    lines.append("Lis le sidecar par tranches. Ne le melange pas a l'extrait des pages.")
    return "\n".join(lines)


def quality_summary(root: Path) -> str:
    """Au plus 20 lignes lues de extracts/_quality.json. Pas un second tool."""
    path = root / "extracts" / "_quality.json"
    if not path.is_file():
        return ""
    try:
        quality = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return ""
    if not isinstance(quality, dict):
        return ""
    methods = quality.get("pages_by_method")
    if not isinstance(methods, dict):
        methods = {}
    method_txt = " ".join(f"{key}={value}" for key, value in sorted(methods.items()))

    def joined(key: str) -> str:
        values = quality.get(key) or []
        if not isinstance(values, list) or not values:
            return "-"
        return ", ".join(str(item) for item in values)

    lines = [
        "Qualite extracts/_quality.json :",
        f"fichiers={quality.get('files', 0)}  nombres={quality.get('numbers_indexed', 0)}",
        f"pages {method_txt}".rstrip(),
        "needs_ocr=" + joined("needs_ocr"),
        "stale=" + joined("stale"),
        "vlm_disputed=" + joined("vlm_disputed"),
    ]
    missing = quality.get("numbers_pages_missing") or []
    if isinstance(missing, list) and missing:
        lines.append(
            "numbers_pages_missing=" + ", ".join(str(item) for item in missing[:12])
        )
    return "\n".join(lines[:20])


# --------------------------------------------------------------------------- #
# Ecriture
# --------------------------------------------------------------------------- #
CASE_ASSET_LINK_RE = re.compile(
    r"(!?\[[^\]]*\]\()(?!\.\./)((?:sources|extracts)/[^)]+)\)"
)


def relativize_case_links(text: str, markdown_path: str) -> str:
    """Un lien sources/… est ancre a la racine. Dans output/*.md il faut ../."""
    posix = markdown_path.replace("\\", "/").lstrip("./")
    parts = [p for p in posix.split("/") if p and p != "."]
    depth = max(len(parts) - 1, 0)
    if depth == 0:
        return text
    prefix = "../" * depth

    def repl(match: re.Match[str]) -> str:
        return f"{match.group(1)}{prefix}{match.group(2)})"

    return CASE_ASSET_LINK_RE.sub(repl, text)


def stage_markdown(
    root: Path,
    markdown_path: str,
    markdown: str,
    out_path: str,
) -> tuple[str, str]:
    """Prepare a Markdown input for write_office.py.

    `chef` n'a souvent pas l'outil write (edit deny hors NOTES/output).
    Le modele doit pouvoir passer le texte deja valide dans `markdown=`.
    Un .md deja present fait foi : `markdown=` ne cree que les fichiers absents,
    sinon un texte retape par le modele ecraserait le brouillon valide.
    Retourne (chemin relatif, message d'erreur). Erreur vide = ok.
    """
    content = markdown or ""
    path = (markdown_path or "").strip().replace("\\", "/")
    if path.startswith("extracts/") or "/extracts/" in f"/{path}":
        return (
            "",
            "Un brouillon de livrable ne va pas dans extracts/. "
            "Passe le Markdown dans l'argument markdown=, out_path sous output/.",
        )
    if content.strip():
        if not path:
            stem = Path(out_path or "output/livrable.docx").stem or "livrable"
            path = f"output/{stem}.md"
        dest = (root / path).resolve()
        try:
            dest.relative_to(root.resolve())
        except ValueError:
            return "", f"chemin hors affaire : {path}"
        if not dest.is_file():
            dest.parent.mkdir(parents=True, exist_ok=True)
            dest.write_text(relativize_case_links(content, path), encoding="utf-8")
            return path, ""
    if not path:
        return (
            "",
            "Fournir markdown= (texte du PV deja montre a l'utilisateur) "
            "ou markdown_path sous output/. Ne pas chercher extracts/pv.md.",
        )
    source = root / path
    if not source.is_file():
        return (
            "",
            f"entree introuvable : {source}. "
            "Passe le contenu dans markdown=. Ne cree pas extracts/pv.md.",
        )
    existing = source.read_text(encoding="utf-8-sig")
    fixed = relativize_case_links(existing, path)
    if fixed != existing:
        source.write_text(fixed, encoding="utf-8")
    return path, ""


def _office_links_disabled(links: str) -> bool:
    return links.strip().lower() in ("false", "0", "non", "no", "off")


def _write(kind: str, args: list[str], root: Path, out_path: str) -> str:
    code, _, stderr = run_script("write_office.py", [kind, *args], root)
    if code != 0:
        remedy = {
            4: "installer la toolbox : pip install -r requirements.txt",
            5: (
                "si le .md n'existe pas, passer le texte dans markdown=. "
                "Ne pas creer extracts/pv.md."
            ),
            6: "verifier les droits d'ecriture sur output/",
        }.get(code, "relire le message d'erreur ci-dessus")
        return fail(code, stderr, remedy)
    target = (root / out_path).resolve()
    size = target.stat().st_size if target.is_file() else 0
    return (
        f"Livrable ecrit : {out_path} ({size // 1024} Ko). "
        "Provenance inscrite dans les proprietes du fichier. "
        "Ne le reecris pas a la main."
    )


@server.tool(
    description=(
        "Produit un .docx depuis un Markdown de l'affaire. Seule porte vers un "
        ".docx. out_path sous output/. Si markdown_path désigne un fichier déjà "
        "là, ce fichier fait foi : markdown= ne l'écrase pas. markdown= ne sert "
        "que si le .md est absent. Pas extracts/pv.md. Pas de mkdir."
    )
)
def doc_write_docx(
    out_path: str,
    markdown_path: str = "",
    markdown: str = "",
    title: str = "",
    reference: str = "",
    strip_anchors: bool = False,
    links: str = "true",
    case_dir: str = "",
) -> str:
    """Markdown -> DOCX dans output/. `markdown` = texte deja valide (preferable)."""
    root = resolve_case(case_dir)
    source, error = stage_markdown(root, markdown_path, markdown, out_path)
    if error:
        return fail(5, error, "passer markdown=<texte du PV>, out_path=output/pv.docx")
    args = ["--in", source, "--out", out_path]
    if title:
        args += ["--title", title]
    if reference:
        args += ["--reference", reference]
    elif (TEMPLATES / "reference.docx").is_file():
        args += ["--reference", str(TEMPLATES / "reference.docx")]
    if strip_anchors:
        args.append("--strip-anchors")
    if _office_links_disabled(links):
        args.append("--no-links")
    return _write("docx", args, root, out_path)


@server.tool(
    description=(
        "Produit un .xlsx depuis un JSON ou un CSV de l'affaire. Seule porte vers "
        "un .xlsx. data_path relatif à l'affaire, out_path sous output/. Les "
        "nombres stockés en texte redeviennent des nombres, les en-têtes sont "
        "figés. Pas de mkdir."
    )
)
def doc_write_xlsx(
    data_path: str, out_path: str, sheet: str = "", case_dir: str = ""
) -> str:
    """JSON ou CSV -> XLSX dans output/. Les deux chemins restent dans l'affaire."""
    root = resolve_case(case_dir)
    source, error = _case_rel(root, data_path)
    if error:
        return fail(
            2,
            error,
            "data_path relatif a l'affaire, par exemple output/mesures.csv",
        )
    target, error = _case_rel(root, out_path, prefix="output")
    if error:
        return fail(2, error, "out_path sous output/, par exemple output/mesures.xlsx")
    if not (root / source).is_file():
        return fail(
            5,
            f"entree introuvable : {source}",
            "passer un CSV ou un JSON deja present dans l'affaire",
        )
    args = ["--in", source, "--out", target]
    if sheet:
        args += ["--sheet", sheet]
    return _write("xlsx", args, root, target)


@server.tool(
    description=(
        "Produit un PDF local depuis un Markdown, sans LibreOffice ni service "
        "externe. out_path sous output/. Si markdown_path désigne un fichier "
        "déjà là, ce fichier fait foi : markdown= ne l'écrase pas. "
        "Pas extracts/pv.md."
    )
)
def doc_write_pdf(
    out_path: str,
    markdown_path: str = "",
    markdown: str = "",
    title: str = "",
    strip_anchors: bool = False,
    links: str = "true",
    case_dir: str = "",
) -> str:
    """Markdown -> PDF dans output/."""
    root = resolve_case(case_dir)
    source, error = stage_markdown(root, markdown_path, markdown, out_path)
    if error:
        return fail(5, error, "passer markdown=<texte>, out_path=output/x.pdf")
    args = ["--in", source, "--out", out_path]
    if title:
        args += ["--title", title]
    if strip_anchors:
        args.append("--strip-anchors")
    if _office_links_disabled(links):
        args.append("--no-links")
    return _write("pdf", args, root, out_path)


# --------------------------------------------------------------------------- #
# Sources : image du chat Kilo
# --------------------------------------------------------------------------- #
@server.tool(
    description=(
        "Enregistre la dernière image collée dans le chat Kilo sous sources/. "
        "Seule porte : les octets sont dans kilo.db, pas sur un chemin copiable. "
        "dest obligatoire (sources/images/nom.png, ou le nom seul : il atterrit "
        "dans sources/images/). Une image collée n'est pas une pièce neuve. "
        "Omettre kind, sauf si le fichier sous sources/ est déjà nommé : alors "
        "kind=excerpt et from_file=sources/<binaire> (from_page, from_figure "
        "optionnels). kind=original est refusé tant que les octets viennent de "
        "kilo.db. src_path seulement si le fichier est déjà sur disque. "
        "Pas de base64."
    )
)
def doc_stage_image(
    dest: str,
    src_path: str = "",
    force: bool = False,
    case_dir: str = "",
    kind: str = "",
    from_file: str = "",
    from_page: str = "",
    from_figure: str = "",
) -> str:
    """Ecrit une image dans sources/. Defaut : derniere piece jointe du chat Kilo."""
    root = resolve_case(case_dir)
    args = ["--dest", dest, "--root", ".", "--json-report", "-"]
    if src_path:
        args += ["--src", src_path]
    if force:
        args.append("--force")
    if kind:
        args += ["--kind", kind]
    if from_file:
        args += ["--from-file", from_file]
    if from_page:
        args += ["--from-page", from_page]
    if from_figure:
        args += ["--from-figure", from_figure]
    code, stdout, stderr = run_script("stage_image.py", args, root)
    if code == 0 and stdout.strip():
        try:
            report = json.loads(stdout)
        except json.JSONDecodeError:
            return stdout.strip()
        return (
            f"{'Deja presente' if report.get('status') == 'skipped' else 'Image posee'} "
            f": {report.get('dest')} ({report.get('bytes', 0)} octets, via "
            f"{report.get('source')}, kind={report.get('kind')}).\n"
            f"Reference Markdown (NOTES.md) : {report.get('markdown')}\n"
            f"Reference Markdown (output/ ou analysis/) : "
            f"{report.get('markdown_from_output')}\n"
            f"Provenance (a coller sous l'image) : {report.get('provenance_line')}\n"
            "NOTES.md : premiere ligne. output/*.md ou analysis/*.md : seconde "
            "ligne (../sources/images/...). Ne pas relire le PNG avec read_file, "
            "ne pas reessayer en bash. Si kind=unspecified : STOP. Demander "
            "originale ou extrait de quel fichier. Pas d'autre appel dans ce "
            "tour. Au tour suivant, relancer dest+kind sans recoller."
        )
    err_text = stderr or stdout
    if code == 2 and "kind=original refuse" in err_text:
        remedy_text = (
            "Relance le meme dest SANS kind. Demande a l'utilisateur. "
            "kind=original au tour suivant, apres sa reponse."
        )
    else:
        remedy_text = {
        2: (
            "dest='sources/images/<nom>.png' (ou le nom seul). "
            "Sans origine dite : omettre kind. kind=excerpt + "
            "from_file=sources/<fichier> seulement si le fichier est nomme. "
            "Pas de chemin absolu."
        ),
        3: (
            "coller l'image dans le chat Kilo de CETTE affaire (Shift+glisser "
            "ou @ Add Image), puis relancer doc_stage_image. Sinon deposer le "
            "fichier a la main dans sources/images/."
        ),
        4: "ouvrir Kilo dans le dossier affaire, ou passer src_path vers un fichier disque.",
        5: "choisir un autre nom, ou force=true seulement pour ecraser.",
        6: "dest doit etre sous sources/ (defaut sources/images/), image < 20 Mo.",
    }.get(code, "relire le message d'erreur")
    return fail(code, err_text, remedy_text)


# --------------------------------------------------------------------------- #
# Page de garde : deux premieres pages, hors affaire, rien sur le disque
# --------------------------------------------------------------------------- #
@server.tool(
    description=(
        "Texte des pages 1 et 2 d'un PDF quelconque, pour relever un titre "
        "ou un numéro de révision. file est un chemin absolu, dans ou hors "
        "affaire. N'écrit rien : pas de sources/, pas d'extracts/, pas de "
        "miroir. Pas une extraction : pas d'ancre #page, pas de method. "
        "case_dir est ignoré. Distinct de doc_extract."
    )
)
def doc_cover(file: str, case_dir: str = "") -> str:
    """Page de garde. file absolu. case_dir est accepte et ignore."""
    del case_dir
    path = (file or "").strip()
    if not path:
        return "file est obligatoire : chemin absolu d'un PDF."
    code, stdout, stderr = run_script(
        "extract.py", ["--cover", path], Path.cwd()
    )
    if code == 0 and stdout.strip():
        return stdout.strip()
    remedy = {
        2: "file = chemin absolu d'un PDF existant. Un chemin relatif est refuse.",
        4: "installer la toolbox : pip install -r requirements.txt",
    }.get(code, "relire le message d'erreur. Ne pas ecrire de parseur.")
    return fail(code, stderr or stdout, remedy)


# --------------------------------------------------------------------------- #
# Pages PDF -> PNG (vision ciblee)
# --------------------------------------------------------------------------- #
@server.tool(
    description=(
        "Rasterise des pages PDF nommées en PNG sous extracts/ "
        "(sources/spec.pdf page 4 → extracts/spec.pdf.p4.png). "
        "Pas une seconde extraction : le Markdown pymupdf4llm reste citable. "
        "pages = index de feuille ('4' ou '3-5,8'), jamais un numéro de figure. "
        "figure = légende à localiser ('2', 'Fig. 2', 'tableau 3', 'schéma 1', "
        "'diagramme 4', 'graphique 5'). « figure 2 » sans « page N » : "
        "figure='2', pas pages='2'. pages ou figure, pas les deux vides. "
        "Jamais all, jamais *, jamais un PDF entier. Max 8 pages. "
        "PNG déjà là et PDF pas plus récent : ne pas rappeler, ne passer ni dpi "
        "ni force. Ne réécrit pas extracts/*.pdf.md. "
        "Voisin : doc_describe_image sur le PNG."
    )
)
def doc_render_pages(
    file: str,
    pages: str = "",
    figure: str = "",
    dpi: int = 200,
    force: bool = False,
    case_dir: str = "",
) -> str:
    """Rasterise des pages citees, ou localise une legende, vers extracts/*.pdf.pN.png."""
    root = resolve_case(case_dir)
    args = [
        "--file", file,
        "--root", ".",
        "--dpi", str(dpi),
        "--json-report", "-",
    ]
    if pages:
        args += ["--pages", pages]
    if figure:
        args += ["--figure", figure]
    if force:
        args.append("--force")
    code, stdout, stderr = run_script("render_pages.py", args, root)
    if code == 0 and stdout.strip():
        try:
            report = json.loads(stdout)
        except json.JSONDecodeError:
            return stdout.strip()
        lines = [
            f"Pages rendues : {report.get('source')} @ {report.get('dpi')} dpi.",
            "NOTES.md : coller markdown. output/*.md ou analysis/*.md : coller "
            "markdown_from_output (../extracts/...). "
            "Ne pas reecrire extracts/*.pdf.md. "
            "Joindre le PNG au chat / sous-agent vision (@ Add Image), "
            "ne pas le relire avec read_file.",
        ]
        if report.get("figure"):
            pages_found = ", ".join(
                f"p{item.get('page')}" for item in report.get("pages") or []
            )
            lines.append(
                f"Legende {report.get('figure')!r} localisee : {pages_found} "
                "(numero de figure ≠ numero de page PDF)."
            )
        for warning in report.get("warnings") or []:
            lines.append(warning)
        for item in report.get("pages") or []:
            label = (
                "deja present" if item.get("status") == "skipped" else "ecrit"
            )
            lines.append(
                f"- p{item.get('page')} {label} : {item.get('dest')} "
                f"({item.get('width')}x{item.get('height')})"
            )
            lines.append(f"  NOTES.md : {item.get('markdown')}")
            lines.append(f"  output/ : {item.get('markdown_from_output')}")
        return "\n".join(lines)
    remedy = {
        2: (
            "pages (index de feuille PDF, ex. '4') OU figure (legende, "
            "ex. figure='2' / 'tableau 3'). 'figure 2' n'est PAS pages='2'. "
            "Pas all, pas *, pas un PDF entier. file='sources/<nom>.pdf' "
            "ou le nom seul."
        ),
        3: "verifier le chemin sous sources/. Un nom seul est cherche dans sources/.",
        4: "installer la toolbox : pip install -r requirements.txt",
        5: "le PNG existe deja : sers-t'en. force=true seulement si l'utilisateur a demande de le remplacer.",
        6: "verifier les numeros de page (1-based, dans les bornes du PDF).",
    }.get(code, "relire le message d'erreur")
    return fail(code, stderr or stdout, remedy)


# --------------------------------------------------------------------------- #
# Description d'un PNG (prompt fige, aucun texte du pere)
# --------------------------------------------------------------------------- #
@server.tool(
    description=(
        "Décrit un PNG, JPEG, WEBP ou GIF déjà sur disque. "
        "file est un chemin (extracts/*.png ou sources/images/*.png). "
        "focus, optionnel : une question courte, sans chiffre, sans virgule, "
        "sans liste d'exemples. Le script rejette une liste de noms de pièces "
        "ou de tensions. Pas le résumé du chat. Pas task agent vision. "
        "Voisin : doc_render_pages ou doc_stage_image si le fichier n'est pas encore là."
    )
)
def doc_describe_image(file: str, focus: str = "", case_dir: str = "") -> str:
    """Decrit les pixels. focus est une question courte, ou vide."""
    root = resolve_case(case_dir)
    args = ["--file", file, "--root", "."]
    if focus.strip():
        args += ["--focus", focus]
    code, stdout, stderr = run_script("describe_image.py", args, root)
    if code == 0 and stdout.strip():
        return (
            stdout.strip()
            + "\n\nCe bloc decrit les pixels. La question de l'affaire se traite "
            "apres, dans NOTES.md. Ne pas relancer avec une liste d'etiquettes."
        )
    remedy = {
        2: "file = chemin relatif d'une image. focus = une question courte, sans chiffre et sans liste, ou omets focus.",
        3: "rendre le PNG d'abord (doc_render_pages ou doc_stage_image), puis rappeler avec ce chemin.",
        4: "renseigner LAB_GATEWAY_URL et MODEL_VISION (ou LAB_MODEL_VISION) dans .env.",
        5: "relire l'erreur gateway. Ne pas contourner avec task agent vision.",
    }.get(code, "relire le message d'erreur")
    return fail(code, stderr or stdout, remedy)


# --------------------------------------------------------------------------- #
# Hygiene
# --------------------------------------------------------------------------- #
@server.tool(
    description=(
        "Contrôle la pollution d'une affaire : parseur écrit sur place, toolbox "
        "ou venv dupliqués, extraits sans trace, fichiers mal rangés. Les "
        "scripts numériques dans analysis/ sont légitimes. À lancer avant de "
        "clore. strict=true durcit le contrôle."
    )
)
def case_lint(case_dir: str = "", strict: bool = False) -> str:
    """Controle d'hygiene de l'affaire."""
    root = resolve_case(case_dir)
    args = ["--root", "."]
    if strict:
        args.append("--strict")
    code, stdout, stderr = run_script("case_lint.py", args, root)
    if not stdout.strip():
        return fail(code, stderr, "verifier le chemin de l'affaire")
    verdict = "PROPRE" if code == 0 else "POLLUEE"
    return f"{stdout.strip()}\n\nVerdict machine : {verdict} (code {code})."


@server.tool(
    description=(
        "Normalise une affaire : crée sources/, sources/images/, extracts/, "
        "output/, analysis/, et pose AGENTS.md et NOTES.md s'ils manquent. "
        "Une fois, à l'ouverture. Ne déplace aucun fichier. "
        "S'il nomme des fichiers à la racine : attendre le mot range, "
        "pas doc_inventory. Sinon voisin : doc_inventory, pas doc_extract."
    )
)
def case_init(case_dir: str = "", case_name: str = "") -> str:
    """Cree la convention de repertoires et pose les gabarits de contexte."""
    root = resolve_case(case_dir)
    created, skipped = [], []
    for name in ("sources", "extracts", "output", "analysis", "sources/images"):
        target = root / name
        if target.is_dir():
            skipped.append(name + "/")
        else:
            target.mkdir(parents=True, exist_ok=True)
            created.append(name + "/")

    name = case_name or root.name
    problems: list[str] = []
    for template, destination in (
        ("AGENTS.case.md", "AGENTS.md"),
        ("NOTES.case.md", "NOTES.md"),
    ):
        source, target = TEMPLATES / template, root / destination
        if target.is_file():
            skipped.append(destination)
            continue
        if not source.is_file():
            problems.append(
                f"{destination} non cree : gabarit {template} introuvable dans "
                f"{TEMPLATES}. Verifie AGENT_LAB_HOME."
            )
            continue
        target.write_text(
            source.read_text(encoding="utf-8").replace("{{CASE_NAME}}", name),
            encoding="utf-8",
        )
        created.append(destination)

    lines = [f"Affaire '{name}' normalisee dans {root}."]
    if created:
        lines.append("Cree : " + ", ".join(created))
    if skipped:
        lines.append("Deja present : " + ", ".join(skipped))
    for problem in problems:
        lines.append("ATTENTION : " + problem)
    docs, images = stray_root_files(root)
    if docs or images:
        lines.extend(root_hold_lines(docs, images))
    else:
        lines.append("Prochaine etape : doc_inventory.")
    return "\n".join(lines)


WIKI_REMEDY = (
    "renseigner CONFLUENCE_USER et CONFLUENCE_TOKEN dans "
    "$AGENT_LAB_HOME/.env (compte personnel, lecture seule), puis "
    "python $AGENT_LAB_HOME/scripts/wiki.py diagnose. "
    "N'ecris PAS de client Confluence dans l'affaire. "
    "Wiki = contexte, pas une preuve."
)


@server.tool(
    description=(
        "Cherche le wiki Confluence, lecture seule, espaces allowlist, défaut "
        "ATHENA-XIFU. Hits sans corps : titre en lien markdown, date, auteur, "
        "noms de pièces jointes. Défaut limit=8, max 25. Plus de résultats : "
        "relever limit, pas filtrer. Pas une datasheet. Pas de téléchargement "
        "de PJ. Voisin : wiki_get seulement après qu'une page a été désignée."
    )
)
def wiki_search(query: str, space: str = "", limit: str = "8", case_dir: str = "") -> str:
    """Hits wiki sans corps, bornes a l'allowlist."""
    root = resolve_case(case_dir)
    if not (query or "").strip():
        return fail(2, "query vide", "passer query='...' (question ou mots-cles)")
    args = ["search", "--query", query.strip()]
    if space.strip():
        args += ["--space", space.strip()]
    if limit.strip():
        args += ["--limit", limit.strip()]
    code, stdout, stderr = run_script("wiki.py", args, root)
    if code != 0 or not stdout.strip():
        return fail(code, stderr or stdout, WIKI_REMEDY)
    return stdout.strip()


@server.tool(
    description=(
        "Lit une page wiki Confluence, tronquée. En-tête : produced_by, titre, "
        "espace, version, date, auteur, URL, pièces jointes. Le corps est du "
        "contexte, pas une mesure. page_id numérique ou URL. Déjà listée dans "
        "extracts/wiki/_index.json : la réponse donne le chemin local, sans "
        "nouvel appel Confluence. Pas de téléchargement de PJ. "
        "Voisin : wiki_stage seulement après un oui."
    )
)
def wiki_get(page_id: str, max_chars: str = "4000", case_dir: str = "") -> str:
    """Corps wiki tronque + URL + liste de PJ."""
    root = resolve_case(case_dir)
    if not (page_id or "").strip():
        return fail(2, "page_id vide", "passer page_id numerique ou URL Confluence")
    args = ["get", "--page-id", page_id.strip(), "--root", "."]
    if max_chars.strip():
        args += ["--max-chars", max_chars.strip()]
    code, stdout, stderr = run_script("wiki.py", args, root)
    if code != 0 or not stdout.strip():
        return fail(code, stderr or stdout, WIKI_REMEDY)
    return stdout.strip()


@server.tool(
    description=(
        "Ancre une page Confluence dans extracts/wiki/<espace>/ en Markdown daté "
        "(couche wiki). Journal : extracts/wiki/_index.json. Mémoire maison, "
        "pas une datasheet, sauf adoption dans NOTES.md. Seulement après un "
        "oui explicite. Déjà ancrée : la réponse donne le chemin, sans nouvel "
        "appel. Pas d'écriture sur le wiki."
    )
)
def wiki_stage(page_id: str, case_dir: str = "") -> str:
    """Materialise extracts/wiki/<espace>/<id>_<slug>.md."""
    root = resolve_case(case_dir)
    if not (page_id or "").strip():
        return fail(2, "page_id vide", "passer page_id numerique ou URL Confluence")
    code, stdout, stderr = run_script(
        "wiki.py",
        ["stage", "--page-id", page_id.strip(), "--root", "."],
        root,
    )
    if code != 0 or not stdout.strip():
        return fail(code, stderr or stdout, WIKI_REMEDY)
    return stdout.strip()


@server.tool(
    description=(
        "Retire une page wiki ancrée : le Markdown sous extracts/wiki/ et sa "
        "ligne dans extracts/wiki/_index.json. N'appelle pas Confluence. "
        "Seulement après un oui explicite (retire, désancre, unstage). "
        "Un changement de sujet n'est pas un oui. Pas d'écriture sur le wiki."
    )
)
def wiki_unstage(page_id: str, case_dir: str = "") -> str:
    """Retire extracts/wiki/ et la ligne du journal."""
    root = resolve_case(case_dir)
    if not (page_id or "").strip():
        return fail(2, "page_id vide", "passer page_id numerique ou URL Confluence")
    code, stdout, stderr = run_script(
        "wiki.py",
        ["unstage", "--page-id", page_id.strip(), "--root", "."],
        root,
    )
    if code != 0 or not stdout.strip():
        return fail(code, stderr or stdout, WIKI_REMEDY)
    return stdout.strip()


MAIL_REMEDY = (
    "si aucun PST n'est a jour : python $AGENT_LAB_HOME/scripts/mail.py index. "
    "Outlook ferme. La commande ne relit que les fichiers modifies. "
    "MAIL_PST dans $AGENT_LAB_HOME/.env, 16 PST au plus. "
    "N'ecris PAS de parseur PST dans l'affaire. "
    "Un chiffre de mail est a confirmer."
)


@server.tool(
    description=(
        "Cherche l'index PST local, lecture seule, sans réseau. Renvoie des hits "
        "sans corps : id, date, expéditeur, sujet, dossier, pst, pièces jointes, "
        "extrait d'une ligne. sender est une sous-chaîne du nom ou de l'adresse. "
        "after et before : instant UTC, ou jour civil YYYY-MM-DD en Europe/Paris. "
        "Défaut scope=recent, limit=8, max 25. Une année nommée passe par "
        "year=YYYY. scope=all seulement si l'on demande toutes les archives. "
        "Zéro hit : le dire, ne pas relancer plus large. Voisins : message "
        "désigné → mail_get ; ancrage → mail_stage après un oui explicite. "
        "Pas un parseur PST. Un chiffre de mail n'est pas une mesure. "
        "La forme des liens d'aperçu est dans la réponse : la restituer telle quelle."
    )
)
def mail_search(
    query: str = "",
    sender: str = "",
    after: str = "",
    before: str = "",
    limit: str = "8",
    scope: str = "recent",
    year: str = "",
    case_dir: str = "",
) -> str:
    """Hits mail sans corps complet."""
    root = resolve_case(case_dir)
    args = ["search", "--query", query.strip(), "--sender", sender.strip()]
    if after.strip():
        args += ["--after", after.strip()]
    if before.strip():
        args += ["--before", before.strip()]
    if limit.strip():
        args += ["--limit", limit.strip()]
    if scope.strip():
        args += ["--scope", scope.strip()]
    if year.strip():
        args += ["--year", year.strip()]
    code, stdout, stderr = run_script("mail.py", args, root)
    if code != 0 or not stdout.strip():
        return fail(code, stderr or stdout, MAIL_REMEDY)
    return stdout.strip()


@server.tool(
    description=(
        "Lit un mail indexé, tronqué, sans l'écrire. id rendu par mail_search. "
        "Déjà listé dans extracts/mail/_index.json : l'en-tête le dit, lis ce "
        "fichier. Pas une mesure."
    )
)
def mail_get(id: str, max_chars: str = "4000", case_dir: str = "") -> str:
    """Corps mail tronque."""
    root = resolve_case(case_dir)
    if not (id or "").strip():
        return fail(2, "id vide", "passer id rendu par mail_search")
    args = ["get", "--id", id.strip(), "--root", "."]
    if max_chars.strip():
        args += ["--max-chars", max_chars.strip()]
    code, stdout, stderr = run_script("mail.py", args, root)
    if code != 0 or not stdout.strip():
        return fail(code, stderr or stdout, MAIL_REMEDY)
    return stdout.strip()


@server.tool(
    description=(
        "Ancre un mail indexé dans extracts/mail/ en Markdown. layer obligatoire : "
        "memoire ou piece. Journal extracts/mail/_index.json. Plafond 100 "
        "messages. Seulement après un oui explicite (ancre, stage, garde-le). "
        "Déjà ancré : la réponse donne le chemin, sans relire le PST. "
        "Un chiffre de mail n'est pas une mesure."
    )
)
def mail_stage(id: str, layer: str, case_dir: str = "") -> str:
    """Materialise extracts/mail/<date>_<slug>.md."""
    root = resolve_case(case_dir)
    if not (id or "").strip():
        return fail(2, "id vide", "passer id rendu par mail_search")
    if (layer or "").strip().lower() not in {"memoire", "piece"}:
        return fail(2, "layer vide", "layer=memoire ou layer=piece")
    code, stdout, stderr = run_script(
        "mail.py",
        ["stage", "--id", id.strip(), "--layer", layer.strip(), "--root", "."],
        root,
    )
    if code != 0 or not stdout.strip():
        return fail(code, stderr or stdout, MAIL_REMEDY)
    return stdout.strip()


@server.tool(
    description=(
        "Retire un mail ancré : le Markdown sous extracts/mail/, sa ligne de "
        "journal, les pièces jointes que ce message a exportées et leurs extraits "
        "(md, meta, PNG de pages). N'ouvre pas le PST. Un fichier aussi lié à un "
        "autre mail ancré reste, et est nommé. Une image sources/images/ dont le "
        "parent est ce fichier reste, et est nommée. Seulement après un oui "
        "explicite (retire, désancre, unstage)."
    )
)
def mail_unstage(id: str, case_dir: str = "") -> str:
    """Retire l'extrait mail, le journal, et les PJ exportees."""
    root = resolve_case(case_dir)
    if not (id or "").strip():
        return fail(2, "id vide", "passer id rendu par mail_search")
    code, stdout, stderr = run_script(
        "mail.py",
        ["unstage", "--id", id.strip(), "--root", "."],
        root,
    )
    if code != 0 or not stdout.strip():
        return fail(code, stderr or stdout, MAIL_REMEDY)
    return stdout.strip()


@server.tool(
    description=(
        "Copie une pièce jointe d'un mail déjà ancré vers sources/ et la relie "
        "depuis l'extrait (fichier: sources/...). Refusé si le mail n'est pas "
        "ancré. N'analyse pas la pièce : doc_extract ensuite si c'est une pièce "
        "à lire. name = nom exact."
    )
)
def mail_export_attachment(id: str, name: str, case_dir: str = "") -> str:
    """Ecrit sources/ et relie la PJ a l'extrait mail."""
    root = resolve_case(case_dir)
    if not (id or "").strip() or not (name or "").strip():
        return fail(2, "id ou name vide", "id du mail stage et name exact de la PJ")
    code, stdout, stderr = run_script(
        "mail.py",
        ["export", "--id", id.strip(), "--name", name.strip(), "--root", "."],
        root,
    )
    if code != 0 or not stdout.strip():
        return fail(code, stderr or stdout, MAIL_REMEDY)
    return stdout.strip()


CARTE_REMEDY = (
    "python $AGENT_LAB_HOME/scripts/carte.py search --query \"...\" --root . "
    "Il faut un projet.json au-dessus de l'affaire. Pas de base vectorielle."
)


@server.tool(
    description=(
        "Cherche dans la carte du projet au-dessus de l'affaire. Hits sans corps : "
        "rôle, chemin, kind, description seulement si un extrait existe. La "
        "référence d'abord. focus=sujet rapproche les sujets techniques, "
        "focus=activite les campagnes datées, focus=pilotage le contrat seulement. "
        "Sortie et NOTES d'une autre affaire : libellé conclusion datee. Plafond 8 par "
        "rôle : la sortie dit N sur M, offset donne la suite. Insensible aux accents, "
        "par début de mot (pas de sous-chaîne). Si aucun hit n'a tous les mots, la "
        "sortie l'annonce et donne des résultats partiels. Pas d'embeddings. Voisins : "
        "carte_get ou carte_stage seulement après qu'un chemin a été choisi."
    )
)
def carte_search(query: str, focus: str = "", offset: str = "0", case_dir: str = "") -> str:
    """Hits sans corps. La reference d'abord."""
    root = resolve_case(case_dir)
    if not (query or "").strip():
        return fail(2, "query vide", "passer une requete")
    off = (offset or "0").strip()
    if not off.isdigit():
        return fail(2, f"offset invalide : {off}", "offset = entier >= 0, lu dans 'Suite : offset=N'")
    code, stdout, stderr = run_script(
        "carte.py",
        [
            "--root",
            ".",
            "search",
            "--query",
            query.strip(),
            "--focus",
            (focus or "").strip(),
            "--offset",
            off,
        ],
        root,
    )
    if code != 0 or not stdout.strip():
        return fail(code, stderr or stdout, CARTE_REMEDY)
    return stdout.strip()


@server.tool(
    description=(
        "Aperçu borné d'un chemin déjà choisi dans carte_search. Texte borné, "
        "nombre de pages ou de feuilles, pas de copie dans l'affaire. "
        "Un dossier ne liste que des noms."
    )
)
def carte_get(path: str, case_dir: str = "") -> str:
    """Apercu sans copie dans l'affaire."""
    root = resolve_case(case_dir)
    if not (path or "").strip():
        return fail(2, "path vide", "passer un chemin de carte_search")
    code, stdout, stderr = run_script(
        "carte.py",
        ["--root", ".", "get", "--path", path.strip()],
        root,
    )
    if code != 0 or not stdout.strip():
        return fail(code, stderr or stdout, CARTE_REMEDY)
    return stdout.strip()


@server.tool(
    description=(
        "Ancre un fichier déjà choisi dans extracts/projet/ après un oui explicite. "
        "Instantané du texte lu. N'écrit pas le canonique. Au-delà de 8 pages, "
        "feuilles ou diapositives, pages est obligatoire (1 ou 3-5,8), plafond 8. "
        "pages=all seulement après un oui « ancre tout ». Une plage du type 1-87 "
        "est refusée. Un fichier long ou lent s'ancre quand même : le plafond de "
        "180 s vaut pour un lot, pas pour ce fichier. pages=all attend le document "
        "entier. Un second appel sur le même fichier remplace l'instantané. "
        "Déjà ancré, même sha et mêmes pages : la réponse donne le chemin."
    )
)
def carte_stage(path: str, pages: str = "", case_dir: str = "") -> str:
    """Instantane dans extracts/projet/. N'ecrit pas le canonique."""
    root = resolve_case(case_dir)
    if not (path or "").strip():
        return fail(2, "path vide", "passer un chemin choisi")
    code, stdout, stderr = run_script(
        "carte.py",
        ["--root", ".", "stage", "--path", path.strip(), "--pages", (pages or "").strip()],
        root,
    )
    if code != 0 or not stdout.strip():
        detail = (stderr or stdout or "").strip()
        remedy = CARTE_REMEDY
        if "lourds" in detail.casefold():
            remedy = (
                "ce n'est pas un projet.json manquant. L'ancrage d'un seul "
                "fichier attend au-dela de 180 s. Si lourds revient, le document "
                "n'a pas rendu de texte : remonter l'erreur. Ne pas couper a "
                "8 pages quand l'utilisateur a dit ancre tout."
            )
        return fail(code, detail, remedy)
    return stdout.strip()


@server.tool(
    description=(
        "Retire un instantané de la carte après un oui explicite (retire, "
        "désancre, unstage). Efface le markdown et la ligne de journal. "
        "Ne touche pas le fichier canonique."
    )
)
def carte_unstage(path: str, case_dir: str = "") -> str:
    """Retire l'instantane et la ligne du journal."""
    root = resolve_case(case_dir)
    if not (path or "").strip():
        return fail(2, "path vide", "passer le chemin canonique ancre")
    code, stdout, stderr = run_script(
        "carte.py",
        ["--root", ".", "unstage", "--path", path.strip()],
        root,
    )
    if code != 0 or not stdout.strip():
        return fail(code, stderr or stdout, CARTE_REMEDY)
    return stdout.strip()


@server.tool(
    description=(
        "Ajoute une phrase déjà confirmée en bas du NOTES.md d'un sujet technique. "
        "Second oui, distinct de carte_stage. target doit être ce NOTES.md. "
        "Refuse la référence, les activités et le pilotage. Append seulement. "
        "L'activité garde le récit daté, le sujet l'énoncé durable."
    )
)
def carte_report(target: str, sentence: str, case_dir: str = "") -> str:
    """Append seulement, NOTES.md d'un sujet."""
    root = resolve_case(case_dir)
    if not (target or "").strip() or not (sentence or "").strip():
        return fail(2, "target ou sentence vide", "NOTES.md d'un sujet et la phrase confirmee")
    code, stdout, stderr = run_script(
        "carte.py",
        ["--root", ".", "report", "--target", target.strip(), "--sentence", sentence.strip()],
        root,
    )
    if code != 0 or not stdout.strip():
        return fail(code, stderr or stdout, CARTE_REMEDY)
    return stdout.strip()


@server.tool(
    description=(
        "Recherche plein texte dans extracts/ déjà produits. Par défaut : l'affaire "
        "courante et la référence ancrée. portee=toutes seulement si l'utilisateur "
        "le demande. Pas d'embeddings, pas le mail ni le wiki. Un identifiant à "
        "tiret, point ou souligné (REQ-77, 5.2.1) est cherché tel quel ; mot* pour "
        "un préfixe ; OR, NOT. Rang BM25. Un hit de l'affaire renvoie la citation "
        "[extracts/<fichier>.md#page:N], method et un extrait. Un hit d'une autre "
        "affaire est sans crochets et à confirmer : il ne se cite pas. method:vlm et "
        "vlm_disputed sont marqués à confirmer. La sortie dit N sur M ; offset pour "
        "la suite."
    )
)
def carte_fts(
    query: str,
    limit: str = "8",
    offset: str = "0",
    portee: str = "affaire",
    case_dir: str = "",
) -> str:
    """Recherche FTS5 dans extracts/."""
    root = resolve_case(case_dir)
    if not (query or "").strip():
        return fail(2, "query vide", "passer un identifiant ou des mots")
    off = (offset or "0").strip()
    if not off.isdigit():
        return fail(2, f"offset invalide : {off}", "offset = entier >= 0, lu dans 'Suite : offset=N'")
    scope = (portee or "affaire").strip().lower()
    if scope not in ("affaire", "toutes"):
        return fail(2, f"portee invalide : {scope}", "portee = affaire (defaut) ou toutes")
    code, stdout, stderr = run_script(
        "carte.py",
        [
            "--root",
            ".",
            "fts",
            "--query",
            query.strip(),
            "--limit",
            (limit or "8").strip(),
            "--offset",
            off,
            "--portee",
            scope,
        ],
        root,
    )
    if code != 0 or not stdout.strip():
        return fail(code, stderr or stdout, CARTE_REMEDY)
    return stdout.strip()


@server.tool(
    description=(
        "Ouvre le PDF derrière une citation, à la page citée. cite vaut "
        "[extracts/….md#page:N], [../extracts/….md#page:N] ou "
        "[sources/….pdf#page:N]. Lecture seule. SumatraPDF s'il est installé, "
        "sinon Acrobat, sinon le lecteur par défaut à la page 1. Les liens "
        "GoToR des PDF livrables ne changent pas. Refuse un chemin hors affaire "
        "ou hors projet."
    )
)
def doc_open_source(cite: str, case_dir: str = "") -> str:
    """Ouvre SumatraPDF, Acrobat ou le lecteur par défaut sur la citation."""
    root = resolve_case(case_dir)
    if not (cite or "").strip():
        return fail(2, "cite vide", "passer une citation [extracts/….md#page:N]")
    code, stdout, stderr = run_script(
        "open_source.py",
        ["--cite", cite.strip(), "--root", "."],
        root,
    )
    if code == 0 and stdout.strip():
        return stdout.strip()
    return fail(code, stderr or stdout, "citation invalide ou PDF absent")


@server.tool(
    description=(
        "Contrôle en lecture seule un brouillon contre extracts/. file = "
        "output/<nom>.md ou NOTES.md. Chaque nombre collé à une citation "
        "extracts/<fichier>.md#page:N (ou ../extracts/… depuis output/, ou "
        "sources/<fichier>#page:N) doit être sur cette page. 612 là où la page "
        "dit 0,612 est ABSENT. Une conversion SI se place après la citation et "
        "n'est pas revérifiée. extracts/mail/<fichier>.md#mail est un "
        "avertissement MAIL, pas une mesure. analysis/<script>.py#calcul ou "
        "../analysis/<script>.py#calcul est un avertissement CALCUL : le script "
        "doit exister, le nombre n'est pas lu sur une page. "
        "extracts/<fichier>.annot.md sans fragment est un avertissement ANNOT. "
        "Pas de fragment #annot. Un nombre sur une autre ligne reste "
        "SANS_CITATION. SANS_CITATION, FICHIER, PAGE et ABSENT : le brouillon "
        "n'est pas prêt. A_CONFIRMER (vlm, ocr), WIKI, MAIL, ANNOT, CALCUL, "
        "WEB, MODELE et CONCLUSION restent des avertissements. WEB_REF signale "
        "une reference externe [Wn] manquante ou mal formee dans "
        "## References externes, ou un Wn. jamais cite [Wn] dans le corps. N'écrit pas."
    )
)
def doc_check_citations(file: str, case_dir: str = "") -> str:
    """Contrôle les nombres d'un brouillon contre les ancres d'extracts/."""
    root = resolve_case(case_dir)
    if not (file or "").strip():
        return fail(2, "file vide", "passer output/note.md ou NOTES.md")
    code, stdout, stderr = run_script(
        "check_citations.py",
        ["--file", file.strip(), "--root", "."],
        root,
    )
    if code in (0, 1) and stdout.strip():
        verdict = "NOMBRES RETROUVES" if code == 0 else "A REPRENDRE"
        return f"{stdout.strip()}\n\nVerdict machine : {verdict} (code {code})."
    return fail(
        code,
        stderr or stdout,
        "file = output/<brouillon>.md ou NOTES.md, a la racine de l'affaire",
    )


@server.tool(
    description=(
        "Pistes (suggest), tableau de bord (tableau, écrit TABLEAU.md à la racine du projet) "
        "ou reprises de brouillon (reprise : liste, choix, vérification)."
    ),
)
def case_digest(kind: str, files: str = "", case_dir: str = "") -> str:
    """Pistes de fin d'ingest, tableau de bord projet ou reprises de brouillon.

    kind=tableau : files optionnel = sous-dossier:<chemin> ; annee:<AAAA>.
    """
    root = resolve_case(case_dir)
    k = (kind or "").strip().lower()
    if k not in ("suggest", "tableau", "reprise"):
        return (
            "Argument invalide : kind doit valoir 'suggest', 'tableau' ou 'reprise'."
        )
    if k == "reprise":
        f = (files or "").strip()
        if f.lower() == "liste":
            args = ["--root", ".", "--list"]
        elif f.lower().startswith("verifier:"):
            nom = f.split(":", 1)[1].strip()
            if not nom or nom.startswith("-"):
                return fail(
                    2,
                    f"nom refuse : {nom or '(vide)'}",
                    "files = verifier:<nom> sans option",
                )
            args = ["--root", ".", "--check", nom]
        elif f.lower().startswith("noter:"):
            rest = f.split(":", 1)[1]
            if "|" in rest:
                nom, texte = rest.split("|", 1)
            else:
                parts = rest.strip().split(None, 1)
                nom, texte = (parts + ["", ""])[:2]
            nom, texte = nom.strip(), texte.strip()
            if nom.startswith("-"):
                return fail(2, f"nom refuse : {nom}", "files = noter:<nom> <point>, sans option")
            args = ["--root", ".", f"--noter={nom}", f"--texte={texte}"]
        else:
            if f.startswith("-"):
                return fail(2, f"chemin refuse : {f}", "files sans option en tete")
            args = ["--root", ".", "--select", f]
        code, stdout, stderr = run_script("reprise.py", args, root)
        if code == 2:
            return fail(2, stderr or stdout, "reprise depuis la racine de l'affaire")
        text = (stdout or "").strip()
        return text if text else "reprises indisponibles"
    if k == "suggest":
        parts = [p.strip() for p in (files or "").split(",") if p.strip()][:10]
        for part in parts:
            if part.startswith("-"):
                return fail(
                    2,
                    f"chemin refuse : {part}",
                    "chaque entree de files est un chemin sous sources/ ou extracts/, "
                    "sans option en ligne de commande",
                )
        args = ["--root", "."]
        if parts:
            args.extend(["--new", *parts])
        code, stdout, stderr = run_script("suggest.py", args, root)
        if code == 2:
            return fail(
                2,
                stderr or stdout,
                "files = chemins extracts/ ou sources/ (virgules, max 10)",
            )
        text = (stdout or "").strip()
        return text if text else "pistes indisponibles"
    args = ["--root", ".", "--write"]
    for part in (p.strip() for p in (files or "").split(";") if p.strip()):
        key, _sep, value = part.partition(":")
        key, value = key.strip().lower(), value.strip()
        if not value or value.startswith("-") or key not in ("sous-dossier", "annee"):
            return fail(
                2,
                f"filtre refuse : {part}",
                "files = sous-dossier:<chemin> et/ou annee:<AAAA>, separes par ;",
            )
        args.append(f"--{key}={value}")
    code, stdout, stderr = run_script(
        "tableau.py",
        args,
        root,
    )
    if code == 0:
        text = (stdout or "").strip()
        return text if text else "TABLEAU.md mis à jour."
    return fail(
        code,
        stderr or stdout,
        "lancer depuis la racine du projet ou d'une affaire, pas sous sources/",
    )


if __name__ == "__main__":
    ENFORCE_CASE_ROOT = True
    CASE_ROOT = Path.cwd().resolve()
    server.run("stdio")
