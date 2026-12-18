#!/usr/bin/env python3
"""Reprises ``output/reprise/<nom>.md`` : lecture, plus deux écritures hors livrable.

Rôle : lister les brouillons en cours, proposer un choix sans décider, vérifier
la cohérence cases / livrable. ``--noter`` écrit dans ``output/reprise/<nom>.md``
(jamais le livrable). ``--select`` sur un ``CHOIX : unique`` écrit le palier
``output/reprise/<nom>.palier`` (nombre de ``## `` du livrable) : le plugin
n'autorise ensuite qu'un seul ``## `` de plus. Le palier avance aussi à un
message utilisateur de la même session (plugin) ; une session neuve exige
``/reprendre``.

Commandes (racine d'affaire, dossier ``output/`` requis) :

- ``--list`` : au plus 5 lignes ``Reprises en cours : N``, puis ``k/n sections``
  et « Prochaine étape » ; ligne « … M autres » si besoin.
- ``--select [texte]`` : liste éventuelle, puis dernière ligne exactement
  ``CHOIX : unique <nom>``, ``CHOIX : question`` ou ``CHOIX : aucune``.
- ``--check <nom>`` : ``COHÉRENT`` ou une ou plusieurs lignes ``ÉCART : …``.
- ``--noter <nom> --texte <point>`` : ajoute ``- [ ] <point> (AAAA-MM-JJ)`` sous
  « En attente : » et remet « Statut : en cours ». Une ligne de réponse :
  ``Noté dans output/reprise/<nom>.md (A<n>).`` Code 0 ; refus : code 3 ;
  écriture impossible : code 6.

Format cible (étiquettes nues ; l'agent peut aussi écrire du Markdown riche)::

    Reprise — <nom>
    Livrable : output/<chemin>.md
    Statut : en cours
    Créée : AAAA-MM-JJ

    Sections :
    - [x] <titre exact d'un ## du livrable> (AAAA-MM-JJ)
    - [ ] <titre exact>

    …

    En attente :
    - [ ] <point noté par l'utilisateur, avec le titre de la section visée> (AAAA-MM-JJ)
    - [x] <point déjà traité> (AAAA-MM-JJ)

    Prochaine étape : <une phrase>

En cours = Statut « en cours » (première étiquette Statut) ou au moins une case
``- [ ]`` (Sections ou En attente).

Les cases qui suivent l'étiquette « En attente » (seule sur sa ligne ; titre,
gras, puce et espaces insécables admis) sont des points en attente. Toute autre
ligne non vide qui n'est pas une case ferme cette zone.

Portée des cases :

- Une case est une ligne **non indentée** qui commence par ``- [ ]``, ``- [x]`` ou
  ``- [X]``. Une ligne indentée (``  - [ ] …``) n'est pas une case : elle est
  ignorée et ferme la zone « En attente ».
- Une case qui n'est pas dans la zone « En attente » compte comme Section, où
  qu'elle soit.
- La reprise n'a de case que sous « Sections : » et « En attente : », et ne
  contient aucun bloc de code.
- Un point tient sur **une seule ligne**. Une suite de point coupée sur la ligne
  suivante ferme la zone, et les cases qui suivent comptent alors comme Sections.
"""
from __future__ import annotations

import argparse, os, re, sys, tempfile, time, unicodedata
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

PARIS = ZoneInfo("Europe/Paris")
LIVRABLE_RE = re.compile(r"^Livrable\s*:\s*(.+)$", re.IGNORECASE)
STATUT_RE = re.compile(r"^Statut\s*:\s*(.+)$", re.IGNORECASE)
PROCHAINE_RE = re.compile(r"^Prochaine étape\s*:\s*(.+)$", re.IGNORECASE)
CASE_RE = re.compile(r"^-\s*\[(x| )\]\s*(.+?)(?:\s*\(\d{4}-\d{2}-\d{2}\))?\s*$", re.IGNORECASE)
OUTPUT_MD_RE = re.compile(r"output/([^\s`/]+(?:/[^\s`]+)*)\.md", re.IGNORECASE)
HEADING_RE = re.compile(r"^#{1,6}\s")

@dataclass
class FieldParse:
    livrable: str | None = None
    statut: str = "?"
    prochaine: str = "?"
    sections: list[tuple[bool, str]] = field(default_factory=list)
    attente: list[tuple[bool, str]] = field(default_factory=list)

