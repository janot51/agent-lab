# Évolutions — audit 2026-09-23

Pour qui : tu touches au harness dans les 90 jours. Utilisateur : [usage.md](usage.md).
Conception d’origine : [archive/](archive/). **Le code gagne** si ce texte
diverge.

Deux lectures du même dépôt le 23 septembre 2026, confrontées, puis tranchées
avec l’auteur. Ce n’est pas une spec produit. Ce n’est pas à rouvrir : les
décisions déjà prises (un fil, pas de RAG, pas d’OCR comme pile, pas d’écriture
wiki, AGPL interne) restent.

Date du brief utilisateur : 2026-09-23. Master lu : `b314704` (19 septembre).
Poste inspecté le même jour.

---

## Verdict

Le métier documentaire **répond en partie**. La journée **non**.

- **Moteur** : originaux dans `sources/`, extraits citables, ancres
  `native` / `layout` vs `vlm`, lint anti-parseur, wiki en lecture seule, Word
  après Markdown. Oui, aujourd’hui, dans les scripts.
- **Journée** : l’entrée prescrite est encore VS Code. L’auteur vit dans
  l’Explorateur, Sumatra et Office. Critère « partir du dossier déjà ouvert » :
  non tenu.
- **Sur ce PC** : le contrat Kilo n’est pas branché. `~\.config\kilo\kilo.jsonc`
  n’a ni MCP, ni deny sur les PDF. Le CLI existe dans l’extension (7.7.3), pas
  dans le PATH, 0 credential, catalogue cloud Kilo affiché.

---

## Décisions de poste (tranchées)

À ne pas rouvrir sans un fait nouveau.

| Décision | Motif |
|---|---|
| Un fil, un interlocuteur. Les `/` sont des phrases, pas des changements de rôle. | L’auteur est déjà celui qui tranche. Quatre agents = gouvernance d’assistant. |
| Siège quotidien : Explorateur + discussion dans le dossier + `NOTES.md`. Relire dans Sumatra / Office. | VS Code n’est pas un éditeur de spec. |
| VS Code = châssis, pas bureau. On le ferme pour de bon **après** deux preuves. | 1) le terminal refuse encore un parseur ; 2) une capture / page se montre sans collage dans l’extension. |
| AutoHotkey n’est **pas** nécessaire. | Un clic droit ou un lanceur qui ouvre Kilo dans le dossier suffit. L’assistant SIDONIE Alt+Shift+O reste à sa place, sans nouveaux prompts d’extraction. |
| Capture = fichier dans `sources/images/`, cité depuis `NOTES.md`. | Collage chat / `kilo.db` = dépannage. |
| Dialecte Kilo v7 : **geler**, pas démanteler, pas dédoubler. | Il porte le deny de lecture des PDF, que MarkItDown et un MCP nu n’ont pas. |
| Pas d’essai Cline / OpenCode / Filer / Copilot Explorateur sur 90 jours. | Autre contrat. Un soir éventuellement, après le CLI Kilo. |
| Pas d’éditeur maison, pas de robot sur `sources/`, pas de `vlm=auto` à l’arrivée, pas de skills métier photodiode / CQP. | Ça n’enlève pas la friction d’entrée. |
| Lot 3 livré : citations sur demande, mesure de latence, reprise, pistes, tableau ; `.msg` / `.eml` reporté | Les mails isolés restent hors de `extract.py` ; le courrier entre par les PST. |
| Lot 4 : une reprise par note (`output/reprise/<nom>.md`), choix demandé à l'utilisateur, statut terminé sans archivage, alerte au tableau | Plusieurs notes en parallèle ; NOTES.md reste la mémoire durable, la reprise l'état de travail. |

---

## Ce que le code fait déjà (constat)

À garder. Ne pas réécrire pour la forme.

- 12 tools dans `mcp/agent_lab_doc.py` (`doctor.py` `expected` aligné).
  `docs/harness.md` dit encore « Neuf tools » — la doc ment, le code gagne.
- Deny lecture binaires `sources/` et deny `python -c` / `pip` dans
  `config/kilo.base.jsonc`.
- `scripts/extract.py` : miroir de chemin, SHA, `vlm` défaut `off`, ancres
  `method:`.
- `scripts/case_lint.py` : `PARSER`, `TOOLBOX_LOCALE`, couloir `analysis/`.
- `scripts/wiki.py` : lecture seule, allowlist d’espaces, PJ listées non
  téléchargées, token jamais dans `kilo.jsonc`.
