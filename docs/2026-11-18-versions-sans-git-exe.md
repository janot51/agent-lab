# Plan : versions d’affaire sans git.exe

Implémenté et fusionné dans `master` le 18 novembre 2026 (`87d93d8`,
correctif de verrou `31f71f5`). Chronos avant / après sur le PC perso, et
protocole à rejouer au bureau :
[2026-11-18-ouverture-kilo-temps.md](2026-11-18-ouverture-kilo-temps.md).

> **Révision après relecture (18/11/2026).** Second avis intégré. Marques :
> **[V]** vérifié (code du dépôt, code Kilo 7.8.27, doc ou essai git 2.47.3 /
> ripgrep 14.1.1) ; **[A]** affirmé, à confirmer sur le poste.
>
> 1. Store partagé : le snapshot enregistre les suppressions (arbre construit
>    depuis le worktree seul) ; test ajouté.
> 2. Store partagé : verrou `refs/heads/master.lock`, écritures par fichier
>    temporaire puis renommage, nouvel essai si la ref a bougé ; test de
>    concurrence plugin + cite.
> 3. Nouvelle section « Recherche de Kilo » : `.agentlab/.ignore` (`*`) ;
>    décision à prendre sur `sources/`.
> 4. Le `.gitignore` marqué reste écrit pour les affaires neuves (cohérence
>    avec `versions.js` L49-55).
> 5. Migration robuste : réessai puis abandon sans dommage, migration
>    simultanée, coexistence `.git` + `.agentlab`, refus des packs, marqueur
>    renforcé.
> 6. Corrigé : `git log` et le clone restent possibles avec `--git-dir` ;
>    `gc.auto=0` est gardé.
> 7. « `.git` dans l’affaire ou un dossier parent » ; mesure du PC perso
>    marquée [A].
> 8. Nouvelle section « Alternatives écartées ».
> 9. Apply : plugin et extension cite déployés ensemble, aucun `git init`,
>    recette réelle dans `kilo.exe` au bureau.

**Objectif.** Garder le surlignage dans l’aperçu Markdown et les trois
commandes de la barre (valider, refuser, restaurer), plus la photo automatique
avant écriture d’agent. Supprimer l’inconvénient `git.exe` / antivirus du
poste de bureau : Kilo ne doit plus voir de `.git` dans l’affaire ni dans un
de ses dossiers parents.

**Contexte.** Mesures du 10 novembre (`docs/archive/2026-11-10-ouverture-kilo.md`) et
comparaison du 18 novembre sur le PC perso. Le `GET /config` du panneau Kilo
prend 5 à 6 s au bureau parce que Kilo lance plusieurs `git.exe` (~1 s chacun,
887 à 1 339 ms dans le tableau du 10/11) dès qu’il trouve un `.git` dans
l’affaire **ou dans un dossier parent** : la recherche remonte jusqu’à la
racine du disque [V] (Kilo 7.8.27 `packages/core/src/git.ts` L184-202,
`fs-util.ts` L162-176 ; `project.ts` L113-115 ajoute `remote get-url
origin`). Sur le PC perso, les mêmes commandes git prendraient ~30 ms et le
`GET /config` 0,3 s : mesure du 18/11 non jointe au dépôt [A]. Le coût vient
du lancement d’un programme sous l’antivirus, pas de git lui-même.
`models.dev` n’est pas le goulot.

L’aperçu cite lit déjà l’historique en JavaScript
(`editors/vscode-cite/git-store.js`), sans `git.exe`. Le plugin
`config/kilo-plugin/lab-versions.ts` appelle encore `git` et pose ce `.git`.
C’est ce dossier que Kilo inspecte à l’ouverture.

```mermaid
flowchart TD
  kiloInit["Ouverture du panneau Kilo"]
  hasGit{".git dans l'affaire ou un dossier parent ?"}
  spawnGit["Plusieurs git.exe"]
  configOk["GET /config sans git.exe"]
  kiloInit --> hasGit
  hasGit -->|"oui aujourd hui"| spawnGit
  hasGit -->|"non apres chantier"| configOk
```

