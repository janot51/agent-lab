---
name: harness-demande
description: >-
  Déposer une demande d'amélioration du harnais dans demandes/. Use when a
  tool is missing, a permission blocks the right gesture, a skill procedure
  is wrong for what just happened, or the user says "retour d'expérience",
  "/retour", "note pour le harnais", "demande d'amélioration". Write only
  demandes/*.md. Never edit agents, skills, scripts, or kilo.base.jsonc.
---

# harness-demande

Tu rédiges une demande. Tu ne changes pas le harnais.

## Quand

Deux cas seulement.

1. Un outil manque, une permission bloque le bon geste, ou la procédure d'un skill est fausse pour ce qui vient d'arriver.
2. L'utilisateur demande un retour d'expérience, ou lance `/retour`.

Pas à chaque tour. Pas pour réécrire l'affaire, une note ou un livrable.

## Procédure

1. Lis seulement le fichier de consigne visé : une fiche `agents/*.md`, un `skills/**/SKILL.md`, un fichier de `templates/`, ou le gabarit d'une commande dans `config/kilo.base.jsonc`. Pas `.env`, pas `.venv`, pas le dépôt en entier.
2. Crée le dossier `demandes/` s'il manque. Il est à la racine du dépôt agent-lab, pas dans l'affaire.
3. Écris un seul fichier `demandes/AAAA-MM-JJ-<mot-court>.md`. N'en écrase pas un autre.

```markdown
---
status: ouverte
date: "2026-10-26"
declencheur: outil-manquant
affaire: nom-court
cible:
  - skills/doc-read/SKILL.md
---

## Constat

Ce qui s'est passé, avec le chemin du fichier lu.

## Modification proposée

Le paragraphe à changer, cité depuis le fichier actuel.
```

`declencheur` vaut `outil-manquant` ou `retour`. `cible` ne contient que des chemins du dépôt. Le corps reste dans le fichier : tu ne le recopies pas dans un autre canal.

4. Annonce le nom du fichier en une ligne, puis arrête-toi. Plus aucun outil dans ce tour.

## Interdit

Éditer `agents/`, `skills/`, `scripts/`, `templates/`, `config/`. Lancer `detect_kilo.py`. Traiter la demande toi-même.
