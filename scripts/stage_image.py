#!/usr/bin/env python3
"""
agent-lab :: stage_image.py  v2.2.0

Pose une image dans sources/images/ d'une affaire. Cas d'usage : une capture
colleee dans le chat Kilo, que l'agent ne peut ni ecrire (sources/** en deny)
ni retrouver (ce n'est pas un chemin disque).

Le binaire vit dans kilo.db, table part, type=file, mime=image/*, url=data:...
Le modele *voit* l'image ; il n'a pas les octets. Ce script les lit.

Un nom seul, ou sources/<nom>.png, va dans sources/images/. Un sous-dossier
explicite (sources/images/…, sources/lot2/…) est conserve.

Chaque PNG recoit un sidecar <nom>.png.meta.json : kind=original (piece neuve),
excerpt (vue d'un binaire deja sous sources/), ou unspecified si l'origine
n'est pas dite. kind=original est refuse tant que les octets viennent de
kilo.db : une image collee n'est pas une piece neuve. Si dest existe deja,
ne pas relire kilo.db : fusionner la provenance dans le sidecar.

Usage
-----
  stage_image.py --dest schema.png --root .
  stage_image.py --dest sources/images/schema.png --src C:\\Temp\\schema.png
  stage_image.py --dest sources/images/schema.png --kilo-db chemin\\kilo.db
  stage_image.py --dest schema.png --kind excerpt --from-file sources/spec.pdf --from-page 7 --from-figure 2 --root .

Codes de sortie
---------------
  0 ok (ou deja present, meme empreinte)
  2 usage
  3 aucune image de chat pour cette affaire
  4 kilo.db introuvable alors qu'il faudrait y puiser
  5 dest existe deja avec un contenu different (sauf --force)
  6 chemin hors sources/ ou ecriture impossible
"""
from __future__ import annotations

import argparse
import base64
import datetime as _dt
import hashlib
import json
import os
import re
import sqlite3
import sys
from pathlib import Path
from typing import Any
from urllib.parse import unquote, urlparse

VERSION = "2.2.0"
IMAGE_SUBDIR = "images"
IMAGE_EXT = {".png", ".jpg", ".jpeg", ".gif", ".webp", ".tif", ".tiff", ".bmp"}
MIME_EXT = {
    "image/png": ".png",
    "image/jpeg": ".jpg",
    "image/jpg": ".jpg",
    "image/gif": ".gif",
    "image/webp": ".webp",
    "image/tiff": ".tif",
    "image/bmp": ".bmp",
    "image/x-windows-bmp": ".bmp",
}
MAX_BYTES = 20 * 1024 * 1024
KIND_ORIGINAL = "original"
KIND_EXCERPT = "excerpt"
KIND_UNSPECIFIED = "unspecified"
KIND_ALIASES = {
    "": KIND_UNSPECIFIED,
    "unspecified": KIND_UNSPECIFIED,
    "original": KIND_ORIGINAL,
    "originale": KIND_ORIGINAL,
    "excerpt": KIND_EXCERPT,
    "extrait": KIND_EXCERPT,
}
FIGURE_NUMBER_RE = re.compile(r"^\d+[a-z]?$", re.IGNORECASE)


def fail(code: int, message: str) -> int:
    print(message, file=sys.stderr)
    return code


def norm_dir(path: Path | str) -> str:
    target = Path(path).expanduser()
    try:
        target = target.resolve()
    except OSError:
        pass
    return str(target).replace("\\", "/").rstrip("/").casefold()


def find_kilo_db(explicit: str = "") -> Path | None:
    if explicit:
        candidate = Path(explicit).expanduser()
        return candidate if candidate.is_file() else None
    env = os.environ.get("KILO_DB", "").strip()
    if env:
        candidate = Path(env).expanduser()
        if candidate.is_file():
            return candidate
    candidates: list[Path] = []
    xdg = os.environ.get("XDG_DATA_HOME", "").strip()
    if xdg:
        candidates.append(Path(xdg) / "kilo" / "kilo.db")
    candidates.append(Path.home() / ".local" / "share" / "kilo" / "kilo.db")
    for candidate in candidates:
        if candidate.is_file():
            return candidate
    return None


def path_from_file_url(url: str) -> Path:
    parsed = urlparse(url)
    raw = unquote(parsed.path)
    if os.name == "nt" and raw.startswith("/") and len(raw) >= 3 and raw[2] == ":":
        raw = raw[1:]
    return Path(raw)


