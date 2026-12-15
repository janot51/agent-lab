# Suivi transverse — documentation technique

Pour qui : tu fais évoluer le suivi de projet (`scripts/suivi.py`,
`tools/suivi_chat.py`, `templates/suivi/`). L'usage est dans [suivi.md](suivi.md) ;
le lire d'abord, il fixe le vocabulaire (notes, actions, décisions, sujets, tri).

État au 2026-12-15 : première version, branche `suivi-projet`. Script et lanceur
testés (`tests/test_suivi.py`, 22 tests). Sujets = affaires détectées automatiquement. Lancement réel d'Hermès **non testé**.

---

## 1. Principes à ne pas casser

1. **Eliza n'est pas concernée.** Le suivi ne passe ni par le MCP `lab`, ni par
   `config/kilo.base.jsonc`, ni par `agents/`. Aucun `detect_kilo.py --apply`
   n'est nécessaire. Si un jour Eliza doit lire le suivi, c'est une décision à
   part (voir § 9), pas un effet de bord.
2. **Le dossier de suivi n'est pas une affaire.** Jamais de `sources/`,
   `extracts/`, `output/`, `analysis/` dedans : `find_case` le traiterait comme
   une affaire. Il vit à la racine du projet, hors des rôles de `projet.json`,
   donc hors carte (`scripts/carte.py` ne parcourt que les rôles).
3. **Une seule voie d'écriture : `suivi.py`.** Hermès n'écrit jamais les fichiers
   directement (consigne dans `templates/suivi/AGENTS.md`). Le script numérote,
   date, refait les vues et commit. L'humain peut écrire à la main en secours :
   le format doit rester lisible et tapable au clavier (pas d'emoji obligatoire,
   pas de YAML).
4. **Tout est annulable.** Chaque écriture = un commit git local au dossier
   (`suivi: <message>`). `annuler` fait un `git revert` ciblé.
5. **Bibliothèque standard seulement.** `suivi.py` doit tourner avec n'importe
   quel Python 3.9+, y compris hors du venv (repli de `suivi.cmd`).
6. **Rien n'est écrit en dur** : ni nom de projet, ni chemin, ni nom de sujet.
   Le dossier se retrouve en remontant l'arborescence (§ 3).
7. **Noms et messages en français simple, sans jargon** (exigence utilisatrice).
   Fichiers en minuscules, sans espace, sans accent. Le dossier s'appelle
   `0.Suivi` par défaut (choix utilisatrice : il se trie en tête, comme les
   dossiers numérotés du projet) ; `init --nom` en accepte un autre.
8. **Le modèle propose, l'humain valide.** Aucune écriture d'Hermès sans accord ;
   aucune tâche planifiée ne lance un modèle (le rappel de 17 h est un script).

## 2. Fichiers

```
scripts/suivi.py                     CLI + bibliothèque (importée par le lanceur et les tests)
tools/suivi_chat.py                  lanceur Hermès (pendant de tools/agentlab_chat.py)
templates/suivi/                     copié tel quel par `suivi.py init`
   2_actions.md, 3_sujets.md         fichiers de départ (exemples indentés de 4 espaces = non analysés)
   AGENTS.md                         consignes d'Hermès (chargées car cwd = dossier de suivi)
   .hermes/skills/trier-notes/       compétence Hermès, chargée après `hermes skills trust`
   suivi.json                        réglages ; c'est aussi le MARQUEUR du dossier
   .gitignore                        ignore les vues (4_matin.md, 5_par-sujet.md)
tests/test_suivi.py                  unittest, lancé par pytest
docs/suivi.md                        doc utilisatrice
```

`suivi.cmd` n'est **pas** dans le modèle : il est écrit par `cmd_init` depuis la
constante `LANCEUR_CMD`, en ASCII et CRLF (cmd.exe lit mal un `.cmd` en LF :
symptôme vu, `'em' n'est pas reconnu` sur une ligne `rem`). De même `suivi.sh`,
constante `LANCEUR_SH`, ASCII et LF, pour bash : Hermès exécute ses commandes dans un
bash (MSYS) où `.\suivi` donne « command not found » (exit 127). `lanceurs` réécrit les
deux dans un suivi existant. Chemins en forme `C:/...` (jamais `/c/...`) : le bash d'Hermès
ne convertit pas les arguments, et `python.exe` lisait `/c/Users/...` comme
`D:\c\Users\...` (lecteur courant). Test : `test_lanceur_bash_sans_conversion_de_chemins`
(Git Bash + `MSYS_NO_PATHCONV=1`).