## Pour Vivian

Aujourd’hui, chaque affaire documentaire devient un petit dépôt git. Kilo le
voit, lance `git.exe`, l’antivirus du bureau taxe chaque lancement, le panneau
reste sur « Chargement ». L’aperçu Markdown, lui, n’utilise déjà pas `git.exe`.

Après le chantier, l’historique vit dans un dossier `.agentlab` à la racine de
l’affaire. Kilo ne le reconnaît pas. Vous gardez :

- le surlignage dans l’aperçu Markdown de `NOTES.md` et des `output/*.md` ;
- **valider les changements** ;
- **refuser les changements** (revenir à la version validée) ;
- **restaurer une version** (liste datée) ;
- la photo automatique avant qu’Eliza modifie un Markdown, un Word ou un PDF.

Le format reste celui de git. Seul `git log` tapé tel quel dans le dossier ne
trouve plus le dépôt. `git --git-dir=.agentlab log` fonctionne, et
`git clone <affaire>\.agentlab <copie>` aussi [V]. Ce n’est pas ce que les
boutons utilisent.

Les affaires déjà ouvertes : au premier passage (ouverture de l’aperçu, ou
prochaine écriture d’agent), le `.git` de l’affaire est renommé en `.agentlab`
s’il est bien le nôtre (marqueur agent-lab). Rien à faire à la main. Un dépôt
git étranger, sans ce marqueur, n’est pas touché. S’il est dans l’affaire ou
dans un dossier parent, Kilo continuera à lancer `git.exe` : cas hors sujet
pour de la doc. Si le renommage échoue (fichier tenu ouvert par l’antivirus,
par exemple), rien n’est perdu : l’affaire reste comme aujourd’hui et le
renommage sera retenté au passage suivant.

Ingestion, extraits, `/reprendre`, carte de note, clics PDF : inchangés.

Après installation : `detect_kilo.py --apply`, fermer puis rouvrir Kilo, et
réinstaller ou recopier l’extension cite **en même temps** si le paquet
VS Code n’est pas rechargé depuis le dépôt.

## Pour l’agent qui implémente

### Règles du harnais (rappel)

Rien d’inventé sur Kilo : tout comportement Kilo cité ici renvoie au code
7.8.27 ou est marqué [A]. Pas de dépendance ajoutée (`node:fs`, `node:path`,
`node:zlib`, `node:crypto` seulement). Pas de `subtask:true`, `--auto` ni
`kilo run`. Aucun test supprimé ou affaibli : les fixtures `.git` deviennent
`.agentlab` sans perdre de cas. Permissions Kilo inchangées. Fonctions
protégées (`CITE_RE`, `_CITE_MATCHERS`, `citations_in`, `cite_label`,
`claim_numbers`, `visible_lines`) non touchées.

### Décision figée

- Dossier unique : `.agentlab` à la racine de l’affaire (même contenu
  qu’aujourd’hui sous `.git` : `objects/`, `refs/`, `HEAD`, `config`,
  `agentlab-valide/`, plus `.ignore`, voir « Recherche de Kilo »).
- Format d’objets inchangé : `editors/vscode-cite/git-store.js` change surtout
  `gitDir()`. Les commits écrits en JS passent `git fsck --strict` [V].
- Zéro `git.exe` dans le harnais affaire : supprimer `execFile("git", …)` de
  `config/kilo-plugin/lab-versions.ts`. Le nouveau code ne fait **jamais**
  `git init` ni aucun autre appel à `git.exe`.
- `snapshot: false` dans `config/kilo.base.jsonc` reste : filet si un vrai
  `.git` existe encore.
- Ne pas retirer le garde-fou `write` d’un Markdown existant ni
  `enforceDraftGuard` : hors git, à garder.

### Alternatives écartées

Kilo teste lui-même l’existence du nom `.git` (`fs-util.ts` L168) [V]. Le
problème vient de cette détection inconditionnelle de Kilo, pas de git.

