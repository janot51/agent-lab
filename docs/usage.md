# Conduire une affaire

Pour qui : tu as VS Code + Kilo Code, la toolbox est déjà installée, tu as un
paquet de documents et une question technique.

## Ouvrir le bon dossier

Ouvre **le dossier de l'affaire**, jamais `agent-lab`.

La toolbox est globale (`AGENT_LAB_HOME`). L'affaire ne contient que des données
et des livrables. Si tu ouvres `agent-lab`, l'agent travaillera sur le code de
la toolbox au lieu des PDF.

Vérification de 10 secondes : le serveur MCP `agent-lab-doc` expose 12 tools.
Sinon → [install.md](install.md) puis [depannage.md](depannage.md).

## Déroulement

| Tu veux | Tu tapes | Tu dois voir | Tu t'arrêtes |
|---|---|---|---|
| Démarrer | `/intake` | `sources/ extracts/ output/ analysis/` créés, inventaire **chiffré**, question demandée | **Oui.** Pas d'extraction sans feu vert. |
| Ranger une image du chat | `/stage-image nom.png` | fichier dans `sources/images/`, `![](sources/images/…)` dans `NOTES.md`, `![](../sources/images/…)` dans `output/` | Si le tool dit qu'il n'y a pas d'image : recoller dans **ce** chat |
| Voir une page ou une figure en vision | `/render-pages sources/spec.pdf 4` ou demander « la figure 2 » | PNG `extracts/spec.pdf.pN.png`, `../extracts/…` dans `output/` | « figure 2 » n'est pas la page 2 : le tool localise la légende (`figure=`). Jamais tout le PDF. Ne pas réécrire l'extrait `.md` |
| Chercher une procédure interne | `/wiki qualification photodiode` | liste complète, titres en liens cliquables, noms de PJ | Wiki = mémoire. Ne pas filtrer. `wiki_stage` seulement après ton choix. PJ : ouvrir le lien. |
| Extraire | `/ingest` | un `.md` miroir dans `extracts/` par source, ancres `<!-- page:N method:… -->` | Après le dépouillement (3–8 lignes / doc), avant de conclure. |
| Répondre | la question, en français | citations fichier + page, unités SI, section Limites | Si une valeur est `vlm` ou `vlm_disputed` : « à confirmer ». |
| Livrer | `/deliver` | Markdown relu **puis** `output/*.docx` / `.xlsx` / `.pdf` | Après relecture du Markdown, avant le binaire. |
| Clôturer | `/lint` | `AFFAIRE PROPRE`, code 0 | S'il y a une violation : supprimer le fichier, ne pas l'archiver. |

Si les commandes `/` n'apparaissent pas, coller [premiere-session.md](premiere-session.md).

## Layout de l'affaire

```
sources/            originaux, jamais modifiés, jamais lus à la main par l'agent
sources/images/     captures et schémas collés (via `/stage-image`)
extracts/           seule base de citation de **preuve** (Markdown + .meta.json) ; PNG de pages rendues à la demande (`.pdf.pN.png`), hors extraits
extracts/wiki/      mémoire Confluence ancrée (`layer: wiki`) — contexte, pas mesure
output/      livrables
analysis/    scripts de calcul uniquement (numpy, csv, pas pymupdf)
NOTES.md     question, décisions datées, contradictions
AGENTS.md    contrat d'affaire (posé par case_init, ne pas vider)
```

Un PDF à la racine n'existe pas pour l'inventaire. Range-le dans `sources/`.

## Lire un extrait

Chaque page porte son niveau de confiance :

| Ancre | Tu peux | Tu ne peux pas |
|---|---|---|
| `method:native` ou `layout` | citer la valeur | ignorer un charabia manifeste |
| `method:none` / `NEEDS_OCR` | dire que la page n'est pas lue | inventer le contenu |
| `method:vlm` | citer « à confirmer » | mettre le chiffre dans un PV client |
| `vlm_disputed:` | lister les nombres divergents | moyennner ou choisir en silence |

Détail : [extraction.md](extraction.md).

## Calcul numérique

Un `.py` dans `analysis/` est légitime s'il n'importe **aucune** bibliothèque
documentaire. Le lint le vérifie. Lire un Excel pour un fit = `doc_extract`
puis `csv` / JSON, pas `pandas.read_excel`.

## Fin de session

```
/lint
```

Hors Kilo, à la racine de l'affaire :

```powershell
& $env:AGENT_LAB_HOME\.venv\Scripts\python.exe $env:AGENT_LAB_HOME\scripts\case_lint.py
```

Code 0 = propre. Une violation `PARSER` ou `TOOLBOX_LOCALE` est un défaut de
conduite, pas un détail d'hygiène.

## Ce que tu ne demandes jamais

- « Écris un script pour ouvrir ce PDF. »
- Extraire toute l'affaire en `vlm=auto` « pour être sûr ».
- Rasteriser tout un PDF (ou tout `sources/`) en images « pour la vision ».
- Un livrable binaire avant d'avoir lu le Markdown.
