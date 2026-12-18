# Conduire une affaire

Pour qui : la toolbox est déjà installée, tu as un paquet de documents et une
question technique. Tu es l’ingénieur. L’assistant lit, croise, rédige. Tu
relis, tu doutes, tu tranches.

Tu n’ouvres **jamais** le dépôt `agent-lab` pour travailler. Tu ouvres **le
dossier de l’affaire**. Si la question dépasse ce dossier, le projet au-dessus
a une carte : tu choisis ce qu’on va lire. L’assistant ne fouille pas tout seul.

Vérification de 10 secondes : le serveur MCP `lab` expose 30 tools.
Sinon → [install.md](install.md) puis [depannage.md](depannage.md).

---

## Première affaire (Windows)

1. Crée ou ouvre un dossier avec `sources/`, `extracts/`, `output/`, `analysis/`
   (ou laisse Kilo appeler `case_init`).
2. Une fois : `.\install.ps1 -ApplyConfig` puis `.\install.ps1 -InstallSendTo`.
3. Dans l’Explorateur : clic droit sur un PDF → **Envoyer vers** →
   **agent-lab (ajouter)**. S’il est déjà dans une affaire, il est copié dans
   `sources/`, extrait, puis la section Inventaire de `NOTES.md` est réécrite
   à partir d’un inventaire réel de `sources/` (le même comptage que
   `doc_inventory`). Sinon, la console liste les affaires du projet
   (dossier `.agent-lab` au-dessus), les plus récentes en premier : un numéro,
   un mot pour filtrer, ou Entrée pour le dernier choix. L’original ne bouge
   pas. La même console affiche chaque étape, puis le résumé. Entrée la ferme.
   Le détail est dans `%LOCALAPPDATA%\agent-lab\logs\agentlab.log`.
4. **agent-lab (ouvrir le chat)** lance `kilo -c` dans ce dossier, via le
   Console Host pour que `Ctrl+Shift+V` et `Shift+Insert` collent (Windows
   Terminal les avale). N'utilise pas `kilo run` ni le mode automatique du CLI.
5. Pendant la relecture, dans l’**aperçu Markdown de VS Code** d’un fichier
   `output/*.md`, clique une citation `[../extracts/….pdf.md#page:N]` : le
   PDF source s’ouvre à la page (SumatraPDF en priorité, sinon Acrobat). Une citation
   `.docx.md`, `.xlsx.md` ou `.pptx.md` ouvre le fichier source, sans aller à la page
   (aperçu et Word généré ; un PDF livrable ne lie que les PDF). Les citations
   reconnues s’affichent aussi en **`[n p.N]`** (même numéro pour `sources/…` et
   `extracts/…` dans l’aperçu) ; au survol, l’infobulle native reprend l’extrait
   calculé par `cite_render.py` (chiffres entre `‹ ›`), et un tableau **Sources**
   termine l’aperçu. Réglages : `agentlab.citeStyle` (`numero` ou `chemin`, défaut
   `numero`) et `agentlab.citeTooltipMax` (défaut 300, minimum 80). Un premier rendu
   peut encore afficher « Ouvrir la page N » le temps que le cache Python se remplisse.
   Les notes sous `output/reprise/` gardent le chemin complet dans l’aperçu, sans
   numéro ni tableau. Le texte du brouillon ne change pas ; `doc_check_citations` lit
   les mêmes crochets. Dans le **Word** ou le **PDF** livré, la citation s’affiche
   `[n p.N]` (même numéro pour `sources/…` et `extracts/…`), le clic ouvre la même
   page, le survol Word montre un extrait de la page, et un tableau **Sources** en fin
   de document reprend le chemin complet (texte brut, non cliquable). Les notes sous
   `output/reprise/` gardent le chemin complet sans numéro ni tableau. Pour retrouver
   l’ancien affichage : `write_office.py` avec `--cite-style chemin`, ou
   `agentlab.citeStyle` = `chemin` dans l’aperçu. Depuis le chat : tool
   `doc_open_source` ou script de repli. Cursor ne charge pas cette extension :
   utilise VS Code / Kilo Code.
