# 7. Affaires et projet

[Index](../README.md) · Précédent : [Mémoire](06-memoire.md) · Suivant : [Ingestion](08-ingestion.md)

## L'affaire : un dossier, une question

Une **affaire** est un dossier de travail qui répond à une question
technique. Vivian l'ouvre dans VS Code ; `case_init` (ou `/intake`) pose le
layout :

| Dossier / fichier | Rôle |
|---|---|
| `sources/` | Originaux de cette affaire, **jamais modifiés** |
| `sources/images/` | Captures et schémas rangés, avec sidecar `.meta.json` |
| `extracts/` | Miroir Markdown des originaux (`.md` + `.meta.json`) : **seule base de citation** |
| `extracts/projet/` | Pages d'autres dossiers du projet, ancrées sur accord |
| `extracts/wiki/`, `extracts/mail/` | Pages Confluence et mails ancrés (mémoire, pas mesure) |
| `output/` | Brouillons Markdown puis livrables Word / Excel / PDF |
| `output/reprise/` | Fichiers de reprise des brouillons longs |
| `analysis/` | Calcul numérique seulement (numpy, csv, json) |
| `NOTES.md` | Question, décisions datées, contradictions, valeurs à confirmer, points ouverts |
| `AGENTS.md` | Contrat du dossier, posé au démarrage (modèle : `templates/AGENTS.case.md`) |
| `.agentlab/` | Historique des Markdown (valider, refuser, restaurer), au format git, sans être un dépôt `.git` |

Un fichier laissé à la racine n'existe pas pour l'inventaire : il faut le
ranger dans `sources/`.

### `mails/` et les mails

Un dossier `mails/` **n'est pas lu** par le harnais. Un `.msg` enregistré
depuis Outlook se dépose dans `sources/` (jamais `sources/mail/`) puis passe
par `/ingest` ; le courrier archivé se consulte par `/mail` dans les PST
locaux ([Ingestion](08-ingestion.md#mails)).

## Le projet, au-dessus

Un **projet** regroupe plusieurs affaires et les documents communs. Quatre
natures de dossier, déclarées par Vivian dans un fichier **`projet.json`** à
la racine du projet (posé à la main, aucun outil ne le génère) :

| Rôle | Contenu | Exemple fictif | L'assistant |
|---|---|---|---|
| Référence | Exigences, ICD, dossiers de définition | `reference/Specifications/` | La propose en premier, ne l'écrit jamais. Jamais une affaire |
| Sujet | Un thème qu'on rouvre | `sujets/Bus-I2C/` | Peut y ajouter une phrase en bas du `NOTES.md`, après un second oui (`carte_report`) |
| Activité | Un événement qui a une fin, nom commençant par la date | `activites/2026-03 Campagne banc thermique/` | En garde le récit daté |
| Pilotage | Contrat, planning, avancement | `pilotage/Planning/` | N'en parle que si la question est contractuelle |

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

Les noms de dossiers sont libres : on les **déclare**, on ne les renomme pas.
Une clé `"ignore"` ajoute des dossiers à ignorer (en plus de `_bak`, `old`,
`temp`, `export`, `.git`, `node_modules`, `.kilo`…). Un dossier `00. Inbox`
non déclaré n'est pas proposé.

Une seconde borne, **`.agent-lab/`**, se pose aussi à la main à la racine du
projet : registre des affaires (pour la mémoire et « Envoyer vers ») et cache
de la carte. Ce n'est pas le marqueur de la carte (`projet.json`).

## La carte du projet (`/carte`, `/cherche`)

- `carte_search` : liste courte **sans corps**, référence en tête, puis sujets
  ou activités selon la question. Un `NOTES.md` ou `output/` d'une autre
  affaire est marqué « conclusion datée ».
- Vivian désigne un fichier ; `carte_stage` en copie les pages lues dans
  `extracts/projet/` (au-delà de 8 pages, il faut nommer les pages ; « ancre
  tout » prend le fichier entier). L'original ne bouge pas.
- `carte_fts` / `/cherche` : recherche plein texte (SQLite FTS5, pas
  d'embeddings) dans les extraits déjà produits. Limite connue : un
  identifiant terminé par un point (`REQ-042.`) n'est pas retrouvé — corrigé
  par la PR #19 ([À venir](14-a-venir.md)).
- Pas de `projet.json` au-dessus : « PROJET ABSENT », l'assistant reste dans
  l'affaire.

## Le tableau de bord : `TABLEAU.md`

`/tableau` appelle `case_digest(kind="tableau")` : `scripts/tableau.py` écrit
`TABLEAU.md` **à la racine du projet** et l'agent le recopie dans le chat.
Rien n'est modifié sous `sources/`.

Colonnes : Affaire, Rôle, Dernière activité, Sources, Livrables, Alertes.
Alertes possibles : inventaire non extrait, extrait périmé, page à OCR,
source non extraite, source plus récente que le dernier livrable, nombre de
« Points ouverts » et de « Valeurs à confirmer » de `NOTES.md`, rédaction en
cours (reprises et points en attente).

Au plus 50 affaires (`MAX_CASES`). Un `projet.json` minimal
(`{"roles":{"affaire":"."}}`) suffit au tableau, pas à la carte.

## Cinq règles de rangement

1. Le layout d'affaire se pose sur une feuille (un sujet ou une activité),
   le jour où l'on y travaille.
2. La référence n'a ni discussion ni `extracts/`.
3. Un thème se rouvre ; un événement se termine (nom daté).
4. Un document a une seule maison : on ancre les pages lues, on ne copie pas
   la spec dans chaque affaire.
5. Ce que Vivian écrit (conclusions, `NOTES.md`) reste dans le sujet ou
   l'activité, pas à côté de la spec.

Détail et exemples : [usage.md](../usage.md#2-ranger-le-projet).
