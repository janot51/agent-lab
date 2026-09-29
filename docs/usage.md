# Conduire une affaire

Pour qui : la toolbox est déjà installée, tu as un paquet de documents et une
question technique. Tu es l’ingénieur. L’assistant lit, croise, rédige. Tu
relis, tu doutes, tu tranches.

Tu n’ouvres **jamais** le dépôt `agent-lab` pour travailler. Tu ouvres **le
dossier de l’affaire**.

Vérification de 10 secondes : le serveur MCP `agent-lab-doc` expose 20 tools.
Sinon → [install.md](install.md) puis [depannage.md](depannage.md).

---

## 1. Méthode

### Ce que tu as dans les mains

Un dossier client, jetable. Dedans :

| Dossier / fichier | Rôle |
|---|---|
| `sources/` | Originaux. Jamais modifiés. |
| `sources/images/` | Captures et schémas rangés (`/stage-image`) + sidecar `.meta.json` (original ou extrait). |
| `extracts/` | Miroir Markdown des originaux (`.md` + `.meta.json`). **Seule base de citation** pour un chiffre. PNG de pages rendues à la demande (`.pdf.pN.png`), hors extraits. |
| `extracts/wiki/` | Pages Confluence ancrées. Mémoire de la maison, pas une mesure. |
| `output/` | Brouillons Markdown de livrable, puis Word / Excel / PDF. |
| `analysis/` | Calcul numérique seulement. |
| `NOTES.md` | Question, décisions datées, contradictions, valeurs à confirmer. |
| `AGENTS.md` | Contrat du dossier. Posé au démarrage. Ne pas le vider. |

Un PDF à la racine n’existe pas pour l’inventaire. Range-le dans `sources/`.

### Où tu vis

- **Explorateur** : le dossier, les originaux, les extraits.
- **Sumatra, Excel, Word** : relire un chiffre dans l’original.
- **Une discussion** ouverte **dans ce dossier** et laissée ouverte (terminal
  Kilo, ou VS Code tant que le terminal n’est pas branché).
- **`NOTES.md`** : ce qui doit survivre à la compaction du chat.

VS Code n’est pas un bureau de lecture. C’est aujourd’hui la fenêtre où la
discussion sait refuser d’ouvrir un PDF. Le jour où le terminal, lancé dans le
dossier, fait la même chose, tu le fermes.

### Les quatre arrêts

1. Après l’**inventaire**. Tu écris la question. Rien n’est extrait tant que tu
   n’as pas dit oui.
2. Après le **dépouillement**. Trois à huit lignes par document. Tu ne conclus
   pas encore.
3. Après le **Markdown** du livrable. Tu le relis. Le Word, l’Excel ou le PDF
   vient ensuite.
4. Avant de **clore**. Le dossier ne contient aucun script qui ouvre un PDF, un
   Word ou un classeur.

Si tu ne t’arrêtes pas, l’assistant enchaîne extraction, réponse et
improvisation.

### Confiance dans un chiffre

Tu relis l’original quand ça compte. L’extrait te dit seulement **comment** le
chiffre a été lu. Détail des moteurs : [extraction.md](extraction.md).

| Marque dans l’extrait | Dans un PV, un mail client, une spec |
|---|---|
| `native` ou `layout` | Oui, après un coup d’œil si le texte est lisible. |
| `vlm` | Non, sauf « à confirmer » + source et page. |
| `vlm_disputed` | Non. Tu listes les deux lectures. Tu ne moyennes pas. |
| `none` / `NEEDS_OCR` | La page n’est pas lue. Tu le dis. Tu n’inventes pas. |

Un chiffre wiki est du contexte, sauf spec interne **adoptée dans `NOTES.md`**.

### La note

Si ce n’est pas dans `NOTES.md`, ce n’est pas décidé. Le chat oublie.

Tiens au moins :

- **Question** — une ou deux phrases. Si elle est vide, l’affaire n’a pas de but.
- **Décisions** — une ligne, datée.
- **Contradictions** — grandeur, deux sources, retenu, motif.
- **À confirmer** — tout `vlm` / `vlm_disputed` avant qu’il n’entre dans un livrable.
- **Points ouverts** — mesure à refaire, document manquant, personne à relancer.

### Captures et pages

Une capture est un **fichier**. Outil Capture Windows → enregistrer dans
`sources/images/` → citer depuis `NOTES.md`. Coller dans le chat n’est qu’un
dépannage.

Une page illisible en texte : tu nommes le PDF et le **numéro de page**.
« Figure 2 » n’est pas la page 2. On ne rasterise jamais tout le PDF.

### Calcul

