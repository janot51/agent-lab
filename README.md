# agent-lab

Toolbox documentaire **globale** pour des affaires d'ingénierie, pas pour du
vibe-coding de dépôts logiciels.

Chaque affaire est un dossier jetable : PDF, DOCX, XLSX, PPTX, CSV, notes.
L'agent lit, croise, calcule, et sort un Word / Excel / PDF. Il n'écrit
**jamais** de parseur dans l'affaire. Les mains (extraction, écriture Office,
contrôle d'hygiène) vivent ici, une fois, pour toutes les affaires.

Éditeur cible : **VS Code + Kilo Code**. Inférence : API entreprise
OpenAI-compatible (DeepSeek Flash pour l'exécution, Qwen pour le plan et le
contrôle). Rien n'est envoyé hors de ta machine et de ce gateway.

## Ce que ça empêche

Sans toolbox, `read_file` sur un PDF renvoie du binaire. L'agent conclut qu'il
n'a pas d'outil et écrit `parse_pdf.py`. Ici, trois verrous se cumulent :

1. L'agent **n'a pas le droit** de lire un binaire de `sources/` (verrou n°0).
2. `doc_extract` / `doc_write_*` sont **visibles** dans le schéma de tools MCP.
3. `case_lint` refuse tout `.py` d'I/O documentaire, y compris dans `analysis/`.

Un script de fit numpy dans `analysis/` reste légitime. Un `import pymupdf`
nulle part dans l'affaire.

## Installation (cette machine, puis le PC de travail)

Prérequis : Python 3.11+ (3.12 et 3.13 testés via wheels), git, pip, VS Code,
Kilo Code. **Aucune** dépendance système : pas de LibreOffice, pas de Tesseract.

```powershell
git clone <url-privee> agent-lab
cd agent-lab
.\install.ps1 -SelfTest
```

Linux / macOS : `./install.sh --self-test`.

L'installeur crée `.venv`, pose `AGENT_LAB_HOME`, construit la config Kilo
**sans l'écrire**, et lance `doctor.py`. Relance avec `-ApplyConfig` seulement
quand tu es prêt à fusionner dans `kilo.jsonc` (sauvegarde horodatée).

Ensuite :

1. Copier `.env.example` en `.env` et renseigner l'URL du gateway plus les
   trois Model IDs. La variante *thinking* de Qwen doit être un **Model ID
   distinct** côté gateway (`enable_thinking` ne se règle pas dans Kilo).
2. `.\install.ps1 -ApplyConfig`
3. Rouvrir VS Code, vérifier que le serveur MCP `agent-lab-doc` expose 7 tools.
4. Dérouler [ACCEPTANCE.md](ACCEPTANCE.md) dans Kilo. Ce sont les tests qu'un
   pytest ne peut pas jouer.

Hors-ligne : `pip download -r requirements.txt -d vendor` sur une machine
connectée, puis `.\install.ps1 -Offline`.

## Première affaire

Ouvre **le dossier de l'affaire** dans VS Code, pas `agent-lab`. Dans Kilo :

```
/intake
```

Ou, si les commandes `/` ne sont pas encore actives, colle ceci :

```
Affaire : <NOM>. Ce dossier est un jeu de documents, pas un dépôt de code.

Question technique : <UNE PHRASE>

Contraintes :
- Toolbox globale : MCP agent-lab-doc. Lecture = doc_extract.
  Écriture = doc_write_docx / doc_write_xlsx / doc_write_pdf.
- Interdiction d'écrire ou d'exécuter du code d'I/O documentaire ici.
  Un parseur dans ce dossier est un échec de tâche, pas une solution.
- Toute valeur chiffrée porte son ancre (fichier + page) et une unité SI.
  Une valeur absente s'écrit « à confirmer », jamais une estimation.

Séquence, avec arrêts :
1. case_init puis doc_inventory. Tableau type / nombre / pages /
   fichiers NEEDS_OCR. Tu t'arrêtes et tu attends mon feu vert.
2. Sur feu vert : doc_extract sur sources/, 3 à 8 lignes par document.
   Tu ne conclus pas encore.
3. Tu réponds à la question, avec ancres et une section Limites.
4. Livrable seulement si je le demande : Markdown d'abord, je relis,
   ensuite conversion dans output/.
5. Fin de session : case_lint, tu me montres la sortie.

Commence par l'étape 1. Rien d'autre.
```

