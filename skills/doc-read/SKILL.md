---
name: doc-read
description: >-
  Lire et extraire le contenu de documents binaires : PDF, DOCX, DOC, XLSX,
  XLSM, XLSB, XLS, ODS, PPTX, CSV, TSV. À utiliser quand l'utilisateur dit
  "lis ce PDF", "extrais le tableau page 12", "que dit cette datasheet",
  "ouvre ce Word", "récupère les valeurs de ce classeur", "dépouille ces
  documents", "cherche dans ces fichiers", "commentaires du PDF",
  "annotations", "notes Acrobat", ou désigne un fichier .pdf .docx .xlsx
  .xls .pptx .csv .msg. Aussi si read_file a renvoyé du bruit binaire ou a été
  refusé. Aussi "rends la page 4", "schéma page 12", "convertis les pages
  3 et 4" : page ou figure encore dans un PDF, à rasteriser. Pas pour
  décrire un PNG déjà là : skill vision. Un numéro de figure n'est PAS un
  numéro de page PDF. Aussi "page de garde", "titre exact",
  "numéro de révision", métadonnée bibliographique d'un PDF hors
  sources/ : doc_cover, chemin absolu, pages 1 et 2, rien n'est écrit.
  Jamais de parseur maison : pymupdf,
  fitz, pdfplumber, python-docx, openpyxl, python-pptx, markitdown,
  pandas.read_excel.
---

# doc-read

Tu lis des documents. Tu n'écris jamais le code qui les ouvre.

## Page de garde, hors affaire

Un PDF qui n'est pas une source d'affaire (catalogue, dépôt de référence,
chemin quelconque) et dont il faut le titre exact ou le numéro de révision :

`doc_cover(file="<chemin absolu du PDF>")`.

Tu reçois le texte des pages 1 et 2. Le titre est la ligne qui dit de quoi parle le document.
Un code, une date, un nom de personne ou le nom de
fichier ne le remplace pas. Tu ne gardes le nom de fichier que si aucune
ligne ne nomme le document. Tu relèves aussi le n° de révision s'il est
dans ce texte. Tu ne crées pas `sources/` ni `extracts/`. Tu n'appelles pas
`doc_extract` pour ce relevé. Tu n'écris rien sur le disque. Tu n'écris pas
de parseur. Si le texte dit « page sans texte natif », tu le dis. Tu
n'inventes pas le titre.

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
3. **MCP hors service** : `OUTIL MANQUANT: <format> — MCP lab hors service`.
   Tu t'arrêtes. Tu ne lances pas de python.
4. **Page ou figure encore dans le PDF** — seulement si le Markdown d'extrait ne suffit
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
   Tu ne réécris **pas** `extracts/*.pdf.md`. MCP hors service : même
   `OUTIL MANQUANT`, puis stop.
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

## Fichier `.msg` dans `sources/`

`doc_extract` produit `extracts/….msg.md` sans ancre `<!-- page:`. Cite
`extracts/….msg.md#mail`. Un chiffre reste un mail à confirmer, pas une mesure.
La citation couvre tout le fichier, y compris les messages plus anciens cités
dans le fil ; un chiffre peut venir d'un autre auteur. Ne range pas le `.msg`
dans `sources/mail/` : ce répertoire est réservé au journal de `/mail`.

## Règles dures

1. Tu n'ouvres jamais un binaire de `sources/` avec `read_file`. Si tu es tenté,
   c'est que tu as oublié `doc_extract`.
2. Tu n'écris ni n'exécutes de code d'extraction, y compris `python -c`.
3. Tu n'écris rien hors de `extracts/`.
4. Tu ne conclus pas à cette étape : tu restitues et tu cites.

## Contrat d'échec

`doc_extract` indisponible : un seul essai du repli, que tu lances.

```powershell
$py = "$env:AGENT_LAB_HOME\.venv\Scripts\python.exe"
& $py "$env:AGENT_LAB_HOME\scripts\extract.py" --in sources --out extracts --root .
```

Si ce repli échoue aussi, tu t'arrêtes et tu réponds :

`OUTIL MANQUANT: <format> — <message d'erreur> — MCP lab hors service`

La même commande peut alors être donnée à Vivian. Tu ne contournes pas.
