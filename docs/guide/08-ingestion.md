# 8. Ingestion : des originaux aux extraits

[Index](../README.md) · Précédent : [Affaires et projet](07-affaires-et-projet.md) · Suivant : [Citations](09-citations.md)

## Le principe

L'agent ne lit jamais un binaire. Il demande au serveur MCP `lab` de
convertir chaque original de `sources/` en **Markdown miroir** dans
`extracts/`, une fois. C'est ce Markdown qu'on lit, qu'on cite et qu'on
contrôle.

```text
sources/fournisseur/spec.pdf
  → extracts/fournisseur/spec.pdf.md         (texte, ancres de page)
  → extracts/fournisseur/spec.pdf.meta.json  (SHA-256, méthode, nombres)
```

Moteur : `scripts/extract.py`, appelé par l'outil `doc_extract`.

## Le parcours

1. **`/intake`** : `case_init` puis, après le mot `rangé`, `doc_inventory` :
   pages, feuilles, diapos, fichiers sans texte (`NEEDS_OCR`), état de chaque
   source (`A EXTRAIRE`, `DEJA EXTRAIT`, `PERIME`, `LOURD`).
2. Vivian écrit la question dans `NOTES.md` et dit « oui, extrais ».
3. **`/ingest`** : `doc_extract` sur les sources sans miroir, puis un
   dépouillement de 3 à 8 lignes par document (nature, grandeurs clés avec
   unité SI et page, tableaux utiles, manques), puis la liste de **pistes**
   (`case_digest suggest` : un même identifiant vu dans un autre extrait).
   Une piste est une proposition, pas une conclusion.

Règles de l'agent :

- Un `.md` déjà présent avec son `.meta.json` **se lit** ; on ne réextrait pas.
- `PERIME` (les octets de l'original ont changé) : `doc_extract(file=…, force=true)`
  sur ce seul fichier.
- `LOURD` (plus de 20 s à l'inventaire) ou `heavy` (plafond de 180 s par
  fichier) : hors du lot ; `allow_heavy=true` seulement après un oui.
- La vision (`vlm`) est **éteinte par défaut** ; on ne l'active que sur
  demande explicite.

## Formats

| Format | Moteur | Remarque |
|---|---|---|
| `.pdf` | PyMuPDF + pymupdf4llm | Une ancre par page, méthode choisie page par page |
| `.docx` | python-docx | Titres, tableaux |
| `.xlsx` `.xlsm` `.xlsb` `.xls` `.ods` | python-calamine | Sans LibreOffice |
| `.pptx` | python-pptx | Notes de diapo conservées |
| `.csv` `.tsv`, texte | stdlib + charset-normalizer | CSV tronqué à 400 lignes dans l'extrait |
| `.msg` | olefile | Ancre `#mail` ; pièces jointes nommées seulement |
| `.doc` `.ppt` `.eml` | — | **Non lus** : convertir en amont (`.docx`, `.pptx`, `.msg` ou PDF) |

Détail : [extraction.md](../extraction.md).

## PDF : les ancres `method:`

Chaque page d'un extrait PDF porte une ancre, par exemple
`<!-- page:12 method:native -->`. Elle dit **comment** le texte a été lu :

| Méthode | Confiance dans un livrable |
|---|---|
| `native`, `layout` | Imprimable, après un coup d'œil si nécessaire |
| `vlm` | « À confirmer », avec source et page |
| `vlm_disputed` | Non : on liste les deux lectures, on ne moyenne pas |
| `none` / `NEEDS_OCR` | Page non lue : on le dit, on n'invente pas |

Pour une page illisible ou une figure : `doc_render_pages` (`/render-pages
sources/spec.pdf 4`) produit `extracts/spec.pdf.p4.png` ; « figure 2 » n'est
pas « page 2 ». On ne rasterise jamais un PDF entier. La description passe
par `doc_describe_image` ou `/vision`.

Annotations Acrobat : `doc_extract_annot` écrit un `.annot.md` à part ;
un nombre collé à ce lien n'est pas une mesure.

## Mails

| Cas | Chemin |
|---|---|
| Un mail isolé `.msg` | Déposer dans `sources/` (pas `sources/mail/`), puis `/ingest`. Citation `extracts/….msg.md#mail` |
| Un `.eml` | Non lu : imprimer en PDF, ou passer par `/mail` |
| Le courrier archivé | `/mail` : index SQLite des PST listés dans `MAIL_PST` (au plus 16) |
| Un dossier `mails/` | Non lu par le harnais |

Pour `/mail`, l'index se construit une fois, à la main :

```powershell
python "$env:AGENT_LAB_HOME/scripts/mail.py" index
```

La recherche rend une liste de sujets avec un aperçu `.txt` sous
`extracts/mail/_preview/` ; l'ancrage (`mail_stage`) et l'export d'une pièce
jointe vers `sources/` attendent un oui. Un chiffre de mail reste « à
confirmer ».

## Ajouter un fichier sans ouvrir VS Code

Clic droit → **Envoyer vers → agent-lab (ajouter)** : copie dans `sources/`,
extraction, réécriture de la section Inventaire de `NOTES.md`. Journal :
`%LOCALAPPDATA%\agent-lab\logs\agentlab.log`.

## Repli en ligne de commande

À la racine de l'affaire, si le MCP est indisponible (`$py` = Python du venv
d'agent-lab) :

```powershell
& $py "$env:AGENT_LAB_HOME\scripts\extract.py" --in sources --out extracts --root .
```

Liste complète des commandes de repli : [reference.md](../reference.md#cli-de-repli).
