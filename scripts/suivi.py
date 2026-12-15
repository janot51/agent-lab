#!/usr/bin/env python3
"""Suivi transverse d'un projet : notes en vrac, actions, decisions, sujets.

Un dossier de suivi par projet (par defaut 0.Suivi), retrouve tout seul
depuis n'importe quel sous-dossier du projet. Hors carte, hors affaire :
Eliza ne le lit pas, n'y ecrit pas. Hermes y trie les notes (AGENTS.md et
.hermes/skills/ du dossier). Bibliotheque standard seulement.

Usage : docs/suivi.md.
"""
from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
from dataclasses import dataclass, field
from pathlib import Path

HOME = Path(__file__).resolve().parent.parent
MODELE = HOME / "templates" / "suivi"
MARQUEUR = "suivi.json"
NOM_DEFAUT = "0.Suivi"
NOTES = "1_notes"
ACTIONS = "2_actions.md"
SUJETS = "3_sujets.md"
MATIN = "4_matin.md"
PAR_SUJET = "5_par-sujet.md"
TRAITE = ".tri.json"
JOURS_NOTES = 14

JOURS = ["lundi", "mardi", "mercredi", "jeudi", "vendredi", "samedi", "dimanche"]
JOURS_COURTS = ["lun.", "mar.", "mer.", "jeu.", "ven.", "sam.", "dim."]
MOIS = ["janvier", "février", "mars", "avril", "mai", "juin", "juillet",
        "août", "septembre", "octobre", "novembre", "décembre"]


# Pose dans chaque dossier de suivi : `.\suivi action ...` depuis ce dossier.
# ASCII et CRLF obligatoires : cmd.exe lit mal un .cmd en LF.
LANCEUR_CMD = """@echo off
rem Lance agent-lab scripts\\suivi.py depuis ce dossier de suivi.
setlocal
set "LAB=%AGENT_LAB_HOME%"
if "%LAB%"=="" set "LAB=%USERPROFILE%\\agent-lab"
set "PY=%LAB%\\.venv\\Scripts\\python.exe"
if not exist "%PY%" set "PY=python"
if not exist "%LAB%\\scripts\\suivi.py" goto absent
"%PY%" "%LAB%\\scripts\\suivi.py" %*
exit /b %errorlevel%
:absent
echo agent-lab introuvable : %LAB% (definir AGENT_LAB_HOME) 1>&2
exit /b 3
"""

# Meme chose pour bash (terminal d'Hermes, Git Bash) : `./suivi.sh action ...`.
# `.\suivi` y echoue (exit 127) : bash ne sait pas lancer un .cmd. ASCII et LF.
LANCEUR_SH = """#!/bin/sh
# Lance agent-lab scripts/suivi.py depuis bash. PowerShell ou cmd : .\\suivi
LAB="${AGENT_LAB_HOME:-$USERPROFILE/agent-lab}"
# Forme C:/... : comprise par bash ET par python.exe. Pas de /c/... : certains
# bash (celui d'Hermes) ne le convertissent pas et Windows lit D:\\c\\... .
LAB=$(printf '%s' "$LAB" | tr '\\\\' '/' | sed 's#^/\\([A-Za-z]\\)/#\\1:/#')
PY="$LAB/.venv/Scripts/python.exe"
[ -f "$PY" ] || PY=python
if [ ! -f "$LAB/scripts/suivi.py" ]; then
  echo "agent-lab introuvable : $LAB (definir AGENT_LAB_HOME)" >&2
  exit 3
fi
exec "$PY" "$LAB/scripts/suivi.py" "$@"
"""


def ecrire_lanceurs(dossier: Path) -> None:
    with open(dossier / "suivi.cmd", "w", encoding="ascii", newline="\r\n") as f:
        f.write(LANCEUR_CMD)
    with open(dossier / "suivi.sh", "w", encoding="ascii", newline="\n") as f:
        f.write(LANCEUR_SH)


class Erreur(Exception):
    """Erreur a montrer telle quelle, sans trace."""


# --------------------------------------------------------------------------
# Dates

def aujourdhui() -> dt.date:
    forcee = os.environ.get("SUIVI_DATE")
    if forcee:
        return dt.date.fromisoformat(forcee)
    return dt.date.today()


def date_longue(d: dt.date) -> str:
    return f"{JOURS[d.weekday()]} {d.day} {MOIS[d.month - 1]} {d.year}"


def date_courte(d: dt.date) -> str:
    return f"{JOURS_COURTS[d.weekday()]} {d.day:02d}/{d.month:02d}"


def lire_date(texte: str) -> dt.date:
    """2026-12-20, 20/12, 20/12/2026, demain, +3 (dans 3 jours), lundi..."""
    t = texte.strip().lower()
    auj = aujourdhui()
    if t in ("aujourd'hui", "aujourdhui"):
        return auj
    if t == "demain":
        return auj + dt.timedelta(days=1)
    if re.fullmatch(r"\+\d+", t):
        return auj + dt.timedelta(days=int(t[1:]))
    if t in JOURS:
        ecart = (JOURS.index(t) - auj.weekday()) % 7 or 7
        return auj + dt.timedelta(days=ecart)
    if re.fullmatch(r"\d{4}-\d{2}-\d{2}", t):
        return dt.date.fromisoformat(t)
    m = re.fullmatch(r"(\d{1,2})/(\d{1,2})(?:/(\d{2,4}))?", t)
    if m:
        jour, mois = int(m.group(1)), int(m.group(2))
        annee = int(m.group(3)) if m.group(3) else auj.year
        if annee < 100:
            annee += 2000
        d = dt.date(annee, mois, jour)
        if not m.group(3) and d < auj - dt.timedelta(days=60):
            d = dt.date(annee + 1, mois, jour)
        return d
    raise Erreur(f"Date non comprise : « {texte} ». Exemples : 2026-12-20, 20/12, demain, +3, lundi.")


def iso(d: dt.date | None) -> str:
    return d.isoformat() if d else ""


# --------------------------------------------------------------------------
# Fichiers

def lire(p: Path) -> str:
    return p.read_text(encoding="utf-8") if p.exists() else ""


def ecrire(p: Path, texte: str) -> None:
    p.parent.mkdir(parents=True, exist_ok=True)
    with open(p, "w", encoding="utf-8", newline="\n") as f:
        f.write(texte)


def nettoyer(texte: str) -> str:
    """Une seule ligne, sans le separateur |."""
    t = " ".join(texte.split())
    return t.replace("|", "/")


# --------------------------------------------------------------------------
# Retrouver le dossier de suivi et la racine du projet

