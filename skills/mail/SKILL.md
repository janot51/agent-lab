---
name: mail
description: >-
  Search the local Outlook PST index and stage a chosen message into the case.
  Use when the user says "mail", "outlook", "PST", "boîte mail", "inbox",
  "analyser le mail de", "le mail de Pierre", "aujourd'hui", "hier",
  "carte EP", "pièce jointe du mail", or asks to find a message by sender,
  date and subject. Tools: mail_search, mail_get, mail_stage, mail_unstage,
  mail_export_attachment. Read-only on the PST. Never write a PST parser,
  never copy a PST, never treat a mail number as a measurement.
---

# mail

Le PST reste hors de l'affaire. L'index est un fichier SQLite sur le poste.
Ce n'est pas une base vectorielle. Aucun appel réseau depuis `mail.py`.

## Quand ne pas utiliser
- Question portant uniquement sur les sources déjà dans l'affaire → lab-qa.
- Demande d'extraire une pièce jointe déjà dans sources/ → doc-read.

| Couche | Où | Statut |
|---|---|---|
| Index | `%LOCALAPPDATA%\agent-lab\mail-index\` | recherche, pas une preuve |
| Extrait | `extracts/mail/` | message désigné, plafond 100 |
| Pièce jointe | `sources/` | seulement si on l'exporte |

Un chiffre de mail atteste qu'on l'a écrit. Il n'atteste pas qu'une mesure est vraie. Il reste à confirmer tant que `NOTES.md` ne l'adopte pas.

## Deux entrées

### Consigne qui désigne un message

« Analyser le mail de Pierre d'aujourd'hui sur la carte EP » désigne un message. Découpe avant l'appel :

- personne → `sender` (ici `Pierre`), sous-chaîne du nom ou de l'adresse
- moment → `after` et `before`. « Aujourd'hui » et « hier » sont des jours civils en Europe/Paris, pas des minuits UTC. Passe la date `YYYY-MM-DD` : le tool traduit le début de ce jour local en UTC. « Aujourd'hui » : `after` = ce jour, `before` = le lendemain. « Hier » : `after` = hier, `before` = aujourd'hui.
- sujet → `query` (ici `carte EP`)

Puis `mail_search(query="carte EP", sender="Pierre", after="YYYY-MM-DD", before="YYYY-MM-DD")`.

Portée, en plus de la date :

- Défaut `scope=recent` : `Courrier-recent.pst`, `Archive` de l'année civile en cours, `Archive` de l'année précédente. Une question sans année reste sur cette portée.
- Une année nommée (« en 2019 », « mars 2021 ») : `year=2019` ou `year=2021`, avec `after` et `before` si le jour est connu. L'année en cours inclut aussi `Courrier-recent.pst`, parce que les derniers mois y sont. Une année passée n'inclut pas ce fichier.
- « Toutes les archives », « depuis 2019 » : `scope=all`.

La réponse nomme les fichiers interrogés. Tu gardes cette ligne.

Trois issues :

- Un seul hit : `mail_get(id=...)`. Tu réponds à partir de ce corps. Tu poses les questions, tu travailles le mail dans le chat. Tu demandes si on l'ancre. Pas de `mail_stage` sans un oui. Les pièces jointes sont nommées. Leurs octets ne partent dans `sources/` que si la consigne le demande, et seulement une fois le message ancré (`mail_export_attachment`).
- Plusieurs hits : la liste **telle quelle** dans le message de chat. Le sujet est un lien vers un aperçu `.txt`. Le href est un chemin relatif de l'affaire, sans scheme et sans lecteur : `extracts/mail/_preview/<id>.txt`. Tu gardes ce href tel quel. Pas de barre initiale, pas de chevrons. `C:/`, `/C:/`, `file:///`, `vscode://`, `outlook:`, un `.md` et un chemin seul en code span ne s'ouvrent pas au clic. Tu ne réécris pas les lignes et tu ne retires pas les URL. Le tool `question` n'affiche que du texte brut : colle la liste dans le chat avant de l'appeler. Pas de `mail_get`, pas de stage. L'utilisateur ouvre le lien, puis choisit. Le choix ouvre `mail_get`. L'ancrage attend encore un oui. L'aperçu n'est pas une pièce : il n'est pas dans `_index.json`, on ne le cite pas.
- Aucun hit : on le dit, et on nomme la portée. On n'élargit pas la date, l'expéditeur, ni la portée (`scope`, `year`) en silence.

Un oui, c'est « ancre », « stage », « garde-le dans l'affaire », ou la réponse oui à ta question. « Analyse ce mail » n'est pas un oui. `layer=piece` seulement si l'utilisateur dit que ce mail est une pièce. Déjà ancré : le tool renvoie le chemin, tu lis le fichier, tu ne rappelles pas l'outil.

