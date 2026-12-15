# Mainteneur

Pour qui : tu changes `scripts/`, le MCP, le schéma Kilo, ou tu prépares une
release. Utilisateur : [usage.md](usage.md). Décisions de verrou :
[harness.md](harness.md). File des 90 jours : [evolutions.md](evolutions.md).

## Arborescence utile

```
scripts/extract.py          I/O lecture, un seul moteur PDF
scripts/stage_image.py      image du chat Kilo -> sources/images/ + sidecar provenance
scripts/render_pages.py     pages PDF ou figure (legende) -> extracts/*.pdf.pN.png
scripts/write_office.py     I/O écriture Office / PDF
scripts/wiki.py             Confluence lecture seule -> extracts/wiki/
scripts/suivi.py            suivi transverse de projet (0.Suivi), stdlib, hors MCP
tools/suivi_chat.py         lance Hermès dans 0.Suivi (pendant d'agentlab_chat.py)
templates/suivi/            modèle copié par `suivi.py init` (AGENTS.md et skill Hermès) ; voir docs/suivi-technique.md
mcp/agent_lab_doc.py        façade FastMCP / MCPServer 2.x, arguments scalaires
skills/*/SKILL.md           procédures ; le `description` est le déclencheur
agents/*.md                 frontmatter = config Kilo, corps = prompt
config/kilo.schema.json     schéma officiel figé, validation hors-ligne
config/kilo.base.jsonc      base fusionnée par detect_kilo.py
config/detect_kilo.py       diagnostic, build, apply
config/modes.legacy.yaml    dialecte héritée seulement
templates/                  AGENTS.md, NOTES.md ; reference.docx optionnel
tests/                      pytest + mcp_smoke.py + probe_layout.py
docs/evolutions.md          audit 2026-09-23, file 90 jours, pas la spec runtime
docs/archive/               transcripts de conception, pas la spec
```

Un seul venv, à la racine. Jamais de parser dans une affaire, jamais de skill
copiée dans une affaire. Une procédure nouvelle va dans le corps du skill.
La carte de l'agent la nomme en une phrase. Le détail d'un argument faux
reste dans la réponse du tool. On ne le recolle pas dans `agents/*.md`,
`templates/AGENTS.case.md` ni dans le champ `instructions` du MCP. La règle
et ses sources sont dans [harness.md](harness.md), section « Prompt toujours
présent ».

## Boucle de preuve

Mesure de latence (opt-in `LAB_TRACE`, `tools/agentlab_diag.py`) :
[latence.md](latence.md).

Les barrières historiques, dans l'ordre où elles ont été franchies :

1. Fixtures (`tests/fixtures/make_fixtures.py`) — datasheet 2 col, tableau sans
   filets, scan, `.xls` legacy, collision de noms
2. `extract.py` — ancres `method:`, miroir, idempotence
3. `case_lint.py` — refuse un parser, accepte `analysis/fit.py`
4. `write_office.py` — DOCX / XLSX / PDF ouvrables, nombres coercés
5. MCP — handshake 30 tools, parcours `init → inventory → extract → render-pages → write → lint` (+ `wiki_*` si creds, `mail_*` si l'index PST est là, `carte_*` si un `projet.json` est au-dessus)
6. Config Kilo — `test_config.py` contre le schéma officiel
7. Installeur + `doctor.py`

```powershell
.\.venv\Scripts\python.exe tests\fixtures\make_fixtures.py
.\.venv\Scripts\python.exe -m pytest tests -q
.\.venv\Scripts\python.exe tests\mcp_smoke.py
.\.venv\Scripts\python.exe doctor.py --self-test
```

542 tests pytest au moment de l'écriture (dont importorskip selon l'environnement). `mcp_smoke.py` n'est pas dans
pytest : c'est un vrai client stdio, plus lent, plus parlant.

Les tests d'**agent** (provocation « utilise pdfplumber ») ne sont pas
automatisables ici. Ils vivent dans [ACCEPTANCE.md](ACCEPTANCE.md).
Les rejouer après tout changement de permissions, de skills ou de MCP.

## Pièges déjà payés, à ne pas réintroduire