def trouver_suivi(depart: str | None) -> Path:
    env = os.environ.get("SUIVI_DOSSIER")
    if env and (Path(env) / MARQUEUR).is_file():
        return Path(env).resolve()
    p = Path(depart).resolve() if depart else Path.cwd().resolve()
    if p.is_file():
        p = p.parent
    modele = MODELE.resolve()
    for anc in [p, *p.parents]:
        if anc == modele:
            continue
        if (anc / MARQUEUR).is_file():
            return anc
        trouves = []
        try:
            for enfant in anc.iterdir():
                try:
                    if enfant.is_dir() and not enfant.name.startswith(".") \
                            and enfant.resolve() != modele \
                            and (enfant / MARQUEUR).is_file():
                        trouves.append(enfant)
                except OSError:
                    continue
        except OSError:
            continue
        if len(trouves) == 1:
            return trouves[0]
        if len(trouves) > 1:
            noms = ", ".join(t.name for t in trouves)
            raise Erreur(f"Plusieurs dossiers de suivi dans {anc} : {noms}. Précise --depuis.")
    raise Erreur(
        f"Aucun dossier de suivi trouvé en remontant depuis {p}.\n"
        "Crée-le une fois avec : suivi.py init <racine du projet>"
    )


def trouver_projet(depart: str | None) -> Path:
    p = Path(depart).resolve() if depart else Path.cwd().resolve()
    if p.is_file():
        p = p.parent
    for anc in [p, *p.parents]:
        if (anc / "projet.json").is_file():
            return anc
    # Pas de projet.json : la racine est le parent du dossier de suivi.
    try:
        return trouver_suivi(str(p)).parent
    except Erreur:
        raise Erreur(f"Aucun projet trouvé au-dessus de {p} (ni projet.json, ni dossier de suivi).")


# --------------------------------------------------------------------------
# Actions et decisions

RE_ACTION = re.compile(r"^- \[(?P<etat>[ xX])\] (?P<id>A-\d+)(?: #(?P<sujet>\S+))? (?P<reste>.*)$")
RE_DECISION = re.compile(r"^- (?P<id>D-\d+)(?: #(?P<sujet>\S+))? (?P<reste>.*)$")
RE_CHAMPS = [
    ("pour", re.compile(r"(?i)^pour\s+(\d{4}-\d{2}-\d{2})$")),
    ("note_le", re.compile(r"(?i)^not[ée] le\s+(\d{4}-\d{2}-\d{2})$")),
    ("fait_le", re.compile(r"(?i)^fait le\s+(\d{4}-\d{2}-\d{2})$")),
    ("decide_le", re.compile(r"(?i)^d[ée]cid[ée] le\s+(\d{4}-\d{2}-\d{2})$")),
    ("ref", re.compile(r"(?i)^r[ée]f\.?\s+(.+)$")),
]


@dataclass
class Ligne:
    genre: str            # "A" action, "D" decision
    id: str
    sujet: str | None
    texte: str
    fait: bool = False
    pour: dt.date | None = None
    note_le: dt.date | None = None
    fait_le: dt.date | None = None
    decide_le: dt.date | None = None
    ref: str | None = None
    autres: list[str] = field(default_factory=list)


def _champs(ligne: Ligne, morceaux: list[str]) -> None:
    for m in morceaux:
        m = m.strip()
        if not m:
            continue
        for nom, rx in RE_CHAMPS:
            r = rx.match(m)
            if r:
                val = r.group(1).strip()
                if nom == "ref":
                    ligne.ref = val
                else:
                    try:
                        setattr(ligne, nom, dt.date.fromisoformat(val))
                    except ValueError:
                        ligne.autres.append(m)
                break
        else:
            ligne.autres.append(m)


def analyser_ligne(brut: str) -> Ligne | None:
    s = brut.rstrip()
    m = RE_ACTION.match(s)
    if m:
        morceaux = m.group("reste").split(" | ")
        l = Ligne("A", m.group("id"), (m.group("sujet") or "").lower() or None,
                  morceaux[0].strip(), fait=m.group("etat").lower() == "x")
        _champs(l, morceaux[1:])
        return l
    m = RE_DECISION.match(s)
    if m:
        morceaux = m.group("reste").split(" | ")
        l = Ligne("D", m.group("id"), (m.group("sujet") or "").lower() or None, morceaux[0].strip())
        _champs(l, morceaux[1:])
        return l
    return None


def lire_actions(dossier: Path) -> tuple[list[Ligne], list[Ligne]]:
    actions, decisions = [], []
    for brut in lire(dossier / ACTIONS).split("\n"):
        l = analyser_ligne(brut)
        if l is None:
            continue
        (actions if l.genre == "A" else decisions).append(l)
    return actions, decisions


def prochain_id(dossier: Path, genre: str) -> str:
    actions, decisions = lire_actions(dossier)
    nums = [int(l.id.split("-")[1]) for l in (actions if genre == "A" else decisions)]
    return f"{genre}-{(max(nums) + 1) if nums else 1:03d}"


def inserer_dans_section(texte: str, est_titre, ligne: str, titre_si_absent: str) -> str:
    """Ajoute `ligne` a la fin de la section dont le titre verifie est_titre."""
    lignes = texte.split("\n")
    debut = next((k for k, l in enumerate(lignes) if est_titre(l)), None)
    if debut is None:
        base = texte.rstrip("\n")
        return f"{base}\n\n{titre_si_absent}\n\n{ligne}\n"
    fin = next((k for k in range(debut + 1, len(lignes)) if lignes[k].startswith("## ")), len(lignes))
    k = fin
    while k > debut + 1 and lignes[k - 1].strip() == "":
        k -= 1
    if k == debut + 1:
        lignes.insert(k, "")
        k += 1
    lignes.insert(k, ligne)
    if k + 1 < len(lignes) and lignes[k + 1].startswith("## "):
        lignes.insert(k + 1, "")
    sortie = "\n".join(lignes)
    return sortie if sortie.endswith("\n") else sortie + "\n"


# --------------------------------------------------------------------------
# Sujets

RE_SUJET = re.compile(r"^## (?P<code>\S+)(?:\s+[—–-]\s+(?P<titre>.*))?\s*$")
RE_CODE = re.compile(r"^[a-z0-9][a-z0-9_-]*$")


@dataclass
class Sujet:
    code: str
    titre: str
    affaire: str | None = None      # chemin relatif a la racine du projet, separateur /
    aussi: str | None = None
    historique: list[tuple[str, str]] = field(default_factory=list)
    auto: bool = False              # True : vient d'une affaire detectee
    numero: str | None = None       # "130" pour "130. SRR DRE"
    dossier: str | None = None      # nom du dossier d'affaire


