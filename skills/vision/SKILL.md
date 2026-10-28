---
name: vision
description: >-
  Décrire un PNG déjà sur disque, ou les pixels qu'un modèle voyant (Gemma,
  Qwen) a sous les yeux. À utiliser quand l'utilisateur dit "décris cette image",
  "que montre ce graphique", "regarde cette capture", "vision", ou
  désigne sources/images/*.png ou extracts/*.pdf.pN.png. Pas pour rasteriser
  une page ou une figure encore dans un PDF : skill doc-read. Pas pour
  enregistrer une image du chat : skill case-intake. Le modèle de ce chat
  tranche : s'il voit les pixels, il décrit. Un modèle texte appelle
  doc_describe_image. Il n'appelle pas task agent vision. Ne pas inventer
  de pixels. Ne pas déléguer si tu vois.
---

# vision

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

Si les pixels sont encore dans un PDF, skill `doc-read` d'abord
(`doc_render_pages`). Ensuite seulement, la description porte sur le PNG
`extracts/….pdf.pN.png`.

## 3. Image du chat à poser

Image collée qui n'est pas encore un fichier : skill `case-intake`
(`doc_stage_image`). Ensuite seulement, la description porte sur ce PNG.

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
