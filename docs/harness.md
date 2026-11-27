# Harness

Pour qui : tu modifies permissions, skills, agents, ou tu te demandes pourquoi
un modèle « intelligent » réécrit `parse_pdf.py`. File des évolutions
(poste, un fil, preuve) : [evolutions.md](archive/evolutions.md). Le code gagne si
cette page et [evolutions.md](archive/evolutions.md) divergent — cette page décrit
l’état **actuel** du harness, pas la cible 90 jours. Pour voir, sur une
vraie séance Kilo, si un verrou a tenu : [film.md](film.md).

## Le problème n'est pas le modèle

Un agent choisit l'outil le moins coûteux **qu'il voit**. Sans toolbox, sur un
PDF, il voit `read_file` (bruit binaire), `execute_command` et `write_file`.
La trajectoire la moins chère est d'écrire un parseur. Un script dans
`~/agent-lab/scripts/` ne corrige pas ça : il reste invisible dans le schéma
de tools, donc plus coûteux à rappeler qu'à réécrire.

Partition testable : **si un fichier serait utile dans une autre affaire, il
n'a rien à faire dans l'affaire.**

```mermaid
flowchart TB
  subgraph G[GLOBAL - git - un seul venv]
    S[skills]
    P[scripts]
    M[MCP lab]
    A[agents]
  end
  subgraph C[AFFAIRE - dossier jetable]
    SR[sources]
    EX[extracts]
    OU[output]
    AN[analysis]
  end
  G -->|tools visibles| C
```

## Skill vs MCP vs agent vs commande `/`

| Besoin | Forme | Pourquoi |
|---|---|---|
| Quand / comment | Skill (`skills/*/SKILL.md`) | Chargée à la demande sur le `description` du frontmatter |
| I/O binaire | MCP | Doit être dans le schéma de tools à chaque tour |
| Périmètre de droits + modèle | Agent (`agents/*.md`) | Un glob `deny` est un garde-fou, pas une consigne |
| Rituel qu'on ne retape pas | Commande `/` | `/intake` impose les points d'arrêt |

## Prompt toujours présent

Une consigne a un seul texte. On ne la recopie pas d'un fichier à l'autre.
Cette page gagne si un futur correctif recolle un mode d'emploi dans la carte.
Le poids mesuré de ce tableau, MCP coupés ou non, est dans [tokens.md](guide/12-budget-tokens.md).
Le 10 novembre y recadre la leçon : Zotero éteint par défaut, `lab` reste
visible, un préfixe qui bouge coûte plus qu'un préfixe un peu plus long.

| Texte | Quand Kilo l'envoie | Ce qu'il a le droit de contenir |
|---|---|---|
| Corps de `agents/*.md` | Chaque tour, priorité la plus haute | La carte : quel tool, quel skill, quel premier geste est interdit |
| `description` d'un skill | Chaque tour, quelques lignes | Le déclencheur : verbes, extensions, quand charger. Plafond Kilo : 1 024 caractères. Pas le mode d'emploi, et pas une phrase qui contredit le corps |
| Corps de `skills/*/SKILL.md` | Seulement si le modèle charge le skill | La procédure |
| `templates/AGENTS.case.md` | Chaque tour, tant que le fichier est à la racine de l'affaire | Le rangement du dossier, la confiance `method:vlm`, la phrase `OUTIL MANQUANT` |
| Champ `instructions` du MCP | Chaque tour, tant que le serveur est connecté | Un paragraphe : à quoi sert le serveur |
| `description=` d'un tool MCP | Chaque tour, dans le schéma | Contrat français : fait, voisin, discriminateur d'argument. Pas le mode d'emploi du skill |
| Texte renvoyé par un tool qui refuse | Seulement au tour de l'appel faux | Le correctif de cet argument |
| `scripts/*.py` | Jamais, tant qu'aucun tool ne les nomme | L'implémentation. Invisible pour le modèle |

Le premier geste interdit reste dans la carte, en une phrase. Le chargement
d'un skill est une décision du modèle, pas une garantie. DeepSeek et Qwen,
ceux que ce harness fait tourner, ratent ce geste si la carte est vide. Le
`deny` de permission reste le verrou : la phrase ne l'ouvre pas et ne le
remplace pas.

Sources, relues le 4 octobre 2026.

