# Suivi transverse d'un projet

Pour qui : tu suis plusieurs sujets en parallèle dans un projet, et tes notes
prises à la volée finissent éparpillées, jamais remises au propre. Eliza garde
le vrai, affaire par affaire. Le suivi tient le rythme du projet entier.

## À quoi ça sert

Trois besoins, pas plus :

1. **Ne rien perdre** de ce qu'on te demande et de ce que tu promets → `2_actions.md`.
2. **Savoir en 30 secondes où en est un sujet** → `3_sujets.md`, `5_par-sujet.md`.
3. **Voir chaque matin ce qui tombe et ce qui est en retard** → `4_matin.md`.

**Une seule règle : tout ce qui est promis passe par `2_actions.md`. Le reste peut
rester en vrac.**

## Qui fait quoi

| Qui | Rôle | Où |
|---|---|---|
| **Toi** | Notes en vrac dans la page du jour ; tu valides ce qu'Hermès propose | `1_notes/` |
| **Hermès** | Trie les notes : propose actions, décisions et points de sujet, écrit après ton accord | terminal Hermès, dans `0.Suivi` |
| **Le script** | Numérote, date, garde l'historique (git), refait les vues | `scripts/suivi.py` |
| **Eliza** | Inchangée : questions techniques sourcées, une affaire à la fois | terminaux Eliza |

Eliza ne voit pas le dossier de suivi : ce n'est pas une affaire (pas de
`sources/`), et la carte ne parcourt que les rôles de `projet.json`. Si
`projet.json` déclare la racine entière (`"."`), ajoute `0.Suivi` à `ignore`.

## Ce qui est créé dans le projet

```
<projet>\0.Suivi\
   1_notes\2026-12-15.md    tes notes en vrac, une page par jour
   2_actions.md             qui, quoi, pour quand ; et les décisions
   3_sujets.md              la liste des sujets (refaite seule), puis leur historique daté
   4_matin.md               ce qui tombe aujourd'hui, ce qui est en retard   (refait tout seul)
   5_par-sujet.md           actions et décisions regroupées par sujet        (refait tout seul)
   AGENTS.md                consignes d'Hermès pour ce projet
   .hermes\skills\          compétence « trier-notes » d'Hermès
   suivi.cmd                lance la commande depuis ce dossier : .\suivi ...
   suivi.json               réglages ; sert de repère pour retrouver le dossier
```

| Fichier | Qui écrit |
|---|---|
| `1_notes` | **Toi**, à la main, sans soin. Hermès seulement si tu lui dictes |
| `2_actions.md`, `3_sujets.md` | **Hermès** par la commande, après ton accord. **Toi** à la main en secours |
| `4_matin.md`, `5_par-sujet.md` | Le script. Ne jamais écrire dedans |

Chaque écriture par la commande est enregistrée (git local au dossier) :
`.\suivi annuler` la défait.

## Démarrer sur un projet (une fois)

Rien à installer en plus d'agent-lab. Le plus simple : **Ctrl+Alt+H** (voir VS Code
plus bas) depuis n'importe quel fichier du projet. S'il n'y a pas encore de suivi,
le lanceur propose de le créer. À la main :

```powershell
.\.venv\Scripts\python.exe scripts\suivi.py init "D:\XIFU"
```

**Les sujets n'ont pas à être déclarés : chaque affaire du projet en est un.** Le suivi
les détecte comme Eliza et `/tableau` (dossier avec `sources`, `extracts`, `output`,
`analysis`), dans les rôles de `projet.json` hors référence. Le code vient du nom du
dossier : `130. SRR DRE` → `srr-dre`. Une affaire créée plus tard par `/intake`
apparaît d'elle-même. La liste est en haut de `3_sujets.md` (refaite par le script,
code, nom, lien vers le dossier) et dans le terminal : `.\suivi sujets`.

Dans tes notes et dans `--sujet`, désigne le sujet comme il te vient : `## srr-dre`,
`## SRR DRE` ou `## 130`. Seul un sujet **sans affaire** se déclare :

```powershell
.\suivi sujet budget "Budget labo" --aussi "budget, crédits"
```

Le suivi se retrouve tout seul depuis n'importe quel dossier du projet.

## Une journée

| Moment | Geste | Durée |
|---|---|---|
| Le matin | Ouvre `4_matin.md` (Ctrl+Alt+M) | 2 min |
| Dans la journée | Note en vrac dans la page du jour (Ctrl+Alt+N). Un titre `## code` avant un bloc aide le tri, sans obligation | quelques secondes |
| Une question technique | Eliza sur l'affaire (Ctrl+Alt+E) | selon besoin |
| **17 h** | **Le tri** : dans le terminal Hermès (Ctrl+Alt+H), « trie les notes ». Il propose, tu valides, il écrit | 10 min |

Un jour sauté ne casse rien : les blocs non triés restent signalés 14 jours.

## Hermès

`tools/suivi_chat.py` lance `hermes chat` dans `0.Suivi`, en reprenant la
discussion « suivi <projet> » (comme `kilo -c` pour Eliza). Hermès y lit
`AGENTS.md` : il propose, tu valides, il écrit par `.\suivi`, jamais directement,
jamais dans les affaires.

Au premier lancement, le lanceur demande à Hermès de faire confiance au dossier
(`hermes skills trust`), pour qu'il charge la compétence `.hermes/skills/trier-notes`.
Une fois par projet. Hermès doit avoir un modèle qui répond : tout le reste du suivi
marche sans lui.