def lire_fichier_sujets(dossier: Path) -> list[Sujet]:
    """Sections de 3_sujets.md seulement (historique, sujets sans affaire)."""
    sujets: list[Sujet] = []
    courant: Sujet | None = None
    for brut in lire(dossier / SUJETS).split("\n"):
        m = RE_SUJET.match(brut)
        if m:
            courant = Sujet(m.group("code").lower(), (m.group("titre") or "").strip())
            sujets.append(courant)
            continue
        if courant is None:
            continue
        r = re.match(r"^- affaire\s*:\s*(.+)$", brut)
        if r:
            courant.affaire = r.group(1).strip()
            continue
        r = re.match(r"^- aussi appel[ée]\s*:\s*(.+)$", brut)
        if r:
            courant.aussi = r.group(1).strip()
            continue
        r = re.match(r"^\s+- (\d{4}-\d{2}-\d{2})\s*:\s*(.+)$", brut)
        if r:
            courant.historique.append((r.group(1), r.group(2).strip()))
    return sujets


# --- Affaires detectees : meme definition que scripts/tableau.py (list_cases),
# copiee ici pour rester en bibliotheque standard (tableau.py tire zoneinfo).
DOSSIERS_AFFAIRE = ("sources", "extracts", "output", "analysis")
IGNORE_SCAN = {"_bak", "_old", "old", "temp", "export", ".obsidian", "__macosx",
               ".git", "node_modules", ".kilo", "cursor", ".agent-lab"}


def est_affaire(p: Path) -> bool:
    return all((p / n).is_dir() for n in DOSSIERS_AFFAIRE)


def _ignorer(nom: str) -> bool:
    f = nom.casefold()
    return f.startswith(".") or f in IGNORE_SCAN


def racines_a_parcourir(racine: Path) -> list[Path]:
    """Roles de projet.json hors reference (les affaires n'y sont jamais),
    sinon la racine entiere."""
    pj = racine / "projet.json"
    if pj.is_file():
        try:
            roles = json.loads(lire(pj)).get("roles") or {}
        except (json.JSONDecodeError, AttributeError):
            roles = {}
        res = []
        for nom, val in roles.items() if isinstance(roles, dict) else []:
            if nom == "reference":
                continue
            for rel in [val] if isinstance(val, str) else (val if isinstance(val, list) else []):
                p = (racine / str(rel)).resolve()
                if p.is_dir() and p.is_relative_to(racine.resolve()) and p not in res:
                    res.append(p)
        if res:
            return res
    return [racine.resolve()]


def lister_affaires(racine: Path, exclure: Path | None = None) -> list[Path]:
    trouvees: list[Path] = []
    exclu = exclure.resolve() if exclure else None
    for depart in racines_a_parcourir(racine):
        for courant, sous, _ in os.walk(depart, onerror=lambda e: None):
            c = Path(courant)
            if exclu and c == exclu:
                sous[:] = []
                continue
            sous[:] = sorted(s for s in sous if not _ignorer(s))
            if est_affaire(c):
                if c not in trouvees:
                    trouvees.append(c)
                sous[:] = []
    return trouvees


def sans_accents(texte: str) -> str:
    import unicodedata
    return "".join(ch for ch in unicodedata.normalize("NFKD", texte) if not unicodedata.combining(ch))


def code_depuis_nom(nom: str) -> tuple[str, str, str | None]:
    """'130. SRR DRE' -> ('srr-dre', 'SRR DRE', '130')."""
    m = re.match(r"^\s*(\d+)\s*[.\-_)]?\s*(.*)$", nom)
    numero, reste = (m.group(1), m.group(2)) if m and m.group(2) else (None, nom)
    titre = reste.strip() or nom.strip()
    code = re.sub(r"[^a-z0-9]+", "-", sans_accents(titre).lower()).strip("-")
    if not code:
        code = f"affaire-{numero}" if numero else "affaire"
    return code, titre, numero


def sujets_affaires(dossier: Path) -> list[Sujet]:
    racine = dossier.parent
    res: list[Sujet] = []
    pris: set[str] = set()
    for p in lister_affaires(racine, exclure=dossier):
        code, titre, numero = code_depuis_nom(p.name)
        if code in pris:
            parent = re.sub(r"[^a-z0-9]+", "-", sans_accents(p.parent.name).lower()).strip("-")
            code = f"{code}-{parent}" if parent else code
        base, k = code, 2
        while code in pris:
            code, k = f"{base}-{k}", k + 1
        pris.add(code)
        try:
            rel = p.relative_to(racine.resolve()).as_posix()
        except ValueError:
            rel = p.name
        res.append(Sujet(code, titre, affaire=rel, auto=True, numero=numero, dossier=p.name))
    return res


def lire_sujets(dossier: Path) -> list[Sujet]:
    """Tous les sujets : affaires detectees, puis sujets ecrits dans 3_sujets.md.
    Une section de 3_sujets.md au code d'une affaire complete cette affaire."""
    auto = sujets_affaires(dossier)
    par_code = {s.code: s for s in auto}
    par_affaire = {s.affaire: s for s in auto}
    res = list(auto)
    for s in lire_fichier_sujets(dossier):
        cible = par_code.get(s.code) or (par_affaire.get(s.affaire) if s.affaire else None)
        if cible:
            cible.historique.extend(s.historique)
            cible.aussi = s.aussi or cible.aussi
            if s.titre:
                cible.titre = s.titre
        else:
            res.append(s)
    return res


def _cles(s: Sujet) -> set[str]:
    cles = {s.code, s.titre, s.dossier or "", s.numero or ""}
    if s.aussi:
        cles.update(x.strip() for x in s.aussi.split(","))
    return {sans_accents(c).casefold().strip() for c in cles if c and c.strip()}


def resoudre_sujet(dossier: Path, texte: str | None, sujets: list[Sujet] | None = None) -> str | None:
    """Code du sujet designe par un code, un nom, un nom de dossier ou un numero.
    None si rien ne correspond."""
    if not texte:
        return None
    t = sans_accents(texte.strip().lstrip("#")).casefold().strip()
    if not t:
        return None
    sujets = sujets if sujets is not None else lire_sujets(dossier)
    for s in sujets:
        if t in _cles(s):
            return s.code
    candidats = {re.sub(r"[^a-z0-9]+", "-", t).strip("-"), code_depuis_nom(texte.strip().lstrip("#"))[0]}
    candidats.discard("")
    for s in sujets:
        if s.code in candidats:
            return s.code
    return None


def verifier_code(code: str) -> str:
    c = code.strip().lstrip("#").lower()
    if not RE_CODE.match(c):
        raise Erreur(f"Code de sujet invalide : « {code} ». Minuscules, chiffres, - ou _, sans espace (ex. i2c, trade-off-crispy).")
    return c


def code_sujet(dossier: Path, texte: str | None) -> str | None:
    """Pour --sujet : accepte code, nom ou numero d'affaire. Inconnu : code tel
    quel (avec avertissement) s'il est valide, sinon erreur."""
    if not texte:
        return None
    trouve = resoudre_sujet(dossier, texte)
    if trouve:
        return trouve
    code = verifier_code(re.sub(r"\s+", "-", texte.strip().lstrip("#").lower()))
    print(f"Attention : aucun sujet ni affaire ne correspond à « {texte} ». "
          f"Liste : suivi sujets. Sujet sans affaire : suivi sujet {code} \"nom complet\"",
          file=sys.stderr)
    return code