- **(a) Garder `git.exe` avec `--git-dir=.agentlab --work-tree=<affaire>`.**
  Règle l’ouverture du panneau sans nouveau code d’écriture : git garde ses
  verrous, son écriture atomique et l’enregistrement des suppressions [V].
  Mais chaque `git.exe` coûte ~1 s au bureau, soit ~2 s par écriture d’agent
  (`add` + `commit`). Écartée pour ce coût répété à chaque écriture. En
  contrepartie, le store JS doit refaire ce que git garantissait (voir
  « Store partagé »).
- **(b) Fichier `.git` pointant ailleurs (`gitdir: …`, ce que crée
  `git init --separate-git-dir`).** Kilo teste seulement que le nom existe :
  un fichier `.git` déclenche les mêmes `git.exe` [V]. Inefficace.
- **(c) `GIT_DIR`, `GIT_CEILING_DIRECTORIES`, `--separate-git-dir`.** Sans
  effet sur la détection de Kilo, qui ne passe pas par git pour trouver
  `.git` [V].

Raison du choix : seul le renommage du dossier supprime la détection côté
harnais, et seul le store JS supprime aussi le coût des `git.exe` à chaque
écriture d’agent.

### Store partagé

Le plugin copié dans `~/.config/kilo/plugin/` n’a accès qu’aux `.ts` / `.mjs`
de `config/kilo-plugin/` (`config/detect_kilo.py`, `install_plugins`).
L’extension cite est du CommonJS synchrone.

- Extraire la logique de `git-store.js` vers `config/kilo-plugin/lab-store.mjs` :
  `gitDir(root) = path.join(root, ".agentlab")`, plus `ensureStore(root)`
  (crée `objects`, `refs/heads`, `HEAD` → `ref: refs/heads/master`,
  `config` avec `gc.auto=0`, et `.ignore`), `commitFiles`, `readHead`,
  `readFileAt`, `firstCommit`, `logFile`.
- Sauter un commit si l’arbre est identique au parent (aujourd’hui
  `git commit` échoue sans changement [V] : garder ce silence).
- **Suppressions.** Aujourd’hui `commitFiles` recopie les fichiers du commit
  parent absents de la liste (`git-store.js` L324-335) : un fichier supprimé
  reste dans l’historique [V], alors que `git add -- NOTES.md output
  .gitignore` (`lab-versions.ts` L216) enregistre la suppression. Le snapshot
  construit donc chaque arbre **à partir des seuls fichiers présents** dans
  l’arbre suivi (`NOTES.md`, `output/**/*.md`, `.gitignore`), sans recopier
  l’arbre précédent. Si `commitFiles` garde un mode « fusion » pour un autre
  appelant, il doit être explicite et non utilisé par le snapshot.
- **Écritures concurrentes.** Demain, `kilo.exe` (plugin) et VS Code (cite)
  écriront le même `refs/heads/master` en JS ; `busyRoots` (`versions.js`
  L28, L240-252) ne protège qu’un seul processus [V]. Aujourd’hui git.exe pose
  ses verrous ; le store JS doit faire pareil, sur le modèle de git :
  1. Écrire chaque objet dans un fichier temporaire du même dossier, puis le
     renommer vers son nom final (un objet déjà présent est identique : on
     garde l’existant).
  2. Prendre le verrou en créant `refs/heads/master.lock` en création
     exclusive (`wx`, comme le fichier `.lock` de git).
  3. Sous verrou, relire `refs/heads/master`. S’il a bougé depuis la lecture
     du parent, refaire l’arbre et le commit sur le nouveau parent (ou sauter
     si l’arbre est identique).
  4. Écrire le nouveau SHA dans le `.lock`, puis le renommer sur
     `refs/heads/master`.
  5. Si le verrou est déjà pris : réessayer quelques fois avec une courte
     attente, puis abandonner **sans dommage** (aucune ref modifiée, message
     clair dans le journal du plugin ou une notification cite). Ne jamais
     supprimer automatiquement un `.lock` d’un autre programme.
