# Préfixe de tokens

> **Archivé le 21 novembre 2026** (refonte de la documentation). Peut être obsolète ; le code gagne. Synthèse à jour : [Budget tokens](../guide/12-budget-tokens.md).

Pour qui : un agent qui reprend le coût du premier tour Kilo, sans refaire
l'enquête. Mesure du 9 novembre 2026 au soir. Kilo 7.8.27, extension
`kilocode.kilo-code-7.8.27-win32-x64`. Agent `eliza`, fournisseur Albert,
modèle `deepseek-v4-flash`, fenêtre 120 000. Le code de Kilo gagne si cette
page diverge.

Cette page remplace, pour les chiffres, la note hypothétique
[2026-11-09-surcharge-tokens.md](2026-11-09-surcharge-tokens.md). Le tableau
« Prompt toujours présent » de [harness.md](../harness.md) dit *quand* un texte
part. Ici, *combien* il pèse. La leçon, plus bas, dit ce qu'on en a
conclu le 9 novembre, et ce qui a été retiré du prompt. Le 10 novembre
recadre cette leçon face à la synthèse bibliographique, et fige le défaut
Zotero éteint.

## Statut de chaque chiffre

Trois niveaux. Ne pas les mélanger.

| Niveau | Ce que c'est |
|---|---|
| Mesuré | Entier renvoyé par l'API, lu dans `kilo.db` (`session.tokens_input`, `tokens_output`, `tokens_cache_read`) |
| Lu | Comportement ou taille de fichier lus dans Kilo 7.8.27 ou dans ce dépôt |
| Reconstitué | Somme de textes lus, ou résidu `mesuré − textes lus`. Caractères / 4. Le corps HTTP n'a pas été capturé |

Kilo ne conserve pas le corps de la requête. Les tables `message` et `part`
ont le texte de l'utilisateur et la réponse, pas le prompt système ni les
schémas d'outils.

## Conditions de la mesure

| | |
|---|---|
| Dossier ouvert | `C:/Users/bernardv/Documents/10. CAPTEURS OPTO/R&T/tests` |
| Dépôt git | Non. Le message assistant enregistre `path.root` = `/`. Le worktree Kilo vaut alors `/` |
| Fichiers du dossier | `budget_tokens.md`, 118 octets. Pas d'`AGENTS.md`, ni dans les parents, ni dans `~/.config/kilo` |
| Phrase | `dis seulement bonjour` (21 caractères dans `part`) |
| Réponse | `Bonjour Vivian. Je suis là quand tu veux qu'on s'y mette.` (19 tokens de sortie) |
| Contexte éditeur persisté | `{ "shell": "…\\powershell.exe" }` seulement. Pas de `activeFile`, pas d'onglets |
| Mémoire du dossier | `%USERPROFILE%\.local\share\kilo\memory\tests-e828c0f8f615\state.json`, 723 octets, `"enabled": false` |
| `kilo.jsonc` utile | `web_search: true`, `shared_agent_board: false`, `indexing.enabled: false`, `experimental.agent_manager_tool: false`, `experimental.batch_tool: true`, `experimental.semantic_indexing: false` |
| Processus | `kilo.exe` `command=serve`, journal `~\.local\share\kilo\log\2026-11-09T205609.log`. Le journal ne contient pas le prompt |

La barre de l'interface lit `tokens.input`. 19 958 / 120 000 s'affiche
20,0 k et 17 %.

## Totaux API

Même dossier, même agent, même modèle. Les serveurs MCP `lab`, `scix`,
`papers` et `zotero` sont le réglage qui change. L'interface les montre
coupés sur la session de 20:59. `scix` peut s'afficher tronqué (`sdx`).

| État | Session | Heure Z | Entrée | Sortie | Cache lu |
|---|---|---|---|---|---|
| MCP coupés | `ses_e3de4038bffe7fLHwJYUiNMTgA` | 20:59:36 | 19 958 | 19 | 0 |
| MCP allumés | `ses_e3de5a205ffeu1MAnNSDg81Pou` | 20:57:50 | 42 777 | 3 | 0 |

Écart : 22 819 tokens. C'est le catalogue MCP encore connecté (schémas JSON
et champ `instructions`). Les descriptions seules des 30 outils de `lab`
avaient été estimées le matin à environ 3 400 tokens, hors schémas. Elles
ne couvrent pas l'écart. Le découpage de ces 22 819 par serveur n'a pas été
fait.

Le plateau MCP coupé se répète le même soir : 19 958, 19 959, 19 959,
19 959, 19 961, 19 961. Une session de 20:40 est à 19 494, même ordre de
grandeur. Le plateau MCP allumé, toujours DeepSeek, est à 42 777 et 42 779.

Un tour suivant, session distincte, a réutilisé le cache fournisseur :
19 712 tokens lus en cache et 247 tokens neufs (20:45 et 20:47).
19 712 + 247 = 19 959. Les 247 sont la queue non cachée : la phrase et le
bloc `<environment_details>` ajouté au message utilisateur, qui porte
l'horodatage du message. La phrase seule pèse une dizaine de tokens.

Un autre tokenizer ne donne pas le même entier. Le préfixe MCP allumé vaut
42 779 chez DeepSeek, 42 760 chez Qwen3.6, 41 448 chez GLM. On compare des
sessions du même modèle.

## Comment le prompt est assemblé

Fichier `packages/opencode/src/session/llm/request.ts`, fonction
`LLMRequestPrep.prepare`, tag v7.8.27. Pour Albert (pas un OAuth OpenAI) :

```
system = jointure de :
  soul.txt                          si l'agent n'est pas title ni branch-name
  agent.prompt                      s'il existe, sinon default.txt
  input.system                      voir plus bas
  user.system                       s'il est posé
```

Eliza a un prompt. `default.txt` (8 504 octets) ne part pas. `soul.txt`
(1 606 octets) part. Le prompt de code générique et la fiche d'agent ne
s'additionnent pas.