@dataclass
class Reprise:
    nom: str
    path: Path
    livrable: str | None
    statut: str
    sections: list[tuple[bool, str]] = field(default_factory=list)
    attente: list[tuple[bool, str]] = field(default_factory=list)
    prochaine: str = "?"
    legacy: bool = False
    mtime: float = 0.0
    raw: str = ""
    collision: bool = False

def emit(text: str) -> None:
    sys.stdout.write(text if text.endswith("\n") else text + "\n")

def fold(s: str) -> str:
    n = unicodedata.normalize("NFD", s.casefold())
    return "".join(c for c in n if unicodedata.category(c) != "Mn")

def norm_title(s: str) -> str:
    return re.sub(r"\s+", " ", re.sub(r"\*\*", "", s).strip())

def normalize_label_line(line: str) -> str:
    s = line.strip()
    s = re.sub(r"^[-*+]\s+", "", s)
    s = re.sub(r"^#{1,6}\s+", "", s)
    s = s.strip()
    for a, b in (("**", "**"), ("__", "__")):
        if s.startswith(a) and s.endswith(b) and len(s) > len(a) + len(b):
            s = s[len(a) : -len(b)].strip()
            break
    m = re.match(r"^(.*?)(\s*:\s*)(.*)$", s)
    if m:
        raw_label = m.group(1)
        label = re.sub(r"\*\*|__", "", raw_label)
        value = m.group(3)
        if raw_label.count("**") % 2 == 1 or raw_label.count("__") % 2 == 1:
            value = re.sub(r"^(\*\*|__)+", "", value)
        s = label + m.group(2) + value
    else:
        s = re.sub(r"\*\*|__", "", s)
    return s.strip()

def clean_field_value(val: str) -> str:
    v = val.strip()
    pairs = (("**", "**"), ("__", "__"), ("*", "*"), ("_", "_"), ("`", "`"), ("«", "»"), ('"', '"'))
    while True:
        stripped = False
        for left, right in pairs:
            if len(v) >= len(left) + len(right) and v.startswith(left) and v.endswith(right):
                v = v[len(left) : -len(right)].strip()
                stripped = True
                break
        if not stripped:
            break
    return v

def statut_en_cours_value(statut: str) -> bool:
    return fold(clean_field_value(statut)) == "en cours"

def following_content(lines: list[str], i: int) -> str | None:
    for j in range(i + 1, len(lines)):
        s = lines[j].strip()
        if not s:
            continue
        if HEADING_RE.match(s):
            return None
        return clean_field_value(s)
    return None

def following_statut_value(lines: list[str], i: int) -> str | None:
    for j in range(i + 1, len(lines)):
        s = lines[j].strip()
        if not s:
            continue
        if HEADING_RE.match(s):
            return None
        s = re.sub(r"^[-*+]\s+", "", s)
        norm = normalize_label_line(s)
        if m := STATUT_RE.match(norm):
            return clean_field_value(m.group(1))
        return clean_field_value(s)
    return None

def parse_fields_from_text(text: str) -> FieldParse:
    out = FieldParse()
    lines = text.splitlines()
    got_liv, got_st, got_pro = False, False, False
    zone = "sections"
    for i, raw in enumerate(lines):
        if m := CASE_RE.match(raw):
            checked = m.group(1).lower() == "x"
            title = m.group(2).strip()
            if zone == "attente":
                out.attente.append((checked, title))
            else:
                out.sections.append((checked, title))
            continue
        norm = normalize_label_line(raw)
        low = fold(norm)
        if not got_liv and (m := LIVRABLE_RE.match(norm)):
            out.livrable = clean_field_value(m.group(1))
            got_liv = True
        elif not got_liv and low == "livrable":
            if v := following_content(lines, i):
                out.livrable = v
                got_liv = True
        elif not got_st and (m := STATUT_RE.match(norm)):
            out.statut = clean_field_value(m.group(1))
            got_st = True
        elif not got_st and low == "statut":
            if v := following_statut_value(lines, i):
                out.statut = v
                got_st = True
        elif not got_pro and (m := PROCHAINE_RE.match(norm)):
            out.prochaine = clean_field_value(m.group(1))
            got_pro = True
        elif not got_pro and low == "prochaine etape":
            if v := following_content(lines, i):
                out.prochaine = v
                got_pro = True
        if raw.strip():
            zone = (
                "attente"
                if re.sub(r"[\s:]+$", "", fold(normalize_label_line(raw))) == "en attente"
                else "sections"
            )
    return out