- `lab-versions.ts` importe `lab-store.mjs` et n’appelle plus `git`.
- `editors/vscode-cite/git-store.js` devient un port CJS du même module,
  `gitDir` = `.agentlab`. Commentaire en tête des deux fichiers : même contrat,
  ne pas diverger. Les tests des deux côtés couvrent commit / journal / skip
  identique / suppression / verrou, et un test de parité vérifie que les deux
  modules produisent les mêmes SHA pour les mêmes entrées.

### Recherche de Kilo

Kilo `grep` lance `rg --hidden --glob=!**/.git/**` (`packages/core/src/
ripgrep.ts` L295-301) : il n’exclut que `.git` [V]. Deux effets du
renommage, vérifiés avec ripgrep 14.1.1 [V] :

1. Le miroir `.agentlab/agentlab-valide/*.md` (texte) sortirait dans les
   résultats d’Eliza. Correctif : `ensureStore` (et la migration) écrivent
   `.agentlab/.ignore` contenant `*`. Vérifié : il masque tout `.agentlab`.
2. Hors dépôt git, ripgrep n’applique plus le `.gitignore` de l’affaire
   (`/*` sauf `NOTES.md` et `output`). `grep` et `glob` verraient alors aussi
   `sources/` et le reste de l’affaire.

**Décision à prendre par janot51 : `grep` / `glob` doivent-ils voir
`sources/` ?** Option par défaut proposée, **à confirmer par janot51** : un
fichier `.ignore` à la racine de l’affaire, reprenant les exclusions du
`.gitignore` marqué, pour garder exactement le périmètre d’aujourd’hui. Si
janot51 préfère qu’Eliza cherche dans `sources/`, ne pas écrire ce fichier
et le noter dans la doc. Ne pas implémenter ce point avant la réponse.

Tests (ripgrep lancé sur une affaire temporaire avec les mêmes options que
Kilo) : `.agentlab/agentlab-valide/NOTES.md` n’apparaît pas ; selon la
décision, `sources/x.txt` apparaît ou non.

### Migration `.git` → `.agentlab`

Fonction unique, appelée depuis le plugin (`ensureRepo` / avant `snapshot`) et
depuis cite (`versionedDoc` / `snapshot`). Plugin et cite peuvent l’appeler en
même temps ; chacun doit tolérer que l’autre ait déjà migré.

1. Si `.agentlab` existe et `.git` est absent : déjà migré, ne rien faire
   (succès).
2. Si `.agentlab` et `.git` existent tous les deux (ancien plugin, déploiement
   partiel) : ne rien toucher et **signaler** (journal du plugin,
   notification cite) que Kilo restera lent tant que ce `.git` existe.
3. Si `.git` existe seul et que c’est le nôtre : marqueur actuel (`.gitignore`
   contient `# agent-lab : versionnage des Markdown de l'affaire`, ou
   `.git/agentlab-valide/.ok`) **et** pas de section `[remote` dans
   `.git/config` **et** auteur du commit HEAD = `agent-lab
   <agent-lab@local>` (si aucun commit n’existe encore, les deux premiers
   critères suffisent).
   - Si `.git/objects/pack/` contient des `*.pack` : refuser, avec un message
     clair (historique compressé, illisible par le store JS
     (`git-store.js` L5-7) [V]). Ne rien renommer.
   - Sinon : `rename` `.git` → `.agentlab`, puis écrire `.agentlab/.ignore`
     et garder `gc.auto=0` dans `.agentlab/config`.
   - Si Windows refuse le renommage (EPERM / EBUSY / EACCES, handle ouvert
     par l’antivirus, l’extension Git de VS Code ou un `git.exe`) [A, à
     tester sur le poste] : réessai borné (quelques essais, courte attente),
     puis abandon sans dommage ; le `.git` reste intact et utilisable, nouvel
     essai au passage suivant.
   - Si le renommage échoue parce que `.git` a disparu et que `.agentlab`
     existe (l’autre programme a migré entre-temps) : succès.
