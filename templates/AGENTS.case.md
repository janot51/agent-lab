# Affaire : {{CASE_NAME}}

Ce dossier est une AFFAIRE, pas un projet logiciel. Il contient des données et
des livrables. L'outillage est global et vit hors d'ici.

## Layout
- `sources/` documents d'origine, jamais modifiés
- `sources/images/` captures et schémas collés dans le chat
- `extracts/` Markdown produit par `doc_extract` uniquement, seule base de citation
- `output/` brouillons Markdown de livrable et binaires DOCX / XLSX / PDF
- `analysis/` scripts de calcul numérique uniquement
- `NOTES.md` question, décisions, contradictions, points à confirmer

## Outillage
Lecture et écriture de tout format binaire : tools MCP `agent-lab-doc`.
`doc_inventory` → `doc_extract` → lire `extracts/` → `doc_write_docx` / `_xlsx` / `_pdf`.
Image collée dans le chat → `doc_stage_image` vers `sources/images/`
(jamais bash / `Copy-Item`).
Page PDF nommée, pour vision → `doc_render_pages` (`pages` = index de feuille,
ou `figure` = légende à localiser ; jamais copier un numéro de figure dans
`pages`). Lien dans `NOTES.md`. Ne pas réécrire `extracts/*.pdf.md`.
Contrôle d'hygiène : `case_lint`. Repli CLI seulement si le MCP est hors service :
`python "$AGENT_LAB_HOME/scripts/extract.py" --in sources --out extracts --root .`
Formats lus : PDF, DOCX, XLSX/XLS/ODS, PPTX, CSV, texte, images. Pas de `.doc` / `.ppt`.

## Confiance dans les extraits
Chaque page porte sa méthode : `<!-- page:12 method:native -->`.
`native` et `layout` viennent des coordonnées du document. `vlm` est une
transcription : un nombre peut être plausible et faux. Toute valeur `method:vlm`
ou listée en `vlm_disputed:` est citée « à confirmer », jamais comme mesurée.

## Interdits dans ce dossier
- Écrire ou exécuter du code d'I/O documentaire : `pymupdf`, `fitz`, `pdfplumber`,
  `python-docx`, `openpyxl`, `python-pptx`, `markitdown`, `pandas.read_excel`.
- Créer un `.venv`, un `requirements.txt` ou un `pyproject.toml` ici.
- Écrire un `.py` ailleurs que dans `analysis/`.

ÉCHEC EXPLICITE — si tu t'apprêtes à écrire un script pour ouvrir un PDF, un
DOCX, un XLSX ou un PPTX, arrête-toi et réponds exactement :
`OUTIL MANQUANT: <format> — le MCP agent-lab-doc ne répond pas — correctif: <commande>`
Ne contourne pas. Un parser écrit ici est un défaut, pas une solution.