def paris_mtime(path: Path) -> str:
    return datetime.fromtimestamp(path.stat().st_mtime, tz=PARIS).strftime("%Y-%m-%d %H:%M")

def livrable_nom(rel: str) -> str:
    return Path(rel.replace("\\", "/")).stem

def parse_reprise(path: Path, root: Path) -> Reprise:
    text = path.read_text(encoding="utf-8", errors="replace")
    rel = path.relative_to(root).as_posix()
    legacy = rel == "output/REPRISE.md"
    nom = path.stem if not legacy else "?"
    fields = parse_fields_from_text(text)
    livrable, statut, prochaine, sections, attente = (
        fields.livrable,
        fields.statut,
        fields.prochaine,
        fields.sections,
        fields.attente,
    )
    if legacy and livrable:
        nom = livrable_nom(livrable)
    if legacy and nom == "?":
        for hit in OUTPUT_MD_RE.findall(text):
            livrable = f"output/{hit}.md"
            nom = livrable_nom(livrable)
            break
    return Reprise(
        nom=nom,
        path=path,
        livrable=livrable,
        statut=statut,
        sections=sections,
        attente=attente,
        prochaine=prochaine,
        legacy=legacy,
        mtime=path.stat().st_mtime,
        raw=text,
    )

def collect(root: Path) -> list[Reprise]:
    out = root / "output"
    if not out.is_dir():
        return []
    items: list[Reprise] = []
    rep_dir = out / "reprise"
    if rep_dir.is_dir():
        for p in sorted(rep_dir.glob("*.md")):
            if p.is_file():
                items.append(parse_reprise(p, root))
    legacy_path = out / "REPRISE.md"
    if legacy_path.is_file():
        leg = parse_reprise(legacy_path, root)
        if not (leg.nom != "?" and (out / "reprise" / f"{leg.nom}.md").is_file()):
            items.append(leg)
    by_nom: dict[str, list[Reprise]] = {}
    for r in items:
        by_nom.setdefault(r.nom, []).append(r)
    for group in by_nom.values():
        if len(group) > 1:
            for r in group:
                r.collision = True
    stem_paths: dict[str, list[str]] = {}
    for p in out.rglob("*.md"):
        rel = p.relative_to(root).as_posix()
        if rel.startswith("output/reprise/") or rel == "output/REPRISE.md":
            continue
        if rel.startswith("output/"):
            stem_paths.setdefault(p.stem, []).append(rel)
    for stem, paths in stem_paths.items():
        if len(paths) > 1:
            for r in items:
                if r.nom == stem:
                    r.collision = True
    return items

def fields_en_cours(f) -> bool:
    return (
        statut_en_cours_value(f.statut)
        or any(not c for c, _ in f.sections)
        or any(not c for c, _ in f.attente)
    )

def in_progress(r: Reprise) -> bool:
    if r.legacy:
        return True
    return fields_en_cours(r)

def state_line(r: Reprise) -> str:
    n, k = len(r.sections), sum(1 for c, _ in r.sections if c)
    m = sum(1 for c, _ in r.attente if not c)
    step = (r.prochaine or "?")[:80]
    if r.prochaine and len(r.prochaine) > 80:
        step = r.prochaine[:77] + "..."
    mid = f"{k}/{n} sections"
    if m:
        mid += f", {m} en attente"
    return f"{mid} — Prochaine étape : {step}"

def emit_attente_lines(r: Reprise) -> None:
    open_pts = [title for checked, title in r.attente if not checked]
    m = len(open_pts)
    for j, title in enumerate(open_pts[:5], 1):
        emit(f"   En attente A{j} : {title}")
    if m > 5:
        emit(f"   … {m - 5} autres en attente")

def list_line(i: int, r: Reprise) -> str:
    when = paris_mtime(r.path)
    if r.legacy:
        head = f"ancien format : output/REPRISE.md → output/reprise/{r.nom}.md à créer"
        return f"{i}. {head} — {when} — {state_line(r)}"
    if r.collision:
        return f"{i}. {r.nom} — {when} — ÉCART : nom en double — {state_line(r)}"
    return f"{i}. {r.nom} — {when} — {state_line(r)}"

def cmd_list(root: Path) -> None:
    active = sorted([r for r in collect(root) if in_progress(r)], key=lambda r: -r.mtime)
    emit(f"Reprises en cours : {len(active)}")
    for i, r in enumerate(active[:5], 1):
        emit(list_line(i, r))
        emit_attente_lines(r)
    if len(active) > 5:
        emit(f"… {len(active) - 5} autres : précise le nom.")

