---
name: doc-read
description: >-
  Read and extract content from binary documents: PDF, DOCX, DOC, XLSX, XLSM,
  XLSB, XLS, ODS, PPTX, CSV, TSV. Use whenever the user says "lis ce PDF",
  "extrais le tableau page 12", "que dit cette datasheet", "ouvre ce Word",
  "récupère les valeurs de ce classeur", "dépouille ces documents", "cherche
  dans ces fichiers", "commentaires du PDF", "annotations", "notes Acrobat",
  or refers to any .pdf .docx .xlsx .xls .pptx .csv file.
  Also use when a read_file call on a document returned binary noise or was
  denied. Also use when the user says "rends la page 4", "schéma page 12",
  "vision sur cette page", "convertis les pages 3 et 4", "analyse la figure 2",
  or needs a full PDF page as PNG because the extract Markdown cannot show a
  figure. A figure number is NOT a PDF page number. NEVER write
  your own parser with pymupdf, fitz, pdfplumber, python-docx, openpyxl,
  python-pptx, markitdown or pandas.read_excel.
---

# doc-read

Tu lis des documents. Tu n'écris jamais le code qui les ouvre.

## Échelle d'outils, strictement dans cet ordre

1. **Lire l'extrait s'il existe.** `extracts/<même chemin que la source>.md`
   (et son `.meta.json`) déjà là : tu ouvres ce Markdown, par tranches.
   Tu n'appelles pas `doc_extract`. Exception : l'inventaire dit PERIME
   (le sha256 de la source ne matche plus). Relire est faux.
   `doc_extract(file=…, force=true)` sur ce seul fichier.
   Un second passage (`layout`, `vlm`)
   exige `force=true` sur **ce seul** fichier, parce que le contenu est faux.
   Jamais `force` sur une erreur « fichier absent ».
2. **MCP `doc_extract`** — seulement pour une source **sans** ce miroir.
   Aucun chemin absolu à connaître. `file="sources/nom.ext"` (relatif à la
   racine) ou `file="nom.ext"` (cherché dans `sources/`). Défauts :
   `layout=auto`, `vlm=off`, sans `force`. Ne remplis pas ces arguments
   pour « être complet ». Un fichier `LOURD` ne part pas dans le lot.
   `allow_heavy=true` seulement après un oui de l'utilisateur, sur ce seul
   fichier. Pas de second essai automatique.
2bis. **Annotations de PDF** — seulement si l'utilisateur demande les
   commentaires, les notes, les surlignages ou la revue. Pas pour lire le
   rapport. `doc_extract_annot(file="sources/nom.pdf")`. Écrit
   `extracts/<même chemin>.annot.md`. Tu lis ce sidecar. Tu ne le mélanges
   pas à l'extrait des pages, et tu ne réécris pas cet extrait. Une
   annotation se cite `[extracts/….annot.md]`, depuis `output/`
   `[../extracts/….annot.md]`. Sans `#page:`, sans `#annot:`. C'est une
   revue : rien n'est tranché. Jamais une mesure.
   Repli CLI :
   `python "$AGENT_LAB_HOME/scripts/extract.py" --annots --file sources/nom.pdf --in sources --out extracts --root .`
3. **Repli CLI, uniquement si le serveur MCP est hors service** :
   `python "$AGENT_LAB_HOME/scripts/extract.py" --in sources --out extracts --root .`
   `$AGENT_LAB_HOME` est une variable d'environnement. Ne code jamais un chemin en dur.
4. **Page entière pour vision** — seulement si le Markdown d'extrait ne suffit
   pas (schéma, figure). Deux arguments, à ne pas confondre :
   - **page PDF** citée (« page 4 », « p.12 ») →
     `doc_render_pages(file="sources/nom.pdf", pages="4")`. `pages` est un
     index de feuille, jamais un numéro de figure.
   - **figure / tableau / schéma / diagramme / graphique** sans numéro de page (« figure 2 »,
     « fig. 2 », « tableau 3 », « schéma 1 », « diagramme 4 », « graphique 5 ») →
     `doc_render_pages(file="sources/nom.pdf", figure="2")` ou
     `figure="tableau 3"`. Interdit : `pages="2"`. Le tool localise la légende
     dans l'extrait ou le PDF, puis rasterise **cette** feuille.
   Si ni page ni figure n'est nommée : STOP et demande. Jamais `all`, jamais
   `*`, jamais un PDF entier, jamais tout `sources/`. Le PNG va dans
   `extracts/nom.pdf.pN.png`. S'il est déjà là et que le PDF n'est pas plus
   récent, tu t'en sers : tu ne rappelles pas `doc_render_pages`, tu ne passes
   ni `dpi` ni `force`. `force=true` seulement si l'utilisateur demande de
   remplacer le fichier. `chef` insère `extracts/…` dans `NOTES.md`
   et `../extracts/…` dans `output/*.md` / `analysis/*.md`.
   Tu ne réécris **pas** `extracts/*.pdf.md`. Repli CLI :
   `python "$AGENT_LAB_HOME/scripts/render_pages.py" --file sources/nom.pdf --figure 2 --root .`
5. Il n'y a pas d'étape 5. Applique le contrat d'échec.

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
  avec `doc_extract(file="...", layout="off", force=true)` et compare.
- `ocr` : confusion de glyphes possible. Vérifie les chiffres qui comptent.
- `vlm` : transcription par un modèle de vision. Le mode de défaillance est un
  **NOMBRE PLAUSIBLE ET FAUX**. Aucune valeur `method:vlm` n'entre dans un
  livrable sans seconde lecture.
- `vlm_disputed:` dans l'ancre liste les nombres qui ont divergé entre deux
  rendus. Ces valeurs sont **non fiables** : cite-les « à confirmer », jamais
  comme mesurées.
- `none` : la page n'a pas été transcrite. Dis-le. Ne devine pas.
- Un sidecar `….annot.md` est une revue. L'en-tête dit que rien n'est
  tranché. Tu cites le fichier, avec l'auteur et la date de la ligne, jamais
  comme une valeur du rapport.

## Escalade quand la qualité ne suffit pas

- Tableau sans filets mal reconstruit → `doc_extract(file="...", layout="on", force=true)`
  sur ce seul fichier.
- Colonnes entrelacées ou sections désordonnées → `layout="off"` et `force=true`
  sur ce fichier.
- Page marquée `NEEDS_OCR` → `doc_extract(file="...", vlm="auto", vlm_verify=True, force=true)`,
  et seulement si l'utilisateur accepte que la page soit envoyée au gateway.
  C'est distinct de `doc_render_pages` : le VLM d'ingest transcrit un scan dans
  l'extrait ; le rendu PNG sert à voir une page **dans le chat**, sans muter
  `extracts/*.pdf.md`.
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
