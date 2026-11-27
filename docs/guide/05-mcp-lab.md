# 5. Serveur MCP `lab` (documentaire)

[Index](../README.md) · Précédent : [Permissions](04-permissions.md) · Suivant : [Mémoire](06-memoire.md)

## Ce que c'est

Un **serveur MCP** est un petit programme local qui expose des outils à
l'agent. `lab` (`mcp/agent_lab_doc.py`) est la façade des scripts
documentaires : chaque outil appelle un script de `scripts/`, dans un
processus à part, qui n'est pas soumis aux permissions de lecture de l'agent.

- Nom actuel : **`lab`**. Ancien nom : **`agent-lab-doc`** ; il reste dans
  certaines permissions déjà enregistrées (`agent-lab-doc_wiki_stage: ask`)
  et dans `detect_kilo.py` (`MCP_SERVER_LEGACY`).
- Déclaration : `config/kilo.base.jsonc` (`mcp.lab`, `timeout` 600 s) ;
  `config/mcp.json` pour le dialecte hérité (`mcpServers`, `alwaysAllow`).
- Démarre dans la racine du workspace : c'est la valeur par défaut de
  `case_dir`, d'où l'importance d'ouvrir le **dossier de l'affaire**.
- Contrôle : le panneau Kilo doit afficher **30 tools** ; `doctor.py` et
  `tests/mcp_smoke.py` le vérifient.

## Les 30 outils, par famille

| Famille | Outils | En bref |
|---|---|---|
| Affaire | `case_init`, `case_lint`, `case_digest` | Créer le layout ; contrôle d'hygiène ; pistes (`suggest`), tableau (`tableau`), reprises (`reprise`) |
| Lecture de documents | `doc_inventory`, `doc_extract`, `doc_extract_annot`, `doc_cover` | Inventaire chiffré ; miroir Markdown ; annotations Acrobat ; pages 1-2 d'un PDF sans rien écrire |
| Images et pages | `doc_stage_image`, `doc_render_pages`, `doc_describe_image` | Ranger une image collée ; PNG d'une page ou d'une figure ; description par le modèle vision |
| Écriture | `doc_write_docx`, `doc_write_xlsx`, `doc_write_pdf` | Word, Excel, PDF depuis le Markdown validé de `output/` |
| Citations | `doc_check_citations`, `doc_open_source` | Vérifier que chaque nombre est sur la page citée ; ouvrir le PDF à la page |
| Carte du projet | `carte_search`, `carte_get`, `carte_stage`, `carte_unstage`, `carte_report`, `carte_fts` | Chercher hors du dossier, ancrer un fichier choisi, rapporter une phrase à un sujet ; recherche plein texte dans les extraits |
| Wiki Confluence | `wiki_search`, `wiki_get`, `wiki_stage`, `wiki_unstage` | Lecture seule ; ancrage dans `extracts/wiki/` |
| Mail (PST) | `mail_search`, `mail_get`, `mail_stage`, `mail_unstage`, `mail_export_attachment` | Index SQLite des PST locaux ; ancrage dans `extracts/mail/` |

Arguments exacts et comportements limites : [reference.md](../reference.md#tools-mcp-lab).
Il n'existe pas d'outil `doc_to_pdf`, `case_scaffold` ni `wiki_create`.

## Règles communes

- Les outils de **recherche** (`wiki_search`, `mail_search`, `carte_search`)
  rendent des listes **sans corps** : Vivian choisit, puis l'agent lit.
- Les outils d'**ancrage** (`*_stage`) attendent un **oui** explicite.
- Les outils de **retrait** (`*_unstage`) listent les citations à enlever,
  sans réécrire les fichiers.
- Rien n'écrit jamais dans `sources/`, sauf `doc_stage_image`
  (`sources/images/`) et `mail_export_attachment` (pièce jointe demandée).
- Aucun outil ne télécharge le web : c'est le rôle des serveurs `scix`,
  `papers` et `zotero` ([Sources externes](10-sources-externes.md)).

## Les autres serveurs MCP

| Serveur | Fichier | Rôle | Par défaut |
|---|---|---|---|
| `memoire` | `mcp/agent_lab_memory.py` | Mémoire personnelle, 7 outils | allumé ; outils en `ask` (Eliza, Chef) |
| `scix` | `scripts/launch_scix.py` | Catalogue SciX / NASA ADS | refusé sauf `LAB_WEB=1` |
| `papers` | `scripts/launch_papers.py` | arXiv, OpenAlex, Crossref, HAL | refusé sauf `LAB_WEB=1` |
| `zotero` | `scripts/launch_zotero.py` | Bibliothèque Zotero locale | absent sauf `LAB_WEB=1`, puis `enabled: false` |

## Si le serveur ne répond pas

`doctor.py` d'abord ; scripts de repli en ligne de commande :
[reference.md](../reference.md#cli-de-repli) et [depannage.md](../depannage.md#repli-mcp-down).