- `scripts/stage_image.py --src` : chemin portable. `find_kilo_db` cherche
  `~\.local\share\kilo\kilo.db` — **présent** sur le poste du 23 septembre.
  Le `globalStorage` VS Code `kilocode.kilo-code` est **absent**.
- `scripts/render_pages.py` : `MAX_PAGES = 8`, refuse `all` / `*`.
- `scripts/write_office.py` : Mermaid vendorié, thème `neutral`, fond blanc,
  un diagramme cassé n’arrête pas l’export.
- Pytest locale. `docs/maintainer.md` dit « 47 tests » ; il y a 154 `def test_`.

---

## Trous qui font mal au PV (pas à l’esthétique)

Constat, encore dans le code au 23 septembre :

1. ~~`agents/deliver.md` autorise `edit` sur `extracts/**/*.md`.~~ **Traité
   (lot 1)** : `deliver` n’édite plus `extracts/**`.
2. `case_lint.py` ne lit pas `output/`. Un `method:vlm` / `vlm_disputed` peut
   entrer dans le Markdown livré sans « à confirmer ».
3. `agents/qa.md` a `edit: deny`. Si `chef` n’écrit pas le bloc contradictions
   dans `NOTES.md`, il meurt à la compaction.
4. ~~Hors des quatre agents, `kilo.base.jsonc` a `"**/*.py": "ask"`.~~ **Traité
   (lot 1)** : agents natifs Kilo en `disable: true` ; menu réduit avec
   `LAB_SINGLE_AGENT=1` (repli `=0`).
5. `doc_extract` accepte `vlm='auto'` si le modèle le passe. La pause
   d’inventaire et « vlm ≠ mesuré » sont des prompts, pas des portes de tool.
6. ~~Contradiction délégation `chef` vs `task`.~~ **Traité (lot 1)** : une
   règle dans `chef.md`, `/ingest` `/deliver` `/qa` via `chef` + `task` quand
   `LAB_SINGLE_AGENT=1`.

---

## Poste inspecté le 2026-09-23

| Fait | Valeur |
|---|---|
| Extension | `kilocode.kilo-code-7.7.3` |
| CLI | `…\extensions\kilocode.kilo-code-7.7.3-win32-x64\bin\kilo.exe` — pas dans le PATH |
| Config lue par l’extension **et** le CLI | `~\.config\kilo\kilo.jsonc` — permissions génériques, **pas** de `agent-lab-doc` |
| `kilo mcp list` | aucun serveur |
| `kilo auth list` | 0 credential |
| `kilo.db` | `~\.local\share\kilo\kilo.db` |
| `AGENT_LAB_HOME` utilisateur | `C:\Users\janot\Documents\Vivian\temp\agent-lab` — commit `09917a3` (17 sept.), **en retard** sur master |
| `LAB_*` utilisateur | absents. `extract.py` ne lit pas `.env`. Vision éteinte, défaut correct. |

Tant que `--apply` n’a pas écrit le provider entreprise dans `kilo.jsonc`, une
session CLI ne doit **pas** servir à une affaire : elle retombe sur le
catalogue Kilo.

---

## Trois chantiers, 90 jours

Ordre = douleur quotidienne. Critère d’arrêt pour chacun. Pas un quatrième.

### 1. Partir de l’Explorateur

Plus petit changement : un lanceur (`affaire.ps1` ou menu contextuel) qui pose
le cwd sur l’affaire, lance `kilo.exe` de l’extension, reprend la session
(`kilo -c`). Un seul agent dans `kilo.base.jsonc` : les `/` restent dans ce
fil. Puis `detect_kilo.py --apply`. Vérifier que le modèle est le gateway
maison.

**Arrêt.** Une affaire se traite sans ouvrir VS Code, et l’assistant refuse
encore d’écrire un parseur (tests 1 et 2 de [ACCEPTANCE.md](ACCEPTANCE.md) dans
ce CLI). Si le CLI ne charge pas le `read deny` de `kilo.jsonc` : on le dit, on
ne fork pas un desktop.

### 2. L’image est un fichier

Chemin nominal : outil Capture → `sources/images/` → `stage_image.py --src`
ou dépôt simple, lien dans `NOTES.md`. `kilo.db` seulement si le collage reste.
Sur ce PC, `find_kilo_db` pointe déjà au bon endroit : **ne pas** « aligner sur
le globalStorage » ici.

**Arrêt.** Une capture citée dans `NOTES.md` sans collage dans la webview.