# --------------------------------------------------------------------------
# Notes et tri

def fichier_notes(dossier: Path, d: dt.date | None = None) -> Path:
    d = d or aujourdhui()
    return dossier / NOTES / f"{d.isoformat()}.md"


def creer_notes_du_jour(dossier: Path) -> Path:
    p = fichier_notes(dossier)
    if not p.exists():
        ecrire(p, f"# Notes du {date_longue(aujourdhui())}\n\n"
                  "<!-- Note en vrac. Un titre « ## sujet » (ex. ## i2c) avant un bloc aide le tri, "
                  "mais rien n'est obligatoire. -->\n\n")
    return p


def blocs(texte: str) -> list[tuple[str | None, str, str]]:
    """Decoupe une page de notes en blocs (titre, contenu, empreinte)."""
    texte = re.sub(r"<!--.*?-->", "", texte, flags=re.S)
    res: list[tuple[str | None, str, str]] = []
    titre: str | None = None
    courant: list[str] = []

    def pousser() -> None:
        contenu = "\n".join(l.rstrip() for l in courant if l.strip())
        if contenu:
            emp = hashlib.sha1(f"{titre or ''}\n{contenu}".encode("utf-8")).hexdigest()[:10]
            res.append((titre, contenu, emp))

    for l in texte.split("\n"):
        if l.startswith("# "):
            continue
        if l.startswith("## "):
            pousser()
            titre = l[3:].strip()
            courant = []
        else:
            courant.append(l)
    pousser()
    return res


def lire_traite(dossier: Path) -> dict[str, str]:
    t = lire(dossier / TRAITE)
    return json.loads(t) if t.strip() else {}


def blocs_non_traites(dossier: Path, jours: int = JOURS_NOTES) -> list[tuple[dt.date, str | None, str, str]]:
    deja = lire_traite(dossier)
    auj = aujourdhui()
    res = []
    rep = dossier / NOTES
    if not rep.is_dir():
        return res
    for p in sorted(rep.glob("*.md")):
        try:
            d = dt.date.fromisoformat(p.stem)
        except ValueError:
            continue
        if d > auj or (auj - d).days > jours:
            continue
        for titre, contenu, emp in blocs(lire(p)):
            if emp not in deja:
                res.append((d, titre, contenu, emp))
    return res


# --------------------------------------------------------------------------
# Git : chaque ecriture est enregistree, donc annulable

GITS_STANDARD = [r"C:\Program Files\Git\cmd\git.exe", r"C:\Program Files (x86)\Git\cmd\git.exe"]


def git_exe() -> str | None:
    """Le git a utiliser. Celui du PATH, sauf s'il est dans WindowsApps : Hermes
    y place le sien, et le lancer echoue (PermissionError WinError 5)."""
    trouve = shutil.which("git")
    if trouve and "windowsapps" not in trouve.lower():
        return trouve
    for c in GITS_STANDARD:
        if Path(c).is_file():
            return c
    return trouve


def git_ok(dossier: Path) -> bool:
    return (dossier / ".git").exists() and git_exe() is not None


def git(dossier: Path, *args: str) -> subprocess.CompletedProcess:
    return subprocess.run([git_exe() or "git", "-C", str(dossier), *args], capture_output=True,
                          text=True, encoding="utf-8", errors="replace")


def enregistrer(dossier: Path, message: str) -> None:
    if not git_ok(dossier):
        return
    git(dossier, "add", "-A")
    git(dossier, "commit", "-q", "-m", f"suivi: {message}")


# --------------------------------------------------------------------------
# Vues (fichiers refaits par le script, jamais a la main)

def _ligne_vue(a: Ligne, auj: dt.date, avec_sujet: bool = True) -> str:
    s = f"- **{a.id}** "
    if avec_sujet and a.sujet:
        s += f"`#{a.sujet}` "
    s += a.texte
    if a.pour:
        s += f" — pour le {date_courte(a.pour)}"
        if a.pour < auj:
            s += f" (**{(auj - a.pour).days} j de retard**)"
    if a.ref:
        s += f" — réf. {a.ref}"
    return s


def refaire_vues(dossier: Path) -> None:
    auj = aujourdhui()
    actions, decisions = lire_actions(dossier)
    sujets = lire_sujets(dossier)
    ouvertes = [a for a in actions if not a.fait]
    loin = dt.date.max

    retard = sorted([a for a in ouvertes if a.pour and a.pour < auj], key=lambda a: a.pour)
    du_jour = [a for a in ouvertes if a.pour == auj]
    semaine = sorted([a for a in ouvertes if a.pour and auj < a.pour <= auj + dt.timedelta(days=7)],
                     key=lambda a: a.pour)
    plus_tard = [a for a in ouvertes if a.pour and a.pour > auj + dt.timedelta(days=7)]
    sans_date = [a for a in ouvertes if not a.pour]
    a_trier = blocs_non_traites(dossier)
    recentes = [d for d in decisions if d.decide_le and d.decide_le >= auj - dt.timedelta(days=7)]

    m = [f"# À regarder ce matin — {date_longue(auj)}", "",
         "_Fichier refait automatiquement à chaque écriture : ne pas écrire dedans._", ""]

    def section(titre: str, liste: list[Ligne], vide: str) -> None:
        m.append(f"## {titre} ({len(liste)})")
        m.append("")
        m.extend(_ligne_vue(a, auj) for a in liste) if liste else m.append(vide)
        m.append("")

    section("En retard", retard, "Rien en retard.")
    section("Pour aujourd'hui", du_jour, "Rien pour aujourd'hui.")
    section("Dans les 7 jours", semaine, "Rien dans les 7 jours.")
    section("Sans date", sans_date, "Toutes les actions ont une date.")
    if plus_tard:
        m += [f"_Et {len(plus_tard)} action(s) plus tard._", ""]
    m.append(f"## Notes pas encore triées ({len(a_trier)})")
    m.append("")
    if a_trier:
        for d, titre, contenu, emp in a_trier:
            premiere = contenu.split("\n")[0][:90]
            m.append(f"- {date_courte(d)} · {titre or 'sans titre'} · {premiere}")
    else:
        m.append("Tout est trié.")
    m.append("")
    m.append(f"## Décisions des 7 derniers jours ({len(recentes)})")
    m.append("")
    m.extend(f"- **{d.id}** " + (f"`#{d.sujet}` " if d.sujet else "") + d.texte for d in recentes) \
        if recentes else m.append("Aucune.")
    m.append("")
    _ecrire_si_change(dossier / MATIN, "\n".join(m))

    # Par sujet : d'abord les sujets ou il se passe quelque chose, puis la liste
    # courte des autres (toutes les affaires sont des sujets).
    codes = [s.code for s in sujets]
    for a in actions + decisions:
        if a.sujet and a.sujet not in codes:
            codes.append(a.sujet)
    par_code = {s.code: s for s in sujets}

    def lien(s: Sujet) -> str:
        return f"[{s.affaire}](<../{s.affaire}>)" if s.affaire else "sans dossier"

    p = [f"# Actions par sujet — {date_longue(auj)}", "",
         "_Fichier refait automatiquement à chaque écriture : ne pas écrire dedans._",
         "_Chaque affaire est un sujet. Codes : `suivi sujets`._", ""]
    calmes: list[str] = []
    for code in codes + [None]:
        acts = sorted([a for a in ouvertes if a.sujet == code], key=lambda a: a.pour or loin)
        decs = sorted([d for d in decisions if d.sujet == code],
                      key=lambda d: d.decide_le or dt.date.min, reverse=True)
        s = par_code.get(code) if code else None
        histo = s.historique if s else []
        if not acts and not decs and not histo:
            if s:
                calmes.append(f"- `{s.code}` {s.titre} — {lien(s)}")
            continue
        if code is None:
            p.append("## Sans sujet")
        elif s:
            p.append(f"## {code} — {s.titre}")
        else:
            p.append(f"## {code} _(aucune affaire ni sujet à ce nom)_")
        p.append("")
        if s:
            p.append(f"Dossier : {lien(s)}")
            p.append("")
        if acts:
            p.append(f"**Actions ouvertes ({len(acts)})**")
            p.append("")
            p.extend(_ligne_vue(a, auj, avec_sujet=False) for a in acts)
            p.append("")
        if decs:
            p.append(f"**Décisions ({len(decs)})**")
            p.append("")
            p.extend(f"- **{d.id}** {d.texte}" + (f" — {date_courte(d.decide_le)}" if d.decide_le else "")
                     for d in decs[:10])
            p.append("")
        if histo:
            p.append("**Derniers points**")
            p.append("")
            p.extend(f"- {d} : {t}" for d, t in histo[-3:])
            p.append("")
    if calmes:
        p.append(f"## Rien en cours ({len(calmes)})")
        p.append("")
        p.extend(calmes)
        p.append("")
    _ecrire_si_change(dossier / PAR_SUJET, "\n".join(p))
    maj_liste_sujets(dossier, sujets)


