---
name: carte
description: >-
  Chercher dans la carte du projet au-dessus de l'affaire ouverte et ancrer
  un fichier choisi. À utiliser quand l'utilisateur dit "cherche dans le
  projet", "carte du projet", "ailleurs dans le projet", "dans la reference",
  "dans un autre sujet", "campagne d'essais", "qu'est-ce qu'on a deja dit",
  "spec hors dossier", "dossier de definition", ou a besoin d'un document
  hors de ce dossier. Tools : carte_search, carte_get, carte_stage,
  carte_unstage, carte_report, carte_fts. Commande /cherche dans l'affaire
  ouverte. Lecture seule sur le fichier canonique. Pas d'embeddings, pas de
  base vectorielle.
---

# carte

La carte dit où aller voir. Elle ne répond pas à la place de l'affaire ouverte.

Quatre rôles, déclarés dans `projet.json` à la racine du projet. Les chemins
sont ceux du projet. Le code n'en connaît aucun.

| Rôle | Ce que c'est | Écriture |
|---|---|---|
| `reference` | Specs, ICD, dossiers de définition. Proposée en premier | Jamais |
| `sujets` | Thème durable. Une feuille travaillée est une affaire | `carte_report` seulement, en bas de son `NOTES.md` |
| `activites` | Événement daté. Une feuille ouverte est une affaire | Jamais depuis une autre affaire |
| `pilotage` | Contrat, planning | Absent, sauf question contractuelle |

## Mise en place du projet

Le projet carte se reconnaît par un `projet.json` à la racine voulue, pas
dans l'affaire. Tu ne l'écris pas. Vivian le pose à la main : aucun outil
ne le génère. L'arbre des dossiers est dans `docs/usage.md` (Ranger le
projet). Format minimal :

```json
{
  "roles": {
    "reference": ["reference"],
    "sujets": ["sujets"],
    "activites": ["activites"],
    "pilotage": ["pilotage"]
  }
}
```

Au moins un chemin dans `reference`, `sujets` ou `activites`. `"ignore"`
est facultatif. La recherche remonte depuis l'affaire jusqu'au home, pas
plus haut. Le dossier `.agent-lab` est une autre borne (mémoire, Envoyer
vers) : ce n'est pas le marqueur carte.

L'activité garde le récit daté. Le sujet garde l'énoncé durable. On n'ancre
qu'un fichier choisi, jamais un dossier.

L'index est un catalogue de noms. Un extrait Markdown déjà produit y ajoute
ses titres et ses mots. La ligne affichée reste le titre. Pas d'embeddings.
Pas de base vectorielle.

## Échelle d'outils, dans cet ordre

1. **`carte_search(query="...", focus="")`** — en premier, dès qu'une question ou des mots disent quoi chercher.
   La `query` reprend ces mots. Tu ne la composes pas.
   Sans question et sans mots : tu demandes ce qu'il cherche dans la carte, et tu n'appelles pas l'outil.
   Une activation seule, une salutation, un rappel de procédure, un `query=` vide ne comptent pas.
   Tu ne tires pas la requête d'un marqueur, d'un titre de fichier, ni d'`AGENTS.md`.
   - `focus="sujet"` si la question est le fonctionnement ou l'implémentation.
   - `focus="activite"` si c'est une campagne, une anomalie ou une revue.
   - `focus="pilotage"` seulement si la question est contractuelle.
   - Sinon laisse `focus` vide : référence, puis sujets, puis activités.
   Hits **sans corps**, plafond 8 par rôle. La référence reste en tête.
   `output` et `NOTES.md` d'une autre affaire portent `conclusion datee`.

   **Restitue la liste TELLE QUELLE** dans le message de chat. Le tool
   `question` n'affiche que du texte brut. Colle la liste dans le chat avant
   cet appel. N'appelle **pas** `carte_get` ni `carte_stage` tant que
   l'utilisateur n'a pas désigné un chemin.

2. **`carte_get(path="...")`** — seulement après un choix. Aperçu borné et
   nombre de pages. Pas de copie. Un dossier : des noms, pas un corps.

