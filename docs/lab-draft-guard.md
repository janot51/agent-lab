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
Quand la conversation devient trop longue, Kilo la remplace par un résumé. Ce résumé peut déformer l'état du travail : un point « à confirmer » devient une conclusion, un résultat acquis est oublié. Dans une **affaire** (`NOTES.md` et dossier `sources/`), la garde injecte toujours un court bloc CompAct (points ouverts recopiés tels quels, résultats acquis, section finale « Preuves consultées », puis la consigne de **demander avant tout outil ou écriture** si tu veux lister les consignes et décisions retenues avec leur source ou continuer la tâche ; en mode liste, l'agent doit relire `NOTES.md` et la reprise si elle est active, en séparant ce qui est sur disque de ce qui ne vit que dans le résumé). S'il y a des **reprises en cours**, le même rappel ajoute aussi la liste avec l'avancement, la consigne de relire `NOTES.md` et `output/reprise/<nom>.md` avant d'écrire dans le livrable, et la règle qu'un point « En attente » ne se traite que sur ton choix.

### Ses limites

- Elle ne compte que les titres `## ` (les `###` ne comptent pas).
- Sur une note qui a une reprise, si l'agent propose un `edit` ou `multiedit` dont la garde ne peut pas prévoir le résultat (texte à remplacer introuvable), l'écriture est **refusée** : il doit découper la modification. Sans reprise, ce cas passe comme avant.
- Une erreur interne de la garde ne bloque jamais l'agent : c'est un garde-fou, pas un verrou (sauf refus volontaire ci-dessus).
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

Si la projection vaut `null` : sur une cible `isDraftGuardTarget` **avec** reprise, `draftUnverifiableBlocked()` renvoie `UNVERIFIABLE_BLOCK_MESSAGE` et le plugin refuse l'outil ; sans reprise ou hors cible, l'écriture passe comme avant. `apply_patch` utilise `afterFromPatch`, qui ne produit pas `null` (seulement un delta de `## `).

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

`isCaseDirectory(directory)` exige `NOTES.md` et un dossier `sources/`. Hors affaire : `[]`.

Dans une affaire, `compactionContext(directory)` renvoie toujours au moins `compactionRexGeneralBlock()` : `COMPACTION_REX_OPEN`, `COMPACTION_REX_PREUVES` et `COMPACTION_REX_POST_CHECK` (question avant tout outil ou écriture ; si liste : `NOTES.md` + reprise active, fichiers vs résumé). S'il existe des reprises en cours sous `output/reprise/*.md`, une chaîne unique ajoute la liste triée, les consignes de relecture et `compactionRexBlock(active)` (même fermeture + `compactionRepriseRelireHint`). Aucun verrou `tool.execute.before` supplémentaire : consigne injectée seulement. Toute erreur renvoie `[]` sans lever d'exception.

### État actuel (PR #29, brouillon)

- Consignes CompAct injectées à chaque compaction dans une affaire, avec ou sans reprise en cours, y compris `COMPACTION_REX_POST_CHECK`.
- Refus `UNVERIFIABLE_BLOCK_MESSAGE` quand la projection est `null` sur un livrable `output/` qui a sa reprise.
- Référence utilisateur : section Compaction dans [usage.md](usage.md).
