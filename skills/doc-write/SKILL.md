---
name: doc-write
description: >-
  Produire des livrables Office et PDF : rapports DOCX, classeurs XLSX,
  documents PDF. À utiliser quand l'utilisateur dit "sors un Word", "génère
  un rapport", "fais-moi un Excel", "produis le PV", "exporte en PDF",
  "rédige le compte rendu", "mets ça dans un tableau Excel", "brouillon long",
  "output/reprise/", "reprise", "une section par tour", ou demande un
  .docx .xlsx .pdf. Ne jamais construire le fichier soi-même avec python-docx,
  openpyxl, python-pptx, reportlab ou une ligne de commande LibreOffice.
---

# doc-write

Tu rédiges le contenu. Un tool fabrique le fichier.

## Procédure

1. **Brouillon long** : une section vaut un titre `## `. Au plus trois `## `
   dans le livrable : rédige en un tour, sans fichier de reprise. Au-delà,
   avant la première ligne du livrable, crée `output/reprise/<nom>.md` (nom de
   base du livrable) s'il manque, au format ci-dessous. Écris la reprise
   exactement au modèle ci-dessous : une étiquette par ligne (Livrable :,
   Statut :, …), sans titre ni puce sur les étiquettes.
   Aucune ligne de la reprise ne commence par `#`.
   Pose une seule section par `edit` sur la
   dernière ligne non vide (500 mots au plus). Le plafond vaut par `edit`,
   jamais par section : une section inachevée reste décochée, le tour suivant
   continue sur la dernière ligne non vide. Coche la case avec la date seulement
   une fois la section posée, mets à jour « Prochaine étape ». S'arrête : plus
   aucun outil dans ce tour ; le suivant est `/reprendre` ou un nouveau message.
   Promotion : on ne copie dans NOTES.md que trois choses : une contradiction,
   un chiffre issu d'une page `vlm` ou `ocr`, une décision qui vaut au-delà de
   cette note. Une phrase déjà citée dans le brouillon n'est pas recopiée.
   Ça va dans NOTES.md tout de suite (Eliza ou chef l'écrit ; deliver rend un
   bloc `### À AJOUTER DANS NOTES.md`), avant de
   continuer la section, avec l'ancre ou « à confirmer ». Avant « Statut :
   terminé », Eliza ou chef appelle
   `case_digest(kind="reprise", files="verifier:<nom>")` ; « terminé » n'est
   écrit que sur `COHÉRENT`.

   ```
   Reprise — <nom>
   Livrable : output/<chemin relatif>.md
   Statut : en cours
   Créée : AAAA-MM-JJ

   Sections :
   - [x] <titre exact du 1er ## du livrable> (AAAA-MM-JJ)
   - [ ] <titre exact du 2e ##>
   - [ ] <titre exact du 3e ##>

   Renvois NOTES.md :
   - Décisions du AAAA-MM-JJ (choix de la valeur retenue)
   - Valeurs à confirmer : <grandeur>

   Décisions de rédaction :
   - AAAA-MM-JJ : <une ligne : plan, ordre, ton, périmètre de la note>

   Sources à relire :
   - `extracts/<fichier>.pdf.md` p. 12, 14

   En attente :

   Prochaine étape : <une phrase : quelle section, avec quoi>
   ```

   En attente : les points que l'utilisateur garde pour plus tard (« note ce
   point à modifier dans la note toto.md ») vont sous « En attente : », une case
   par point, `- [ ] <le point, section visée> (AAAA-MM-JJ)`, jamais sous
   « Sections : ». Un point en attente n'est pas une section : Eliza ou chef le
   consigne par `case_digest(kind="reprise", files="noter:<nom>|<point>")` (ou
   l'utilisateur par `/noter <nom> <point>`), jamais avec `edit` ; le script
   remet « Statut : en cours ». Eliza ou chef demande « Je le traite maintenant ou je
   le garde pour plus tard ? » et s'arrête ; il n'est traité que sur choix
   explicite de l'utilisateur. Tant qu'une case reste non cochée, la note est en
   cours, et `verifier:` rend un ÉCART pour chaque point en attente ouvert.

   Portée des cases : une case est une ligne non indentée qui commence par
   `- [ ]`, `- [x]` ou `- [X]` ; ailleurs que sous « En attente : », elle compte
   comme section. La reprise n'a de case que sous « Sections : » et « En
   attente : », et aucun bloc de code. Un point tient sur une seule ligne.

   Compaction : quand la fenêtre se remplit, Kilo résume la conversation et
   efface les vieux résultats d'outils (`[Old tool result content cleared]`).
   Avant toute lecture longue (un extrait entier, plusieurs pages) et à la fin
   de chaque section, la reprise est déjà à jour : cases, « Prochaine étape » ;
   sans reprise, NOTES.md. Après un résumé de compaction, devant un résultat
   d'outil effacé, ou si tu ne retrouves plus le texte exact : relis NOTES.md
   puis la reprise de la note en cours avant tout edit ; si le résumé ne la
   nomme pas et que plusieurs reprises sont en cours, demande à l'utilisateur
   laquelle, sans choisir ; ne réécris jamais une section de mémoire.
2. Rédige le livrable en **Markdown**, uniquement dans `output/`. Jamais dans
   `extracts/` : ce dossier n'appartient qu'à `doc_extract`. C'est ce Markdown
   que l'utilisateur relit et corrige : c'est la source de vérité, le binaire
   n'est qu'un rendu. Ne crée aucun répertoire.
3. Chaque nombre imprimé est suivi, sur la même ligne, de sa citation
   `[extracts/….md#page:N]` (dans `output/*.md` : `../extracts/….md#page:N`).
   Copie le jeton entre crochets tel que `carte_fts` l'affiche ; un espace dans
   le chemin reste dans le crochet, jamais de chemin nu ni de `%20`. Le nombre
   devant la citation est celui de la page. Une conversion SI se place après :
   `50 mV [../extracts/….md#page:2] soit 0,05 V`.
   Une valeur calculée dans analysis/ se cite `[../analysis/<script>.py#calcul]` depuis output/, et `[analysis/<script>.py#calcul]` depuis NOTES.md. Le nombre n'a pas à figurer dans l'extrait. Le contrôle rend un avertissement CALCUL. Citer ce nombre vers l'extrait qui ne le contient pas reste ABSENT.
4. Le contrôle des citations n'est pas lancé de toi-même ; il se fait sur demande explicite (`/qa`). Montre le Markdown et attends la validation de l'utilisateur.
5. Génère, **après** cette validation :
   - `doc_write_docx(out_path="output/x.docx")`,
   - `doc_write_xlsx(data_path, out_path)` pour un classeur, depuis un `.json`
     ou un `.csv` déjà dans `output/`,
   - `doc_write_pdf(out_path="output/x.pdf")`.
   Le choix entre `markdown_path` et `markdown=` est dans le schéma de ces tools.
6. Écris toujours dans `output/`. Jamais dans `sources/`, jamais à la racine.
7. Annonce le chemin produit et sa taille. Ne réécris pas le fichier à la main.

## Markdown reconnu

Titres `#` à `######`, paragraphes, listes à puces et numérotées, tableaux à
barres verticales, blocs de code encadrés, citations `>`, règles horizontales,
images `![alt](chemin)`, et en ligne `**gras**`, `*italique*`, `` `code` ``,
`[lien](url)`. Symboles inline en Unicode (`→`, `Ω`, `µ`, `°`, `±`), pas
`$\rightarrow$`. Une formule display (fraction, somme bornée) s'écrit en
`$$…$$` et reste dans le `.md` : `doc_write_*` la rasterise, tu n'écris
aucun PNG. Interdit : `\begin{align}`, `\begin{matrix}`, matplotlib ou un
script de rendu dans l'affaire. Un diagramme s'écrit en fence ``mermaid``
dans le `.md` : `doc_write_*` le rasterise, tu n'écris aucun PNG mermaid.
Les autres fences `` ``` `` gardent le TeX brut. `doc_write_*` aplatit
quand même les `$…$` simples à l'export.

Dans `output/*.md`, un lien image se écrit `../sources/images/nom.png` ou
`../extracts/fichier.pdf.p4.png` — jamais `sources/…` (le prévisualiseur
chercherait `output/sources/`). `doc_write_*` retrouve quand même le fichier
depuis la racine de l'affaire, même si le lien racine a été laissé.

Le gabarit de styles maison est appliqué automatiquement s'il existe. Ne passe
`--reference` ou `reference=` que si l'utilisateur demande un autre gabarit.

Si le Markdown commence déjà par un titre de niveau 1, ne passe pas `title=` :
tu obtiendrais deux titres empilés.

## Format JSON pour un classeur

```json
{
  "sheets": [
    {
      "name": "responsivite",
      "header": ["Lambda (nm)", "R (A/W)"],
      "rows": [[405, 0.185], [532, 0.268]],
      "number_formats": {"B": "0.000"},
      "freeze": "A2"
    }
  ]
}
```

Les nombres écrits en texte, `"0,185"` par exemple, redeviennent des nombres
réels côté classeur. Tu n'as donc pas à les convertir toi-même.

## Traçabilité des valeurs

Toute valeur issue d'une page `method:vlm`, `method:ocr` ou listée en
`vlm_disputed:` est soit écartée du livrable, soit présentée explicitement
comme « à confirmer », avec la source et la page. Une valeur non vérifiée qui
entre sans marque dans un PV client est un défaut grave : elle devient
indistinguable d'une mesure.

Le tableau Sources du Word et du PDF indique, pour chaque page citée, la méthode
d'extraction et un statut `fiable` ou `à confirmer` ; une citation de page à
confirmer s'affiche `[n p.N*]`. Ce marquage est calculé depuis les ancres : il
ne remplace pas la mention « à confirmer » dans le texte.

Pour un tableau Sources dans le Markdown lui-même, appelle `doc_sources_table`
avec `file=output/<note>.md`, après validation du texte. N'écris jamais ce bloc
toi-même et ne le retouche pas : il est régénéré entre ses deux marqueurs
`<!-- agent-lab:sources … -->`. Annexe de traçabilité dans le livrable :
`trace=true` sur `doc_write_docx` ou `doc_write_pdf`, seulement si
l'utilisateur la demande.

Les ancres de provenance sont conservées par défaut dans le rendu, en petit.
Ne passe `strip_anchors=True` que pour un document destiné à l'extérieur, et
dis-le à l'utilisateur.

## References externes

Sources web ou ordres de grandeur modèle, **à confirmer** au contrôle (`/qa`).

1. Dans le corps : `[Wn]` ou `[MODÈLE]` / `[MODELE]` sur la **même ligne** que
   le nombre ou l'affirmation (`10 kg [W1]`, `0,3 W/K [MODÈLE]`).
2. Une section de niveau 2, titre exact `## References externes`, après le corps
   du livrable (souvent en fin de note). Une ligne par repère :

   `W1. Titre — Auteur — https://exemple.org/article — consulté le AAAA-MM-JJ`

   URL `http(s)://` obligatoire, date ISO après « consulté le ». Pas de citation
   `extracts/` sur la ligne `Wn.`. Les `[MODÈLE]` n'ont pas de ligne `Wn.`.
3. skill `biblio` et commande `/biblio` pour la recherche ; ne lance pas le
   contrôle des citations toi-même pour préparer cette section.

## Règles dures

1. Aucun code de génération Office dans l'affaire.
2. Aucune écriture hors de `output/` pour un livrable. `extracts/` est interdit.
3. Aucun chiffre dans un livrable qui ne soit traçable à un extrait et à une page.
4. Aucun appel à LibreOffice, pandoc ou un service en ligne : `doc_write_pdf`
   fait le PDF en local.
5. Aucune délégation à `general` / `code` : `doc_write_docx` est dans le schéma
   de tools, c'est lui qu'il faut appeler.

## Contrat d'échec

Tool d'écriture indisponible :

`OUTIL MANQUANT: écriture <format> — <erreur> — MCP lab hors service`

Tu remets alors le Markdown à l'utilisateur et tu t'arrêtes. Tu ne lances pas
de python. Un Markdown livré est un résultat ; un `.docx` bricolé à la main
est une dette.