3. **`carte_stage(path="...", pages="")`** — seulement après un oui (« ancre »,
   « stage », « garde-le », ou oui à ta question). Écrit
   `extracts/projet/…` et le journal `_index.json`. Le canonique n'est pas
   modifié. Au-delà de 8 pages, feuilles ou diapos, `pages` est obligatoire
   (`1` ou `3-5,8`), plafond 8. `pages=all` seulement après un oui explicite
   « ancre tout » ou « tout le document ». `1-87` est refusé. Un fichier
   long ou lent s'ancre quand même : le plafond de 180 s vaut pour un lot,
   pas pour ce seul fichier déjà choisi. `pages=all` attend la fin, y compris
   un PDF de plus de cent pages. Tu ne conclus pas « trop lourd » et tu ne
   proposes pas de couper à 8 pages si l'utilisateur a dit d'ancrer tout.
   Un second appel sur le même fichier remplace l'instantané, il ne l'allonge pas.
   Déjà ancré, même sha, mêmes pages : le tool rend le
   chemin, tu lis le fichier, tu ne rappelles pas l'outil. Les mots de
   l'instantané sont enregistrés sur le fichier canonique : une recherche
   suivante retrouve le document par ces mots, pas seulement par son nom.
   `carte_unstage` retire ces mots. Une extraction de `sources/` fait la même
   chose sur cette source. Après succès : une ligne dans `NOTES.md`
   (chemin, date, rôle, couche).

4. **`carte_unstage(path="...")`** — seulement après un oui : « retire »,
   « désancre », « unstage », « enlève-le de l'affaire ». Un changement de
   sujet n'est pas un oui. Le tool retire l'instantané et la ligne du journal.
   Il n'écrit pas le canonique. Il liste les citations restantes : tu retires
   ces lignes.

5. **`carte_report(target="sujets/.../NOTES.md", sentence="...")`** — second
   oui, distinct du stage. La phrase est celle que l'utilisateur a déjà
   confirmée. Append seulement, en bas du `NOTES.md` d'un sujet. Refus sur la
   référence, une activité ou le pilotage.

6. **MCP hors service** : `OUTIL MANQUANT: carte — MCP lab hors service`.
   Tu t'arrêtes. Tu ne lances pas de python.

Sans `projet.json` au-dessus de l'affaire : tu le dis, tu restes dans
l'affaire. Tu cites le geste : le poser à la main à la racine du projet,
pas dans l'affaire, avec au moins un des trois rôles. Tu n'inventes pas
un marqueur et tu n'écris pas le fichier.

## Confiance

| Couche | Dans un livrable |
|---|---|
| `reference`, `extrait` | Selon `method:` de la page, comme un extrait de `sources/` |
| `conclusion` | À confirmer. C'est le `NOTES.md` ou le `output/` d'une autre affaire |
| sha changé, `PERIME` | Ne pas relire l'instantané. Redemander un stage |

Depuis `output/` : `../extracts/projet/….md#page:N`. Les hits `carte_fts` arrivent
déjà entre crochets : copie le jeton tel quel, espaces compris, sans chemin nu.

## Interdits

- `carte_search` sans question ni mots donnés par l'utilisateur
- Une `query` tirée d'un marqueur, d'un titre ou d'`AGENTS.md`
- Ancrer un dossier entier
- Écrire le fichier canonique, la référence, ou le `NOTES.md` d'une activité
- `carte_stage` ou `carte_get` avant un choix
- `pages=all` sans un oui « ancre tout »
- Plusieurs `carte_stage` pour additionner des pages : le dernier remplace
- `carte_report` sans un second oui, ou avec une phrase que tu inventes
- Chercher le pilotage pour une question technique
- Embeddings, base vectorielle, résumé par modèle dans la carte
- Citer un fait seulement vu dans `carte_get`, sans `carte_stage`, dans un livrable

## Échec

Après un essai : `CARTE FAILED: <erreur> — correctif: projet.json au-dessus de l'affaire, ou chemin hors rôle`
puis tu t'arrêtes. Un message `lourds` n'est pas un `projet.json` manquant :
le fichier n'a pas rendu de texte. Tu remontes l'erreur. Tu n'écris pas un
parseur pour contourner.