6. *(Facultatif, accord DSI — voir [install.md](install.md))* Raccourcis
   AutoHotkey v2 si `.\install.ps1 -InstallAhk` a été lancé et le script
   `tools/agent-lab.ahk` est démarré :

   | Raccourci | Action |
   |---|---|
   | Win+Alt+A | Ajouter la sélection de l'Explorateur à une affaire (console, Entrée pour fermer — comme « Envoyer vers ») |
   | Win+Alt+O | Ouvrir la citation sélectionnée ou copiée (SumatraPDF en priorité, sinon Acrobat) à la page |
   | Win+Alt+C | Ouvrir `kilo -c` dans l'affaire courante |

   Les combinaisons **Win+Alt+lettre** évitent les collisions avec Acrobat et
   VS Code ; sur un clavier AZERTY, `Ctrl+Alt` = `AltGr`. Teste Win+Alt+A/O/C
   sur ton poste (Teams, pilotes, etc.) : en cas de conflit, modifie
   `HotkeyAdd`, `HotkeyCite`, `HotkeyChat` en tête de `tools/agent-lab.ahk`.

   **Affaire courante** : dossier d'une fenêtre Explorateur ouverte sur une
   affaire (prioritaire), sinon dernière affaire utilisée d'après le journal
   `%LOCALAPPDATA%\agent-lab\logs\agentlab.log`. Win+Alt+O ouvre **le PDF
   source** d'une citation à la page demandée (SumatraPDF si installé, sinon
   Acrobat), jamais un autre fichier. Il complète le clic dans
   l'aperçu VS Code (Word, chat Kilo, mail, etc.). Après un ajout, la section
   Inventaire de `NOTES.md` est réécrite : l'extension VS Code la signalera
   comme changement depuis la dernière validation.

Recherche d’identifiant dans les extraits déjà là : `/cherche REQ-…` ou
`carte_fts` (FTS5, pas d’embeddings).

---

## 1. Méthode

### Ce que tu as dans les mains

Un dossier de travail, jetable. Dedans :

| Dossier / fichier | Rôle |
|---|---|
| `sources/` | Originaux de **cette** affaire. Jamais modifiés. |
| `sources/images/` | Captures et schémas rangés (`/stage-image`) + sidecar `.meta.json` (original ou extrait). |
| `extracts/` | Miroir Markdown des originaux (`.md` + `.meta.json`). **Base de citation des mesures.** Une valeur calculée se cite `analysis/<script>.py#calcul`. PNG de pages rendues à la demande (`.pdf.pN.png`), hors extraits. |
| `extracts/projet/` | Pages lues dans le reste du projet, le jour où tu as dit oui. Le fichier d’origine reste à sa place. |
| `extracts/wiki/` | Pages Confluence ancrées. Mémoire de la maison, pas une mesure. |
| `output/` | Brouillons Markdown de livrable, puis Word / Excel / PDF. |
| `analysis/` | Calcul numérique seulement. Dans un livrable, la valeur imprimée se cite `../analysis/<script>.py#calcul`. |
| `NOTES.md` | Question, décisions datées, contradictions, valeurs à confirmer. |
| `AGENTS.md` | Contrat du dossier. Posé au démarrage. Ne pas le vider. |
| `.agentlab/` | Historique des Markdown (surlignage, valider, refuser, restaurer). Pas un dépôt `.git`. |

Un PDF à la racine n’existe pas pour l’inventaire. Range-le dans `sources/`.
Pour consulter l’historique à la main : `git --git-dir=.agentlab log`.

### Le projet, au-dessus

Une affaire répond à une question. Un projet en contient plusieurs, plus les
documents qui servent à toutes.

Quatre natures de dossier. Ce n’est pas un goût de rangement : l’assistant
propose, écrit et fait confiance selon cette nature.

| Rôle | Tu y mets | Exemple | L’assistant |
|---|---|---|---|
| Référence | L’exigence, l’interface, le dossier de définition. Une seule fois. | Une spec, un ICD, un schéma officiel | La propose en premier. Ne l’écrit jamais. |
| Sujet | Un thème que tu rouvres. Comment c’est fait, et ce qu’on tient pour vrai. | Le lien I2C entre DRE et WFEE | Peut y ajouter une phrase, en bas du `NOTES.md`, après un second oui. |
| Activité | Un événement qui a une fin. | Une campagne d’essais, une anomalie, une revue | En garde le récit daté. N’en fait pas un second cours. |
| Pilotage | Contrat, planning, avancement | Un jalon, une livraison contractuelle | N’en parle que si ta question est contractuelle. |

Une feuille de sujet ou d’activité, le jour où tu y ouvres une discussion, est
une affaire : `sources/`, `extracts/`, `output/`, `NOTES.md`. Le dossier parent
ne les contient pas. La référence n’est jamais une affaire.

