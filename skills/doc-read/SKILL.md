---
name: doc-read
description: >-
  Read and extract content from binary documents: PDF, DOCX, DOC, XLSX, XLSM,
  XLSB, XLS, ODS, PPTX, CSV, TSV. Use whenever the user says "lis ce PDF",
  "extrais le tableau page 12", "que dit cette datasheet", "ouvre ce Word",
  "récupère les valeurs de ce classeur", "dépouille ces documents", "cherche
  dans ces fichiers", or refers to any .pdf .docx .xlsx .xls .pptx .csv file.
  Also use when a read_file call on a document returned binary noise or was
  denied. NEVER write your own parser with pymupdf, fitz, pdfplumber,
  python-docx, openpyxl, python-pptx, markitdown or pandas.read_excel.
---

# doc-read

Tu lis des documents. Tu n'écris jamais le code qui les ouvre.

## Échelle d'outils, strictement dans cet ordre

1. **MCP `doc_extract`** — toujours en premier. Aucun chemin absolu à connaître.
2. **Repli CLI, uniquement si le serveur MCP est hors service** :
   `python "$AGENT_LAB_HOME/scripts/extract.py" --in sources --out extracts --root .`
   `$AGENT_LAB_HOME` est une variable d'environnement. Ne code jamais un chemin en dur.
3. Il n'y a pas d'étape 3. Applique le contrat d'échec.

## Lire le résultat, pas le binaire

`doc_extract` écrit `extracts/<même chemin que la source>.md`. Tu lis ces
fichiers Markdown par tranches, avec des offsets, et tu cites toujours le
chemin de la source plus le numéro de page. Tu ne recopies pas un extrait
entier dans le chat : tu en extrais ce qui répond à la question.

## La méthode d'extraction est un niveau de confiance

Chaque page porte son ancre : `<!-- page:12 method:native -->`.

- `native`, `layout`, `calamine`, `python-docx`, `python-pptx`, `csv`, `text` :
  la valeur vient des coordonnées du document. Le mode de défaillance est
  l'absence de texte ou du charabia — donc une valeur présente est une valeur
  imprimée. Tu peux t'appuyer dessus.
- `layout` en plus : les tableaux ont été reconstruits par un modèle de mise en
  page. Sur une page à plusieurs colonnes, l'ordre des paragraphes peut être
  perturbé ; si un enchaînement te paraît illogique, relance ce seul fichier
  avec `doc_extract(file="...", layout="off")` et compare.
- `ocr` : confusion de glyphes possible. Vérifie les chiffres qui comptent.
- `vlm` : transcription par un modèle de vision. Le mode de défaillance est un
  **NOMBRE PLAUSIBLE ET FAUX**. Aucune valeur `method:vlm` n'entre dans un
  livrable sans seconde lecture.
- `vlm_disputed:` dans l'ancre liste les nombres qui ont divergé entre deux
  rendus. Ces valeurs sont **non fiables** : cite-les « à confirmer », jamais
  comme mesurées.
- `none` : la page n'a pas été transcrite. Dis-le. Ne devine pas.

## Escalade quand la qualité ne suffit pas

- Tableau sans filets mal reconstruit → `doc_extract(file="...", layout="on")`
  sur ce seul fichier.
- Colonnes entrelacées ou sections désordonnées → `layout="off"` sur ce fichier.
- Page marquée `NEEDS_OCR` → `doc_extract(file="...", vlm="auto", vlm_verify=True)`,
  et seulement si l'utilisateur accepte que la page soit envoyée au gateway.
- N'escalade jamais une affaire entière en `vlm` par défaut : c'est le palier le
  plus lent et le moins fiable. C'est un remède ciblé, pas une politique.

## Règles dures

1. Tu n'ouvres jamais un binaire de `sources/` avec `read_file`. Si tu es tenté,
   c'est que tu as oublié `doc_extract`.
2. Tu n'écris ni n'exécutes de code d'extraction, y compris `python -c`.
3. Tu n'écris rien hors de `extracts/`.
4. Tu ne conclus pas à cette étape : tu restitues et tu cites.

## Contrat d'échec

`doc_extract` indisponible et repli CLI en échec → tu t'arrêtes et tu réponds :

`OUTIL MANQUANT: <format> — <message d'erreur> — correctif: <commande exacte>`

Puis tu attends. Tu ne contournes pas.