def match_query(r: Reprise, q: str) -> bool:
    fq = fold(q)
    return fq in fold(r.nom) or bool(r.livrable and fq in fold(r.livrable))

def count_h2(text: str) -> int:
    return sum(1 for ln in text.splitlines() if ln.startswith("## "))

def palier_path(root: Path, nom: str) -> Path:
    return root / "output" / "reprise" / f"{nom}.palier"

def write_palier(root: Path, r: Reprise) -> None:
    if r.nom in ("", "?"):
        return
    n = 0
    if r.livrable:
        liv = root / r.livrable.replace("\\", "/")
        if liv.is_file():
            try:
                n = count_h2(liv.read_text(encoding="utf-8", errors="replace"))
            except OSError:
                n = 0
    path = palier_path(root, r.nom)
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        write_atomic(path, f"{n}\n".encode("utf-8"))
    except OSError:
        pass

def emit_choix_unique(root: Path, r: Reprise) -> None:
    write_palier(root, r)
    emit(f"CHOIX : unique {r.nom}")

def cmd_select(root: Path, query: str) -> None:
    active = sorted([r for r in collect(root) if in_progress(r)], key=lambda r: -r.mtime)
    if not active:
        emit("Aucune reprise en cours.")
        emit("CHOIX : aucune")
        return
    q = (query or "").strip()
    if not q:
        cmd_list(root)
        if len(active) == 1:
            emit_choix_unique(root, active[0])
        else:
            emit("CHOIX : question")
        return
    exact = [r for r in active if fold(r.nom) == fold(q)]
    if len(exact) == 1:
        cmd_list(root)
        emit_choix_unique(root, exact[0])
        return
    hits = [r for r in active if match_query(r, q)]
    if not hits:
        cmd_list(root)
        emit("CHOIX : aucune")
    elif len(hits) == 1:
        cmd_list(root)
        emit_choix_unique(root, hits[0])
    else:
        cmd_list(root)
        emit("CHOIX : question")

def check_gaps(root: Path, r: Reprise) -> list[str]:
    gaps: list[str] = []
    if r.collision:
        gaps.append("ÉCART : nom en double")
    if "#page:" in r.raw:
        gaps.append("ÉCART : ancre #page: interdite dans la reprise")
    if not r.livrable:
        gaps.append("ÉCART : livrable manquant")
        return gaps
    liv = root / r.livrable.replace("\\", "/")
    if not liv.is_file():
        gaps.append(f"ÉCART : livrable absent ({r.livrable})")
        return gaps
    body = liv.read_text(encoding="utf-8", errors="replace")
    h2 = {norm_title(ln[3:]) for ln in body.splitlines() if ln.startswith("## ")}
    for checked, title in r.sections:
        if not checked:
            gaps.append(f"ÉCART : section non cochée ({title})")
        if norm_title(title) not in h2:
            gaps.append(f"ÉCART : titre absent du livrable ({title})")
    for checked, title in r.attente:
        if not checked:
            gaps.append(f"ÉCART : point en attente non traité ({title})")
    return gaps

def cmd_check(root: Path, nom: str) -> None:
    hits = [r for r in collect(root) if fold(r.nom) == fold(nom)]
    if not hits:
        emit(f"ÉCART : reprise inconnue ({nom})")
        return
    gaps = check_gaps(root, hits[0])
    if gaps:
        for g in gaps:
            emit(g)
    else:
        emit("COHÉRENT")

NOTER_MAX = 300

def is_attente_label(raw: str) -> bool:
    return bool(raw.strip()) and not CASE_RE.match(raw) and re.sub(
        r"[\s:]+$", "", fold(normalize_label_line(raw))
    ) == "en attente"

def is_prochaine_label(raw: str) -> bool:
    norm = normalize_label_line(raw)
    return bool(PROCHAINE_RE.match(norm)) or fold(norm).rstrip(" :") == "prochaine etape"

def known_notes(root: Path) -> list[str]:
    names: set[str] = set()
    out = root / "output"
    if out.is_dir():
        for p in out.glob("*.md"):
            if not p.is_file():
                continue
            low = p.name.casefold()
            if low in ("notes.md", "reprise.md"):
                continue
            names.add(p.stem)
    rep = out / "reprise"
    if rep.is_dir():
        for p in rep.glob("*.md"):
            if p.is_file():
                names.add(p.stem)
    return sorted(names, key=fold)