## Les commandes

Depuis `0.Suivi` : `.\suivi <commande>` (PowerShell ou cmd). D'ailleurs :
`scripts\suivi.py <commande> --depuis <un dossier du projet>`.

| Commande | Effet |
|---|---|
| `.\suivi note "texte" --sujet srr-dre` | Ajoute une ligne horodatée à la page du jour |
| `.\suivi action "envoyer l'ICD v3" --qui Paul --sujet srr-dre --pour 20/12 --ref CR-45` | Ajoute une action (A-001, A-002…) |
| `.\suivi decision "On garde 100 kHz" --sujet srr-dre` | Note une décision (D-001…) |
| `.\suivi fait 12` | Marque l'action A-012 comme faite |
| `.\suivi sujets` | Liste les sujets et leurs codes (toutes les affaires + sujets sans affaire) |
| `.\suivi sujet code "nom complet"` | Déclare un sujet sans affaire |
| `.\suivi point srr-dre "revue repoussée au 20/01"` | Ajoute un point daté à l'historique du sujet |
| `.\suivi liste [--sujet srr-dre] [--decisions]` | Liste les actions ouvertes |
| `.\suivi a-trier [--complet]` | Montre les blocs de notes pas encore triés |
| `.\suivi trie <empreinte>` ou `--jour 15/12` ou `--tout` | Marque des blocs comme triés |
| `.\suivi rappel [--fenetre]` | Dit ce qui attend (fenêtre Windows avec `--fenetre`) |
| `.\suivi annuler` | Annule la dernière écriture (répéter pour remonter) |
| `.\suivi ouvrir notes\|matin\|actions\|sujets\|par-sujet` | Ouvre le fichier dans VS Code |
| `.\suivi projet --ouvrir` | Ouvre la racine du projet dans la fenêtre VS Code |

Échéances : `2026-12-20`, `20/12`, `demain`, `+3`, `lundi`.

## Écrire à la main

Dans `2_actions.md`, garde ce format (champs après `|` facultatifs) :

```
- [ ] A-012 #srr-dre Paul : envoyer l'ICD v3 | pour 2026-12-20 | noté le 2026-12-15 | réf CR-45
- [x] A-013 #srr-dre Moi : relire la spec | noté le 2026-12-15 | fait le 2026-12-16
- D-004 #srr-dre On garde 100 kHz | décidé le 2026-12-15
```

Une ligne mal formée est ignorée par les vues, pas perdue. Après une
modification à la main : `.\suivi vues`.

## VS Code (cockpit)

À gauche l'arborescence du projet, au centre le fichier, à droite les terminaux
Eliza (un par affaire) et le terminal Hermès.

Profil **Projet** : ajoute ces tâches à tes tâches utilisateur
(Ctrl+Maj+P > « Tâches : Ouvrir les tâches utilisateur ») :

```json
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
```

et ces raccourcis (keybindings.json du profil, dans les crochets `[ ]`) :

```json
{ "key": "ctrl+alt+h", "command": "workbench.action.tasks.runTask", "args": "Hermès : suivi du projet" },
{ "key": "ctrl+alt+n", "command": "workbench.action.tasks.runTask", "args": "Suivi : notes du jour" },
{ "key": "ctrl+alt+m", "command": "workbench.action.tasks.runTask", "args": "Suivi : à regarder ce matin" }
```

Profil **par défaut** (affaires) : « Retour au projet » sans chemin en dur,
valable pour tous les projets (même nom de tâche, Ctrl+Alt+P inchangé) :

```json
{
  "label": "Retour au projet",
  "type": "process",
  "command": "${env:USERPROFILE}\\agent-lab\\.venv\\Scripts\\python.exe",
  "args": ["${env:USERPROFILE}\\agent-lab\\scripts\\suivi.py", "projet", "--ouvrir", "--depuis", "${workspaceFolder}"],
  "problemMatcher": [],
  "presentation": { "reveal": "silent" }
}
```

L'onglet **Contrôle de source** montre ligne par ligne ce qui a été écrit dans
`0.Suivi` : c'est là que tu relis ce qu'Hermès a ajouté.

## Rappel de 17 h (facultatif)

Une fenêtre Windows, sans modèle, s'il y a des notes à trier ou des retards.
Tâche planifiée à créer une fois (adapter le chemin du projet) :

```powershell
$py = "$env:USERPROFILE\agent-lab\.venv\Scripts\pythonw.exe"
$a = New-ScheduledTaskAction -Execute $py -Argument "`"$env:USERPROFILE\agent-lab\scripts\suivi.py`" rappel --fenetre --depuis `"D:\XIFU\0.Suivi`""
$t = New-ScheduledTaskTrigger -Weekly -DaysOfWeek Monday,Tuesday,Wednesday,Thursday,Friday -At 17:00
Register-ScheduledTask -TaskName "Suivi projet - rappel 17h" -Action $a -Trigger $t
```

## Ce que le suivi ne fait pas

- Il **ne remplace pas les outils officiels** (RID, suivi d'actions, gestion de
  configuration) : une action qui y existe garde son numéro dans `--ref`.
- Il **n'écrit jamais** dans les affaires.
- Il **ne synchronise pas** deux PC : le dossier vit avec le projet.

Retirer le suivi d'un projet : supprimer `0.Suivi`. Rien d'autre n'a été modifié.

Pour faire évoluer le suivi : [suivi-technique.md](suivi-technique.md).
