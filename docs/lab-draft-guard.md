# lab-draft-guard : garde des brouillons longs

Ce document explique la garde des brouillons longs d'agent-lab : d'abord en langage naturel pour l'utilisateur, ensuite en détail technique pour la maintenance.

Fichiers concernés :
- `config/kilo-plugin/lab-draft-guard.mjs` : les règles (logique pure, testée par Node) ;
- `config/kilo-plugin/lab-versions.ts` : le plugin Kilo qui appelle ces règles ;
- `config/kilo-plugin/lab-draft-guard.test.mjs`, `reprise-attente.test.mjs`, `reprise-statut-shared.test.mjs` : les tests.

---

## 1. En langage naturel

### À quoi ça sert

Une note technique longue écrite d'un seul trait par un agent est difficile à relire, et l'agent perd le fil quand sa conversation devient trop longue. La garde impose donc un rythme simple : **une section à la fois, sous ton contrôle**, avec un fichier de reprise qui dit où on en est.

La garde n'utilise aucun LLM. Ce sont des règles fixes : compter les titres `## `, lire des cases à cocher, comparer des nombres. Elle donne toujours la même réponse dans la même situation.

### Quand elle agit

Elle n'agit pas seule. Le plugin Kilo `lab-versions` (copié dans la configuration Kilo par `python config\detect_kilo.py --apply`) l'appelle à deux moments.

**1. Avant chaque écriture de l'agent dans une note de `output/`.**
La garde imagine le fichier tel qu'il serait après la modification, puis compte les sections `## `.

- Les fichiers `NOTES.md`, `REPRISE.md` et tout ce qui est dans `output/reprise/` ne sont pas concernés.
- **Note sans fichier de reprise** : l'agent peut écrire jusqu'à 3 sections. Au-delà, l'écriture est refusée avec la consigne : créer `output/reprise/<nom>.md` (une case par section), poser une seule section, la cocher dans la reprise, puis s'arrêter.
- **Note avec fichier de reprise** : l'agent ne peut ajouter qu'**une** section par tour. Un petit fichier compteur, `output/reprise/<nom>.palier`, retient jusqu'où il a le droit d'aller. Seule la commande `/reprendre` fait avancer ce compteur, et l'agent n'a pas le droit de modifier ce fichier. C'est donc toi qui donnes le rythme : une section par `/reprendre`.