4. Sinon : ne pas toucher (dépôt étranger).

Après migration, plus de `.git` dans l’affaire : Kilo ne lance plus
`git.exe` au `GET /config` (sauf `.git` dans un dossier parent).

### Branchements à mettre à jour

- `config/kilo-plugin/lab-versions.ts` : `ensureRepo` = `ensureStore` +
  migration ; `snapshot` = commit construit depuis le worktree seul
  (`NOTES.md` + `output/**/*.md` + `.gitignore`), suppressions comprises.
  Plus de `git init` (L129-131) ni d’`execFile("git")`.
- `config/kilo-plugin/case-gitignore.mjs` : le test `existsSync(.git)` devient
  `.agentlab`. **Le `.gitignore` marqué continue d’être écrit pour les
  affaires neuves**, comme aujourd’hui : `editors/vscode-cite/versions.js`
  L49-55 refuse un document si `repairCaseGitignore` échoue, donc sans ce
  fichier une affaire neuve perdrait surlignage et commandes [V]
  (`case-ignore.js` L159-203). Cette option ne change aucune règle de
  l’extension. Alternative écartée pour l’instant : remplacer cette porte par
  « `.agentlab` existe » (touche la logique de l’extension).
- `editors/vscode-cite/versions.js` : tous les `path.join(root, '.git', …)` →
  `.agentlab` (miroir `agentlab-valide`, `config`). **Garder `disableGc` sur
  `.agentlab/config` (`gc.auto=0`)** : sans git.exe il n’y a plus de
  `gc --auto`, mais un `git --git-dir=.agentlab gc` lancé à la main créerait
  des packs que le store JS ne lit pas [V].
- `editors/vscode-cite/case-ignore.js` : même chemin `.agentlab`.
- Commentaire `snapshot: false` dans `config/kilo.base.jsonc` : le plugin ne
  fait plus de dépôt git ; le drapeau reste contre un `.git` étranger.
- Doc courte dans `docs/archive/2026-11-10-ouverture-kilo.md` ou `docs/usage.md` :
  historique dans `.agentlab`, plus de `git.exe` pour ces fonctions,
  `git --git-dir=.agentlab log` pour consulter à la main. Pas de roman.

### Tests

- Adapter `editors/vscode-cite/git-store.test.js` et
  `editors/vscode-cite/case-ignore.test.js` : fixtures `.agentlab`, plus `.git`,
  sans perdre de cas.
- Suppression : un fichier présent au commit N puis supprimé du worktree
  n’est plus dans l’arbre du commit N+1.
- Concurrence : deux écritures simultanées (un processus plugin `lab-store.mjs`
  + un processus cite `git-store.js`, ou deux processus Node) sur la même
  affaire ne perdent aucun commit (les deux sont dans l’historique, ref
  valide). Verrou déjà pris et jamais libéré → abandon propre, ref inchangée.
- Parité ESM / CJS : mêmes entrées → mêmes SHA de blob, d’arbre et de commit
  (date et auteur fixés).
- Migration : racine temporaire avec `.git` + marqueur → après appel,
  `.agentlab` présent, `.git` absent, `.agentlab/.ignore` présent,
  `gc.auto=0` gardé, `readHead` / miroir encore lisibles.
- Migration déjà faite par l’autre programme (`.agentlab` présent, `.git`
  absent) → succès, rien modifié.
- Coexistence `.git` + `.agentlab` → rien modifié, signalement émis.
- Packs : `.git/objects/pack/x.pack` présent → refus, `.git` intact.
- Renommage refusé (simulé : `rename` qui lève EPERM) → réessais puis
  abandon, `.git` intact.
- Tests négatifs : `.git` sans marqueur ni miroir → inchangé ; `.git` avec
  marqueur mais `[remote "origin"]` dans `config` → inchangé ; auteur HEAD
  différent → inchangé.
- Affaire neuve : `.gitignore` marqué écrit, `versions.js` accepte le
  document (surlignage actif).