Deux dossiers pour le même thème, c’est normal. Le sujet I2C dit comment le
bus fonctionne. La campagne dit ce qu’on a mesuré tel jour. Ils se marchent
dessus seulement si la même phrase est écrite dans les deux. Après la
campagne, tu rapportes au sujet les phrases qui changent la compréhension du
bus. Le reste reste dans la campagne.

Ce n’est pas une base qui répond à ta place. La carte est un catalogue : noms
de dossiers, noms de fichiers, et, pour un extrait Markdown déjà produit, ses
titres et ses mots. La ligne affichée reste le titre. Tu coches. Au-delà,
l’assistant n’a pas lu.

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

La carte a les mêmes arrêts : une liste, puis ton choix, puis ton oui pour
ancrer. Sans ça, il ouvre trop de pages et invente le reste.

### Confiance dans un chiffre

Tu relis l’original quand ça compte. L’extrait te dit seulement **comment** le
chiffre a été lu. Détail des moteurs : [extraction.md](extraction.md).

| Marque | Dans un PV, un mail client, une spec |
|---|---|
| `native` ou `layout` | Oui, après un coup d’œil si le texte est lisible. Vaut aussi pour une page de référence ancrée dans `extracts/projet/`. |
| `vlm` | Non, sauf « à confirmer » + source et page. |
| `vlm_disputed` | Non. Tu listes les deux lectures. Tu ne moyennes pas. |
| `none` / `NEEDS_OCR` | La page n’est pas lue. Tu le dis. Tu n’inventes pas. |
| Wiki | Contexte, sauf spec interne **adoptée dans `NOTES.md`**. |
| `conclusion` | Le `NOTES.md` ou le `output/` d’une autre affaire. À confirmer, même si le nombre est sur la page. |
| `PERIME` | L’original a changé depuis la lecture. Tu ne cites pas cet extrait. |

### La note

Avant de reprendre une longue session, lance `/qa NOTES.md`.

Si ce n’est pas dans `NOTES.md`, ce n’est pas décidé. Le chat oublie.

Tiens au moins :

- **Question** — une ou deux phrases. Si elle est vide, l’affaire n’a pas de but.
- **Décisions** — une ligne, datée.
- **Contradictions** — grandeur, deux sources, retenu, motif.
- **À confirmer** — tout `vlm` / `vlm_disputed`, tout chiffre wiki, mail ou
  `conclusion`, avant qu’il n’entre dans un livrable.
- **Points ouverts** — mesure à refaire, document manquant, personne à relancer.

Dans un sujet, la note porte l’énoncé durable. Dans une activité, elle porte
le récit daté : plan, configuration du jour, ce qui a été mesuré.

### Compaction

Détail garde brouillon et compaction : [lab-draft-guard.md](lab-draft-guard.md).

Quand la fenêtre de contexte est pleine, Kilo résume la séance et efface les
vieux résultats d'outils. Le plugin Kilo `lab-versions` (hook
`experimental.session.compacting`) injecte les consignes CompAct (points ouverts,
résultats acquis, « Preuves consultées »). S'il y a des reprises en cours, il
ajoute aussi leur liste et le rappel de relire `NOTES.md` puis
`output/reprise/<nom>.md` avant tout edit dans le livrable.
Avant une longue lecture, tu peux lancer `/compact` pour anticiper. Fenêtres des
modèles personnalisés et réglages : [install.md](install.md).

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
- « Fais un RAG sur tout le projet » ou « lis tous les dossiers ».
- Copier une spec dans chaque affaire. On ancre les pages lues, le fichier
  reste à sa place.
- Laisser l’assistant réécrire la référence ou le `NOTES.md` d’une autre
  activité.

---

## 2. Ranger le projet

Une fois par projet, pas à chaque affaire. Les noms de dossiers sont les
tiens. Le fichier `projet.json`, à la racine, dit à l’assistant lequel est
quoi. Tu le poses à la main : aucun outil ne le génère. Le dossier
`.agent-lab` est une autre borne, aussi à la main : registre des affaires
(mémoire, Envoyer vers). Ce n’est pas le marqueur carte. Les deux se posent
une fois, à la création du projet. La carte peut ensuite écrire un cache
sous `.agent-lab/` ; ça ne crée pas le projet.

```text
projet/
  projet.json
  00. Inbox/                 sas, hors carte
  reference/                 originaux, une seule fois, jamais une affaire
    Spécifications/
    ICD/
    Dossiers de définition/
    Schémas/
  sujets/                    un thème = un dossier
    I2C/
    EP/
    FPGA/
  activites/                 un événement = un dossier, nom commençant par la date
    2026-02 Campagne banc 50mK/
    2025 Anomalie RHF200/
  pilotage/
    Contrat/
    Planning/
    Avancement/
```

