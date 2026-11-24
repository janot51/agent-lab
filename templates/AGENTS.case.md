# Affaire : {{CASE_NAME}}

Ce dossier est une AFFAIRE, pas un projet logiciel. Il contient des données et
des livrables. L'outillage est global et vit hors d'ici.

## Layout
- `sources/` documents d'origine, jamais modifiés
- `sources/images/` captures et schémas collés dans le chat (sidecar
  `<nom>.png.meta.json` : `original` ou `excerpt` d'un binaire de `sources/`)
- `extracts/` Markdown produit par `doc_extract` uniquement, seule base de citation
- `output/` brouillons Markdown, JSON ou CSV d'un classeur, et binaires DOCX / XLSX / PDF
- `output/reprise/<nom>.md` état de rédaction d'un livrable long (cases, prochaine étape), ni pièce ni livrable ; les faits restent dans `NOTES.md`
- `analysis/` scripts de calcul numérique uniquement
- `NOTES.md` question, décisions, contradictions, points à confirmer
- Un fichier à la racine n'est pas une source. Tu ne le copies pas, tu ne le déplaces pas. Le mot « rangé » ne se demande que pendant l'inventaire, jamais sur une salutation.

## Outillage
Lecture et écriture de tout format binaire : tools MCP `lab`.
`doc_inventory` → lire `extracts/` s'il miroir déjà la source, sinon `doc_extract` → `doc_write_docx` / `_xlsx` / `_pdf`.
Une autre passe d'extraction (`layout`, `vlm`) exige `force=true` sur ce seul fichier.
Image collée dans le chat → `doc_stage_image` vers `sources/images/`.
Une image du chat n'est pas une pièce neuve : sans PDF nommé, appel sans
`kind`, puis question. `kind=excerpt` + `from_file` si le PDF est nommé.
`kind=original` seulement au tour suivant, après la réponse.
Jamais bash / `Copy-Item`.
Page PDF nommée, pour obtenir un PNG → `doc_render_pages` (`pages` = index de
feuille, ou `figure` = légende à localiser ; jamais copier un numéro de figure
dans `pages`). Lien dans `NOTES.md`. Ne pas réécrire `extracts/*.pdf.md`.
Décrire l'image (pièce jointe, `sources/images/`, `extracts/*.png`) : skill
`vision`. Gemma ou Qwen décrit. DeepSeek appelle `doc_describe_image(file=…)`
seulement : le prompt est figé, pas de question, pas de noms de blocs.
Interdit : `task` agent `vision`. Image du chat : `doc_stage_image` d'abord.
Repli : `/vision` dans ce chat, image `@`.
Contrôle d'hygiène : `case_lint`. Extraction : `doc_extract`.
Livrable : `doc_write_docx`, `doc_write_xlsx` ou `doc_write_pdf`.
Si le MCP est hors service, ingest ou deliver lance une fois le repli.
La même commande, donnée à Vivian, n'est que le secours si ce repli échoue :

```powershell
$py = "$env:AGENT_LAB_HOME\.venv\Scripts\python.exe"
& $py "$env:AGENT_LAB_HOME\scripts\extract.py" --in sources --out extracts --root .
& $py "$env:AGENT_LAB_HOME\scripts\write_office.py" docx --in output\pv.md --out output\pv.docx
```
Formats lus : PDF, DOCX, XLSX/XLS/ODS, PPTX, CSV, texte, images, `.msg` (ancre `#mail`). Pas de `.doc` / `.ppt`. Pas de `.eml` : imprimer le mail en PDF ou `/mail`.

## Confiance dans les extraits
Chaque page porte sa méthode : `<!-- page:12 method:native -->`.
`native` et `layout` viennent des coordonnées du document. `vlm` est une
transcription : un nombre peut être plausible et faux. Toute valeur `method:vlm`
ou listée en `vlm_disputed:` est citée « à confirmer », jamais comme mesurée.
Si `NOTES.md` ou `AGENTS.md` contredit un extrait cité, **l'extrait prime** :
l'écart est noté dans `NOTES.md` sur une ligne `ÉCART : …` avec la citation
`[../extracts/….md#page:N]` de l'extrait retenu.

## Interdits dans ce dossier
- Écrire ou exécuter du code d'I/O documentaire : `pymupdf`, `fitz`, `pdfplumber`,
  `python-docx`, `openpyxl`, `python-pptx`, `markitdown`, `pandas.read_excel`.
- Créer un `.venv`, un `requirements.txt` ou un `pyproject.toml` ici.
- Écrire un `.py` ailleurs que dans `analysis/`.

ÉCHEC EXPLICITE — si tu t'apprêtes à écrire un script pour ouvrir un PDF, un
DOCX, un XLSX ou un PPTX, arrête-toi et réponds exactement :
`OUTIL MANQUANT: <format> — le MCP lab ne répond pas — correctif: <commande>`
Ne contourne pas. Un parser écrit ici est un défaut, pas une solution.
