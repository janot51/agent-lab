---
name: wiki
description: >-
  Search and read the company Confluence wiki (CNES, space ATHENA-XIFU / X-IFU)
  as house memory and procedures, never as a datasheet. Use when the user says
  "cherche dans Confluence", "wiki CNES", "ATHENA-XIFU", "X-IFU", "on a déjà
  tranché ça quelque part ?", "quelle procédure s'applique", "spec interne",
  "mémoire d'affaire 2023", or needs an intranet page URL. Tools: wiki_search,
  wiki_get, wiki_stage, wiki_unstage. Read-only on Confluence. Never wiki_create, never download
  attachments, never treat a wiki number as a measurement unless NOTES.md
  adopts that internal spec.
---

# wiki

Confluence est une **étagère de procédures**. Ce n'est pas une preuve d'affaire.

## Quand ne pas utiliser
- La réponse se trouve déjà dans extracts/ ou NOTES.md → lab-qa.
- Demande de recherche dans les mails → mail.

| Couche | Où | Statut |
|---|---|---|
| Preuve | `extracts/` miroir de `sources/` | datasheet, PV, xlsx — ancres `method:native` |
| Mémoire | `extracts/wiki/` | procédure, glossaire, décision interne — `layer: wiki` |

Une valeur chiffrée prise sur le wiki est **à confirmer**, sauf spec interne
versionnée **adoptée par écrit dans NOTES.md**.

## Échelle d'outils, dans cet ordre

1. **`wiki_search(query="...", limit="8")`** — toujours en premier. Espace
   défaut `ATHENA-XIFU`. Hits **sans corps**, chaque titre en
   `[titre](url)` cliquable, plus date, auteur, noms de PJ. Défaut 8,
   maximum 25. Si l'utilisateur demande plus de résultats : relancer avec
   `limit="20"` (pas 8). `space=` seulement s'il est dans l'allowlist.

   **Restitue la liste TELLE QUELLE** dans le message de chat, liens markdown
   inclus. Le tool `question` n'affiche que du texte brut : titre et id, pas
   d'URL cliquable. Colle donc la liste dans le chat **avant** cet appel.
   Une liste seulement dans `question` laisse l'utilisateur sans lien.
   Ne filtre pas à 1–2 pages. N'appelle **pas** `wiki_get` ni `wiki_stage`
   tant que l'utilisateur n'a pas désigné une page.
2. **`wiki_get(page_id="...")`** — seulement après un choix, et seulement si
   la page n'est pas déjà sous `extracts/wiki/`. Sinon tu lis ce fichier.
   Tu ne rappelles pas l'outil.
3. **`wiki_stage(page_id="...")`** — seulement après un choix, une fois.
   Écrit `extracts/wiki/<espace>/<id>_….md` et le journal `_index.json`.
   Si l'index a déjà cette page, le tool renvoie le chemin sans rappeler
   Confluence : tu lis le fichier, tu ne rappelles pas `wiki_stage`.
   Sans stage, l'info meurt à la compaction. Après succès : une ligne dans
   `NOTES.md` (titre, date, URL, « mémoire, pas mesure »). N'adopte une
   spec chiffrée que si l'utilisateur le dit.
4. **`wiki_unstage(page_id="...")`** — seulement après un oui : « retire »,
   « désancre », « unstage », « enlève-le de l'affaire ». Un changement de
   sujet n'est pas un oui. Le tool retire le `.md` et la ligne du journal.
   Il n'appelle pas Confluence. Il liste les citations restantes dans
   `NOTES.md`, `output/` et `analysis/` sans les modifier : tu retires ces
   lignes.
5. **Repli CLI**, uniquement si le MCP est hors service :
   `python "$AGENT_LAB_HOME/scripts/wiki.py" search --query "..."`.
   Jamais un client REST improvisé dans l'affaire.

Les pièces jointes **ne sont pas téléchargées**. Tu listes les noms et tu
donnes l'URL de la page : cherry-pick manuel. Si une PJ devient preuve, l'humain
l'exporte dans `sources/` puis `/ingest`.

## Interdits

- Traiter une page wiki comme une datasheet `method:native`
- Télécharger ou parser une PJ Confluence
- `wiki_create`, update, comment, label
- Sortir de l'allowlist d'espaces
- Désancrer sans un oui explicite
- Citer un fait wiki **seulement** vu en live (sans `wiki_stage`) dans un livrable
- Envoyer le contenu wiki hors du gateway d'entreprise
- Résumer une search à 1–2 pages « les plus utiles »
- Omettre les liens markdown `[titre](url)` dans le message de chat
- Mettre la liste de hits seulement dans le tool `question`

## Échec

Après un essai : `WIKI FAILED: <erreur> — correctif: wiki.py diagnose`
puis tu t'arrêtes. Si l'admin interdit le token : demander un export
PDF/Word dans `sources/` et passer par `doc_extract`.
