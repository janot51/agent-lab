# Harness

Pour qui : tu modifies permissions, skills, agents, ou tu te demandes pourquoi
un modèle « intelligent » réécrit `parse_pdf.py`. File des évolutions
(poste, un fil, preuve) : [evolutions.md](evolutions.md). Le code gagne si
cette page et [evolutions.md](evolutions.md) divergent — cette page décrit
l’état **actuel** du harness, pas la cible 90 jours.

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
    M[MCP agent-lab-doc]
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

Ce qui n'a pas sa place ici :

- Worktree / Agent Manager : une affaire n'a pas de branches
- Base vectorielle au jour 1 : 30–300 pages extraites tiennent en contexte.
  Au-delà d'environ 800 pages, un index **par fichier** + grep, pas Chroma
- Confluence comme cerveau / RAG : le wiki est une étagère (`wiki_search` /
  `wiki_get` / `wiki_stage` → `extracts/wiki/`). Mémoire, pas preuve.
- Orchestrator Kilo déprécié, Gateway Kilo cloud, OCR SaaS

## Les verrous, du structurel au déclaratif

0. **`read: deny` sur les binaires de `sources/`** — l'agent ne reçoit plus le
   bruit qui déclenche « je vais décoder ça ». Il peut toujours *lister* les
   chemins et les passer à `doc_extract` (processus MCP, hors permissions agent)
1. Tools MCP visibles — l'alternative est dans le schéma
2. `edit: deny` sur `*.py` hors `analysis/`
3. `bash` allowlist : `extract.py` / `write_office.py` / `stage_image.py` / `render_pages.py` / `wiki.py` / `analysis/*` seulement
4. `produced_by` dans les extraits + `case_lint.py` — preuve après coup
5. Contrats d'échec dans les skills — « STOP et remonte », pas « accomplis »
6. Descriptions de skills bilingues, bourrées d'extensions et de verbes

Le verrou 0 n'est **pas exprimable** dans le dialecte Kilo hérité (`fileRegex`
contrôle l'écriture). `detect_kilo.py` l'annonce. Sur ce dialecte, s'appuyer
davantage sur `AGENTS.md` et sur [ACCEPTANCE.md](ACCEPTANCE.md) tests 1 et 5.

## Quatre agents

| Agent | Mode | Modèle | Écrit | Exécute |
|---|---|---|---|---|
| `plan` | primary | Qwen thinking | `NOTES.md`, `AGENTS.md`, `output/**/*.md` | non ; `task` seulement vers `ingest` / `deliver` / `qa` |
| `ingest` | all | Flash | `extracts/` seulement | `extract.py` |
| `deliver` | all | Flash | `output/`, brouillons md | `write_office.py` |
| `qa` | all | Qwen thinking | **rien** | **rien** |

`qa` émet un bloc `### À AJOUTER DANS NOTES.md — Contradictions`. `plan` l'écrit.
Laisser une contradiction dans le chat est un défaut : elle meurt à la compaction.

Ne pas déléguer en subagent : l'arbitrage d'une contradiction, et la décision
de ce qui entre dans un livrable.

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
   sont conservées et ne bloquent plus l'écriture. Une faute de forme dans
   le patch agent-lab, elle, reste bloquante.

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

Neuf tools, arguments **scalaires** seulement (les modèles open-weight se
trompent sur un `dict` inline). `case_dir` optionnel = CWD.

Pas de zoo de serveurs. MarkItDown, MinerU, OCR SaaS, vector store : non au jour 1.

Le serveur est une façade : l'implémentation réelle est dans `scripts/`. Un
seul code à maintenir, deux portes (MCP et CLI de repli).

`doc_stage_image` est la huitième porte, pour un trou précis : une image collée
dans le chat Kilo n'est **pas** un fichier. Les octets sont dans `kilo.db`
(`part.type=file`, `mime=image/*`, `url=data:...`). Le modèle les voit, bash
ne les voit pas, `sources/**` est en `edit: deny`. Sans ce tool, la trajectoire
la moins chère est `Copy-Item` vers un chemin inventé, puis un faux succès.
Le défaut est `sources/images/` : un nom seul n'alourdit pas la racine de
`sources/`.

`doc_render_pages` est la neuvième : une page PDF trop large à capturer, ou une
figure dont l'utilisateur n'a pas donné la feuille. Elle rasterise vers
`extracts/<pdf>.pN.png`. Ce n'est pas un second ingest : `extracts/*.pdf.md`
reste le produit de pymupdf4llm. `pages` est un index de feuille PDF ; `figure`
localise une légende dans l'extrait ou le PDF. « Figure 2 » n'est pas la page 2 :
passer `figure='2'`, jamais `pages='2'`. `all` / `*` sont refusés. Après succès :
`NOTES.md` reçoit `extracts/…`, `output/*.md` reçoit `../extracts/…`. La vision
se fait dans le chat, pas en réécrivant l'extrait.
