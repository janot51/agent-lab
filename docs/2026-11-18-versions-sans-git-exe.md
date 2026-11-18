# Plan : versions d’affaire sans git.exe

Proposition à valider, pas encore implémentée. 18 novembre 2026.

**Objectif.** Garder le surlignage dans l’aperçu Markdown et les trois
commandes de la barre (valider, refuser, restaurer), plus la photo automatique
avant écriture d’agent. Supprimer l’inconvénient `git.exe` / antivirus du
poste de bureau : Kilo ne doit plus voir de dossier `.git` à la racine de
l’affaire.

**Contexte.** Mesures du 10 novembre (`docs/2026-11-10-ouverture-kilo.md`) et
comparaison du 18 novembre sur le PC perso. Le `GET /config` du panneau Kilo
prend 5 à 6 s au bureau parce que Kilo lance plusieurs `git.exe` (~1 s chacun)
dès qu’il trouve un `.git`. Sur le PC perso les mêmes commandes git prennent
~30 ms et le `GET /config` 0,3 s. `models.dev` n’est pas le goulot.

L’aperçu cite lit déjà l’historique en JavaScript
(`editors/vscode-cite/git-store.js`), sans `git.exe`. Le plugin
`config/kilo-plugin/lab-versions.ts` appelle encore `git` et pose ce `.git`.
C’est ce dossier que Kilo inspecte à l’ouverture.

```mermaid
flowchart TD
  kiloInit["Ouverture du panneau Kilo"]
  hasGit{"Dossier .git a la racine ?"}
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

Vous perdez seulement un vrai dépôt git dans l’affaire : plus de `git log` dans
un terminal sur ce dossier, plus de clone. Ce n’est pas ce que les boutons
utilisent.

Les affaires déjà ouvertes : au premier passage (ouverture de l’aperçu, ou
prochaine écriture d’agent), le `.git` de l’affaire est renommé en `.agentlab`
s’il est bien le nôtre (marqueur agent-lab). Rien à faire à la main. Un dépôt
git étranger, sans ce marqueur, n’est pas touché. S’il est à la racine de
l’affaire, Kilo continuera à lancer `git.exe` : cas hors sujet pour de la doc.

Ingestion, extraits, `/reprendre`, carte de note, clics PDF : inchangés.

Après installation : `detect_kilo.py --apply`, fermer puis rouvrir Kilo, et
réinstaller ou recopier l’extension cite si le paquet VS Code n’est pas
rechargé depuis le dépôt.

## Pour l’agent qui implémente

### Décision figée

- Dossier unique : `.agentlab` à la racine de l’affaire (même contenu
  qu’aujourd’hui sous `.git` : `objects/`, `refs/`, `HEAD`,
  `agentlab-valide/`).
- Format d’objets inchangé : `editors/vscode-cite/git-store.js` change surtout
  `gitDir()`.
- Zéro `git.exe` dans le harnais affaire : supprimer `execFile("git", …)` de
  `config/kilo-plugin/lab-versions.ts`.
- `snapshot: false` dans `config/kilo.base.jsonc` reste : filet si un vrai
  `.git` existe encore.
- Ne pas retirer le garde-fou `write` d’un Markdown existant ni
  `enforceDraftGuard` : hors git, à garder.

### Store partagé

Le plugin copié dans `~/.config/kilo/plugin/` n’a accès qu’aux `.ts` / `.mjs`
de `config/kilo-plugin/` (`config/detect_kilo.py`, `install_plugins`).
L’extension cite est du CommonJS synchrone.

- Extraire la logique de `git-store.js` vers `config/kilo-plugin/lab-store.mjs` :
  `gitDir(root) = path.join(root, ".agentlab")`, plus `ensureStore(root)`
  (crée `objects`, `refs/heads`, `HEAD` → `ref: refs/heads/master`),
  `commitFiles`, `readHead`, `readFileAt`, `firstCommit`, `logFile`.
- Sauter un commit si l’arbre est identique au parent (aujourd’hui
  `git commit` échoue sans changement : garder ce silence).
- `lab-versions.ts` importe `lab-store.mjs` et n’appelle plus `git`.
- `editors/vscode-cite/git-store.js` devient un port CJS du même module,
  `gitDir` = `.agentlab`. Commentaire en tête des deux fichiers : même contrat,
  ne pas diverger. Les tests des deux côtés couvrent commit / journal / skip
  identique.

### Migration `.git` → `.agentlab`

Fonction unique, appelée depuis le plugin (`ensureRepo` / avant `snapshot`) et
depuis cite (`versionedDoc` / `snapshot`) :

1. Si `.agentlab` existe : ne rien faire.
2. Si `.git` existe et que c’est le nôtre (`.gitignore` contient
   `# agent-lab : versionnage des Markdown de l'affaire`, ou
   `.git/agentlab-valide/.ok`) : `rename` `.git` → `.agentlab`.
