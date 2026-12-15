#!/usr/bin/env python3
"""Lance Hermes en discussion dans le dossier de suivi du projet.

Pendant d'agentlab_chat.py : Eliza travaille dans une affaire, Hermes dans
le dossier de suivi (0.Suivi). Le point de depart est un fichier ou un
dossier quelconque du projet. Sans dossier de suivi, propose de le creer.
"""
from __future__ import annotations

import json
import shutil
import subprocess
import sys
from pathlib import Path

HOME = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(HOME / "scripts"))
import suivi  # noqa: E402


def racine_projet(start: Path) -> Path | None:
    p = start.resolve()
    if p.is_file():
        p = p.parent
    for anc in [p, *p.parents]:
        if (anc / "projet.json").is_file():
            return anc
    return None


def trouver_ou_creer(start: Path, demander=input) -> Path | None:
    try:
        return suivi.trouver_suivi(str(start))
    except suivi.Erreur:
        pass
    racine = racine_projet(start)
    if racine is None:
        print(
            "Aucun dossier de suivi ni projet.json au-dessus de "
            f"{start}.\nCrée le suivi une fois avec :\n"
            f'  python "{HOME / "scripts" / "suivi.py"}" init <racine du projet>',
            file=sys.stderr,
        )
        return None
    reponse = demander(
        f"Pas encore de suivi dans {racine}. Créer {racine / suivi.NOM_DEFAUT} ? [o/N] "
    )
    if reponse.strip().lower() not in ("o", "oui", "y", "yes"):
        print("Rien n'a été créé.", file=sys.stderr)
        return None
    if suivi.main(["init", str(racine)]) != 0:
        return None
    return racine / suivi.NOM_DEFAUT


def confiance_hermes(hermes: str, dossier: Path) -> None:
    """Une fois par projet : Hermes charge alors .hermes/skills/ du dossier."""
    marqueur = dossier / suivi.MARQUEUR
    reglages = json.loads(suivi.lire(marqueur) or "{}")
    if reglages.get("hermes_confiance"):
        return
    print(f"Première fois : Hermès doit faire confiance à {dossier} pour charger sa compétence de tri.")
    r = subprocess.run([hermes, "skills", "trust", str(dossier)])
    if r.returncode == 0:
        reglages["hermes_confiance"] = suivi.aujourdhui().isoformat()
        suivi.ecrire(marqueur, json.dumps(reglages, ensure_ascii=False, indent=2) + "\n")
        suivi.enregistrer(dossier, "confiance Hermès")
    else:
        print("La confiance n'a pas pu être donnée : la compétence de tri ne sera pas chargée.",
              file=sys.stderr)


def commande_hermes(hermes: str, dossier: Path) -> list[str]:
    reglages = json.loads(suivi.lire(dossier / suivi.MARQUEUR) or "{}")
    nom = f"suivi {reglages.get('projet') or dossier.parent.name}"
    return [hermes, "chat", "--in", str(dossier), "--continue", nom, "--create-if-missing"]


def main(argv: list[str] | None = None) -> int:
    for flux in (sys.stdout, sys.stderr):
        try:
            flux.reconfigure(encoding="utf-8", errors="replace")
        except (AttributeError, ValueError):
            pass
    args = list(argv if argv is not None else sys.argv[1:])
    start = Path(args[0]) if args else Path.cwd()
    dossier = trouver_ou_creer(start)
    if dossier is None:
        return 3
    hermes = shutil.which("hermes")
    if not hermes:
        print("La commande « hermes » est introuvable (Hermès Agent installé ?).", file=sys.stderr)
        return 5
    confiance_hermes(hermes, dossier)
    print(f"Hermès — suivi de {dossier.parent.name} ({dossier})")
    return subprocess.call(commande_hermes(hermes, dossier), cwd=str(dossier))


if __name__ == "__main__":
    raise SystemExit(main())