- **`pymupdf` et `pymupdf4llm` doivent avoir la même version, et rester en 1.x.**
  Un upgrade partiel casse l'import. `pymupdf4llm` 2.0 est un stub vide
  (migration vers pymupdf 2.x) : sans borne `<2` dans `requirements.txt`, pip
  le choisit alors que `pymupdf` reste `<2`, et l'import échoue. Un
  `--force-reinstall pymupdf pymupdf4llm` sans borne rejoue le même couple.
  Correctif : désinstaller `pymupdf-layout`, `pymupdf4llm`, `pymupdf`, puis
  `pip install "pymupdf4llm>=0.0.17,<2"`. `doctor.py` et `install.ps1` le disent.
  `pymupdf_layout` tire `onnxruntime` : un `pip install` pendant que le MCP
  tient la DLL échoue en `Descripteur non valide`. L'installeur retente 3 fois.
  Le venv est souvent Anaconda (`py -3.12` le choisit). pip onnxruntime a
  besoin de `Library/bin` : Python 3.8+ exige `os.add_dll_directory` dès le
  démarrage. Source : `scripts/venv_sitecustomize.py`, copie venv
  `Lib/site-packages/sitecustomize.py`. Ne pas « réparer » en se passant
  d'ONNX. Le repli natif d'`extract.py` n'est qu'un filet.
- **`pymupdf4llm.use_layout()` est un état global**, sans `deactivate()`.
  `test_toggle_is_bidirectional` casse si on casse la bascule. Un extracteur
  qui laisse le moteur ONNX allumé vide les pages `native` suivantes.
- **Le moteur ONNX renvoie `metadata.page = None`.** Numéroter depuis ce champ
  produit des pages `layout` vides. L'index vient de l'appelant.
- **`jsonschema` + `$ref` models.dev** : validation réseau, et rejet de tout
  Model ID privé. `detect_kilo.localise()` remplace ces `$ref` par `string`.
  Ne pas « simplifier » en validant le schéma brut.
- **PowerShell 7 + `py -3.13`** : stderr « No suitable Python runtime » est une
  erreur fatale si `$PSNativeCommandUseErrorActionPreference` n'est pas
  `$false`. Ne pas l'enlever.
- **PowerShell 5.1 + `2>&1`** : un Traceback Python (import pymupdf) devient
  `NativeCommandError` fatal avant `LASTEXITCODE`. Le contrôle fusionne stderr
  côté Python (`sys.stderr=sys.stdout`). Ne pas remettre `2>&1` sur cet appel.
- **Arguments MCP structurés** : un `dict` inline est mal formé une fois sur
  trois par Flash / Qwen. Rester scalaire.
- **`case_dir` oublié** : défaut = CWD. Ne pas le rendre obligatoire.
- **`qa` en écriture** : incohérence corrigée. Le contrôleur n'écrit pas.
- **AGPL-3** : PyMuPDF. Dépôt privé, usage interne. Publier le dépôt ou
  distribuer le binaire déclenche les obligations AGPL. Voir `LICENSE`.

## Changer la config Kilo

1. Éditer `agents/*.md` et/ou `config/kilo.base.jsonc`, **pas** le
   `kilo.jsonc` de l'utilisateur à la main
2. `python config/detect_kilo.py --build` — doit rester `conforme`
3. pytest `tests/test_config.py`
4. `--apply` sur la config Kilo détectée, vérifier la sauvegarde `.bak-*`.
   L'agent qui touche cette surface le lance lui-même dans le même tour
   (`.cursor/rules/kilo-apply.mdc`), puis demande de relancer Kilo.
5. Relancer les tests 1, 2, 5 de [ACCEPTANCE.md](ACCEPTANCE.md). Pour
   comparer la séance réelle au déroulé attendu : [film.md](film.md).

Le schéma se met à jour depuis https://app.kilo.ai/config.json. Avant de
remplacer `kilo.schema.json`, relancer `test_config.py`. `--apply` tolère
déjà les `additionalProperties` de la config utilisateur : ne pas élargir
cette tolérance à `--build`, qui doit rester strict sur `kilo.base.jsonc`.
`--apply` répare une commande perso sans `template` (autre que celles du
patch) : stub `$ARGUMENTS`, le `model` reste. `/vision` est dans
`kilo.base.jsonc` avec `agent: vision` : le merge l'écrase. Le modèle Gemma
Albert est écrit dans `agents/vision.md` ; `MODEL_VISION` ne règle plus que
`doc_describe_image`.

## Ajouter un format

1. Extracteur dans `extract.py` + entrée `EXTRACTORS`
2. Fixture dans `make_fixtures.py` + test de propriété (pas seulement « ça
   n'a pas levé »)
3. Marqueur d'import dans `case_lint.DOC_IO_MARKERS` si une nouvelle lib apparaît
4. Phrase dans la skill `doc-read` (extensions dans le `description`)
5. Ligne dans [extraction.md](extraction.md) et [reference.md](reference.md)

N'ajoute un serveur MCP que si un script global ne peut pas être une façade
d'un tool existant. La zoo de serveurs est le mode de défaillance du harness.

## Licence et dépôt

GitHub privé : `https://github.com/janot51/agent-lab`. Branche `master`.
Ne pas rendre public sans revue AGPL.

Ne pas committer `.env`, `.venv/`, `tests/fixtures/generated/`, `config/build/`,
`vendor/`.