### Question ouverte

« Qu'est-ce qu'on a dit sur la carte EP » : `mail_search` d'abord. Liste entière dans le chat, sujets en liens, comme ci-dessus. Pas de `mail_get` ni `mail_stage` tant que l'utilisateur n'a pas désigné un message. Désigné : `mail_get`. Ancré seulement après un oui.

## Échelle d'outils

1. **`mail_search`** — toujours en premier. Défaut 8 hits, maximum 25.
2. **`mail_get(id="...")`** — le message désigné, pour travailler dessus. Pas d'écriture. S'il est déjà sous `extracts/mail/`, tu lis ce fichier.
3. **`mail_stage(id="...", layer="memoire")`** — seulement après un oui. Déjà ancré : le tool renvoie le chemin, tu lis le fichier, tu ne rappelles pas l'outil. Puis la ligne dans `NOTES.md`.
4. **`mail_export_attachment(id="...", name="...")`** — seulement si le message est stagé et si l'utilisateur veut les octets. Puis `doc_extract` si ce fichier devient une pièce lue.
5. **`mail_unstage(id="...")`** — seulement après un oui : « retire », « désancre », « unstage », « enlève-le de l'affaire ». Un changement de sujet n'est pas un oui. Le tool retire le `.md`, la ligne du journal, les pièces jointes que ce mail a exportées dans `sources/`, et leur miroir dans `extracts/` (`.md`, `.meta.json`, PNG de pages). Un fichier aussi lié à un autre mail ancré reste, le tool le dit. Une image `sources/images/` dont le parent est ce fichier reste, le tool la nomme. Il n'ouvre pas le PST. Il liste les citations restantes dans `NOTES.md`, `output/` et `analysis/` sans les modifier : tu retires ces lignes.

Sans stage, l'info meurt à la compaction. Tant que le message n'est pas ancré, tu t'appuies sur `mail_get` dans cet échange. Une fois ancré, cite `extracts/mail/….md#mail`. Depuis `output/` : `../extracts/mail/….md#mail`.

## Index

`mail.py index` relit un PST seulement si sa taille ou sa date a changé. Les autres ne sont pas ouverts. Outlook doit être fermé : le fichier est verrouillé tant qu'il le tient.

`MAIL_PST` dans `.env` : au plus 16 fichiers. Noms reconnus, sans tenir compte de la casse : `Archive_YYYY.pst` et `Courrier-recent.pst`. Un autre nom s'indexe, et n'entre dans la portée récente que par `scope=all`. Un chemin hors liste est refusé. `Courrier-recent.pst` reçoit le courrier des derniers mois, une ou deux fois par jour. Chaque `Archive_YYYY.pst` ne bouge qu'au rangement de son année. Tu lances l'index toi-même, ou une tâche planifiée lance la même commande. Tu ne lances pas l'index depuis le chat. L'index parcourt toute la liste : seul un fichier dont la taille ou la date a changé est relu.

```powershell
python "$env:AGENT_LAB_HOME/scripts/mail.py" index
```

Trois issues :

- Hits, puis un avis `INDEX PERIME` : tu montres les hits, y compris ceux de ce fichier. L'index SQLite est lu quand même. Tu nommes l'avertissement, tu donnes la commande. Tu ne lances pas l'index. Tu n'élargis pas la date, l'expéditeur, ni la portée. Outlook suffit souvent à changer la date ou la taille en ouvrant le PST.
- Avis `INDEX ABSENT` ou `PST ABSENT` : ce fichier n'a pas de lignes. Tu le dis. Tu ne lances pas l'index.
- Erreur sans hit, aucun PST indexé : tu t'arrêtes et tu donnes la commande. Tu n'inventes pas un parseur.
- `mail_get` et `mail_stage` lisent SQLite. Un `INDEX PERIME` en fin de réponse est un avertissement : tu continues. `mail_export_attachment` répond `INDEX PERIME` : tu t'arrêtes, les octets viennent du fichier, pas de l'index.

## Interdits

- Parser un `.pst` dans l'affaire, le copier, le monter dans Outlook
- Écrire, déplacer, marquer lu, répondre, supprimer dans le PST
- Traiter un chiffre de mail comme `method:native`
- Stager ou désancrer sans un oui explicite
- Exporter une pièce jointe d'un message qui n'est pas stagé
- Envoyer le corpus entier hors du poste

## Échec

Après un essai : `MAIL FAILED: <erreur> — correctif: mail.py diagnose` puis tu t'arrêtes.
