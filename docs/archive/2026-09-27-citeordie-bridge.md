# Pont CiteOrDie — cartographie avant patch

2026-09-27. Le code gagne si cette note diverge. Pas une spec.

CiteOrDie (FastAPI, LangGraph, MinerU, PageIndex, MinIO, Vue) n'est pas importé.
On retient la géométrie des nombres et un taux de liaison informatif.

## Meta JSON

Écrit par `extract_one` dans `scripts/extract.py`, seulement hors skip :
`extracts/<chemin source>.meta.json`.

Champs : `source`, `kind`, `sha256`, `bytes`, `unit_name`, clé d'unité
(`pages`, …), `methods`, `needs_ocr`, `vlm_disputed_pages`, `warnings`,
`extracted_at`, `extractor`, `signature`, `produced_by`.

Pas de `numbers`. Pas de `toc`.

## Ancres

`anchor()` : `<!-- page:N method:native|layout|none|vlm -->`.
Suffixe ` vlm_disputed:…` si deux lectures VLM divergent. Page 1-based.
`method:none` : note « non transcrite », pas de texte inventé.

## Skip et index

Skip si `sha256` identique et pas `--force` : ni `.md` ni meta réécrits.
`signature` = hash de version, layout, ratio, vlm, verify. Écart = avertissement,
pas une réextraction. `VERSION` reste `2.0.1` : la changer ferait crier
« options différentes » sur chaque affaire.

`extracts/_index.json` réécrit à chaque passe d'extraction, y compris tout-skip :
`generated_at`, `extractor`, `signature`, `files[]` = `Result.as_dict()`
(`source`, `status`, `kind`, `extract`, `sha256`, `bytes`, unité, `methods`,
`needs_ocr`, `warnings`, `vlm_disputed_pages` si non vide).

Ne pas y mettre les bbox. Les nombres vivent dans le meta du fichier.
L'agrégat d'affaire est `extracts/_quality.json`, pas `_index.json`.

## Citations

`scripts/check_citations.py` : `split_pages` sur l'ancre, `canon` (`0,65` == `0.65`).
`../extracts/` résolu par `resolve_under_root`. Codes : `OK`, `ABSENT`,
`SANS_CITATION`, `PAGE`, `FICHIER`, `A_CONFIRMER`, `WIKI`, `MAIL`, `SANS_VALEUR`.
Exit 1 s'il y a une violation. `--json` : `tool`, `file`, `findings`, `verdict`.

`### À AJOUTER DANS NOTES.md — Contradictions` est une consigne de `agents/qa.md`,
pas une sortie du script. `case_lint --strict` est un autre programme.

Miroir : `mirror_state` (MCP) = `A EXTRAIRE` / `DEJA EXTRAIT` / `PERIME`.
`check_extracts` avertit `PERIME` si le sha256 source ≠ meta.

## MCP

20 tools, arguments scalaires. `doctor.py` : `expected <= tools`, pas un compte exact.
`doc_check_citations` sans `--json`, puis `Verdict machine`.
`doc_extract` résume le rapport JSON. Pas de second serveur.

## Trois risques

1. Layout ONNX. `pdf_probe` ouvre déjà la page (`get_text`, `find_tables`).
   Les spans s'indexent là, sans `use_layout` et sans second pymupdf4llm.
   L'inventaire ne paie pas les spans.
2. Skip SHA. Le retour anticipé ne recalcule pas les nombres.
3. Liens `../extracts/`. Le taux ne réécrit aucun chemin. Le contrôle spatial
   ne s'active que si le meta a des `numbers` pour cette page.

## Non retenu

MinerU, PageIndex, LangGraph, MinIO, Vue, schéma obligation / supplier, job SSE,
overlay web, GPU, second MCP, extraction intégrale à l'upload, `vlm=auto` par
défaut, RAG, skills métier, écriture wiki.

Rendu PNG d'un rectangle de nombre : trou laissé. `doc_render_pages` rasterise
la page ; le bbox reste dans le meta. Pas d'overlay dans ce pont.

Unités prévues pour les nombres : points PDF PyMuPDF, origine haut-gauche.
Pas l'origine bas-gauche de CiteOrDie.