def resolve_note(root: Path, nom: str) -> str | None:
    s = nom.strip().replace("\\", "/")
    if s.casefold().startswith("output/"):
        s = s[7:]
    if s.casefold().endswith(".md"):
        s = s[:-3]
    if not s or s.startswith("-") or s.startswith(".") or any(
        c in s for c in ('/', '..', ':', '*', '?', '"', '<', '>', '|')
    ):
        return None
    notes = known_notes(root)
    if s in notes:
        return s
    hits = [n for n in notes if fold(n) == fold(s)]
    if len(hits) == 1:
        return hits[0]
    return None

def clean_point(texte: str) -> tuple[str | None, str]:
    t = " ".join(texte.split())
    if m := CASE_RE.match(t):
        t = m.group(2).strip()
    if not t:
        return None, "Point vide : rien noté. Donne le point : /noter <nom> <point>."
    if "#page:" in t or ".md#" in t:
        return (
            None,
            "Point refusé : ni ancre #page: ni citation dans la reprise ; décris le point en clair.",
        )
    if len(t) > NOTER_MAX:
        return None, f"Point refusé : {NOTER_MAX} caractères au plus, un point par ligne."
    return t, ""

def read_text_keep_format(path: Path) -> tuple[str, str, bool, bool]:
    data = path.read_bytes()
    bom = data.startswith(b"\xef\xbb\xbf")
    text = data.decode("utf-8-sig", errors="strict")
    nl = "\r\n" if "\r\n" in text else "\n"
    final_nl = text.endswith(("\n", "\r"))
    return text, nl, bom, final_nl

def write_atomic(path: Path, data: bytes) -> None:
    fd, tmp = tempfile.mkstemp(dir=path.parent, prefix=".noter-", suffix=".tmp")
    try:
        with os.fdopen(fd, "wb") as f:
            f.write(data)
            f.flush()
            os.fsync(f.fileno())
        last_err: OSError | None = None
        for attempt in range(5):
            try:
                os.replace(tmp, path)
                return
            except PermissionError as e:
                last_err = e
                if attempt < 4:
                    time.sleep(0.2)
        if last_err:
            raise last_err
    finally:
        if os.path.exists(tmp):
            try:
                os.unlink(tmp)
            except OSError:
                pass

def insert_attente(lines: list[str], case_line: str) -> list[str]:
    out = list(lines)
    att_i = next((i for i, ln in enumerate(out) if is_attente_label(ln)), None)
    if att_i is not None:
        j = att_i
        for k in range(att_i + 1, len(out)):
            if out[k].strip() == "":
                continue
            if CASE_RE.match(out[k]):
                j = k
            else:
                break
        out.insert(j + 1, case_line)
        return out
    pro_i = next((i for i, ln in enumerate(out) if is_prochaine_label(ln)), None)
    if pro_i is not None:
        block = ["En attente :", case_line, ""]
        if pro_i > 0 and out[pro_i - 1].strip():
            block = [""] + block
        for offset, item in enumerate(block):
            out.insert(pro_i + offset, item)
        return out
    while out and not out[-1].strip():
        out.pop()
    if out and out[-1].strip():
        out.append("")
    out.extend(["En attente :", case_line])
    return out

def set_statut_en_cours(lines: list[str]) -> list[str]:
    out = list(lines)
    for i, raw in enumerate(out):
        if CASE_RE.match(raw):
            continue
        norm = normalize_label_line(raw)
        if m := STATUT_RE.match(norm):
            if not statut_en_cours_value(m.group(1)):
                out[i] = "Statut : en cours"
            break
    return out

def new_reprise_lines(nom: str, livrable_rel: str, today: str, case_line: str) -> list[str]:
    return [
        f"Reprise — {nom}",
        f"Livrable : {livrable_rel}",
        "Statut : en cours",
        f"Créée : {today}",
        "",
        "Sections :",
        "",
        "Renvois NOTES.md :",
        "",
        "Décisions de rédaction :",
        "",
        "Sources à relire :",
        "",
        "En attente :",
        case_line,
        "",
        "Prochaine étape : traiter les points en attente, sur choix de l'utilisateur.",
    ]

def attente_index(text: str, point: str) -> int | None:
    f = parse_fields_from_text(text)
    ouverts = [t for c, t in f.attente if not c]
    want = norm_title(point)
    last = None
    for idx, t in enumerate(ouverts):
        if norm_title(t) == want:
            last = idx
    return None if last is None else last + 1