`projet.json` :

```json
{
  "roles": {
    "reference": ["reference"],
    "sujets": ["sujets"],
    "activites": ["activites"],
    "pilotage": ["pilotage"]
  }
}
```

Chaque valeur est une liste de dossiers, relatifs à cette racine. Tu peux
en déclarer plusieurs, ou n’en déclarer qu’un. Un chemin qui sort de la
racine est refusé.

Si tes dossiers existent déjà sous d’autres noms, tu ne les renommes pas pour
le logiciel. Tu les déclares. Sur Athena X-IFU, par exemple :

```json
{
  "roles": {
    "reference": ["20. Documentation"],
    "sujets": ["10. Dossiers techniques"],
    "activites": ["30. Déroulement d'activités"],
    "pilotage": ["40. Contrat et avancements"]
  }
}
```

Le code ne connaît pas ces noms. Un autre projet en écrit d’autres.

### Tableau de bord

`/tableau` appelle `case_digest(kind="tableau")` : le script écrit `TABLEAU.md` à
la racine du projet et l’agent recopie le tableau dans le chat. Aucun fichier
sous `sources/` n’est modifié. Un `projet.json` minimal (par exemple
`{"roles":{"affaire":"."}}`) suffit pour obtenir un tableau (code 0) : seuls
`roles` et `ignore` sont lus par `tableau.py`. `carte.py` exige en revanche les
clés habituelles de marqueur et refuse ce fichier minimal — comportement voulu.

### Suivi transverse

Actions, décisions, notes en vrac et état des sujets du projet entier vivent
dans un dossier `0.Suivi` à la racine, hors carte et hors affaire. Hermès y
trie les notes ; Eliza n’y touche pas. Voir [suivi.md](suivi.md).

Raccourcis VS Code (Eliza, Hermès, suivi, retour au projet) et leur installation :
[vscode-cockpit.md](vscode-cockpit.md).

Cinq règles, les mêmes que le métier (spec et ICD d’un côté, définition et
justification de l’autre, rapport d’essai à part, contrat à part) :

1. Le layout d’affaire se pose sur une feuille, le jour où tu y travailles.
   Le dossier des sujets lui-même n’a pas de `sources/` ni d’`extracts/`.
2. La référence n’a pas de discussion, pas d’`extracts/`. C’est l’étagère.
3. Un thème se rouvre. Un événement se termine. Le nom d’activité commence
   par la date, pour trier dans l’Explorateur.
4. Un document a une seule maison. Une revue cite la spec. Elle n’en devient
   pas la copie de référence. L’affaire n’ancre que les pages lues ce jour-là.
5. Ce que tu as écrit toi-même (conclusions, reverse, `NOTES.md`) ne siège
   pas à côté de la spec. Ça reste dans le sujet ou l’activité.

L’assistant ignore, sans que tu le dises : `_bak`, `old`, `temp`, `export`,
`.obsidian`, `__MACOSX`, `.git`, `node_modules`, `.kilo`, `cursor`. Une clé
`"ignore"` dans `projet.json` en ajoute d’autres.

`00. Inbox` ne figure pas dans les rôles : tant qu’un fichier y est, il n’est
pas proposé.

---

## 3. Dans le fil

Tu n’as pas à connaître les noms techniques. Ci-dessous, le geste, puis la
phrase à coller si les commandes `/` n’apparaissent pas.

Ouvre **le dossier de l’affaire**, pas `agent-lab`. Une seule discussion, un
seul fil. Tu restes celui qui tranche : tu ne changes pas de rôle.

Noms des tools et variables : [reference.md](reference.md). Si ça casse :
[depannage.md](depannage.md).

### Première fois dans ce dossier

Un bonjour ne lance rien. Elle demande d'abord si tu veux normaliser.

Dis :

> Normalise cette affaire. Inventaire chiffré. Pose la question. N’extrais rien.

S'il reste des fichiers à la racine, elle les nomme et s'arrête. Tu ranges
dans `sources/` ceux que tu veux inventorier, les images dans
`sources/images/`, tu laisses les autres, puis tu écris : `rangé`.

Tu dois voir `sources/`, `extracts/`, `output/`, `analysis/`, `NOTES.md`,
`AGENTS.md`, et un **tableau** : types, nombres, pages, fichiers sans texte.
Ce que tu as laissé à la racine est nommé, et n'entre pas dans le tableau.