`input.system` est construit dans `packages/opencode/src/session/prompt.ts`
vers la ligne 1823 :

```
env                  SystemPrompt.environment
mem                  blocs mémoire, vide si aucun bloc
board                seulement si l'outil board_read est là
instructions         AGENTS.md / CLAUDE.md / CONTEXT.md
mcp                  instructions des serveurs encore connectés
skills               Skill.fmt({ verbose: true })
```

Puis ce système est préfixé aux messages (`role: system`). Les outils sont
un champ séparé de l'appel (`tools` + `activeTools`), pas un paragraphe du
système. `activeTools` retire le nom `invalid`. Les autres noms du registre
partent.

`packages/opencode/src/session/tools.ts` boucle sur `registry.tools(...)` et
envoie chaque entrée avec `description` et `jsonSchema`. Cette boucle ne
consulte pas les `deny` de l'agent.

## Textes hors outils

Tokens reconstitués, caractères / 4.

| Bloc | Caractères | Tokens | Source |
|---|---|---|---|
| Corps de `agents/eliza.md`, hors frontmatter | 13 553 | environ 3 400 | Ce dépôt. Le frontmatter complet du fichier fait 15 577 caractères et n'est pas le texte envoyé |
| Index des skills | environ 8 000 | environ 2 000 | Descriptions des dix skills : 6 072 caractères. Plus noms, chemins, balises `<available_skills>`, et la description du skill intégré `kilo-config` (environ 480 caractères). Le corps de `kilo-config.md` fait 17 318 octets et ne part pas |
| `soul.txt` | 1 606 octets | environ 400 | Kilo 7.8.27 |
| Environnement système | quelques centaines de tokens | | Modèle `provider/id`, dépôt git oui ou non, plateforme, date du jour, chemins `.kilo/` et config globale, shell par défaut |
| Message utilisateur + `<environment_details>` | | 247 sur un tour caché | Heure du message, dossier de travail, racine du workspace. Pas de fichier actif dans le contexte persisté |

Réconciliation avec l'appel de 19 958 tokens :

| Poste | Tokens |
|---|---|
| Textes hors outils ci-dessus | environ 6 100 |
| Descriptions d'outils, somme plus bas | environ 10 400 |
| Reste : schémas JSON, appendice de `task`, écart du tokenizer | environ 3 400 |
| Total | 19 958 |

Le premier décompte à 12 000 tokens d'outils soustrayait `default.txt`. Ce
fichier ne part pas. Le poste outils est le résidu d'environ 14 000 tokens
(descriptions plus schémas), pas 12 000.

## Descriptions d'outils, une ligne chacune

Client déduit de l'extension VS Code. `ToolRegistry` ajoute la liste de
base. `KiloToolRegistry.extra` ajoute le catalogue VS Code. Les tailles sont
le texte de `description`, pas le schéma de paramètres.

La notice `bash` n'est pas le fichier `shell.txt` (1 609 octets, un
gabarit). `ShellPrompt.render` l'expanse pour le shell détecté. Rendu refait
ici pour `powershell` + `win32`. Le timeout par défaut du source est
`2 * 60 * 1000` ms. `Truncate` vaut `MAX_LINES = 2000` et
`MAX_BYTES = 50 * 1024`. Le rendu chronométré a utilisé 200 lignes et
50 000 octets : un caractère de moins que 2 000 lignes. Retenir 5 707.

| Outil | Caractères | Fichier Kilo 7.8.27 |
|---|---|---|
| `agent_manager` | 8 249 | `kilocode/tool/agent-manager.txt` |
| `bash` | 5 707 | `tool/shell/shell.txt` expansé par `tool/shell/prompt.ts` |
| `background_process` | 3 789 | `kilocode/tool/background-process.txt` |
| `cron_create` | 2 888 | `kilocode/tool/cron-create.txt` |
| `suggest` | 2 701 | `kilocode/suggestion/tool.txt` |
| `todowrite` | 2 351 | `tool/todowrite.txt` |
| `task` | 2 305 | `tool/task.txt`, plus l'appendice des sous-agents |
| `schedule_wakeup` | 2 169 | `kilocode/tool/schedule-wakeup.txt` |
| `edit` | 1 369 | `tool/edit.txt` |
| `read` | 1 158 | `tool/read.txt` |
| `agent_manager_models` | 1 076 | `kilocode/tool/agent-manager-models.txt` |
| `websearch` | 1 033 | `tool/websearch.txt` |
| `cancel_wakeup` | 781 | `kilocode/tool/cancel-wakeup.txt` |
| `webfetch` | 750 | `tool/webfetch.txt` |
| `question` | 711 | `tool/question.txt` |
| `plan_exit` | 709 | `tool/plan-exit.txt` |
| `goal_report` | 660 | chaîne dans `kilocode/session/goal/tool.ts` |
| `grep` | 635 | `tool/grep.txt` |
| `write` | 623 | `tool/write.txt` |
| `chart` | 521 | chaîne dans `kilocode/tool/chart.ts` |
| `glob` | 517 | `tool/glob.txt` |
| `goal` | 503 | chaîne dans `kilocode/session/goal/tool.ts` |
| `skill` | 399 | `tool/skill.txt` |
| `open_plan` | 134 | chaîne dans `kilocode/tool/open-plan.ts` |

Somme des descriptions : 41 738 caractères, environ 10 400 tokens. Sept
notices (`agent_manager`, `bash`, `background_process`, `cron_create`,
`suggest`, `todowrite`, `task`) font 27 990 caractères, les deux tiers du
texte. Le schéma JSON de chaque outil est en plus. Il n'a pas été sérialisé
un par un. Le résidu d'environ 3 400 tokens est l'ordre de grandeur de ces
schémas, de l'appendice de `task`, et de l'écart caractères / 4.