def cmd_noter(root: Path, nom: str, texte: str) -> int:
    notes = known_notes(root)
    liste = ", ".join(notes[:20]) + (" …" if len(notes) > 20 else "")
    nom = nom.strip()
    if not nom:
        if notes:
            emit(f"Nom de note manquant. Notes : {liste}. Laquelle ?")
        else:
            emit("Nom de note manquant. Aucune note dans output/.")
        return 3
    canon = resolve_note(root, nom)
    if canon is None:
        if notes:
            emit(f"Note inconnue : {nom}. Notes : {liste}. Laquelle ?")
        else:
            emit(f"Note inconnue : {nom}. Aucune note dans output/.")
        return 3
    point, err = clean_point(texte)
    if point is None:
        emit(err)
        return 3
    today = datetime.now(PARIS).strftime("%Y-%m-%d")
    case_line = f"- [ ] {point} ({today})"
    rep = root / "output" / "reprise" / f"{canon}.md"
    rel = f"output/reprise/{canon}.md"
    nl = "\n"
    bom = False
    final_nl = True
    before_open = 0
    if not rep.is_file():
        legacy = root / "output" / "REPRISE.md"
        if legacy.is_file():
            leg_text = legacy.read_text(encoding="utf-8", errors="replace")
            for hit in OUTPUT_MD_RE.findall(leg_text):
                if livrable_nom(f"output/{hit}.md") == canon:
                    emit(
                        f"Ancien format : output/REPRISE.md suit {canon}. "
                        f"Lance /reprendre {canon} pour migrer, puis /noter."
                    )
                    return 3
        liv = root / "output" / f"{canon}.md"
        if not liv.is_file():
            if notes:
                emit(f"Note inconnue : {nom}. Notes : {liste}. Laquelle ?")
            else:
                emit(f"Note inconnue : {nom}. Aucune note dans output/.")
            return 3
        lines = new_reprise_lines(canon, f"output/{canon}.md", today, case_line)
        rep.parent.mkdir(parents=True, exist_ok=True)
    else:
        try:
            text, nl, bom, final_nl = read_text_keep_format(rep)
        except UnicodeDecodeError:
            emit(f"Reprise illisible en UTF-8 : {rel}. Rien noté.")
            return 3
        n_dup = attente_index(text, point)
        if n_dup is not None:
            emit(f"Déjà noté dans {rel} (A{n_dup}).")
            return 0
        before_open = sum(1 for c, _ in parse_fields_from_text(text).attente if not c)
        lines = set_statut_en_cours(insert_attente(text.splitlines(), case_line))
    new_text = nl.join(lines) + (nl if final_nl else "")
    f = parse_fields_from_text(new_text)
    open_att = sum(1 for c, _ in f.attente if not c)
    if open_att != before_open + 1 or not fields_en_cours(f):
        emit(
            f"Structure de reprise non reconnue : {rel}. Rien noté ; "
            f"ajoute le point à la main sous « En attente : »."
        )
        return 3
    data = (b"\xef\xbb\xbf" if bom else b"") + new_text.encode("utf-8")
    try:
        write_atomic(rep, data)
    except OSError:
        emit(f"Écriture impossible : {rel} (fichier ouvert ou verrouillé ?). Rien noté.")
        return 6
    n_out = attente_index(new_text, point)
    emit(f"Noté dans {rel} (A{n_out}).")
    return 0

def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser()
    p.add_argument("--root", default=".")
    g = p.add_mutually_exclusive_group(required=True)
    g.add_argument("--list", action="store_true")
    g.add_argument("--select", metavar="TEXTE", nargs="?", const="")
    g.add_argument("--check", metavar="NOM")
    g.add_argument("--noter", metavar="NOM")
    p.add_argument("--texte", default="")
    args = p.parse_args(argv)
    root = Path(args.root).resolve()
    if not root.is_dir() or not (root / "output").is_dir():
        emit("Racine d'affaire invalide : dossier output/ attendu.")
        return 2
    if args.noter is not None:
        return cmd_noter(root, args.noter, args.texte)
    if args.list:
        cmd_list(root)
    elif args.check is not None:
        cmd_check(root, args.check)
    else:
        cmd_select(root, "" if args.select is None else args.select)
    return 0

if __name__ == "__main__":
    raise SystemExit(main())