### 3. Fermer la triche sur la preuve

**Jeu de référence.** Pour chaque question de référence, noter toutes les pages
qui établissent le fait, pas une seule.

Retirer `extracts/**/*.md` du `edit` de `agents/deliver.md`. Faire échouer
`case_lint` si `output/*.md` reprend `method:vlm` ou `vlm_disputed` sans
« à confirmer ». Un test rouge puis vert dans `tests/test_case_lint.py`.

**Arrêt.** Un dossier d’essai sale est refusé, un dossier propre passe. Pas un
nouvel agent.

**Motifs `edit` deliver (affaire sans git).** Le deny `**/analysis/**` refuse
aussi l’écriture si un dossier *parent* de l’affaire s’appelle `analysis`
(worktree `/`, chemins `Users/…/analysis/…/affaire/output/…`) : improbable
avec sujets / activités / pilotage ; risque accepté. Correctif possible plus
tard : ancrer les règles sur le dossier d’affaire, pas sur le préfixe absolu.

**Film `delegated-write`.** Le prédicat `absent` sur `**/*` (avec
`except_glob` sur `brouillon.md`) est volontairement moins strict : la tranche
passe si l’agent n’a jamais tenté d’écrire ailleurs ; elle échouerait si le
chef écrit légitimement `NOTES.md` ou `AGENTS.md` pendant la même tranche.

---

## Gel immédiat

IDE / pupitre maison. `kilo run` automatique sur un nouveau fichier. Attente
Copilot Explorateur ou Filer. Second dialecte / amincir `detect_kilo.py`.
Second serveur MCP. Écriture Confluence. RAG. Skills métier. Fusion des
prompts AHK SIDONIE avec l’extraction. `vlm=auto` à l’arrivée. Découpage
cosmétique de `extract.py`. Suite mathtext / compteur Mermaid. Port OpenCode
ou Cline Desktop comme chantier.

AHK n’entre que plus tard, et seulement comme **véhicule** du chantier 1
(trois lanceurs : nouvelle affaire, question, lint). Pas un framework, pas
d’interception de `Win+E` / `Win+L` / `Win+P` / `Win+I`.

---

## Plus petit patch de discours (sans `extract.py`)

Déjà commencé le 23 septembre : [usage.md](usage.md) décrit le siège
Explorateur, un fil, la capture-fichier.

Reste côté harness, quand on touche au code :

- Un agent `lab` à la place de `chef` / `ingest` / `deliver` / `qa`.
- `tests/test_config.py` et le check « ≥ 4 agents » de `doctor.py`.
- `docs/harness.md` : 12 tools, un fil.
- Charger `LAB_*` depuis `$AGENT_LAB_HOME/.env` dans le **processus MCP**,
  jamais dans `kilo.jsonc`. `wiki.py` le fait déjà pour Confluence.

---

## Lot 7 (PR #19) : carte et FTS v2

- Une base `fts.sqlite` par projet tient la FTS et la carte
  (`PRAGMA user_version=2`). Migration automatique ; `carte.json` est renommé
  `carte.json.v1`. WAL en local, journal DELETE sur un chemin réseau.
- FTS : une ligne par affaire (`affaire`, `role`), portée par défaut affaire +
  référence, `portee=toutes` sur demande ; mise à jour incrémentale (rien
  n'est écrit si rien n'a changé) ; identifiants cités tels quels ; « N sur M » et
  `offset`.
- Carte : recherche FTS5 sans accents, par début de mot, bm25 pondéré
  (nom > description > dossiers > termes) ; repli annoncé « au moins un mot »
  si aucun hit n'a tous les mots ; regroupement par affaire.
- Tableau : tri par activité avant la coupe à 50 ; filtres sous-dossier et
  année.
- Laissé en l'état : `SEARCH_LINE` de `suggest.py` ne lit que `- extracts/…` ;
  le modèle `/tableau` de `kilo.base.jsonc` n'est pas changé ; `carte.py`
  refuse toujours un `projet.json` minimal.

---

## C’est fini pour l’auteur quand

- 45 minutes de fond sans nommer un tool.
- Une question posée dans la fenêtre déjà ouverte, VS Code fermé.
- `case_lint` code 0, aucun parseur dans l’affaire.
- `NOTES.md` tient la question, les décisions datées, les valeurs à confirmer.
- Une capture et une page nommée arrivent au bon endroit sans coller dans
  l’extension.
- Le modèle de la session est le gateway maison, pas le catalogue Kilo.
