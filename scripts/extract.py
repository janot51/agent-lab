#!/usr/bin/env python3
"""
agent-lab :: extract.py  v2.0.2

Extraction documentaire globale, idempotente, tracable. Un seul moteur PDF :
PyMuPDF. Tout format binaire d'une affaire passe par ici, et par ici seulement.

Principes
---------
1. MIROIR DE CHEMIN : sources/a/b.pdf -> extracts/a/b.pdf.md (+ .meta.json).
   L'extension reste visible, l'ancre de citation est le chemin relatif, donc
   deux fichiers de meme nom dans deux sous-repertoires ne se marchent pas dessus.
2. METHODE TRACEE PAR PAGE : <!-- page:13 method:native -->. La methode est un
   NIVEAU DE CONFIANCE, pas une note technique :
     native  texte issu des coordonnees du PDF. Echec = texte absent ou charabia.
     layout  texte + tableaux reconstruits par le moteur de mise en page ONNX.
             Echec = ordre de lecture perturbe sur une page multi-colonnes.
     vlm     transcription par un modele de vision. Echec = NOMBRE PLAUSIBLE ET
             FAUX. Jamais dans un livrable sans seconde lecture.
     ocr     couche texte deja presente dans le PDF, produite par un OCR tiers.
3. IDEMPOTENCE : empreinte SHA-256 de la source. Tant que les octets n'ont pas
   change, une reextraction sans --force ne refait rien, meme si layout ou vlm
   different. --force sur ce seul fichier casse le cache.

Strategie PDF, verifiee sur fixtures
------------------------------------
Les deux moteurs de pymupdf4llm n'echouent pas au meme endroit :
  - moteur geometrique : respecte l'ordre de lecture multi-colonnes, mais perd
    la structure des tableaux SANS filets.
  - moteur ONNX (pymupdf.layout) : reconstruit les tableaux sans filets en vrai
    tableau Markdown, mais desordonne les sections d'une page a deux colonnes.
Donc : passe geometrique sur toutes les pages, puis moteur ONNX sur les SEULES
pages suspectees de contenir un tableau (tableau detecte ou densite numerique
elevee). C'est le sens de --layout auto, le defaut.

Usage
-----
  extract.py --in sources --out extracts
  extract.py --in sources --out extracts --layout on
  extract.py --file sources/lot2/spec.pdf --in sources --out extracts --force
  extract.py --annots --file sources/lot2/spec.pdf --in sources --out extracts
  extract.py --inventory-only --in sources --json-report -
  extract.py --cover C:/chemin/document.pdf
  extract.py --in sources --out extracts --vlm auto --vlm-max-pages 20 --vlm-verify

Un fichier qui ne repond pas est marque heavy et le lot continue :
20 s a l'inventaire, 180 s a l'extraction. --allow-heavy retire le plafond
d'extraction, sur l'appel entier.

Environnement, uniquement pour le tier VLM (desactive par defaut)
-----------------------------------------------------------------
  LAB_GATEWAY_URL   base OpenAI-compatible, ex. https://llm.intra.corp/v1
  LAB_LLM_API_KEY   cle d'API
  LAB_MODEL_VISION  Model ID multimodal
  Lus dans l'environnement du processus, puis dans $AGENT_LAB_HOME/.env si absent.

Codes de sortie
---------------
  0 succes | 1 succes partiel | 2 usage | 3 aucune source | 4 dependance manquante
"""
from __future__ import annotations

import argparse
import base64
import csv
import datetime as _dt
import hashlib
import html.parser
import io
import json
import logging
import os
import queue
import re
import struct
import subprocess
import sys
import threading
import time
import unicodedata
from zoneinfo import ZoneInfo
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable, Iterable, Sequence

from lab_env import env_value, prepare_native_dll_search

EXTRACTOR = "agent-lab/extract.py"
VERSION = "2.0.2"

# Sous ce nombre de caracteres extraits, une page est consideree sans texte natif.
MIN_CHARS_PER_PAGE = 24
# Au-dela de ce ratio de chiffres sur les caracteres non blancs, la page est
# suspectee de contenir un tableau dense et merite le moteur ONNX.
DEFAULT_DIGIT_RATIO = 0.15
# Garde-fous de volume : un extrait doit rester lisible par un agent.
MAX_CSV_ROWS = 400
MAX_SHEET_ROWS = 800
MAX_CELL_CHARS = 300
# Plafond par fichier, demarre a l'envoi du chemin au worker. Au-dela, le
# worker est tue et le lot continue. --allow-heavy retire le plafond
# d'extraction seulement.
DEFAULT_INVENTORY_BUDGET_S = 20.0
DEFAULT_EXTRACT_BUDGET_S = 180.0
WORKER_READY_TIMEOUT_S = 60.0

PDF_EXT = {".pdf"}
DOCX_EXT = {".docx"}
MSG_EXT = {".msg"}
SHEET_EXT = {".xlsx", ".xlsm", ".xlsb", ".xls", ".ods"}
PPTX_EXT = {".pptx"}
CSV_EXT = {".csv", ".tsv"}
TEXT_EXT = {".md", ".markdown", ".txt", ".log", ".json", ".yaml", ".yml", ".ini", ".rst"}
IMAGE_EXT = {".png", ".jpg", ".jpeg", ".tif", ".tiff", ".bmp", ".webp"}
LEGACY_EXT = {".doc", ".ppt"}

log = logging.getLogger("extract")


def setup_logging(verbose: bool) -> None:
    """Tout le journal part sur stderr : stdout est reserve au rapport machine."""
    logging.basicConfig(
        stream=sys.stderr,
        level=logging.DEBUG if verbose else logging.INFO,
        format="%(levelname)-7s %(message)s",
    )


# --------------------------------------------------------------------------- #
# Utilitaires
# --------------------------------------------------------------------------- #
def now_iso() -> str:
    return _dt.datetime.now(_dt.timezone.utc).astimezone().isoformat(timespec="seconds")