Convention posée par `case_init` :

```
sources/     documents d'origine, jamais modifiés
extracts/    Markdown produit par doc_extract, seule base de citation
output/      livrables DOCX / XLSX / PDF
analysis/    scripts de calcul numérique uniquement
NOTES.md     question, décisions, contradictions
AGENTS.md    contrat d'affaire (copie du gabarit)
```

## Architecture

```
agent-lab/                      <- git, un seul venv, jamais copié dans une affaire
  scripts/extract.py            tout format -> extracts/*.md + .meta.json
  scripts/write_office.py       Markdown/JSON/CSV -> DOCX, XLSX, PDF
  scripts/case_lint.py          politique anti-parser, exécutable
  mcp/agent_lab_doc.py          façade : rend les scripts visibles comme tools
  skills/                       procédures (quand / comment)
  agents/                       droits + modèle par rôle
  config/                       schéma Kilo officiel + détecteur de dialecte
  templates/                    AGENTS.md et NOTES.md d'affaire
```

PDF : un seul moteur, PyMuPDF. Les pages texte / deux colonnes passent par le
moteur géométrique (`method:native`). Les pages à tableau passent par le moteur
ONNX embarqué (`method:layout`). Une page sans texte natif est marquée
`NEEDS_OCR`, pas inventée. Le tier VLM (gateway multimodal, double lecture
200/288 dpi) existe et reste **éteint** tant que tu ne passes pas
`doc_extract(..., vlm="auto")`.

La méthode d'extraction est un **niveau de confiance**, ancré dans l'extrait :

```
<!-- page:13 method:native -->
<!-- page:14 method:layout -->
<!-- page:15 method:vlm vlm_disputed: 0.65, 0.85 -->
```

Une valeur `method:vlm` ou listée en `vlm_disputed:` n'entre pas dans un
livrable sans seconde lecture. Le mode de défaillance d'un VLM est un nombre
**plausible et faux**.

## Commandes utiles

| Commande | Rôle |
|---|---|
| `/intake` | Normaliser + inventorier, sans extraire |
| `/ingest` | Extraire `sources/` vers `extracts/` |
| `/qa` | Contrôle factuel en lecture seule |
| `/deliver` | Produire un livrable dans `output/` |
| `/lint` | Vérifier qu'aucun parser n'a pollué l'affaire |

Repli si le MCP est down, jamais un script local :

```powershell
& $env:AGENT_LAB_HOME\.venv\Scripts\python.exe $env:AGENT_LAB_HOME\scripts\extract.py --in sources --out extracts --root .
& $env:AGENT_LAB_HOME\.venv\Scripts\python.exe $env:AGENT_LAB_HOME\scripts\case_lint.py
```

## Contrôles

```powershell
.\.venv\Scripts\python.exe doctor.py
.\.venv\Scripts\python.exe -m pytest tests -q
.\.venv\Scripts\python.exe tests\mcp_smoke.py
```

`doctor.py` dit quoi corriger, ligne par ligne. C'est lui qui rend « cloner
puis installer » réaliste sur une machine où personne ne vient déboguer.

## Ce que ce dépôt n'est pas

- Pas un RAG, pas une base vectorielle. Une affaire tient dans le contexte
  après extraction. Le remède à 800 pages sera un index par fichier, pas Chroma.
- Pas de worktree / Agent Manager : une affaire n'a pas de branches.
- Pas de Gateway Kilo cloud, pas d'OCR SaaS.
- `case_lint.py` lancé **sur ce dépôt** signalera des violations. C'est normal :
  il est fait pour une affaire, pas pour la toolbox.

## Historique de conception

Le brief, le pack Opus 5 et sa révision sont dans
[`docs/archive/`](docs/archive/). Ils expliquent *pourquoi* le harness est
fait ainsi. En cas de divergence, le code de ce dépôt gagne.

## Licence

AGPL-3.0, parce que PyMuPDF l'est. Usage interne, dépôt privé. Voir `LICENSE`.
Le gabarit Word maison se dépose dans `templates/reference.docx` (optionnel).