**Arrêt.** Écris la question dans `NOTES.md`. Puis : « oui, extrais. »

Équivalent : `/intake`

### Extraire

> Extraire `sources/` vers `extracts/`. Trois à huit lignes par document. Ne conclus pas.

À la fin de `/ingest`, une liste de pistes apparaît dans le chat. Elle est heuristique ;
rien n'est lu ni écrit dans l'affaire sans ton accord (l'index FTS est mis à jour dans
`<projet>/.agent-lab/` ou `%LOCALAPPDATA%\agent-lab\fts\` sans `projet.json` au-dessus ;
seul `tableau.py` écrit `TABLEAU.md` à la racine du projet). La liste n'apparaît pas si
tu fais extraire sans `/ingest`.

**Limite FTS :** ne termine jamais un identifiant par un point (ex. `REQ-77.`). Le
tokenizer conserve le point dans le jeton (`req-77.`) et une recherche `"req-77"` ne le
retrouve pas.

Tu dois voir un `.md` miroir pour chaque source, par exemple :

```text
sources/fournisseur/spec.pdf
  → extracts/fournisseur/spec.pdf.md
```

Un `.md` déjà là, avec son `.meta.json`, se lit : on ne relance pas l’extraction.
Si l’inventaire marque l’extrait **PÉRIMÉ** (octets de la source modifiés), ne
lis pas cet extrait : `doc_extract(file=…, force=true)` sur ce seul fichier.

**Arrêt.** Tu parcours les extraits. Tu relis l’original dans Sumatra / Excel
pour les chiffres qui entreront dans un PV.

Équivalent : `/ingest`

### Chercher hors du dossier

Depuis l’affaire, pas depuis la racine du projet :

> Cherche dans le projet le lien I2C. Ne lis rien tant que je n’ai pas choisi.

Tu dois voir une liste courte dans le chat, sans le corps des documents :

- la **référence** en tête ;
- puis les **sujets**, si ta question est « comment c’est fait » ;
- ou les **activités**, si ta question est une campagne, une anomalie, une revue ;
- le pilotage n’apparaît que si tu as parlé contrat ou planning.

Chaque ligne a un chemin. Un `NOTES.md` ou un `output/` d’une autre affaire
est marqué conclusion datée. Un fichier jamais extrait n’a qu’un chemin, pas
de résumé.

**Arrêt.** Tu désignes un chemin. Un dossier entier ne s’ancre pas.

S’il fait plus de 8 pages, tu nommes les pages (`1` ou `3-5,8`). « Figure 2 »
n’est pas la page 2. Si tout le document sert à l’affaire, tu dis « ancre
tout » : une seule copie, le fichier entier, y compris un PDF de plus
de cent pages. L'extraction peut prendre plusieurs minutes : le plafond de
trois minutes vaut pour un lot, pas pour ce fichier-là. Une plage `1-87` est refusée.
Un second ancrage du même fichier remplace le précédent.

> Ancre `reference/ICD/bus.pdf`, pages 4 et 5.

> Ancre tout `reference/DD/expertise.pdf`.

Tu dois voir un fichier sous `extracts/projet/`. L’original n’a pas bougé.
Une ligne dans `NOTES.md` dit d’où ça vient, le rôle, la date. Déjà ancré, et
le fichier n’a pas changé : l’assistant relit l’instantané, il ne réextrait pas.

S’il change plus tard, le lint dit **PÉRIMÉ**. Tu ne cites plus cette copie.
Tu redemandes un ancrage si tu veux le texte nouveau.

Pour retirer un ancrage : « retire-le de l’affaire ». L’original reste.
L’assistant liste les citations à enlever. Il ne les réécrit pas.

Équivalent : `/carte lien I2C`

### Ramener une phrase au sujet

Tu travailles dans la campagne. Le sujet I2C a été cité, pas recopié. À la
fin, une seule phrase change ce qu’on tient pour vrai sur le bus.

> Rapporte au sujet I2C : le timeout tient à 50 ms. Rien d’autre.

**Second oui**, distinct de l’ancrage. La phrase est la tienne. Elle s’ajoute
en bas du `NOTES.md` du sujet, datée, avec le chemin de l’activité. La
référence, le pilotage et le `NOTES.md` d’une autre activité refusent cette
écriture. La campagne garde le récit, les logs, le compte-rendu.

### Poser la question

Dans le **même** fil, en français. Exige fichier + page + unité SI, et une
section **Limites**.

Toute valeur `vlm`, `vlm_disputed`, wiki, mail ou `conclusion` : « à confirmer ».
Recopie les contradictions dans `NOTES.md`.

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

Le wiki est la mémoire de la maison. La carte est tes dossiers. Les deux se
choisissent. Aucun des deux n’est une mesure.

Équivalent : `/wiki qualification photodiode`

### Recherche externe (`/biblio`)

> /biblio masse comparable instruments X-IFU

Avec `LAB_WEB=1` dans `.env`, puis `install.ps1 -InstallWeb` (inclut
`.venv-zotero`), `install.ps1 -ApplyConfig` et fermer rouvrir Kilo : la commande
`/biblio` charge le skill `biblio`. Eliza commence par `carte_fts` dans
l'affaire. Chaque appel hors dossier passe par l'invite de permission. Les URLs
reviennent **en clair** dans le chat, pas en lien markdown.

#### Depuis ta bibliothèque Zotero

Le serveur MCP `zotero` est éteint par défaut (~12,7 k tokens de préfixe).
Pour une séance bibliothèque : l'allumer dans Kilo, puis ouvrir une
**nouvelle session**. Si les outils `zotero_zotero_*` manquent, Eliza le dit
et s'arrête.

Ordre : **Zotero d'abord**, puis le web. Lecture (`search_items`,
`search_by_tag`, `get_item_metadata`, puis notes, annotations, pages PDF si
utile), un appel approuvé à la fois. Écriture, sur demande : une fois
`authorize_local_writes` (Vivian répond dans Zotero), puis
`create_collection`, une fiche en CSL JSON ou BibTeX (`add_item`,
`attach_mode=none`), puis `attach_file` avec `link_mode=linked`. Une URL
sœur sous une fiche déjà créée : `attach_file` avec `url=` http(s) et
`link_mode=linked` (enfant « Lien Web », sans copie). Le PDF d'une fiche
qui a déjà un DOI : `zotero_find_file`. Zotero le télécharge. L'URL PDF
d'un éditeur sur `attach_file` reçoit un 403. Le défaut
du paquet copie le PDF : `add_item(source_type=file)` produit un
`imported_file`. La voie sans doublon est le CSL JSON ou le BibTeX, puis le
lien. `delete_item` met l'item ou la pièce jointe à la corbeille. Notes et
suppression de collection restent fermées. Dans un
livrable : `[Wn]` avec DOI ou URL https publique, puis
`zotero://select/library/items/<clé>` et « consulté le AAAA-MM-JJ ». Sans DOI
ni URL publique : « référence non vérifiée » (pas de chiffre appuyé). Un PDF
Zotero reste `[Wn]` tant que Vivian ne l'a pas copié dans `sources/` puis
ingéré (`/ingest`) pour une vraie source `[REF]`.

Quatre familles ensuite, dans cet ordre. Chacune rend des fiches : titre, auteurs,
identifiant, résumé.

1. `websearch`, puis `webfetch` pour lire une URL déjà choisie, une à la fois
   (page HTML ou PDF public).
2. MCP `scix`. SciX (Science Explorer) est le catalogue bibliographique de la
   NASA, qui prolonge l'Astrophysics Data System. Une notice porte un bibcode
   (par exemple `2023ApJ...950..123S`), le titre, les auteurs, le résumé, le
   DOI et le réseau de citations : qui cite l'article, et quels articles il
   cite. Le serveur est le paquet `scix-mcp` 1.1.0. `scripts/launch_scix.py`
   le lance avec Node depuis `node_modules-web`, après avoir ajouté les
   racines du magasin Windows, et avec le jeton Windows `SCIX_API_TOKEN`.
   Outils ouverts,
   après accord : `scix_search` (syntaxe Solr : auteur, titre, année, mots du
   résumé), `scix_get_paper` (bibcode, DOI ou identifiant arXiv),
   `scix_get_citations`, `scix_get_references`, `scix_export` (BibTeX, RIS, ou
   un autre format du paquet), `scix_health_check`. Le reste du paquet
   (bibliothèques personnelles, métriques) reste derrière le refus `scix_*`.
3. MCP `papers`. Le paquet `paper-search-mcp` 0.1.4 tourne dans `.venv-web`
   (`scripts/launch_papers.py`), à part du venv principal : il exige
   la bibliothèque MCP en version 1. Le lanceur ajoute les racines Windows
   au magasin de `requests`. Quatre catalogues, en recherche seule.

| Catalogue | Ce que c'est | Outil |
|---|---|---|
| arXiv | Serveur de preprints de Cornell. L'API `https://export.arxiv.org/api/query` rend le titre, les auteurs, le résumé et l'identifiant. Chaque mot de la requête est exigé. Le filtre d'entreprise refuse l'agent HTTP du paquet : `scripts/papers_query.py` envoie un agent de navigateur, suffixé `agent-lab-biblio`. | `papers_search_arxiv` |
| OpenAlex | Catalogue ouvert de toutes les disciplines (OurResearch) : œuvre, auteurs, institutions, revue, nombre de citations, résumé. Pas de PDF. `papers` borne la recherche aux six dernières années, triées par pertinence. Un sigle de deux à cinq lettres est mis entre guillemets. Le fond plus ancien se cherche dans SciX ou sur le web. | `papers_search_openalex` |
| Crossref | Métadonnées de la version publiée, déposées par l'éditeur avec le DOI : titre, auteurs, revue, volume, pages, date. `papers` interroge le titre et garde l'ordre du catalogue. | `papers_search_crossref`, `papers_get_crossref_paper_by_doi` |
| HAL | Archive ouverte française du CCSD (CNRS) : articles, thèses, rapports, souvent le manuscrit auteur. L'API exige déjà tous les mots. | `papers_search_hal` |

`websearch` balaie des pages, y compris le site `https://arxiv.org/`. SciX
sert pour un article, un auteur ou une chaîne de citations en astronomie et
en physique. `papers` sert pour une notice par DOI, un préprint arXiv, un balayage
récent toutes disciplines, ou un dépôt HAL.

Le téléchargement reste fermé : `papers_download_*`, `papers_read_*`,
`papers_download_scihub` et `papers_download_with_fallback`. Les autres
connecteurs du paquet (PubMed, bioRxiv, Semantic Scholar) restent derrière
`papers_*`.

Pour ancrer dans un livrable : le corps porte `[Wn]` ou `[MODÈLE]` sur la même
ligne que le nombre ; en fin de note, une section `## References externes` avec
des lignes `W1. Titre — https://… — consulté le AAAA-MM-JJ`. Ce n'est pas une
preuve `method:native` : `/qa` rend `WEB`, `MODELE` ou `WEB_REF` selon le cas.

Si `LAB_WEB=0`, pas de web ni de Zotero : l'agent reste dans l'affaire
(extraits, wiki, mail, carte).

### Mail (PST locaux)

#### Mails isolés (`.msg`, `.eml`)

Un `.msg` enregistré depuis Outlook (glisser ou Enregistrer sous) se dépose dans
`sources/`, jamais dans `sources/mail/`, puis `/ingest`. Le miroir se cite en
`extracts/….msg.md#mail`. Ce chemin est distinct de `/mail` et des extraits sous
`extracts/mail/`. Le `.eml` n'est pas lu : imprimer en PDF ou passer par `/mail`
et les PST. Un dossier `mails/` n'est pas lu par le harnais.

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

C'est la seule porte d'entrée du contrôle.

> Relis `output/note.md` avec le contrôle des citations.

Tu dois voir le rapport `doc_check_citations`, puis `LIVRABLE RECEVABLE` ou
`LIVRABLE À REPRENDRE`. `FICHIER`, `PAGE`, `ABSENT`, `SANS_CITATION` ne
s’adoucissent pas. `qa` n’écrit pas. Tu signes.

Un nombre présent mais marqué `WIKI`, `MAIL` ou `CONCLUSION` ne fait pas
échouer le contrôle. Il reste à confirmer. Tu le traites comme tel dans le PV.

Équivalent : `/qa output/note.md`

### Livrer

1. « Rédige le PV en Markdown dans `output/`. »
2. **Tu relis** (`/qa` si ce n’est pas déjà fait).
3. « C’est bon, sors le Word / l’Excel / le PDF. »

Plus de trois titres `## ` : l’agent crée `output/reprise/<nom>.md` (une note,
un fichier), pose **une** section par tour, coche la reprise, puis s’arrête. Un
second `## ` dans le même tour est refusé. Dans la même session, un nouveau
message (« continuer ») avance le palier `output/reprise/<nom>.palier` ; une
session neuve exige `/reprendre`. Au plus trois `## ` : un seul tour, sans fichier
de reprise.

Le Markdown reste la source. Le binaire se régénère. Le contrôle des citations
ne se lance jamais tout seul. Lance `/qa` quand tu veux ce contrôle ; le binaire
se génère sans lui et l'agent te le rappelle d'une ligne. Dans `output/*.md` et
`analysis/*.md`, les
images s’écrivent `../sources/…` ou `../extracts/…`. Une page de la carte se
cite `../extracts/projet/….md#page:N`.

Équivalent : `/deliver`

### Reprendre un brouillon

Chaque livrable long a sa reprise sous `output/reprise/<nom>.md` (cases, prochaine
étape, décisions de rédaction). `NOTES.md` garde les faits et décisions
d’affaire ; la reprise ne les recopie pas, elle renvoie seulement.

`/reprendre` en session neuve : sans argument, l’agent liste les reprises en cours
(au plus cinq lignes) et **te demande** laquelle reprendre si plusieurs ; avec un
nom partiel non ambigu, il reprend directement ; `/reprendre liste` affiche la
liste puis s’arrête. Ordre de lecture : `NOTES.md`, la reprise, puis le livrable
nommé. « Statut : terminé » n’est écrit qu’après `verifier:<nom>` = `COHÉRENT`.

Pour garder une modification pour plus tard sans la faire, tape `/noter` suivi
du nom de la note et du point :

> /noter toto revoir les marges du chapitre 3

Un script ajoute `- [ ] revoir les marges du chapitre 3 (AAAA-MM-JJ)` sous
« En attente : » dans `output/reprise/toto.md` (il crée la reprise si besoin),
remet la note « en cours » et répond `Noté dans output/reprise/toto.md (A1).`
L’agent te demande s’il le traite maintenant ou plus tard, puis s’arrête ; le
livrable `output/toto.md` n’est pas touché. Sans nom ou avec un nom inconnu,
`/noter` liste les notes et te demande laquelle. La phrase « note ce point à
modifier dans la note toto.md » fait la même chose. En revanche, « modifie le
chapitre 2 » est une demande directe : l’agent la fait tout de suite.

`/reprendre` liste ces points (A1, A2…) et te demande lequel traiter ; il ne
choisit jamais. Une note ne passe à « terminé » que lorsqu’il n’en reste aucun
et que la vérification est COHÉRENT.

L’ancien `output/REPRISE.md` est encore listé comme format à migrer ; l’agent
recopie au nouveau format et tu peux supprimer l’ancien fichier toi-même.

Pour rouvrir exactement la même conversation : `kilo -s <id>`. `/reprendre` est
fait pour une session neuve.

Une reprise qui nomme un extrait dans « Sources à relire » apparaît dans les
« Citations restantes » de `carte_unstage` : c’est normal.

### Clôturer

> Contrôle d’hygiène. Verdict tel quel.

Tu dois voir `AFFAIRE PROPRE`. Une violation `PARSER` ou `TOOLBOX_LOCALE` : tu
**supprimes** le fichier fautif, tu ne l’archives pas. Un `PERIME` sur
`extracts/projet/` : l’original a bougé. Tu ne cites plus cette copie.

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
| « PROJET ABSENT » | Pas de `projet.json` au-dessus du dossier. Tu le poses à la racine du projet, pas dans l’affaire. |
| La liste mélange spec, campagne et contrat | Les rôles du `projet.json` sont faux, ou tu n’as pas dit si la question est un thème ou une campagne. |
| Il ancre un dossier entier | Tu refuses. Un fichier, et les pages s’il y en a plus de huit. |
| Il modifie la spec ou un autre `NOTES.md` sans te le demander | Arrête. La référence ne s’écrit pas. Une phrase vers un sujet attend un second oui, et c’est ta phrase. |
| Capture « sauvée » mais pas de fichier | Le collage n’était pas un fichier. Enregistre depuis l’outil Capture dans `sources/images/`. |
| Chiffre bizarre dans un PV | Cherche `method:vlm`, `conclusion`, wiki ou mail. Si c’est le cas : « à confirmer », ou tu relis l’original. |
| Discussion qui mélange tout | Recopie la décision dans `NOTES.md`. Reprends depuis la note, pas depuis le haut du chat. |

### C’est une affaire réussie quand

- Tu as passé le fond sans te souvenir d’un nom d’outil.
- `NOTES.md` porte encore la question et les décisions le lendemain.
- Aucun script d’ouverture de PDF / Word / Excel dans le dossier.
- Aucun chiffre `vlm`, wiki, mail ou conclusion d’une autre affaire imprimé comme une mesure.
- Le Word que tu envoies est celui dont tu as relu le Markdown.
- Une spec citée l’est par les pages ancrées, pas par une deuxième copie du dossier.
