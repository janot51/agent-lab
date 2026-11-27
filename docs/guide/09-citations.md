# 9. Citations cliquables

[Index](../README.md) · Précédent : [Ingestion](08-ingestion.md) · Suivant : [Sources externes](10-sources-externes.md)

## Pourquoi

Dans un livrable, chaque chiffre doit pouvoir être retrouvé dans l'original,
à la page. La citation relie le Markdown de `output/` à l'extrait, et
l'extrait à l'original. Elle est à la fois **contrôlable** (`/qa`) et
**cliquable** (aperçu VS Code, Word, PDF).

## Le format

| Forme | Exemple fictif | Statut |
|---|---|---|
| Page d'un extrait | `0,65 A/W [../extracts/fournisseur/spec.pdf.md#page:12]` | Mesure citée, contrôlable |
| Page d'un original PDF | `[sources/spec.pdf#page:12]` | Reconnue par le contrôle |
| Mail isolé | `[../extracts/compte-rendu.msg.md#mail]` | À confirmer |
| Page de la carte | `[../extracts/projet/….md#page:N]` | Comme un extrait |
| Calcul | `[../analysis/marge.py#calcul]` | Avertissement `CALCUL` |
| Web / Zotero | `[W1]` + ligne `W1.` dans `## References externes` | `WEB`, jamais une preuve `native` |
| Ordre de grandeur | `[MODÈLE]` | Toujours « à confirmer » |

Dans `output/*.md`, les chemins partent de `output/`, d'où le `../`. Dans
`NOTES.md`, Eliza écrit les faits avec la même ancre `[../extracts/….md#page:N]`.

## Le contrôle : `/qa`

`/qa output/note.md` (ou « Relis `output/note.md` avec le contrôle des
citations ») fait appeler `doc_check_citations` par l'agent `qa`, qui
n'écrit rien. Le contrôle ne se lance **jamais tout seul**.

| Code | Sens | Verdict |
|---|---|---|
| `FICHIER`, `PAGE`, `ABSENT`, `SANS_CITATION`, `WEB_REF` | Fichier introuvable, mauvaise page, nombre absent de la page, nombre sans citation, référence web mal formée | `LIVRABLE À REPRENDRE` |
| `A_CONFIRMER`, `WIKI`, `MAIL`, `WEB`, `MODELE`, `CONCLUSION`, `CALCUL`, `ANNOT` | Source non imprimable comme mesure | Reste « à confirmer » |

Pour une page `native`, le `.meta.json` porte les nombres lus sur la page :
le nombre cité doit en égaler un (`0,65` et `0.65` sont le même nombre).
Codes `case_lint` et texte exact attendu : [reference.md](../reference.md).

## L'aperçu VS Code : extension `agent-lab.cite`

Extension maison (`editors/vscode-cite/`, version 0.6.0), copiée par
`install.ps1` dans `%USERPROFILE%\.vscode\extensions\agent-lab.cite-<version>`
(et enregistrée par `scripts/register_vscode_cite.py`). Fonctionne dans
VS Code / Kilo Code, **pas dans Cursor**.

Dans l'aperçu Markdown d'un `output/*.md` :

- une citation s'affiche `[n p.N]` ; le clic ouvre le PDF **à la page**
  (SumatraPDF en priorité, sinon Acrobat, sinon lecteur par défaut en page 1) ;
  une citation `.docx.md`, `.xlsx.md`, `.pptx.md` ouvre le fichier sans page ;
- au survol, une infobulle reprend l'extrait de la page (calculé par
  `scripts/cite_render.py`) ;
- un tableau **Sources** termine l'aperçu ;
- les notes `output/reprise/` gardent le chemin complet.

Réglages : `agentlab.citeStyle` (`numero` par défaut, ou `chemin`),
`agentlab.citeTooltipMax` (300), `agentlab.home`.

Commandes de l'extension :

| Commande | Rôle |
|---|---|
| `agent-lab : carte de la note` | Carte de la note (`scripts/note_map.py`) : sections, citations, héritage |
| `agent-lab : valider les changements` | Valide l'état courant d'un Markdown dans `.agentlab/` |
| `agent-lab : refuser les changements` | Revient à la dernière version validée |
| `agent-lab : restaurer une version` | Restaure une version antérieure |

L'historique `.agentlab/` se consulte aussi à la main :
`git --git-dir=.agentlab log` (voir
[2026-11-18-versions-sans-git-exe.md](../2026-11-18-versions-sans-git-exe.md)).

## Dans le Word et le PDF livrés

`doc_write_docx` / `doc_write_pdf` (moteur `scripts/write_office.py`)
reprennent le même plan de rendu que l'aperçu : citation `[n p.N]`
cliquable vers la page, survol Word avec un extrait, tableau **Sources** en
fin de document (chemins en texte brut). Ancien affichage : option
`--cite-style chemin`. Les numéros de l'aperçu peuvent différer de ceux du
DOCX (voir [reference.md](../reference.md#extension-vs-code-agent-labcite)).

## Ouvrir une citation hors VS Code

- Depuis le chat : outil `doc_open_source`.
- Raccourci **Win+Alt+O** (AutoHotkey, facultatif) : ouvre la citation
  sélectionnée ou copiée, depuis Word, un mail ou le chat.
- `tools/ouvrir_citation.py` / `scripts/open_source.py` en ligne de commande.
- Variables `LAB_SUMATRA` / `LAB_ACROBAT` pour forcer un lecteur.
