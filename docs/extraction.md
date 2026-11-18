# Extraction : formats, méthodes, confiance

Pour qui : tu lis un `extracts/*.md` et tu dois savoir si un chiffre est
imprimable dans un livrable. Architecte : tu modifies `scripts/extract.py`.

## Formats

| Extension | Moteur | Unité | Notes |
|---|---|---|---|
| `.pdf` | PyMuPDF + pymupdf4llm | pages | Routage `native` / `layout` / `none` / `vlm` par page |
| `.docx` | python-docx | paragraphes | Titres, tableaux |
| `.xlsx` `.xlsm` `.xlsb` `.xls` `.ods` | python-calamine | feuilles | `.xls` **sans** LibreOffice |
| `.pptx` | python-pptx | diapositives | Notes de diapo conservées |
| `.csv` `.tsv` | stdlib + charset-normalizer | lignes | BOM UTF-8 accepté ; troncature à 400 lignes dans l'extrait |
| `.md` `.txt` `.json` `.yaml` `.log` … | texte | lignes | Encodage détecté (cp1252 forcé si latin1) |
| `.png` `.jpg` `.tif` … | PyMuPDF | 1 | Non transcrit sauf `vlm=auto` |
| `.msg` | olefile | messages | Ancre `#mail`, pas `<!-- page:`. Pièces jointes et images intégrées nommées seulement. Corps RTF compressé non lu. Citation `#mail` = tout le fichier, y compris les messages plus anciens cités dans le fil ; un chiffre peut venir d'un autre auteur |
| `.doc` `.ppt` | — | — | **Non lus.** Convertir en `.docx` / `.pptx` en amont |
| `.eml` | — | — | **Non lu.** Déposer un `.msg` ou imprimer en PDF |

Écriture (autre script, `write_office.py`) :

| Sortie | Entrée | Moteur |
|---|---|---|
| `.docx` | Markdown | python-docx, gabarit `templates/reference.docx` si présent. Images `![alt](chemin)` embarquées ; `sources/…` résolu depuis la racine de l'affaire. Formules `$$` en PNG mathtext |
| `.xlsx` | JSON spec ou CSV | openpyxl (écriture seulement) |
| `.pdf` | Markdown | API Story de PyMuPDF, local, sans LibreOffice. Images et formules `$$` (PNG mathtext) comme le DOCX |

Un CSV d'affaire se lit. Un XLSX de livrable s'écrit. Les deux chemins ne
partagent pas de bibliothèque, volontairement.

## Miroir de chemin

```
sources/fournisseur/lot2/spec.pdf
  → extracts/fournisseur/lot2/spec.pdf.md
  → extracts/fournisseur/lot2/spec.pdf.meta.json
```

L'extension reste dans le nom. Deux fichiers homonymes ne se collapsent pas.
L'ancre de citation est le chemin relatif de la source, plus le numéro de page.

Idempotence : SHA-256 de la source. Tant que les octets n'ont pas changé,
une réextraction sans `--force` ne refait rien, même si `layout` ou `vlm`
diffèrent. `--force` ou `doc_extract(..., force=true)` sur ce seul fichier
casse le cache.

## Nombres dans le meta

Pour chaque page PDF qui finit en `method:native`, `*.meta.json` porte
`numbers` : texte du glyphe, unité si le span s'y termine, et `bbox`
`[x0, y0, x1, y1]` en points PDF. Origine haut-gauche, comme `fitz.Rect`.
Page 1-based, comme l'ancre `<!-- page:N -->`. Les spans sont lus dans
`pdf_probe`, pendant que la page est ouverte, pas depuis le Markdown.

`layout`, `none` et `vlm` n'ont pas d'entrée. Pas de rectangle inventé, pas
d'origine bas-gauche. Un meta sans `numbers`, ou sans entrée pour la page
citée, laisse le contrôle de citations sur le texte seul. S'il y a des spans
pour cette page, le nombre cité doit en égaler un (`0,65` et `0.65` sont le
même nombre) ; sinon le défaut reste `ABSENT`.

Même SHA-256 et pas `--force` : ces bbox ne sont pas recalculées.

Chaque passe d'extraction, y compris quand tout est inchangé, réécrit
`extracts/_quality.json` à partir des metas déjà là : comptes par méthode,
`needs_ocr`, fichiers `stale` (sha256 source différent du meta), nombres
indexés, pages `native` qui contiennent un nombre sans span. L'inventaire
n'écrit pas ce fichier. `doc_extract` en rend au plus vingt lignes.

Un fichier qui ne répond pas est `LOURD` et le lot continue : 20 s à
l'inventaire, sans `find_tables`, 180 s à l'extraction. `allow_heavy=true`
retire le plafond d'extraction, sur ce fichier, après accord. L'inventaire
ne descend pas dans une jonction.

## TOC

