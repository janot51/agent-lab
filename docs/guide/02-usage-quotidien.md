# 2. Usage quotidien dans Kilo

[Index](../README.md) · Précédent : [Vue d'ensemble](01-vue-ensemble.md) · Suivant : [Agents et modes](03-agents-et-modes.md)

Version pas à pas, avec les phrases à coller : [usage.md](../usage.md).

## Avant de commencer (10 secondes)

1. Ouvrir **le dossier de l'affaire** dans VS Code, pas le dépôt `agent-lab`.
2. Panneau Kilo → MCP `lab` : **30 tools**. Sinon : [install.md](../install.md)
   puis [depannage.md](../depannage.md).
3. L'agent sélectionné est **Eliza** (agent par défaut, `default_agent`).

Ouverture lente du panneau : laisser VS Code ouvert entre deux affaires, et
voir les réglages mesurés dans
[2026-11-19-demarrage-vscode.md](../2026-11-19-demarrage-vscode.md).

## Une journée type

| Étape | Vivian dit (ou tape) | Ce qui se passe |
|---|---|---|
| Accueil | « Bonjour » | Rien n'est lancé. Eliza demande si elle normalise l'affaire |
| Normaliser | `/intake` | `case_init` crée `sources/`, `extracts/`, `output/`, `analysis/`, `NOTES.md`, `AGENTS.md`. Fichiers à la racine : Eliza les nomme et attend le mot **`rangé`** |
| Inventaire | `rangé` | `doc_inventory` : tableau chiffré (types, pages, fichiers sans texte). Eliza demande la question technique |
| Question | écrite dans `NOTES.md` | **Arrêt 1** : rien n'est extrait sans « oui, extrais » |
| Extraire | `/ingest` | Miroir Markdown dans `extracts/`, dépouillement de 3 à 8 lignes par document, puis pistes (`case_digest suggest`) |
| Lire | — | **Arrêt 2** : Vivian parcourt les extraits, relit l'original pour les chiffres d'un PV |
| Rédiger | « Rédige la note en Markdown dans `output/` » | Brouillon `output/<nom>.md`, une section par tour si plus de trois `## ` |
| Contrôler | `/qa output/<nom>.md` | `doc_check_citations`, puis `LIVRABLE RECEVABLE` ou `À REPRENDRE` |
| Livrer | « C'est bon, sors le Word » | **Arrêt 3** passé : `doc_write_docx` / `_xlsx` / `_pdf` dans `output/` |
| Clore | `/lint` | **Arrêt 4** : `case_lint`, verdict `AFFAIRE PROPRE` attendu |

Les quatre arrêts (inventaire, dépouillement, Markdown, clôture) sont le
cœur de la méthode : sans eux, l'assistant enchaîne extraction, réponse et
improvisation.

## Les commandes `/`

Déclarées dans `config/kilo.base.jsonc` (clé `command`). Avec le réglage par
défaut `LAB_SINGLE_AGENT=1`, `detect_kilo.py --apply` fait passer `/ingest`,
`/deliver` et `/qa` par Eliza, qui délègue via `task` au sous-agent indiqué ;
avec `LAB_SINGLE_AGENT=0`, la commande lance directement cet agent.

| Commande | Agent | Usage |
|---|---|---|
| `/intake` | eliza | Normaliser une nouvelle affaire et l'inventorier |
| `/ingest` | eliza → ingest | Extraire les sources vers `extracts/` |
| `/qa <fichier>` | eliza → qa | Contrôler un livrable contre les extraits |
| `/deliver` | eliza → deliver | Produire un Word, Excel ou PDF dans `output/` |
| `/lint` | lint | Vérifier qu'aucun parseur n'a pollué l'affaire |
| `/stage-image <nom>` | eliza | Enregistrer l'image collée dans le chat dans `sources/images/` |
| `/render-pages <pdf> <page>` | eliza | Rasteriser une page ou une figure en PNG |
| `/vision` | vision | Décrire une image jointe ou un PNG |
| `/cherche <terme>` | eliza | Chercher un identifiant dans les extraits (FTS5) |
| `/carte <sujet>` | eliza | Chercher dans la carte du projet et ancrer un fichier choisi |
| `/wiki <requête>` | eliza | Chercher dans le wiki Confluence (mémoire, pas preuve) |
| `/mail <requête>` | eliza | Chercher un mail dans les PST locaux |
| `/biblio <requête>` | eliza | Zotero puis web, sources étiquetées `[Wn]` (`LAB_WEB=1`) |
| `/reprendre [nom]` | eliza | Reprendre un brouillon long interrompu |
| `/noter <note> <point>` | eliza | Noter un point à traiter plus tard, sans le traiter |
| `/tableau` | eliza | Tableau de bord du projet (`TABLEAU.md`) |
| `/memoire` | eliza | Lire la mémoire personnelle hors affaire |
| `/retour` | eliza | Déposer une demande d'amélioration du harnais (`demandes/`) |

Si les `/` n'apparaissent pas : coller [premiere-session.md](../premiere-session.md).
Attention : `/memory` (sans e) est la mémoire propre de Kilo, sans rapport.

## Brouillons longs et reprise

- **Régime court** (au plus trois `## `) : rédigé en un tour.
- **Régime long** : Eliza crée `output/reprise/<nom>.md` (cases par section,
  « Prochaine étape »), pose **une** section par tour, puis s'arrête. Un
  second `## ` dans le même tour est refusé par le plugin `lab-draft-guard`.
- `/reprendre` en session neuve liste les reprises en cours et demande
  laquelle ; il ne choisit jamais.
- `/noter <note> <point>` ajoute une case « En attente » dans la reprise
  sans toucher au livrable. Exemple : `/noter note-thermique revoir la marge du chapitre 3`.
- « Statut : terminé » n'est écrit qu'après `verifier:<nom>` = `COHÉRENT`.

## Compaction

Quand la fenêtre se remplit, Kilo résume la conversation et efface les vieux
résultats d'outils. L'agent relit alors `NOTES.md` puis la reprise en cours.
`/compact` permet d'anticiper avant une longue lecture. Règle d'or : **si ce
n'est pas dans `NOTES.md`, ce n'est pas décidé.**

## Hors de VS Code (Windows, facultatif)

- **Envoyer vers → agent-lab (ajouter)** (`install.ps1 -InstallSendTo`) :
  copie un fichier dans `sources/` de l'affaire, l'extrait et réécrit
  l'inventaire de `NOTES.md`.
- **agent-lab (ouvrir le chat)** : `kilo -c` dans le dossier.
- Raccourcis AutoHotkey (accord DSI, `install.ps1 -InstallAhk`) :
  Win+Alt+A (ajouter), Win+Alt+O (ouvrir une citation), Win+Alt+C (chat).

## Ce que Vivian ne demande jamais

« Écris un script pour ouvrir ce PDF », extraire toute l'affaire en vision,
convertir toutes les pages en images, un Word avant d'avoir lu le Markdown,
« fais un RAG sur tout le projet ». Liste complète : [usage.md](../usage.md).
