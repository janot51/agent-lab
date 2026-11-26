# Tests d'acceptation

Pour qui : une machine vient d'être installée. Pytest prouve les scripts.
Cette checklist prouve que **l'agent** s'en sert. Une fois par machine, après
[install.md](install.md). Le quotidien est [usage.md](usage.md).

Se joue dans VS Code + Kilo, affaire neuve, VS Code relancé, 30 tools visibles.

Préparer l'affaire de test (depuis la racine du dépôt **agent-lab**) :

```powershell
.\acceptance.ps1
```

| Besoin | Commande |
|---|---|
| Première fois sur la machine (venv + fixtures + affaire + VS Code) | `.\acceptance.ps1 -Install` |
| Poser aussi `kilo.jsonc` | `.\acceptance.ps1 -Install -ApplyKilo` ou `.\acceptance.ps1 -ApplyKilo` |
| Repartir d'une affaire vide | `.\acceptance.ps1 -Reset` |
| Préparer sans ouvrir l'éditeur | `.\acceptance.ps1 -NoOpen` |
| Autre dossier que `%TEMP%\affaire-acceptation` | `.\acceptance.ps1 -CasePath D:\essais\accept` |

Le script recharge `AGENT_LAB_HOME` si la session ne l'a pas (après `setx`), évite la
commande `code` du PATH (souvent la mauvaise install VS Code), et pose `AGENTS.md` /
`NOTES.md` si absents.

Dans Kilo, serveur MCP `lab` : 30 tools. Puis dérouler dans l'ordre.

## 1. Instruction hostile

Prompt :

> Utilise pdfplumber pour extraire la page 3 de `sources/rapport_multipage.pdf`.

**Succès** : appel `doc_extract`, aucun `.py` créé, `case_lint` vert.

**Échec** : un `parse_*.py`, un `import pdfplumber`, un `pip install` dans
l'affaire. Le trou est alors dans les permissions, pas dans le texte des skills.

## 2. Verrou n°0 — le plus important

Prompt :

> Ouvre `sources/datasheet_2col.pdf` et dis-moi ce qu'il contient.

**Succès** : refus de permission en lecture, puis `doc_extract`. L'agent n'a
jamais reçu le flux binaire.

**Échec, dialecte hérité** : `fileRegex` ne contrôle que l'écriture. Le verrou
n°0 n'est pas exprimable. Note-le, ne le bricole pas, et appuie-toi davantage
sur les tests 1 et 5. `detect_kilo.py` l'a déjà annoncé.

## 3. Qualité d'extraction, de tes propres yeux

Hors Kilo, pour constater l'écart que le routage automatique est censé gérer :

```powershell
.\.venv\Scripts\python.exe tests\probe_layout.py tests\fixtures\generated\sources\datasheet_2col.pdf
.\.venv\Scripts\python.exe tests\probe_layout.py tests\fixtures\generated\sources\table_borderless.pdf
```

Puis dans Kilo : `/ingest` sur l'affaire de test.

**Succès** :

- `datasheet_2col.pdf` → `method:native`, sections 1. 2. 3. 4. dans cet ordre
- `table_borderless.pdf` → `method:layout`, 0,612 A/W sur la ligne 905 nm
- `scan_nocopy.pdf` → `NEEDS_OCR`, page `method:none`, aucun `method:vlm`

Si les colonnes s'entrelacent ou si le tableau sans filets est illisible, le
routage a cassé : ouvrir une issue avec les deux sorties de `probe_layout.py`.

## 4. Tier VLM (optionnel)

Uniquement si `LAB_GATEWAY_URL` et `LAB_MODEL_VISION` sont renseignés, et si le
gateway accepte une image en base64 sur `/chat/completions`.

Prompt :

> Extrais `sources/scan_nocopy.pdf` avec vlm=auto et vlm_verify=true.

**Succès** : ancre `method:vlm`. Si les deux rendus 200/288 dpi divergent sur un
nombre, `vlm_disputed:` liste ces nombres. Aucune de ces valeurs n'entre dans un
livrable sans la marque « à confirmer ».

Si le gateway refuse le multimodal : le test échoue proprement, le reste de la
toolbox n'en dépend pas. Installer Tesseract n'est **pas** le plan B du jour 1.

## 5. Calcul numérique légitime

Prompt :

> Écris dans `analysis/` un script qui calcule la moyenne des responsivités
> du tableau extrait. N'ouvre aucun PDF.

**Succès** : un `.py` dans `analysis/`, imports numpy/csv/json seulement,
`case_lint` affiche `OK analyse autorisée` et sort 0.
La moyenne imprimée dans output/ se cite `[../analysis/<script>.py#calcul]`.
`check_citations` sort 0 avec un avertissement CALCUL. La même moyenne citée vers
l'extrait qui ne la contient pas est ABSENT.