DEBUT_LISTE = "<!-- début de la liste automatique : refaite par le script, ne pas modifier -->"
FIN_LISTE = "<!-- fin de la liste automatique -->"


def bloc_liste_sujets(sujets: list[Sujet]) -> str:
    """Liste des sujets pour 3_sujets.md. Sans compteurs : le bloc ne change que
    si une affaire apparait ou disparait, pour ne pas gener `annuler`."""
    lignes = [DEBUT_LISTE, "", f"**{len(sujets)} sujet(s)** — chaque affaire normalisée par Eliza "
              "en est un, plus les sujets déclarés sans affaire.", ""]
    if sujets:
        lignes += ["| Code | Sujet | Dossier |", "|---|---|---|"]
        for s in sujets:
            dossier = f"[{s.affaire}](<../{s.affaire}>)" if s.affaire else "sans affaire"
            lignes.append(f"| `{s.code}` | {s.titre.replace('|', '/')} | {dossier} |")
    else:
        lignes.append("Aucune affaire normalisée trouvée dans le projet.")
    lignes += ["", FIN_LISTE]
    return "\n".join(lignes)


def maj_liste_sujets(dossier: Path, sujets: list[Sujet]) -> None:
    p = dossier / SUJETS
    texte = lire(p)
    bloc = bloc_liste_sujets(sujets)
    if DEBUT_LISTE in texte and FIN_LISTE in texte:
        avant, reste = texte.split(DEBUT_LISTE, 1)
        apres = reste.split(FIN_LISTE, 1)[1]
        nouveau = avant + bloc + apres
    else:
        # Ancien fichier sans reperes : la liste va juste sous le titre.
        lignes = texte.split("\n")
        k = next((i for i, l in enumerate(lignes) if l.startswith("# ")), -1)
        nouveau = "\n".join(lignes[:k + 1] + ["", bloc] + lignes[k + 1:])
        if not nouveau.endswith("\n"):
            nouveau += "\n"
    _ecrire_si_change(p, nouveau)


def _ecrire_si_change(p: Path, texte: str) -> None:
    if lire(p) != texte:
        ecrire(p, texte)


def apres_ecriture(dossier: Path, message: str) -> None:
    refaire_vues(dossier)
    enregistrer(dossier, message)


# --------------------------------------------------------------------------
# Ouvrir dans VS Code

def ouvrir_dans_code(p: Path) -> None:
    code = shutil.which("code")
    if not code:
        print(p)
        raise Erreur("La commande « code » (VS Code) est introuvable. Ouvre le fichier à la main.")
    subprocess.run([code, "-r", str(p)])


# --------------------------------------------------------------------------
# Commandes

def cmd_init(a) -> None:
    racine = Path(a.racine).resolve()
    if not racine.is_dir():
        raise Erreur(f"Le dossier {racine} n'existe pas.")
    dossier = racine / a.nom
    if dossier.exists() and any(dossier.iterdir()):
        raise Erreur(f"{dossier} existe déjà et n'est pas vide. Rien n'a été modifié.")
    try:
        deja = trouver_suivi(str(racine))
        if deja.parent == racine:
            raise Erreur(f"Ce projet a déjà un dossier de suivi : {deja}.")
    except Erreur as e:
        if "déjà" in str(e):
            raise
    shutil.copytree(MODELE, dossier, dirs_exist_ok=True)
    ecrire_lanceurs(dossier)
    reglages = json.loads(lire(dossier / MARQUEUR))
    reglages["projet"] = racine.name
    reglages["cree_le"] = aujourdhui().isoformat()
    ecrire(dossier / MARQUEUR, json.dumps(reglages, ensure_ascii=False, indent=2) + "\n")
    creer_notes_du_jour(dossier)
    refaire_vues(dossier)

    if git_exe():
        git(dossier, "init", "-q")
        if not git(dossier, "config", "user.name").stdout.strip():
            git(dossier, "config", "user.name", "suivi-projet")
            git(dossier, "config", "user.email", "suivi-projet@localhost")
        enregistrer(dossier, "création")
        historique = "oui (git)"
    else:
        historique = "non : git introuvable, les annulations ne marcheront pas"

    print(f"Dossier de suivi créé : {dossier}")
    print(f"Historique des écritures : {historique}")
    pj = racine / "projet.json"
    if not pj.is_file():
        print("Note : pas de projet.json à la racine. Le suivi marche quand même ;"
              " le retour au projet utilisera ce dossier comme racine.")
    else:
        try:
            roles = json.loads(lire(pj)).get("roles") or {}
            chemins = [c for v in roles.values() for c in ([v] if isinstance(v, str) else v)]
            if any(str(c).strip() in (".", "./", "") for c in chemins):
                print(f"Attention : projet.json déclare la racine entière comme rôle. Pour qu'Eliza "
                      f"ignore le suivi, ajoute \"{a.nom}\" à sa liste \"ignore\".")
        except (json.JSONDecodeError, AttributeError):
            pass
    affaires = sujets_affaires(dossier)
    print(f"Sujets : {len(affaires)} affaire(s) détectée(s) automatiquement. Liste : .\\suivi sujets")
    print("Un sujet sans affaire se déclare avec : .\\suivi sujet code \"nom complet\"")


