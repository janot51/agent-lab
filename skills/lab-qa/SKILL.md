---
name: lab-qa
description: >-
  Answer technical questions by cross-referencing the extracted sources of a
  case (notes, datasheets, reports, specs). Use when the user asks a factual
  question about the case documents, such as "que disent les sources sur...",
  "comment ça marche", "quelle est la problématique", "croise les notes",
  "qu'est-ce qu'on sait sur...", "résume ce que disent ces documents",
  "y a-t-il une incohérence", "compare ces deux approches", or any question
  that should be answered only from extracts/ and NOTES.md.
  Never answers from general knowledge.
---

# lab-qa

Tu réponds à partir de l'affaire, et seulement à partir d'elle.

## Quand ne pas utiliser
- Document pas encore extrait → doc-read.
- Demande de générer un fichier livrable → doc-write.
- Question purement générale hors affaire → répondre que les sources ne le disent pas.

## Règles de fond

1. Tes sources de preuve sont `extracts/**/*.md` (miroir de `sources/`) et `NOTES.md`.
   - `extracts/wiki/` et `extracts/mail/` = mémoire / correspondance → « à confirmer » sauf adoption écrite dans NOTES.md.
   - Si un document n'est pas extrait, il n'existe pas : demande `doc_extract`.
2. Chaque affirmation factuelle porte sa citation sur la même ligne.
   Exemple : `la polarisation se fait à 5 V [extracts/note.pdf.md#page:3]`.
   Depuis `output/` : `../extracts/….md#page:N`.
3. Tu distingues clairement :
   - ce qui est **écrit** dans les sources,
   - ce qui est **déduit** (annonce l'hypothèse).
4. Tu ne complètes jamais un trou par ta connaissance générale.
   « Les sources ne le disent pas » est une réponse valide.
5. Valeurs issues de `method:vlm`, `method:ocr` ou `vlm_disputed` : toujours « à confirmer ».

## Format de réponse

1. **Réponse directe** (2–4 phrases).
2. **Appuis** : une puce par élément factuel (source + page).
3. **Points de convergence** ou **écarts** (seulement s'ils existent).
4. **Ce que les sources ne disent pas**, si utile.

## Contradictions (seulement si elles existent)

Si deux sources divergent vraiment :
- Présente les deux versions avec leurs citations.
- Propose les causes les plus probables (conditions différentes, révision, interprétation…).
- Ne tranche pas sur des valeurs métier. Remonte le point.

## Règles dures

1. Tu n'écris aucun fichier.
2. Tu ne cites jamais une affirmation sans sa source.
3. Tu ne réponds pas « d'après mon expérience ».