`task` reçoit en plus, dans `ToolRegistry.describeTask`, une ligne par
sous-agent dont le `mode` n'est pas `primary` et dont `permission.task` n'est
pas `deny`. Pour Eliza, la dernière règle l'emporte : `*` est `deny`, puis
`ingest`, `deliver` et `qa` sont `allow`, `vision` est `deny`. L'appendice
nomme donc ces trois-là, avec la `description` de leur frontmatter (une
phrase chacun). `lint` et `vision` sont `mode: all` mais refusés. `chef`,
`eliza` et `grok` sont `primary`, donc absents de cette liste. Leurs corps
ne partent pas non plus.

### Pourquoi ces outils sont là alors qu'Eliza ne s'en sert pas

`registry.tools` ne retire pas un outil parce que l'agent l'a en `deny`.
Cette phrase décrit la boucle du registre, lue le soir. Elle n'est pas le
dernier mot. `resolveTools`, plus bas dans la leçon, retire ensuite l'outil
quand la dernière règle à son nom est un refus sur `*`. Le corps HTTP n'a
pas été capturé. Le tableau qui suit dit ce que le registre prépare, pas
encore ce qui part sur le fil.

| Réglage Eliza ou config | Effet sur le prompt de ce tour |
|---|---|
| `bash: "*": deny` | La notice PowerShell part quand même |
| `background_process: "*": deny` | `background_process` part quand même |
| `task` limité à ingest, deliver, qa | L'outil `task` part, l'appendice ne liste que ces trois noms |
| `web_search: true` dans `kilo.jsonc` | `websearch` est ajouté. `webfetch` est dans la liste de base, même sans ce drapeau |
| `experimental.agent_manager_tool: false` | `KiloToolRegistry.extra` ajoute `agent_manager` pour le client VS Code sans lire cette clé. Le fichier `agent-manager.ts` ne contient pas la chaîne `agent_manager_tool` |
| `indexing.enabled: false` | `semantic_search` n'est construit que si l'index est prêt. Pour VS Code, `indexing()` renvoie vrai si `KILO_PLATFORM=vscode`, puis `applyVisibility` le retire sans consentement. Pas de trace de consentement sur ce dossier. Traité comme absent |
| `shared_agent_board: false` | Pas de `board_read` / `board_post`, donc pas le paragraphe board dans le système |
| Mémoire `enabled: false` | `applyVisibility` retire les outils dont l'id commence par `kilo_memory_` |
| Pas de `KILO_BROWSER_BROKER_URL` dans l'environnement de la mesure | `browser_open` retiré |
| `notify_user` / `send_file` | `available()` exige une session distante Kilo. Absente ici. Traités comme absents |
| Modèle DeepSeek, pas GPT | `usePatch` est faux. `edit` part, `apply_patch` ne part pas |
| `question` | Inclus parce que le client est dans `app`, `cli`, `desktop`, `vscode` |
| `suggest` | Inclus pour `cli` et `vscode` |
| `goal`, `goal_report`, `chart`, `schedule_wakeup`, `cancel_wakeup`, les trois `cron_*`, `open_plan`, `agent_manager_models` | Ajoutés par `extra()` pour le client VS Code |

`experimental.batch_tool: true` est dans `kilo.jsonc`. La chaîne
`batch_tool` n'apparaît pas dans les deux registres d'outils lus. On ne sait
pas si ce drapeau ajoute un outil.