Si le PDF a un outline, `doc.get_toc()` est copié dans le meta :
`toc: [{level, title, page}]`, page 1-based. Sans outline, `toc` vaut `[]`,
y compris pour un scan. Les titres du Markdown ne deviennent pas un TOC.
L'extrait reste un seul fichier, avec les mêmes ancres `<!-- page:N -->`.

`doc_extract(section="Absolute maximum")` ne réextrait pas un chapitre. Il
nomme les pages de cette entrée, de sa page jusqu'à la suivante de niveau
inférieur ou égal. Meta ancien ou TOC vide : `pas de toc`. « Figure 2 » se
rasterise avec `doc_render_pages`, ce n'est pas l'entrée de page 2.

## Méthode = niveau de confiance

Ancre dans l'extrait :

```
<!-- page:13 method:native -->
<!-- page:14 method:layout -->
<!-- page:15 method:none -->
<!-- page:16 method:vlm vlm_disputed: 0.65, 0.85 -->
```

| Méthode | Origine | Mode de défaillance | Dans un PV |
|---|---|---|---|
| `native` | Coordonnées / flux du PDF, moteur géométrique | Texte absent ou charabia **visible** | Oui, si le texte est lisible |
| `layout` | Moteur ONNX embarqué (`pymupdf.layout`) | Ordre de lecture perturbé sur multi-colonnes ; tableaux reconstruits | Oui, après un coup d'œil à l'enchaînement |
| `calamine` `python-docx` `python-pptx` `csv` `text` | Parseur natif du format | Absence, pas d'hallucination | Oui |
| `ocr` | Couche déjà présente, produite par un OCR tiers | Confusion de glyphes | Chiffres critiques à revérifier |
| `vlm` | Transcription par le VLM du gateway | **Nombre plausible et faux** | Non, sauf « à confirmer » + source |
| `none` | Pas de texte, VLM éteint | Silence | Non. Signaler `NEEDS_OCR` |

Règle métier : le VLM qui se trompe ne produit pas du charabia, il produit
`0,85 A/W` au lieu de `0,65 A/W`. C'est pour ça que la méthode est une
métadonnée de premier plan, pas une note de README.

## Routage PDF (`--layout auto`, le défaut)

Les deux moteurs de pymupdf4llm échouent à des endroits **différents** :

- géométrique : bon ordre de lecture multi-colonnes, tableaux sans filets perdus
- ONNX : vrais tableaux Markdown, sections d'une page deux colonnes parfois
  désordonnées

Donc : géométrique partout, ONNX **seulement** sur les pages à filets détectés
ou à densité numérique élevée (seuil `--table-digit-ratio`, défaut 0,15).

Si `onnxruntime` refuse de se charger (DLL VS Code / Kilo, venv Anaconda),
l'extrait continue en `method:native` : un avertissement est posé dans le
`.meta.json`. Ce n'est pas un `ECHEC` du fichier.

Escalade ciblée, jamais une affaire entière :

- tableau cassé → `layout="on"` sur **ce** fichier
- colonnes entrelacées → `layout="off"` sur **ce** fichier
- page `NEEDS_OCR` → `vlm="auto", vlm_verify=true` si l'utilisateur accepte
  l'envoi d'images au gateway. Distinct de `doc_render_pages` : le VLM d'ingest
  transcrit un scan **dans** l'extrait ; le PNG de page sert à voir la page
  dans le chat, sans muter `extracts/*.pdf.md`.

Une page trop visuelle pour le Markdown (schéma) se rasterise à la demande.
Si l'utilisateur nomme une **figure** sans numéro de page, passer `figure=`
(le tool lit la légende) plutôt que de recopier ce numéro dans `pages` :

```
sources/fournisseur/lot2/spec.pdf  figure 2  (légende en page 7)
  → extracts/fournisseur/lot2/spec.pdf.p7.png
```

`pages` **ou** `figure` est obligatoire. Ce n'est pas MinerU, pas un dump
de l'affaire.

Constater l'écart à l'œil :

```powershell
.\.venv\Scripts\python.exe tests\probe_layout.py tests\fixtures\generated\sources\datasheet_2col.pdf
.\.venv\Scripts\python.exe tests\probe_layout.py tests\fixtures\generated\sources\table_borderless.pdf
```

## Tier VLM (éteint par défaut)

Déclenché page par page, plafonné (`--vlm-max-pages`, défaut 20), mis en cache
par empreinte d'image sous `extracts/.cache/vlm/`. Une reextraction ne
repaie pas.

`--vlm-verify` : deux rendus, 200 dpi et 288 dpi, température 0, comparaison
des multi-ensembles de nombres. Divergence → `vlm_disputed:` dans l'ancre.

`extract.py` lit `LAB_GATEWAY_URL`, `LAB_LLM_API_KEY`, `LAB_MODEL_VISION`
dans l'environnement du processus MCP, puis dans `$AGENT_LAB_HOME/.env` si
absent. Pas besoin de `setx` ni de cuire ces clés dans `kilo.jsonc`.

Aucune page n'est envoyée tant que `vlm` reste `off`.
