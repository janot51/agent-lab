# Démarrage VS Code — réglages du 19 novembre 2026

Mesuré sur le poste bureau : VS Code 1.147.0, Kilo 7.8.27, i5-1235U, 16 Go,
démarrage à froid (`Initial Startup: true`). Affaire ouverte :
`Documents\10. CAPTEURS OPTO\XIFU\2.Sujets\test2`, sans dépôt git. Profil
**Default** (`window.newWindowProfile`).

La fenêtre mettait 5,7 s à être prête. Git, sur ce dossier sans dépôt,
enchaînait des `git rev-parse` de 1,6 à 3,1 s jusqu'à la 37e seconde. Le
Marketplace interrogeait une douzaine d'extensions. Après les réglages
ci-dessous, la fenêtre est prête en 5,0 s, Git termine en 2 ms, et le
premier journal de `kilo serve` arrive vers 15 s au lieu de 23 à 26 s.

Le reste est le démarrage à froid de cette machine, plus les 2,3 s de
JavaScript de Kilo. Aucun autre réglage ne retire ce morceau. Laisser VS
Code ouvert entre deux affaires évite de le refaire.

## Où écrire

Fichier utilisateur du profil **Default** :

`%APPDATA%\Code\User\settings.json`

Depuis VS Code : `Ctrl+Shift+P`, **Preferences: Open User Settings (JSON)**.
Les clés vont dans l'objet racine.

`extensions.autoCheckUpdates` et `extensions.autoUpdate` ne s'appliquent
qu'ici. Un `.vscode/settings.json` d'affaire les ignore. Ce n'est pas
`kilo.jsonc`.

L'autre profil (`%APPDATA%\Code\User\profiles\-1de10b7c`) a déjà une partie
de ces clés. La fenêtre mesurée partait sur Default : c'est ce fichier-là
qu'il faut modifier.

## Clés

```json
"git.enabled": false,
"extensions.autoCheckUpdates": false,
"extensions.autoUpdate": false,
"npm.autoDetect": "off"
```

`git.enabled` à false coupe le scan au démarrage. L'extension Git se charge
encore, son activation retombe à quelques millisecondes. Cette fenêtre VS
Code sert aux affaires. Le dépôt du harnais se committe depuis Cursor. Si
la même fenêtre doit committer, remettre `git.enabled` à true, ou le poser
seulement dans le `.vscode/settings.json` de l'affaire sans dépôt.

`npm.autoDetect` à `off` évite que l'extension npm parte dès qu'un fichier
JSON est ouvert. Le 19 novembre, `settings.json` encore dans un onglet a
coûté 11 s d'activation npm et 5,6 s au serveur de langage JSON.

## Extension à désactiver

**Dev Containers** (`ms-vscode-remote.remote-containers`), dans le même
profil Default. Ce n'est pas une extension intégrée : le filtre `@builtin`
ne la montre pas.

1. `Ctrl+Shift+X`
2. Recherche : `@id:ms-vscode-remote.remote-containers`
3. Roue dentée, **Disable**
4. **Reload**

Elle partait à chaque démarrage (`onStartupFinished`, environ 2 s) sans
conteneur ouvert. **Disable (Workspace)** ne la couperait que pour le
dossier courant.

## Ce que les trois lancements ont montré

| | 11:03, avant | 11:14, trois clés, JSON ouvert | 11:23, Dev Containers coupée, aucun onglet |
|---|---|---|---|
| Fenêtre prête | 5,7 s | 5,2 s | 5,0 s |
| Git, fin d'activation | 3,5 s, puis six `rev-parse` | 1 ms | 2 ms |
| Contrôles Marketplace des extensions | 12 requêtes | plus aucune | plus aucune |
| Dev Containers | 2,1 s | 2,6 s | absent |
| npm | — | 11,4 s | absent |
| Kilo, chargement du code | 2,3 s | 3,8 s | 2,3 s |
| Kilo, `activate()` | 3,3 s | 3,5 s | 1,2 s |
| Premier journal `kilo serve` | ~23 s | ~26 s | ~15 s |

Le gain sur `activate()` vient de l'hôte d'extensions : il ne lance plus
Git, npm et Dev Containers en même temps que le JavaScript de Kilo.

## Ce qu'il ne sert à rien de retirer

- **Apertis.** Fournisseur intégré à Kilo depuis la 5.8 (`api.apertis.ai`).
  Absent de `kilo.jsonc`, sans clé. Le cache de modèles note 0 modèle en
  quelques millisecondes, deux fois. Ce n'est pas un réglage du poste.
- **Le panneau Kilo ouvert.** Le restaurer coûte environ 1,4 s sur
  l'affichage de la fenêtre et force les 2,3 s de JavaScript avant le
  reste. Le fermer avant de quitter affiche la fenêtre plus tôt. Kilo se
  charge juste après, via `onStartupFinished`. Le chat n'arrive pas plus
  tôt.
- **Rainbow CSV.** Environ 1 s si un fichier texte est rouvert. Fermer
  l'onglet avant de quitter suffit.