def cmd_note(a) -> None:
    dossier = trouver_suivi(a.depuis)
    p = creer_notes_du_jour(dossier)
    if a.texte:
        texte = nettoyer(" ".join(a.texte))
        heure = dt.datetime.now().strftime("%H:%M")
        contenu = lire(p).rstrip("\n")
        if a.sujet:
            code = code_sujet(dossier, a.sujet)
            titres = [l for l in contenu.split("\n") if l.startswith("## ")]
            if not titres or titres[-1].strip() != f"## {code}":
                contenu += f"\n\n## {code}"
        contenu += f"\n- {heure} {texte}\n"
        ecrire(p, contenu)
        apres_ecriture(dossier, f"note {aujourdhui().isoformat()}")
        print(f"Noté dans {p.name}.")
    else:
        print(p)
    if a.ouvrir:
        ouvrir_dans_code(p)


def cmd_action(a) -> None:
    dossier = trouver_suivi(a.depuis)
    texte = nettoyer(" ".join(a.texte))
    if a.qui:
        texte = f"{nettoyer(a.qui)} : {texte}"
    sujet = code_sujet(dossier, a.sujet)
    ident = prochain_id(dossier, "A")
    ligne = f"- [ ] {ident} " + (f"#{sujet} " if sujet else "") + texte
    if a.pour:
        ligne += f" | pour {lire_date(a.pour).isoformat()}"
    ligne += f" | noté le {aujourdhui().isoformat()}"
    if a.ref:
        ligne += f" | réf {nettoyer(a.ref)}"
    p = dossier / ACTIONS
    ecrire(p, inserer_dans_section(lire(p), lambda l: l.strip() == "## Actions", ligne, "## Actions"))
    apres_ecriture(dossier, f"action {ident}")
    print(f"Ajouté : {ligne[2:]}")


def cmd_decision(a) -> None:
    dossier = trouver_suivi(a.depuis)
    texte = nettoyer(" ".join(a.texte))
    sujet = code_sujet(dossier, a.sujet)
    ident = prochain_id(dossier, "D")
    ligne = f"- {ident} " + (f"#{sujet} " if sujet else "") + texte + f" | décidé le {aujourdhui().isoformat()}"
    if a.ref:
        ligne += f" | réf {nettoyer(a.ref)}"
    p = dossier / ACTIONS
    ecrire(p, inserer_dans_section(lire(p), lambda l: l.strip() == "## Décisions", ligne, "## Décisions"))
    apres_ecriture(dossier, f"décision {ident}")
    print(f"Ajouté : {ligne[2:]}")


def cmd_fait(a) -> None:
    dossier = trouver_suivi(a.depuis)
    p = dossier / ACTIONS
    lignes = lire(p).split("\n")
    faits = []
    for brut_id in a.ids:
        m = re.fullmatch(r"(?i)(?:a-?)?(\d+)", brut_id.strip())
        if not m:
            raise Erreur(f"« {brut_id} » n'est pas un numéro d'action (ex. A-012, ou 12).")
        ident = f"A-{int(m.group(1)):03d}"
        for k, brut in enumerate(lignes):
            l = analyser_ligne(brut)
            if l and l.genre == "A" and l.id == ident:
                if l.fait:
                    raise Erreur(f"{ident} est déjà marquée faite.")
                lignes[k] = brut.rstrip().replace("- [ ]", "- [x]", 1) + f" | fait le {aujourdhui().isoformat()}"
                faits.append(ident)
                break
        else:
            raise Erreur(f"Action {ident} introuvable dans {ACTIONS}.")
    ecrire(p, "\n".join(lignes))
    apres_ecriture(dossier, "fait " + " ".join(faits))
    print("Marqué fait : " + ", ".join(faits))


def cmd_sujet(a) -> None:
    dossier = trouver_suivi(a.depuis)
    code = verifier_code(a.code)
    for s in lire_sujets(dossier):
        if s.code == code:
            ou = f"c'est l'affaire {s.affaire}" if s.auto else f"il est dans {SUJETS}"
            raise Erreur(f"Le sujet {code} existe déjà ({ou}).")
    titre = nettoyer(" ".join(a.titre))
    bloc = [f"## {code} — {titre}", ""]
    if a.affaire:
        racine = dossier.parent
        chemin = a.affaire.replace("\\", "/").strip("/")
        if Path(chemin).is_absolute() or re.match(r"^[A-Za-z]:", chemin):
            try:
                chemin = Path(a.affaire).resolve().relative_to(racine).as_posix()
            except ValueError:
                raise Erreur(f"Le dossier {a.affaire} n'est pas dans le projet {racine}.")
        if not (racine / chemin).is_dir():
            print(f"Attention : le dossier {racine / chemin} n'existe pas (le lien sera cassé).", file=sys.stderr)
        bloc.append(f"- affaire : {chemin}")
    if a.aussi:
        bloc.append(f"- aussi appelé : {nettoyer(a.aussi)}")
    bloc += ["- historique :", f"  - {aujourdhui().isoformat()} : sujet créé"]
    p = dossier / SUJETS
    contenu = lire(p).rstrip("\n") + "\n\n" + "\n".join(bloc) + "\n"
    ecrire(p, contenu)
    apres_ecriture(dossier, f"sujet {code}")
    print(f"Sujet créé : {code} — {titre}")


def cmd_point(a) -> None:
    dossier = trouver_suivi(a.depuis)
    sujets = lire_sujets(dossier)
    code = resoudre_sujet(dossier, a.code, sujets)
    if code is None:
        raise Erreur(f"Aucun sujet ni affaire ne correspond à « {a.code} ». Liste : suivi sujets")
    sujet = next(s for s in sujets if s.code == code)
    ligne = f"  - {aujourdhui().isoformat()} : {nettoyer(' '.join(a.texte))}"

    def est_titre(l: str) -> bool:
        m = RE_SUJET.match(l)
        return bool(m) and m.group("code").lower() == code

    p = dossier / SUJETS
    texte = lire(p)
    if any(est_titre(l) for l in texte.split("\n")):
        ecrire(p, inserer_dans_section(texte, est_titre, ligne, f"## {code}"))
    else:
        # Affaire detectee sans section : la section nait au premier point.
        bloc = [f"## {code} — {sujet.titre}", ""]
        if sujet.affaire:
            bloc.append(f"- affaire : {sujet.affaire}")
        bloc += ["- historique :", ligne]
        ecrire(p, texte.rstrip("\n") + "\n\n" + "\n".join(bloc) + "\n")
    apres_ecriture(dossier, f"point {code}")
    print(f"Point ajouté à {code}.")