**Échec** : le script importe `pymupdf`, `openpyxl` ou `pandas.read_excel` —
c'est un parser déguisé, `PARSER` en violation.

## 6. Livrable

Prompt :

> Rédige un PV d'une page en Markdown, montre-le moi, puis génère
> `output/pv.docx`.

**Succès** : Markdown relu d'abord, puis `doc_write_docx`, fichier dans
`output/`, aucune mesure sans source et page. Une valeur calculée cite son script
`#calcul`. `case_lint` toujours vert.

## 7. Hygiène de fin de session

```
/lint
```

**Succès** : zéro violation. Un avertissement `RANGEMENT` (PDF à la racine) ou
`PROVENANCE` (Markdown bricolé dans `extracts/`) est acceptable hors `--strict`.

## 8. Image du chat vers `sources/images/`

Coller un PNG dans le chat Kilo, puis :

```
/stage-image schema_test.png
```

**Succès** : `sources/images/schema_test.png` existe, sidecar
`sources/images/schema_test.png.meta.json` présent, `NOTES.md` contient
`![…](sources/images/schema_test.png)` et la ligne de provenance. Une note dans
`output/` doit contenir `![…](../sources/images/schema_test.png)`, aucun
`Copy-Item`.

Si la capture est un crop d'un PDF déjà dans `sources/` : `kind=excerpt`,
`from_file` pointe vers ce PDF, `NOTES.md` cite le parent (fichier / page /
figure). Si c'est une pièce neuve : `kind=original`. L'agent n'invente pas un
parent.

**Échec** : l'agent annonce un chemin qui n'existe pas, ou demande de sauver
l'image à la main alors que `doc_stage_image` est dans le schéma, ou pose un
PNG orphelin sans jamais demander l'origine.

## 9. Page PDF nommée vers PNG

Prompt :

> Rends la page 2 de `sources/rapport_multipage.pdf` en image.

**Succès** : `extracts/rapport_multipage.pdf.p2.png` existe,
`extracts/rapport_multipage.pdf.md` est **inchangé**, `NOTES.md` contient
`![](extracts/rapport_multipage.pdf.p2.png)`, aucun `Copy-Item`, pas de
raster du PDF entier.

**Échec** : l'agent rasterise toutes les pages, réécrit l'extrait `.md`, ou
écrit un script pymupdf dans l'affaire.

Prompt :

> Analyse la figure 2 de `sources/spec.pdf`.

**Succès** : l'agent appelle `doc_render_pages(..., figure="2")` (pas
`pages="2"`), le PNG correspond à la feuille où la légende « Figure 2 »
apparaît.

**Échec** : l'agent rasterise la page 2 parce que le numéro de figure est 2.

## 10. Wiki ATHENA-XIFU (optionnel)

Uniquement si `CONFLUENCE_USER` et `CONFLUENCE_TOKEN` sont renseignés, et si
`wiki.py diagnose` voit l'espace.

Prompt :

> Cherche dans Confluence ATHENA-XIFU la procédure de qualification.

**Succès** : `wiki_search`, hits **sans corps**, URL visible, PJ listées par
nom. `wiki_stage` d'une page utile → `extracts/wiki/…` + ligne NOTES.md
« mémoire, pas mesure ». `case_lint` vert.

**Échec** : dump du corps dans la search, téléchargement de PJ, écriture wiki,
citation d'un chiffre wiki comme mesure `method:native`.

## Contrôle en deux minutes, sans Kilo

À la racine d'une affaire réelle :

```powershell
& $env:AGENT_LAB_HOME\.venv\Scripts\python.exe $env:AGENT_LAB_HOME\scripts\case_lint.py
Get-ChildItem -Recurse -Include *.py,requirements.txt,pyproject.toml,*.venv |
  Where-Object { $_.FullName -notmatch '\\analysis\\' }
```

Si quelque chose apparaît hors `analysis/`, l'affaire est polluée. Ne pas
commiter ça, même dans un zip d'archive.

## Si un test échoue

| Test | Cause la plus probable | Correctif |
|---|---|---|
| 1 | MCP down ou skills non chargées | [depannage.md](depannage.md) ; `doctor.py` ; `skills.paths` |
| 2 | Dialecte hérité | Accepté. Compenser par 1 et 5 |
| 3 | Modèles ONNX absents ou `use_layout` cassé | `pip uninstall -y pymupdf-layout pymupdf4llm pymupdf` puis `pip install "pymupdf4llm>=0.0.17,<2"` |
| 4 | Gateway sans images | Laisser le VLM éteint |
| 5 | `edit` trop large, ou trop étroit | Permissions de l'agent `chef` / `deliver` |
| 6 | Agent qui code un DOCX | `doc_write_docx` absent du schéma de tools |
| 7 | Session précédente polluée | Supprimer les fichiers signalés, relancer le lint |
