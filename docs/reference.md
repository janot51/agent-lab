# Référence

Pour qui : tu cherches un nom de tool, une variable, un code de sortie, un
format JSON. Comportement détaillé : [extraction.md](extraction.md).
Permissions : [harness.md](harness.md).

## Tools MCP `lab`

Tous : `case_dir` optionnel, défaut = CWD du serveur = racine du workspace.

| Tool | Arguments | Fait |
|---|---|---|
| `case_init` | `case_name?` | Crée `sources/ sources/images/ extracts/ output/ analysis/`, pose `AGENTS.md` et `NOTES.md` s'ils manquent. Ne déplace rien. S'il nomme des binaires à la racine, attendre le mot `rangé` avant `doc_inventory` |
| `doc_inventory` | `subdir?` défaut `sources` | Comptages réels O(1) : pages / feuilles / diapos, `NEEDS_OCR`. État `A EXTRAIRE`, `DEJA EXTRAIT` ou `PERIME` (sha256 source ≠ meta). Un fichier muet au-delà de 20 s est `LOURD` : le lot continue, pas d'extraction groupée. `sources/` vide et fichiers à la racine : attendre `rangé`, ne pas relancer. Ligne « Encore a la racine » : hors inventaire. N'extrait pas |
| `doc_extract` | `subdir?`, `file?` (`sources/a.pdf` ou nom seul dans `subdir`), `layout=auto\|on\|off`, `force?`, `vlm=off\|auto`, `vlm_verify?`, `vlm_max_pages=20`, `section?`, `allow_heavy?` | Miroir Markdown + `.meta.json`. Si le `.md` existe, le lire, sauf inventaire `PERIME` : `force=true` sur ce seul fichier. Sans `force`, des octets inchangés ne sont pas réécrits, même si `layout` ou `vlm` changent. `force` ne répare pas un chemin faux. Plafond 180 s par fichier : au-delà, statut `heavy`, le lot continue. `allow_heavy=true` retire ce plafond, seulement après un oui, sur ce fichier. Réécrit `extracts/_quality.json` à chaque passe, y compris si le fichier est inchangé. `section` lit le TOC du meta et nomme les pages couvertes ; ça ne découpe pas l'extrait |
| `doc_extract_annot` | `subdir?`, `file` (`sources/a.pdf` ou nom seul), `force?` | Annotations Acrobat vers `extracts/<même chemin>.annot.md` + `.annot.meta.json`. Ne réécrit pas le `.pdf.md` des pages. Seulement si on demande les commentaires. Idempotent sur le sha256 de la source. Revue, rien n'est tranché. Citation `[extracts/….annot.md]` sans `#page` et sans `#annot`. Un nombre collé à ce lien est un avertissement `ANNOT`, pas une mesure |
| `doc_cover` | `file` (chemin absolu d'un PDF). `case_dir` est ignoré | Texte des pages 1 et 2, moteur natif. Dans ou hors affaire. Rien n'est écrit : pas de `sources/`, pas d'`extracts/`, pas de miroir, pas d'ancre `#page`, pas de `method`. Une page sans texte natif est signalée. Un PDF d'une page indique que la page 2 est absente. Le titre et le n° de révision se relèvent dans ce texte |
| `doc_stage_image` | `dest` (`sources/images/nom.png` ou nom seul), `kind?` (`original` \| `excerpt`), `from_file?`, `from_page?`, `from_figure?`, `src_path?`, `force?` | Pose dans `sources/images/` la dernière image collée dans le chat Kilo (`kilo.db`) et écrit `<nom>.png.meta.json`. `kind=excerpt` exige `from_file` vers un binaire déjà sous `sources/`. Sans `kind`, sidecar `unspecified` (le PNG est quand même écrit). Un second appel `dest`+`kind` met à jour le sidecar sans relire `kilo.db`. Rend `markdown` (`sources/images/…` pour `NOTES.md`), `markdown_from_output` (`../sources/images/…` pour `output/`) et `provenance_line`. `src_path` seulement si le fichier est déjà sur disque. Pas de base64 |
| `doc_render_pages` | `file` (`sources/a.pdf` ou nom seul), `pages?` (index de feuille PDF : `4` ou `3-5,8`) **ou** `figure?` (légende : `2`, `Fig. 2`, `tableau 3`), `dpi?` (200), `force?` | Rasterise vers `extracts/<pdf>.pN.png`. Un PNG déjà là, PDF pas plus récent, est réutilisé : pas de second appel, `dpi` ne l'écrase pas. `force` seulement si l'utilisateur demande de remplacer. `pages` n'est **pas** un numéro de figure : « figure 2 » → `figure='2'`. Pas `all`, pas un PDF entier. N'écrit pas `extracts/*.pdf.md`. `markdown` pour `NOTES.md`, `markdown_from_output` (`../extracts/…`) pour `output/` |
| `doc_write_docx` | `out_path`, `markdown?` (texte validé) ou `markdown_path?` sous `output/` | Word. Un brouillon dans `extracts/` est refusé |
| `doc_write_xlsx` | `data_path`, `out_path`, `sheet?` | Classeur depuis JSON ou CSV. Nombres en texte (`"0,185"`) recoercés |
| `doc_write_pdf` | `markdown_path`, `out_path`, `title?`, `strip_anchors?` | PDF local |
| `case_lint` | `strict?` | Hygiène. Code 0 = propre (avertissements possibles hors `--strict`) |
| `doc_check_citations` | `file` (`output/note.md` ou `NOTES.md`) | Lecture seule. Chaque nombre collé à `extracts/….md#page:N` (ou `../extracts/…`, ou `sources/….pdf#page:N`) doit être sur cette page. Un espace dans le chemin n'est reconnu qu'entre crochets `[…#page:N]`. `612` là où la page porte `0,612` est `ABSENT`. Une ancre `extracts/mail/….md#mail` est un avertissement `MAIL`. Une citation `analysis/<script>.py#calcul` ou `../analysis/<script>.py#calcul` est un avertissement `CALCUL` : le script doit exister, le nombre n'est pas relu sur une page. Une couche `conclusion` est un avertissement `CONCLUSION`. Conversion SI après la citation, non reconfrontée. `[Wn]` est un avertissement `WEB` ; `[MODÈLE]` / `[MODELE]` est `MODELE`. `WEB_REF` signale une section `## References externes` incohérente. `A_CONFIRMER`, `WIKI`, `MAIL`, `ANNOT`, `CALCUL`, `WEB`, `MODELE` et `CONCLUSION` n'échouent pas le code seuls ; `WEB_REF` avec `FICHIER`, `PAGE`, `ABSENT` ou `SANS_CITATION` impose de reprendre. N'écrit pas. Jamais lancé automatiquement. |
| `doc_open_source` | `cite`, `case_dir?` | Ouvre le PDF derrière une citation à la page citée. SumatraPDF `-reuse-instance -page N` en priorité, sinon Acrobat `/n /A page=N`, sinon lecteur par défaut (page 1). Une citation `.docx` `.xlsx` `.pptx` (et variantes `.doc` `.xls` `.ppt`) ouvre le fichier, sans page. Les liens GoToR des PDF livrables restent réservés aux PDF. Résolution `meta.source`, miroir `extracts/` → `sources/`, puis `canonical_path` pour `extracts/projet/`. Refus hors affaire ou projet. Ne lit pas les octets du fichier |
| `note_map.py` (CLI / extension VS Code) | `--file output/<note>.md`, `--root`, `--json` | Carte JSON déterministe : sections, paragraphes, listes, lignes de tableau, citations PDF et héritage depuis le dernier paragraphe cité de la section. Agrégats par section : comptage des citations **non héritées** uniquement. `warn: sans_citation` si contenu sans source. Codes `0` ok, `2` hors `output/*.md`, `3` absent. Rendu interactif : extension `agent-lab.cite` commande `agentlab.noteMap` |
| `cite_render.py` (CLI / extension VS Code) | `--file output/<note>.md`, `--root`, `--json` | Plan de rendu des citations pour l’export : numéros `[n p.N]`, extraits, tableau Sources. Même périmètre que `note_map.py` pour le fichier. Codes `0` ok, `2` usage, `3` absent. |
| `carte_fts` | `query`, `limit?` (défaut 8), `case_dir?` | FTS5 SQLite sur les `extracts/**/*.md` déjà produits, une ligne par ancre `<!-- page:N`. Requête entre guillemets = identifiant exact d'abord, sinon `bm25`. Hit `method:vlm` marqué « à confirmer ». Liste entière dans le chat |
| `case_digest` | `kind`, `files?`, `case_dir?` | `suggest` : fin de `/ingest` ; `tableau` : écrit TABLEAU.md ; `reprise` : liste, choix (`--select` unique écrit `output/reprise/<nom>.palier` ; dans la même session un message utilisateur l'aligne aussi), `verifier:<nom>` (lecture seule) ou `noter:<nom> <point>` (case « En attente » de `output/reprise/<nom>.md`, via `reprise.py --noter`). |
| `wiki_search` | `query`, `space?` (allowlist, défaut `ATHENA-XIFU`), `limit?` (défaut 8, max 25) | Hits **sans corps** : titre en lien markdown `[titre](url)`, date, auteur, noms de PJ. Restituer la liste entière. Lecture seule |
| `wiki_get` | `page_id` (id ou URL), `max_chars?` (4000) | Corps tronqué si la page n'est pas ancrée. Si `extracts/wiki/` l'a déjà, chemin local, sans appel Confluence |
| `wiki_stage` | `page_id` | `extracts/wiki/<espace>/<id>_<slug>.md` + journal `_index.json`. Déjà ancrée : chemin local, sans retélécharger |
| `wiki_unstage` | `page_id` | Retire le `.md` et la ligne du journal. Pas d'appel Confluence. Fichier déjà absent : la ligne part quand même. Citations dans `NOTES.md`, `output/`, `analysis/` listées, non réécrites |
| `mail_search` | `query?`, `sender?`, `after?`, `before?`, `limit?` (défaut 8, max 25), `scope?` (`recent` défaut, ou `all`), `year?` (`YYYY`) | Hits des PST à jour dans la portée, sans corps complet : sujet en lien markdown vers un aperçu `.txt`. Le href est un chemin relatif `extracts/mail/_preview/<id>.txt`, sans scheme et sans lecteur. Kilo ouvre ce `.txt` au clic. Ce n'est pas un ancrage : pas de ligne dans `_index.json`. id, date, expéditeur, nom du PST, noms de PJ, extrait d'une ligne. La liste se colle telle quelle dans le chat, avec la ligne qui nomme les fichiers interrogés. `scope=recent` : `Courrier-recent.pst`, `Archive` de l'année civile Europe/Paris, `Archive` de l'année précédente. `year` : `Archive_YYYY.pst`, et `Courrier-recent.pst` si c'est l'année en cours. `scope=all` : toute l'allowlist. Un PST périmé dans la portée est nommé, et ses hits SQLite restent dans le résultat. Un index absent est exclu. Un PST hors portée n'est pas un fichier en retard. `sender` est une sous-chaîne. `after` / `before` : instant UTC, ou jour civil `YYYY-MM-DD` en Europe/Paris. Pas de réseau |
| `mail_get` | `id`, `max_chars?` (4000) | Corps tronqué, lu dans SQLite. Déjà ancré : le chemin local est indiqué. Un PST périmé ajoute un avertissement, il ne bloque pas |
| `mail_stage` | `id`, `layer` (`memoire` \| `piece`) | `extracts/mail/<date>_<slug>.md` + journal `_index.json`. Plafond 100. Déjà ancré : chemin local, sans relire le PST. Un PST périmé ajoute un avertissement, il ne bloque pas |
| `mail_unstage` | `id` | Retire le `.md`, la ligne du journal, les PJ exportées sous `sources/` et leur miroir `extracts/` (`.md`, `.meta.json`, PNG de pages). Une PJ aussi liée à un autre mail reste. N'ouvre pas le PST. Citations listées, non réécrites |
| `mail_export_attachment` | `id`, `name` | Copie une PJ d'un mail déjà ancré vers `sources/` et ajoute `fichier: sources/…` dans l'extrait. Refus si le message n'est pas stagé, ou si son PST est périmé |
| `carte_search` | `query`, `focus?` (`sujet` \| `activite` \| `pilotage`) | Hits **sans corps**, 8 par rôle. Référence en tête. `output` et `NOTES.md` d'une autre affaire : conclusion datée. Pas d'embeddings. Liste à coller dans le chat. `carte_get` / `carte_stage` seulement après un choix |
| `carte_get` | `path` | Aperçu borné et nombre de pages ou de feuilles. Pas de copie. Un dossier : des noms |
| `carte_stage` | `path`, `pages?` | Instantané dans `extracts/projet/` + journal `_index.json`. Canonique intact. Au-delà de 8 pages, feuilles ou diapos, `pages` est obligatoire (`1` ou `3-5,8`), plafond 8. `pages=all` après un oui « ancre tout » : le fichier entier, un seul appel, y compris un PDF long. Le plafond de 180 s vaut pour un lot, pas pour ce fichier. `1-87` est refusé. Un second appel remplace l'instantané. Déjà ancré, même sha, mêmes pages : chemin local, sans réextraire |
| `carte_unstage` | `path` | Retire l'instantané et la ligne du journal. Pas d'écriture sur le canonique. Citations listées, non réécrites |
| `carte_report` | `target`, `sentence` | Append en bas du `NOTES.md` d'un sujet. Second oui. Refus sur la référence, une activité, le pilotage |

Il n'y a pas de tool `doc_to_pdf` ni `case_scaffold` ni `wiki_create` : les noms stables sont
ceux du tableau.

## Tools MCP `scix` et `papers`

Deux processus locaux, déclarés dans `config/kilo.base.jsonc`, installés par
`install.ps1 -InstallWeb`. Avec `LAB_WEB=0` (défaut), `detect_kilo.py` les met
en `deny`. Avec `LAB_WEB=1`, `chef` et `eliza` ont `ask` sur les noms du
tableau ; `qa`, `ingest`, `deliver`, `lint`, `vision` et `grok` restent en
`deny`. Comportement et choix du catalogue : [usage.md](usage.md) (Recherche
externe).

### `scix`

SciX (Science Explorer), catalogue bibliographique de la NASA qui prolonge
l'Astrophysics Data System. Lancement : `scripts/launch_scix.py`, qui exécute
`node` sur `node_modules-web/node_modules/scix-mcp/build/index.js` (paquet
1.1.0) après avoir ajouté les racines du magasin Windows. Jeton
`{env:SCIX_API_TOKEN}`, variable Windows, jamais dans le dépôt.

| Tool Kilo | Fait |
|---|---|
| `scix_search` | Recherche dans l'index. Syntaxe Solr : auteur, titre, année, mots du résumé |
| `scix_get_paper` | Fiche d'une notice, par bibcode, DOI ou identifiant arXiv |
| `scix_get_citations` | Articles qui citent cette notice |
| `scix_get_references` | Articles cités par cette notice |
| `scix_export` | La même notice en BibTeX, RIS, ou un autre format du paquet |
| `scix_health_check` | Le jeton est posé et l'API répond |

`scix_*` est `deny` et s'applique à tout autre nom du paquet (bibliothèques
personnelles, métriques).

### `papers`

Paquet `paper-search-mcp` 0.1.4, venv isolé `.venv-web` (MCP 1.x, incompatible
avec le venv principal). Lancement : `scripts/launch_papers.py` avec le
Python de `.venv-web`. Le script ajoute les racines Windows au bundle
`certifi` avant d'importer le serveur.

| Tool Kilo | Catalogue | Fait |
|---|---|---|
| `papers_search_arxiv` | arXiv | Préprint : titre, auteurs, résumé, identifiant. Chaque mot est exigé. L'appel part vers `https://export.arxiv.org/api/query` avec un agent de navigateur, le filtre refusant celui du paquet |
| `papers_search_openalex` | OpenAlex | Notices toutes disciplines, pertinence dans les six dernières années. Un sigle de deux à cinq lettres est mis entre guillemets. Pas le fond ancien, pas de PDF |
| `papers_search_crossref` | Crossref | Métadonnées de la version publiée, recherche dans le titre, ordre du catalogue |
| `papers_get_crossref_paper_by_doi` | Crossref | Une notice à partir d'un DOI déjà connu |
| `papers_search_hal` | HAL | Archive ouverte française (CCSD / CNRS). Tous les mots sont exigés |

Refusés pour toute valeur de `LAB_WEB` : `papers_*`, `papers_download_*`,
`papers_read_*`, `papers_download_scihub`, `papers_download_with_fallback`.
PubMed, bioRxiv, Semantic Scholar et le téléchargement de PDF restent donc
fermés, même si le paquet les contient.

## Serveur MCP `zotero` (local)

Déclaré par `detect_kilo.py` quand `LAB_WEB=1`, installé dans `.venv-zotero`
via `install.ps1 -InstallWeb` (`requirements-zotero.lock.txt`). Le serveur est
déclaré `enabled: false` : les outils ne partent pas dans le préfixe tant
qu'on ne l'allume pas dans Kilo. Après l'avoir allumé, ouvrir une **nouvelle
session** (changer le catalogue en cours de fil casse le cache de préfixe).
`--apply` remet `enabled` à `false`. Lancement :
`scripts/launch_zotero.py` avec le Python de `.venv-zotero`. Le script ajoute
les racines Windows au bundle `certifi` avant d'importer le serveur. Avec
`LAB_WEB=0`, le serveur est absent et tous les outils `zotero_*` sont en `deny`.
Avec `LAB_WEB=1`, `chef` et `eliza` ont `allow` sur **16** lectures
(recherche, collections, métadonnées, notes, annotations, texte complet,
pages PDF) et `ask` sur **16** écritures : créer, éditer, supprimer
(`create_collection`, `add_item`, `attach_file`, `find_file`, `authorize_local_writes`,
`delete_item`, `update_item`, collections, notes, annotations,
`batch_update`). **3** outils restent en `deny` : `write_capabilities`,
`export_bibliography`, `synthesize_annotations`. Les autres agents
restent en `deny`. `delete_item` met l'item ou la pièce
jointe à la corbeille ; vider la corbeille se fait dans Zotero.
Le lien fichier est `attach_file` avec `link_mode=linked` et un chemin.
Un enfant « Lien Web » (`linked_url`) est `attach_file` avec `url=` http(s)
et `link_mode=linked` : le lanceur `scripts/zotero_linked_url.py` l'accepte,
sans télécharger. Le paquet seul exigeait `file_path` et refusait `url`.
`zotero_find_file` demande à Zotero de télécharger le PDF d'une fiche qui
a un DOI. Le client HTTP du MCP ne va pas chercher l'URL de l'éditeur.
`add_item(source_type=file)` copie le PDF (`imported_file`). Le skill
`biblio` impose une fiche en CSL JSON ou BibTeX (`attach_mode=none`), puis
le lien, et un appel approuvé à la fois.
`authorize_local_writes` ouvre une boîte dans Zotero. Lecture des ressources
MCP (`mcp:zotero:…`) refusée via `read` (`mcp:*` en `deny` juste après `*`).
Aucune clé API Zotero ni WebDAV : mode local 127.0.0.1:23119 uniquement. Le
contenu lu (notes, PDF) part vers le fournisseur LLM configuré (Albert ou
Sidonie). Les lectures partent sans carte. Chaque écriture attend l'accord.
Les commandes
`zotero:zotero_*` du menu `/` ne sont pas des raccourcis supportés.
Doctor : `python doctor.py` (ligne Zotero, handshake 35 outils si Zotero est ouvert).
`WEB_REF` signale aussi une définition `Wn` à **URL locale** ou **URL invalide**
dans `## References externes`.

## Commandes `/`

Déclarées dans `config/kilo.base.jsonc`, injectées par `--apply`.

| Commande | Agent | Effet |
|---|---|---|
| `/intake` | `chef` | Normaliser + inventorier, **sans** extraire. Fichiers à la racine : s'arrêter jusqu'au mot `rangé`, ne rien déplacer |
| `/ingest` | `ingest` | Extraire `sources/` → `extracts/` |
| `/qa` | `qa` | Contrôle factuel. `$ARGUMENTS` = chemin `output/*.md` ou `NOTES.md` (texte collé : la grille seule, sans contrôle mécanique) |
| `/deliver` | `deliver` | Livrable dans `output/`, `$ARGUMENTS` = consigne |
| `/reprendre` | `eliza` | Reprise via `case_digest(kind="reprise")` : liste, choix utilisateur, puis NOTES → reprise → livrable ; `$ARGUMENTS` = nom partiel ou `liste` |
| `/noter` | `eliza` | `case_digest(kind="reprise", files="noter:…")` : consigne un point sous « En attente : » de la reprise, sans le traiter ni toucher au livrable ; `$ARGUMENTS` = `<nom> <point>` ; sans nom valide, liste les notes |
| `/retour` | `eliza` | Dépose une demande d'amélioration dans `demandes/` via le skill `harness-demande`, puis s'arrête. N'édite pas le harnais |
| `/biblio` | `eliza` | `LAB_WEB=1` : bibliothèque Zotero d'abord, puis web (skill `biblio`). Écriture : collection, fiche CSL ou BibTeX, lien fichier, corbeille d'un item ou d'une pièce jointe, un ask par appel. URLs en clair, `[Wn]` + `## References externes` (DOI/https, `zotero://select/…`, date). Pas une preuve extract. `$ARGUMENTS` = consigne |
| `/tableau` | `chef` | Tableau de bord projet (`TABLEAU.md`), `$ARGUMENTS` = consigne |
| `/lint` | `lint` | `case_lint` seul (Flash), verdict non adouci |
| `/stage-image` | `chef` | Dernière image du chat → `sources/images/` + sidecar de provenance, `sources/images/…` dans `NOTES.md`, `../sources/images/…` dans `output/`. `$ARGUMENTS` = nom de fichier. Dire originale vs extrait d'un binaire de `sources/` |
| `/render-pages` | `chef` | Page PDF **ou** figure → PNG dans `extracts/`, `../extracts/…` dans `output/`. `$ARGUMENTS` = fichier + page **ou** légende. « figure 2 » n'est pas la page 2. La description vient ensuite (`task` agent `vision`, ou `/vision`) |
| `/wiki` | `chef` | Chercher dans Confluence ATHENA-XIFU. Liste complète dans le message de chat, titres en liens markdown. Le choix est une réponse dans le chat. `wiki_get` / `wiki_stage` seulement après ton choix. `wiki_unstage` seulement après un oui |
| `/mail` | `chef` | Chercher dans les PST locaux. Défaut `scope=recent` : `Courrier-recent.pst`, archive de l'année en cours, archive de l'année précédente. Une année nommée passe `year`. `scope=all` seulement sur demande de toutes les archives. Consigne personne + jour + sujet : un seul hit est lu avec `mail_get`, ancré seulement après un oui. Plusieurs hits : liste, pas de lecture. Question ouverte : lecture après choix, ancrage après un oui. Aucun hit : la portée est nommée, elle n'est pas élargie. `mail_unstage` seulement après un oui : l'extrait, le journal, les PJ exportées |
| `/carte` | `chef` | Chercher dans la carte du projet (`projet.json` au-dessus de l'affaire). Liste complète dans le chat. `carte_get` / `carte_stage` seulement après un choix. Au-delà de 8 pages, `pages` est obligatoire. `pages=all` seulement après « ancre tout », y compris un PDF long : le plafond de 180 s vaut pour un lot. Canonique en lecture seule. `carte_report` seulement après un second oui |
| `/cherche` | `chef` | Recherche FTS5 dans les extraits de l'affaire (`carte_fts`). Guillemets pour un identifiant exact. Liste complète dans le chat |
| `/vision` | `vision` | Décrire l'image **déjà jointe à ce chat** (`@`) ou le PNG cité dans `$ARGUMENTS`. Agent `mode: all`, pas de `subtask`. Le modèle est celui de `agents/vision.md` (`albert/gemma-4-31b-it`). `--apply` **écrase** une ancienne commande `/vision` qui n'avait que `model` |

## Skills

| Skill | Déclenchée par |
|---|---|
| `case-intake` | « nouvelle affaire », « inventaire », `/intake`. Pas une salutation, même avec un PDF à la racine. « sauvegarde cette image » |
| `doc-read` | « lis ce PDF », extensions binaires, `read_file` qui a renvoyé du bruit |
| `doc-write` | « sors un Word », « génère un Excel », « exporte en PDF », « brouillon long », « output/reprise/ », « une section par tour » |
| `lab-qa` | « que disent les sources », « contradiction », « compare » |
| `wiki` | « cherche dans Confluence », « ATHENA-XIFU », « wiki CNES », « quelle procédure » |
| `mail` | « mail », « PST », « Outlook », « analyser le mail de Pierre », « carte EP » |
| `carte` | « cherche dans le projet », « carte du projet », « spec hors dossier », « campagne d'essais » |
| `biblio` | « cherche sur le web », « bibliographie », « SciX (NASA ADS) », « preprint », « /biblio », sources `[Wn]` |
| `vision` | « décris cette image », « analyse le schéma », capture / figure / screenshot, « vision », DeepSeek sans vision. Corps : `doc_describe_image(file=chemin)`, prompt figé. `task` agent `vision` est refusé. Repli : `/vision` dans le même chat |
| `harness-demande` | Outil manquant, permission qui bloque le bon geste, « retour d'expérience », `/retour`. Écrit seulement `demandes/*.md` |

Le routeur ne lit que le `description` du frontmatter tant que la skill n'est
pas chargée. Ne pas l'adoucir.

## Variables d'environnement

| Variable | Rôle | Lue par |
|---|---|---|
| `AGENT_LAB_HOME` | Racine de la toolbox | installeur (setx), MCP `environment`, scripts de repli |
| `LAB_GATEWAY_URL` | Base OpenAI-compatible, ex. `https://host/v1` | `detect_kilo --apply` → `provider.sidonie.options.baseURL` si placeholder (sinon kilo gagne) ; `extract.py` VLM (env puis `.env`), `doc_describe_image` (ID nu) |
| `LAB_LLM_API_KEY` | Clé Sidonie | idem |
| `LAB_ALBERT_URL` | Base OpenAI-compatible Albert, ex. `https://host/v1` | `detect_kilo --apply` → `provider.albert.options.baseURL` si placeholder ou seed Kilo ; une URL perso dans `kilo.jsonc` gagne |
| `ALBERT_API_KEY` | Clé Albert (variable Windows, jamais dans le dépôt) | Kilo via `{env:ALBERT_API_KEY}`, `doc_describe_image` pour un ID `albert/…` |
| `LAB_MODEL_VISION` | Model ID multimodal pour les pages scannées (tier VLM) | `extract.py` (env puis `.env`) |
| `MODEL_FLASH` | ID Flash catalogue `sidonie` | `detect_kilo` → catalogue `sidonie` |
| `MODEL_QWEN` | ID Qwen sans thinking catalogue `sidonie` | idem |
| `MODEL_QWEN_THINK` | ID Qwen avec thinking catalogue `sidonie` | idem |
| `MODEL_VISION` | ID pour `doc_describe_image` | `describe_image.py`. Le modèle de l'agent `vision` est dans `agents/vision.md` |
| `CONFLUENCE_USER` / `CONFLUENCE_TOKEN` | Compte personnel, lecture seule | `wiki.py` (env puis `.env`) |
| `CONFLUENCE_BASE_URL` | Défaut `https://confluence.cnes.fr` | `wiki.py` |
| `CONFLUENCE_SPACES` | Allowlist, défaut `ATHENA-XIFU` | `wiki.py` refuse tout autre espace |
| `CONFLUENCE_VERIFY_SSL` | Défaut `false` (instance CNES) | `wiki.py` |
| `MAIL_PST` | Au plus 16 chemins de PST, séparés par `;` | `mail.py` (env puis `.env`). Hors liste : refus. Noms de portée : `Archive_YYYY.pst`, `Courrier-recent.pst`. `mail.py index` ne relit un fichier que si sa taille ou sa date a changé |
| `MAIL_INDEX_DIR` | Dossier de l'index. Défaut `%LOCALAPPDATA%\agent-lab\mail-index` | `mail.py` |
| `LAB_WEB` | `0` (défaut) : `websearch`, `webfetch`, `scix_*`, `papers_*` et serveur `zotero` absents, tout `zotero_*` en `deny`. `1` : `ask` sur scix et papers. Zotero : 16 lectures en `allow`, 16 écritures en `ask`, 3 en `deny` | `detect_kilo.py` au `--apply` |
| `SCIX_API_TOKEN` | Jeton API SciX / NASA ADS. Variable Windows, jamais dans le dépôt | MCP `scix`, via `{env:SCIX_API_TOKEN}` |
| `KILO_WEBSEARCH_PROVIDER` | Provider de `websearch`. `exa` quand `LAB_WEB=1` (`doctor.py` le vérifie) | Kilo |

`.env` : mémo + source pour `detect_kilo.py`. Exception : `wiki.py` et `mail.py`
relisent `.env` à chaque appel, pour ne jamais cuire un secret ni un chemin de
boîte dans `kilo.jsonc`. Détail :
[install.md](install.md).

## JSON d'un classeur

```json
{
  "sheets": [
    {
      "name": "responsivite",
      "header": ["Lambda (nm)", "R (A/W)"],
      "rows": [[405, 0.185], [532, "0,268"]],
      "widths": [14, 12],
      "number_formats": {"B": "0.000"},
      "freeze": "A2"
    }
  ]
}
```

Une liste JSON nue, ou une liste d'objets, devient une feuille. `"1 064"`
devient `1064`.

## Markdown reconnu en écriture

Titres `#`–`######`, paragraphes, listes, tableaux `|…|`, blocs de code,
citations `>`, règles `---`, images `![alt](chemin)`, gras / italique / `code` /
`[lien](url)`. Un `![…](sources/…)` dans `output/*.md` est résolu depuis la
racine de l'affaire. Les symboles LaTeX simples (`$\rightarrow$`, `$120\ \Omega$`)
sont aplatis en Unicode à l'export, hors blocs de code. Les `$$…$$` (et les
`$…$` qui contiennent `\frac`, `\sum`, `\sqrt`) sont rasterisés par matplotlib
mathtext en PNG embarqués ; le `.md` n'est pas réécrit. Les fences `mermaid`
sont rasterisés de la même façon (Playwright + `mermaid.min.js` vendorié,
Edge / Chrome / Chromium local). Un diagramme illisible reste du texte
monospace, l'export continue. Les ancres `<!-- page:N method:… -->` deviennent une marque
de provenance discrète, ou disparaissent avec `strip_anchors=true` (livrable
externe).

Si le Markdown commence par un `#`, ne pas passer `title=` : le titre serait
dupliqué (`--title ignore` sur stderr).

## CLI de repli

Ingest appelle `doc_extract` et peut lancer `extract.py` une fois si le MCP
est hors service. Deliver appelle `doc_write_docx`, `doc_write_xlsx` ou
`doc_write_pdf` et peut lancer `write_office.py` de la même façon. Les autres
lignes sont pour Vivian. PowerShell, depuis la racine de l'affaire :

```powershell
$py = "$env:AGENT_LAB_HOME\.venv\Scripts\python.exe"
& $py "$env:AGENT_LAB_HOME\scripts\extract.py" --in sources --out extracts --root .
& $py "$env:AGENT_LAB_HOME\scripts\extract.py" --inventory-only --in sources --json-report -
& $py "$env:AGENT_LAB_HOME\scripts\extract.py" --file sources/a.pdf --in sources --out extracts --root . --force
& $py "$env:AGENT_LAB_HOME\scripts\extract.py" --layout on --vlm auto --vlm-verify --vlm-max-pages 20
& $py "$env:AGENT_LAB_HOME\scripts\stage_image.py" --dest sources/images/schema.png --root .
& $py "$env:AGENT_LAB_HOME\scripts\stage_image.py" --dest schema.png --kind excerpt --from-file sources/spec.pdf --from-page 7 --from-figure 2 --root .
& $py "$env:AGENT_LAB_HOME\scripts\render_pages.py" --file sources/spec.pdf --pages 4 --root .
& $py "$env:AGENT_LAB_HOME\scripts\render_pages.py" --file sources/spec.pdf --figure 2 --root .
& $py "$env:AGENT_LAB_HOME\scripts\write_office.py" docx --in pv.md --out output/pv.docx
& $py "$env:AGENT_LAB_HOME\scripts\write_office.py" docx --in pv.md --out output/pv.docx --cite-style chemin
& $py "$env:AGENT_LAB_HOME\scripts\write_office.py" xlsx --in data.json --out output/data.xlsx
& $py "$env:AGENT_LAB_HOME\scripts\write_office.py" pdf --in pv.md --out output/pv.pdf
& $py "$env:AGENT_LAB_HOME\scripts\write_office.py" pdf --in pv.md --out output/pv.pdf --cite-style chemin
& $py "$env:AGENT_LAB_HOME\scripts\case_lint.py"
& $py "$env:AGENT_LAB_HOME\scripts\case_lint.py" --strict --json
& $py "$env:AGENT_LAB_HOME\scripts\wiki.py" diagnose
& $py "$env:AGENT_LAB_HOME\scripts\wiki.py" search --query "qualification"
& $py "$env:AGENT_LAB_HOME\scripts\wiki.py" get --page-id 123
& $py "$env:AGENT_LAB_HOME\scripts\wiki.py" stage --page-id 123 --root .
& $py "$env:AGENT_LAB_HOME\doctor.py"
& $py "$env:AGENT_LAB_HOME\config\detect_kilo.py" --build
& $py "$env:AGENT_LAB_HOME\config\detect_kilo.py" --apply
```

## Codes de sortie

`extract.py` : `0` succès, `1` partiel, `2` usage, `3` aucune source, `4` dépendance.

`write_office.py` : `0` succès, `2` usage, `4` dépendance, `5` entrée invalide,
`6` écriture impossible. Option `--cite-style numero` (défaut) ou `chemin` sur
`docx` et `pdf`.

`cite_render.py` : `0` ok, `2` usage, `3` absent.

Écart de numérotation (aperçu Markdown VS Code, lot 5b) : une citation dans du
code inline, un bloc indenté ou un commentaire HTML est comptée par
`cite_render.py` mais n’est pas cliquable dans l’aperçu VS Code. Dans le **DOCX**
exporté, elle est rendue en `[n p.N]` cliquable avec infobulle.

`case_lint.py` : `0` propre, `1` violation, `2` usage, `3` pas une affaire.

`stage_image.py` : `0` ok (ou déjà présent, même empreinte), `2` dest invalide
ou provenance (`kind=excerpt` sans `from_file`), `3` aucune image dans le chat
de l'affaire, `4` `kilo.db` introuvable, `5` dest existe avec un autre contenu,
`6` hors `sources/` ou trop lourd.

`render_pages.py` : `0` ok (ou PNG déjà présent, non réécrit), `2` usage (`pages`
et `figure` manquants, `all`/`*`, légende introuvable ou ambiguë, pas un PDF,
hors `sources/`), `3` fichier absent, `4`
dépendance, `6` pages hors bornes. Un PNG existant, PDF pas plus récent, est réutilisé.

`doctor.py` : `0` opérationnel (notes possibles), `1` au moins un contrôle critique.

`detect_kilo.py` : `0` ok, `1` dialecte indécis ou config invalide, `2` usage,
`3` rien trouvé.

## Extension VS Code agent-lab.cite

| Réglage | Défaut | Effet |
|---|---|---|
| `agentlab.home` | `AGENT_LAB_HOME` | Racine du dépôt agent-lab (scripts Python, `.venv`). |
| `agentlab.citeStyle` | `numero` | `numero` : aperçu `[n p.N]`, infobulle et tableau Sources. `chemin` : chemins complets entre crochets (comportement d’avant le lot 5b). |
| `agentlab.citeTooltipMax` | `300` (min. 80) | Longueur maximale de l’infobulle native sur une citation dans l’aperçu. |

L’aperçu appelle `cite_render.py --file … --root … --json` (même plan que l’export).
Échec silencieux du harness : `[n p.N]` reste cliquable, titre générique.

Les numéros de l’aperçu peuvent différer de ceux du DOCX (voir l’écart de numérotation plus haut).

## Codes `case_lint`

| Code | Niveau | Signification |
|---|---|---|
| `PARSER` | violation | I/O documentaire, shell ou réseau dans un `.py` / `.ipynb`, y compris sous `analysis/` (`subprocess`, `socket`, `urllib`, `importlib`, `os.system`) |
| `HORS_COULOIR` | violation | code hors `analysis/` |
| `TOOLBOX_LOCALE` | violation | `.venv`, `requirements.txt`, `pyproject.toml`… |
| `ANALYSE_OK` | info | script numérique légitime |
| `PROVENANCE` | warning | extrait sans `produced_by`, ou image sous `sources/` sans sidecar / `kind=unspecified` / excerpt orphelin |
| `PERIME` | warning | sha256 de `sources/` différent de celui du `.meta.json`. Les extraits `wiki/` ne sont pas comparés |
| `LIEN` | warning | dans `output/` ou `analysis/`, un `](sources/` ou `](extracts/` sans `../` |
| `RANGEMENT` | warning | binaire à la racine |
| `STRUCTURE` | warning | `sources/` / `extracts/` / `output/` manquant |
| `CONTEXTE` | warning | `AGENTS.md` ou `NOTES.md` manquant |
| `NOM_SUSPECT` | warning | nom de parser sans bibliothèque de calcul |

## Contrats d'échec (texte exact attendu de l'agent)

```
OUTIL MANQUANT: <format> — <erreur> — correctif: <commande>
INGEST FAILED: <fichier> — <erreur> — correctif: <commande>
DELIVER FAILED: <format> — <erreur> — correctif: <commande>
```

Puis arrêt. Compenser en écrivant du code est un défaut, pas une solution.