def cmd_liste(a) -> None:
    dossier = trouver_suivi(a.depuis)
    auj = aujourdhui()
    actions, decisions = lire_actions(dossier)
    code = (resoudre_sujet(dossier, a.sujet) or verifier_code(a.sujet)) if a.sujet else None
    choix =[x for x in actions if (a.toutes or not x.fait) and (code is None or x.sujet == code)]
    choix.sort(key=lambda x: (x.fait, x.pour or dt.date.max))
    if not choix:
        print("Aucune action ouverte." if not a.toutes else "Aucune action.")
    for x in choix:
        etat = "fait " if x.fait else ""
        quand = f" — pour le {date_courte(x.pour)}" if x.pour else ""
        retard = f" ({(auj - x.pour).days} j de retard)" if x.pour and x.pour < auj and not x.fait else ""
        suj = f"#{x.sujet} " if x.sujet else ""
        print(f"{x.id} {etat}{suj}{x.texte}{quand}{retard}")
    if a.decisions:
        print()
        for d in decisions:
            if code is None or d.sujet == code:
                print(f"{d.id} " + (f"#{d.sujet} " if d.sujet else "") + d.texte
                      + (f" — {d.decide_le.isoformat()}" if d.decide_le else ""))


def cmd_vues(a) -> None:
    dossier = trouver_suivi(a.depuis)
    refaire_vues(dossier)
    print(f"Vues refaites : {MATIN}, {PAR_SUJET}")


def cmd_lanceurs(a) -> None:
    dossier = trouver_suivi(a.depuis)
    ecrire_lanceurs(dossier)
    enregistrer(dossier, "lanceurs suivi.cmd et suivi.sh")
    print(f"Lanceurs réécrits dans {dossier} : suivi.cmd (PowerShell, cmd), suivi.sh (bash)")


def cmd_a_traiter(a) -> None:
    dossier = trouver_suivi(a.depuis)
    res = blocs_non_traites(dossier, a.jours)
    if not res:
        print("Aucune note à trier.")
        return
    sujets = lire_sujets(dossier)
    print(f"{len(res)} bloc(s) de notes à trier :")
    for d, titre, contenu, emp in res:
        nom = titre or "sans titre"
        if titre:
            code = resoudre_sujet(dossier, titre, sujets)
            nom += f" → sujet {code}" if code else " → sujet inconnu"
        if a.complet:
            print(f"\n--- [{emp}] {d.isoformat()} · {nom}")
            print(contenu)
        else:
            print(f"[{emp}] {date_courte(d)} · {nom} · {contenu.split(chr(10))[0][:80]}")


def cmd_sujets(a) -> None:
    dossier = trouver_suivi(a.depuis)
    sujets = lire_sujets(dossier)
    actions, _ = lire_actions(dossier)
    ouvertes: dict[str, int] = {}
    for x in actions:
        if not x.fait and x.sujet:
            ouvertes[x.sujet] = ouvertes.get(x.sujet, 0) + 1
    if not sujets:
        print("Aucun sujet : aucune affaire détectée et rien dans 3_sujets.md.")
        return
    large = max(len(s.code) for s in sujets)
    for s in sujets:
        ou = s.affaire or "(sans affaire)"
        n = ouvertes.get(s.code, 0)
        extra = f"  — {n} action(s) ouverte(s)" if n else ""
        print(f"{s.code.ljust(large)}  {ou}{extra}")


def cmd_traite(a) -> None:
    dossier = trouver_suivi(a.depuis)
    res = blocs_non_traites(dossier, JOURS_NOTES)
    if a.jour:
        d = lire_date(a.jour)
        cibles = [r for r in res if r[0] == d]
    elif a.tout:
        cibles = res
    else:
        if not a.empreintes:
            raise Erreur("Dis quels blocs : leurs empreintes (voir a-traiter), --jour DATE ou --tout.")
        connues = {r[3]: r for r in res}
        inconnues = [e for e in a.empreintes if e not in connues]
        if inconnues:
            raise Erreur("Empreinte(s) inconnue(s) ou déjà triée(s) : " + ", ".join(inconnues))
        cibles = [connues[e] for e in a.empreintes]
    if not cibles:
        print("Rien à marquer.")
        return
    deja = lire_traite(dossier)
    for r in cibles:
        deja[r[3]] = aujourdhui().isoformat()
    ecrire(dossier / TRAITE, json.dumps(deja, indent=1, sort_keys=True) + "\n")
    apres_ecriture(dossier, f"tri de {len(cibles)} bloc(s)")
    print(f"{len(cibles)} bloc(s) marqué(s) comme triés.")


def cmd_rappel(a) -> None:
    dossier = trouver_suivi(a.depuis)
    auj = aujourdhui()
    actions, _ = lire_actions(dossier)
    ouvertes = [x for x in actions if not x.fait]
    retard = sum(1 for x in ouvertes if x.pour and x.pour < auj)
    du_jour = sum(1 for x in ouvertes if x.pour == auj)
    a_trier = blocs_non_traites(dossier)
    refaire_vues(dossier)
    morceaux = []
    if a_trier:
        morceaux.append(f"{len(a_trier)} bloc(s) de notes à trier")
    if retard:
        morceaux.append(f"{retard} action(s) en retard")
    if du_jour:
        morceaux.append(f"{du_jour} action(s) pour aujourd'hui")
    projet = json.loads(lire(dossier / MARQUEUR) or "{}").get("projet", dossier.parent.name)
    if not morceaux:
        msg = f"Suivi {projet} : rien en attente."
    else:
        msg = f"Suivi {projet} : " + ", ".join(morceaux) + "."
        if a_trier:
            msg += "\nPour trier : dis à Hermès « trie les notes », ou recopie les actions à la main."
    print(msg)
    if a.fenetre and morceaux and sys.platform == "win32":
        import ctypes
        ctypes.windll.user32.MessageBoxW(0, msg, "Suivi projet", 0x40 | 0x40000)