Un fit, une conversion d’unités : script dans `analysis/`, à partir des extraits
(CSV / JSON), jamais `pandas.read_excel` ni pymupdf. Lire un classeur = extraire
d’abord.

### Ce que tu ne demandes jamais

- « Écris un script pour ouvrir ce PDF. »
- Extraire toute l’affaire en vision « pour être sûr ».
- Convertir toutes les pages en images.
- Un Word avant d’avoir lu le Markdown.
- Traiter une page wiki comme une datasheet.

---

## 2. Outils

Tu n’as pas à connaître les noms techniques. Ci-dessous, le geste, puis la
phrase à coller si les commandes `/` n’apparaissent pas.

Ouvre **le dossier de l’affaire**, pas `agent-lab`. Une seule discussion, un
seul fil. Tu restes celui qui tranche : tu ne changes pas de rôle.

Noms des tools et variables : [reference.md](reference.md). Si ça casse :
[depannage.md](depannage.md).

### Première fois dans ce dossier

Dis :

> Normalise cette affaire. Inventaire chiffré. Pose la question. N’extrais rien.

Tu dois voir `sources/`, `extracts/`, `output/`, `analysis/`, `NOTES.md`,
`AGENTS.md`, et un **tableau** : types, nombres, pages, fichiers sans texte.

**Arrêt.** Écris la question dans `NOTES.md`. Puis : « oui, extrais. »

Équivalent : `/intake`

### Extraire

> Extraire `sources/` vers `extracts/`. Trois à huit lignes par document. Ne conclus pas.

Tu dois voir un `.md` miroir pour chaque source, par exemple :

```
sources/fournisseur/spec.pdf
  → extracts/fournisseur/spec.pdf.md
```

Un `.md` déjà là, avec son `.meta.json`, se lit : on ne relance pas l’extraction.
Si l’inventaire marque l’extrait **PÉRIMÉ** (octets de la source modifiés), ne
lis pas cet extrait : `doc_extract(file=…, force=true)` sur ce seul fichier.

**Arrêt.** Tu parcours les extraits. Tu relis l’original dans Sumatra / Excel
pour les chiffres qui entreront dans un PV.

Équivalent : `/ingest`

### Poser la question

Dans le **même** fil, en français. Exige fichier + page + unité SI, et une
section **Limites**.

Toute valeur `vlm` ou `vlm_disputed` : « à confirmer ». Recopie les
contradictions dans `NOTES.md`.

### Ranger une capture

Chemin normal : fichier déjà dans `sources/images/`, puis dans le fil :

> Cite `sources/images/schema_banc.png` dans NOTES.md.

Dépannage, image collée dans **ce** chat :

> Range l’image du chat dans `sources/images/schema_banc.png`

Précise si c’est une **originale** ou un **extrait** d’un PDF déjà dans
`sources/`. Sans ça, le premier collage ne prend pas `kind=original` : l’agent
demande, puis complète au tour suivant. Si le tool dit qu’il n’y a pas d’image :
recoller dans **ce** chat.

Équivalent : `/stage-image schema_banc.png`

### Voir une page ou une figure

> Rends la page 4 de `sources/spec.pdf`
> Analyse la figure 2 de `sources/spec.pdf`

Tu dois voir un PNG à côté de l’extrait (`extracts/spec.pdf.pN.png`), pas une
réécriture de l’extrait. « Figure 2 » n’est pas la page 2 : le tool localise la
légende. Plafond : quelques pages nommées, jamais `all`. Le PNG n’est pas encore
une description.

Équivalent : `/render-pages sources/spec.pdf 4`

### Décrire une image

Colle l’image dans le chat, ou ouvre `/vision` avec le fichier `@`.

Tu dois voir un bloc structuré : sujet, éléments, liaisons, texte lu, tableaux /
axes, zone, doutes (ligne sans objet : « aucune »). Image du chat : `doc_stage_image`
d’abord. Repli : `/vision` dans **ce** chat avec l’image `@`.

Équivalent : `/vision`

### Wiki (Confluence)

> Cherche dans le wiki : qualification photodiode

Tu dois voir **toute** la liste, titres en liens, noms des pièces jointes. Tu
ne filtres pas. Tu ouvres la PJ toi-même. Tu n’ancres une page dans
`extracts/wiki/` qu’après l’avoir désignée.

Équivalent : `/wiki qualification photodiode`

### Mail (PST locaux)

> Analyse le mail de Pierre d'aujourd'hui sur la carte EP