Le ticket Kilo
[10497](https://github.com/Kilo-Org/kilocode/issues/10497) (v7.3.1) mesurait
37 675 caractères de descriptions, dont `bash` à 10 308 et `todowrite` à
9 220. En 7.8.27, `todowrite.txt` fait 2 351 caractères et la notice shell
PowerShell 5 707. Le volume est revenu par le catalogue VS Code, au premier
rang `agent_manager`.

## Ce que le préfixe laisse dehors

### Corps des skills

Dix `skills/*/SKILL.md`. Corps cumulés : 59 954 caractères, environ
15 000 tokens. `Skill.fmt({ verbose: true })` dans
`packages/opencode/src/skill/index.ts` n'écrit que le nom, la description et
le chemin :

```
<available_skills>
  <skill>
    <name>…</name>
    <description>…</description>
    <location>…</location>
  </skill>
</available_skills>
```

Le champ `content` existe en mémoire et n'est pas émis. Le corps entre quand
le modèle appelle l'outil `skill`. S'il partait dès le premier tour, le
plateau MCP coupé serait autour de 35 000 tokens.

Descriptions seules, caractères :

| Skill | Description | Corps |
|---|---|---|
| doc-read | 1 023 | 7 320 |
| case-intake | 787 | 4 783 |
| wiki | 621 | 3 386 |
| vision | 612 | 3 959 |
| carte | 597 | 5 325 |
| lab-qa | 560 | 4 693 |
| doc-write | 505 | 9 539 |
| mail | 492 | 6 078 |
| biblio | 472 | 12 592 |
| harness-demande | 403 | 2 279 |

Un second `vision/SKILL.md` est dans `~/.config/kilo/skill/vision` (5 009
octets). Le chargeur écrase un nom déjà vu. L'index n'a qu'une entrée
`vision`. Quel fichier gagne n'a pas été tranché sur ce tour. Aucun des deux
corps n'est dans le préfixe.

Le skill intégré `kilo-config` est semé avant la découverte
(`packages/opencode/src/kilocode/skills/builtin.ts`). Seule sa description
entre dans l'index.

### Commandes `/`

Dix-sept gabarits dans `config/kilo.base.jsonc`, 12 847 caractères. Ils
s'expansent quand la commande est tapée. Le tableau `system` de
`prompt.ts` ne les concatène pas.

### Fichiers d'instructions

`Instruction.system` lit, du dossier vers le worktree : `AGENTS.md`, puis
`CLAUDE.md`, puis `CONTEXT.md`, plus un `AGENTS.md` global dans le répertoire
de config. Premier nom trouvé, tous les ancêtres renvoyés par `findUp`. Ici
le worktree est `/` parce que le dossier n'est pas un dépôt git. Un
`AGENTS.md` posé dans un parent serait donc inliné. Il n'y en avait aucun.
`templates/AGENTS.case.md` ne part que s'il a été copié à la racine de
l'affaire.

### Éditeur, mémoire, corps MCP

`injectEditorContext` (`kilocode/session/prompt.ts`) ajoute au message
utilisateur un bloc synthétique `<environment_details>`, reconstruit à
chaque envoi et non persisté. Il part de `editorContext` stocké plus le
dossier de session. Champs possibles : heure du message, dossier, racine,
fichier actif, fichiers visibles, onglets. Ce tour n'avait que le shell dans
`editorContext`, donc le bloc a l'heure, le dossier et la racine. Le shell
par défaut est une ligne du système (`staticEnvLines`), pas de ce bloc.
`budget_tokens.md` n'est pas dans la requête.

La guidance mémoire de `KilocodeSystemPrompt.memoryBlocks` n'est émise que
s'il existe des blocs. `enabled: false` et aucun bloc. Les outils
`kilo_memory_*` sont retirés par `applyVisibility`.

Les instructions MCP et les schémas MCP ne partent que pour un serveur
connecté. Coupés, ce poste est vide. C'est le saut de 22 819 tokens.

## Permissions d'Eliza et coût

Le frontmatter de `agents/eliza.md` refuse `bash`, `background_process`, et
`task` hors `ingest`, `deliver`, `qa`. Il refuse la lecture des binaires de
`sources/`, des images, des PST, de `.env` et des venv. Il refuse l'édition
hors `NOTES.md`, `AGENTS.md`, `output/**/*.md`, `analysis/**/*.py` et
`demandes/*.md` du harnais. Ces refus protègent l'exécution. L'appendice de
`task` ne liste que les sous-agents encore autorisés. Un deny scalaire, lui,
raccourcit le préfixe. C'est la leçon qui suit. Un deny en carte, avec un
`allow` plus bas, ne le fait pas.

## Pistes ouvertes

Pour un agent qui reprend. Ne pas recompter ce qui est déjà mesuré.

1. Capturer le corps HTTP d'un « bonjour » MCP coupé et d'un « bonjour » MCP
   allumé. `kilo.db` ne l'a pas. `SessionExport` dans `llm.ts` ne trace que
   la passerelle Kilo gratuite, compte personnel. Un proxy devant Albert
   suffit.
2. Couper les serveurs MCP un par un et relire `tokens_input`. Les
   22 819 tokens ne sont pas attribués à `lab`, `scix`, `papers` ou `zotero`.
3. Sérialiser `ToolJsonSchema.fromTool` pour chaque id de la table, avec le
   même modèle. Remplacer le résidu d'environ 3 400 tokens par une somme.
4. Lire l'environnement du process `kilo serve` lancé par l'extension :
   `KILO_CLIENT`, `KILO_PLATFORM`. Le catalogue VS Code est déduit de
   l'extension, pas d'une variable lue dans le journal.
5. Trancher `experimental.batch_tool` et `experimental.agent_manager_tool` :
   le second n'est pas lu par le registre, le premier n'y apparaît pas.
6. Dire quel `SKILL.md` `vision` reste dans l'index quand
   `~/.config/kilo/skill/vision` et `skills/vision` coexistent.
7. Recompter avec le tokenizer DeepSeek, pas caractères / 4. L'écart GLM /
   DeepSeek sur le même préfixe MCP allumé est déjà de environ 1 300 tokens.

## Où relire

Sessions :

```
%USERPROFILE%\.local\share\kilo\kilo.db
```

Tables `session` (compteurs, `agent`, `model`, `directory`) et `part`
(`type`, `text`). Ouvrir en lecture seule. Le fichier fait plus de 150 Mo
et a un journal WAL.

Sources Kilo, tag `v7.8.27` :

| Fichier | Rôle |
|---|---|
| `packages/opencode/src/session/llm/request.ts` | `soul` + prompt d'agent, puis `resolveTools` |
| `packages/opencode/src/session/prompt.ts` | ordre `env`, `mem`, instructions, MCP, skills |
| `packages/opencode/src/session/system.ts` | `skills()`, `mcp()`, `provider()` |
| `packages/opencode/src/session/tools.ts` | envoie chaque outil du registre |
| `packages/opencode/src/session/llm.ts` | `streamText`, `activeTools` sans `invalid` |
| `packages/opencode/src/tool/registry.ts` | liste de base, appendice `task` |
| `packages/opencode/src/kilocode/tool/registry.ts` | `extra()`, `applyVisibility` |
| `packages/opencode/src/skill/index.ts` | `fmt`, pas de `content` |
| `packages/opencode/src/session/instruction.ts` | `AGENTS.md` et ancêtres |
| `packages/opencode/src/kilocode/system-prompt.ts` | environnement, mémoire |
| `packages/opencode/src/kilocode/editor-context.ts` | `<environment_details>` |
| `packages/opencode/src/kilocode/session/prompt.ts` | injection non persistée du bloc éditeur |
| `packages/opencode/src/tool/shell/prompt.ts` | notice `bash` par shell |
| `packages/opencode/src/tool/truncate.ts` | `MAX_LINES` 2 000, `MAX_BYTES` 50 Kio |
| `packages/opencode/src/kilocode/soul.txt` | 1 606 octets |
| `packages/opencode/src/session/prompt/default.txt` | 8 504 octets, absent pour Eliza |
| `packages/opencode/src/permission/index.ts` | `disabled` : dernière règle `*` en `deny` retire l'outil |

## Leçon

Cette section raconte la lecture faite le soir même, après la mesure. Elle
ne remplace pas les entiers. Elle dit ce qu'on a le droit d'en conclure, et
ce qu'on a changé.

### Le plancher n'est pas un catalogue d'outils

19 958 tokens, MCP coupés, c'est le préfixe entier d'un « bonjour ». Il
occupe la fenêtre à chaque tour. Un tour suivant du même soir a relu
19 712 tokens en cache et n'a payé que 247 tokens neufs. Le cache évite de
recalculer. Il ne libère pas la place. Les 247, c'est la phrase plus
`<environment_details>`, qui bouge parce qu'il porte l'heure.

Le découpage reconstitué, caractères / 4, recalé sur l'entier API :

| Poste | Tokens | Rôle |
|---|---:|---|
| Fiche Eliza, hors frontmatter | environ 3 400 | Le métier. Il part. `default.txt` ne part pas |
| Index des dix skills | environ 2 000 | Nom, description, chemin. Les corps, environ 15 000 tokens, restent sur disque jusqu'à l'appel de `skill` |
| `soul.txt` et l'environnement | environ 700 | Âme générique, modèle, date, shell, chemins |
| Descriptions des outils du registre | environ 10 400 | 41 738 caractères. Sept notices font les deux tiers |
| Schémas, appendice de `task`, écart du tokenizer | environ 3 400 | Résidu. Pas sérialisé outil par outil |

Deux canaux. Le système est un texte. Les outils sont un champ à part, avec
une description et un schéma JSON. Mélanger les deux fait croire qu'un
refus de permission raccourcit la fiche. Il ne touche pas au texte. Il peut
toucher au champ, et seulement dans un cas.

```mermaid
flowchart TD
  tour[Un tour Eliza] --> systeme[Champ system]
  tour --> outils[Champ tools]
  systeme --> fiche[Prompt Eliza et index des skills]
  outils --> registre[Le registre prepare tout le client]
  registre --> filtre[resolveTools retire un deny etoile]
  filtre --> fil[Ce qui part chez Albert]
```

Kilo sait déjà omettre des outils. Mémoire coupée, index sans consentement,
navigateur absent, tableau partagé à faux : `applyVisibility` les retire. Le
plancher, c'est ce qui reste après les filtres qui marchent. Le `deny`
d'Eliza n'en faisait pas partie dans la lecture du registre.

### Deux moments, une seule doc produit

La doc Kilo dit qu'un `deny` désactive l'outil. Sur le fil, il y a deux
moments.

Le registre, `session/tools.ts`, envoie chaque entrée encore visible, avec
sa description et son schéma. Il ne consulte pas les refus de l'agent.
C'est ce que la section « Pourquoi ces outils sont là » a lu. Elle en a
conclu que `bash` partait quand même.

Juste avant l'appel, `LLMRequestPrep.resolveTools` dans `request.ts` appelle
`Permission.disabled`. La fonction garde la dernière règle dont le nom
correspond à l'outil. Si cette règle a le motif `*` et l'action `deny`,
l'outil quitte le champ `tools`. L'exécution n'est plus le seul verrou. Le
schéma n'est plus montré.

C'est le geste formateur d'un harnais dont on n'a pas le corps de requête.
Deux lectures du même tag 7.8.27 se contredisent tant que le HTTP n'est pas
capturé. La première a raison sur le registre. La seconde a raison sur le
fil, si le code est bien celui qui tourne. On ne tranche le doute qu'avec
un nouveau « bonjour ».

La forme de la règle décide. Une valeur seule, `question: deny`, devient
`{ permission: question, pattern: *, action: deny }`. C'est retiré.
`task` chez Eliza est une carte : `*: deny` d'abord, puis `ingest`,
`deliver` et `qa` en `allow`, et `vision: deny` en dernier. La dernière
règle n'a pas le motif `*`. L'outil `task` reste, et l'appendice ne nomme
que les trois autorisés. Si l'on ajoutait un `allow` sous un deny scalaire,
l'outil reviendrait dans le prompt, et le cache du préfixe sauterait.
Manus a mesuré cela en juillet 2025. Les définitions sont en tête. Un
changement au milieu d'une boucle invalide tout le préfixe. Un préfixe plus
court et stable vaut mieux qu'un catalogue qui varie selon le tour.

`bash` et `background_process` avaient déjà la forme qui retire. Les
recompter dans les 10 400 caractères de descriptions était la lecture du
registre. Ils étaient peut-être déjà absents du 19 958. Y retoucher ne fait
pas baisser la barre.

### Trois tas

Descriptions seules, caractères / 4. Le schéma s'ajoute. Il n'est pas connu
outil par outil.

Le métier, qu'on garde. `read`, `glob`, `grep`, `edit`, `write`, `skill`,
`task`, `websearch`, `webfetch`. Environ 2 200 tokens de descriptions.
Eliza lit, écrit `NOTES.md` et `output/`, charge un skill, délègue à Malo,
Solène et Irène, et cherche dehors sous accord.

Déjà hors du fil, si `resolveTools` fait ce que le source dit. `bash`,
environ 1 430 tokens de notice PowerShell. `background_process`, environ
950. Le métier les interdit. Le filtre les enlève. On ne les a pas réécrits.

Retirés le soir, parce qu'un mois d'usage ne les montrait pas. Deny scalaire
sur Eliza et sur Chef, même bloc, en fin de permission.

| Famille | Outils | Description |
|---|---|---:|
| Sessions VS Code | `agent_manager`, `agent_manager_models` | environ 2 300 |
| Réveils | `cron_create`, `cron_list`, `cron_delete`, `schedule_wakeup`, `cancel_wakeup` | environ 1 500, plus les notices de `cron_list` et `cron_delete`, non chiffrées dans le tableau |
| Interface | `suggest`, `todowrite`, `todoread`, `question`, `chart`, `plan_exit`, `open_plan` | environ 1 800 pour celles qui étaient chiffrées |
| Objectif de session | `goal`, `goal_report` | environ 300 |

`todoread` n'était pas dans le tableau mesuré. Le code des permissions le
connaît encore. Le refuser ne coûte rien s'il est absent, et l'empêche de
rester seul à côté de `todowrite`.

Ordre de grandeur, pas une nouvelle mesure. Environ 6 000 tokens de
descriptions, plus les schémas. Le « bonjour » d'après devrait se rapprocher
de 12 000 à 14 000 si le filtre a bien retiré le catalogue. S'il reste à
19 958, cette leçon a lu un filtre que le processus ne prend pas.

### Pourquoi ceux-là, y compris les petits

Le gain n'est pas seulement des tokens. Un outil visible se tente. Un cron
ou un `schedule_wakeup` reprend la session tout seul, avec le texte qu'Eliza
a stocké. Sur une affaire, cela peut écrire dans `NOTES.md` sans personne
devant. La fiche dit déjà que la reprise est un message, ou `/reprendre`.

`todowrite` concurrence la reprise. Les points en attente vont dans
`output/reprise/`, via `case_digest`. La todo de session ne survit pas à la
compaction. La notice restait l'une des longues, 2 351 caractères, alors
que le modèle ne s'en servait pas.

`question` est le seul qui était branché sur une procédure. Les skills
`wiki` et `carte`, les commandes, et le texte renvoyé par `wiki_search` et
`mail_search` disaient de l'appeler après la liste. Le widget n'affiche que
du texte brut, sans URL. Le dépannage le décrivait déjà comme un piège. Le
choix utile est la réponse dans le chat. On a retiré l'appel en même temps
que l'outil. Sinon Eliza charge le skill, cherche `question`, ne le trouve
pas, et perd un aller-retour.

`suggest` propose les suites sous la réponse. On peut s'en servir sans voir
le nom de l'outil. Il part quand même. La notice fait 2 701 caractères. Les
puces disparaissent avec elle.

`agent_manager` est la plus grosse notice, 8 249 caractères. Le drapeau
`experimental.agent_manager_tool` ne la retire pas en 7.8.27. Le registre
ne lit pas cette clé. Le deny, si. Le panneau VS Code reste. Eliza ne peut
plus ouvrir une session parallèle depuis le chat. Malo, Solène et Irène
passent par `task`, qui reste.

`plan_exit`, `open_plan`, `chart`, `goal` et `goal_report` sont le reste de
l'interface. Eliza n'entre pas dans le mode Plan. Les chiffres d'affaire
restent dans le Markdown. Le panneau Objectif, s'il est piloté par le
modèle, ne se met plus à jour.

Trois noms à ne pas confondre avec ces outils. `case_digest(kind=suggest)`
et `scripts/suggest.py` sont les pistes d'affaire. Le mot `chart` dans
`scripts/render_pages.py` est une légende de figure. `CHOIX : question` est
le jeton par lequel la reprise demande à Vivian de choisir une note. Aucun
des trois n'est le catalogue VS Code.

### Ce que font les harnais qui publient leurs chiffres

Le détail chiffré est dans
[2026-11-09-surcharge-tokens.md](2026-11-09-surcharge-tokens.md). L'enseignement
tient en quatre gestes, et ils ne se copient pas tels quels.

Un harnais de code mesuré à vide, en octobre 2026, se situe vers
15 000 tokens pour Codex et vers 19 000 pour Claude Code sur une
installation propre. 19 958, MCP coupés, est déjà ce plancher-là, pour un
agent documentaire. 42 777, MCP allumés, est au-dessus du pic publié de
Claude Code en mai 2026, 36 309, pic que Claude Code a ensuite ramené vers
19 000.

Le chargement différé. Anthropic, novembre 2025, ne met plus tout le
catalogue dans le contexte à partir d'environ 10 outils ou 10 000 tokens de
définitions. Dans leur exemple, une cinquantaine d'outils MCP passe
d'environ 72 000 tokens à environ 8 700. Claude Code a fait la même chose
pour les connecteurs. Entre les versions 2.1.83 et 2.1.140, plus de
400 outils partaient à chaque requête. À partir de 2.1.145, ils ne se
chargent qu'au besoin. Le mécanisme s'appelle `defer_loading`. Il vit dans
l'API Anthropic, pas dans le modèle. Le client envoie encore toutes les
définitions, pour que le serveur puisse chercher. Albert est une passerelle
compatible OpenAI : ce protocole exige des outils complets, il n'a pas
d'équivalent différé. Ce n'est pas DeepSeek qui bloque. Copier le paramètre
n'allégerait pas ce fil. Le seul équivalent, ici, est de ne pas enregistrer
l'outil. Le deny scalaire est cet équivalent, pour les outils que le registre
insiste à préparer.

L'index plutôt que le corps. Anthropic, OpenCode et Cursor ne mettent au
démarrage qu'un nom et une description. Kilo le fait déjà pour les skills.
Raccourcir un `SKILL.md` ne change pas le « bonjour ». Raccourcir une
description d'outil, si. Les skills `doc-read`, `doc-write`, `biblio`,
`carte`, `mail` et `wiki` portent des interdits de preuve. Les résumer pour
gagner quelques tokens d'index serait le mauvais levier.

Le ticket Kilo 10241 demandait ce chargement différé pour le catalogue natif
et le MCP. Il a été fermé le 14 juillet 2026 sans cette fonction. Une PR
liée, 10607, raccourcit les notices. `todowrite` est passé de 9 220 caractères
en 7.3.1 à 2 351 en 7.8.27. Le volume est revenu par le catalogue VS Code,
`agent_manager` en tête. Raccourcir le texte n'enlève pas l'outil. Le deny
scalaire, si.

### Ce qui a été écrit

Eliza et Chef seulement. Grok, Malo, Solène, Irène, Iris et le lint gardent
le catalogue. Leur préfixe est un autre appel. La barre qu'on regarde est
celle d'Eliza.

Fiches : le bloc en fin de `permission` dans `agents/eliza.md` et
`agents/chef.md`. Les corps ne changent pas. Ils sont comparés par les
tests, hors la phrase de rôle.

Consignes qui auraient encore appelé `question` : `skills/wiki/SKILL.md`,
`skills/carte/SKILL.md`, l'interdit correspondant dans `skills/mail/SKILL.md`,
les gabarits `wiki`, `carte` et `mail` de `config/kilo.base.jsonc`, et
`SEARCH_RENDER_RULE` dans `scripts/wiki.py` et `scripts/mail.py`. La liste
reste dans le chat. Vivian répond. On n'ouvre pas de widget.

`detect_kilo.py --apply` a écrit
`%USERPROFILE%\.config\kilo\kilo.jsonc`. La sauvegarde de ce soir est
`kilo.jsonc.bak-20261109-230541`, à côté. Kilo ouvert avant cet apply garde
l'ancien catalogue jusqu'à une fermeture puis une réouverture.

La fixture `tests/fixtures/kilo_effective_7a2cf83.json` suit pour
`todowrite` et `question` sur Eliza et Chef. Elle compare les droits
effectifs d'aujourd'hui. Sans cela, elle aurait encore exigé `ask`, et
`disabled: false`. Le script qui la régénère depuis le vieux commit n'a pas
été modifié.

### Mesure après le deny

Le 9 novembre, plus tard le même soir. Eliza, DeepSeek, Kilo rouvert après
l'apply. Lecture de la barre, pas l'entier `tokens_input`. Chaque ligne
« sans » éteint un serveur de plus. Les écarts s'additionnent jusqu'au
plancher. Ce n'est pas le coût d'un serveur mesuré seul.

| Serveurs encore connectés | Avant | Après | Écart |
|---|---:|---:|---:|
| lab, scix, papers, zotero | 42,8 k | 35 k | 7,8 k |
| lab, scix, papers | 30,1 k | 22,3 k | 7,8 k |
| lab, scix | 29 k | 21,2 k | 7,8 k |
| lab | 27,3 k | 19,6 k | 7,7 k |
| aucun | 20 k | 12,2 k | 7,8 k |

Le plancher passe de 20 k à 12,2 k. C'est le bas de la fourchette annoncée,
12 000 à 14 000. Le filtre a atteint le fil. L'écart est le même, à la
barre près, quelle que soit la ligne. On a baissé le socle. On n'a pas
aminci les schémas MCP.

Ce que chaque serveur ajoute encore, lu dans l'ordre d'extinction :

| Serveur éteint en plus | Tokens en moins |
|---|---:|
| zotero | 12,7 k |
| papers | 1,1 k |
| scix | 1,6 à 1,7 k |
| lab | 7,3 à 7,4 k |

Zotero reste le plus lourd des quatre, et lab le deuxième. Une affaire
ordinaire, lab seul, démarre maintenant à 19,6 k au lieu de 27,3 k. Tous
serveurs allumés, il reste environ 85 000 tokens de fenêtre sur 120 000,
contre environ 77 000 avant.

Le premier tour après réouverture ne reprend pas le cache. Le tour d'après,
si le préfixe ne bouge plus, se recache. Les entiers API de cette seconde
série ne sont pas dans `kilo.db` au moment de l'écriture. La barre suffit
pour le sens. Elle ne suffit pas pour un écart de quelques centaines.

## Le 10 novembre : la note face au harnais

Reprise du 10 novembre 2026, après la synthèse bibliographique et le défaut
Zotero éteint. Les entiers du 9 novembre ne bougent pas. Cette section dit
ce qu'on a le droit d'en conclure pour la pratique, et ce qu'on a changé
le lendemain.

Le deny scalaire a fait son travail. Le levier qui reste n'est pas la
rédaction des skills : c'est quels serveurs MCP sont encore connectés, et
le fait que `lab` doit rester visible.

| | |
|---|---|
| Plancher Eliza après deny, MCP coupés | 12,2 k — barre |
| Affaire ordinaire, lab seul | 19,6 k — barre |
| Zotero encore connecté | 12,7 k — barre, ordre d'extinction |
| Lab, métier, pas un candidat | 7,3 à 7,4 k — barre |

Deux corrections utiles, le reste était déjà dans le harnais. Le chargement
différé est bloqué par le protocole OpenAI-compatible d'Albert, pas par
DeepSeek — corrigé dans la leçon du 9. Un catalogue qui varierait d'un tour
à l'autre casserait le cache de préfixe Sidonie : ITR, Toollery et CMTF se
lisent, ils ne se copient pas.

### Occupation de la fenêtre 120 000

Eliza, `deepseek-v4-flash`, Kilo 7.8.27. Après deny : lecture de barre, pas
l'entier `tokens_input`. Avant deny : entier API.

| Régime | Tokens | Fenêtre |
|---|---:|---|
| MCP coupés, avant deny | 19 958 | 17 % |
| MCP coupés, après deny | 12,2 k | 10 % |
| Lab seul, après deny | 19,6 k | 16 % |
| Quatre serveurs, après deny | 35 k | 29 %, ~85 k restants |

### Où pèsent les serveurs MCP

Écart uniforme de 7,8 k après deny, quelle que soit la ligne de serveurs.
Le filtre a atteint le fil natif. Il n'a pas aminci les schémas MCP. Coût
lu dans l'ordre d'extinction, pas isolé serveur par serveur.

| Serveur | Tokens ajoutés |
|---|---:|
| Zotero | 12,7 k |
| Lab | 7,3 à 7,4 k |
| SciX | 1,6 à 1,7 k |
| Papers | 1,1 k |

### Leviers de la note, état dans ce dépôt

| Levier | Verdict | Effet |
|---|---|---|
| Deny scalaire catalogue VS Code | Livré le 9 nov. Eliza et Chef | 20 k → 12,2 k. Grok, ingest, deliver, qa, vision gardent le catalogue |
| Index skills, pas le corps | Déjà [harness.md](../harness.md) | ~2 000 tok d'index. Raccourcir un `SKILL.md` ne change pas le « bonjour » |
| Allumage MCP, pas les descriptions | Livré le 10 nov. | `zotero` déclaré `enabled: false`. SciX et papers restent allumés. Lab reste `enabled`. Si les outils manquent, Eliza le dit |
| Préfixe byte-identique | Déjà la leçon du 9 | 247 tok neufs par tour : phrase + `environment_details` horodaté |
| `defer_loading` / tool search | Inatteignable ici | API Anthropic. Albert parle OpenAI. Ticket Kilo #10241 clos sans fonction |
| ITR, Toollery, CMTF | Même geste, mauvais rythme | Moins d'outils visibles, oui. Les varier à chaque tour casse le cache Sidonie |
| Bloc `environment_details` (#6628) | Non mesuré ici | ~1 200 tok/tour côté projet Kilo, 247 tok chez nous pour l'heure. Orthogonal |

### Comparaison publiée, à confirmer

Seuls 19 958 et 42 777 sont des entiers API. Le reste de la colonne Eliza
après deny est une barre. Les chiffres web ne sont pas `method:native`.

| Harnais | Préfixe à vide | Lecture |
|---|---:|---|
| Eliza MCP coupés, avant deny | 19 958 | Mesuré API. Plancher d'un agent documentaire, déjà celui de Claude Code propre |
| Eliza après deny, MCP coupés | 12,2 k | Barre. hibench Kilo 9 426, mais fiche métier + index de dix skills |
| Eliza lab seul, après deny | 19,6 k | Point de fonctionnement d'une affaire ordinaire |
| Eliza 4 MCP, après deny | 35 k | Au pic Claude Code mai 2026 (36 309), que Claude Code a ensuite ramené vers 19 k |
| Codex CLI, oct. 2026 | ~15 000 | Web. Agent de code, pas de lab |
| Claude Code propre, oct. 2026 | ~19 000 | Web |
| Kilo v7.4.1 hibench | 9 426 | Web. 13 outils, 1 skill. Pas le même catalogue |

### Tension propre à ce harnais

La note bibliographique cherche moins de tokens avant la question, moins
d'outils visibles, un préfixe stable pour le cache vLLM / llama.cpp sur
Sidonie.

[harness.md](../harness.md) impose l'inverse pour `lab` : un agent choisit
l'outil le moins coûteux qu'il voit. Sans `doc_extract` dans le schéma, la
trajectoire bon marché est d'écrire un parseur. Lab à 7,3 k n'est pas un
gras : c'est le verrou n°1.

Codex à 15 k n'a pas trente portes d'I/O binaire. Couper `lab`, ou n'en
laisser qu'un index, recréerait le trou que le harnais a été construit pour
fermer.

### Ne pas basculer Zotero en cours de fil

Les schémas MCP sont dans le champ `tools`, en tête d'appel. Le cache de
préfixe ne reprend que du byte-identique. Couper ou allumer Zotero au
milieu d'une session change ce champ : tout ce qui suit est invalidé. Le
tour d'après paie le préfixe entier, plus l'historique déjà accumulé.

Le 10 novembre, le serveur est déclaré `enabled: false`. On l'allume dans
Kilo pour une séance `/biblio`, puis **nouvelle session**. `--apply` le
remet à `false`. Si Vivian demande Zotero et que les outils
`zotero_zotero_*` manquent, Eliza le dit et n'invente aucun appel.

| Régime | Préfixe | Cache | Quand |
|---|---:|---|---|
| Session ouverte sans Zotero, jamais allumé | 19,6 k | Hit après le 1er tour. Queue ~247 tok | Affaire ordinaire. Lab seul. C'est le défaut |
| Session ouverte avec Zotero, jamais coupé | 35 k | Hit aussi. On paie 12,7 k de place, pas un re-préremplissage | Séance `/biblio` dès le premier message, serveur allumé **avant** |
| Allumer ou couper en cours de fil | 19,6 k puis 35 k, ou l'inverse | Miss. Albert : entrée pleine. Sidonie : re-préfill GPU | Le pire des deux : économie de place ratée, et cache cassé |

Besoin de Zotero au milieu d'une affaire : nouvelle session, même dossier.
L'ancienne garde son préfixe court et son cache. La nouvelle part à 35 k
et le reste jusqu'à la fin.

`ask` n'ôte rien du fil. `kilo.base.jsonc` met `scix_*` et `papers_*` en
`deny`, puis les noms utiles en `ask`. Zotero : 16 lectures en `allow`,
16 écritures en `ask`, 3 `deny`. `ask` est une carte d'exécution. Seul un
deny scalaire dont la dernière règle reste `*` retire l'outil du champ
`tools`. Les 32 outils Zotero encore autorisés ou demandés partent donc à
chaque tour tant que le serveur est connecté.

### Ce qu'il reste, et ce qu'il ne faut pas faire

| Geste | Priorité | Pourquoi |
|---|---|---|
| Choisir le catalogue au premier message, puis ne plus y toucher | Levier réel | Sans Zotero : 19,6 k et cache. Avec : 35 k et cache. Besoin en cours de route : nouvelle session, pas le bouton MCP |
| Capturer le corps HTTP d'un « bonjour » | Mesure, pas gain | `kilo.db` n'a pas le prompt. Les 22 819 tok MCP ne sont pas attribués par serveur isolé. Après deny lu à la barre |
| Copier `defer_loading` ou un RAG d'outils par tour | Non | Absent d'Albert. Un catalogue qui bouge invalide le préfixe |
| Raccourcir un `SKILL.md` ou les contrats MCP `lab` | Non | Les corps ne partent pas. Les descriptions `lab` portent les discriminateurs d'arguments des modèles open-weight |