3. Sinon : ne pas toucher (dépôt étranger).

Après migration, plus de `.git` : Kilo ne lance plus `git.exe` au
`GET /config`.

### Branchements à mettre à jour

- `config/kilo-plugin/lab-versions.ts` : `ensureRepo` = `ensureStore` +
  migration ; `snapshot` = `commitFiles` du worktree `NOTES.md` +
  `output/**/*.md` (+ `.gitignore` s’il est encore là).
- `config/kilo-plugin/case-gitignore.mjs` : le test `existsSync(.git)` devient
  `.agentlab`. Le `.gitignore` n’est plus obligatoire pour les affaires neuves ;
  le marqueur de « c’est nous » est le dossier `.agentlab`. La réparation du
  `.gitignore` reste pour les affaires déjà migrées qui l’ont encore.
- `editors/vscode-cite/versions.js` : tous les `path.join(root, '.git', …)` →
  `.agentlab` (miroir `agentlab-valide`, `config` pour `gc.auto=0` devenu
  inutile si plus de git.exe ; on peut laisser `disableGc` sur
  `.agentlab/config` ou le retirer).
- `editors/vscode-cite/case-ignore.js` : même chemin `.agentlab`.
- Commentaire `snapshot: false` dans `config/kilo.base.jsonc` : le plugin ne
  fait plus de dépôt git ; le drapeau reste contre un `.git` étranger.
- Doc courte dans `docs/2026-11-10-ouverture-kilo.md` ou `docs/usage.md` :
  historique dans `.agentlab`, plus de `git.exe` pour ces fonctions. Pas de
  roman.

### Tests

- Adapter `editors/vscode-cite/git-store.test.js` et
  `editors/vscode-cite/case-ignore.test.js` : fixtures `.agentlab`, plus `.git`.
- Ajouter un test de migration : racine temporaire avec `.git` + marqueur →
  après appel, `.agentlab` présent, `.git` absent, `readHead` / miroir encore
  lisibles.
- Test négatif : `.git` sans marqueur ni miroir → inchangé.
- Test plugin Node : `lab-store.mjs` + `lab-versions` snapshot sans binaire
  `git` (`PATH` sans `git.exe`).
- `config/kilo-plugin/case-gitignore.test.mjs` : chemins `.agentlab`.
- `tests/test_cite_preview.py` : ajouter le nouveau fichier de test s’il n’est
  pas déjà globé.
- `tests/test_config.py` : `install_plugins` copie `lab-store.mjs` (comme
  `lab-versions.ts`).

Lancer `node --test` sur les JS cite + mjs plugin, et le sous-ensemble pytest
concerné.

### Apply

Changement de `config/kilo-plugin/*.ts|mjs` : depuis la racine, une fois
l’édition terminée :

```powershell
.\.venv\Scripts\python.exe config\detect_kilo.py --apply
```

Ne pas éditer `kilo.jsonc` à la main. Annoncer le chemin du `.bak-*` et
demander de fermer puis rouvrir Kilo. Recopier l’extension cite selon
`docs/install.md` si VS Code charge encore l’ancien `git-store.js`.

### Hors périmètre

- Exclusion antivirus, fenêtre VS Code factice, retrait de git du PATH.
- Affaire qui est déjà un vrai dépôt git (code) : Kilo paiera encore `git.exe` ;
  on ne le masque pas.
- Premier token / « considering next steps ».

### Checklist d’implémentation

- [ ] `lab-store.mjs` (`.agentlab`, `ensureStore`, `commitFiles` sans commit vide) et `git-store.js` CJS aligné
- [ ] Migration `.git` → `.agentlab` si marqueur agent-lab ; dépôt étranger intact
- [ ] `lab-versions.ts` : plus d’`execFile git` ; snapshot + ensure via `lab-store`
- [ ] `versions.js`, `case-ignore.js`, tests : chemins `.agentlab` et tests de migration
- [ ] Commentaire `kilo.base.jsonc` + note d’usage ; `detect_kilo.py --apply` ; dire le `.bak-*`
