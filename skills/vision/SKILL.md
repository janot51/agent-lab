---
name: vision
description: >-
  Vision skill: describe a pasted image, figure, screenshot, schema, plot,
  capture or PNG when the current model cannot see. Triggers include coller
  une image, "décris cette image", "analyse le schéma", "analyse cette
  figure", "que montre ce graphique", "vision", "regarde cette capture",
  "load the vision skill", "I need vision", DeepSeek without vision,
  albert/deepseek-v4-flash, delegate to Gemma, albert/gemma-4-31b-it.
  Also sources/images/*.png and extracts/*.pdf.pN.png. This file is the
  vision skill. The model in this chat decides first: if it has vision
  (Gemma, Qwen), it describes the pixels itself. A text model
  (DeepSeek, albert/deepseek-v4-flash) calls doc_describe_image. It does
  not call task agent vision. Do not invent pixels. Do not delegate if you can see.
---

# vision

## Quand ne pas utiliser
- Le modèle courant a déjà la vision native → décrire directement.
- Demande d'extraire du texte d'un PDF → doc-read.

## 1. As-tu la vision ?

Tu es le modèle **de ce chat**. Tu décides avant toute description. C'est
cette skill : tu n'en charges pas une autre.

Tu **as** la vision si ton Model ID contient `gemma` ou `qwen`, ou si les
pixels de l'image te sont réellement montrés dans ce tour. Tu décris
toi-même. Tu n'appelles pas `task`. Seulement dans ce cas :

Tu lis les pixels. Tu écris en français, pour quelqu'un qui ne voit pas
l'image : tout ce qui est écrit ou dessiné, aucun commentaire.

Les quatre lignes suivantes disent où regarder. Elles ne sont pas le plan
de ta réponse. Une figure peut en mélanger plusieurs.

- Schéma ou synoptique : chaque bloc, sa forme, son libellé, le texte dedans ; chaque flèche, son origine, sa destination, son libellé, son sens.
- Graphique : le type de tracé, les titres d'axes, les unités écrites, chaque courbe ou série, la légende.
- Tableau : les en-têtes, puis chaque cellule lisible avec sa ligne et sa colonne.
- Capture : les zones et le texte lisible.

Recopie chaque libellé tel qu'il est écrit, abréviation comprise. Une forme
ou un trait se décrit sans nom si aucun nom n'est écrit. Tu n'inventes aucun
nom, aucun chiffre, aucune unité, aucune légende absents de la figure. Un
mot qui n'est pas sur l'image est absent, même s'il est dans le chat.
Texte illisible : [illisible]. Tu ne le devines pas.

Rends exactement ces lignes, dans cet ordre. Une ligne sans objet sur la
figure se termine par « aucune ».

- Sujet :
- Éléments :
- Liaisons :
- Texte lu :
- Tableaux / axes :
- Zone : une position (haut, bas, gauche, droite) où un texte est illisible, ou « aucune »
- Doutes :

Tu **n'as pas** la vision si ton Model ID contient `deepseek` (y compris
`albert/deepseek-v4-flash`), ou si aucun pixel ne t'est montré. Interdit de
décrire ou d'inventer. Seulement dans ce cas, la section 4 :
`doc_describe_image`. Le modèle qui voit les pixels est
`albert/gemma-4-31b-it`. Tu ne le lances pas comme un agent, et tu ne lances
pas `task` agent `vision`.

## 2. Image encore dans un PDF

Si les pixels sont encore dans un binaire PDF, d'abord `doc_render_pages`
(règle page vs figure de la skill `doc-read`). Une page PDF citée va dans
`pages`. Une figure, un tableau, un schéma, un diagramme ou un graphique
sans numéro de page va dans `figure`. « Figure 2 » n'est pas la page 2.
Ensuite seulement, la description porte sur le PNG `extracts/….pdf.pN.png`.

## 3. Image du chat à persister

Image collée à ranger : `doc_stage_image` vers `sources/images/`. Une image
du chat n'est pas une pièce neuve.

- L'utilisateur a nommé le PDF ou la figure : `kind=excerpt` et `from_file` dès ce tour.
- Sinon : appel sans `kind`. Le tool refuse `kind=original` sur ce collage. Colle le Markdown, demande l'origine, attends la réponse. Au tour suivant, le même `dest` avec `kind=original` ou `kind=excerpt`. N'invente pas un parent.

Ensuite seulement, la description porte sur ce PNG.

## 4. Délégation, seulement sans vision

Si la section 1 a conclu que tu as la vision : tu t'arrêtes là, la
description est la tienne.

Sinon, un seul appel : `doc_describe_image(file="<chemin png>", focus="…")`.
`file` est le chemin (`sources/images/….png` ou `extracts/….pdf.pN.png`).
`focus` est une seule question courte, pour orienter le regard. Exemple :
« Où circule l'alimentation sur ce schéma ? ». Interdit dans `focus` : chiffre,
tension, liste de noms, « par exemple », résumé du chat, conclusion de
`NOTES.md`. Si le tool refuse `focus`, rappelle sans `focus`.

Interdit : `task` agent `vision`. Le brief d'un `task` est du texte libre.
Le père y écrit la question et des étiquettes supposées, et le fils les
retrouve sur l'image alors qu'elles n'y sont pas.

Tu attends le bloc : sujet, éléments, liaisons, texte lu, tableaux / axes,
zone, doutes. « aucune » sur une ligne veut dire que ce type d'objet n'est
pas sur la figure. La grille de regard est déjà dans l'outil : `focus` ne
la répète pas. Tu ne relances pas avec une liste d'étiquettes. Tu
rapproches ensuite la description de la question, dans `NOTES.md` et le
livrable. Tu ne fais arbitrer ni la contradiction ni le livrable par cet appel.

## 5. Interdit

- `task` vers `general`, `code`, ou un agent anonyme (sans nom) : il
  recevrait le modèle parent, sans vision.
- bash, `write_file`, `Copy-Item`.

## Contrat d'échec

`doc_describe_image` en échec, ou pas de PNG sur disque : tu le dis. Tu
proposes `/vision` dans **ce** chat, avec l'image déjà jointe (`@` Add Image).
Tu ne contournes pas par un `task`.