def decode_data_url(url: str) -> tuple[bytes, str]:
    if not url.startswith("data:"):
        raise ValueError("pas une data URL")
    header, _, payload = url.partition(",")
    mime = header[5:].split(";", 1)[0].strip().lower()
    if ";base64" not in header.lower():
        raise ValueError("data URL non base64")
    return base64.b64decode(payload), mime


def decode_payload(raw: str) -> tuple[bytes, str]:
    text = (raw or "").strip()
    if not text:
        raise ValueError("payload vide")
    if text.startswith("data:"):
        return decode_data_url(text)
    if text.startswith("file:"):
        path = path_from_file_url(text)
        if not path.is_file():
            raise ValueError(f"fichier de la data URL introuvable : {path}")
        return path.read_bytes(), ""
    return base64.b64decode(text), ""


def resolve_dest(raw: str, root: Path) -> tuple[Path | None, str]:
    name = (raw or "").strip().replace("\\", "/")
    hint = "fournir dest=sources/images/<nom>.png (un nom seul suffit)."
    if not name:
        return None, hint
    if name.startswith("/") or (len(name) >= 2 and name[1] == ":"):
        return None, "dest doit etre relatif a l'affaire, pas un chemin absolu."
    parts = [p for p in name.split("/") if p]
    if not parts:
        return None, hint
    if ".." in parts:
        return None, "dest hors affaire : '..' refuse."
    if parts[0] == IMAGE_SUBDIR:
        parts = ["sources", *parts]
    elif parts[0] != "sources":
        if len(parts) > 1:
            return None, "dest doit etre sous sources/ (originaux, jamais output/)."
        parts = ["sources", IMAGE_SUBDIR, parts[0]]
    elif len(parts) == 1:
        return None, "dest doit etre un fichier, pas le dossier sources/."
    elif len(parts) == 2 and parts[1] != IMAGE_SUBDIR:
        parts = ["sources", IMAGE_SUBDIR, parts[1]]
    name = "/".join(parts)
    dest = (root / name).resolve()
    try:
        dest.relative_to(root.resolve())
    except ValueError:
        return None, f"chemin hors affaire : {name}"
    sources_root = (root / "sources").resolve()
    try:
        dest.relative_to(sources_root)
    except ValueError:
        return None, "dest doit etre sous sources/ (originaux, jamais output/)."
    images_root = sources_root / IMAGE_SUBDIR
    if dest in (sources_root, images_root) or not dest.name:
        return None, "dest doit etre un fichier, pas un dossier."
    suffix = dest.suffix.lower()
    if not suffix:
        return None, hint
    if suffix not in IMAGE_EXT:
        return None, f"extension refusee : {suffix}. Images : {' '.join(sorted(IMAGE_EXT))}"
    return dest, ""


def sidecar_path(dest: Path) -> Path:
    return dest.with_name(dest.name + ".meta.json")


def read_sidecar(dest: Path) -> dict[str, Any]:
    path = sidecar_path(dest)
    if not path.is_file():
        return {}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {}
    return data if isinstance(data, dict) else {}


def now_iso() -> str:
    return _dt.datetime.now(_dt.timezone.utc).astimezone().isoformat(timespec="seconds")


def resolve_parent(
    raw: str, root: Path, dest: Path
) -> tuple[str | None, str]:
    name = (raw or "").strip().replace("\\", "/")
    if not name:
        return None, "excerpt exige from_file=sources/<fichier> (binaire deja present)."
    if name.startswith("/") or (len(name) >= 2 and name[1] == ":"):
        return None, "from_file doit etre relatif a l'affaire, pas un chemin absolu."
    parts = [p for p in name.split("/") if p]
    if not parts or ".." in parts:
        return None, "from_file hors affaire : '..' refuse."
    if parts[0] != "sources":
        parts = ["sources", *parts]
    rel = "/".join(parts)
    parent = (root / rel).resolve()
    sources_root = (root / "sources").resolve()
    try:
        parent.relative_to(sources_root)
    except ValueError:
        return None, "from_file doit etre sous sources/."
    if not parent.is_file():
        return None, f"from_file introuvable : {rel}"
    if parent == dest.resolve():
        return None, "from_file ne peut pas etre l'image elle-meme."
    return parent.relative_to(root.resolve()).as_posix(), ""


def parse_page(raw: str) -> tuple[int | None, str]:
    text = (raw or "").strip()
    if not text:
        return None, ""
    if not text.isdigit() or int(text) < 1:
        return None, "from_page doit etre un entier >= 1 (ex. 7)."
    return int(text), ""