Kilo charge les skills ainsi : au démarrage, seulement le nom, la description
et le chemin ; le corps entre dans le contexte quand la description matche.
La doc le dit pour garder l'agent rapide tout en ayant le détail à la demande
([Skills](https://kilo.ai/docs/customize/skills)). Le prompt d'agent est la
source de priorité 1, toujours présente. `AGENTS.md` à la racine l'est aussi,
et Kilo demande de le garder concis. Un `AGENTS.md` de sous-dossier n'est lu
que lorsque l'agent ouvre un fichier de ce dossier
([agents.md](https://kilo.ai/docs/customize/agents-md)). Les instructions d'un
serveur MCP sont ajoutées au contexte tant que le serveur est connecté, et
Kilo dit de couper les serveurs inutiles pour raccourcir le prompt
([Using MCP](https://kilo.ai/docs/automate/mcp/using-in-kilo-code)). Le blog
Kilo du 17 juillet 2026 sépare les deux leviers : le prompt conseille, la
permission `deny` garantit. Refuser un skill n'enlève pas sa description du
prompt. Un modèle ouvert a besoin de plus de structure qu'un modèle frontier,
qui est ralenti par le même texte
([un agent par modèle](https://blog.kilo.ai/p/match-skills-to-models-with-custom)).

La spec Agent Skills, que Kilo implémente, est la même idée côté 2026 :
divulgation progressive, le plus petit ensemble de tokens utiles, pas de
copie entre le corps du skill et ses annexes
([context engineering](https://www.anthropic.com/engineering/effective-context-engineering-for-ai-agents),
[Agent Skills](https://www.anthropic.com/engineering/equipping-agents-for-the-real-world-with-agent-skills)).

Kilo ne publie pas la phrase « une consigne, un seul fichier ». Elle se déduit
du tableau de chargement ci-dessus. Le format court du champ `instructions`
MCP non plus : Kilo injecte ce champ à chaque tour et demande de réduire le
prompt, il ne fixe pas un nombre de lignes.

Décrire une image, trois pièces qui vont ensemble :

| Pièce | Rôle |
|---|---|
| Skill `vision` | Le modèle du chat tranche : Gemma / Qwen décrit ; DeepSeek appelle `doc_describe_image(file=chemin)`. `task` agent `vision` est refusé |
| Agent `vision` | Gemma (`MODEL_VISION`) décrit les pixels et nomme la zone douteuse. N'écrit pas, ne délègue pas |
| `/vision` | Même chat, image déjà jointe (`@`). `agent: vision`, pas un `{model}` seul |

Ce qui n'a pas sa place ici :

- Worktree / Agent Manager : une affaire n'a pas de branches
- Base vectorielle : non. 30–300 pages extraites tiennent en contexte.
  Au-delà d'environ 800 pages, un index **par fichier** + grep, pas Chroma.
  La carte du projet est ce catalogue : noms de dossiers, noms de fichiers,
  titres et mots des Markdown déjà extraits. La ligne affichée reste le titre.
  Une base d'embeddings répondrait
  « passage proche, n'importe quel dossier » et mélangerait spec, campagne et
  contrat. La question de la carte est « où aller voir », avec un humain qui
  coche. Le sha256 et `PERIME` portent sur un fichier, pas sur un vecteur.
- Index mail : FTS SQLite sous `%LOCALAPPDATA%`, hors affaire, sur les PST
  de `MAIL_PST`. Pas une base vectorielle. Le dossier ne reçoit que les
  messages stagés (`mail_search` / `mail_stage` → `extracts/mail/`,
  retirés par `mail_unstage`)
- Confluence comme cerveau / RAG : le wiki est une étagère (`wiki_search` /
  `wiki_get` / `wiki_stage` → `extracts/wiki/`, retirés par `wiki_unstage`). Mémoire, pas preuve.
- Carte de projet : `projet.json` au-dessus de l'affaire déclare quatre rôles.
  Ce découpage conditionne le reste. La référence (spec, ICD) est proposée
  en premier et n'est jamais écrite. Un sujet est un thème durable (dossier
  de définition et de justification) : une feuille travaillée est une affaire.
  Une activité est un événement daté (rapport d'essai) : une feuille ouverte
  est une affaire, même layout. Le pilotage (contrat, planning) ne sort que
  si la question est contractuelle. `carte_search` liste des chemins.
  `carte_stage` copie les pages lues ce jour-là dans `extracts/projet/`,
  ou le fichier entier après un oui « ancre tout » (`pages=all`), y compris
  un PDF long : le plafond de 180 s vaut pour un lot, pas pour ce fichier.
  Le canonique reste en place. `carte_report` ajoute, après un second oui,
  une phrase en bas du `NOTES.md` d'un sujet. L'activité garde le récit daté.
  Le sujet garde l'énoncé durable.
- Orchestrator Kilo déprécié, Gateway Kilo cloud, OCR SaaS

## Les verrous, du structurel au déclaratif

0. **`read: deny` sur les binaires de `sources/`** — l'agent ne reçoit plus le
   bruit qui déclenche « je vais décoder ça ». Il peut toujours *lister* les
   chemins et les passer à `doc_extract` (processus MCP, hors permissions agent).
   Les PNG, JPG et TIFF sont refusés à `chef`, `ingest`, `deliver` et `qa`
   (`**/*.png` et la même liste, **après** `*`, parce que la dernière règle
   qui matche gagne). `vision` n'a pas ce refus : son `*` rouvre la lecture.
   Le refus global est le même, pour la même raison.
1. Tools MCP visibles — l'alternative est dans le schéma
2. `edit: deny` sur `*.py` hors `analysis/`
3. `bash` : `*` est `deny`, en tête. La dernière règle qui matche gagne, donc
   les scripts `*agent-lab*…py*` sont **après** ce refus. `python analysis/*`
   n'y est pas : un script d'affaire se lance depuis le terminal. `case_lint`
   refuse dans ce script `subprocess`, `socket`, `urllib`, `importlib` et
   `os.system`. `Get-ChildItem`, `dir`, `ls` n'ont pas de carte d'approbation.
   Kilo retire aussi l'outil `edit` / `write` si la dernière règle `edit` est
   `*: deny`, et l'outil `task` si la dernière règle `task` est `*: deny`.
   Eliza et Chef ont en plus un deny scalaire sur le catalogue VS Code
   (`question`, `todowrite`, `todoread`, `suggest`, `plan_exit`, `open_plan`,
   `chart`, `goal`, `goal_report`, `agent_manager`, `agent_manager_models`,
   `cron_create`, `cron_list`, `cron_delete`, `schedule_wakeup`,
   `cancel_wakeup`). Une valeur `deny` devient la règle `*` en `deny`, et
   `resolveTools` retire l'outil du prompt. Un `allow` plus bas le ferait
   revenir. `bash` et `background_process` avaient déjà cette forme. On ne
   les recomptait pas dans ce geste.
   Sur `chef`, ces refus sont en tête : `NOTES.md`, `AGENTS.md`, `output/*.md`,
   `output/**/*.md` et `analysis/**/*.py` sont après, de même qu'`ingest`,
   `deliver` et `qa`.
   Kilo transforme chaque `*` en `.*` et compare le chemin **relatif au
   worktree**. Une affaire qui n'est pas un dépôt git a le worktree `/` :
   le chemin testé est `Users/.../affaire/output/fichier.md`, et `output/*.md`
   ne matche pas — le `*: deny` gagne, le mode Code (`*: allow`) non.
   `**/output/*.md`, `**/NOTES.md` et `**/AGENTS.md` couvrent ce chemin.
   `output/**/*.md` couvre un fichier dans un sous-dossier quand l'affaire
   est elle-même la racine git.
   `external_directory` refuse d'abord tout chemin hors du dossier ouvert,
   puis autorise le dépôt du harnais. Eliza, Chef et Grok peuvent donc le lire.
   Eliza et Chef referment l'écriture sur ce dépôt, sauf `demandes/*.md`.
   Grok referme toute l'écriture du dépôt, y compris `demandes/`.
   La carte passe par le MCP, hors de ces permissions.
4. `produced_by` dans les extraits + `case_lint.py` — preuve après coup.
   `PERIME` si le sha256 de la source ne matche plus le meta. `LIEN` si
   `output/` ou `analysis/` cite `sources/` ou `extracts/` sans `../`
5. Contrats d'échec dans les skills — « STOP et remonte », pas « accomplis »
6. Descriptions de skills en français, bourrées d'extensions et de verbes

Le verrou 0 n'est **pas exprimable** dans le dialecte Kilo hérité (`fileRegex`
contrôle l'écriture). `detect_kilo.py` l'annonce. Sur ce dialecte, s'appuyer
davantage sur `AGENTS.md` et sur [ACCEPTANCE.md](ACCEPTANCE.md) tests 1 et 5.

## Agents

Interrupteur `LAB_SINGLE_AGENT` (défaut `1`, lu par `detect_kilo.py` au `--apply`) :

| Valeur | Menu Kilo | `ingest` / `deliver` / `qa` | Commandes `/ingest`, `/deliver`, `/qa` |
|---|---|---|---|
| `1` | **Eliza**, **Chef** (démo) et **vision** | `mode: subagent`, `hidden: true` | `agent: eliza`, délégation via `task` (jamais `subtask`) |
| `0` | Tous les rôles visibles | `mode: all` | agents directs comme avant |

Dans les deux cas : agents natifs Kilo (`general`, `explore`, `ask`, `debug`, …)
en `disable: true`, y compris `code` et `build` (ancien nom de `code`) : éviter
qu’un mode code intégré repropose un parser maison (trou n°4,
[evolutions.md](archive/evolutions.md)). `default_agent` = `eliza`, `vision` reste
`mode: all`. `chef` est le doublon sans persona, même carte, pour une démo
collègue : on le sélectionne dans le menu, on ne le cache pas.

| Agent | Mode (repli `0`) | Modèle | Écrit | Exécute |
|---|---|---|---|---|
| `eliza` | primary | Albert DeepSeek V4 Flash | `NOTES.md`, `AGENTS.md`, `output/**/*.md`, `output/**/*.json`, `output/**/*.csv`, `analysis/**/*.py` | Siège quotidien. Persona. `task` vers `ingest` / `deliver` / `qa`. Image : `doc_describe_image`, pas `task` `vision` |
| `chef` | primary | Albert DeepSeek V4 Flash | idem | Doublon de démo, sans persona. Mêmes droits et même carte |
| `ingest` | all | Albert DeepSeek V4 Flash | `extracts/` seulement | `doc_extract`. Repli `extract.py` lancé une fois |
| `deliver` | all | Albert DeepSeek V4 Flash | `output/**/*.md`, `output/**/*.json`, `output/**/*.csv` (pas `extracts/**`) | `doc_write_docx` / `_xlsx` / `_pdf`. Repli `write_office.py` lancé une fois |
| `qa` | all | Albert DeepSeek V4 Flash | **rien** | **rien** |
| `vision` | all | Albert Gemma 4 31B (entrée image) | **rien** | **rien** ; lit un PNG déjà là |
| `grok` | primary | `MODEL_GROK` (`xai/…`), absent si vide | `NOTES.md`, `AGENTS.md`, `output/**/*.md`, `analysis/**/*.py`. Lit le dépôt du harnais, ne l'écrit pas | Siège d'essai dans le dossier ouvert. Pas de `task`. Mail, wiki et autres affaires refusés |

`qa` appelle d'abord `doc_check_citations` sur `output/*.md` ou `NOTES.md`, puis
instruit le reste. Il émet un bloc `### À AJOUTER DANS NOTES.md — Contradictions`.
`eliza` (ou `chef` en démo) l'écrit. Le menu Kilo affiche **Eliza** par défaut
(`options.displayName`), plus **Chef** pour une démo, pas « Plan » :
Kilo réserve la clé `plan` pour son mode natif (fichiers hors dossier) ; un libellé
Plan prête à confusion avec ce mode et avec l'ancien dialecte `Lab Plan`.
La clé `plan` est désactivée dans la config (`disable: true`).
Laisser une contradiction dans le chat est un défaut : elle meurt à la compaction.

Ne pas déléguer en subagent : l'arbitrage d'une contradiction, et la décision
de ce qui entre dans un livrable. La description d'un PNG passe par
`doc_describe_image` : le chemin, plus une question courte sans chiffre ni
liste. Le reste du prompt est figé dans `scripts/describe_image.py`.
`task` vers `vision` est refusé, parce que
le brief est du texte libre et le fils y recopie les étiquettes du père.
`general`, `code` et `explore` restent interdits.

Les modèles sont écrits dans `agents/*.md` (`23079f6`). `kilo.base.jsonc`
déclare `albert` (2 modèles, Gemma en entrée image, sans fenêtre) et
`sidonie`, tous deux dans `enabled_providers`. Le mécanisme `{{MODEL_*}}`
reste disponible ; un ID qualifié n'est pas préfixé une seconde fois.
`grok` est en plus : `MODEL_GROK` vide le désactive. Un id `xai/…` le met
au menu, sans ajouter `xai` à `enabled_providers` du dépôt.

## Demande d'amélioration

Eliza, sur une affaire, ne réécrit pas ses consignes. Si un outil manque, si
une permission bloque le bon geste, ou si on lui demande un retour, elle charge
le skill `harness-demande` et écrit un Markdown dans `demandes/` (hors git).
Le dossier de l'affaire continue avec les anciennes consignes.

Plus tard, un chat Cursor ouvert sur ce dépôt voit une fiche au démarrage :
nom du fichier et chemins visés, pas le texte de la proposition. Un fichier
déposé pendant que le chat est déjà ouvert est signalé une fois, à la fin du
tour. `/demandes` relit cette liste après un résumé de conversation. Le premier oui édite les
consignes. Le second lance `--apply` si une fiche d'agent ou `kilo.base.jsonc`
a changé, puis Kilo se ferme et se rouvre.

## Config Kilo, deux dialectes, un schéma

Le schéma officiel est figé dans `config/kilo.schema.json`
(https://app.kilo.ai/config.json). `detect_kilo.py` :

1. inspecte `~/.config/kilo`, `~/.kilo`, et le `globalStorage` VS Code
2. tranche v7 vs héritée
3. construit le bloc `agent` depuis `agents/*.md`
4. substitue chemins et Model IDs (env, puis `.env`)
5. valide hors-ligne **le patch** (les `$ref` vers models.dev sont localisés :
   un Model ID de gateway privé n'est pas une erreur)
6. avec `--apply`, sauvegarde puis fusionne. Les clés que Kilo a ajoutées
   depuis le schéma figé (`indexing`, `subagent_model`, flags `experimental`)
   sont conservées et ne bloquent plus l'écriture. Une commande perso sans
   `template` reçoit un stub `$ARGUMENTS`, et son `model` reste. `/vision`
   est une commande du patch (`agent: vision`, template, pas de `subtask`) :
   elle remplace l'ancienne commande qui n'avait que `model`. Une faute de
   forme dans le patch agent-lab, elle, reste bloquante.

Pièges de forme déjà payés :

- la clé est `agent` au singulier, un objet, pas `agents.paths`
- `mcp.<nom>.command` est un **tableau**
- les variables du MCP s'appellent `environment`, pas `env`
- `subagent_model` n'existe pas **dans notre base** : le modèle se déclare
  agent par agent. S'il est déjà dans le `kilo.jsonc` de l'utilisateur
  (Kilo plus récent), `--apply` le conserve.
- `skills.paths` est confirmé
- pas de `cwd` sur le serveur MCP : le CWD reste la racine du workspace,
  donc `case_dir` peut rester vide

Ne jamais mélanger les deux dialectes.

## Surface MCP, volontairement étroite

Trente tools au total sur `lab` (`doctor.py` vérifie la liste), dont `case_digest`.
`doc_cover` rend le texte des pages 1 et 2 d'un PDF quelconque, chemin absolu,
dans ou hors affaire. Rien n'est écrit : pas de `sources/`, pas d'`extracts/`,
pas d'ancre. Le titre et le numéro de révision se relèvent dans ce texte.
`doc_extract` reste le miroir d'affaire.
Arguments **scalaires**
seulement (les modèles open-weight se
trompent sur un `dict` inline). `case_dir` optionnel = CWD.

Pas de zoo de serveurs. MarkItDown, MinerU, OCR SaaS, vector store : non au jour 1.
Avec `LAB_WEB=1`, deux processus locaux s'ajoutent, allowlistés : `scix`
(`scix-mcp` 1.1.0, catalogue NASA SciX / ADS) et `papers`
(`paper-search-mcp` 0.1.4 dans `.venv-web` : arXiv, OpenAlex, Crossref, HAL).
Les lanceurs `scripts/launch_scix.py`, `scripts/launch_papers.py` et
`scripts/launch_zotero.py` ajoutent les racines du magasin Windows, sans
couper la vérification TLS.
Le serveur `zotero` est déclaré `enabled: false` : on l'allume dans Kilo
pour une séance biblio, puis nouvelle session. `--apply` le remet à false.
`scripts/papers_query.py` envoie en plus l'API arXiv avec un agent de
navigateur et un `all:` par mot. Il borne aussi OpenAlex à six ans et
Crossref au titre des publications.
`scripts/zotero_linked_url.py` fait accepter à `attach_file` une URL
http(s) en `link_mode=linked` (enfant « Lien Web », sans téléchargement).
`scripts/zotero_find_file.py` ajoute `zotero_find_file` : Zotero télécharge
le PDF d'une fiche qui a un DOI. Le client HTTP du MCP ne télécharge pas
les URL d'éditeurs. Sci-Hub reste refusé. Détail : [usage.md](usage.md),
outils : [reference.md](reference.md).

Le serveur est une façade : l'implémentation réelle est dans `scripts/`. Un
seul code à maintenir, deux portes (MCP et CLI de repli).

`doc_stage_image` est la huitième porte, pour un trou précis : une image collée
dans le chat Kilo n'est **pas** un fichier. Les octets sont dans `kilo.db`
(`part.type=file`, `mime=image/*`, `url=data:...`). Le modèle les voit, bash
ne les voit pas, `sources/**` est en `edit: deny`. Sans ce tool, la trajectoire
la moins chère est `Copy-Item` vers un chemin inventé, puis un faux succès.
Le défaut est `sources/images/` : un nom seul n'alourdit pas la racine de
`sources/`. Chaque PNG a un sidecar `<nom>.png.meta.json` : `kind=original`
(pièce neuve) ou `kind=excerpt` (crop d'un binaire déjà sous `sources/`,
`parent` obligatoire). Sans déclaration, `kind=unspecified` : le fichier est
écrit quand même, `case_lint` avertit, l'agent demande puis relance `dest`+`kind`
sans relire `kilo.db`. `kind=original` est refusé sur l'appel qui lit
`kilo.db` : une image collée n'est pas une pièce neuve. Pas de matching
automatique image↔PDF.

`doc_render_pages` est la neuvième : une page PDF trop large à capturer, ou une
figure dont l'utilisateur n'a pas donné la feuille. Elle rasterise vers
`extracts/<pdf>.pN.png`. Ce n'est pas un second ingest : `extracts/*.pdf.md`
reste le produit de pymupdf4llm. `pages` est un index de feuille PDF ; `figure`
localise une légende dans l'extrait ou le PDF. « Figure 2 » n'est pas la page 2 :
passer `figure='2'`, jamais `pages='2'`. `all` / `*` sont refusés. Après succès :
`NOTES.md` reçoit `extracts/…`, `output/*.md` reçoit `../extracts/…`.
`doc_render_pages` s'arrête au PNG. La description est `doc_describe_image` :
un chemin, un prompt figé, aucun texte du père. `task` agent `vision` est
refusé. Le repli, image déjà dans le chat, est `/vision` (`@`).

`case_digest` prépare les pistes de fin d'`/ingest` et `TABLEAU.md`. `TABLEAU.md` est écrit par le MCP, jamais par un agent. `doc_check_citations` est la porte de relecture mécanique. Elle n'écrit pas.
Elle vérifie que le nombre collé à `extracts/….md#page:N` est sur cette page.
`/qa` s'en sert, puis juge unités, conditions et contradictions. Le contrôle est
lancé par `/qa` ou sur demande ; il n'est jamais lancé automatiquement.
`doc_write_*` ne l'attend pas.

Le script AutoHotkey optionnel (`tools/agent-lab.ahk`) n'ajoute **aucun droit**
au harnais : il ne lit pas de PDF. Les trois gestes appellent Python
(`tools/agentlab_ahk.py`), qui réutilise `agentlab_cli.add`,
`open_source.open_citation` (SumatraPDF en priorité, sinon Acrobat) et
`agentlab_chat` — mêmes verrous que « Envoyer vers » et le clic de citation
dans VS Code.
