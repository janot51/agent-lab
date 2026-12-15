# Cockpit VS Code : tâches et raccourcis

Une seule fenêtre pour travailler sur un projet : l'arborescence à gauche, le
fichier au centre, à droite les terminaux **Eliza** (un par affaire) et le
terminal **Hermès** (suivi du projet, voir [suivi.md](suivi.md)).

Tout passe par des **tâches utilisateur** VS Code, appelées par des raccourcis.
Aucune extension à installer. Les chemins utilisent `${env:USERPROFILE}` : le
même texte marche sur tous tes PC, tant qu'agent-lab est dans
`%USERPROFILE%\agent-lab`.

## Les raccourcis

| Raccourci | Profil | Tâche | Effet |
|---|---|---|---|
| **Ctrl+Alt+E** | Projet | Eliza : terminal dans cette affaire | Ouvre un terminal Eliza (`kilo -c`) sur l'affaire du fichier ouvert. Jusqu'à 5 en parallèle |
| **Ctrl+Alt+B** | Projet | Eliza : basculer sur cette affaire | Rouvre la fenêtre sur l'affaire seule (bascule vers le profil des affaires) |
| **Ctrl+Alt+H** | Projet | Hermès : suivi du projet | Ouvre le terminal Hermès dans `0.Suivi` (propose de créer le suivi s'il manque) |
| **Ctrl+Alt+N** | Projet | Suivi : notes du jour | Ouvre la page de notes du jour (la crée au besoin) |
| **Ctrl+Alt+M** | Projet | Suivi : à regarder ce matin | Refait et ouvre `4_matin.md` |
| **Ctrl+Alt+P** | par défaut | Retour au projet | Depuis une affaire ouverte seule, rouvre le projet entier |

**E** et **B** partent du **fichier ouvert** : ouvre d'abord un fichier de
l'affaire voulue (un `NOTES.md` suffit). **H**, **N**, **M** et **P** partent du
dossier ouvert dans la fenêtre : peu importe le fichier.

Piège : si le terminal est sur une affaire et l'éditeur sur une autre, Eliza
travaille sur celle du terminal. Regarde le nom en haut du terminal.

## Les deux profils

| Profil | Pour quoi | Fichiers (dans `%APPDATA%\Code\User\`) |
|---|---|---|
| **Projet** | Le projet entier (`D:\XIFU`) : Eliza, Hermès, suivi | `profiles\<id>\tasks.json`, `profiles\<id>\keybindings.json` |
| **par défaut** | Une affaire ouverte seule | `tasks.json`, `keybindings.json` |

`<id>` est un code propre à chaque PC (`6ced39d9` sur ce PC). Le plus simple pour
y arriver : dans le bon profil, Ctrl+Maj+P puis
« Tâches : Ouvrir les tâches utilisateur » ou
« Préférences : Ouvrir les raccourcis clavier (JSON) ».

Un profil ne voit que **ses** tâches et raccourcis : c'est pour cela que
Ctrl+Alt+P est dans le profil par défaut, et tout le reste dans Projet.

## Le texte à coller

### Profil Projet — tâches (`tasks.json`)

Le fichier entier, si tu pars de zéro :

```json
{
  "version": "2.0.0",
  "tasks": [
    {
      "label": "Eliza : terminal dans cette affaire",
      "type": "process",
      "command": "${env:USERPROFILE}\\agent-lab\\.venv\\Scripts\\python.exe",
      "args": ["${env:USERPROFILE}\\agent-lab\\tools\\agentlab_chat.py", "${fileDirname}"],
      "problemMatcher": [],
      "presentation": { "panel": "new", "focus": true, "reveal": "always" },
      "runOptions": { "instanceLimit": 5 }
    },
    {
      "label": "Eliza : basculer sur cette affaire",
      "type": "process",
      "command": "${env:USERPROFILE}\\agent-lab\\.venv\\Scripts\\python.exe",
      "args": [
        "-c",
        "import os,sys,subprocess; sys.path.insert(0, os.path.join(os.path.expanduser('~'), 'agent-lab', 'tools')); from agentlab_cli import find_case; c = find_case(sys.argv[1]); print('Aucune affaire trouvée') if c is None else subprocess.call('code -r \"%s\"' % c, shell=True)",
        "${fileDirname}"
      ],
      "problemMatcher": [],
      "presentation": { "reveal": "silent" }
    },
    {
      "label": "Hermès : suivi du projet",
      "type": "process",
      "command": "${env:USERPROFILE}\\agent-lab\\.venv\\Scripts\\python.exe",
      "args": ["${env:USERPROFILE}\\agent-lab\\tools\\suivi_chat.py", "${workspaceFolder}"],
      "problemMatcher": [],
      "icon": { "id": "checklist", "color": "terminal.ansiMagenta" },
      "presentation": { "panel": "dedicated", "focus": true, "reveal": "always" }
    },
    {
      "label": "Suivi : notes du jour",
      "type": "process",
      "command": "${env:USERPROFILE}\\agent-lab\\.venv\\Scripts\\python.exe",
      "args": ["${env:USERPROFILE}\\agent-lab\\scripts\\suivi.py", "ouvrir", "notes", "--depuis", "${workspaceFolder}"],
      "problemMatcher": [],
      "presentation": { "reveal": "silent" }
    },
    {
      "label": "Suivi : à regarder ce matin",
      "type": "process",
      "command": "${env:USERPROFILE}\\agent-lab\\.venv\\Scripts\\python.exe",
      "args": ["${env:USERPROFILE}\\agent-lab\\scripts\\suivi.py", "ouvrir", "matin", "--depuis", "${workspaceFolder}"],
      "problemMatcher": [],
      "presentation": { "reveal": "silent" }
    }
  ]
}
```

### Profil Projet — raccourcis (`keybindings.json`)

```json
[
  { "key": "ctrl+alt+e", "command": "workbench.action.tasks.runTask", "args": "Eliza : terminal dans cette affaire" },
  { "key": "ctrl+alt+b", "command": "workbench.action.tasks.runTask", "args": "Eliza : basculer sur cette affaire" },
  { "key": "ctrl+alt+h", "command": "workbench.action.tasks.runTask", "args": "Hermès : suivi du projet" },
  { "key": "ctrl+alt+n", "command": "workbench.action.tasks.runTask", "args": "Suivi : notes du jour" },
  { "key": "ctrl+alt+m", "command": "workbench.action.tasks.runTask", "args": "Suivi : à regarder ce matin" }
]
```

### Profil par défaut — tâche et raccourci

`tasks.json` :

```json
{
  "version": "2.0.0",
  "tasks": [
    {
      "label": "Retour au projet",
      "type": "process",
      "command": "${env:USERPROFILE}\\agent-lab\\.venv\\Scripts\\python.exe",
      "args": ["${env:USERPROFILE}\\agent-lab\\scripts\\suivi.py", "projet", "--ouvrir", "--depuis", "${workspaceFolder}"],
      "problemMatcher": [],
      "presentation": { "reveal": "silent" }
    }
  ]
}
```

`keybindings.json` :

```json
[
  { "key": "ctrl+alt+p", "command": "workbench.action.tasks.runTask", "args": "Retour au projet" }
]
```

« Retour au projet » remonte depuis l'affaire jusqu'au dossier qui a un
`projet.json` (ou un suivi) : aucun chemin en dur, il marche pour tous les projets.

## Installer sur un autre PC

1. agent-lab à jour dans `%USERPROFILE%\agent-lab` (`git pull`), avec son `.venv`
   (voir [install.md](install.md)).
2. Dans VS Code, crée le profil **Projet** s'il n'existe pas (icône engrenage >
   Profils), ouvre-y le projet.
3. Colle les tâches et raccourcis ci-dessus dans chaque profil. Si le fichier a
   déjà du contenu, ajoute les blocs **à l'intérieur** de la liste existante
   (`"tasks": [ … ]` ou `[ … ]`), séparés par des virgules.
4. Ctrl+Maj+P > « Developer: Reload Window ».
5. Essaie dans l'ordre : Ctrl+Alt+N, Ctrl+Alt+M, Ctrl+Alt+E sur un fichier
   d'affaire, Ctrl+Alt+H.

À refaire à part, propre à chaque PC : la configuration d'Hermès (modèle, clé
`ALBERT_API_KEY` dans les variables Windows), et le dossier `0.Suivi` si le
projet n'est pas sur un disque partagé.

## Quand ça ne marche pas

| Symptôme | Cause probable |
|---|---|
| Le raccourci ne fait rien | Mauvais profil (regarde en bas à gauche), ou fenêtre pas rechargée après modification |
| « Aucune affaire trouvée » (E, B) | Le fichier ouvert n'est pas dans une affaire normalisée par Eliza |
| « Eliza est déjà ouverte sur cette affaire » (E) | Voulu : une seule Eliza par affaire, sinon deux discussions écrivent en même temps dans `NOTES.md`. Reprends le terminal existant. Le verrou se libère à la fermeture d'Eliza ; un verrou laissé par un plantage est ignoré tout seul. Forcer : variable `AGENTLAB_ELIZA_DOUBLE=1` |
| Erreur de syntaxe à l'ouverture de `keybindings.json` | Le fichier doit commencer par `[` et finir par `]` ; virgule oubliée entre deux blocs |
| `python.exe` introuvable | agent-lab n'est pas dans `%USERPROFILE%\agent-lab`, ou `.venv` pas créé |
| Ctrl+Alt+H : pas de réponse d'Hermès | Modèle d'Hermès injoignable ; VS Code ouvert avant la création de `ALBERT_API_KEY` (le fermer complètement) |

À éviter : les extensions de boutons dans la barre d'état. Essayées sur ce
cockpit, elles ont coïncidé avec des blocages de VS Code ; les raccourcis
suffisent.