def normalize_kind(
    kind: str,
    from_file: str,
    from_page: str,
    from_figure: str,
) -> tuple[str, str]:
    raw = (kind or "").strip().lower()
    if raw not in KIND_ALIASES:
        allowed = "original | excerpt | unspecified"
        return "", f"kind inconnu : {kind!r}. Attendu : {allowed}."
    resolved = KIND_ALIASES[raw]
    has_file = bool((from_file or "").strip())
    has_locators = bool((from_page or "").strip() or (from_figure or "").strip())
    if resolved == KIND_UNSPECIFIED and has_file:
        resolved = KIND_EXCERPT
    if resolved == KIND_ORIGINAL and (has_file or has_locators):
        return (
            "",
            "kind=original n'accepte ni from_file ni from_page ni from_figure.",
        )
    if resolved == KIND_EXCERPT and not has_file:
        return "", "kind=excerpt exige from_file vers un binaire deja sous sources/."
    if resolved != KIND_EXCERPT and has_locators:
        return "", "from_page / from_figure seulement avec kind=excerpt."
    return resolved, ""


def provenance_line(
    kind: str,
    parent: str = "",
    page: int | None = None,
    figure: str = "",
) -> str:
    if kind == KIND_EXCERPT:
        bits = [f"Extrait de {parent}"]
        if page is not None:
            bits.append(f"p.{page}")
        fig = (figure or "").strip()
        if fig:
            bits.append(f"fig.{fig}" if FIGURE_NUMBER_RE.match(fig) else fig)
        return "*" + " ".join(bits) + ".*"
    if kind == KIND_ORIGINAL:
        return (
            "*Source originale (capture chat), pas un extrait d'un binaire "
            "de sources/.*"
        )
    return (
        "ATTENTION : provenance non renseignee. Originale, ou extrait de quel "
        "fichier / page / figure ?"
    )


