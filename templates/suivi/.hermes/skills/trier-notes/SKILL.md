---
name: trier-notes
description: Trie les notes en vrac d'un dossier de suivi de projet (suivi-projet) en actions, décisions et points de sujet, après accord. À utiliser quand on dit « trie les notes », « fais le tri de 17 h » ou « qu'est-ce qui traîne dans mes notes ».
---

# Trier les notes d'un suivi de projet

Le dossier de suivi contient un fichier `suivi.json` et un `AGENTS.md` : lis d'abord
`AGENTS.md`, il fait foi. La commande s'appelle `./suivi.sh` (ton terminal est bash ; `.\suivi` y échoue en exit 127).

## Étapes

1. Vérifie que tu es dans le dossier de suivi (présence de `suivi.json`). Sinon, demande
   le chemin du projet.
2. Lance `./suivi.sh a-trier --complet`. Chaque bloc a une empreinte entre crochets.
3. Lance `./suivi.sh sujets` pour connaître les codes : chaque affaire du projet est un sujet,
   détecté automatiquement. `a-trier` indique déjà le sujet reconnu pour chaque bloc
   (« → sujet srr-dre ») ; « sujet inconnu » : demande lequel.
4. Pour chaque bloc, extrais :
   - les **actions** : qui doit faire quoi, et pour quand si c'est écrit ;
   - les **décisions** : ce qui a été tranché ;
   - les **points** : ce qui fait avancer un sujet sans être une action.
   N'invente ni nom, ni date, ni chiffre. Un bloc peut ne rien contenir d'utile.
5. Montre un tableau : empreinte, type, sujet, texte proposé, échéance. Demande l'accord.
6. Après le « oui » (avec ses corrections), lance une commande par ligne :
   `./suivi.sh action "Qui : quoi" --sujet code --pour date`,
   `./suivi.sh decision "…" --sujet code`, `./suivi.sh point code "…"`.
7. Marque les blocs traités : `./suivi.sh trie <empreinte> …`. Un bloc refusé reste à trier.
8. Termine par `./suivi.sh liste` et un résumé en une phrase.

## En cas d'erreur

`./suivi.sh annuler` annule la dernière écriture. Répète-la pour remonter.