- Recherche : voir « Recherche de Kilo ».
- Test plugin Node : `lab-store.mjs` + `lab-versions` snapshot sans binaire
  `git` (`PATH` sans `git.exe`).
- `config/kilo-plugin/case-gitignore.test.mjs` : chemins `.agentlab`.
- `tests/test_cite_preview.py` : ajouter le nouveau fichier de test s’il n’est
  pas déjà globé.
- `tests/test_config.py` : `install_plugins` copie `lab-store.mjs` (comme
  `lab-versions.ts`).

Lancer `node --test` sur les JS cite + mjs plugin, et le sous-ensemble pytest
concerné. Ces tests Node ne prouvent pas le comportement dans le runtime de
`kilo.exe` (probablement Bun [A]) : voir la recette manuelle.

### Apply

Changement de `config/kilo-plugin/*.ts|mjs` : depuis la racine, une fois
l’édition terminée :

```powershell
.\.venv\Scripts\python.exe config\detect_kilo.py --apply
```

Ne pas éditer `kilo.jsonc` à la main. Annoncer le chemin du `.bak-*` et
demander de fermer puis rouvrir Kilo.

**Déployer le plugin et l’extension cite ensemble.** Un ancien plugin sur une
affaire migrée referait `git init` (`lab-versions.ts` L129-131) et recréerait
un `.git` à côté de `.agentlab` [V]. Recopier l’extension cite selon
`docs/install.md` dans le même temps si VS Code charge encore l’ancien
`git-store.js`.

**Recette manuelle avant de déclarer fini**, dans `kilo.exe` sur le poste du
bureau, sur une affaire existante (avec `.git` marqué) et une affaire neuve :

1. ouverture du panneau Kilo : plus de « Chargement » de 5 à 6 s, aucun
   `git.exe` lancé ;
2. écriture d’agent (Eliza modifie `NOTES.md`) : photo prise, nouveau commit
   dans `.agentlab`, aucun `.git` recréé ;
3. surlignage dans l’aperçu, puis valider / refuser / restaurer ;
4. recherche Eliza (`grep`) : le miroir `.agentlab` n’apparaît pas ;
   `sources/` conforme à la décision de janot51.

### Hors périmètre

- Exclusion antivirus, fenêtre VS Code factice, retrait de git du PATH.
- Affaire qui est déjà un vrai dépôt git (code), ou rangée sous un dossier
  parent qui en contient un : Kilo paiera encore `git.exe` ; on ne le masque
  pas.
- Premier token / « considering next steps ».

### Checklist d’implémentation

- [ ] `lab-store.mjs` (`.agentlab`, `ensureStore` avec `config` `gc.auto=0` et `.ignore`, `commitFiles` sans commit vide et avec suppressions) et `git-store.js` CJS aligné
- [ ] Verrou `refs/heads/master.lock`, objets et ref par fichier temporaire puis renommage, nouvel essai si la ref a bougé, abandon sans dommage
- [ ] Migration `.git` → `.agentlab` si marqueur renforcé ; réessai puis abandon ; packs refusés ; coexistence signalée ; dépôt étranger intact
- [ ] `lab-versions.ts` : plus d’`execFile git` ni de `git init` ; snapshot + ensure via `lab-store`
- [ ] `.gitignore` marqué toujours écrit pour les affaires neuves
- [ ] Décision de janot51 sur `sources/` dans `grep` / `glob`, puis `.ignore` racine ou non
- [ ] `versions.js` (`disableGc` gardé sur `.agentlab/config`), `case-ignore.js`, tests : chemins `.agentlab`, tests de suppression, concurrence, parité, migration, recherche
- [ ] Commentaire `kilo.base.jsonc` + note d’usage ; `detect_kilo.py --apply` ; dire le `.bak-*` ; extension cite recopiée en même temps
- [ ] Recette manuelle dans `kilo.exe` au bureau (panneau, écriture agent, surlignage, recherche Eliza)
