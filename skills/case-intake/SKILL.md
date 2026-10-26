---
name: case-intake
description: >-
  Normalise a new engineering case folder and inventory its documents before any
  analysis. Use when the user opens a folder of mixed documents, says "nouvelle
  affaire", "prépare ce dossier", "range ce répertoire", "qu'est-ce qu'il y a
  dans ce dossier", "fais l'inventaire", "on démarre une nouvelle étude", or
  when the workspace contains PDF, DOCX, XLSX, XLS, PPTX or CSV files with no
  sources/ extracts/ output/ layout yet. Also use when the user pastes an image
  in chat and says "sauvegarde cette image", "enregistre la capture", "mets
  l'image du chat dans sources", "save this screenshot to sources", or wants
  that image referenced from NOTES.md. Creates the folder convention, drops
  the AGENTS.md and NOTES.md context files, and reports real page, sheet and
  slide counts. Does NOT extract content.
---

# case-intake

Premier contact avec une affaire. Ton travail est de rendre le dossier
exploitable et de dire ce qu'il contient, sans rien interpréter.

## Quand ne pas utiliser
- L'affaire est déjà inventoriée et structurée → passe directement à doc-read ou lab-qa.
- L'utilisateur demande d'extraire ou d'analyser un document → doc-read.

## Règles dures

1. L'outillage est global. Tu ne crées ni script, ni `.venv`, ni
   `requirements.txt` dans l'affaire. Jamais, sous aucun prétexte.
2. Tu ne déplaces aucun fichier de l'utilisateur sans son accord explicite.
3. Tu n'extrais rien à cette étape. L'extraction est une décision de
   l'utilisateur, prise après l'inventaire.
4. Les comptages que tu annonces viennent du tool, pas de ton estimation.

## Procédure

1. Appelle `case_init`. Il crée `sources/`, `sources/images/`, `extracts/`,
   `output/`, `analysis/` et pose `AGENTS.md` et `NOTES.md` s'ils manquent.
2. Si `case_init` signale des documents à la racine, propose de les déplacer
   dans `sources/` et **arrête-toi**. N'appelle pas `doc_inventory` tant que
   `sources/` est vide : un inventaire vide n'est pas une erreur d'encodage.
3. Après le rangement, appelle `doc_inventory`.
4. Rapporte en français, de façon dense :
   - nombre de fichiers par type et volume total (pages, feuilles, diapos),
   - fichiers marqués `NEEDS_OCR`, nommés un par un,
   - fichiers marqués `LOURD`, nommés un par un. Tu ne les proposes pas dans
     l'extraction. `allow_heavy=true` seulement après un oui, sur ce fichier,
   - fichiers non pris en charge, avec ce qu'il faudrait en faire,
   - et rien d'autre. Pas de résumé de contenu : tu ne l'as pas lu.
5. Écris la section « Inventaire » de `NOTES.md` avec ces chiffres.
6. Demande à l'utilisateur la question technique à laquelle l'affaire doit
   répondre, et inscris-la dans la section « Question » de `NOTES.md`.
7. Termine en proposant l'extraction : « J'extrais tout, ou seulement une
   partie ? »

## Image collée dans le chat

Kilo montre l'image au modèle ; les octets sont dans `kilo.db`, pas dans un
fichier que bash pourrait copier. `sources/` est en `edit: deny`. Donc :

1. Appelle `doc_stage_image(dest="sources/images/<nom-court>.png")`. Un nom seul
   (`schema_alim.png`) suffit : le tool pose dans `sources/images/`. Ne passe
   **pas** de base64.
   - L'utilisateur a nommé un binaire **déjà** dans `sources/` : `kind="excerpt"`,
     `from_file="sources/<fichier>"`, `from_page` / `from_figure` si connus.
   - Sinon une image collée n'est pas une pièce neuve : n'envoie pas `kind`.
     Le tool refuse `kind="original"` tant qu'il lit `kilo.db`. Colle le
     Markdown, **demande**, attends la réponse. Au tour suivant, le même
     `dest` avec `kind` (sans recoller). N'invente pas un parent.
2. Interdit : `Copy-Item`, `write_file`, inventer un chemin, annoncer un succès
   sans le retour du tool.
3. Le tool rend deux lignes `![…](…)` plus `provenance_line`. **Toi** tu colles
   `sources/images/…` dans `NOTES.md`, `../sources/images/…` dans `output/*.md`
   ou `analysis/*.md`, et la ligne de provenance sous l'image. Un lien
   `sources/…` depuis `output/` est cassé.
4. Si le tool dit qu'il n'y a pas d'image : STOP. Demande de recoller l'image
   dans **ce** chat (Shift+glisser ou `@` → Add Image), ou de déposer le
   fichier à la main dans `sources/images/`. Ne contourne pas.

## Le couloir d'analyse

`analysis/` existe pour le travail numérique : ajustements, moyennes, SNR,
tracés. Un `.py` y est légitime **à condition de n'importer aucune bibliothèque
documentaire**. C'est cette condition, et elle seule, qui distingue un script
d'analyse d'un parser déguisé.

## Contrat d'échec

Si `case_init`, `doc_inventory` ou `doc_stage_image` ne répond pas, tu t'arrêtes et tu réponds :

`OUTIL MANQUANT: MCP lab injoignable — correctif: vérifier la config MCP de Kilo, puis relancer`

Tu ne compenses pas en écrivant du code. Un dossier non inventorié est un
dossier dont on ne sait rien : c'est un état acceptable et honnête.