Tu dois voir le corps du mail dans le chat, et la réponse à partir de ce
corps. La recherche pose seulement un aperçu `.txt` dans `extracts/mail/_preview/` pour que le lien s'ouvre. L'ancrage, le `.md` et la ligne de `_index.json` attendent un oui.
S'il y a plusieurs messages ce jour-là, tu vois la liste dans le chat, chaque
sujet en lien. Le href est un chemin relatif `extracts/mail/_preview/….txt`, sans scheme et sans lecteur. Le clic ouvre cet aperçu dans l'éditeur. Tu lis, puis
tu désignes. Le corps n'est ouvert pour le travail qu'après ton choix. Un chiffre de
mail reste « à confirmer ». Les pièces jointes sont nommées. Leurs fichiers
n'entrent dans `sources/` que si tu le demandes, une fois le message ancré.

La première fois, si l'index n'existe pas, la commande te le dit. Tu la lances
toi-même, une fois :

```powershell
python "$env:AGENT_LAB_HOME/scripts/mail.py" index
```

`MAIL_PST` accepte au plus 16 fichiers. Noms reconnus : `Archive_YYYY.pst` et `Courrier-recent.pst`. `Courrier-recent.pst` reçoit le courrier des derniers mois, une ou deux fois par jour. Chaque archive annuelle ne bouge qu'au rangement de son année. Outlook fermé, la même commande relit seulement les fichiers dont la taille ou la date a changé. Elle se colle telle quelle dans le Planificateur de tâches. Une recherche par défaut (`scope=recent`) porte sur `Courrier-recent.pst`, l'archive de l'année en cours et celle de l'année précédente. Une année nommée passe `year`. `scope=all` interroge toute la liste. La réponse nomme les fichiers interrogés. Un fichier dont la date ou la taille a changé est nommé en avertissement. La recherche, la lecture et l'ancrage continuent sur SQLite. L'export d'une pièce jointe, lui, relit le PST et refuse ce fichier tant que l'index n'a pas été relancé. Un PST hors portée n'est pas un fichier en retard.

Équivalent : `/mail le mail de Pierre d'aujourd'hui sur la carte EP`

### Relire un brouillon

> Relis `output/note.md` avec le contrôle des citations.

Tu dois voir le rapport `doc_check_citations`, puis `LIVRABLE RECEVABLE` ou
`LIVRABLE À REPRENDRE`. `FICHIER`, `PAGE`, `ABSENT`, `SANS_CITATION` ne
s’adoucissent pas. `qa` n’écrit pas. Tu signes.

Équivalent : `/qa output/note.md`

### Livrer

1. « Rédige le PV en Markdown dans `output/`. »
2. **Tu relis** (`/qa` si ce n’est pas déjà fait).
3. « C’est bon, sors le Word / l’Excel / le PDF. »

Le Markdown reste la source. Le binaire se régénère. `doc_check_citations` en
**À REPRENDRE** arrête le binaire. Dans `output/*.md` et `analysis/*.md`, les
images s’écrivent `../sources/…` ou `../extracts/…`.

Équivalent : `/deliver`

### Clôturer

> Contrôle d’hygiène. Verdict tel quel.

Tu dois voir `AFFAIRE PROPRE`. Une violation `PARSER` ou `TOOLBOX_LOCALE` : tu
**supprimes** le fichier fautif, tu ne l’archives pas.

Équivalent : `/lint`

Hors discussion, à la racine de l’affaire :

```powershell
& $env:AGENT_LAB_HOME\.venv\Scripts\python.exe $env:AGENT_LAB_HOME\scripts\case_lint.py
```

Code 0 = propre.

### Si les `/` n’apparaissent pas

Colle [premiere-session.md](premiere-session.md) tel quel, dossier d’affaire
ouvert.

### Si ça coince

| Symptôme | Ce que tu fais |
|---|---|
| L’assistant écrit `parse_pdf.py` ou demande `pip install` | Arrête. Ouvre le **dossier affaire**, pas `agent-lab`. Relance. |
| « Je n’ai pas d’outil pour lire le PDF » | Même chose. La lecture passe par l’extraction, pas par un script. |
| Capture « sauvée » mais pas de fichier | Le collage n’était pas un fichier. Enregistre depuis l’outil Capture dans `sources/images/`. |
| Chiffre bizarre dans un PV | Cherche `method:vlm` dans l’extrait. Si c’est le cas : « à confirmer », ou tu relis l’original. |
| Discussion qui mélange tout | Recopie la décision dans `NOTES.md`. Reprends depuis la note, pas depuis le haut du chat. |

### C’est une affaire réussie quand

- Tu as passé le fond sans te souvenir d’un nom d’outil.
- `NOTES.md` porte encore la question et les décisions le lendemain.
- Aucun script d’ouverture de PDF / Word / Excel dans le dossier.
- Aucun chiffre `vlm` imprimé comme une mesure.
- Le Word que tu envoies est celui dont tu as relu le Markdown.