def image_sidecar(path: Path) -> dict[str, Any]:
    """Sidecar pose par stage_image.py : <nom>.png.meta.json a cote de l'image."""
    meta = path.with_name(path.name + ".meta.json")
    if not meta.is_file():
        return {}
    try:
        data = json.loads(meta.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {}
    return data if isinstance(data, dict) else {}


def image_excerpt_note(sidecar: dict[str, Any]) -> str:
    parent = str(sidecar.get("parent") or "?").strip() or "?"
    bits = [f"extrait de {parent}"]
    page = sidecar.get("page")
    if page is not None and page != "":
        bits.append(f"p.{page}")
    figure = str(sidecar.get("figure") or "").strip()
    if figure:
        bits.append(f"fig.{figure}" if figure.isdigit() else figure)
    return " ".join(bits)


def maybe_probe_sleep(path: Path) -> None:
    """Delai de test. AGENT_LAB_PROBE_SLEEP_ON limite aux noms listes."""
    raw = (os.environ.get("AGENT_LAB_PROBE_SLEEP_S") or "").strip()
    if not raw:
        return
    try:
        delay = float(raw)
    except ValueError:
        return
    if delay <= 0:
        return
    selector = (os.environ.get("AGENT_LAB_PROBE_SLEEP_ON") or "").strip()
    if selector:
        wanted = {part.strip() for part in selector.split(",") if part.strip()}
        rel = path.as_posix()
        if path.name not in wanted and rel not in wanted and not any(
            rel.endswith("/" + name) for name in wanted
        ):
            return
    time.sleep(delay)


def sha256_file(path: Path, chunk: int = 1 << 20) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for block in iter(lambda: fh.read(chunk), b""):
            h.update(block)
    return h.hexdigest()


def digit_ratio(text: str) -> float:
    dense = [c for c in text if not c.isspace()]
    if not dense:
        return 0.0
    return sum(c.isdigit() for c in dense) / len(dense)


NUM_RE = re.compile(r"[-+]?\d+(?:[.,]\d+)?(?:[eE][-+]?\d+)?")


def numeric_tokens(text: str) -> list[str]:
    """Normalise les nombres pour comparer deux transcriptions VLM."""
    out = []
    for tok in NUM_RE.findall(text):
        tok = tok.replace(",", ".").lstrip("+")
        try:
            out.append(f"{float(tok):.6g}")
        except ValueError:
            continue
    return sorted(out)


def clean_cell(value: Any) -> str:
    if value is None:
        return ""
    if isinstance(value, float) and value.is_integer():
        value = int(value)
    s = str(value).replace("\r", " ").replace("\n", " ").replace("|", "\\|").strip()
    s = "".join(ch for ch in s if unicodedata.category(ch)[0] != "C")
    return s[:MAX_CELL_CHARS]


def md_table(rows: Sequence[Sequence[Any]]) -> str:
    """Tableau Markdown a partir de lignes brutes. La premiere ligne est l'entete."""
    rows = [r for r in rows if any(clean_cell(c) for c in r)]
    if not rows:
        return ""
    width = max(len(r) for r in rows)
    body = [[clean_cell(c) for c in list(r) + [""] * (width - len(r))] for r in rows]
    head = body[0]
    if not any(head):
        head = [f"col{i + 1}" for i in range(width)]
        body = body[1:]
    else:
        body = body[1:]
    lines = ["| " + " | ".join(head) + " |", "|" + "|".join(["---"] * width) + "|"]
    lines += ["| " + " | ".join(r) + " |" for r in body]
    return "\n".join(lines)


def yaml_scalar(value: Any) -> str:
    if isinstance(value, bool):
        return "true" if value else "false"
    if value is None:
        return '""'
    if isinstance(value, (int, float)):
        return str(value)
    s = str(value)
    if s == "" or re.search(r"[:#\[\]{}&*!|>'\"%@`]|^\s|\s$", s):
        return '"' + s.replace('\\', '\\\\').replace('"', '\\"') + '"'
    return s


def frontmatter(data: dict[str, Any]) -> str:
    lines = ["---"]
    for key, value in data.items():
        if isinstance(value, list):
            if not value:
                lines.append(f"{key}: []")
            else:
                lines.append(f"{key}:")
                lines.extend(f"  - {yaml_scalar(v)}" for v in value)
        elif isinstance(value, dict):
            lines.append(f"{key}:")
            lines.extend(f"  {k}: {yaml_scalar(v)}" for k, v in value.items())
        else:
            lines.append(f"{key}: {yaml_scalar(value)}")
    lines.append("---")
    return "\n".join(lines)


def anchor(page: int, method: str, disputed: Sequence[str] = ()) -> str:
    extra = f" vlm_disputed:{','.join(disputed)}" if disputed else ""
    return f"<!-- page:{page} method:{method}{extra} -->"


# --------------------------------------------------------------------------- #
# Resultat par fichier
# --------------------------------------------------------------------------- #
@dataclass
class Result:
    rel: str
    status: str = "ok"            # ok | skipped | unsupported | failed | heavy
    kind: str = ""
    out: str = ""
    sha256: str = ""
    bytes: int = 0
    units: int = 0                # pages, feuilles ou diapos
    unit_name: str = "pages"
    methods: dict[str, int] = field(default_factory=dict)
    needs_ocr: bool = False
    disputed_pages: list[int] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    error: str = ""
    numbers: list[dict[str, Any]] | None = None
    toc: list[dict[str, Any]] | None = None

    def as_dict(self) -> dict[str, Any]:
        d = {
            "source": self.rel,
            "status": self.status,
            "kind": self.kind,
            "extract": self.out,
            "sha256": self.sha256,
            "bytes": self.bytes,
            self.unit_name: self.units,
            "methods": self.methods,
            "needs_ocr": self.needs_ocr,
            "warnings": self.warnings,
        }
        if self.disputed_pages:
            d["vlm_disputed_pages"] = self.disputed_pages
        if self.error:
            d["error"] = self.error
        return d


class MissingDependency(RuntimeError):
    pass


# --------------------------------------------------------------------------- #
# Moteurs PDF
# --------------------------------------------------------------------------- #
_LAYOUT_STATE: bool | None = None
_PYMUPDF4LLM = None
_PYMUPDF4LLM_TRIED = False
ONNX_FALLBACK_WARN = (
    "moteur pymupdf4llm indisponible (souvent onnxruntime / DLL de VS Code ou "
    "Kilo) : texte natif PyMuPDF pour toutes les pages, sans tableaux layout. "
    "Correctif : fermer Kilo et Cursor, puis "
    "python -m pip install --force-reinstall onnxruntime"
)


def _onnx_runtime_broken(exc: BaseException) -> bool:
    msg = str(exc).casefold()
    tokens = (
        "onnxruntime",
        "onnx",
        "dll load",
        "pybind11_state",
        "descripteur non valide",
        "invalid handle",
    )
    return any(token in msg for token in tokens)


def _disable_pymupdf4llm(exc: BaseException) -> None:
    global _PYMUPDF4LLM, _PYMUPDF4LLM_TRIED, _LAYOUT_STATE
    log.warning("pymupdf4llm non charge : %s", exc)
    _PYMUPDF4LLM = None
    _PYMUPDF4LLM_TRIED = True
    _LAYOUT_STATE = None


def _pymupdf4llm_module():
    """Import pymupdf4llm une fois. Echec onnxruntime => None, pas d'exception.

    pymupdf4llm n'attrape que ImportError autour de pymupdf.layout.activate(),
    qui charge onnxruntime. Sous Kilo / VS Code l'echec DLL est souvent un
    OSError ou RuntimeError : sans ce filet, chaque PDF sortait en ECHEC.
    """
    global _PYMUPDF4LLM, _PYMUPDF4LLM_TRIED
    if _PYMUPDF4LLM_TRIED:
        return _PYMUPDF4LLM
    _PYMUPDF4LLM_TRIED = True
    prepare_native_dll_search()
    try:
        import pymupdf4llm
    except MissingDependency:
        raise
    except Exception as exc:
        if "Requires PyMuPDF" in str(exc):
            raise MissingDependency(
                f"pymupdf et pymupdf4llm desapparies : {exc}"
            ) from exc
        if _onnx_runtime_broken(exc):
            _disable_pymupdf4llm(exc)
            return None
        raise
    else:
        _PYMUPDF4LLM = pymupdf4llm
        return pymupdf4llm


def _to_markdown_native(path: Path, pages: list[int] | None) -> dict[int, str]:
    """Repli geometrique sans pymupdf4llm (meme strategie que read_cover)."""
    import pymupdf

    doc = pymupdf.open(path)
    try:
        if pages is None:
            indices = list(range(doc.page_count))
        else:
            indices = pages
        out: dict[int, str] = {}
        for index in indices:
            if index < 0 or index >= doc.page_count:
                continue
            page = index + 1
            text = (doc[index].get_text("text") or "").strip()
            out[page] = text
        return out
    finally:
        doc.close()


def _set_layout(enabled: bool) -> None:
    """Bascule le moteur ONNX. pymupdf.layout n'expose pas de deactivate(), mais
    pymupdf4llm.use_layout() reste fiable dans les deux sens : verifie sur
    fixtures (cf. tests/test_extract.py::test_toggle_is_bidirectional)."""
    global _LAYOUT_STATE
    pymupdf4llm = _pymupdf4llm_module()
    if pymupdf4llm is None:
        return

    if _LAYOUT_STATE is enabled:
        return
    pymupdf4llm.use_layout(enabled)
    _LAYOUT_STATE = enabled


def _to_markdown(path: Path, pages: list[int] | None, layout: bool) -> dict[int, str]:
    """Rend {numero de page 1-base: markdown}.

    Le moteur ONNX ne renseigne PAS metadata.page (il vaut None), contrairement
    au moteur geometrique. La correspondance se fait donc par POSITION : les
    chunks reviennent dans l'ordre de la liste `pages` demandee. metadata.page
    ne sert que de garde-fou si le compte ne correspond pas.
    """
    pymupdf4llm = _pymupdf4llm_module()
    if pymupdf4llm is None:
        if layout:
            log.warning("%s : layout demande, repli geometrique", path.name)
        return _to_markdown_native(path, pages)

    try:
        _set_layout(layout)
        chunks = pymupdf4llm.to_markdown(
            str(path), page_chunks=True, pages=pages, show_progress=False
        )
    except Exception as exc:
        if not _onnx_runtime_broken(exc):
            raise
        _disable_pymupdf4llm(exc)
        return _to_markdown_native(path, pages)
    expected = [p + 1 for p in pages] if pages is not None else None
    if expected is not None and len(chunks) != len(expected):
        log.warning(
            "%s : %d chunks pour %d pages demandees, repli sur metadata.page",
            path.name,
            len(chunks),
            len(expected),
        )
        expected = None

    out: dict[int, str] = {}
    for index, chunk in enumerate(chunks):
        if expected is not None:
            page = expected[index]
        else:
            meta_page = chunk.get("metadata", {}).get("page")
            page = int(meta_page) if meta_page else index + 1
        out[page] = (chunk.get("text") or "").strip()
    return out


def read_cover(path: Path) -> str:
    """Texte des pages 1 et 2, moteur natif. N'ecrit rien, pas d'ancre.

    Pas de pymupdf4llm : son import charge onnxruntime (decision OCR).
    Une DLL en echec ne doit pas faire disparaitre la garde. Le texte
    natif suffit pour un titre et un numero de revision.
    """
    import pymupdf

    doc = pymupdf.open(path)
    try:
        count = doc.page_count
        if count <= 0:
            return "PDF sans page."
        parts: list[str] = []
        for index in range(min(count, 2)):
            text = (doc[index].get_text("text") or "").strip()
            body = text if text else "(page sans texte natif)"
            parts.append(f"page {index + 1}\n{body}")
        if count == 1:
            parts.append("page 2\n(absente : le PDF n'a qu'une page)")
        return "\n\n".join(parts)
    finally:
        doc.close()


def run_cover(raw: str) -> int:
    """Texte des pages 1 et 2 sur stdout. Code 2 si le chemin est refuse."""
    text = (raw or "").strip()
    if not text:
        log.error("chemin absolu obligatoire")
        return 2
    path = Path(text)
    if not path.is_absolute():
        log.error("chemin relatif refuse : %s", raw)
        return 2
    if not path.is_file():
        log.error("fichier absent : %s", raw)
        return 2
    if path.suffix.casefold() != ".pdf":
        log.error("pas un PDF : %s", raw)
        return 2
    try:
        sys.stdout.write(read_cover(path) + "\n")
    except ImportError as exc:
        log.error("pymupdf absent : %s", exc)
        return 4
    except Exception as exc:
        log.error("lecture impossible : %s", exc)
        return 1
    return 0


def pdf_probe(
    path: Path, *, collect_numbers: bool = False, tables: bool = True
) -> tuple[int, dict[int, dict[str, Any]]]:
    """Sondage par page : caracteres natifs, densite numerique, filets.
    collect_numbers lit les spans de la page deja ouverte. L'inventaire
    laisse ce flag a False et tables a False : il ne garde que le nombre
    de pages et les pages sans texte. find_tables peut ne jamais revenir."""
    import pymupdf

    from pdf_numbers import collect_page_numbers

    doc = pymupdf.open(path)
    try:
        info: dict[int, dict[str, Any]] = {}
        for index in range(doc.page_count):
            page = doc[index]
            text = page.get_text() or ""
            if tables:
                try:
                    n_tables = len(page.find_tables().tables)
                except Exception:  # moteur de tableaux capricieux sur PDF exotique
                    n_tables = 0
            else:
                n_tables = 0
            info[index + 1] = {
                "chars": len(text.strip()),
                "digit_ratio": round(digit_ratio(text), 3),
                "ruled_tables": n_tables,
                "has_text": len(text.strip()) >= MIN_CHARS_PER_PAGE,
            }
            if collect_numbers:
                info[index + 1]["number_spans"] = collect_page_numbers(page)
        return doc.page_count, info
    finally:
        doc.close()


def pick_layout_pages(
    probe: dict[int, dict[str, Any]], mode: str, threshold: float
) -> set[int]:
    """Pages a confier au moteur ONNX."""
    if mode == "off":
        return set()
    text_pages = {p for p, i in probe.items() if i["has_text"]}
    if mode == "on":
        return text_pages
    return {
        p
        for p in text_pages
        if probe[p]["ruled_tables"] > 0 or probe[p]["digit_ratio"] >= threshold
    }


# --------------------------------------------------------------------------- #
# Tier VLM : desactive par defaut, jamais applique a un document entier
# --------------------------------------------------------------------------- #
VLM_PROMPT = (
    "Transcris integralement cette page de document technique en Markdown. "
    "Reproduis les tableaux en tableaux Markdown, en respectant strictement "
    "l'association entre chaque valeur, sa ligne et sa colonne. Ne convertis "
    "aucune unite, ne corrige aucun chiffre, n'ajoute aucun commentaire. "
    "Si une valeur est illisible, ecris [illisible]."
)


class VlmClient:
    def __init__(self, cache_dir: Path) -> None:
        self.base = env_value("LAB_GATEWAY_URL").rstrip("/")
        self.key = env_value("LAB_LLM_API_KEY")
        self.model = env_value("LAB_MODEL_VISION")
        self.cache = cache_dir
        self.calls = 0
        if not (self.base and self.model):
            raise MissingDependency(
                "tier VLM demande mais LAB_GATEWAY_URL ou LAB_MODEL_VISION est absent"
            )
        self.cache.mkdir(parents=True, exist_ok=True)

    def transcribe(self, png: bytes) -> str:
        digest = hashlib.sha256(png + self.model.encode()).hexdigest()[:32]
        cached = self.cache / f"{digest}.md"
        if cached.is_file():
            log.debug("VLM cache hit %s", digest)
            return cached.read_text(encoding="utf-8")
        text = self._post(png)
        cached.write_text(text, encoding="utf-8")
        self.calls += 1
        return text

    def _post(self, png: bytes) -> str:
        import urllib.error
        import urllib.request

        payload = {
            "model": self.model,
            "temperature": 0,
            "max_tokens": 4096,
            "messages": [
                {
                    "role": "user",
                    "content": [
                        {"type": "text", "text": VLM_PROMPT},
                        {
                            "type": "image_url",
                            "image_url": {
                                "url": "data:image/png;base64,"
                                + base64.b64encode(png).decode()
                            },
                        },
                    ],
                }
            ],
        }
        req = urllib.request.Request(
            f"{self.base}/chat/completions",
            data=json.dumps(payload).encode(),
            headers={
                "Content-Type": "application/json",
                "Authorization": f"Bearer {self.key}",
            },
        )
        try:
            with urllib.request.urlopen(req, timeout=180) as resp:
                body = json.loads(resp.read().decode())
        except urllib.error.HTTPError as exc:
            detail = exc.read().decode(errors="replace")[:400]
            raise RuntimeError(f"gateway HTTP {exc.code}: {detail}") from exc
        except Exception as exc:
            raise RuntimeError(f"gateway injoignable: {exc}") from exc
        choice = (body.get("choices") or [{}])[0].get("message", {})
        # Certains gateways renvoient le raisonnement a part : on l'ignore.
        return (choice.get("content") or "").strip()


def vlm_page(
    client: VlmClient, path: Path, page_index: int, verify: bool
) -> tuple[str, list[str]]:
    """Transcrit une page. Avec verify, double lecture 200/288 dpi et diff des
    nombres : deux rendus decorellent partiellement les erreurs de glyphes."""
    import pymupdf

    doc = pymupdf.open(path)
    try:
        page = doc[page_index]
        first = client.transcribe(page.get_pixmap(dpi=200).tobytes("png"))
        if not verify:
            return first, []
        second = client.transcribe(page.get_pixmap(dpi=288).tobytes("png"))
    finally:
        doc.close()
    a, b = numeric_tokens(first), numeric_tokens(second)
    if a == b:
        return first, []
    from collections import Counter

    diff = (Counter(a) - Counter(b)) + (Counter(b) - Counter(a))
    return first, sorted(diff)[:24]


# --------------------------------------------------------------------------- #
# Extracteurs par format. Chacun rend (markdown, meta partielle).
# --------------------------------------------------------------------------- #
def extract_pdf(path: Path, opts: argparse.Namespace, res: Result) -> str:
    from pdf_numbers import native_numbers
    from pdf_toc import toc_of

    res.toc = toc_of(path)
    page_count, probe = pdf_probe(path, collect_numbers=True)
    span_map = {page: info.pop("number_spans", []) for page, info in probe.items()}
    res.units, res.unit_name = page_count, "pages"
    if page_count == 0:
        res.numbers = []
        res.toc = res.toc or []
        res.warnings.append("PDF sans page")
        return ""

    text_pages = sorted(p for p, i in probe.items() if i["has_text"])
    blank_pages = sorted(p for p in probe if p not in text_pages)
    res.needs_ocr = bool(blank_pages)

    layout_pages = pick_layout_pages(probe, opts.layout, opts.table_digit_ratio)
    native_pages = [p for p in text_pages if p not in layout_pages]
    if _pymupdf4llm_module() is None:
        if ONNX_FALLBACK_WARN not in res.warnings:
            res.warnings.append(ONNX_FALLBACK_WARN)
        native_pages = sorted(text_pages)
        layout_pages = []

    rendered: dict[int, tuple[str, str, list[str]]] = {}
    if native_pages:
        got = _to_markdown(path, [p - 1 for p in native_pages], layout=False)
        for page in native_pages:
            rendered[page] = (got.get(page, ""), "native", [])
    if layout_pages:
        got = _to_markdown(path, [p - 1 for p in sorted(layout_pages)], layout=True)
        layout_ok = _pymupdf4llm_module() is not None
        if not layout_ok and ONNX_FALLBACK_WARN not in res.warnings:
            res.warnings.append(ONNX_FALLBACK_WARN)
        method = "layout" if layout_ok else "native"
        for page in sorted(layout_pages):
            rendered[page] = (got.get(page, ""), method, [])

    # Pages sans texte natif : tier VLM si demande, sinon signalement honnete.
    client: VlmClient | None = None
    budget = opts.vlm_max_pages
    for page in blank_pages:
        if opts.vlm == "auto" and budget > 0:
            if client is None:
                client = VlmClient(opts.vlm_cache)
            try:
                text, disputed = vlm_page(client, path, page - 1, opts.vlm_verify)
            except Exception as exc:
                res.warnings.append(f"VLM page {page}: {exc}")
                rendered[page] = ("", "none", [])
                continue
            budget -= 1
            if disputed:
                res.disputed_pages.append(page)
            rendered[page] = (text, "vlm", disputed)
        else:
            rendered[page] = ("", "none", [])

    parts: list[str] = []
    for page in range(1, page_count + 1):
        text, method, disputed = rendered.get(page, ("", "none", []))
        if method == "none":
            note = (
                "*(page sans texte natif ; non transcrite. Relancer avec "
                "`--vlm auto --vlm-verify` ou fournir un PDF avec couche texte.)*"
            )
            parts.append(f"{anchor(page, 'none')}\n\n{note}")
        else:
            parts.append(f"{anchor(page, method, disputed)}\n\n{text}".rstrip())
        res.methods[method] = res.methods.get(method, 0) + 1
    page_methods = {
        page: rendered.get(page, ("", "none", []))[1] for page in range(1, page_count + 1)
    }
    res.numbers = native_numbers(span_map, page_methods)
    if client and client.calls:
        log.info("%s : %d appels VLM", res.rel, client.calls)
    return "\n\n".join(parts)


def extract_docx(path: Path, opts: argparse.Namespace, res: Result) -> str:
    try:
        import docx
        from docx.table import Table
        from docx.text.paragraph import Paragraph
    except ImportError as exc:  # pragma: no cover
        raise MissingDependency(f"python-docx absent: {exc}") from exc

    document = docx.Document(str(path))
    parts: list[str] = []
    body = document.element.body
    for child in body.iterchildren():
        tag = child.tag.rsplit("}", 1)[-1]
        if tag == "p":
            para = Paragraph(child, document)
            text = (para.text or "").strip()
            if not text:
                continue
            style = (para.style.name or "").lower() if para.style else ""
            match = re.search(r"(\d+)", style)
            if style.startswith("heading") and match:
                level = min(int(match.group(1)), 6)
                parts.append("#" * level + " " + text)
            elif style.startswith("title"):
                parts.append("# " + text)
            elif "list" in style:
                parts.append("- " + text)
            else:
                parts.append(text)
        elif tag == "tbl":
            table = Table(child, document)
            rows = [[cell.text for cell in row.cells] for row in table.rows]
            rendered = md_table(rows)
            if rendered:
                parts.append(rendered)
    res.units, res.unit_name = len(document.paragraphs), "paragraphs"
    res.methods["python-docx"] = 1
    return f"{anchor(1, 'python-docx')}\n\n" + "\n\n".join(parts)


def extract_sheet(path: Path, opts: argparse.Namespace, res: Result) -> str:
    try:
        from python_calamine import CalamineWorkbook
    except ImportError as exc:  # pragma: no cover
        raise MissingDependency(f"python-calamine absent: {exc}") from exc

    book = CalamineWorkbook.from_path(str(path))
    names = list(book.sheet_names)
    res.units, res.unit_name = len(names), "sheets"
    res.methods["calamine"] = len(names)
    parts: list[str] = []
    for index, name in enumerate(names, start=1):
        rows = book.get_sheet_by_name(name).to_python()
        used = [r for r in rows if any(clean_cell(c) for c in r)]
        head = f"{anchor(index, 'calamine')}\n\n## Feuille : {name}"
        if not used:
            parts.append(head + "\n\n*(feuille vide)*")
            continue
        truncated = len(used) > MAX_SHEET_ROWS
        rendered = md_table(used[:MAX_SHEET_ROWS])
        if truncated:
            note = (
                f"\n\n*(feuille tronquee : {len(used)} lignes utiles, "
                f"{MAX_SHEET_ROWS} rendues. Lire le classeur avec un script "
                "d'analyse pour le reste.)*"
            )
            res.warnings.append(f"feuille '{name}' tronquee a {MAX_SHEET_ROWS} lignes")
        else:
            note = ""
        parts.append(f"{head}\n\n{rendered}{note}")
    return "\n\n".join(parts)


def extract_pptx(path: Path, opts: argparse.Namespace, res: Result) -> str:
    try:
        from pptx import Presentation
    except ImportError as exc:  # pragma: no cover
        raise MissingDependency(f"python-pptx absent: {exc}") from exc

    prs = Presentation(str(path))
    parts: list[str] = []
    slides = list(prs.slides)
    res.units, res.unit_name = len(slides), "slides"
    res.methods["python-pptx"] = len(slides)
    for index, slide in enumerate(slides, start=1):
        chunk = [f"{anchor(index, 'python-pptx')}\n\n## Diapositive {index}"]
        title = None
        if slide.shapes.title is not None:
            title = (slide.shapes.title.text or "").strip() or None
        if title:
            chunk.append(f"**{title}**")
        for shape in slide.shapes:
            if shape.has_table:
                rows = [
                    [cell.text for cell in row.cells] for row in shape.table.rows
                ]
                rendered = md_table(rows)
                if rendered:
                    chunk.append(rendered)
                continue
            if not shape.has_text_frame:
                continue
            text = (shape.text_frame.text or "").strip()
            if not text or text == title:
                continue
            chunk.extend(f"- {line.strip()}" for line in text.splitlines() if line.strip())
        if slide.has_notes_slide:
            notes = (slide.notes_slide.notes_text_frame.text or "").strip()
            if notes:
                chunk.append(f"> Notes : {notes}")
        parts.append("\n\n".join(chunk))
    return "\n\n".join(parts)


# Variantes latines que charset-normalizer confond sur un echantillon court :
# elles partagent la plage 0xA0-0xFF a quelques positions pres. Sur un poste
# europeen, cp1252 est le bon pari (il couvre aussi 0x80-0x9F, ce que latin-1
# laisse vide), donc on ne suit pas la detection dans cette famille.
WESTERN_ALIASES = {
    "ascii",
    "cp1252",
    "windows-1252",
    "latin_1",
    "latin-1",
    "iso8859_1",
    "iso8859_2",
    "iso8859_3",
    "iso8859_9",
    "iso8859_13",
    "iso8859_14",
    "iso8859_15",
    "iso8859_16",
    "mac_roman",
    "cp850",
    "cp858",
    "cp437",
}


def read_text_bytes(path: Path, res: Result) -> str:
    raw = path.read_bytes()
    if raw.startswith(b"\xef\xbb\xbf"):
        return raw.decode("utf-8-sig")
    try:
        return raw.decode("utf-8")
    except UnicodeDecodeError:
        pass

    detected = ""
    try:
        from charset_normalizer import from_bytes

        best = from_bytes(raw).best()
        if best is not None:
            detected = (best.encoding or "").lower()
    except ImportError:
        pass

    if detected and detected not in WESTERN_ALIASES:
        # UTF-16/32, cyrillique, CJK : la detection est fiable, on la suit.
        res.warnings.append(f"encodage detecte : {detected}")
        return raw.decode(detected, errors="replace")

    for candidate in ("cp1252", "latin-1"):
        try:
            text = raw.decode(candidate)
        except UnicodeDecodeError:
            continue
        res.warnings.append(
            f"encodage non UTF-8, decode en {candidate}"
            + (f" (detection proposait {detected})" if detected else "")
        )
        return text
    res.warnings.append("encodage inconnu, decode en latin-1 avec remplacements")
    return raw.decode("latin-1", errors="replace")


def extract_csv(path: Path, opts: argparse.Namespace, res: Result) -> str:
    text = read_text_bytes(path, res)
    sample = text[:8192]
    try:
        dialect = csv.Sniffer().sniff(sample, delimiters=",;\t|")
        delimiter = dialect.delimiter
    except csv.Error:
        delimiter = "\t" if path.suffix.lower() == ".tsv" else ","
    rows = list(csv.reader(io.StringIO(text), delimiter=delimiter))
    rows = [r for r in rows if any(clean_cell(c) for c in r)]
    res.units, res.unit_name = len(rows), "rows"
    res.methods["csv"] = 1
    if not rows:
        return f"{anchor(1, 'csv')}\n\n*(fichier vide)*"
    rendered = md_table(rows[:MAX_CSV_ROWS])
    note = ""
    if len(rows) > MAX_CSV_ROWS:
        note = (
            f"\n\n*(tronque : {len(rows)} lignes, {MAX_CSV_ROWS} rendues. "
            "Le fichier source reste la reference pour le calcul.)*"
        )
        res.warnings.append(f"CSV tronque a {MAX_CSV_ROWS} lignes sur {len(rows)}")
    return f"{anchor(1, 'csv')}\n\ndelimiteur : `{delimiter}`\n\n{rendered}{note}"


def extract_text(path: Path, opts: argparse.Namespace, res: Result) -> str:
    text = read_text_bytes(path, res)
    res.units, res.unit_name = text.count("\n") + 1, "lines"
    res.methods["text"] = 1
    return f"{anchor(1, 'text')}\n\n{text.strip()}"


def extract_image(path: Path, opts: argparse.Namespace, res: Result) -> str:
    import pymupdf

    res.units, res.unit_name = 1, "pages"
    try:
        pix = pymupdf.Pixmap(str(path))
        dims = f"{pix.width}x{pix.height} px"
    except Exception as exc:
        dims = f"dimensions illisibles ({exc})"
    if opts.vlm == "auto":
        try:
            client = VlmClient(opts.vlm_cache)
            png = pymupdf.Pixmap(str(path)).tobytes("png")
            text = client.transcribe(png)
            res.methods["vlm"] = 1
            return f"{anchor(1, 'vlm')}\n\n{text}"
        except Exception as exc:
            res.warnings.append(f"VLM image: {exc}")
    res.needs_ocr = True
    res.methods["none"] = 1
    return (
        f"{anchor(1, 'none')}\n\n*(image {dims} non transcrite. Relancer avec "
        "`--vlm auto` si le gateway accepte les images.)*"
    )


MSG_MAIL_PREFIX = "mail/"
_MSG_RESERVE = (
    "sources/mail/ reserve au journal /mail. Deposer le .msg ailleurs dans sources/"
)
_FILETIME_EPOCH = _dt.datetime(1601, 1, 1, tzinfo=_dt.timezone.utc)
_PARIS = ZoneInfo("Europe/Paris")


class _MsgHtmlText(html.parser.HTMLParser):
    """Retire script, style, commentaires et blocs display:none."""

    def __init__(self) -> None:
        super().__init__()
        self._hidden: list[bool] = []
        self.parts: list[str] = []

    def _is_hidden(self) -> bool:
        return any(self._hidden)

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        lower = tag.lower()
        if lower in {"script", "style"}:
            self._hidden.append(True)
            return
        style = ""
        for key, value in attrs:
            if key.lower() == "style" and value:
                style = value
                break
        compact = re.sub(r"\s+", "", style).lower()
        hidden = "display:none" in compact or self._is_hidden()
        self._hidden.append(hidden)

    def handle_endtag(self, tag: str) -> None:
        lower = tag.lower()
        if lower in {"script", "style"}:
            if self._hidden:
                self._hidden.pop()
            return
        if self._hidden:
            self._hidden.pop()

    def handle_data(self, data: str) -> None:
        if self._is_hidden() or not data.strip():
            return
        self.parts.append(data)

    def handle_comment(self, data: str) -> None:
        return


def _msg_decode_unicode(data: bytes) -> str:
    if not data:
        return ""
    if len(data) % 2:
        data += b"\x00"
    return data.decode("utf-16-le").rstrip("\x00")


def _msg_encoding(cp: int | None) -> str:
    if cp in (None, 0):
        return "cp1252"
    if cp == 65001:
        return "utf-8"
    try:
        return f"cp{cp}"
    except Exception:
        return "cp1252"


def _msg_decode_ansi(data: bytes, cp: int | None) -> str:
    if not data:
        return ""
    enc = _msg_encoding(cp)
    try:
        return data.decode(enc).rstrip("\x00")
    except (LookupError, UnicodeDecodeError):
        return data.decode("cp1252", errors="replace").rstrip("\x00")


def _msg_stream_parts(path_parts: tuple[str, ...], prop: str, ptype: str) -> tuple[str, ...]:
    return path_parts + (f"__substg1.0_{prop}{ptype}",)


def _msg_read_stream(ole: Any, path_parts: tuple[str, ...], prop: str, ptype: str) -> bytes | None:
    import olefile

    if not isinstance(ole, olefile.OleFileIO):
        return None
    name = _msg_stream_parts(path_parts, prop, ptype)
    try:
        if ole.exists(name):
            return ole.openstream(name).read()
    except OSError:
        pass
    flat = "/".join(name)
    try:
        if ole.exists(flat):
            return ole.openstream(flat).read()
    except OSError:
        pass
    return None


def _msg_read_text(
    ole: Any, path_parts: tuple[str, ...], prop: str, codepage: int | None
) -> str:
    data = _msg_read_stream(ole, path_parts, prop, "001F")
    if data is not None:
        return _msg_decode_unicode(data)
    data = _msg_read_stream(ole, path_parts, prop, "001E")
    if data is not None:
        return _msg_decode_ansi(data, codepage)
    return ""


def _msg_read_int(ole: Any, path_parts: tuple[str, ...], prop: str) -> int | None:
    data = _msg_read_stream(ole, path_parts, prop, "0003")
    if data is None or len(data) < 4:
        return None
    return struct.unpack("<i", data[:4])[0]


def _msg_read_bool(ole: Any, path_parts: tuple[str, ...], prop: str) -> bool:
    data = _msg_read_stream(ole, path_parts, prop, "000B")
    if data is None or len(data) < 2:
        return False
    return struct.unpack("<H", data[:2])[0] != 0


def _msg_read_filetime(ole: Any, path_parts: tuple[str, ...], prop: str) -> _dt.datetime | None:
    data = _msg_read_stream(ole, path_parts, prop, "0040")
    if data is None or len(data) < 8:
        return None
    value = struct.unpack("<Q", data[:8])[0]
    if value == 0:
        return None
    seconds = value / 10_000_000
    try:
        return _FILETIME_EPOCH + _dt.timedelta(seconds=seconds)
    except OverflowError:
        return None


def _msg_format_datetime(when: _dt.datetime) -> str:
    utc = when.astimezone(_dt.timezone.utc)
    paris = when.astimezone(_PARIS)
    utc_s = utc.strftime("%Y-%m-%dT%H:%M:%SZ")
    paris_s = paris.strftime("%Y-%m-%d %H:%M Europe/Paris")
    return f"{utc_s} ({paris_s})"


def _msg_html_to_text(raw: bytes) -> str:
    if not raw:
        return ""
    if raw.startswith(b"\xfe\xff") or raw.startswith(b"\xff\xfe"):
        try:
            html_text = raw.decode("utf-16")
        except UnicodeDecodeError:
            html_text = raw.decode("utf-16-le", errors="replace")
    else:
        try:
            html_text = raw.decode("utf-8")
        except UnicodeDecodeError:
            html_text = raw.decode("latin-1")
    parser = _MsgHtmlText()
    try:
        parser.feed(html_text)
        parser.close()
    except Exception:
        return re.sub(r"<[^>]+>", "", html_text)
    return "\n".join(line.strip() for line in " ".join(parser.parts).splitlines() if line.strip())


def _msg_exchange_dn(value: str) -> bool:
    text = (value or "").strip()
    return text.startswith("/O=") or text.startswith("/o=")


def _msg_recipient_display(name: str, address: str) -> str:
    name = (name or "").strip()
    address = (address or "").strip()
    if address and not _msg_exchange_dn(address):
        if name:
            return f"{name} <{address}>"
        return address
    return name or address


def _msg_list_attachments(ole: Any, codepage: int | None) -> tuple[list[str], list[str]]:
    import olefile

    attachments: list[str] = []
    embedded: list[str] = []
    if not isinstance(ole, olefile.OleFileIO):
        return attachments, embedded
    attach_names = sorted(
        {
            e[0]
            for e in ole.listdir()
            if e and e[0].startswith("__attach_version1.0_#")
        }
    )
    for stor_name in attach_names:
        path_parts = (stor_name,)
        long_name = _msg_read_text(ole, path_parts, "3707", codepage)
        short_name = _msg_read_text(ole, path_parts, "3704", codepage)
        name = (long_name or short_name or "piece-jointe").strip()
        size = _msg_read_int(ole, path_parts, "0E20") or 0
        hidden = _msg_read_bool(ole, path_parts, "7FFE")
        content_id = _msg_read_text(ole, path_parts, "3712", codepage).strip()
        line = f"- {name} — {size} octets"
        if hidden or content_id:
            embedded.append(line)
        else:
            attachments.append(line)
        _ = _msg_read_stream(ole, path_parts, "3701", "0102")
    return attachments, embedded


def _msg_list_recipients(ole: Any, codepage: int | None) -> tuple[str, str]:
    import olefile

    to_lines: list[str] = []
    cc_lines: list[str] = []
    if not isinstance(ole, olefile.OleFileIO):
        return "", ""
    storages = sorted(
        {
            e[0]
            for e in ole.listdir()
            if e and e[0].startswith("__recip_version1.0_#")
        }
    )
    for stor_name in storages:
        path_parts = (stor_name,)
        rtype = _msg_read_int(ole, path_parts, "0C15")
        name = _msg_read_text(ole, path_parts, "3001", codepage)
        address = _msg_read_text(ole, path_parts, "39FE", codepage)
        if not address:
            address = _msg_read_text(ole, path_parts, "3003", codepage)
        display = _msg_recipient_display(name, address)
        if not display:
            continue
        if rtype == 1:
            to_lines.append(display)
        elif rtype == 2:
            cc_lines.append(display)
    if storages:
        return "; ".join(to_lines), "; ".join(cc_lines)
    root = ()
    to_disp = _msg_read_text(ole, root, "0E04", codepage)
    cc_disp = _msg_read_text(ole, root, "0E03", codepage)
    return to_disp, cc_disp


def _msg_section_lines(title: str, lines: list[str]) -> list[str]:
    out = [title, ""]
    if lines:
        out.extend(lines)
    else:
        out.append("- (aucune)")
    out.append("")
    return out


def extract_msg(path: Path, opts: argparse.Namespace, res: Result) -> str:
    rel = res.rel.replace("\\", "/")
    if rel.lower().startswith(MSG_MAIL_PREFIX):
        raise ValueError(_MSG_RESERVE)
    try:
        import olefile
    except ImportError as exc:  # pragma: no cover
        raise MissingDependency(f"olefile absent: {exc}") from exc
    if not olefile.isOleFile(path):
        raise ValueError("fichier OLE attendu pour .msg")

    with olefile.OleFileIO(str(path)) as ole:
        codepage = _msg_read_int(ole, (), "3FFD")
        subject = _msg_read_text(ole, (), "0037", codepage)
        msg_class = _msg_read_text(ole, (), "001A", codepage)
        if "SMIME" in (msg_class or "").upper():
            raise ValueError("message chiffre, non lu")

        sender_name = _msg_read_text(ole, (), "0C1A", codepage)
        smtp = _msg_read_text(ole, (), "5D01", codepage)
        legacy_addr = _msg_read_text(ole, (), "0C1F", codepage)
        if smtp:
            sender_addr = smtp
        elif legacy_addr and not _msg_exchange_dn(legacy_addr):
            sender_addr = legacy_addr
        else:
            sender_addr = ""
        if sender_name and sender_addr:
            sender = f"{sender_name} <{sender_addr}>"
        elif sender_name:
            sender = sender_name
        else:
            sender = sender_addr

        message_id = _msg_read_text(ole, (), "1035", codepage)
        sent = _msg_read_filetime(ole, (), "0039")
        received = _msg_read_filetime(ole, (), "0E06")

        body_text = _msg_read_text(ole, (), "1000", codepage)
        if not body_text.strip():
            html_raw = _msg_read_stream(ole, (), "1013", "0102")
            if html_raw:
                body_text = _msg_html_to_text(html_raw)
        if not body_text.strip():
            raise ValueError("corps illisible (RTF compresse non lu)")

        to_line, cc_line = _msg_list_recipients(ole, codepage)
        attachments, embedded = _msg_list_attachments(ole, codepage)

        for line in attachments + embedded:
            if "smime.p7m" in line.lower():
                raise ValueError("message chiffre, non lu")

    res.methods["olefile"] = 1
    res.units, res.unit_name = 1, "messages"
    res.numbers = None

    heading = subject or "(sans sujet)"
    lines: list[str] = [f"# {heading}", ""]
    if sender:
        lines.append(f"De : {sender}")
    if to_line:
        lines.append(f"A : {to_line}")
    if cc_line:
        lines.append(f"Cc : {cc_line}")
    if sent is not None:
        lines.append(f"Envoi : {_msg_format_datetime(sent)}")
    if received is not None:
        lines.append(f"Reception : {_msg_format_datetime(received)}")
    if message_id.strip():
        lines.append(f"Message-ID: {message_id.strip()}")
    if lines[-1] != "":
        lines.append("")
    lines.extend(_msg_section_lines("## Pieces jointes", attachments))
    lines.extend(_msg_section_lines("## Images integrees", embedded))
    lines.append(body_text.strip())
    lines.append("")
    return "\n".join(lines)


EXTRACTORS: list[tuple[set[str], Any, str]] = [
    (PDF_EXT, extract_pdf, "pdf"),
    (DOCX_EXT, extract_docx, "docx"),
    (MSG_EXT, extract_msg, "msg"),
    (SHEET_EXT, extract_sheet, "sheet"),
    (PPTX_EXT, extract_pptx, "pptx"),
    (CSV_EXT, extract_csv, "csv"),
    (TEXT_EXT, extract_text, "text"),
    (IMAGE_EXT, extract_image, "image"),
]


def pick_extractor(suffix: str):
    for exts, func, kind in EXTRACTORS:
        if suffix in exts:
            return func, kind
    return None, ""


# --------------------------------------------------------------------------- #
# Inventaire : cout O(1), aucune extraction
# --------------------------------------------------------------------------- #
def inventory_one(path: Path) -> dict[str, Any]:
    maybe_probe_sleep(path)
    suffix = path.suffix.lower()
    entry: dict[str, Any] = {
        "extension": suffix,
        "bytes": path.stat().st_size,
        "units": None,
        "unit_name": "",
        "needs_ocr": False,
        "supported": pick_extractor(suffix)[0] is not None,
        "note": "",
    }
    try:
        if suffix in PDF_EXT:
            count, probe = pdf_probe(path, tables=False)
            blank = [p for p, i in probe.items() if not i["has_text"]]
            entry.update(
                units=count,
                unit_name="pages",
                needs_ocr=bool(blank),
                note=f"{len(blank)} page(s) sans texte natif" if blank else "",
            )
        elif suffix in SHEET_EXT:
            from python_calamine import CalamineWorkbook

            names = list(CalamineWorkbook.from_path(str(path)).sheet_names)
            entry.update(units=len(names), unit_name="sheets", note=", ".join(names[:8]))
        elif suffix in PPTX_EXT:
            from pptx import Presentation

            entry.update(units=len(Presentation(str(path)).slides), unit_name="slides")
        elif suffix in DOCX_EXT:
            import docx

            document = docx.Document(str(path))
            entry.update(
                units=len(document.paragraphs),
                unit_name="paragraphs",
                note=f"{len(document.tables)} tableau(x)",
            )
        elif suffix in CSV_EXT or suffix in TEXT_EXT:
            with path.open("rb") as fh:
                entry.update(units=sum(1 for _ in fh), unit_name="lines")
        elif suffix in IMAGE_EXT:
            sidecar = image_sidecar(path)
            kind = str(sidecar.get("kind") or "unspecified")
            if kind == "excerpt":
                entry.update(
                    units=1,
                    unit_name="pages",
                    needs_ocr=False,
                    note=image_excerpt_note(sidecar),
                )
            elif kind == "original":
                entry.update(
                    units=1,
                    unit_name="pages",
                    needs_ocr=True,
                    note="source originale (capture)",
                )
            else:
                entry.update(
                    units=1,
                    unit_name="pages",
                    needs_ocr=True,
                    note="PROVENANCE A COMPLETER",
                )
        elif suffix in MSG_EXT:
            import olefile

            if olefile.isOleFile(path):
                with olefile.OleFileIO(str(path)) as ole:
                    cp = _msg_read_int(ole, (), "3FFD")
                    subject = _msg_read_text(ole, (), "0037", cp)
                note = subject[:80] + ("…" if len(subject) > 80 else "")
                entry.update(units=1, unit_name="messages", note=note)
            else:
                entry.update(units=1, unit_name="messages", note="fichier OLE invalide")
        elif suffix in LEGACY_EXT:
            entry["note"] = "format legacy : convertir en .docx/.pptx en amont"
    except Exception as exc:
        entry["note"] = f"inventaire impossible : {exc}"
    return entry


# --------------------------------------------------------------------------- #
# Orchestration
# --------------------------------------------------------------------------- #
def iter_sources(in_dir: Path) -> list[Path]:
    """Ne descend pas dans un lien ou une jonction : une jonction vers un
    parent bloquerait la promenade avant le premier fichier."""
    skip_dirs = {"extracts", "output", "analysis", ".git", ".venv", "__pycache__"}
    isjunction = getattr(os.path, "isjunction", None)
    files: list[Path] = []
    for dirpath, dirnames, filenames in os.walk(in_dir, followlinks=False):
        kept: list[str] = []
        for name in dirnames:
            if name in skip_dirs or name.startswith("."):
                continue
            child = Path(dirpath) / name
            try:
                if child.is_symlink() or (isjunction and isjunction(child)):
                    continue
            except OSError:
                continue
            kept.append(name)
        dirnames[:] = kept
        for name in filenames:
            if name.startswith(".") or name.endswith(".meta.json"):
                continue
            path = Path(dirpath) / name
            if path.is_file():
                files.append(path)
    return sorted(files)


def options_signature(opts: argparse.Namespace) -> str:
    payload = {
        "version": VERSION,
        "layout": opts.layout,
        "ratio": opts.table_digit_ratio,
        "vlm": opts.vlm,
        "verify": bool(opts.vlm_verify),
    }
    return hashlib.sha256(json.dumps(payload, sort_keys=True).encode()).hexdigest()[:16]


def safe_out_rel(raw: str) -> str | None:
    """Chemin relatif sous --out. Refuse absolu, lecteur, et .. ."""
    text = (raw or "").replace("\\", "/").strip()
    if not text or text.startswith("/") or re.match(r"^[A-Za-z]:", text):
        return None
    parts = [part for part in text.split("/") if part and part != "."]
    if not parts or any(part == ".." for part in parts):
        return None
    return "/".join(parts)


def extract_one(
    path: Path,
    in_dir: Path,
    out_dir: Path,
    opts: argparse.Namespace,
    signature: str,
    out_rel: str | None = None,
) -> Result:
    if out_rel:
        rel = safe_out_rel(out_rel)
        if rel is None:
            res = Result(rel=out_rel or "")
            res.status = "failed"
            res.error = "out-rel hors de --out"
            return res
    else:
        rel = path.relative_to(in_dir).as_posix()
    res = Result(rel=rel)
    maybe_probe_sleep(path)
    suffix = path.suffix.lower()
    func, kind = pick_extractor(suffix)
    res.kind = kind or suffix.lstrip(".")
    res.bytes = path.stat().st_size

    md_path = out_dir / (rel + ".md")
    meta_path = out_dir / (rel + ".meta.json")
    res.out = md_path.relative_to(out_dir.parent).as_posix()

    if func is None:
        res.status = "unsupported"
        res.warnings.append(
            "format non pris en charge ; convertir en amont ou utiliser un MCP dedie"
        )
        log.warning("non pris en charge : %s", rel)
        return res

    if suffix in IMAGE_EXT:
        sidecar = image_sidecar(path)
        if sidecar.get("kind") == "excerpt":
            res.status = "skipped"
            res.needs_ocr = False
            res.units, res.unit_name = 1, "pages"
            res.warnings.append(
                image_excerpt_note(sidecar) + " : pas un original, preuve = extrait du parent"
            )
            log.info("excerpt, pas d'extraction : %s", rel)
            return res

    res.sha256 = sha256_file(path)
    if not opts.force and md_path.is_file() and meta_path.is_file():
        try:
            old = json.loads(meta_path.read_text(encoding="utf-8"))
        except Exception:
            old = {}
        if old.get("sha256") == res.sha256:
            res.status = "skipped"
            res.units = old.get(old.get("unit_name", "pages"), 0) or 0
            res.unit_name = old.get("unit_name", "pages")
            res.methods = old.get("methods", {})
            res.needs_ocr = bool(old.get("needs_ocr"))
            if old.get("signature") == signature:
                log.info("inchange : %s", rel)
            else:
                res.warnings.append(
                    "extrait conserve : options differentes de la passe enregistree. "
                    "force=true sur ce seul fichier pour reextraire."
                )
                log.info("options differentes, extrait conserve : %s", rel)
            return res

    try:
        body = func(path, opts, res)
    except MissingDependency:
        raise
    except Exception as exc:
        res.status = "failed"
        res.error = f"{type(exc).__name__}: {exc}"
        log.error("echec %s : %s", rel, res.error)
        return res

    meta = {
        "source": rel,
        "kind": res.kind,
        "sha256": res.sha256,
        "bytes": res.bytes,
        "unit_name": res.unit_name,
        res.unit_name: res.units,
        "methods": res.methods,
        "needs_ocr": res.needs_ocr,
        "vlm_disputed_pages": res.disputed_pages,
        "warnings": res.warnings,
        "extracted_at": now_iso(),
        "extractor": f"{EXTRACTOR} {VERSION}",
        "signature": signature,
        "produced_by": f"{EXTRACTOR} {VERSION}",
    }
    if res.numbers is not None:
        meta["numbers"] = res.numbers
    if res.toc is not None:
        meta["toc"] = res.toc
    front_fields: dict[str, Any] = {
        "source": rel,
        "kind": res.kind,
        "sha256": res.sha256,
        res.unit_name: res.units,
        "methods": " ".join(f"{k}={v}" for k, v in sorted(res.methods.items())),
        "needs_ocr": res.needs_ocr,
        "vlm_disputed_pages": [str(p) for p in res.disputed_pages],
        "extracted_at": meta["extracted_at"],
        "produced_by": meta["produced_by"],
        "warnings": res.warnings,
    }
    if out_rel:
        canonical = path.resolve().as_posix()
        meta["canonical_path"] = canonical
        front_fields["canonical_path"] = canonical
    head = frontmatter(front_fields)
    md_path.parent.mkdir(parents=True, exist_ok=True)
    md_path.write_text(head + "\n\n" + body.strip() + "\n", encoding="utf-8")
    meta_path.write_text(
        json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    log.info(
        "ok %s -> %s (%s)",
        rel,
        md_path.name,
        " ".join(f"{k}={v}" for k, v in sorted(res.methods.items())) or "-",
    )
    return res


def _fs_name_key(name: str) -> str:
    """Cle de comparaison de nom de fichier : NFC, et casse ignoree sous NTFS."""
    key = unicodedata.normalize("NFC", name)
    if os.name == "nt":
        return key.casefold()
    return key


def existing_file(path: Path) -> Path | None:
    """is_file() rate sur Windows si le chemin est NFC et le disque NFD, ou
    l'inverse (U+00E9 vs U+0065+U+0301). glob d'un IDE et --file d'un agent
    n'utilisent pas toujours la meme forme."""
    if path.is_file():
        return path.resolve()
    parent = path.parent
    if not parent.is_dir():
        return None
    wanted = _fs_name_key(path.name)
    matches = [
        child
        for child in parent.iterdir()
        if child.is_file() and _fs_name_key(child.name) == wanted
    ]
    if len(matches) == 1:
        return matches[0].resolve()
    return None


class PathRefused(Exception):
    """Chemin absolu, ou resolution hors de la racine de l'affaire."""

    def __init__(self, raw: str) -> None:
        super().__init__(raw)
        self.raw = raw


def _under_root(path: Path, root: Path) -> bool:
    resolved = path.resolve()
    base = root.resolve()
    try:
        resolved.relative_to(base)
        return True
    except ValueError:
        if os.name != "nt":
            return False
    folded = [part.casefold() for part in resolved.parts]
    base_folded = [part.casefold() for part in base.parts]
    return folded[: len(base_folded)] == base_folded


def _unanchored(raw: str) -> bool:
    text = (raw or "").strip().replace("\\", "/")
    if not text or text.startswith("//"):
        return True
    if Path(raw.strip()).is_absolute():
        return True
    if os.name == "nt" and len(text) >= 2 and text[0].isalpha() and text[1] == ":":
        return True
    return False


def anchored(raw: str, root: Path) -> Path | None:
    """Chemin relatif a root. None si absolu ou si la resolution en sort."""
    if _unanchored(raw):
        return None
    resolved = (root / raw.strip()).resolve()
    if not _under_root(resolved, root):
        return None
    return resolved


def resolve_input_file(raw: str, root: Path, in_dir: Path) -> Path | None:
    """Nom seul (measures.xlsx) ou chemin relatif a --root.

    Un chemin absolu, un lecteur, ou une resolution hors de l'affaire leve
    PathRefused. Le fichier n'est pas lu."""
    text = (raw or "").strip()
    if _unanchored(text) or ".." in Path(text).parts:
        raise PathRefused(text)
    found = existing_file(root / text)
    if found is None:
        found = existing_file(in_dir / text)
    if found is None:
        return None
    if not _under_root(found, root):
        raise PathRefused(text)
    return found


_MARKUP_ANNOTS = frozenset({"Highlight", "Underline", "StrikeOut", "Squiggly"})
_SKIP_ANNOTS = frozenset({"Popup", "Link"})


def _one_line(text: str) -> str:
    return " ".join((text or "").replace("\r", " ").replace("\n", " ").split())


_PDF_DATE_RE = re.compile(
    r"^D:(?P<y>\d{4})"
    r"(?:(?P<mo>\d{2})"
    r"(?:(?P<d>\d{2})"
    r"(?:(?P<h>\d{2})"
    r"(?:(?P<mi>\d{2})"
    r"(?:(?P<s>\d{2}))?)?)?)?)?"
    r"(?P<tz>Z|[+\-]\d{2}'\d{2}'?)?"
    r"$"
)


def format_pdf_date(raw: str) -> str:
    """D:20261023114450+02'00' devient 2026-10-23 11:44:50 +02:00.

    Un champ incomplet ou inconnu est renvoyé tel quel.
    """
    text = _one_line(raw)
    if not text:
        return ""
    match = _PDF_DATE_RE.match(text)
    if not match or not match.group("mo") or not match.group("d"):
        return text
    out = f"{match.group('y')}-{match.group('mo')}-{match.group('d')}"
    hour, minute = match.group("h"), match.group("mi")
    if hour and minute:
        out += f" {hour}:{minute}:{match.group('s') or '00'}"
    elif hour:
        return text
    tz = match.group("tz") or ""
    if tz == "Z":
        out += " Z"
    elif len(tz) >= 6:
        out += f" {tz[0]}{tz[1:3]}:{tz[4:6]}"
    return out


def _annot_type_name(annot: Any) -> str:
    kind = getattr(annot, "type", None)
    if isinstance(kind, tuple) and len(kind) > 1 and kind[1]:
        return str(kind[1])
    return ""


def collect_pdf_annots(path: Path) -> list[dict[str, str]]:
    """Notes, surlignages et autres annotations. Pas le flux de page.

    Le texte d'une note collante est dans info['content'], pas dans get_text
    (PyMuPDF #819). Le passage visé n'est lu que pour les marquages : un
    rectangle de note, d'encre ou de tampon ramasserait du texte non visé.
    """
    import pymupdf

    rows: list[dict[str, str]] = []
    doc = pymupdf.open(path)
    try:
        for index in range(doc.page_count):
            page = doc[index]
            annots = page.annots()
            if not annots:
                continue
            for annot in annots:
                type_name = _annot_type_name(annot)
                if type_name in _SKIP_ANNOTS:
                    continue
                info = annot.info or {}
                row = {
                    "page": str(index + 1),
                    "type": type_name or "?",
                    "author": _one_line(str(info.get("title") or "")),
                    "date": format_pdf_date(
                        str(info.get("creationDate") or info.get("modDate") or "")
                    ),
                    "content": _one_line(str(info.get("content") or "")),
                }
                if type_name in _MARKUP_ANNOTS:
                    try:
                        marked = page.get_textbox(annot.rect) or ""
                    except Exception:
                        marked = ""
                    row["passage"] = _one_line(marked)
                rows.append(row)
    finally:
        doc.close()
    return rows


def _cell(text: str) -> str:
    """Une cellule de tableau : pas de barre verticale brute, pas de saut de ligne."""
    return _one_line(text).replace("\\", "\\\\").replace("|", "\\|")


def _annot_row(row: dict[str, str]) -> str:
    passage = row.get("passage", "")
    return (
        f"| {_cell(row['page'])} | {_cell(row['type'])} | {_cell(row['author'])} "
        f"| {_cell(row['date'])} | {_cell(row['content'])} | {_cell(passage)} |"
    )


def _annot_table(rows: list[dict[str, str]]) -> list[str]:
    return [
        "| page | type | auteur | date | commentaire | passage |",
        "| --- | --- | --- | --- | --- | --- |",
        *(_annot_row(row) for row in rows),
    ]


def extract_annots_file(
    path: Path, rel: str, out_dir: Path, opts: argparse.Namespace
) -> Result:
    """Écrit extracts/<rel>.annot.md sans toucher au miroir des pages."""
    res = Result(rel=rel, kind="annot")
    res.sha256 = sha256_file(path)
    res.bytes = path.stat().st_size
    md_path = out_dir / f"{rel}.annot.md"
    meta_path = out_dir / f"{rel}.annot.meta.json"
    res.out = f"extracts/{rel}.annot.md"
    if path.suffix.lower() != ".pdf":
        res.status = "unsupported"
        res.error = "annotations : PDF seulement"
        return res
    if meta_path.is_file() and not opts.force:
        try:
            old = json.loads(meta_path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            old = {}
        if isinstance(old, dict) and old.get("sha256") == res.sha256 and md_path.is_file():
            res.status = "skipped"
            res.units = int(old.get("annots") or 0)
            res.unit_name = "annots"
            res.methods = {"annot": res.units}
            return res
    try:
        rows = collect_pdf_annots(path)
    except Exception as exc:
        res.status = "failed"
        res.error = f"{type(exc).__name__}: {exc}"
        return res
    produced = f"{EXTRACTOR} {VERSION}"
    head = frontmatter(
        {
            "source": rel,
            "kind": "annot",
            "sha256": res.sha256,
            "produced_by": produced,
            "revue": "rien n'est tranche",
        }
    )
    body = [
        "Revue, rien n'est tranché. Ces lignes sont des commentaires, pas des mesures.",
        "",
    ]
    if rows:
        body.extend(_annot_table(rows))
    else:
        body.append("Aucune annotation.")
    md_path.parent.mkdir(parents=True, exist_ok=True)
    md_path.write_text(head + "\n\n" + "\n".join(body) + "\n", encoding="utf-8")
    meta = {
        "source": rel,
        "kind": "annot",
        "sha256": res.sha256,
        "bytes": res.bytes,
        "annots": len(rows),
        "produced_by": produced,
        "extracted_at": now_iso(),
    }
    meta_path.write_text(json.dumps(meta, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    res.units = len(rows)
    res.unit_name = "annots"
    res.methods = {"annot": len(rows)}
    res.status = "ok"
    return res


def run_annots(
    files: list[Path],
    opts: argparse.Namespace,
    root: Path,
    in_dir: Path,
    out_dir: Path,
) -> int:
    """Sidecar par PDF. N'écrit ni le .pdf.md des pages, ni _index.json."""
    out_dir.mkdir(parents=True, exist_ok=True)
    entries: list[dict[str, Any]] = []
    for path in files:
        rel = path.resolve().relative_to(in_dir.resolve()).as_posix()
        entries.append(extract_annots_file(path, rel, out_dir, opts).as_dict())
    counts = {
        status: sum(1 for item in entries if item.get("status") == status)
        for status in ("ok", "skipped", "unsupported", "failed")
    }
    report = {
        "tool": f"{EXTRACTOR} {VERSION}",
        "mode": "annots",
        "root": str(root),
        "out": str(out_dir),
        "generated_at": now_iso(),
        "files": entries,
        "counts": counts,
    }
    emit(report, opts)
    log.info(
        "annotations : %d ok, %d inchanges, %d non pris en charge, %d echecs",
        counts["ok"],
        counts["skipped"],
        counts["unsupported"],
        counts["failed"],
    )
    if counts["failed"] or counts["unsupported"]:
        return 1
    return 0


def build_parser() -> argparse.ArgumentParser:
    ap = argparse.ArgumentParser(
        prog="extract.py",
        description="Extraction documentaire agent-lab, idempotente et tracable.",
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    ap.add_argument("--in", dest="in_dir", default="sources", help="repertoire source")
    ap.add_argument("--out", dest="out_dir", default="extracts", help="repertoire cible")
    ap.add_argument("--root", default=".", help="racine de l'affaire")
    ap.add_argument(
        "--out-rel",
        default="",
        help="chemin relatif sous --out pour un seul --file, y compris hors de --in",
    )
    ap.add_argument(
        "--file",
        action="append",
        default=[],
        help="fichier relatif a --root (sources/a.pdf) ou nom seul dans --in. Absolu refuse",
    )
    ap.add_argument(
        "--cover",
        default="",
        help="chemin absolu d'un PDF : texte des pages 1 et 2 sur stdout, sans ecrire",
    )
    ap.add_argument("--force", action="store_true", help="reextraire meme si inchange")
    ap.add_argument(
        "--annots",
        action="store_true",
        help="sidecar des annotations PDF, sans reecrire l'extrait des pages",
    )
    ap.add_argument(
        "--layout",
        choices=("auto", "on", "off"),
        default="auto",
        help="moteur ONNX : auto = pages a tableau seulement (defaut)",
    )
    ap.add_argument(
        "--table-digit-ratio",
        type=float,
        default=DEFAULT_DIGIT_RATIO,
        help="densite de chiffres au-dela de laquelle une page passe en layout",
    )
    ap.add_argument("--vlm", choices=("off", "auto"), default="off", help="tier vision")
    ap.add_argument("--vlm-max-pages", type=int, default=20, help="plafond d'appels VLM")
    ap.add_argument("--vlm-verify", action="store_true", help="double lecture 200/288 dpi")
    ap.add_argument("--inventory-only", action="store_true", help="inventaire, sans extraire")
    ap.add_argument(
        "--inventory-worker",
        action="store_true",
        help=argparse.SUPPRESS,
    )
    ap.add_argument(
        "--extract-worker",
        action="store_true",
        help=argparse.SUPPRESS,
    )
    ap.add_argument(
        "--allow-heavy",
        action="store_true",
        help="extraction sans plafond par fichier",
    )
    ap.add_argument(
        "--probe-budget",
        type=float,
        default=0,
        help="secondes par fichier, 0 = 20 a l'inventaire et 180 a l'extraction",
    )
    ap.add_argument("--json-report", default="", help="'-' pour stdout, sinon un chemin")
    ap.add_argument("-v", "--verbose", action="store_true")
    ap.add_argument("--version", action="version", version=f"{EXTRACTOR} {VERSION}")
    return ap


def _emit_line(payload: dict[str, Any]) -> None:
    sys.stdout.write(json.dumps(payload, ensure_ascii=False) + "\n")
    sys.stdout.flush()


def _readline(stream: Any, timeout: float | None) -> str | None:
    """None : le delai est depasse. Chaine vide : fin de flux."""
    box: queue.Queue[str | None] = queue.Queue(maxsize=1)

    def _read() -> None:
        try:
            box.put(stream.readline())
        except Exception:
            box.put("")

    threading.Thread(target=_read, daemon=True).start()
    try:
        if timeout is None:
            return box.get()
        return box.get(timeout=timeout)
    except queue.Empty:
        return None


def _stop_proc(proc: subprocess.Popen[str], *, kill: bool) -> None:
    if proc.poll() is None:
        try:
            if proc.stdin:
                proc.stdin.close()
        except Exception:
            pass
        if kill:
            proc.kill()
        try:
            proc.wait(timeout=5)
        except subprocess.TimeoutExpired:
            proc.kill()
            try:
                proc.wait(timeout=5)
            except subprocess.TimeoutExpired:
                pass
    drain = getattr(proc, "drain_thread", None)
    if drain is not None:
        drain.join(timeout=2)


def install_subprocess_text_replace() -> None:
    """PyMuPDF sonde Tesseract avec subprocess.run(text=True).

    where.exe et tesseract répondent dans la page de codes de la console
    (cp850), pas en UTF-8. Sans errors=replace, le fil de lecture lève
    UnicodeDecodeError alors que l'extraction, elle, continue.
    """
    current = subprocess.run
    if getattr(current, "_agentlab_text_replace", False):
        return

    def run(*args, **kwargs):
        if (kwargs.get("text") or kwargs.get("universal_newlines")) and "errors" not in kwargs:
            kwargs["errors"] = "replace"
        return current(*args, **kwargs)

    run._agentlab_text_replace = True  # type: ignore[attr-defined]
    subprocess.run = run  # type: ignore[assignment]


def _spawn(cmd: list[str]) -> subprocess.Popen[str]:
    env = os.environ.copy()
    env["PYTHONUNBUFFERED"] = "1"
    env["PYTHONIOENCODING"] = "utf-8"
    env["PYTHONUTF8"] = "1"
    prepare_native_dll_search(env)
    proc = subprocess.Popen(
        cmd,
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        encoding="utf-8",
        errors="replace",
        env=env,
    )

    def _drain() -> None:
        if proc.stderr is None:
            return
        for line in proc.stderr:
            sys.stderr.write(line)
            sys.stderr.flush()

    thread = threading.Thread(target=_drain, daemon=True)
    thread.start()
    proc.drain_thread = thread  # type: ignore[attr-defined]
    return proc


def _await_ready(proc: subprocess.Popen[str]) -> bool:
    if proc.stdout is None:
        return False
    payload, cause, _noise = _read_worker_message(proc.stdout, WORKER_READY_TIMEOUT_S)
    if cause or payload is None:
        return False
    return payload.get("ready") is True


def _log_worker_noise(line: str) -> None:
    """MuPDF écrit « error » pour un calque sans config par défaut. Ce n'est pas un échec."""
    if "no default layer config" in line.casefold():
        log.debug("%s", line)
        return
    log.warning("%s", line)


def _read_worker_message(
    stdout: Any, budget: float | None
) -> tuple[dict[str, Any] | None, str, list[str]]:
    """Lit le canal JSON en laissant passer le bruit MuPDF.

    Le plafond couvre toute l'attente de la reponse, pas chaque ligne.
    Retour (objet, cause, bruit). cause vaut \"\" quand l'objet est la,
    \"budget\" quand le delai est depasse, \"eof\" quand le flux se ferme.
    """
    started = time.monotonic()
    noise: list[str] = []
    while True:
        if budget is None:
            remaining: float | None = None
        else:
            remaining = budget - (time.monotonic() - started)
            if remaining <= 0:
                return None, "budget", noise
        line = _readline(stdout, remaining)
        if line is None:
            return None, "budget", noise
        if line == "":
            return None, "eof", noise
        stripped = line.strip()
        if not stripped:
            continue
        try:
            payload = json.loads(stripped)
        except json.JSONDecodeError:
            _log_worker_noise(stripped)
            noise.append(stripped)
            continue
        if not isinstance(payload, dict):
            _log_worker_noise(stripped)
            noise.append(stripped)
            continue
        return payload, "", noise


def _remember_noise(entry: dict[str, Any], noise: list[str]) -> None:
    if not noise:
        return
    warnings = entry.get("warnings")
    if isinstance(warnings, list):
        for line in noise:
            if line not in warnings:
                warnings.append(line)
        return
    note = entry.get("note")
    if isinstance(note, str):
        extra = " ; ".join(line for line in noise if line not in note)
        if extra:
            entry["note"] = f"{note} ; {extra}"


def _script_cmd(*args: str) -> list[str]:
    return [sys.executable, str(Path(__file__).resolve()), *args]


def _budget_note(kind: str, budget: float | None) -> str:
    if budget is None:
        return f"{kind} interrompue"
    return f"{kind} interrompue apres {budget:g} s"


def heavy_inventory_entry(path: Path, rel: str, budget: float | None) -> dict[str, Any]:
    suffix = path.suffix.lower()
    try:
        size = path.stat().st_size
    except OSError:
        size = 0
    return {
        "source": rel,
        "extension": suffix,
        "bytes": size,
        "units": None,
        "unit_name": "",
        "needs_ocr": False,
        "supported": pick_extractor(suffix)[0] is not None,
        "note": _budget_note("sonde", budget),
        "heavy": True,
    }


def heavy_extract_entry(path: Path, rel: str, budget: float | None) -> dict[str, Any]:
    suffix = path.suffix.lower()
    _func, kind = pick_extractor(suffix)
    try:
        size = path.stat().st_size
    except OSError:
        size = 0
    return {
        "source": rel,
        "status": "heavy",
        "kind": kind or suffix.lstrip("."),
        "extract": "",
        "sha256": "",
        "bytes": size,
        "pages": 0,
        "methods": {},
        "needs_ocr": False,
        "warnings": [_budget_note("extraction", budget)],
    }


def supervise_files(
    files: list[Path],
    in_dir: Path,
    budget: float | None,
    spawn: Callable[[], subprocess.Popen[str]],
    on_timeout: Callable[[Path, str, float | None], dict[str, Any]],
    out_rel: str = "",
) -> tuple[list[dict[str, Any]], int, str]:
    """Un worker pour le lot. S'il depasse le budget, on le tue et on reprend."""
    pending = [path.resolve() for path in files]
    entries: list[dict[str, Any]] = []
    proc: subprocess.Popen[str] | None = None

    def start() -> str | None:
        nonlocal proc
        proc = spawn()
        if proc.stdout is None or proc.stdin is None:
            return "worker sans tuyau"
        if not _await_ready(proc):
            return "worker muet au demarrage"
        return None

    fatal = start()
    if fatal:
        if proc is not None:
            _stop_proc(proc, kill=True)
        return entries, 1, fatal

    try:
        while pending:
            path = pending[0]
            try:
                rel = path.relative_to(in_dir).as_posix()
            except ValueError:
                rel = path.name
            assert proc is not None and proc.stdin is not None and proc.stdout is not None
            job = {"path": str(path), "source": rel}
            if out_rel:
                job["out_rel"] = out_rel
            proc.stdin.write(json.dumps(job, ensure_ascii=False) + "\n")
            proc.stdin.flush()
            payload, cause, noise = _read_worker_message(proc.stdout, budget)
            if payload is None:
                if cause == "budget":
                    log.warning("budget depasse : %s", rel)
                    entry = on_timeout(path, rel, budget)
                elif noise:
                    log.warning("reponse illisible : %s", rel)
                    entry = on_timeout(path, rel, None)
                else:
                    log.warning("worker arrete pendant %s", rel)
                    entry = on_timeout(path, rel, None)
                _remember_noise(entry, noise)
                _stop_proc(proc, kill=True)
                entries.append(entry)
                pending.pop(0)
                if not pending:
                    proc = None
                    break
                fatal = start()
                if fatal:
                    return entries, 1, fatal
                continue
            if noise:
                _remember_noise(payload, noise)
            if payload.get("status") == "missing_dependency":
                return entries, 4, str(payload.get("error") or "dependance manquante")
            entries.append(payload)
            pending.pop(0)
        return entries, 0, ""
    finally:
        if proc is not None:
            _stop_proc(proc, kill=False)


def _read_job() -> dict[str, Any] | None:
    raw = sys.stdin.readline()
    if not raw:
        return None
    raw = raw.strip()
    if not raw:
        return None
    return json.loads(raw)


def run_inventory_worker() -> int:
    install_subprocess_text_replace()
    _emit_line({"ready": True})
    while True:
        try:
            req = _read_job()
        except json.JSONDecodeError as exc:
            _emit_line({"source": "?", "note": f"inventaire impossible : {exc}", "heavy": False})
            continue
        if req is None:
            return 0
        path = Path(req.get("path") or "")
        source = str(req.get("source") or path.name)
        try:
            entry = {"source": source}
            entry.update(inventory_one(path))
        except Exception as exc:
            entry = heavy_inventory_entry(path, source, None)
            entry["heavy"] = False
            entry["note"] = f"inventaire impossible : {exc}"
        _emit_line(entry)


def run_extract_worker(opts: argparse.Namespace) -> int:
    prepare_native_dll_search()
    install_subprocess_text_replace()
    root = Path(opts.root).resolve()
    # Le parent passe des chemins deja resolus, donc absolus, et deja sous root.
    in_dir = Path(opts.in_dir).resolve()
    out_dir = Path(opts.out_dir).resolve()
    if not _under_root(in_dir, root) or not _under_root(out_dir, root):
        log.error("chemin hors affaire : --in %s --out %s", opts.in_dir, opts.out_dir)
        return 2
    opts.vlm_cache = out_dir / ".cache" / "vlm"
    out_dir.mkdir(parents=True, exist_ok=True)
    signature = options_signature(opts)
    _emit_line({"ready": True})
    while True:
        try:
            req = _read_job()
        except json.JSONDecodeError as exc:
            _emit_line({"source": "?", "status": "failed", "error": str(exc), "methods": {}, "warnings": []})
            continue
        if req is None:
            return 0
        path = Path(req.get("path") or "")
        if not _under_root(path, root):
            _emit_line(
                {
                    "source": path.name or "?",
                    "status": "failed",
                    "error": "chemin hors affaire",
                    "methods": {},
                    "warnings": [],
                }
            )
            continue
        try:
            asked = str(req.get("out_rel") or "").strip() or None
            res = extract_one(path, in_dir, out_dir, opts, signature, out_rel=asked)
        except MissingDependency as exc:
            _emit_line({"status": "missing_dependency", "error": str(exc)})
            return 4
        except Exception as exc:
            source = str(req.get("source") or path.name)
            failed = heavy_extract_entry(path, source, None)
            failed["status"] = "failed"
            failed["warnings"] = []
            failed["error"] = f"{type(exc).__name__}: {exc}"
            _emit_line(failed)
            continue
        _emit_line(res.as_dict())


def _extract_worker_cmd(
    opts: argparse.Namespace, in_dir: Path, out_dir: Path, root: Path
) -> list[str]:
    cmd = _script_cmd(
        "--extract-worker",
        "--in",
        str(in_dir),
        "--out",
        str(out_dir),
        "--root",
        str(root),
        "--layout",
        opts.layout,
        "--table-digit-ratio",
        str(opts.table_digit_ratio),
        "--vlm",
        opts.vlm,
        "--vlm-max-pages",
        str(opts.vlm_max_pages),
    )
    if opts.force:
        cmd.append("--force")
    if opts.vlm_verify:
        cmd.append("--vlm-verify")
    if opts.verbose:
        cmd.append("-v")
    return cmd


def _file_budget(opts: argparse.Namespace, default: float) -> float | None:
    if opts.allow_heavy and not opts.inventory_only:
        return None
    if opts.probe_budget > 0:
        return opts.probe_budget
    return default


def _finish_inventory(
    report: dict[str, Any], items: list[dict[str, Any]], opts: argparse.Namespace
) -> int:
    report["mode"] = "inventory"
    report["files"] = items
    totals: dict[str, int] = {}
    for item in items:
        if item.get("units"):
            totals[item["unit_name"]] = totals.get(item["unit_name"], 0) + item["units"]
    report["totals"] = totals
    report["needs_ocr"] = [i["source"] for i in items if i.get("needs_ocr")]
    report["unsupported"] = [i["source"] for i in items if not i.get("supported")]
    heavy = [i["source"] for i in items if i.get("heavy")]
    if heavy:
        report["heavy"] = heavy
    emit(report, opts)
    log.info(
        "inventaire : %d fichiers, %s, %d a OCR, %d non pris en charge",
        len(items),
        ", ".join(f"{v} {k}" for k, v in sorted(totals.items())) or "0 unite",
        len(report["needs_ocr"]),
        len(report["unsupported"]),
    )
    if heavy:
        log.info("lourds : %s", ", ".join(heavy))
    return 0


def main(argv: Sequence[str] | None = None) -> int:
    opts = build_parser().parse_args(argv)
    setup_logging(opts.verbose)
    prepare_native_dll_search()
    if opts.cover:
        return run_cover(opts.cover)
    if opts.inventory_worker:
        return run_inventory_worker()
    if opts.extract_worker:
        return run_extract_worker(opts)

    root = Path(opts.root).resolve()
    in_dir = anchored(opts.in_dir, root)
    out_dir = anchored(opts.out_dir, root)
    if in_dir is None or out_dir is None:
        log.error("chemin hors affaire : --in %s --out %s", opts.in_dir, opts.out_dir)
        return 2
    opts.vlm_cache = out_dir / ".cache" / "vlm"

    out_rel = safe_out_rel(opts.out_rel) if opts.out_rel else ""
    if opts.out_rel and not out_rel:
        log.error("--out-rel invalide : %s", opts.out_rel)
        return 2

    if not in_dir.is_dir():
        log.error("repertoire source absent : %s", in_dir)
        return 3

    if opts.file:
        if out_rel and len(opts.file) != 1:
            log.error("--out-rel exige un seul --file")
            return 2
        files = []
        for raw in opts.file:
            try:
                candidate = resolve_input_file(raw, root, in_dir)
            except PathRefused:
                log.error("chemin hors affaire : %s", raw)
                return 2
            if candidate is None:
                tried = Path(raw) if Path(raw).is_absolute() else f"{root / raw} ou {in_dir / raw}"
                log.error("fichier absent : %s", tried)
                return 2
            files.append(candidate)
    else:
        files = iter_sources(in_dir)

    for path in files:
        if not _under_root(path, root):
            log.error("chemin hors affaire : %s", path)
            return 2

    if not files:
        log.error("aucune source dans %s", in_dir)
        return 3

    report: dict[str, Any] = {
        "tool": f"{EXTRACTOR} {VERSION}",
        "root": str(root),
        "in": str(in_dir),
        "generated_at": now_iso(),
    }

    if opts.annots:
        return run_annots(files, opts, root, in_dir, out_dir)

    if opts.inventory_only:
        budget = _file_budget(opts, DEFAULT_INVENTORY_BUDGET_S)
        items, code, message = supervise_files(
            files,
            in_dir,
            budget,
            lambda: _spawn(_script_cmd("--inventory-worker")),
            heavy_inventory_entry,
        )
        if code:
            log.error("%s", message)
            return code
        return _finish_inventory(report, items, opts)

    out_dir.mkdir(parents=True, exist_ok=True)
    budget = _file_budget(opts, DEFAULT_EXTRACT_BUDGET_S)
    entries, code, message = supervise_files(
        files,
        in_dir,
        budget,
        lambda: _spawn(_extract_worker_cmd(opts, in_dir, out_dir, root)),
        heavy_extract_entry,
        out_rel=out_rel,
    )
    if code:
        log.error("%s", message)
        return code

    signature = options_signature(opts)
    index = {
        "generated_at": now_iso(),
        "extractor": f"{EXTRACTOR} {VERSION}",
        "signature": signature,
        "files": entries,
    }
    (out_dir / "_index.json").write_text(
        json.dumps(index, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    write_quality(root, in_dir, out_dir)
    _publish_carte(root, in_dir, entries)

    report["mode"] = "extract"
    report["out"] = str(out_dir)
    report["files"] = entries
    counts = {
        status: sum(1 for item in entries if item.get("status") == status)
        for status in ("ok", "skipped", "unsupported", "failed", "heavy")
    }
    report["counts"] = counts
    report["needs_ocr"] = [item["source"] for item in entries if item.get("needs_ocr")]
    report["vlm_disputed"] = [
        item["source"] for item in entries if item.get("vlm_disputed_pages")
    ]
    emit(report, opts)
    log.info(
        "termine : %d ok, %d inchanges, %d non pris en charge, %d echecs",
        counts["ok"],
        counts["skipped"],
        counts["unsupported"],
        counts["failed"],
    )
    if counts["heavy"]:
        log.info("lourds : %d", counts["heavy"])
    if counts["failed"] or counts["unsupported"]:
        return 1
    return 0


_PAGE_METHOD_RE = re.compile(r"<!--\s*page:(\d+)\s+method:(\w+)")


def _publish_carte(root: Path, in_dir: Path, entries: list[dict[str, Any]]) -> None:
    """Les mots de l'extrait vont sur la source dans la carte. Sans projet, on continue."""
    pairs: list[tuple[Path, Path]] = []
    for item in entries:
        if item.get("status") not in {"ok", "skipped"}:
            continue
        source_rel = str(item.get("source") or "")
        if not source_rel or ".." in Path(source_rel).parts:
            continue
        source = in_dir / source_rel
        md = root / "extracts" / f"{source_rel}.md"
        if source.is_file() and md.is_file():
            pairs.append((source, md))
    if not pairs:
        return
    try:
        import carte
    except ImportError:
        scripts = Path(__file__).resolve().parent
        if str(scripts) not in sys.path:
            sys.path.insert(0, str(scripts))
        import carte
    try:
        carte.index_sources(root, pairs)
    except carte.CarteError:
        return


def write_quality(root: Path, in_dir: Path, out_dir: Path) -> None:
    """Agrège les metas déjà sur disque. Ne rouvre aucun PDF."""
    pages: dict[str, int] = {"native": 0, "layout": 0, "vlm": 0, "none": 0}
    needs_ocr: list[str] = []
    stale: list[str] = []
    disputed: list[str] = []
    missing: list[str] = []
    indexed = 0
    files = 0
    metas = [
        path
        for path in out_dir.rglob("*.meta.json")
        if not any(part.startswith(".") for part in path.relative_to(out_dir).parts)
    ]
    for meta_path in sorted(metas):
        try:
            payload = json.loads(meta_path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            continue
        if not isinstance(payload, dict):
            continue
        if payload.get("kind") == "annot" or meta_path.name.endswith(".annot.meta.json"):
            continue
        source = payload.get("source")
        if not isinstance(source, str) or not source:
            continue
        files += 1
        methods = payload.get("methods")
        if isinstance(methods, dict):
            for key, value in methods.items():
                if isinstance(value, bool) or not isinstance(value, (int, float)):
                    continue
                pages[str(key)] = pages.get(str(key), 0) + int(value)
        if payload.get("needs_ocr"):
            needs_ocr.append(source)
        if payload.get("vlm_disputed_pages"):
            disputed.append(source)
        covered: set[int] = set()
        numbers = payload.get("numbers")
        if isinstance(numbers, list):
            for entry in numbers:
                if not isinstance(entry, dict) or entry.get("origin") != "pdf":
                    continue
                bbox = entry.get("bbox")
                if not isinstance(bbox, list) or len(bbox) != 4:
                    continue
                indexed += 1
                if entry.get("method") == "native" and isinstance(entry.get("page"), int):
                    covered.add(entry["page"])
        recorded = payload.get("sha256")
        origin = in_dir / source
        if origin.is_file() and isinstance(recorded, str) and recorded:
            if sha256_file(origin) != recorded:
                stale.append(source)
        md_path = meta_path.with_name(meta_path.name.removesuffix(".meta.json") + ".md")
        if not md_path.is_file():
            continue
        text = md_path.read_text(encoding="utf-8", errors="replace")
        anchors = list(_PAGE_METHOD_RE.finditer(text))
        for index, match in enumerate(anchors):
            if match.group(2) != "native":
                continue
            page_no = int(match.group(1))
            end = anchors[index + 1].start() if index + 1 < len(anchors) else len(text)
            if page_no not in covered and NUM_RE.search(text[match.end() : end]):
                missing.append(f"{source}#{page_no}")
    quality = {
        "tool": "extract.py",
        "version": VERSION,
        "root": str(root),
        "files": files,
        "pages_by_method": pages,
        "needs_ocr": sorted(needs_ocr),
        "stale": sorted(stale),
        "vlm_disputed": sorted(disputed),
        "numbers_indexed": indexed,
        "numbers_pages_missing": sorted(missing),
    }
    (out_dir / "_quality.json").write_text(
        json.dumps(quality, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )


def emit(report: dict[str, Any], opts: argparse.Namespace) -> None:
    if not opts.json_report:
        return
    text = json.dumps(report, ensure_ascii=False, indent=2) + "\n"
    if opts.json_report == "-":
        # Windows cp1252 stdout casse un nom comme Presentation_EP_BBM.pdf.
        sys.stdout.buffer.write(text.encode("utf-8"))
        sys.stdout.buffer.flush()
    else:
        Path(opts.json_report).write_text(text, encoding="utf-8")


if __name__ == "__main__":
    sys.exit(main())