Au même moment, et indépendamment de la garde, le plugin enregistre l'état de l'affaire dans `.agentlab` avant l'écriture, et refuse qu'un fichier existant soit réécrit en entier (l'agent doit le modifier par retouches).

**2. Quand Kilo compacte la conversation.**
Quand la conversation devient trop longue, Kilo la remplace par un résumé. Ce résumé peut déformer l'état du travail : un point « à confirmer » devient une conclusion, un résultat acquis est oublié. La garde ajoute donc au résumé un court rappel :
- la liste des reprises en cours, avec l'avancement (par exemple `3/7, 2 en attente`) ;
- la consigne de relire `NOTES.md` puis la reprise de la note avant toute modification ;
- la règle qu'un point « En attente » ne se traite que sur ton choix.

### Ses limites

- Elle ne compte que les titres `## ` (les `###` ne comptent pas).
- Une erreur interne de la garde ne bloque jamais l'agent : c'est un garde-fou, pas un verrou.
- Elle ne surveille que les outils d'écriture de fichiers de Kilo (`write`, `edit`, `multiedit`, `apply_patch`). Le shell est en refus par défaut, ce qui ferme l'autre voie.

---

## 2. Explication technique

### Branchement dans Kilo

`lab-versions.ts` exporte le plugin `LabVersions` qui déclare deux hooks Kilo :

| Hook Kilo | Rôle |
|---|---|
| `tool.execute.before` | Avant un outil : instantané `.agentlab`, refus de `write` sur un fichier existant, puis `enforceDraftGuard()` |
| `experimental.session.compacting` | À la compaction : pousse `compactionContext(directory)` dans `output.context` |

Les deux hooks sont dans des `try/catch` ou ne lèvent d'erreur que volontairement : le hook de compaction est expérimental côté Kilo et ne doit jamais bloquer la session.

### Cibles

- `target(abs)` (plugin) : un fichier est dans une affaire si sa racine contient `NOTES.md` et un dossier `sources/`. Seuls `NOTES.md`, les `.md` et les `.palier` sous `output/` sont retenus.
- `isDraftGuardTarget(relPath)` : la garde ne s'applique qu'aux `output/**.md`, sauf `NOTES.md`, `REPRISE.md` et `output/reprise/**`.
- `isPalierFile(relPath)` : toute écriture de l'agent sur `output/reprise/*.palier` est refusée (`PALIER_FILE_BLOCK_MESSAGE`).

### Projection du résultat

`projectMarkdownAfterTool(tool, args, before)` calcule le contenu après l'outil :
- `write` : le contenu fourni (`content`, `text`, `markdown` ou `body`) ;
- `edit` : remplace la première occurrence de `oldString` par `newString` ;
- `multiedit` : applique les remplacements dans l'ordre ;
- sinon, ou si un texte à remplacer est introuvable : `null`.

Pour `apply_patch`, le plugin utilise `countPatchH2Delta()` (lignes `+## ` moins lignes `-## `) et fabrique un contenu approché (`afterFromPatch`).

Si la projection vaut `null`, la garde ne décide pas et l'écriture passe (voir « Évolutions »).

### Décision

`draftWriteBlocked(relPath, before, after, reprisePresent, palier)` :

| Situation | Règle | Message |
|---|---|---|
| Pas de reprise | refus si plus de 3 `## ` après écriture | `DRAFT_BLOCK_MESSAGE` |
| Reprise, plus d'une section ajoutée | refus | `DRAFT_BLOCK_MESSAGE` |
| Reprise, une section ajoutée | refus si total > palier + 1 (palier = sections avant si pas de `.palier`) | `PACE_BLOCK_MESSAGE` |
| Autres cas | autorisé | — |

`reprisePresent` (plugin) : vrai si `output/reprise/<stem>.md` existe, ou si l'ancien `output/REPRISE.md` cite le livrable (`legacyRepriseNames`).

`palierToPersist()` : au premier ajout de section en régime long, sans `.palier`, le plugin fige le compteur actuel dans `output/reprise/<stem>.palier`. Ensuite, seul `reprise.py` (via `/reprendre --select`) avance le palier.

### Lecture d'une reprise

- `repriseCases(text)` lit les cases `- [x]` / `- [ ]` (regex jumelle de `CASE_RE` dans `reprise.py`). Les cases situées sous une ligne « En attente » vont dans `attenteOuverts` (si non cochées), les autres comptent comme sections (`k` cochées sur `n`).
- `repriseStatutEnCours(text)` : une reprise est en cours si elle porte `Statut : en cours` (tolérant au gras, aux accents, aux guillemets), ou s'il reste des sections non cochées, ou des points en attente ouverts. Cette règle doit rester identique à `reprise.py` (test partagé `reprise-statut-shared.test.mjs`).

### Contexte de compaction

`compactionContext(directory)` parcourt `output/reprise/*.md`, garde les reprises en cours, les trie, et renvoie un tableau d'une chaîne :

> Reprises en cours dans cette affaire : output/reprise/a.md (3/7, 2 en attente). Après ce résumé, relis NOTES.md puis la reprise de la note en cours (sinon demande laquelle à l'utilisateur) avant tout edit. Un point « En attente » ne se traite que sur choix de l'utilisateur.

Toute erreur renvoie `[]`.

### Évolutions en cours (PR #29)

- Ajout au contexte de compaction des consignes issues de CompAct-Bench (arXiv 2611.25673) : recopier tels quels les points ouverts et valeurs à confirmer, relire la reprise avant d'écrire, section « Preuves consultées » au format `chemin#page:N`.
- Refus d'une modification non vérifiable (projection `null`) sur une note qui a une reprise.
- Injection des consignes générales de compaction même sans reprise en cours.

Les sections ci-dessus seront mises à jour quand ces évolutions seront fusionnées.
