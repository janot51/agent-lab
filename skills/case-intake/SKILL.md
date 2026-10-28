---
name: case-intake
description: >-
  Normaliser un dossier d'affaire et l'inventorier, seulement sur demande
  explicite : "nouvelle affaire", "prépare ce dossier", "range ce
  répertoire", "qu'est-ce qu'il y a dans ce dossier", "fais l'inventaire",
  "on démarre une nouvelle étude", ou /intake. Une salutation ne déclenche
  pas ce skill, même si un PDF est à la racine. Aussi s'il colle une image
  et dit "sauvegarde cette image", "enregistre la capture", "mets l'image
  du chat dans sources", "save this screenshot to sources", ou veut cette
  image citée depuis NOTES.md. Poser l'image dans sources/images/, pas la
  décrire : la description est la skill vision. Pose la convention de
  dossiers, dépose AGENTS.md et NOTES.md, rapporte les vrais comptages de
  pages, feuilles et diapos. N'extrait pas le contenu. Ne copie aucun fichier.
---

# case-intake

Ce skill ne démarre que sur une demande explicite. Une salutation ne lance
aucun outil : tu salues, et s'il n'y a pas encore `sources/`, tu demandes
si Vivian veut normaliser. Tu attends.

Premier contact demandé. Ton travail est de rendre le dossier exploitable
et de dire ce qu'il contient, sans rien interpréter. Tu ne copies aucun
fichier dans `sources/`, et tu ne dis jamais que tu le recopies.

## Règles dures

1. L'outillage est global. Tu ne crées ni script, ni `.venv`, ni
   `requirements.txt` dans l'affaire. Jamais, sous aucun prétexte.
2. Tu ne déplaces aucun fichier. Ni bash, ni `Copy-Item`, ni un tool.
   Le rangement est le geste de l'utilisateur. « oui », « ok » et
   « déplace » ne sont pas un signal.
3. Tu n'extrais rien à cette étape. L'extraction est une décision de
   l'utilisateur, prise après l'inventaire.
4. Les comptages que tu annonces viennent du tool, pas de ton estimation.

## Procédure

1. Appelle `case_init`. Il crée `sources/`, `sources/images/`, `extracts/`,
   `output/`, `analysis/` et pose `AGENTS.md` et `NOTES.md` s'ils manquent.
2. S'il nomme des fichiers à la racine, nomme-les. Tu ne les copies pas.
   Dis seulement : « Range dans `sources/` ce que tu veux inventorier.
   Les images vont dans `sources/images/`. Laisse à la racine ce que tu
   ne prends pas. Puis écris : rangé. »
   Arrête-toi. Pas de `doc_inventory` dans ce tour.
3. Le mot entier « rangé » ou « range » est le seul signal, seul ou dans
   la phrase, majuscules ignorées. « ranger », « oui », « déplace » ne
   comptent pas. Appelle alors `doc_inventory`.
   - `sources/` vide : nomme la liste du tool, redis la phrase de
     l'étape 2, arrête-toi. N'écris pas la section Inventaire.
   - Inventaire reçu : rapporte-le. La ligne « Encore a la racine » se
     nomme en une ligne et ne bloque pas. Tu n'en redemandes pas le
     rangement. Ces fichiers restent hors inventaire.
4. Rapporte en français, de façon dense :
   - nombre de fichiers par type et volume total (pages, feuilles, diapos),
   - fichiers marqués `NEEDS_OCR`, nommés un par un,
   - fichiers marqués `LOURD`, nommés un par un. Tu ne les proposes pas dans
     l'extraction. `allow_heavy=true` seulement après un oui, sur ce fichier,
   - fichiers non pris en charge, avec ce qu'il faudrait en faire,
   - et rien d'autre. Pas de résumé de contenu : tu ne l'as pas lu.
5. Seulement si l'étape 3 a reçu un inventaire : écris la section
   « Inventaire » de `NOTES.md` avec ces chiffres.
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