def write_sidecar(dest: Path, payload: dict[str, Any]) -> None:
    sidecar_path(dest).write_text(
        json.dumps(payload, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )


def latest_chat_image(
    db: Path, case_dir: Path
) -> tuple[dict[str, Any] | None, str]:
    """Derniere piece jointe image de n'importe quelle session de cette affaire."""
    wanted = norm_dir(case_dir)
    try:
        con = sqlite3.connect(db.as_uri() + "?mode=ro", uri=True, timeout=8)
    except sqlite3.Error as exc:
        return None, f"kilo.db illisible : {exc}"
    con.row_factory = sqlite3.Row
    try:
        sessions = [
            row["id"]
            for row in con.execute("SELECT id, directory, path FROM session")
            if norm_dir(row["directory"] or "") == wanted
            or (row["path"] and norm_dir(row["path"]) == wanted)
        ]
        if not sessions:
            return None, (
                f"aucune session Kilo pour {case_dir}. "
                "Ouvre Kilo dans le dossier de l'affaire, colle l'image, relance."
            )
        placeholders = ",".join("?" * len(sessions))
        heads = con.execute(
            f"""
            SELECT id, time_created, substr(data, 1, 400) AS head
            FROM part
            WHERE session_id IN ({placeholders})
            ORDER BY time_created DESC
            LIMIT 400
            """,
            sessions,
        ).fetchall()
        chosen = None
        for row in heads:
            compact = (row["head"] or "").replace(" ", "").replace("\n", "")
            if '"type":"file"' not in compact:
                continue
            if '"mime":"image/' not in compact and "data:image/" not in compact:
                continue
            chosen = row["id"]
            break
        if not chosen:
            return None, (
                "aucune image dans le chat Kilo de cette affaire. "
                "Coller (ou Shift+glisser) l'image dans le chat, puis relancer "
                "doc_stage_image(dest=\"sources/images/nom.png\")."
            )
        blob = con.execute("SELECT data FROM part WHERE id = ?", (chosen,)).fetchone()
        payload = json.loads(blob["data"])
        url = str(payload.get("url") or "")
        mime = str(payload.get("mime") or "")
        filename = str(payload.get("filename") or "")
        if url.startswith("data:"):
            data, mime_from_url = decode_data_url(url)
            mime = mime or mime_from_url
        elif url.startswith("file:"):
            data = path_from_file_url(url).read_bytes()
        else:
            return None, f"url de piece jointe non geree : {url[:48]}"
        return {
            "bytes": data,
            "mime": mime,
            "filename": filename,
            "source": "kilo-session",
        }, ""
    except (sqlite3.Error, json.JSONDecodeError, ValueError, OSError) as exc:
        return None, f"lecture kilo.db : {exc}"
    finally:
        con.close()


def write_dest(dest: Path, data: bytes, force: bool) -> tuple[str, int]:
    if len(data) > MAX_BYTES:
        return f"image trop lourde ({len(data)} octets, max {MAX_BYTES}).", 6
    if not data:
        return "image vide.", 6
    digest = hashlib.sha256(data).hexdigest()
    dest.parent.mkdir(parents=True, exist_ok=True)
    if dest.is_file():
        existing = hashlib.sha256(dest.read_bytes()).hexdigest()
        if existing == digest:
            return "skipped", 0
        if not force:
            return (
                f"{dest.name} existe deja avec un autre contenu. "
                "Choisis un autre nom, ou force=true si tu veux ecraser."
            ), 5
    dest.write_bytes(data)
    return digest, 0


def image_markdown(rel: str, alt: str) -> dict[str, str]:
    rel = rel.replace("\\", "/")
    return {
        "markdown": f"![{alt}]({rel})",
        "markdown_from_output": f"![{alt}](../{rel})",
    }


def stage_image(
    root: Path,
    dest_name: str,
    src_path: str = "",
    data: str = "",
    kilo_db: str = "",
    force: bool = False,
    kind: str = "",
    from_file: str = "",
    from_page: str = "",
    from_figure: str = "",
) -> tuple[dict[str, Any] | None, str, int]:
    dest, error = resolve_dest(dest_name, root)
    if error or dest is None:
        return None, error, 2

    resolved_kind, kind_err = normalize_kind(kind, from_file, from_page, from_figure)
    if kind_err:
        return None, kind_err, 2

    parent_rel = ""
    page_n: int | None = None
    figure = (from_figure or "").strip()
    if resolved_kind == KIND_EXCERPT:
        parent_rel, parent_err = resolve_parent(from_file, root, dest)
        if parent_err or parent_rel is None:
            return None, parent_err, 2
        page_n, page_err = parse_page(from_page)
        if page_err:
            return None, page_err, 2

    origin = ""
    payload = b""
    mime = ""
    chat_name = ""
    meta_only = (
        dest.is_file()
        and not (data or "").strip()
        and not (src_path or "").strip()
        and not force
    )

    if meta_only:
        origin = "existing"
        old = read_sidecar(dest)
        chat_name = str(old.get("chat_filename") or "")
        if old.get("via"):
            origin = str(old["via"])
        status, code = "skipped", 0
    elif data.strip():
        try:
            payload, mime = decode_payload(data)
        except (ValueError, OSError) as exc:
            return None, f"payload invalide : {exc}", 2
        origin = "data"
    elif src_path.strip():
        source = Path(src_path).expanduser()
        if not source.is_file():
            return None, f"src introuvable : {source}", 2
        if source.suffix.lower() not in IMAGE_EXT:
            return None, f"src n'est pas une image : {source.suffix}", 2
        payload = source.read_bytes()
        origin = "src_path"
    else:
        if resolved_kind == KIND_ORIGINAL:
            return (
                None,
                "kind=original refuse sur le collage. Une image du chat n'est "
                "pas une piece neuve. Relance le meme dest SANS kind. Demande "
                "ensuite a l'utilisateur. kind=original seulement au tour "
                "suivant, apres sa reponse, quand le fichier existe deja.",
                2,
            )
        db = find_kilo_db(kilo_db)
        if db is None:
            return (
                None,
                "kilo.db introuvable. Coller l'image dans le chat Kilo de "
                "l'affaire, ou passer src_path vers un fichier deja sur disque. "
                "Ne pas utiliser Copy-Item / write_file : sources/ est en deny.",
                4,
            )
        found, err = latest_chat_image(db, root)
        if err or found is None:
            return None, err, 3
        payload = found["bytes"]
        mime = found["mime"]
        chat_name = found["filename"]
        origin = "kilo-session"

    if dest.suffix.lower() not in IMAGE_EXT:
        dest = dest.with_suffix(MIME_EXT.get(mime.lower(), ".png"))

    if not meta_only:
        status, code = write_dest(dest, payload, force)
        if code != 0:
            return None, status, code

    digest = hashlib.sha256(dest.read_bytes()).hexdigest()
    rel = dest.relative_to(root).as_posix()
    alt = dest.stem.replace("_", " ").replace("-", " ")
    refs = image_markdown(rel, alt)
    previous = read_sidecar(dest)
    if not chat_name:
        chat_name = str(previous.get("chat_filename") or "")
    via = origin if origin != "existing" else str(previous.get("via") or origin)
    staged_at = now_iso() if not meta_only else str(previous.get("staged_at") or now_iso())
    meta = {
        "produced_by": f"agent-lab/stage_image.py@{VERSION}",
        "kind": resolved_kind,
        "dest": rel,
        "parent": parent_rel,
        "page": page_n,
        "figure": figure,
        "via": via,
        "sha256": digest,
        "bytes": dest.stat().st_size,
        "staged_at": staged_at,
        "chat_filename": chat_name,
    }
    write_sidecar(dest, meta)
    report = {
        "tool": f"agent-lab/stage_image.py@{VERSION}",
        "status": "skipped" if status == "skipped" else "ok",
        "dest": rel,
        "bytes": dest.stat().st_size,
        "source": via,
        "chat_filename": chat_name,
        "kind": resolved_kind,
        "parent": parent_rel,
        "page": page_n,
        "figure": figure,
        "markdown": refs["markdown"],
        "markdown_from_output": refs["markdown_from_output"],
        "provenance_line": provenance_line(
            resolved_kind, parent_rel, page_n, figure
        ),
    }
    return report, "", 0


def render_report(report: dict[str, Any]) -> str:
    label = (
        "deja present, meme empreinte"
        if report["status"] == "skipped"
        else "image posee"
    )
    lines = [
        f"{label} : {report['dest']} ({report['bytes']} octets, via {report['source']}).",
        f"Reference Markdown (NOTES.md) : {report['markdown']}",
        f"Reference Markdown (output/ ou analysis/) : {report['markdown_from_output']}",
        f"Provenance : {report.get('provenance_line')}",
        "NOTES.md : premiere ligne. output/*.md ou analysis/*.md : seconde ligne "
        "(../sources/...), sinon le previsualiseur cherche output/sources/.",
        "Coller aussi la ligne Provenance sous l'image. Ne pas relire le PNG "
        "a la main : c'est une source, pas un extrait.",
    ]
    if report.get("chat_filename"):
        lines.append(f"Nom cote chat Kilo : {report['chat_filename']}")
    if report.get("kind") == KIND_UNSPECIFIED:
        lines.append(
            "STOP. Demande a l'utilisateur : originale, ou extrait de quel "
            "fichier de sources/ ? Pas d'autre appel dans ce tour. Au tour "
            "suivant : meme dest, kind=original ou kind=excerpt "
            "from_file=sources/<fichier>, sans recoller."
        )
    return "\n".join(lines)


def build_parser() -> argparse.ArgumentParser:
    ap = argparse.ArgumentParser(prog="stage_image.py", description=__doc__)
    ap.add_argument("--dest", required=True, help="sources/images/nom.png (ou le nom seul)")
    ap.add_argument("--root", default=".", help="racine de l'affaire")
    ap.add_argument("--src", default="", help="copier un fichier deja sur disque")
    ap.add_argument("--data", default="", help="data URL ou base64 (tests / repli)")
    ap.add_argument("--kilo-db", default="", help="chemin kilo.db (sinon auto)")
    ap.add_argument("--force", action="store_true", help="ecraser si le dest existe")
    ap.add_argument(
        "--kind",
        default="",
        help="original | excerpt | unspecified (defaut : unspecified, ou excerpt si --from-file)",
    )
    ap.add_argument(
        "--from-file",
        default="",
        help="parent sous sources/ (obligatoire si excerpt)",
    )
    ap.add_argument("--from-page", default="", help="index de feuille du parent (optionnel)")
    ap.add_argument("--from-figure", default="", help="legende : 2, tableau 3 (optionnel)")
    ap.add_argument("--json-report", default="", help="'-' pour stdout")
    return ap


def main(argv: list[str] | None = None) -> int:
    opts = build_parser().parse_args(argv)
    root = Path(opts.root).expanduser().resolve()
    report, error, code = stage_image(
        root,
        opts.dest,
        src_path=opts.src,
        data=opts.data,
        kilo_db=opts.kilo_db,
        force=opts.force,
        kind=opts.kind,
        from_file=opts.from_file,
        from_page=opts.from_page,
        from_figure=opts.from_figure,
    )
    if error:
        return fail(code, error)
    assert report is not None
    text = json.dumps(report, ensure_ascii=False, indent=2) if opts.json_report == "-" else render_report(report)
    print(text)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
