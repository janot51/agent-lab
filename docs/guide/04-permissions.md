# 4. Permissions Kilo

[Index](../README.md) · Précédent : [Agents et modes](03-agents-et-modes.md) · Suivant : [MCP `lab`](05-mcp-lab.md)

## Pourquoi c'est central

Les permissions sont le **verrou n°0** du harnais : elles empêchent l'agent
de recevoir le flux binaire illisible d'un PDF, qui déclenche le réflexe « je
vais coder un parseur ». L'agent peut toujours **lister** les fichiers et
passer leur chemin à `doc_extract`, qui tourne dans le processus MCP et n'est
pas soumis à ces permissions.

Elles vivent à deux niveaux :

- **global** : bloc `permission` de `config/kilo.base.jsonc` ;
- **par agent** : bloc `permission` du frontmatter de `agents/<nom>.md`.

## Trois valeurs, une règle de lecture

| Valeur | Effet |
|---|---|
| `allow` | L'outil s'exécute sans demander |
| `ask` | Kilo affiche une carte d'approbation ; Vivian accepte ou refuse |
| `deny` | Refus |

**La dernière règle qui correspond gagne** (Kilo applique un `findLast`).
D'où la convention du dépôt :

1. **`"*": "deny"` en tête** : on ferme tout ;
2. puis les `allow` précis ;
3. puis les `deny` qui doivent l'emporter sur ces `allow`.

Exemple tiré de `agents/eliza.md` (écriture) :

```yaml
edit:
  "*": deny               # tout fermé
  "NOTES.md": allow       # puis ce qu'Eliza a le droit d'écrire
  "**/output/**/*.md": allow
  "**/agent-lab/**": deny # le dépôt du harnais, refermé après
  "{{AGENT_LAB_HOME}}/demandes/*.md": allow  # sauf les demandes
```

Les motifs existent en double (`output/*.md` et `**/output/*.md`) : sans dépôt
git, Kilo teste un chemin absolu (`Users/…/affaire/output/…`), avec un dépôt,
un chemin relatif.

Cas particulier : un **deny scalaire** (`question: deny`) retire l'outil du
prompt ; un deny par motifs dont la dernière règle n'est pas `*` ne le retire
pas. Eliza et Chef refusent ainsi le catalogue VS Code inutile (`todowrite`,
`question`, `cron_*`…), ce qui allège le prompt ([Budget tokens](12-budget-tokens.md)).

## Ce qui est fermé, et pourquoi

| Permission | Règle (globale ou par agent) | Raison |
|---|---|---|
| `read` | `sources/**/*.pdf`, `.doc*`, `.xls*`, `.ppt*`, `.od*` en `deny` | Pas de binaire dans le contexte : on passe par `doc_extract` |
| `read` | images (`png`, `jpg`…), `.pst`, `.msg` en `deny` ; `mcp:*` en `deny` | Images via `vision` / `doc_describe_image` ; mails via `/mail` ou `/ingest` |
| `read` | `.env`, `.venv/**` en `deny` (Eliza, Chef, Grok) | Pas de secret ni de dépendance dans le contexte |
| `edit` | `"*": deny` puis allow ciblés (voir tableau des agents) | Chaque agent n'écrit que sa zone ; personne n'écrit `sources/` |
| `bash` | `"*": deny`, puis `python *`, `pip *`, `powershell *`, `cmd *`, `pandoc *` en `deny` | Pas de script improvisé ni d'installation |
| `bash` | `*personal_memory_control*`, `*../*`, `` *`* ``, `*$(*`, `*>*` en `deny` | Le contrôleur mémoire est réservé à l'humain ; pas d'échappement de chemin ni de redirection |
| `bash` (ingest, deliver) | allow ancrés sur `scripts/extract.py` et `scripts/write_office.py` | Décision du 14/11/2026 : seuls ces deux replis restent possibles |
| `external_directory` | `"*": deny`, puis `{{AGENT_LAB_HOME}}/**` en `allow` | Ne pas sortir du dossier ouvert ; Eliza peut lire le harnais |
| `task` | `ingest`, `deliver`, `qa` en `allow` ; `vision` en `deny` ; reste en `ask` (global) ou `deny` (Eliza) | Délégation encadrée |
| `memoire_memory_*` | `ask` pour Eliza et Chef, `deny` pour les autres | Chaque accès au profil est approuvé |
| `lab_wiki_stage` | `ask` | Ancrer une page wiki écrit dans l'affaire |
| `webfetch`, `websearch`, `scix_*`, `papers_*` | `ask` sur une liste, `deny` sinon ; ajustés selon `LAB_WEB` | Rien ne part sur le web sans accord ([Sources externes](10-sources-externes.md)) |

## Les plugins Kilo, deuxième ligne

`config/kilo-plugin/` est copié par `detect_kilo.py --apply` dans le dossier
`plugin/` de la config Kilo :

- `lab-draft-guard.mjs` : refuse l'écriture d'un brouillon long sans reprise,
  ou d'un second `## ` dans le même tour (messages « Écriture refusée… »,
  voir [depannage.md](../depannage.md)) ;
- `lab-store.mjs` : historique des Markdown d'affaire dans `.agentlab/`, au
  format git, sans `git.exe` ;
- `case-gitignore.mjs`, `lab-versions.ts` : présents dans le dépôt ; rôle
  exact **à vérifier** (d'après `kilo.base.jsonc`, `lab-versions` versionne
  les Markdown d'affaire dans `.agentlab`).

## Règles de conduite

- Un `Permission denied` sur `sources/*.pdf` est **voulu** : passer le chemin
  à `doc_extract`, ne pas élargir `permission.read`.
- Après toute modification de permissions : `detect_kilo.py --apply`,
  redémarrer VS Code, rejouer [ACCEPTANCE.md](../ACCEPTANCE.md).
- Les tests `tests/test_config.py` valident la config générée contre le
  schéma Kilo figé (`config/kilo.schema.json`).