**Git** : `git_exe()` prend le `git` du PATH sauf s'il est dans `WindowsApps` (Hermès
y place le sien ; le lancer échoue en `PermissionError: WinError 5`), et retombe alors
sur `C:\Program Files\Git\cmd\git.exe`. Constaté et contourné par Hermès lui-même
(`suivi-cli.py`, compétence trier-notes) le 2026-12-15, corrigé ici.

Dossier créé dans un projet :

```
<racine>/0.Suivi/
   1_notes/AAAA-MM-JJ.md   2_actions.md   3_sujets.md   4_matin.md   5_par-sujet.md
   AGENTS.md   .hermes/skills/trier-notes/SKILL.md   suivi.cmd   suivi.sh   suivi.json
   .tri.json   .gitignore   .git/
```

## 3. Retrouver le dossier et la racine

`trouver_suivi(depart)` :
1. `SUIVI_DOSSIER` (variable d'environnement) si elle pointe un dossier avec `suivi.json` ;
2. sinon, pour chaque ancêtre de `depart` (ou du cwd) : l'ancêtre lui-même s'il
   contient `suivi.json`, sinon **un enfant direct** qui en contient un (c'est ce
   qui permet de partir d'une affaire : on remonte jusqu'à la racine du projet,
   dont `0.Suivi` est un enfant) ;
3. deux enfants candidats au même niveau → erreur explicite (« précise --depuis ») ;
4. `templates/suivi/` d'agent-lab est **exclu** (il contient un `suivi.json`).

`trouver_projet(depart)` : premier ancêtre avec `projet.json`, sinon parent du
dossier de suivi. Sert à `projet --ouvrir` (tâche VS Code « Retour au projet »).

Coût : un `iterdir()` par niveau d'ancêtre. Négligeable sur disque local ; à
surveiller sur un partage réseau lent.

## 3 bis. Sujets automatiques

**Chaque affaire est un sujet, sans déclaration.** `lire_sujets(dossier)` =
affaires détectées (`sujets_affaires`) puis sections de `3_sujets.md`
(`lire_fichier_sujets`) ; une section au code (ou au chemin `affaire`) d'une
affaire **complète** cette affaire (historique, aussi appelé, titre), sinon c'est
un sujet sans affaire. Rien n'est recopié : la liste est relue à chaque appel,
une affaire créée par `/intake` apparaît d'elle-même.

- **Détection** (`lister_affaires`) : même définition que `scripts/tableau.py`
  `list_cases` (dossier avec `sources`, `extracts`, `output`, `analysis` ; arrêt
  au premier niveau d'affaire ; mêmes noms ignorés). **Copiée**, pas importée :
  `tableau.py` tire `carte`, `reprise` et `zoneinfo` (tzdata absent hors venv).
  Le test `test_meme_definition_que_le_tableau` garde les deux alignées.
- **Périmètre** (`racines_a_parcourir`) : rôles de `projet.json` **sauf**
  `reference` (jamais d'affaire), sinon la racine entière. Le dossier de suivi est exclu.
- **Code** (`code_depuis_nom`) : numéro de tête retiré, accents retirés,
  minuscules, non-alphanumérique → `-`. `130. SRR DRE` → `srr-dre` (titre
  `SRR DRE`, numéro `130`). Collision : `-<dossier parent>` (`fpga-2025`), puis `-2`, `-3`.
  **Attention** : renommer un dossier d'affaire change son code ; les anciennes
  lignes `#ancien-code` restent, rattachées à un sujet inconnu (affiché à part
  dans `5_par-sujet.md`). Piste : alias automatique (§ 9).
- **Désignation libre** (`resoudre_sujet`) : code, `#code`, titre, nom du dossier,
  numéro, « aussi appelé », ou slug du texte ; insensible à la casse et aux
  accents. Utilisé par `--sujet` (`code_sujet` : inconnu → code tel quel +
  avertissement), `point`, `liste`, et l'affichage de `a-trier` (« → sujet x »).
- **Section d'historique** : `point` sur une affaire sans section crée
  `## code — titre` + `- affaire :` + `- historique :`.

## 4. Formats de fichiers (contrat)

### 2_actions.md

Deux sections `## Actions` et `## Décisions`. Une ligne par élément. Champs
optionnels séparés par ` | ` (espace-barre-espace). Le texte ne contient jamais
`|` (remplacé par `/` à l'écriture, fonction `nettoyer`).

```
- [ ] A-012 #i2c Paul : envoyer l'ICD v3 | pour 2026-12-20 | noté le 2026-12-15 | réf CR-45
- [x] A-013 #i2c Moi : relire la spec | noté le 2026-12-15 | fait le 2026-12-16
- D-004 #i2c On garde 100 kHz | décidé le 2026-12-15 | réf réunion du 15/12
```

- Regex : `RE_ACTION`, `RE_DECISION`, champs `RE_CHAMPS` (accents tolérés :
  `noté/note`, `réf/ref`, `décidé/decide`). Champ inconnu → `Ligne.autres`, pas d'erreur.
- Identifiants : `A-NNN` et `D-NNN`, max + 1 sur les lignes **analysées**
  (`prochain_id`). Les exemples indentés de l'en-tête ne comptent pas.
- `#sujet` optionnel, normalisé en minuscules.
- Insertion : `inserer_dans_section` ajoute en fin de section (avant les lignes
  vides finales), crée la section si absente.
- `fait` réécrit la ligne : `[ ]` → `[x]` + ` | fait le …`. Accepte `A-012`, `a-12`, `12`.

### 3_sujets.md

En haut, entre `DEBUT_LISTE` et `FIN_LISTE` (commentaires HTML), la liste des sujets
refaite par `maj_liste_sujets` à chaque `refaire_vues` : tableau code / sujet / dossier,
**sans compteur** pour que le bloc ne change qu'à l'apparition ou la disparition d'une
affaire (sinon `annuler` tomberait en conflit). Fichier ancien sans repères : bloc
inséré sous le titre `# `. Le tableau n'a pas de ligne `## ` : il n'est pas relu comme
sujet. Dessous : l'historique et les sujets sans affaire (§ 3 bis).

```
## srr-dre — SRR DRE

- affaire : 3.Activités/2026/130. SRR DRE   (relatif à la racine du projet, séparateur /)
- aussi appelé : SRR, revue DRE
- historique :
  - 2026-12-15 : revue repoussée au 20/01
```

- Titre : `RE_SUJET` (`## code — titre`, tiret long, demi-long ou court accepté).
- Code : `RE_CODE` = `^[a-z0-9][a-z0-9_-]*$`.
- `point` ajoute `  - date : texte` en fin de section du sujet (la crée si besoin).

### 1_notes/AAAA-MM-JJ.md

Texte libre. Le **bloc** est l'unité de tri : texte entre deux titres `## `.
Le texte avant le premier `## ` forme un bloc sans titre. Le titre `# ` du
fichier et les commentaires HTML sont ignorés (`blocs()`).

Empreinte d'un bloc = `sha1(titre + "\n" + contenu)[:10]`. Conséquence voulue :
un bloc modifié après tri change d'empreinte et redevient « à trier ».

### .tri.json

`{empreinte: date_du_tri}`. Écrit par `trie`. Fenêtre de recherche :
`JOURS_NOTES = 14` jours.

### suivi.json

`{"version": 1, "projet": nom, "cree_le": date, "rappel": "17:00",
"hermes_confiance": date}`. `rappel` n'est pas encore lu par le code.
`hermes_confiance` est posé par le lanceur après `hermes skills trust`.

### Vues (4_matin.md, 5_par-sujet.md)

Refaites par `refaire_vues` après **chaque** écriture (et par `vues`, `rappel`,
`ouvrir`). Écrites seulement si le contenu change. Ignorées par git. Les liens
vers les dossiers d'affaires utilisent la forme `[x](<../chemin avec espaces>)`.

## 5. Commandes (sous-commandes argparse, `construire()`)

| Commande | Fonction | Écrit | Commit |
|---|---|---|---|
| `init RACINE [--nom]` | `cmd_init` | crée le dossier, `suivi.cmd`, page du jour | `suivi: création` |
| `note [TEXTE] [--sujet] [--ouvrir]` | `cmd_note` | page du jour | oui si texte |
| `action TEXTE [--qui --sujet --pour --ref]` | `cmd_action` | 2_actions.md | oui |
| `decision TEXTE [--sujet --ref]` | `cmd_decision` | 2_actions.md | oui |
| `fait ID...` | `cmd_fait` | 2_actions.md | oui |
| `sujets` | `cmd_sujets` | — | — |
| `sujet CODE TITRE [--affaire --aussi]` | `cmd_sujet` (sujet sans affaire ; refuse un code d'affaire) | 3_sujets.md | oui |
| `point SUJET TEXTE` | `cmd_point` (SUJET : code, nom ou numéro) | 3_sujets.md | oui |
| `liste [--sujet --toutes --decisions]` | `cmd_liste` | — | — |
| `vues` | `cmd_vues` | vues | — |
| `a-trier [--jours --complet]` | `cmd_a_traiter` | — | — |
| `trie [EMPREINTES] [--jour] [--tout]` | `cmd_traite` | .tri.json | oui |
| `rappel [--fenetre]` | `cmd_rappel` | vues | — |
| `annuler` | `cmd_annuler` | git revert | revert |
| `lanceurs` | `cmd_lanceurs` | `suivi.cmd`, `suivi.sh` | oui |
| `ouvrir notes\|matin\|actions\|sujets\|par-sujet` | `cmd_ouvrir` | — | — |
| `projet [--ouvrir]` | `cmd_projet` | — | — |

Toutes acceptent `--depuis` (sauf `init`). Codes de sortie : 0 ok, 2 erreur
métier (`Erreur`, message sur stderr). `main(argv)` est appelable en Python
(tests, lanceur).

Dates (`lire_date`) : ISO, `JJ/MM`, `JJ/MM/AA[AA]`, `demain`, `+N`, nom de jour
(prochaine occurrence, jamais aujourd'hui). `JJ/MM` passé de plus de 60 jours →
année suivante. `SUIVI_DATE=AAAA-MM-JJ` fige « aujourd'hui » (tests).

### annuler

Parcourt `git log`, collecte les SHA déjà annulés (`This reverts commit …` dans
les corps), prend le plus récent commit `suivi: …` non annulé (hors `création`),
`git revert --no-edit`. Conflit → `revert --abort` + message. Appels successifs
remontent l'historique.

### Git

`enregistrer` : `add -A` + `commit -q -m "suivi: …"` si `.git` existe et git est
dans le PATH ; sinon silencieux (le suivi marche sans historique). `init`
configure `user.name/email` locaux seulement si aucune identité n'existe.

## 6. Lanceur Hermès (`tools/suivi_chat.py`)

```
suivi_chat.py [chemin]
  → trouver_ou_creer(chemin, demander=input)
       trouver_suivi ; sinon projet.json au-dessus → « Créer … ? [o/N] » → suivi.main(["init", racine])
  → shutil.which("hermes")                       (code 5 si absent)
  → confiance_hermes : une fois, `hermes skills trust <dossier>`, puis hermes_confiance dans suivi.json
  → hermes chat --in <dossier> --continue "suivi <projet>" --create-if-missing   (cwd = dossier)
```

Codes : 3 pas de projet / refus de créer, 5 hermes introuvable, sinon celui d'Hermès.

Options Hermès vérifiées dans `hermes chat --help` / `hermes skills --help`
(Hermès Desktop Store, déc. 2026) : `--in`, `--continue NOM`,
`--create-if-missing`, `skills trust [path]` (charge `./.hermes/skills`).
**Non vérifié** : comportement réel de `--continue` + `--create-if-missing`
ensemble, que `trust` accepte un dossier git imbriqué, que `AGENTS.md` du cwd est
lu en mode interactif (l'aide ne l'affirme que pour `-z`). L'installation
Hermès affiche « install out of sync » sur chaque commande : bruit, pas bloquant
à ce jour.

Ne **jamais** utiliser `hermes -z` pour écrire : ce mode contourne les validations.

## 7. VS Code

Tâches et raccourcis : snippets dans [suivi.md](suivi.md) § VS Code. Ils sont
copiés à la main dans les profils (Projet : Ctrl+Alt+H/N/M ; défaut :
« Retour au projet » générique). Rappel des pièges payés :
- `keybindings.json` doit être un **tableau** `[ ]`, sinon VS Code ignore tout en silence ;
- `code --profile "Nom"` crée un profil vide si le nom n'existe pas ;
- les tâches utilisent `${workspaceFolder}` (pas `${fileDirname}`, qui échoue
  quand aucun fichier n'est ouvert) ;
- une extension de barre d'état (« Commands ») a été essayée puis retirée : la
  fenêtre se bloquait (cause réelle probable : rechargements du profil par
  défaut chargé d'extensions à chaque bascule d'affaire).

## 8. Tests

```powershell
.\.venv\Scripts\python.exe -m pytest tests\test_suivi.py -q
```

Chaque test crée un projet temporaire (`projet.json`, une affaire), lance `init`,
puis les commandes **depuis le dossier d'affaire** (`--depuis`), avec
`SUIVI_DATE=2026-12-15`. Couvert : structure, formats, ids, retard, `fait`,
ligne écrite à la main, blocs et tri, `point`, `annuler` en cascade, dates,
code invalide, `suivi.cmd` ASCII/CRLF, `suivi.sh` ASCII/LF et `lanceurs`, git de
WindowsApps évité, modèle jamais pris pour un suivi,
lanceur (commande Hermès, proposition de création avec réponse o/n).
Sujets automatiques (classe `TestSujetsAutomatiques`) : codes, collisions,
rôle `reference` ignoré, alignement avec `tableau.list_cases`, désignation libre
(nom, numéro, slug), section d'historique créée au premier `point`, vues, `a-trier`,
sujet manuel refusé s'il porte un code d'affaire.

Pas couvert : `ouvrir` (lance VS Code), `rappel --fenetre` (MessageBox),
l'appel réel à Hermès.

Piège d'environnement : un shell avec `NoDefaultCurrentDirectoryInExePath=1`
(cas des agents) ne trouve pas `suivi` dans le dossier courant ; écrire `.\suivi`
(forme documentée pour PowerShell et cmd). Sous bash : `./suivi.sh`.

**Compétences créées par Hermès** : règle 7 de `AGENTS.md`, il les enregistre dans le git
du dossier de suivi. Les bonnes sont à rapatrier dans `templates/suivi/.hermes/skills/`
après relecture (elles ne vivent sinon que dans un projet).

Deux échecs de `tests/test_config.py` (provider `xai` de l'agent grok) existent
indépendamment du suivi au 2026-12-15.

## 9. Pistes ouvertes (par ordre de valeur)

1. **Tester Hermès pour de vrai** une fois son lien modèle réparé : lancement,
   confiance, chargement de `AGENTS.md` et de la compétence, tri complet. Ajuster
   `commande_hermes` selon le résultat.
2. **Installer les tâches VS Code par script** (`tools/suivi_vscode.py --profil Projet`) :
   lire `globalStorage/storage.json` pour trouver le dossier du profil, fusionner
   tâches et raccourcis avec sauvegarde `.bak`. Attention : `tasks.json` et
   `keybindings.json` sont du JSONC (commentaires) ; ne pas les perdre.
3. **Lecture d'Eliza par Hermès** : brancher `mcp/agent_lab_doc.py` dans Hermès,
   outils limités à `carte_search, carte_get, carte_fts, mail_search, mail_get`,
   serveur démarré à la racine du projet (`CASE_ROOT = cwd`). Lectures étiquetées
   « non vérifié par Eliza ».
4. **Rappel planifié** : lire `rappel` de `suivi.json`, commande
   `suivi.py rappel --installer` qui crée la tâche Windows (aujourd'hui : snippet
   PowerShell dans la doc, non testé).
5. **Nom de l'affaire dans l'onglet de terminal** Eliza/Hermès (titre de terminal
   ou `icon` de tâche) — repoussé par l'utilisatrice (« détail »).
6. **Clôture de sujet** (`sujet --clore`) et archivage des actions faites
   anciennes, quand `2_actions.md` grossit. Une affaire close (dossier déplacé ou
   renommé) change de code : prévoir un alias (`aussi appelé` rempli automatiquement
   avec l'ancien code) ou un rattachement par chemin.

Avant d'étendre : garder la CLI scalaire (arguments simples, pas de JSON),
ajouter le test dans `tests/test_suivi.py`, mettre à jour `docs/suivi.md` et ce
fichier dans le même changement.