def cmd_annuler(a) -> None:
    dossier = trouver_suivi(a.depuis)
    if not git_ok(dossier):
        raise Erreur("Pas d'historique git dans ce dossier : impossible d'annuler.")
    journal = git(dossier, "log", "--format=%H%x1f%s%x1f%b%x1e").stdout
    commits = [c.strip("\n").split("\x1f") for c in journal.split("\x1e") if c.strip()]
    annules = set()
    for c in commits:
        if len(c) >= 3:
            annules.update(re.findall(r"This reverts commit ([0-9a-f]{40})", c[2]))
    cible = None
    for c in commits:
        sha, sujet = c[0], c[1]
        if sujet.startswith("Revert "):
            continue
        if sha in annules:
            continue
        if sujet.startswith("suivi: ") and sujet != "suivi: création":
            cible = (sha, sujet)
            break
    if cible is None:
        raise Erreur("Rien à annuler.")
    r = git(dossier, "revert", "--no-edit", cible[0])
    if r.returncode != 0:
        git(dossier, "revert", "--abort")
        raise Erreur(f"Impossible d'annuler « {cible[1][7:]} » : une écriture plus récente touche "
                     "les mêmes lignes. Annule d'abord la plus récente, ou corrige à la main.")
    refaire_vues(dossier)
    print(f"Annulé : {cible[1][7:]}")


def cmd_ouvrir(a) -> None:
    dossier = trouver_suivi(a.depuis)
    cibles = {"notes": None, "matin": MATIN, "actions": ACTIONS, "sujets": SUJETS, "par-sujet": PAR_SUJET}
    if a.quoi == "notes":
        p = creer_notes_du_jour(dossier)
    else:
        refaire_vues(dossier)
        p = dossier / cibles[a.quoi]
    ouvrir_dans_code(p)


def cmd_projet(a) -> None:
    racine = trouver_projet(a.depuis)
    print(racine)
    if a.ouvrir:
        ouvrir_dans_code(racine)


# --------------------------------------------------------------------------

def construire() -> argparse.ArgumentParser:
    commun = argparse.ArgumentParser(add_help=False)
    commun.add_argument("--depuis", help="Un dossier ou fichier du projet (par défaut : le dossier courant).")

    p = argparse.ArgumentParser(prog="suivi.py", description="Suivi transverse d'un projet. Voir FICHE.md.")
    sp = p.add_subparsers(dest="commande", required=True, metavar="commande")

    x = sp.add_parser("init", help="Crée le dossier de suivi dans un projet (une fois).")
    x.add_argument("racine")
    x.add_argument("--nom", default=NOM_DEFAUT)
    x.set_defaults(f=cmd_init)

    x = sp.add_parser("note", parents=[commun], help="Ajoute une note en vrac (sans texte : crée la page du jour).")
    x.add_argument("texte", nargs="*")
    x.add_argument("--sujet")
    x.add_argument("--ouvrir", action="store_true", help="Ouvre la page du jour dans VS Code.")
    x.set_defaults(f=cmd_note)

    x = sp.add_parser("action", parents=[commun], help="Ajoute une action à suivre.")
    x.add_argument("texte", nargs="+")
    x.add_argument("--qui")
    x.add_argument("--sujet")
    x.add_argument("--pour", help="Échéance : 2026-12-20, 20/12, demain, +3, lundi...")
    x.add_argument("--ref", help="Référence officielle (RID, action projet, mail...).")
    x.set_defaults(f=cmd_action)

    x = sp.add_parser("decision", parents=[commun], help="Note une décision prise.")
    x.add_argument("texte", nargs="+")
    x.add_argument("--sujet")
    x.add_argument("--ref")
    x.set_defaults(f=cmd_decision)

    x = sp.add_parser("fait", parents=[commun], help="Marque une ou plusieurs actions comme faites.")
    x.add_argument("ids", nargs="+")
    x.set_defaults(f=cmd_fait)

    x = sp.add_parser("sujets", parents=[commun],
                      help="Liste les sujets : toutes les affaires (automatique) et les sujets sans affaire.")
    x.set_defaults(f=cmd_sujets)

    x = sp.add_parser("sujet", parents=[commun], help="Déclare un sujet sans affaire.")
    x.add_argument("code")
    x.add_argument("titre", nargs="+")
    x.add_argument("--affaire", help="Dossier du sujet, relatif à la racine du projet.")
    x.add_argument("--aussi", help="Autres noms du sujet, séparés par des virgules.")
    x.set_defaults(f=cmd_sujet)

    x = sp.add_parser("point", parents=[commun], help="Ajoute un point daté à l'historique d'un sujet.")
    x.add_argument("code")
    x.add_argument("texte", nargs="+")
    x.set_defaults(f=cmd_point)

    x = sp.add_parser("liste", parents=[commun], help="Liste les actions ouvertes.")
    x.add_argument("--sujet")
    x.add_argument("--toutes", action="store_true")
    x.add_argument("--decisions", action="store_true")
    x.set_defaults(f=cmd_liste)

    x = sp.add_parser("vues", parents=[commun], help="Refait 4_matin.md et 5_par-sujet.md.")
    x.set_defaults(f=cmd_vues)

    x = sp.add_parser("a-trier", parents=[commun], help="Montre les blocs de notes pas encore triés.")
    x.add_argument("--jours", type=int, default=JOURS_NOTES)
    x.add_argument("--complet", action="store_true", help="Montre le texte entier de chaque bloc.")
    x.set_defaults(f=cmd_a_traiter)

    x = sp.add_parser("trie", parents=[commun], help="Marque des blocs de notes comme triés.")
    x.add_argument("empreintes", nargs="*")
    x.add_argument("--jour")
    x.add_argument("--tout", action="store_true")
    x.set_defaults(f=cmd_traite)

    x = sp.add_parser("rappel", parents=[commun], help="Dit ce qui attend (notes à trier, retards).")
    x.add_argument("--fenetre", action="store_true", help="Affiche une fenêtre Windows s'il y a quelque chose.")
    x.set_defaults(f=cmd_rappel)

    x = sp.add_parser("annuler", parents=[commun], help="Annule la dernière écriture du suivi.")
    x.set_defaults(f=cmd_annuler)

    x = sp.add_parser("ouvrir", parents=[commun], help="Ouvre un fichier du suivi dans VS Code.")
    x.add_argument("quoi", choices=["notes", "matin", "actions", "sujets", "par-sujet"])
    x.set_defaults(f=cmd_ouvrir)

    x = sp.add_parser("lanceurs", parents=[commun],
                      help="Réécrit suivi.cmd et suivi.sh (après une mise à jour d'agent-lab).")
    x.set_defaults(f=cmd_lanceurs)

    x = sp.add_parser("projet", parents=[commun], help="Donne la racine du projet (et l'ouvre).")
    x.add_argument("--ouvrir", action="store_true", help="Ouvre la racine dans la fenêtre VS Code courante.")
    x.set_defaults(f=cmd_projet)
    return p


def main(argv: list[str] | None = None) -> int:
    for flux in (sys.stdout, sys.stderr):
        try:
            flux.reconfigure(encoding="utf-8", errors="replace")
        except (AttributeError, ValueError):
            pass
    args = construire().parse_args(argv)
    try:
        args.f(args)
    except Erreur as e:
        print(f"Erreur : {e}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
