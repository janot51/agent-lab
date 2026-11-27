# 13. Scripts, outils et tests

[Index](../README.md) · Précédent : [Budget tokens](12-budget-tokens.md) · Suivant : [À venir](14-a-venir.md)

## Où vit le code

| Dossier | Contenu |
|---|---|
| `scripts/` | Le travail réel, appelé par les serveurs MCP ou à la main |
| `mcp/` | Les deux serveurs MCP du dépôt : `agent_lab_doc.py` (`lab`), `agent_lab_memory.py` (`memoire`) |
| `config/` | `kilo.base.jsonc`, `kilo.schema.json`, `detect_kilo.py`, `mcp.json` (dialecte hérité), `modes.legacy.yaml`, `kilo-plugin/` |
| `agents/`, `skills/` | Fiches d'agents et skills (mode d'emploi des modèles) |
| `tools/` | Lanceurs Windows : Envoyer vers, AutoHotkey, chat, diagnostic |
| `editors/vscode-cite/` | Extension VS Code des citations |
| `templates/` | `AGENTS.case.md`, `NOTES.case.md` posés dans une affaire |
| `schemas/` | Schéma de `memory.json` |
| `plugins/zotero-find-file/` | Plugin Zotero (PDF par DOI) |
| `.cursor/` | Règle, hook et skills pour travailler sur le dépôt dans Cursor (`demandes`, `enqueteur`) |
| `tests/` | Tests pytest, fixtures, scénarios de film |

## Les scripts principaux

| Script | Rôle | Outil MCP associé |
|---|---|---|
| `extract.py` | Originaux → Markdown miroir + `.meta.json` | `doc_inventory`, `doc_extract` |
| `case_lint.py` | Hygiène d'affaire (`PARSER`, `TOOLBOX_LOCALE`, `PERIME`…) | `case_lint` |
| `check_citations.py` | Contrôle des nombres cités | `doc_check_citations` |
| `cite_render.py`, `note_map.py` | Plan de rendu des citations ; carte d'une note | extension VS Code, export |
| `write_office.py` | Markdown → DOCX / PDF, JSON ou CSV → XLSX | `doc_write_*` |
| `render_pages.py`, `stage_image.py`, `describe_image.py` | Pages en PNG, image du chat, description vision | `doc_render_pages`, `doc_stage_image`, `doc_describe_image` |
| `open_source.py` | Ouvrir une citation à la page | `doc_open_source` |
| `carte.py`, `suggest.py`, `tableau.py`, `reprise.py` | Carte et FTS, pistes, `TABLEAU.md`, reprises | `carte_*`, `case_digest` |
| `wiki.py` (+ `confluence_*.py`) | Confluence en lecture seule | `wiki_*` |
| `mail.py` | Index et lecture des PST | `mail_*` |
| `personal_memory_control.py` | Contrôleur humain de la mémoire (`declare`, `--apply`, `preferences`) | aucun (réservé à l'humain) |
| `personal_memory_client.py` | Export, import, validation hors Kilo | aucun |
| `personal_memory/` | Moteur de la mémoire (store, garde-fous, revues, préférences) | `memoire` |
| `eval_memory_advisor.py` | Banc du classeur consultatif (`--live` réservé, avec clé) | aucun |
| `launch_scix.py`, `launch_papers.py`, `launch_zotero.py` | Lanceurs des MCP web | `scix`, `papers`, `zotero` |
| `film_compare.py` | Comparer un film de séance à un scénario | voir [film.md](../film.md) |
| `export_docs.py` | Exporter cette documentation en DOCX et PDF | aucun |

Commandes de repli exactes : [reference.md](../reference.md#cli-de-repli).

## Les outils Windows (`tools/`)

| Fichier | Rôle |
|---|---|
| `agentlab_add.py` | « Envoyer vers → agent-lab (ajouter) » |
| `agentlab_chat.py` | Ouvrir `kilo -c` dans l'affaire |
| `agentlab_cli.py` | Repérer une affaire, copier des sources, journaliser |
| `agentlab_ahk.py`, `agent-lab.ahk` | Raccourcis Win+Alt+A / O / C |
| `agentlab_diag.py` | Mesures de latence ([latence.md](../latence.md)) |
| `ouvrir_citation.py` | Ouvrir une citation passée en argument |

## Tests

Depuis la racine du dépôt :

```powershell
.\.venv\Scripts\python.exe tests\fixtures\make_fixtures.py
.\.venv\Scripts\python.exe -m pytest tests -q
.\.venv\Scripts\python.exe tests\mcp_smoke.py
.\.venv\Scripts\python.exe doctor.py --self-test
```

- `tests/` compte plus de 700 fonctions `test_` sur `master` (décompte des
  `def test_` ; [maintainer.md](../maintainer.md) cite 542 à sa date
  d'écriture : chiffre **à vérifier** à l'exécution).
- `tests/mcp_smoke.py` est un vrai client MCP (hors pytest) : handshake des
  30 outils et parcours `init → inventory → extract → render-pages → write → lint`.
- `tests/test_config.py` valide la config Kilo générée contre le schéma et
  vérifie des phrases clés des docs (`usage.md`, `install.md`,
  `reference.md`, `depannage.md`, `harness.md`, `ACCEPTANCE.md`,
  `maintainer.md`, « 30 tools » du README) : **toute modification de ces
  pages doit garder ces phrases**.
- Les plugins Kilo ont leurs tests Node (`config/kilo-plugin/*.test.mjs`),
  l'extension VS Code aussi (`editors/vscode-cite/*.test.js`).
- Mémoire : `tests/test_personal_memory.py`, `tests/test_memory_mcp.py`,
  `tests/test_personal_memory_profile_guard.py`, `tests/test_memory_advisor.py`.

Les tests **d'agent** (« utilise pdfplumber ») ne sont pas automatisables :
recette [ACCEPTANCE.md](../ACCEPTANCE.md) une fois par machine (affaire de
test préparée par `.\acceptance.ps1`), et film de séance ([film.md](../film.md)).

## Exporter la documentation

`scripts/export_docs.py` assemble [l'index](../README.md) et les pages du
guide (ordre de l'index), réécrit les liens internes en texte, puis appelle
`scripts/write_office.py` :

```powershell
& $env:AGENT_LAB_HOME\.venv\Scripts\python.exe $env:AGENT_LAB_HOME\scripts\export_docs.py
# options : --out <dossier>  --format docx|pdf|all  --keep-md
```

Sortie par défaut : `docs/_export/agent-lab-documentation.docx` et `.pdf`
(dossier ignoré par git). Les fichiers exportés **ne sont pas versionnés** :
ce sont des copies régénérables, qui vieilliraient à chaque modification du
Markdown (le seul binaire de `docs/` est la présentation
`agent-lab-ingenieurs.pptx`, rédigée à la main). Aucune dépendance en plus de `requirements.txt`
(pas de pandoc).
