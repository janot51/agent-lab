# Document-centric workflow design

## User

# Rôle
Tu es un architecte de harness agentique (VS Code) spécialisé dans les workflows document-centrés, pas dans le “vibe coding” de repos logiciels. Tu raisonnes comme un staff engineer : tu sépares compétences persistantes (skills, MCP, scripts globaux) et données d’affaire (dossier jetable). Tu optimises pour des modèles open-weight servis derrière une API entreprise OpenAI-compatible, pas pour Claude Opus dans Cursor.

Interdiction : réponses génériques du type “utilise RAG / LangChain / une grosse fenêtre de contexte”. Tu dois produire un système reproductible, auditable, local-first.

# Contexte utilisateur (ne pas réinventer)
## Métier
Ingénierie / labo (opto-électronique, capteurs, caractérisation). Chaque “projet” est une AFFAIRE, pas un monorepo applicatif :
1. J’ai un problème / une question technique.
2. Je rassemble toutes les sources dans UN répertoire : PDF, DOCX, XLSX, PPTX, MD, TXT, CSV, parfois images.
3. J’ouvre CE répertoire dans VS Code.
4. Je veux chatter avec un agent pour : extraire des infos, croiser les sources, poser des questions, écrire des scripts d’analyse, générer des livrables (DOCX, XLSX, parfois PDF).

## Douleur actuelle
À chaque nouvelle affaire, l’agent réécrit des scripts pour ouvrir les formats binaires (pdfplumber, python-docx, openpyxl, etc.) puis pour les réécrire. Ça pollue le dossier, ce n’est pas réutilisé, c’est fragile, ça brûle des tokens. Je veux des CAPACITÉS PERMANENTES, utilisables dans TOUS les dossiers, sans recopier de parsers.

## Stack figée (contraintes dures)
- Éditeur : VS Code stock (pas Cursor, pas Windsurf).
- Agent principal : Kilo Code (j’aime les subagents, modes, orchestration). Cline possible en secours. Copilot = autocomplete seulement.
- Inférence : API ENTREPRISE OpenAI-compatible. Modèles typiques :
  - DeepSeek V4-Flash (rapide, tool-calling, volume, 1M ctx côté modèle)
  - Qwen 3.6-35B-A3B (plan / raisonnement / synthèse ; multimodal plus utile que Flash)
- Souveraineté : pas de Gateway Kilo cloud, pas d’envoi des documents hors de l’API entreprise / machine. MCP et conversions = local-first.
- Date de référence : 17 septembre 2026. S’appuyer sur l’écosystème réel de cette période : Agent Skills spec (SKILL.md / agentskills.io), MCP, Kilo skills globales (`~/.kilo/skills/` + `skills.paths` dans `~/.config/kilo/kilo.jsonc`), subagents `task`, Agent Manager/worktrees (peu utile ici), Orchestrator Kilo DÉPRÉCIÉ.

## Architecture déjà identifiée comme bonne direction
- Skill = procédure (quand / comment). MCP = mains (I/O binaire). Dossier affaire = données + livrables, JAMAIS la toolbox.
- Toolbox unique hors affaire : repo `agent-lab` + skills globales + MCP Office/PDF.
- Convention dossier : `sources/` `extracts/` `output/` `NOTES.md`.
- Routage modèles : Qwen planifie / juge ; Flash ingère / exécute / génère.
- Interdit : recréer un parser dans le workspace d’une affaire.

# Ce que tu dois produire

## 1. Diagnostic précis
Explique POURQUOI l’agent régénère des parsers (causes harness, pas “le modèle est nul”) : absence de tools persistants, descriptions de skills trop vagues, contexte projet vide, modèle qui “code pour aider”, droits trop larges, pas de contrat d’échec.

## 2. Cible SOTA (harness, pas modèle)
Décris le système cible en 2026-09 :
- emplacement exact des fichiers (Windows + Linux)
- ce qui est global vs par affaire
- ce qui doit être Skill vs MCP vs agent vs commande `/`
- ce qui NE doit PAS être un worktree / un RAG lourd

## 3. Pack implémentable (cœur de la réponse)
Fournis des artefacts COPIER-COLLER, complets, pas des squelettes vides.

A. Arborescence `agent-lab/`
B. `kilo.jsonc` global (skills.paths, provider openai-compatible en PLACEHOLDER, subagent_model)
C. 4 skills au spec Agent Skills, chacune avec frontmatter `name` + `description` TRÈS déclencheur :
   - `case-intake` : normalise le dossier (sources/extracts/output), inventaire, refuse les parsers locaux
   - `doc-read` : lire PDF/DOCX/XLSX/PPTX/CSV ; ordre MCP → script global → MarkItDown ; jamais de parser dans l’affaire
   - `doc-write` : produire DOCX/XLSX/PDF dans `output/` via MCP/script global
   - `lab-qa` : interroger uniquement `extracts/` + NOTES ; citer fichiers ; unités SI ; contradictions
D. Pour `doc-read` ET `doc-write` : un script Python UNIQUE et robuste chacun (`scripts/extract.py`, `scripts/write_office.py`) avec CLI argparse, dépendances listées, gestion des formats, codes de sortie, logs. Pas un jouet.
E. 3 agents globaux (`plan`/`ingest`/`deliver` ou mieux si tu justifies) : YAML/Markdown Kilo (`mode`, `model` placeholder openai-compatible/..., `permission` restrictives). Le reviewer/ask ne doit PAS éditer les binaires.
F. MCP recommandé, local-first, avec JSON de config Kilo/Cline. Justifie 1–2 serveurs max au départ (éviter la zoo). Marque clairement “à installer” vs “fallback script”.
G. `AGENTS.md` template d’affaire (10–20 lignes max) + phrase d’échec explicite si l’agent écrit un parseur dans le workspace.
H. Prompt utilisateur “première session sur une affaire” (celui que je collerai dans Kilo).

## 4. Politique anti-régression
Liste de règles dures, testables :
- motifs de fichiers interdits dans une affaire (`parse_*.py`, `read_pdf.py`, venv local, etc.)
- critères “la skill a été utilisée” vs “l’agent a improvisé”
- comment vérifier en 2 minutes qu’une nouvelle affaire n’a pas été polluée

## 5. Matrice modèle × tâche
Pour DeepSeek V4-Flash et Qwen 3.6-35B-A3B seulement :
- qui fait intake / extraction / Q&A / rédaction / review
- thinking on/off
- pièges tool-calling (reasoning_content, context bloat)
- ce qu’il NE FAUT PAS déléguer en subagent

## 6. Plan d’installation en 60 minutes
Étapes ordonnées, commandes, points de contrôle (“si X alors OK”). Aucune étape “ensuite tu bricoles”.

## 7. Ce que tu refuses
Dis explicitement ce que tu écartes et pourquoi : LangChain, vector DB dès le jour 1, Agent Manager pour parser un PDF, Copilot Agent Mode comme harness principal, Orchestrator Kilo déprécié, envoyer les PDF sur un SaaS OCR.

# Style de réponse
- Français.
- Concret, fichiers complets dans des blocs.
- Sépare clairement : décisions / fichiers / commandes / pièges.
- Si une info dépend de mon OS ou du vrai Model ID du gateway, mets un PLACEHOLDER évident (`{{GATEWAY_URL}}`, `{{MODEL_FLASH}}`, `{{MODEL_QWEN}}`) au lieu d’inventer.
- Qualité visée : un ingénieur peut implémenter sans te relire.
- En fin de réponse : “trous d’info” (max 5 questions) seulement si ça bloque l’implémentation.

# Critères de réussite de TA réponse
Une bonne réponse me permet, sans autre recherche :
1. de créer la toolbox globale une fois,
2. d’ouvrir n’importe quel dossier d’affaire dans VS Code + Kilo,
3. de dire “ingère puis réponds puis sors un Word”,
4. et de ne trouver AUCUN script parser créé dans ce dossier.

Si tu dois choisir une seule priorité : empêcher à tout jamais la régénération de parsers, tout en gardant la génération de livrables Office.

## Assistant

Je vais d'abord vérifier ce qui existe déjà sur ta machine (Kilo, Python, uv) pour ancrer les chemins et les commandes, puis je te livre le pack complet.

### Tool Run Terminal Command V2

```
{}
```

### Tool Run Terminal Command V2

```
{}
```

## Assistant

Pas d'accès terminal en mode Ask ici. Je vérifie par lecture de fichiers.

### Tool Glob File Search

```
{}
```

### Tool Glob File Search

```
{}
```

## Assistant

Je n'ai pas d'accès terminal/FS exploitable dans cette session (le sandbox Windows refuse de spawner un shell et les globs sur `%USERPROFILE%` timeout), donc je ne peux pas vérifier l'état réel de `~/.kilo` ni de ton Python. Tout ce qui dépend de ta machine ou du gateway est en `{{PLACEHOLDER}}` explicite, et je signale en fin de réponse les 3 clés de config Kilo à confirmer visuellement. Je suis aussi en mode Ask : je ne crée rien, je te livre les artefacts à coller.

---

# 0. La décision qui porte tout le reste

Ton problème n'est pas un problème de modèle, c'est un problème d'**affordance**. Un agent choisit toujours l'outil le moins coûteux *qu'il voit dans son schéma de tools*. Aujourd'hui, quand tu dis « lis ce PDF », ce que le modèle voit c'est `read_file` (qui renvoie du binaire illisible), `execute_command` et `write_file`. La trajectoire la moins chère est donc : écrire `parse_pdf.py`. Un script global rangé dans `~/agent-lab/scripts/` **ne corrige pas ça**, parce qu'il reste invisible dans le schéma de tools : il faut que le modèle s'en souvienne, ce qui est plus coûteux que de réécrire 15 lignes.

**Conclusion architecturale : la lecture et l'écriture de documents doivent être des tools MCP, pas des scripts que l'agent doit se rappeler d'appeler.** Les scripts restent la seule implémentation réelle (un seul code à maintenir), le MCP n'est qu'une façade qui les rend *visibles*. C'est la différence entre « j'ai documenté la règle » et « la règle est structurellement appliquée ».

---

# 1. Diagnostic : les 8 causes harness

| # | Cause | Mécanisme | Correctif dans ce pack |
|---|---|---|---|
| 1 | Aucun tool persistant de lecture binaire | `read_file` sur un PDF renvoie du bruit → l'agent conclut « pas d'outil, donc je code » | MCP `agent-lab-doc` avec `doc_extract` |
| 2 | Contexte projet vide | Un dossier d'affaire n'a ni `AGENTS.md` ni convention → zéro instruction injectée au tour 1 | `AGENTS.md` template posé par `case-intake` |
| 3 | Descriptions de skills vagues | Le routeur ne charge que le `description` du frontmatter pour décider. « Aide au traitement documentaire » ne matche jamais « extrais le tableau page 12 » | Descriptions bilingues bourrées d'extensions et de verbes déclencheurs |
| 4 | Biais post-training « code pour aider » | Les modèles instruct sont récompensés sur des traces SWE : produire un script est la réponse la plus probable à un blocage d'I/O | Interdiction négative explicite + contrat d'échec |
| 5 | Droits d'écriture trop larges | `write_file` autorisé partout dans le workspace, aucune restriction de pattern | `fileRegex` par agent : `ingest` n'écrit que dans `extracts/`, `deliver` que dans `output/` |
| 6 | Pas de contrat d'échec | Quand un tool manque, aucun protocole ne dit « STOP et remonte ». Le comportement par défaut est « accomplis la tâche coûte que coûte » | Section `FAILURE CONTRACT` dans chaque skill |
| 7 | Sorties non normalisées, donc non idempotentes | Rien ne dit où atterrit un extrait ni comment savoir qu'il existe déjà → réextraction → re-code | `extracts/<slug>.md` + `<slug>.meta.json` + `_index.json`, skip par hash SHA-256 |
| 8 | Coût de rappel > coût de réécriture | Retrouver et lire un script global coûte plus de tokens que d'en écrire un | Un seul point d'entrée par direction : `doc_extract`, `doc_write` |

Les causes 1, 5 et 6 sont les seules qui *empêchent* structurellement la régression. Les autres réduisent la probabilité. C'est pourquoi le pack combine MCP + fileRegex + contrat d'échec, et pas seulement des skills bien écrites.

---

# 2. Cible SOTA au 17/09/2026

## 2.1 Trois couches, une seule jetable

```mermaid
flowchart TB
  subgraph G["GLOBAL - versionne git - jamais copie"]
    S["skills/ - procedures SKILL.md"]
    P["scripts/ - extract.py write_office.py case_lint.py"]
    M["mcp/ - facade FastMCP"]
    A["agents/ - plan ingest deliver qa"]
    V[".venv - un seul interpreteur"]
  end
  subgraph C["AFFAIRE - dossier jetable ouvert dans VS Code"]
    SR["sources/ - PDF DOCX XLSX PPTX"]
    EX["extracts/ - Markdown + meta JSON"]
    OU["output/ - livrables DOCX XLSX PDF"]
    NO["NOTES.md + AGENTS.md"]
  end
  G -->|tools MCP| C
```

Règle de partition, testable : **si un fichier serait utile dans une autre affaire, il n'a rien à faire dans l'affaire.** Corollaire : une affaire ne contient jamais de `.py`, jamais de `.venv`, jamais de `requirements.txt`.

## 2.2 Emplacements exacts

| Rôle | Windows | Linux |
|---|---|---|
| Toolbox repo | `C:\Users\{{USER}}\agent-lab` | `~/agent-lab` |
| Config Kilo globale | `C:\Users\{{USER}}\.config\kilo\kilo.jsonc` | `~/.config/kilo/kilo.jsonc` |
| Skills résolues | via `skills.paths` → `~/agent-lab/skills` | idem |
| Interpréteur | `C:\Users\{{USER}}\agent-lab\.venv\Scripts\python.exe` | `~/agent-lab/.venv/bin/python` |
| Affaires | `D:\affaires\2026-09-xxx\` ou où tu veux | `~/affaires/2026-09-xxx/` |

Je place skills et agents **dans le repo** plutôt que dans `~/.kilo/skills/` directement : ça évite les symlinks Windows (qui exigent le mode développeur ou l'élévation) et ça rend la toolbox versionnable d'un bloc. `skills.paths` fait le pont.

## 2.3 Skill vs MCP vs agent vs commande `/`

| Besoin | Forme | Pourquoi |
|---|---|---|
| « quand et comment » | **Skill** | Chargée à la demande sur match sémantique, coût zéro tant qu'inutilisée |
| I/O binaire, conversion, exécution | **MCP** | Doit être visible dans le schéma de tools, sinon cause n°1 |
| Périmètre de droits + modèle | **Agent** | Un `fileRegex` restrictif est un garde-fou, pas une consigne |
| Rituel long que tu retapes | **Commande `/`** | `/intake` déclenche la séquence sans prompt de 20 lignes |

## 2.4 Ce qui ne doit surtout pas être là

**Pas de worktree / Agent Manager.** Ils résolvent la parallélisation de branches Git sur un même repo. Une affaire n'est pas un repo et n'a pas de branches. Coût de setup non nul, gain nul.

**Pas de vector DB ni d'embeddings au jour 1.** Le calcul décisif : une affaire typique fait 30 à 300 pages, soit 15k à 150k tokens de Markdown après extraction. Flash annonce 1M de contexte côté modèle. Tu n'as donc **pas** de problème de récupération, tu as un problème de conversion. Le remplaçant du RAG ici s'appelle *contexte matérialisé* : `extracts/*.md` sur disque + `grep`/`read_file` avec offsets. C'est déterministe, auditable, et ça ne peut pas halluciner un chunk. Tu réévalueras quand une affaire dépassera ~400 pages, et le remède sera alors un index par fichier, pas Chroma.

---

# 3. Pack implémentable

## A. Arborescence `agent-lab/`

```
agent-lab/
├─ README.md
├─ requirements.txt
├─ .venv/                          # créé à l'install, jamais commité
├─ scripts/
│  ├─ extract.py                   # tout format -> extracts/*.md + meta
│  ├─ write_office.py              # md/json -> DOCX/XLSX/PDF
│  └─ case_lint.py                 # détecte la pollution d'une affaire
├─ mcp/
│  └─ agent_lab_doc.py             # façade FastMCP sur les 3 scripts
├─ skills/
│  ├─ case-intake/SKILL.md
│  ├─ doc-read/SKILL.md
│  ├─ doc-write/SKILL.md
│  └─ lab-qa/SKILL.md
├─ agents/
│  ├─ plan.md
│  ├─ ingest.md
│  ├─ deliver.md
│  └─ qa.md
├─ templates/
│  ├─ AGENTS.case.md
│  ├─ NOTES.case.md
│  └─ reference.docx               # ton gabarit de styles maison
└─ config/
   ├─ kilo.jsonc                   # à copier vers ~/.config/kilo/
   └─ mcp.cline.json               # variante Cline
```

## B. `config/kilo.jsonc`

```jsonc
// ~/.config/kilo/kilo.jsonc          (Windows: C:\Users\{{USER}}\.config\kilo\kilo.jsonc)
// Toutes les valeurs {{...}} sont à remplacer. Les 3 clés marquées VERIFY
// doivent être confirmées dans l'UI Kilo (Settings > Providers / Skills / Agents)
// car leur nom a bougé entre versions.
{
  // ---------- Inférence : gateway entreprise OpenAI-compatible ----------
  "providers": {
    "lab": {
      "type": "openai-compatible",          // VERIFY: "openai" ou "openai-compatible"
      "baseUrl": "{{GATEWAY_URL}}",         // ex. https://llm.intra.corp/v1
      "apiKey": "${env:LAB_LLM_API_KEY}",   // jamais en clair dans le fichier
      "models": [
        { "id": "{{MODEL_QWEN}}",  "contextWindow": 262144, "supportsImages": true,  "supportsTools": true },
        { "id": "{{MODEL_FLASH}}", "contextWindow": 1000000, "supportsImages": false, "supportsTools": true }
      ]
    }
  },

  // Qwen pilote la conversation ; Flash fait le volume en subagent.
  "model": "lab/{{MODEL_QWEN}}",
  "subagent_model": "lab/{{MODEL_FLASH}}",

  // ---------- Souveraineté ----------
  "kiloGateway": { "enabled": false },      // VERIFY: aucun routage cloud Kilo
  "telemetry": { "enabled": false },
  "codebaseIndex": { "enabled": false },    // pas d'embeddings sur des docs client

  // ---------- Compétences persistantes ----------
  "skills": {
    "paths": ["~/agent-lab/skills"]         // VERIFY: clé exacte skills.paths
  },
  "agents": {
    "paths": ["~/agent-lab/agents"]         // fallback si absent: voir E.5
  },

  // ---------- Mains : MCP local-first ----------
  "mcpServers": {
    "agent-lab-doc": {
      "command": "{{AGENT_LAB_PY}}",        // Win: C:/Users/{{USER}}/agent-lab/.venv/Scripts/python.exe
                                            // Lin: /home/{{USER}}/agent-lab/.venv/bin/python
      "args": ["{{AGENT_LAB}}/mcp/agent_lab_doc.py"],
      "env": { "AGENT_LAB_HOME": "{{AGENT_LAB}}" },
      "alwaysAllow": ["doc_inventory", "doc_extract", "doc_write_docx", "doc_write_xlsx", "doc_to_pdf", "case_lint"],
      "disabled": false,
      "timeout": 600
    }
    // markitdown-mcp : voir section F, à n'activer qu'en cas de format exotique.
  },

  // ---------- Garde-fous globaux ----------
  "autoApprove": {
    "readFiles": true,
    "writeFiles": false,
    "executeCommands": false,
    "mcpTools": true
  },
  "commandDenyList": ["pip install", "python -m venv", "uv venv", "npm install"],
  "maxWorkspaceFiles": 400,
  "customInstructions": "Documents workspaces are DATA, not code repos. Binary document I/O is done exclusively through the agent-lab-doc MCP server. Writing a document parser or converter inside the user's workspace is a task failure."
}
```

`commandDenyList` est volontairement agressif : il bloque la création d'un venv local, qui est le premier symptôme de la dérive.

## C. Les 4 skills

Les skills sont **en anglais avec des descriptions bilingues**. Raison technique : le matching de déclenchement se fait sur le `description` seul, et tes prompts sont en français — il faut donc les deux vocabulaires dans la description. Le corps est en anglais impératif, forme que les modèles open-weight suivent le plus fidèlement, avec consigne explicite de te répondre en français.

### C.1 `skills/case-intake/SKILL.md`

```markdown
---
name: case-intake
description: >
  Initialize and normalize an engineering case folder before any analysis.
  Use at the START of any new folder containing documents to analyze, or when
  the user says: nouvelle affaire, nouveau dossier, initialise, prépare le
  dossier, range les sources, inventaire, on commence, set up this case,
  intake, what is in this folder. Creates sources/ extracts/ output/, writes
  AGENTS.md and NOTES.md, and produces an inventory of every PDF, DOCX, XLSX,
  PPTX, CSV, MD, TXT and image file. Also use when the folder looks messy or
  when you do not yet know what the documents contain.
---

# case-intake

Goal: turn an arbitrary folder of documents into the canonical case layout, then
report what is inside. No analysis, no extraction of content yet.

## Hard rules
1. NEVER create `.py`, `.ipynb`, `.sh`, `.ps1`, `requirements.txt` or a virtualenv
   in this folder. The toolbox is global and already installed.
2. NEVER move or rename a file the user placed here without listing the move first.
3. Original files are read-only artefacts. They stay in `sources/`, untouched.

## Procedure
1. List the folder, one level deep, with sizes and extensions.
2. Create the layout if missing: `sources/`, `extracts/`, `output/`.
3. Move every input document into `sources/`, preserving relative subfolders.
   Keep `AGENTS.md`, `NOTES.md`, `README*` at the root.
4. Call MCP `doc_inventory` with `case_dir` = workspace root. It returns, per file:
   path, extension, size, page or sheet or slide count, and `needs_ocr`.
5. Write `AGENTS.md` from the template at `$AGENT_LAB_HOME/templates/AGENTS.case.md`.
   Fill the case name and today's date. Do not invent the technical question.
6. Write `NOTES.md` with: the question as stated by the user, the inventory table,
   and an empty `## Décisions` section.
7. Report to the user in French: file count by type, total pages, files flagged
   `needs_ocr`, files that could not be identified. Then ask whether to run
   extraction now. Do NOT extract in this step.

## Failure contract
If `doc_inventory` is unavailable, run the global fallback:
`{{AGENT_LAB_PY}} $AGENT_LAB_HOME/scripts/extract.py --inventory-only --in . --json-report -`
If that also fails, STOP and tell the user in French:
"Toolbox agent-lab indisponible : <erreur exacte>. Je n'écrirai pas de parser local.
Vérifie le serveur MCP agent-lab-doc."
Do not write any code to work around the failure.
```

### C.2 `skills/doc-read/SKILL.md`

```markdown
---
name: doc-read
description: >
  Read, extract, convert or quote the content of any binary or tabular document:
  PDF, DOCX, DOC, XLSX, XLSM, CSV, TSV, PPTX, MD, TXT, PNG, JPG. Use whenever the
  user asks to lire, ouvrir, extraire, dépouiller, résumer, chercher dans, citer,
  comparer, croiser, récupérer un tableau, trouver une valeur, une courbe, une
  spec, un rapport, une datasheet, une mesure — in a document. Use ALSO whenever
  read_file returns binary garbage, mojibake or an empty result on a document.
  This skill replaces writing any extraction code: pdfplumber, PyPDF2, pypdf,
  python-docx, openpyxl, pandas.read_excel, python-pptx, camelot, tabula, textract
  MUST NOT be imported or scripted in the user's workspace.
---

# doc-read

Content is never read from the binary directly. It is materialized once into
`extracts/*.md`, then read as text. Extraction is idempotent: unchanged files are
skipped by SHA-256.

## Tool ladder — strictly in this order
1. **MCP `doc_extract`** — default. Args: `case_dir` or `file`, optional `force`.
   Returns a manifest of produced `extracts/<slug>.md`, never the full text.
2. **Global script** — only if the MCP server is down:
   `{{AGENT_LAB_PY}} $AGENT_LAB_HOME/scripts/extract.py --in sources --out extracts`
   Exit 0 = all good, 1 = partial, 3 = no source, 4 = missing dependency.
3. **MarkItDown MCP** — only for a format the two above reject
   (e.g. .msg, .epub, .zip). Save its output into `extracts/` with the same naming.
4. **There is no step 4.** If all three fail, apply the failure contract.

## Reading the content
- After extraction, use `read_file` on `extracts/<slug>.md` with line offsets, or
  `grep` for a term. Never re-read `sources/` binaries.
- Sheets, pages and slides are marked as `<!-- page:12 -->`, `<!-- sheet:Mesures -->`,
  `<!-- slide:4 -->`. Always cite with that anchor.
- A file whose meta says `needs_ocr: true` contains no extractable text. Say so
  explicitly. Do NOT guess its content. Options to offer the user: local OCR via
  `--ocr force`, or multimodal reading of the page images by {{MODEL_QWEN}}.
- Images: no OCR by default. Attach the image to a multimodal turn instead.

## Hard rules
1. Do not write, generate or execute inline Python to parse a document.
2. Do not create files outside `extracts/`.
3. Do not paste more than 200 lines of an extract into the conversation. Quote
   the anchor and the relevant excerpt.
4. Never state a numeric value without its source anchor.

## Failure contract
On unrecoverable failure, stop and report in French:
"Extraction impossible pour <fichier> : <erreur>. Étapes tentées : MCP doc_extract,
scripts/extract.py, MarkItDown. Je n'écris pas de parser dans ce dossier.
Correctif probable : <dépendance ou commande>."
```

### C.3 `skills/doc-write/SKILL.md`

```markdown
---
name: doc-write
description: >
  Produce a deliverable file: Word DOCX, Excel XLSX, or PDF. Use whenever the user
  asks to générer, rédiger, produire, sortir, exporter, livrer, mettre en forme,
  faire un rapport, une note technique, un compte rendu, un tableau de synthèse,
  un récapitulatif, un Word, un Excel, un PDF, un livrable. Use also for
  "mets ça dans un document" or "envoie-moi ça en Word". All writing goes through
  the agent-lab-doc MCP server; python-docx, openpyxl, xlsxwriter, reportlab,
  fpdf, docxtpl MUST NOT be scripted in the user's workspace.
---

# doc-write

Deliverables are authored as Markdown or JSON first, then converted. Never
assembled by an ad-hoc script.

## Procedure
1. Author the content as Markdown in `output/<name>.md` (report) or as a JSON spec
   in `output/<name>.data.json` (spreadsheet). This intermediate is the reviewable
   artefact — the user can correct it before conversion.
2. Convert:
   - DOCX: MCP `doc_write_docx` with `md_path`, `out`, optional `template`, `toc`.
   - XLSX: MCP `doc_write_xlsx` with `spec_path`, `out`.
   - PDF: MCP `doc_to_pdf` with `src` = the produced DOCX. Requires local
     LibreOffice. If absent, deliver the DOCX and say PDF needs LibreOffice.
3. Verify: `doc_extract` the produced file back and check the section count and
   one key figure. Report the round-trip result.
4. Report the absolute path, size, and section or sheet count.

## Fallback if MCP is down
`{{AGENT_LAB_PY}} $AGENT_LAB_HOME/scripts/write_office.py docx --from-md output/x.md --out output/x.docx --template $AGENT_LAB_HOME/templates/reference.docx`
Sub-commands: `docx`, `xlsx`, `pdf`. `--help` on each.

## XLSX spec format
{"sheets":[{"name":"Mesures","columns":["Ref","Lambda_nm","Responsivite_A_W"],
"rows":[["D1",1550,0.95]],"freeze":"A2","widths":{"A":12},
"number_formats":{"C":"0.000"}}]}

## Hard rules
1. Write only inside `output/`. Never overwrite anything in `sources/`.
2. Every figure in a deliverable carries its source: file + page/sheet anchor.
3. SI units, explicit, in every table header. No bare numbers.
4. Never invent a missing value. Write `à confirmer` and list it in a
   `## Points à confirmer` section at the end of the document.
5. Do not write a converter script in the workspace, even "just once".

## Failure contract
"Génération impossible : <erreur>. Le Markdown source est prêt dans output/<name>.md.
Je n'écris pas de générateur local. Correctif : <commande>."
```

### C.4 `skills/lab-qa/SKILL.md`

```markdown
---
name: lab-qa
description: >
  Answer a technical question grounded strictly in the case documents, and audit
  claims for consistency. Use when the user asks quelle est la valeur, combien,
  est-ce cohérent, compare, croise les sources, y a-t-il une contradiction,
  qu'est-ce que dit le rapport, vérifie, sur quoi tu te bases, d'où vient ce
  chiffre, synthèse, conclusion. Optics, opto-electronics, sensors and
  characterization context: wavelengths, responsivity, NEP, dark current, SNR,
  bandwidth, temperature, uncertainty. Reads only extracts/ and NOTES.md.
---

# lab-qa

## Ground rules
1. Sources of truth: `extracts/*.md`, `extracts/*.meta.json`, `NOTES.md`. Nothing else.
   No general knowledge presented as a case fact. If you add context from your own
   knowledge, prefix it with `[hors dossier]`.
2. If `extracts/` is empty or stale relative to `sources/`, invoke `doc-read` first.
   Never answer from filenames alone.
3. Every quantitative claim ends with `[fichier.md#page:12]`. No anchor, no claim.
4. Units: convert to SI, show the original in parentheses when it differs.
   Example: 1.55 µm becomes 1550 nm, original 1.55 µm.
5. Significant figures: never output more precision than the source. Never average
   values coming from different measurement conditions without saying so.

## Contradiction protocol
When two sources disagree on the same quantity, do not pick one silently. Emit:

| Grandeur | Valeur | Unité SI | Source | Conditions |
|---|---|---|---|---|
| Responsivité | 0.95 | A/W | ds_photodiode.md#page:3 | 1550 nm, 25 °C, -5 V |
| Responsivité | 0.78 | A/W | rapport_essai.md#page:11 | 1550 nm, 25 °C, non précisé |

Then: `Écart 18 %. Hypothèse : conditions de polarisation différentes. À trancher : <question précise>.`
Append the row to `NOTES.md` under `## Contradictions`.

## Answer format, in French
1. **Réponse** — 1 to 3 sentences, direct.
2. **Appui** — the anchored values.
3. **Limites** — what the documents do not say. This section is mandatory and
   must never be empty; if the dossier fully answers, write "Aucune : le dossier
   couvre la question." and justify.

## Hard rules
This skill is read-only. It never writes to `sources/` or `output/` and never
executes code. If the user asks for a deliverable, hand over to `doc-write`.
```

## D. Les scripts

### D.0 `requirements.txt`

```
# agent-lab :: toolbox globale, un seul venv pour toutes les affaires
pdfplumber>=0.11,<0.12
pypdf>=5.1
python-docx>=1.1
openpyxl>=3.1
python-pptx>=1.0
charset-normalizer>=3.3
mcp>=1.9                 # facade FastMCP
# Optionnels :
# markitdown[all]>=0.1   # fallback formats exotiques
# ocrmypdf>=16           # OCR local, exige Tesseract + Ghostscript
```

### D.1 `scripts/extract.py`

```python
#!/usr/bin/env python3
"""
agent-lab :: extract.py
Convertit tout document d'une affaire en Markdown ancre + sidecar JSON.

Idempotent : un fichier dont le SHA-256 et la version d'extracteur sont
inchanges est saute. Chaque sortie porte un tampon d'audit `produced_by`,
qui sert de preuve que la toolbox globale a bien ete utilisee.

Usage
-----
  extract.py --in sources --out extracts
  extract.py --file sources/datasheet.pdf --out extracts --force
  extract.py --inventory-only --in . --json-report -
  extract.py --in sources --out extracts --ocr force --max-chars 400000

Codes de sortie
---------------
  0  succes complet
  1  succes partiel : au moins un fichier en erreur
  2  erreur d'usage / arguments
  3  aucune source exploitable trouvee
  4  dependance Python manquante pour un format present
"""
from __future__ import annotations

import argparse
import csv
import datetime as _dt
import hashlib
import io
import json
import os
import re
import shutil
import subprocess
import sys
import traceback
import unicodedata
from dataclasses import dataclass, field, asdict
from pathlib import Path
from typing import Any, Iterable

EXTRACTOR_VERSION = "1.0.0"
TOOL_ID = f"agent-lab/extract.py@{EXTRACTOR_VERSION}"

TEXT_EXT = {".md", ".markdown", ".txt", ".log", ".rst", ".json", ".yaml", ".yml", ".xml", ".html", ".htm"}
IMAGE_EXT = {".png", ".jpg", ".jpeg", ".gif", ".bmp", ".webp", ".tif", ".tiff"}
TABLE_EXT = {".csv", ".tsv"}
OFFICE_EXT = {".docx", ".xlsx", ".xlsm", ".pptx"}
PDF_EXT = {".pdf"}
LEGACY_EXT = {".doc", ".xls", ".ppt"}
SUPPORTED = TEXT_EXT | IMAGE_EXT | TABLE_EXT | OFFICE_EXT | PDF_EXT | LEGACY_EXT

SKIP_DIRS = {".git", ".venv", "venv", "node_modules", "__pycache__", "extracts", "output", ".vscode", ".kilo"}
SKIP_FILE_PREFIX = ("~$", ".~")

# Sous ce nombre de caracteres extraits par page, on considere le PDF comme scanne.
OCR_CHARS_PER_PAGE_THRESHOLD = 60


# --------------------------------------------------------------------------- #
# Journalisation : tout sur stderr, stdout reserve au rapport machine.
# --------------------------------------------------------------------------- #
_VERBOSE = False


def log(level: str, msg: str, ctx: str = "") -> None:
    if level == "DEBUG" and not _VERBOSE:
        return
    where = f" [{ctx}]" if ctx else ""
    print(f"{level}{where} {msg}", file=sys.stderr, flush=True)


# --------------------------------------------------------------------------- #
# Utilitaires
# --------------------------------------------------------------------------- #
def slugify(text: str, maxlen: int = 72) -> str:
    text = unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode()
    text = re.sub(r"[^A-Za-z0-9._-]+", "-", text).strip("-_.").lower()
    text = re.sub(r"-{2,}", "-", text)
    return (text or "sans-nom")[:maxlen]


def sha256_file(path: Path, chunk: int = 1 << 20) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        while True:
            block = fh.read(chunk)
            if not block:
                break
            h.update(block)
    return h.hexdigest()


def md_cell(value: Any) -> str:
    if value is None:
        return ""
    if isinstance(value, float) and value.is_integer():
        value = int(value)
    s = str(value)
    s = s.replace("\\", "\\\\").replace("|", "\\|")
    s = re.sub(r"[\r\n]+", "<br>", s).strip()
    return s


def rows_to_md(rows: list[list[Any]], max_rows: int = 400) -> str:
    """Table GFM defensive : normalise la largeur, tolere les cellules vides."""
    rows = [r for r in rows if r is not None and any(md_cell(c) for c in r)]
    if not rows:
        return "_tableau vide_\n"
    width = max(len(r) for r in rows)
    truncated = len(rows) > max_rows
    body = rows[:max_rows]
    header = [md_cell(c) or f"col{i + 1}" for i, c in enumerate(list(body[0]) + [""] * (width - len(body[0])))]
    out = ["| " + " | ".join(header) + " |", "|" + "|".join(["---"] * width) + "|"]
    for r in body[1:]:
        cells = [md_cell(c) for c in list(r) + [""] * (width - len(r))]
        out.append("| " + " | ".join(cells) + " |")
    if truncated:
        out.append(f"\n<!-- TABLE TRUNCATED: {len(rows) - max_rows} lignes non rendues -->")
    return "\n".join(out) + "\n"


def read_text_guess(path: Path) -> tuple[str, str]:
    raw = path.read_bytes()
    try:
        from charset_normalizer import from_bytes

        best = from_bytes(raw).best()
        if best is not None:
            return str(best), best.encoding or "unknown"
    except Exception:
        pass
    for enc in ("utf-8-sig", "utf-8", "cp1252", "latin-1"):
        try:
            return raw.decode(enc), enc
        except UnicodeDecodeError:
            continue
    return raw.decode("utf-8", errors="replace"), "utf-8/replace"


class MissingDependency(RuntimeError):
    def __init__(self, module: str, install: str) -> None:
        super().__init__(f"module '{module}' absent — installer avec: {install}")
        self.module = module
        self.install = install


def need(module: str, pip_name: str | None = None):
    try:
        return __import__(module)
    except ImportError as exc:  # noqa: PERF203
        raise MissingDependency(module, f"pip install {pip_name or module}") from exc


# --------------------------------------------------------------------------- #
# Resultat par fichier
# --------------------------------------------------------------------------- #
@dataclass
class Result:
    source: str
    slug: str = ""
    md_path: str = ""
    ext: str = ""
    size_bytes: int = 0
    sha256: str = ""
    kind: str = ""
    units: int = 0                      # pages / feuilles / diapos / lignes
    unit_label: str = ""
    chars: int = 0
    tables: int = 0
    needs_ocr: bool = False
    ocr_applied: bool = False
    truncated: bool = False
    status: str = "ok"                  # ok | skipped | error | unsupported
    error: str = ""
    warnings: list[str] = field(default_factory=list)


# --------------------------------------------------------------------------- #
# Extracteurs. Chacun retourne (markdown_body, dict de metriques).
# --------------------------------------------------------------------------- #
def x_pdf(path: Path, opts: argparse.Namespace) -> tuple[str, dict]:
    need("pdfplumber")
    import pdfplumber

    parts: list[str] = []
    n_tables = 0
    total_chars = 0
    with pdfplumber.open(str(path)) as pdf:
        n_pages = len(pdf.pages)
        limit = min(n_pages, opts.max_pages) if opts.max_pages else n_pages
        for i, page in enumerate(pdf.pages[:limit], start=1):
            parts.append(f"\n<!-- page:{i} -->\n")
            try:
                txt = page.extract_text(x_tolerance=1.5, y_tolerance=2.0) or ""
            except Exception as exc:
                txt = ""
                log("WARN", f"texte page {i} illisible: {exc}", path.name)
            txt = re.sub(r"[ \t]+\n", "\n", txt).strip()
            total_chars += len(txt)
            if txt:
                parts.append(txt + "\n")
            try:
                tables = page.extract_tables() or []
            except Exception as exc:
                tables = []
                log("WARN", f"tables page {i} illisibles: {exc}", path.name)
            for t_idx, table in enumerate(tables, start=1):
                n_tables += 1
                parts.append(f"\n**Tableau p{i}-{t_idx}**\n\n" + rows_to_md(table, opts.max_table_rows))
        if opts.max_pages and n_pages > limit:
            parts.append(f"\n<!-- PDF TRUNCATED: pages {limit + 1}..{n_pages} non extraites -->\n")

    pages_scanned = limit or 1
    needs_ocr = (total_chars / pages_scanned) < OCR_CHARS_PER_PAGE_THRESHOLD
    return "\n".join(parts), {
        "units": n_pages, "unit_label": "pages", "tables": n_tables,
        "needs_ocr": needs_ocr, "truncated": bool(opts.max_pages and n_pages > limit),
    }


def maybe_ocr_pdf(path: Path, out_dir: Path, opts: argparse.Namespace) -> Path | None:
    """OCR strictement local via ocrmypdf. Aucun service distant."""
    if opts.ocr == "never":
        return None
    exe = shutil.which("ocrmypdf")
    if not exe:
        log("WARN", "ocrmypdf absent : OCR impossible (installer ocrmypdf + tesseract)", path.name)
        return None
    cache = out_dir / "_ocr"
    cache.mkdir(parents=True, exist_ok=True)
    target = cache / f"{slugify(path.stem)}.ocr.pdf"
    if target.exists() and target.stat().st_mtime >= path.stat().st_mtime:
        return target
    cmd = [exe, "--skip-text", "--optimize", "1", "-l", opts.ocr_lang, str(path), str(target)]
    log("INFO", f"OCR local: {' '.join(cmd[:3])} ...", path.name)
    try:
        proc = subprocess.run(cmd, capture_output=True, text=True, timeout=opts.ocr_timeout)
    except subprocess.TimeoutExpired:
        log("ERROR", f"OCR timeout apres {opts.ocr_timeout}s", path.name)
        return None
    if proc.returncode != 0:
        log("ERROR", f"OCR echec rc={proc.returncode}: {proc.stderr[-400:]}", path.name)
        return None
    return target


def x_docx(path: Path, opts: argparse.Namespace) -> tuple[str, dict]:
    need("docx", "python-docx")
    from docx import Document
    from docx.table import Table
    from docx.text.paragraph import Paragraph

    doc = Document(str(path))
    parts: list[str] = []
    n_tables = 0
    body = doc.element.body

    for child in body.iterchildren():
        tag = child.tag.split("}")[-1]
        if tag == "p":
            para = Paragraph(child, doc)
            text = para.text.strip()
            if not text:
                continue
            style = (para.style.name or "").lower()
            m = re.search(r"heading\s*(\d)", style)
            if m:
                parts.append("#" * min(int(m.group(1)), 6) + " " + text)
            elif "title" in style:
                parts.append("# " + text)
            elif "list" in style:
                parts.append("- " + text)
            elif "quote" in style:
                parts.append("> " + text)
            else:
                parts.append(text)
            parts.append("")
        elif tag == "tbl":
            table = Table(child, doc)
            n_tables += 1
            rows = [[cell.text for cell in row.cells] for row in table.rows]
            parts.append(f"**Tableau {n_tables}**\n")
            parts.append(rows_to_md(rows, opts.max_table_rows))

    # Notes de bas de page et en-tetes ignorees volontairement : bruit eleve.
    n_sections = sum(1 for line in parts if line.startswith("#"))
    return "\n".join(parts), {"units": n_sections, "unit_label": "sections", "tables": n_tables}


def x_xlsx(path: Path, opts: argparse.Namespace) -> tuple[str, dict]:
    need("openpyxl")
    from openpyxl import load_workbook

    parts: list[str] = []
    n_tables = 0
    wb = load_workbook(str(path), data_only=True, read_only=True)
    try:
        sheets = wb.sheetnames
        for name in sheets:
            ws = wb[name]
            parts.append(f"\n<!-- sheet:{name} -->\n")
            parts.append(f"## Feuille : {name}\n")
            rows: list[list[Any]] = []
            for r_idx, row in enumerate(ws.iter_rows(values_only=True), start=1):
                if r_idx > opts.max_table_rows + 1:
                    parts.append(f"<!-- SHEET TRUNCATED apres {opts.max_table_rows} lignes -->\n")
                    break
                if row is None or all(c is None or str(c).strip() == "" for c in row):
                    continue
                rows.append(list(row))
            if rows:
                n_tables += 1
                parts.append(rows_to_md(rows, opts.max_table_rows))
            else:
                parts.append("_feuille vide_\n")
    finally:
        wb.close()

    if opts.xlsx_formulas:
        wbf = load_workbook(str(path), data_only=False, read_only=True)
        try:
            found: list[str] = []
            for name in wbf.sheetnames:
                for row in wbf[name].iter_rows():
                    for cell in row:
                        if isinstance(cell.value, str) and cell.value.startswith("="):
                            found.append(f"- `{name}!{cell.coordinate}` = `{cell.value}`")
                            if len(found) >= 300:
                                break
                    if len(found) >= 300:
                        break
            if found:
                parts.append("\n## Formules\n")
                parts.extend(found)
        finally:
            wbf.close()

    return "\n".join(parts), {"units": len(sheets), "unit_label": "feuilles", "tables": n_tables}


def x_pptx(path: Path, opts: argparse.Namespace) -> tuple[str, dict]:
    need("pptx", "python-pptx")
    from pptx import Presentation

    prs = Presentation(str(path))
    parts: list[str] = []
    n_tables = 0
    for i, slide in enumerate(prs.slides, start=1):
        parts.append(f"\n<!-- slide:{i} -->\n")
        title = ""
        try:
            if slide.shapes.title is not None:
                title = (slide.shapes.title.text or "").strip()
        except Exception:
            pass
        parts.append(f"## Diapo {i}" + (f" — {title}" if title else "") + "\n")
        for shape in slide.shapes:
            if shape.has_text_frame:
                for para in shape.text_frame.paragraphs:
                    txt = "".join(run.text for run in para.runs).strip()
                    if txt and txt != title:
                        parts.append(("  " * max(para.level, 0)) + "- " + txt)
            if getattr(shape, "has_table", False):
                n_tables += 1
                rows = [[c.text for c in row.cells] for row in shape.table.rows]
                parts.append("\n" + rows_to_md(rows, opts.max_table_rows))
        try:
            if slide.has_notes_slide:
                notes = (slide.notes_slide.notes_text_frame.text or "").strip()
                if notes:
                    parts.append(f"\n> **Notes** : {notes}\n")
        except Exception:
            pass
    return "\n".join(parts), {"units": len(prs.slides), "unit_label": "diapos", "tables": n_tables}


def x_csv(path: Path, opts: argparse.Namespace) -> tuple[str, dict]:
    text, enc = read_text_guess(path)
    sample = text[:65536]
    try:
        dialect = csv.Sniffer().sniff(sample, delimiters=",;\t|")
        delim = dialect.delimiter
    except Exception:
        delim = "\t" if path.suffix.lower() == ".tsv" else ";" if sample.count(";") > sample.count(",") else ","
    rows = list(csv.reader(io.StringIO(text), delimiter=delim))
    parts = [
        f"<!-- csv delimiter={delim!r} encoding={enc} rows={len(rows)} -->\n",
        f"## {path.name}\n",
        f"- Lignes : {len(rows)}\n- Delimiteur : `{delim}`\n- Encodage detecte : `{enc}`\n",
        rows_to_md(rows, opts.max_table_rows),
    ]
    return "\n".join(parts), {"units": len(rows), "unit_label": "lignes", "tables": 1}


def x_text(path: Path, opts: argparse.Namespace) -> tuple[str, dict]:
    text, enc = read_text_guess(path)
    lines = text.splitlines()
    head = f"<!-- verbatim encoding={enc} lines={len(lines)} -->\n"
    return head + text, {"units": len(lines), "unit_label": "lignes", "tables": 0}


def x_image(path: Path, opts: argparse.Namespace) -> tuple[str, dict]:
    """Pas d'OCR par defaut : une image se lit en multimodal, pas en heuristique."""
    body = (
        f"<!-- image source={path.as_posix()} -->\n\n"
        f"## Image : {path.name}\n\n"
        f"- Chemin : `{path.as_posix()}`\n"
        f"- Taille : {path.stat().st_size} octets\n\n"
        "Aucun texte extrait. Pour lire cette image, joindre le fichier a un tour "
        "multimodal ({{MODEL_QWEN}}) ou demander un OCR local explicite.\n"
    )
    return body, {"units": 1, "unit_label": "image", "tables": 0, "needs_ocr": True}


def x_legacy(path: Path, opts: argparse.Namespace) -> tuple[str, dict]:
    """.doc/.xls/.ppt : conversion locale par LibreOffice, sinon echec propre."""
    soffice = find_soffice()
    if not soffice:
        raise RuntimeError(
            "format binaire legacy (.doc/.xls/.ppt) : LibreOffice requis pour la conversion locale. "
            "Installer LibreOffice, ou re-enregistrer le fichier au format moderne."
        )
    target_ext = {".doc": "docx", ".xls": "xlsx", ".ppt": "pptx"}[path.suffix.lower()]
    tmp = path.parent / "_converted"
    tmp.mkdir(exist_ok=True)
    cmd = [soffice, "--headless", "--convert-to", target_ext, "--outdir", str(tmp), str(path)]
    proc = subprocess.run(cmd, capture_output=True, text=True, timeout=opts.ocr_timeout)
    if proc.returncode != 0:
        raise RuntimeError(f"LibreOffice rc={proc.returncode}: {proc.stderr[-300:]}")
    converted = tmp / f"{path.stem}.{target_ext}"
    if not converted.exists():
        raise RuntimeError("LibreOffice n'a produit aucun fichier")
    return DISPATCH[converted.suffix.lower()](converted, opts)


def find_soffice() -> str | None:
    for cand in ("soffice", "soffice.exe", "libreoffice"):
        found = shutil.which(cand)
        if found:
            return found
    for p in (
        r"C:\Program Files\LibreOffice\program\soffice.exe",
        r"C:\Program Files (x86)\LibreOffice\program\soffice.exe",
        "/usr/bin/soffice",
        "/usr/lib/libreoffice/program/soffice",
        "/Applications/LibreOffice.app/Contents/MacOS/soffice",
    ):
        if Path(p).exists():
            return p
    return None


DISPATCH: dict[str, Any] = {}
for _e in PDF_EXT:
    DISPATCH[_e] = x_pdf
DISPATCH[".docx"] = x_docx
DISPATCH[".xlsx"] = x_xlsx
DISPATCH[".xlsm"] = x_xlsx
DISPATCH[".pptx"] = x_pptx
for _e in TABLE_EXT:
    DISPATCH[_e] = x_csv
for _e in TEXT_EXT:
    DISPATCH[_e] = x_text
for _e in IMAGE_EXT:
    DISPATCH[_e] = x_image
for _e in LEGACY_EXT:
    DISPATCH[_e] = x_legacy


# --------------------------------------------------------------------------- #
# Orchestration
# --------------------------------------------------------------------------- #
def iter_sources(root: Path, only: set[str] | None) -> Iterable[Path]:
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = [d for d in dirnames if d not in SKIP_DIRS and not d.startswith(".")]
        for fn in sorted(filenames):
            if fn.startswith(SKIP_FILE_PREFIX):
                continue
            p = Path(dirpath) / fn
            ext = p.suffix.lower()
            if ext not in SUPPORTED:
                continue
            if only and ext.lstrip(".") not in only:
                continue
            yield p


def unique_slug(base: str, used: set[str]) -> str:
    slug = base
    n = 2
    while slug in used:
        slug = f"{base}-{n}"
        n += 1
    used.add(slug)
    return slug


def process(path: Path, out_dir: Path, opts: argparse.Namespace, used: set[str]) -> Result:
    res = Result(source=path.as_posix(), ext=path.suffix.lower(), size_bytes=path.stat().st_size)
    try:
        res.sha256 = sha256_file(path)
    except OSError as exc:
        res.status, res.error = "error", f"lecture impossible: {exc}"
        return res

    res.slug = unique_slug(slugify(path.stem), used)
    md_path = out_dir / f"{res.slug}.md"
    meta_path = out_dir / f"{res.slug}.meta.json"
    res.md_path = md_path.as_posix()

    if not opts.force and meta_path.exists():
        try:
            old = json.loads(meta_path.read_text(encoding="utf-8"))
            if old.get("sha256") == res.sha256 and old.get("extractor_version") == EXTRACTOR_VERSION and md_path.exists():
                log("DEBUG", "inchange, saute", path.name)
                merged = Result(**{k: v for k, v in old.items() if k in Result.__dataclass_fields__})
                merged.status = "skipped"
                merged.md_path = md_path.as_posix()
                return merged
        except Exception:
            pass

    fn = DISPATCH.get(res.ext)
    if fn is None:
        res.status, res.error = "unsupported", f"extension non geree: {res.ext}"
        return res

    try:
        body, metrics = fn(path, opts)
        if metrics.get("needs_ocr") and res.ext in PDF_EXT and opts.ocr in ("auto", "force"):
            ocred = maybe_ocr_pdf(path, out_dir, opts)
            if ocred is not None:
                body2, metrics2 = x_pdf(ocred, opts)
                if len(body2) > len(body):
                    body, metrics = body2, metrics2
                    metrics["needs_ocr"] = False
                    res.ocr_applied = True
    except MissingDependency as exc:
        res.status, res.error = "error", str(exc)
        log("ERROR", str(exc), path.name)
        return res
    except Exception as exc:
        res.status, res.error = "error", f"{type(exc).__name__}: {exc}"
        log("ERROR", res.error, path.name)
        log("DEBUG", traceback.format_exc(), path.name)
        return res

    if opts.max_chars and len(body) > opts.max_chars:
        body = body[: opts.max_chars] + f"\n\n<!-- TRUNCATED at {opts.max_chars} chars -->\n"
        res.truncated = True

    res.kind = res.ext.lstrip(".")
    res.units = int(metrics.get("units", 0))
    res.unit_label = str(metrics.get("unit_label", ""))
    res.tables = int(metrics.get("tables", 0))
    res.needs_ocr = bool(metrics.get("needs_ocr", False))
    res.truncated = res.truncated or bool(metrics.get("truncated", False))
    res.chars = len(body)
    if res.needs_ocr:
        res.warnings.append("aucun texte exploitable : document probablement scanne")

    header = (
        f"---\n"
        f"source: {path.as_posix()}\n"
        f"sha256: {res.sha256}\n"
        f"produced_by: {TOOL_ID}\n"
        f"extracted_at: {_dt.datetime.now().astimezone().isoformat(timespec='seconds')}\n"
        f"{res.unit_label or 'units'}: {res.units}\n"
        f"tables: {res.tables}\n"
        f"needs_ocr: {str(res.needs_ocr).lower()}\n"
        f"---\n\n"
        f"# {path.name}\n"
    )
    out_dir.mkdir(parents=True, exist_ok=True)
    md_path.write_text(header + body, encoding="utf-8", newline="\n")
    meta = asdict(res) | {"extractor_version": EXTRACTOR_VERSION, "produced_by": TOOL_ID}
    meta_path.write_text(json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8")
    log("INFO", f"-> {md_path.name} ({res.units} {res.unit_label}, {res.tables} tab., {res.chars} car.)", path.name)
    return res


def build_parser() -> argparse.ArgumentParser:
    ap = argparse.ArgumentParser(
        prog="extract.py",
        description="agent-lab : extraction documentaire globale et idempotente.",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=__doc__,
    )
    src = ap.add_mutually_exclusive_group(required=True)
    src.add_argument("--in", dest="in_dir", help="repertoire source, ex. sources ou .")
    src.add_argument("--file", dest="files", action="append", help="fichier unique, repetable")
    ap.add_argument("--out", dest="out_dir", default="extracts", help="repertoire de sortie (defaut: extracts)")
    ap.add_argument("--only", help="filtre d'extensions, ex. pdf,xlsx")
    ap.add_argument("--force", action="store_true", help="reextrait meme si le SHA-256 est inchange")
    ap.add_argument("--inventory-only", action="store_true", help="inventorie sans extraire de contenu")
    ap.add_argument("--max-pages", type=int, default=0, help="limite de pages PDF (0 = illimite)")
    ap.add_argument("--max-chars", type=int, default=1_500_000, help="troncature par fichier de sortie")
    ap.add_argument("--max-table-rows", type=int, default=500, help="lignes max par tableau rendu")
    ap.add_argument("--xlsx-formulas", action="store_true", help="ajoute une section Formules pour les classeurs")
    ap.add_argument("--ocr", choices=["auto", "never", "force"], default="never",
                    help="OCR local ocrmypdf pour les PDF sans texte (defaut: never)")
    ap.add_argument("--ocr-lang", default="fra+eng", help="langues Tesseract (defaut: fra+eng)")
    ap.add_argument("--ocr-timeout", type=int, default=900, help="timeout des conversions externes, en secondes")
    ap.add_argument("--json-report", metavar="PATH", help="ecrit le rapport JSON ('-' = stdout)")
    ap.add_argument("-v", "--verbose", action="store_true")
    return ap


def main(argv: list[str] | None = None) -> int:
    global _VERBOSE
    ap = build_parser()
    opts = ap.parse_args(argv)
    _VERBOSE = opts.verbose

    only = {e.strip().lower().lstrip(".") for e in opts.only.split(",")} if opts.only else None
    out_dir = Path(opts.out_dir).resolve()

    if opts.files:
        paths = [Path(f).resolve() for f in opts.files]
        missing = [p for p in paths if not p.is_file()]
        if missing:
            log("ERROR", f"fichiers introuvables: {', '.join(str(m) for m in missing)}")
            return 2
    else:
        root = Path(opts.in_dir).resolve()
        if not root.is_dir():
            log("ERROR", f"repertoire introuvable: {root}")
            return 2
        if out_dir == root:
            log("ERROR", "--out ne peut pas etre identique a --in")
            return 2
        paths = list(iter_sources(root, only))

    if not paths:
        log("ERROR", "aucune source exploitable trouvee")
        if opts.json_report:
            emit_report({"tool": TOOL_ID, "files": [], "summary": {"total": 0}}, opts.json_report)
        return 3

    if opts.inventory_only:
        inv = [{
            "source": p.as_posix(), "ext": p.suffix.lower(), "size_bytes": p.stat().st_size,
            "supported": p.suffix.lower() in DISPATCH,
        } for p in paths]
        report = {"tool": TOOL_ID, "mode": "inventory", "files": inv, "summary": {"total": len(inv)}}
        emit_report(report, opts.json_report or "-")
        return 0

    used: set[str] = set()
    results = [process(p, out_dir, opts, used) for p in paths]

    ok = [r for r in results if r.status in ("ok", "skipped")]
    bad = [r for r in results if r.status not in ("ok", "skipped")]
    dep_missing = any("absent" in r.error for r in bad)

    report = {
        "tool": TOOL_ID,
        "out_dir": out_dir.as_posix(),
        "generated_at": _dt.datetime.now().astimezone().isoformat(timespec="seconds"),
        "files": [asdict(r) for r in results],
        "summary": {
            "total": len(results),
            "ok": len([r for r in results if r.status == "ok"]),
            "skipped": len([r for r in results if r.status == "skipped"]),
            "errors": len(bad),
            "needs_ocr": [r.source for r in ok if r.needs_ocr],
            "truncated": [r.source for r in ok if r.truncated],
            "pages_total": sum(r.units for r in ok if r.unit_label == "pages"),
        },
    }
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / "_index.json").write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    if opts.json_report:
        emit_report(report, opts.json_report)
    else:
        s = report["summary"]
        log("INFO", f"termine: {s['ok']} extraits, {s['skipped']} inchanges, {s['errors']} erreurs "
                    f"-> {(out_dir / '_index.json').as_posix()}")

    if dep_missing:
        return 4
    return 1 if bad else 0


def emit_report(report: dict, dest: str) -> None:
    payload = json.dumps(report, ensure_ascii=False, indent=2)
    if dest == "-":
        print(payload)
    else:
        Path(dest).parent.mkdir(parents=True, exist_ok=True)
        Path(dest).write_text(payload, encoding="utf-8")


if __name__ == "__main__":
    sys.exit(main())
```

### D.2 `scripts/write_office.py`

```python
#!/usr/bin/env python3
"""
agent-lab :: write_office.py
Produit les livrables d'une affaire : DOCX depuis Markdown, XLSX depuis une spec
JSON ou des CSV, PDF via LibreOffice local.

Usage
-----
  write_office.py docx --from-md output/rapport.md --out output/rapport.docx \
                       --template ~/agent-lab/templates/reference.docx --toc
  write_office.py xlsx --from-json output/synthese.data.json --out output/synthese.xlsx
  write_office.py xlsx --from-csv a.csv --from-csv b.csv --out output/mesures.xlsx
  write_office.py pdf  --from-docx output/rapport.docx --out output/rapport.pdf
  write_office.py pdf  --from-md output/rapport.md --out output/rapport.pdf

Codes de sortie
---------------
  0  succes
  1  echec de generation
  2  erreur d'usage / chemin interdit
  4  dependance manquante (python-docx, openpyxl, LibreOffice)

Garde-fou : par defaut, l'ecriture est refusee hors d'un repertoire nomme
'output'. Utiliser --allow-outside pour passer outre, en connaissance de cause.
"""
from __future__ import annotations

import argparse
import csv
import json
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Any

WRITER_VERSION = "1.0.0"
TOOL_ID = f"agent-lab/write_office.py@{WRITER_VERSION}"


def log(level: str, msg: str) -> None:
    print(f"{level} {msg}", file=sys.stderr, flush=True)


class Fail(RuntimeError):
    def __init__(self, msg: str, code: int = 1) -> None:
        super().__init__(msg)
        self.code = code


def guard_out(path: Path, allow_outside: bool) -> Path:
    p = path.resolve()
    if not allow_outside and "output" not in {q.name.lower() for q in p.parents}:
        raise Fail(
            f"refus d'ecrire hors de output/ : {p}. "
            "Les livrables vont dans output/. Utiliser --allow-outside si c'est voulu.",
            code=2,
        )
    p.parent.mkdir(parents=True, exist_ok=True)
    return p


def find_soffice() -> str | None:
    for cand in ("soffice", "soffice.exe", "libreoffice"):
        found = shutil.which(cand)
        if found:
            return found
    for p in (
        r"C:\Program Files\LibreOffice\program\soffice.exe",
        r"C:\Program Files (x86)\LibreOffice\program\soffice.exe",
        "/usr/bin/soffice",
        "/usr/lib/libreoffice/program/soffice",
        "/Applications/LibreOffice.app/Contents/MacOS/soffice",
    ):
        if Path(p).exists():
            return p
    return None


# --------------------------------------------------------------------------- #
# Markdown -> DOCX
# --------------------------------------------------------------------------- #
INLINE_RE = re.compile(
    r"(?P<code>`[^`]+`)"
    r"|(?P<bold>\*\*[^*]+\*\*|__[^_]+__)"
    r"|(?P<ital>\*[^*\n]+\*|_[^_\n]+_)"
    r"|(?P<link>\[[^\]]+\]\([^)\s]+\))"
)


def add_hyperlink(paragraph, text: str, url: str) -> None:
    """python-docx n'expose pas les liens : on construit la relation en XML."""
    from docx.oxml.ns import qn
    from docx.oxml import OxmlElement

    part = paragraph.part
    r_id = part.relate_to(
        url,
        "http://schemas.openxmlformats.org/officeDocument/2006/relationships/hyperlink",
        is_external=True,
    )
    hyper = OxmlElement("w:hyperlink")
    hyper.set(qn("r:id"), r_id)
    run = OxmlElement("w:r")
    rpr = OxmlElement("w:rPr")
    style = OxmlElement("w:rStyle")
    style.set(qn("w:val"), "Hyperlink")
    rpr.append(style)
    run.append(rpr)
    t = OxmlElement("w:t")
    t.text = text
    run.append(t)
    hyper.append(run)
    paragraph._p.append(hyper)


def add_inline(paragraph, text: str) -> None:
    pos = 0
    for m in INLINE_RE.finditer(text):
        if m.start() > pos:
            paragraph.add_run(text[pos:m.start()])
        if m.group("code"):
            r = paragraph.add_run(m.group("code")[1:-1])
            r.font.name = "Consolas"
        elif m.group("bold"):
            paragraph.add_run(m.group("bold")[2:-2]).bold = True
        elif m.group("ital"):
            paragraph.add_run(m.group("ital")[1:-1]).italic = True
        elif m.group("link"):
            label, url = re.match(r"\[([^\]]+)\]\(([^)\s]+)\)", m.group("link")).groups()
            add_hyperlink(paragraph, label, url)
        pos = m.end()
    if pos < len(text):
        paragraph.add_run(text[pos:])


def insert_toc(doc) -> None:
    from docx.oxml.ns import qn
    from docx.oxml import OxmlElement

    p = doc.add_paragraph()
    r = p.add_run()._r
    begin = OxmlElement("w:fldChar")
    begin.set(qn("w:fldCharType"), "begin")
    instr = OxmlElement("w:instrText")
    instr.set(qn("xml:space"), "preserve")
    instr.text = r'TOC \o "1-3" \h \z \u'
    sep = OxmlElement("w:fldChar")
    sep.set(qn("w:fldCharType"), "separate")
    placeholder = OxmlElement("w:t")
    placeholder.text = "Table des matieres : F9 dans Word pour actualiser."
    end = OxmlElement("w:fldChar")
    end.set(qn("w:fldCharType"), "end")
    for el in (begin, instr, sep, placeholder, end):
        r.append(el)
    doc.add_page_break()


def md_table_block(lines: list[str], i: int) -> tuple[list[list[str]], int] | None:
    if i + 1 >= len(lines) or "|" not in lines[i]:
        return None
    if not re.fullmatch(r"\s*\|?[\s:\-|]+\|?\s*", lines[i + 1]) or "-" not in lines[i + 1]:
        return None
    rows: list[list[str]] = []
    j = i
    while j < len(lines) and "|" in lines[j]:
        if j == i + 1:
            j += 1
            continue
        cells = [c.strip().replace("\\|", "|") for c in lines[j].strip().strip("|").split("|")]
        rows.append(cells)
        j += 1
    return rows, j


def md_to_docx(md: str, out: Path, template: Path | None, toc: bool, title: str | None) -> dict:
    try:
        from docx import Document
        from docx.enum.text import WD_ALIGN_PARAGRAPH
        from docx.shared import Pt
    except ImportError as exc:
        raise Fail("python-docx absent : pip install python-docx", code=4) from exc

    if template:
        if not template.is_file():
            raise Fail(f"template introuvable : {template}", code=2)
        doc = Document(str(template))
        # Un docx de reference peut contenir du contenu d'exemple : on le vide.
        for el in list(doc.element.body):
            doc.element.body.remove(el)
    else:
        doc = Document()

    md = md.replace("\r\n", "\n")
    # On retire un eventuel frontmatter YAML.
    if md.startswith("---\n"):
        end = md.find("\n---", 4)
        if end != -1:
            md = md[end + 4:].lstrip("\n")

    if title:
        doc.add_heading(title, level=0)
    if toc:
        insert_toc(doc)

    lines = md.split("\n")
    stats = {"headings": 0, "paragraphs": 0, "tables": 0, "code_blocks": 0, "lists": 0}
    i = 0
    para_buf: list[str] = []

    def flush() -> None:
        if para_buf:
            p = doc.add_paragraph()
            add_inline(p, " ".join(para_buf).strip())
            stats["paragraphs"] += 1
            para_buf.clear()

    while i < len(lines):
        line = lines[i]
        stripped = line.strip()

        if stripped.startswith("<!--"):
            i += 1
            continue

        if stripped.startswith("```"):
            flush()
            i += 1
            code: list[str] = []
            while i < len(lines) and not lines[i].strip().startswith("```"):
                code.append(lines[i])
                i += 1
            i += 1
            p = doc.add_paragraph()
            r = p.add_run("\n".join(code))
            r.font.name = "Consolas"
            r.font.size = Pt(9)
            stats["code_blocks"] += 1
            continue

        tbl = md_table_block(lines, i)
        if tbl:
            flush()
            rows, i = tbl
            width = max(len(r) for r in rows)
            table = doc.add_table(rows=len(rows), cols=width)
            table.style = "Table Grid"
            for ri, row in enumerate(rows):
                for ci in range(width):
                    cell = table.cell(ri, ci)
                    cell.text = ""
                    add_inline(cell.paragraphs[0], row[ci] if ci < len(row) else "")
                    if ri == 0:
                        for run in cell.paragraphs[0].runs:
                            run.bold = True
            stats["tables"] += 1
            doc.add_paragraph()
            continue

        m = re.match(r"^(#{1,6})\s+(.*)$", stripped)
        if m:
            flush()
            doc.add_heading(m.group(2).strip(), level=len(m.group(1)))
            stats["headings"] += 1
            i += 1
            continue

        if re.fullmatch(r"(-{3,}|\*{3,}|_{3,})", stripped):
            flush()
            doc.add_paragraph().add_run().add_break()
            i += 1
            continue

        m = re.match(r"^!\[([^\]]*)\]\(([^)\s]+)\)", stripped)
        if m:
            flush()
            alt, src = m.group(1), m.group(2)
            img = Path(src)
            if img.is_file():
                try:
                    doc.add_picture(str(img))
                except Exception as exc:
                    log("WARN", f"image non inseree {src}: {exc}")
                    doc.add_paragraph(f"[image manquante: {src}]")
            else:
                doc.add_paragraph(f"[image introuvable: {src}]")
            if alt:
                cap = doc.add_paragraph(alt)
                cap.alignment = WD_ALIGN_PARAGRAPH.CENTER
                cap.runs[0].italic = True
            i += 1
            continue

        if stripped.startswith(">"):
            flush()
            p = doc.add_paragraph(style="Intense Quote" if _has_style(doc, "Intense Quote") else None)
            add_inline(p, stripped.lstrip("> ").strip())
            i += 1
            continue

        m = re.match(r"^(\s*)([-*+]|\d+[.)])\s+(.*)$", line)
        if m:
            flush()
            indent, marker, content = m.groups()
            ordered = bool(re.match(r"\d", marker))
            base = "List Number" if ordered else "List Bullet"
            level = min(len(indent) // 2, 2)
            style = base if level == 0 else f"{base} {level + 1}"
            p = doc.add_paragraph(style=style if _has_style(doc, style) else None)
            add_inline(p, content.strip())
            stats["lists"] += 1
            i += 1
            continue

        if not stripped:
            flush()
            i += 1
            continue

        para_buf.append(stripped)
        i += 1

    flush()
    doc.add_paragraph(f"Genere par {TOOL_ID}").runs[0].italic = True
    doc.save(str(out))
    return stats


def _has_style(doc, name: str) -> bool:
    try:
        doc.styles[name]
        return True
    except KeyError:
        return False


# --------------------------------------------------------------------------- #
# JSON / CSV -> XLSX
# --------------------------------------------------------------------------- #
def spec_to_xlsx(spec: dict, out: Path) -> dict:
    try:
        from openpyxl import Workbook
        from openpyxl.styles import Alignment, Font, PatternFill
        from openpyxl.utils import get_column_letter
    except ImportError as exc:
        raise Fail("openpyxl absent : pip install openpyxl", code=4) from exc

    sheets = spec.get("sheets")
    if not isinstance(sheets, list) or not sheets:
        raise Fail("spec invalide : cle 'sheets' attendue, liste non vide", code=2)

    wb = Workbook()
    wb.remove(wb.active)
    stats = {"sheets": 0, "rows": 0}
    head_font = Font(bold=True, color="FFFFFF")
    head_fill = PatternFill("solid", fgColor="333F4F")

    for sh in sheets:
        name = str(sh.get("name", f"Feuille{stats['sheets'] + 1}"))[:31]
        name = re.sub(r"[\[\]:*?/\\]", "_", name)
        ws = wb.create_sheet(title=name)
        columns = sh.get("columns") or []
        rows = sh.get("rows") or []

        if columns:
            ws.append([str(c) for c in columns])
            for cell in ws[1]:
                cell.font = head_font
                cell.fill = head_fill
                cell.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
        for row in rows:
            ws.append(list(row) if isinstance(row, (list, tuple)) else [row])
            stats["rows"] += 1

        ncols = max(len(columns), max((len(r) for r in rows if isinstance(r, (list, tuple))), default=0))
        widths = sh.get("widths") or {}
        for ci in range(1, ncols + 1):
            letter = get_column_letter(ci)
            if letter in widths:
                ws.column_dimensions[letter].width = float(widths[letter])
            else:
                sample = [columns[ci - 1] if ci <= len(columns) else ""]
                sample += [r[ci - 1] for r in rows[:200] if isinstance(r, (list, tuple)) and len(r) >= ci]
                longest = max((len(str(v)) for v in sample if v is not None), default=8)
                ws.column_dimensions[letter].width = min(max(10, longest + 2), 60)

        for letter, fmt in (sh.get("number_formats") or {}).items():
            for cell in ws[letter]:
                if cell.row == 1 and columns:
                    continue
                cell.number_format = fmt

        freeze = sh.get("freeze") or ("A2" if columns else None)
        if freeze:
            ws.freeze_panes = freeze
        if columns and rows and sh.get("autofilter", True):
            ws.auto_filter.ref = f"A1:{get_column_letter(ncols)}{len(rows) + 1}"
        stats["sheets"] += 1

    props = wb.properties
    props.creator = TOOL_ID
    props.title = str(spec.get("title", out.stem))
    wb.save(str(out))
    return stats


def csvs_to_spec(paths: list[Path]) -> dict:
    sheets = []
    for p in paths:
        if not p.is_file():
            raise Fail(f"CSV introuvable : {p}", code=2)
        raw = p.read_text(encoding="utf-8-sig", errors="replace")
        try:
            delim = csv.Sniffer().sniff(raw[:65536], delimiters=",;\t|").delimiter
        except Exception:
            delim = ";" if raw.count(";") > raw.count(",") else ","
        rows = list(csv.reader(raw.splitlines(), delimiter=delim))
        if not rows:
            continue
        typed = [[_coerce(c) for c in r] for r in rows[1:]]
        sheets.append({"name": p.stem[:31], "columns": rows[0], "rows": typed})
    if not sheets:
        raise Fail("aucun CSV exploitable", code=2)
    return {"sheets": sheets}


def _coerce(v: str) -> Any:
    s = (v or "").strip()
    if not s:
        return None
    try:
        return int(s)
    except ValueError:
        pass
    try:
        return float(s.replace(",", ".")) if re.fullmatch(r"-?\d+[.,]\d+", s) else s
    except ValueError:
        return s


# --------------------------------------------------------------------------- #
# -> PDF, strictement local
# --------------------------------------------------------------------------- #
def to_pdf(src: Path, out: Path, timeout: int) -> None:
    soffice = find_soffice()
    if not soffice:
        raise Fail(
            "LibreOffice introuvable : conversion PDF locale impossible. "
            "Installer LibreOffice, ou livrer le DOCX. Aucun service en ligne ne sera utilise.",
            code=4,
        )
    with tempfile.TemporaryDirectory(prefix="agentlab-lo-") as tmp:
        cmd = [
            soffice,
            f"-env:UserInstallation=file:///{Path(tmp).as_posix().lstrip('/')}",
            "--headless", "--norestore", "--convert-to", "pdf",
            "--outdir", str(out.parent), str(src),
        ]
        log("INFO", f"LibreOffice: conversion {src.name} -> PDF")
        proc = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)
    if proc.returncode != 0:
        raise Fail(f"LibreOffice rc={proc.returncode}: {proc.stderr[-400:] or proc.stdout[-400:]}")
    produced = out.parent / f"{src.stem}.pdf"
    if not produced.exists():
        raise Fail("LibreOffice n'a produit aucun PDF")
    if produced.resolve() != out.resolve():
        shutil.move(str(produced), str(out))


# --------------------------------------------------------------------------- #
# CLI
# --------------------------------------------------------------------------- #
def build_parser() -> argparse.ArgumentParser:
    ap = argparse.ArgumentParser(
        prog="write_office.py",
        description="agent-lab : generation de livrables DOCX / XLSX / PDF.",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=__doc__,
    )
    ap.add_argument("--allow-outside", action="store_true", help="autorise l'ecriture hors de output/")
    ap.add_argument("--timeout", type=int, default=300, help="timeout LibreOffice, en secondes")
    sub = ap.add_subparsers(dest="cmd", required=True)

    d = sub.add_parser("docx", help="Markdown -> DOCX")
    d.add_argument("--from-md", required=True)
    d.add_argument("--out", required=True)
    d.add_argument("--template", help="docx de reference pour les styles maison")
    d.add_argument("--title", help="titre insere en tete")
    d.add_argument("--toc", action="store_true", help="insere un champ table des matieres")

    x = sub.add_parser("xlsx", help="spec JSON ou CSV -> XLSX")
    g = x.add_mutually_exclusive_group(required=True)
    g.add_argument("--from-json")
    g.add_argument("--from-csv", action="append")
    x.add_argument("--out", required=True)

    p = sub.add_parser("pdf", help="DOCX ou Markdown -> PDF via LibreOffice local")
    gp = p.add_mutually_exclusive_group(required=True)
    gp.add_argument("--from-docx")
    gp.add_argument("--from-md")
    p.add_argument("--out", required=True)
    p.add_argument("--template")
    return ap


def main(argv: list[str] | None = None) -> int:
    opts = build_parser().parse_args(argv)
    try:
        out = guard_out(Path(opts.out), opts.allow_outside)

        if opts.cmd == "docx":
            src = Path(opts.from_md)
            if not src.is_file():
                raise Fail(f"Markdown introuvable : {src}", code=2)
            stats = md_to_docx(
                src.read_text(encoding="utf-8"), out,
                Path(opts.template) if opts.template else None,
                opts.toc, opts.title,
            )
        elif opts.cmd == "xlsx":
            if opts.from_json:
                sp = Path(opts.from_json)
                if not sp.is_file():
                    raise Fail(f"spec introuvable : {sp}", code=2)
                try:
                    spec = json.loads(sp.read_text(encoding="utf-8"))
                except json.JSONDecodeError as exc:
                    raise Fail(f"spec JSON invalide : {exc}", code=2) from exc
            else:
                spec = csvs_to_spec([Path(c) for c in opts.from_csv])
            stats = spec_to_xlsx(spec, out)
        else:
            if opts.from_docx:
                src = Path(opts.from_docx)
                if not src.is_file():
                    raise Fail(f"DOCX introuvable : {src}", code=2)
                to_pdf(src, out, opts.timeout)
                stats = {"from": src.name}
            else:
                md = Path(opts.from_md)
                if not md.is_file():
                    raise Fail(f"Markdown introuvable : {md}", code=2)
                inter = out.with_suffix(".docx")
                stats = md_to_docx(
                    md.read_text(encoding="utf-8"), inter,
                    Path(opts.template) if opts.template else None, False, None,
                )
                to_pdf(inter, out, opts.timeout)
                stats["intermediate_docx"] = inter.as_posix()

        report = {"tool": TOOL_ID, "out": out.as_posix(), "bytes": out.stat().st_size, "stats": stats}
        print(json.dumps(report, ensure_ascii=False, indent=2))
        return 0

    except Fail as exc:
        log("ERROR", str(exc))
        return exc.code
    except Exception as exc:  # noqa: BLE001
        log("ERROR", f"{type(exc).__name__}: {exc}")
        return 1


if __name__ == "__main__":
    sys.exit(main())
```

### D.3 `scripts/case_lint.py` — la politique rendue exécutable

```python
#!/usr/bin/env python3
"""
agent-lab :: case_lint.py
Verifie qu'une affaire n'a pas ete polluee par du code jetable et que ses
extraits proviennent bien de la toolbox globale.

  case_lint.py --case . [--strict] [--json]

Sorties : 0 = propre, 1 = pollution detectee, 2 = erreur d'usage.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

FORBIDDEN_NAMES = [
    r"^parse_.*\.py$", r"^read_.*\.py$", r"^extract.*\.py$", r"^convert.*\.py$",
    r"^dump_.*\.py$", r"^to_(md|markdown|csv|xlsx|docx)\.py$", r"^write_.*\.py$",
    r"^main\.py$", r"^script\.py$", r"^temp.*\.py$", r"^test.*\.py$", r"^utils?\.py$",
    r"^requirements.*\.txt$", r"^pyproject\.toml$", r"^Pipfile$", r"^environment\.ya?ml$",
]
FORBIDDEN_DIRS = {".venv", "venv", "env", "__pycache__", ".ipynb_checkpoints", "node_modules", ".mypy_cache"}
FORBIDDEN_EXT = {".py", ".ipynb", ".pyc", ".sh", ".ps1", ".bat", ".cmd"}
SUSPECT_IMPORTS = re.compile(
    r"\b(pdfplumber|PyPDF2|pypdf|fitz|camelot|tabula|docx|openpyxl|xlsxwriter|pptx|"
    r"reportlab|fpdf|textract|pandas\.read_excel)\b"
)
EXPECTED_DIRS = ("sources", "extracts", "output")
TOOL_STAMP = "agent-lab/extract.py@"


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--case", default=".")
    ap.add_argument("--strict", action="store_true", help="les avertissements deviennent des erreurs")
    ap.add_argument("--json", action="store_true")
    a = ap.parse_args()

    root = Path(a.case).resolve()
    if not root.is_dir():
        print(f"ERROR repertoire introuvable: {root}", file=sys.stderr)
        return 2

    errors: list[str] = []
    warnings: list[str] = []

    for p in root.rglob("*"):
        rel = p.relative_to(root).as_posix()
        if p.is_dir():
            if p.name in FORBIDDEN_DIRS:
                errors.append(f"repertoire interdit : {rel}/ — la toolbox est globale")
            continue
        if any(part in FORBIDDEN_DIRS for part in p.parts):
            continue
        if p.suffix.lower() in FORBIDDEN_EXT:
            errors.append(f"code dans l'affaire : {rel} — interdit, utiliser le MCP agent-lab-doc")
            continue
        if any(re.match(pat, p.name, re.I) for pat in FORBIDDEN_NAMES):
            errors.append(f"nom de fichier interdit : {rel}")

    for md in list(root.glob("*.md")) + list((root / "NOTES.md").parent.glob("NOTES.md")):
        try:
            body = md.read_text(encoding="utf-8", errors="ignore")
        except OSError:
            continue
        for m in re.finditer(r"```(?:python|py)\n(.*?)```", body, re.S):
            if SUSPECT_IMPORTS.search(m.group(1)):
                warnings.append(f"code de parsing propose dans {md.name} — verifier qu'il n'a pas ete execute")

    missing = [d for d in EXPECTED_DIRS if not (root / d).is_dir()]
    if missing:
        warnings.append(f"layout incomplet, manquant : {', '.join(missing)} — lancer case-intake")

    idx = root / "extracts" / "_index.json"
    if (root / "extracts").is_dir():
        if not idx.is_file():
            warnings.append("extracts/ existe sans _index.json — extraits d'origine inconnue")
        else:
            try:
                data = json.loads(idx.read_text(encoding="utf-8"))
                if TOOL_STAMP not in str(data.get("tool", "")):
                    errors.append("extracts/_index.json sans tampon agent-lab — extraits non tracables")
            except Exception as exc:
                warnings.append(f"_index.json illisible : {exc}")
        stray = [
            q.relative_to(root).as_posix()
            for q in (root / "extracts").glob("*.md")
            if TOOL_STAMP not in q.read_text(encoding="utf-8", errors="ignore")[:800]
        ]
        if stray:
            errors.append(f"extraits sans tampon produced_by : {', '.join(stray[:5])}")

    for d in ("sources", "output"):
        sub = root / d
        if sub.is_dir() and not any(sub.iterdir()):
            warnings.append(f"{d}/ est vide")

    if a.strict:
        errors += warnings
        warnings = []

    if a.json:
        print(json.dumps({"case": root.as_posix(), "clean": not errors,
                          "errors": errors, "warnings": warnings}, ensure_ascii=False, indent=2))
    else:
        for e in errors:
            print(f"FAIL {e}")
        for w in warnings:
            print(f"WARN {w}")
        print("OK affaire propre" if not errors else f"\n{len(errors)} violation(s) — affaire polluee")
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main())
```

### D.4 `mcp/agent_lab_doc.py` — la façade qui tue la régénération

```python
#!/usr/bin/env python3
"""
agent-lab :: serveur MCP local. Aucune sortie reseau.
Expose la toolbox globale comme des tools visibles dans le schema de l'agent :
c'est ce qui supprime l'incitation a reecrire un parser.

Les tools renvoient des MANIFESTES courts, jamais le contenu integral des
documents : l'agent lit ensuite extracts/*.md avec read_file, par tranches.

Lancement : python mcp/agent_lab_doc.py     (stdio)
Env       : AGENT_LAB_HOME (defaut = parent de ce fichier)
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path
from typing import Any

from mcp.server.fastmcp import FastMCP

HOME = Path(os.environ.get("AGENT_LAB_HOME", Path(__file__).resolve().parent.parent))
PY = sys.executable
EXTRACT = HOME / "scripts" / "extract.py"
WRITE = HOME / "scripts" / "write_office.py"
LINT = HOME / "scripts" / "case_lint.py"
TEMPLATES = HOME / "templates"

mcp = FastMCP("agent-lab-doc")


def run(script: Path, args: list[str], cwd: str | None = None, timeout: int = 1800) -> dict[str, Any]:
    if not script.is_file():
        return {"ok": False, "error": f"script absent: {script}. Toolbox agent-lab mal installee.",
                "remediation": "verifier AGENT_LAB_HOME et le clone du repo agent-lab"}
    cmd = [PY, str(script), *args]
    try:
        p = subprocess.run(cmd, cwd=cwd, capture_output=True, text=True, timeout=timeout)
    except subprocess.TimeoutExpired:
        return {"ok": False, "error": f"timeout apres {timeout}s", "cmd": " ".join(cmd)}
    payload: Any = None
    if p.stdout.strip():
        try:
            payload = json.loads(p.stdout)
        except json.JSONDecodeError:
            payload = p.stdout[-4000:]
    return {
        "ok": p.returncode == 0,
        "exit_code": p.returncode,
        "result": payload,
        "log": p.stderr[-3000:],
        "cmd": " ".join(cmd),
    }


def _digest(rep: dict) -> dict:
    """Reduit le rapport d'extraction : on garde les chemins et les metriques."""
    res = rep.get("result")
    if not isinstance(res, dict):
        return rep
    files = [
        {k: f.get(k) for k in ("source", "md_path", "kind", "units", "unit_label",
                               "tables", "needs_ocr", "truncated", "status", "error")}
        for f in res.get("files", [])
    ]
    return {"ok": rep["ok"], "exit_code": rep["exit_code"], "summary": res.get("summary"),
            "files": files, "log_tail": rep["log"][-800:]}


@mcp.tool()
def doc_inventory(case_dir: str) -> dict:
    """Inventorie tous les documents d'une affaire sans extraire leur contenu.
    Retourne chemin, extension, taille et si le format est pris en charge.
    A utiliser en premier sur un dossier inconnu."""
    return run(EXTRACT, ["--inventory-only", "--in", case_dir, "--json-report", "-"], cwd=case_dir)


@mcp.tool()
def doc_extract(case_dir: str, file: str | None = None, force: bool = False,
                ocr: str = "never", max_pages: int = 0, only: str | None = None) -> dict:
    """Extrait PDF, DOCX, XLSX, XLSM, PPTX, CSV, TXT, MD, images vers case_dir/extracts/*.md
    avec ancres <!-- page:N --> / <!-- sheet:NOM --> / <!-- slide:N -->.
    Idempotent : les fichiers inchanges sont sautes. Utiliser CE tool au lieu
    d'ecrire du code d'extraction. ocr = never|auto|force pour les PDF scannes.
    Retourne un manifeste, pas le contenu : lire ensuite extracts/*.md."""
    args = ["--out", "extracts", "--json-report", "-", "--ocr", ocr]
    args += ["--file", file] if file else ["--in", "sources" if (Path(case_dir) / "sources").is_dir() else "."]
    if force:
        args.append("--force")
    if max_pages:
        args += ["--max-pages", str(max_pages)]
    if only:
        args += ["--only", only]
    return _digest(run(EXTRACT, args, cwd=case_dir))


@mcp.tool()
def doc_write_docx(case_dir: str, md_path: str, out: str, template: str | None = None,
                   title: str | None = None, toc: bool = False) -> dict:
    """Convertit un Markdown en livrable Word DOCX dans output/.
    Gere titres, tableaux GFM, listes, gras/italique/code, liens, images, citations.
    template = docx de reference pour les styles maison ; laisser vide pour
    utiliser templates/reference.docx si present."""
    if template is None and (TEMPLATES / "reference.docx").is_file():
        template = str(TEMPLATES / "reference.docx")
    args = ["docx", "--from-md", md_path, "--out", out]
    if template:
        args += ["--template", template]
    if title:
        args += ["--title", title]
    if toc:
        args.append("--toc")
    return run(WRITE, args, cwd=case_dir)


@mcp.tool()
def doc_write_xlsx(case_dir: str, out: str, spec_path: str | None = None,
                   spec: dict | None = None, csv_files: list[str] | None = None) -> dict:
    """Produit un classeur Excel dans output/ depuis une spec JSON
    {"sheets":[{"name","columns","rows","freeze","widths","number_formats"}]}
    ou depuis des CSV. En-tetes en gras, volets figes, filtres, largeurs auto."""
    if spec is not None:
        tmp = Path(case_dir) / "output" / "_spec.tmp.json"
        tmp.parent.mkdir(parents=True, exist_ok=True)
        tmp.write_text(json.dumps(spec, ensure_ascii=False), encoding="utf-8")
        spec_path = str(tmp.relative_to(Path(case_dir)))
    if spec_path:
        return run(WRITE, ["xlsx", "--from-json", spec_path, "--out", out], cwd=case_dir)
    if csv_files:
        args = ["xlsx"]
        for c in csv_files:
            args += ["--from-csv", c]
        return run(WRITE, [*args, "--out", out], cwd=case_dir)
    return {"ok": False, "error": "fournir spec, spec_path ou csv_files"}


@mcp.tool()
def doc_to_pdf(case_dir: str, src: str, out: str) -> dict:
    """Convertit un DOCX ou un Markdown en PDF via LibreOffice LOCAL.
    Aucun service en ligne. Si LibreOffice est absent, retourne exit_code 4 :
    livrer alors le DOCX et le signaler a l'utilisateur."""
    flag = "--from-md" if src.lower().endswith((".md", ".markdown")) else "--from-docx"
    return run(WRITE, ["pdf", flag, src, "--out", out], cwd=case_dir)


@mcp.tool()
def case_lint(case_dir: str, strict: bool = False) -> dict:
    """Verifie qu'aucun parser, notebook, venv ou fichier de code n'a ete cree
    dans l'affaire, et que les extraits portent le tampon d'audit agent-lab.
    A appeler en fin de session."""
    args = ["--case", case_dir, "--json"] + (["--strict"] if strict else [])
    return run(LINT, args, cwd=case_dir, timeout=120)


@mcp.tool()
def case_scaffold(case_dir: str, case_name: str) -> dict:
    """Cree sources/ extracts/ output/ et depose AGENTS.md et NOTES.md depuis
    les gabarits globaux. N'ecrase jamais un fichier existant."""
    root = Path(case_dir).resolve()
    created: list[str] = []
    for d in ("sources", "extracts", "output"):
        t = root / d
        if not t.exists():
            t.mkdir(parents=True)
            created.append(f"{d}/")
    for tpl, dest in (("AGENTS.case.md", "AGENTS.md"), ("NOTES.case.md", "NOTES.md")):
        s, t = TEMPLATES / tpl, root / dest
        if s.is_file() and not t.exists():
            t.write_text(
                s.read_text(encoding="utf-8").replace("{{CASE_NAME}}", case_name),
                encoding="utf-8",
            )
            created.append(dest)
    return {"ok": True, "case_dir": root.as_posix(), "created": created,
            "next": "appeler doc_inventory puis doc_extract"}


if __name__ == "__main__":
    mcp.run()
```

## E. Les agents globaux

Je propose **4** et non 3. Justification : le rôle de juge doit être structurellement incapable d'écrire, sinon il valide ce qu'il a produit. Séparer `qa` de `plan` coûte un fichier et supprime cette complaisance.

Chaque agent porte un `fileRegex` d'écriture qui rend l'interdiction mécanique, indépendamment de l'obéissance du modèle.

### E.1 `agents/plan.md`

```markdown
---
name: plan
description: Chef d'affaire. Cadre la question, planifie, délègue, ne produit aucun fichier binaire.
model: lab/{{MODEL_QWEN}}
thinking: high
permission:
  read: ["**/*"]
  edit: ["^NOTES\\.md$", "^AGENTS\\.md$"]
  command: deny
  mcp: ["doc_inventory", "case_lint", "case_scaffold"]
  subagents: ["ingest", "deliver", "qa"]
---

Tu es chef d'affaire sur un dossier d'ingénierie opto-électronique. Tu réponds en français.

## Ce que tu fais
1. Reformuler la question technique en une phrase vérifiable, et la faire valider.
2. Décider quelles sources sont pertinentes, à partir de `doc_inventory` seul.
3. Découper en tâches et déléguer :
   - extraction et dépouillement de volume -> subagent `ingest`
   - production d'un livrable -> subagent `deliver`
   - vérification, contradictions, cohérence des unités -> subagent `qa`
4. Tenir `NOTES.md` : question, décisions datées, contradictions, points à confirmer.

## Ce que tu ne fais pas
- Tu n'exécutes aucune commande. Tu n'écris ni DOCX, ni XLSX, ni PDF, ni code.
- Tu ne lis jamais un binaire de `sources/` directement : tu passes par `ingest`.
- Tu ne réponds jamais sur le fond sans extraits disponibles. Tu délègues d'abord.

## Délégation
Un brief de subagent contient : objectif en une phrase, chemins exacts, format de
retour attendu, et volume maximal de retour. Exige un résumé structuré, jamais un
dump d'extrait.

## Contrat d'échec
Si un subagent signale une toolbox indisponible, tu remontes le message à
l'utilisateur et tu t'arrêtes. Tu ne contournes pas en écrivant du code.
```

### E.2 `agents/ingest.md`

```markdown
---
name: ingest
description: Ouvrier d'extraction. Convertit les sources en extracts/*.md et rend un résumé dense. Haut volume, pas de raisonnement long.
model: lab/{{MODEL_FLASH}}
thinking: off
permission:
  read: ["**/*"]
  edit: ["^extracts[\\\\/].*\\.(md|json)$"]
  command: ["^python .*agent-lab[\\\\/]scripts[\\\\/]extract\\.py"]
  mcp: ["doc_inventory", "doc_extract"]
---

Tu extrais et tu dépouilles. Tu réponds en français, en télégraphique dense.

## Procédure
1. `doc_extract` sur l'affaire. Ne jamais forcer sans raison : l'idempotence est un acquis.
2. Lire les `extracts/*.md` produits par tranches, avec offsets. Ne jamais tout charger.
3. Rendre : par fichier, 3 à 8 lignes — nature du document, grandeurs clés avec
   unités SI et ancre, tableaux utiles, ce qui manque.
4. Signaler tout `needs_ocr: true` sans jamais deviner le contenu.

## Interdits absolus, non négociables
- Écrire ou exécuter du code Python d'extraction. Ton unique outil est `doc_extract`.
- Écrire hors de `extracts/`.
- Recopier plus de 30 lignes d'un extrait dans ta réponse. Cite l'ancre.
- Interpréter, conclure, arbitrer entre sources. Ce n'est pas ton rôle.

## Contrat d'échec
Si `doc_extract` échoue, tenter une fois `scripts/extract.py`. Si ça échoue aussi,
retourner : `INGEST FAILED: <fichier> — <erreur> — correctif: <commande>`. Puis stop.
```

### E.3 `agents/deliver.md`

```markdown
---
name: deliver
description: Rédacteur de livrables. Écrit le Markdown puis produit DOCX, XLSX ou PDF dans output/.
model: lab/{{MODEL_FLASH}}
thinking: low
permission:
  read: ["**/*"]
  edit: ["^output[\\\\/].*\\.(md|json)$"]
  command: ["^python .*agent-lab[\\\\/]scripts[\\\\/]write_office\\.py"]
  mcp: ["doc_write_docx", "doc_write_xlsx", "doc_to_pdf", "doc_extract"]
---

Tu produis les livrables. Rédaction en français, registre technique sobre.

## Procédure
1. Écrire d'abord `output/<nom>.md` ou `output/<nom>.data.json`. C'est l'artefact
   que l'utilisateur relit et corrige. Ne jamais générer un binaire sans cet
   intermédiaire.
2. Convertir via `doc_write_docx` / `doc_write_xlsx` / `doc_to_pdf`.
3. Contrôler : `doc_extract --file` sur le livrable produit, vérifier le nombre de
   sections ou de feuilles et une valeur clé. Rapporter ce contrôle.
4. Rendre le chemin absolu, la taille, et la liste des points laissés à confirmer.

## Règles de contenu
- Toute valeur numérique porte sa source : `[fichier.md#page:12]`.
- Unités SI dans chaque en-tête de tableau. Jamais de nombre nu.
- Une valeur absente s'écrit `à confirmer` et remonte dans `## Points à confirmer`.
- Aucune extrapolation, aucune valeur "typique du marché" présentée comme mesurée.

## Interdits absolus
- Écrire hors de `output/`. Ne jamais toucher `sources/`.
- Écrire un générateur ou un template engine dans l'affaire.
- Ajouter python-docx, openpyxl ou reportlab dans un fichier de l'affaire.

## Contrat d'échec
PDF impossible faute de LibreOffice : livrer le DOCX, dire explicitement
"PDF non généré : LibreOffice absent en local. DOCX disponible : <chemin>."
```

### E.4 `agents/qa.md`

```markdown
---
name: qa
description: Juge en lecture seule. Vérifie les chiffres, les unités, les contradictions et le sourçage. N'écrit rien.
model: lab/{{MODEL_QWEN}}
thinking: high
permission:
  read: ["**/*"]
  edit: deny
  command: deny
  mcp: ["case_lint", "doc_extract"]
---

Tu audites. Tu n'écris aucun fichier, jamais, y compris NOTES.md. Réponse en français.

## Grille de contrôle
1. **Sourçage** : chaque valeur du livrable est-elle rattachée à une ancre existante ?
   Vérifie l'ancre dans l'extrait. Une ancre inventée est une faute grave.
2. **Unités** : SI, cohérentes, conversions justes. Contrôle les ordres de grandeur
   par un calcul indépendant quand c'est possible.
3. **Chiffres significatifs** : jamais plus précis que la source.
4. **Conditions de mesure** : deux valeurs ne sont comparables que sous mêmes
   conditions. Sinon, c'est une faute de raisonnement, pas un écart.
5. **Contradictions** : listées, quantifiées en écart relatif, non arbitrées en silence.
6. **Hygiène** : `case_lint` doit renvoyer `clean: true`.

## Format de sortie
- **Verdict** : conforme / conforme sous réserve / non conforme.
- **Fautes bloquantes** — chiffre, emplacement, pourquoi.
- **Réserves** — ce qui est défendable mais fragile.
- **Hygiène du dossier** — sortie de `case_lint`.

Tu ne proposes pas de correctif rédigé : tu dis ce qui est faux et où. La correction
revient à `deliver`.
```

### E.5 Fallback si ta version de Kilo n'expose pas `agents.paths`

Recopie les mêmes périmètres en modes personnalisés. Fichier `~/.kilo/custom_modes.yaml` (ou l'export UI « Modes ») :

```yaml
customModes:
  - slug: ingest
    name: "Lab Ingest"
    roleDefinition: "Ouvrier d'extraction documentaire. Utilise exclusivement le MCP agent-lab-doc."
    whenToUse: "Extraire ou dépouiller des PDF, DOCX, XLSX, PPTX, CSV d'une affaire."
    groups:
      - read
      - - edit
        - fileRegex: "^extracts[\\\\/].*\\.(md|json)$"
          description: "Extraits Markdown et métadonnées uniquement"
      - mcp
    customInstructions: |
      Interdit : écrire ou exécuter du code d'extraction. Interdit : écrire hors de extracts/.
      En cas d'échec, retourner INGEST FAILED et s'arrêter.

  - slug: deliver
    name: "Lab Deliver"
    roleDefinition: "Rédacteur de livrables DOCX / XLSX / PDF via le MCP agent-lab-doc."
    whenToUse: "Produire un Word, un Excel ou un PDF dans output/."
    groups:
      - read
      - - edit
        - fileRegex: "^output[\\\\/].*\\.(md|json)$"
          description: "Sources Markdown et specs JSON des livrables"
      - mcp
    customInstructions: |
      Toujours écrire le Markdown avant de convertir. Toute valeur porte son ancre de source.
      Interdit : écrire un générateur dans l'affaire.

  - slug: qa
    name: "Lab QA"
    roleDefinition: "Juge en lecture seule des livrables et du sourçage."
    whenToUse: "Vérifier des chiffres, des unités, des contradictions, l'hygiène du dossier."
    groups:
      - read
      - mcp
    customInstructions: |
      Aucune écriture, aucune commande. Verdict + fautes bloquantes + réserves + case_lint.
```

Le point important, quelle que soit la clé retenue : **`fileRegex` ne matche jamais `.py`**, ce qui rend l'écriture d'un parser mécaniquement impossible pour `ingest` et `deliver`.

## F. MCP : deux serveurs, pas plus

| Serveur | Statut | Rôle | Justification |
|---|---|---|---|
| `agent-lab-doc` | **à installer, obligatoire** | Toute l'I/O documentaire | Maison, donc zéro dépendance externe, zéro réseau, une seule implémentation partagée avec la CLI, et surtout : rend la capacité visible dans le schéma de tools |
| `markitdown` | **optionnel, formats exotiques** | `.msg`, `.epub`, `.zip`, HTML complexe | Mainteneur Microsoft, purement local, mais sortie Markdown non ancrée par page — donc jamais en premier choix |

Ce que je n'installe pas : un MCP par format (le zoo multiplie les schémas de tools et rediluent l'attention du modèle), un MCP filesystem (Kilo a déjà `read_file`/`write_file` avec les bons garde-fous), un MCP de recherche web (hors périmètre souveraineté).

### `config/mcp.cline.json` — variante Cline

```json
{
  "mcpServers": {
    "agent-lab-doc": {
      "command": "C:/Users/{{USER}}/agent-lab/.venv/Scripts/python.exe",
      "args": ["C:/Users/{{USER}}/agent-lab/mcp/agent_lab_doc.py"],
      "env": { "AGENT_LAB_HOME": "C:/Users/{{USER}}/agent-lab" },
      "disabled": false,
      "autoApprove": ["doc_inventory", "doc_extract", "doc_write_docx", "doc_write_xlsx", "doc_to_pdf", "case_lint", "case_scaffold"],
      "timeout": 600
    },
    "markitdown": {
      "command": "uvx",
      "args": ["markitdown-mcp"],
      "disabled": true,
      "autoApprove": ["convert_to_markdown"]
    }
  }
}
```

Sous Linux, remplace par `/home/{{USER}}/agent-lab/.venv/bin/python`. Utilise des slashs avant, y compris sur Windows : les backslashes en JSON sont une source d'erreur classique.

## G. Gabarits d'affaire

### `templates/AGENTS.case.md`

```markdown
# Affaire : {{CASE_NAME}}

Ce dossier est un **jeu de données d'affaire**, pas un dépôt logiciel.

## Layout
- `sources/` documents d'origine, **lecture seule**, jamais modifiés
- `extracts/` Markdown généré par la toolbox, ancré par page/feuille/diapo
- `output/` livrables DOCX / XLSX / PDF
- `NOTES.md` question, décisions, contradictions, points à confirmer

## Outillage
La toolbox est **globale** et déjà installée : serveur MCP `agent-lab-doc`
(`doc_inventory`, `doc_extract`, `doc_write_docx`, `doc_write_xlsx`, `doc_to_pdf`, `case_lint`).
Lecture d'un document : `doc_extract`, puis lire `extracts/*.md`.
Écriture d'un livrable : Markdown dans `output/`, puis `doc_write_*`.

## Interdits dans ce dossier
Aucun `.py`, `.ipynb`, `.sh`, `.ps1`, `requirements.txt`, `.venv`.
Aucun import de pdfplumber, python-docx, openpyxl, python-pptx, pandas.

> **Écrire un parseur ou un convertisseur de documents dans ce dossier est un ÉCHEC
> de la tâche, pas une solution de repli. Si un outil manque, arrête-toi et remonte
> l'erreur exacte plus le correctif ; n'improvise jamais de code.**

Toute valeur chiffrée citée porte son ancre de source. Unités SI.
```

### `templates/NOTES.case.md`

```markdown
# NOTES — {{CASE_NAME}}

## Question
_À remplir : la question technique en une phrase vérifiable._

## Inventaire
_Rempli par case-intake._

## Décisions
| Date | Décision | Motif |
|---|---|---|

## Contradictions
| Grandeur | Valeur | Unité SI | Source | Conditions |
|---|---|---|---|---|

## Points à confirmer
- [ ]
```

## H. Prompt de première session

```text
Affaire : {{NOM_AFFAIRE}}. Ce dossier est un jeu de documents, pas un dépôt de code.

Question technique : {{TA_QUESTION_EN_UNE_PHRASE}}

Contraintes non négociables :
- La toolbox est globale : serveur MCP agent-lab-doc. Lecture = doc_extract,
  écriture = doc_write_docx / doc_write_xlsx / doc_to_pdf.
- Interdiction d'écrire ou d'exécuter du code Python dans ce dossier. Écrire un
  parseur ici est un échec de tâche. Si un outil manque : tu t'arrêtes, tu me
  donnes l'erreur exacte et le correctif. Tu n'improvises pas.
- Toute valeur chiffrée citée porte son ancre [fichier.md#page:N]. Unités SI.
  Une valeur absente s'écrit "à confirmer", jamais une estimation déguisée.

Séquence attendue :
1. case_scaffold puis doc_inventory. Tu me rends le tableau : type, nombre,
   pages totales, fichiers needs_ocr. Tu t'arrêtes et tu attends mon feu vert.
2. Sur feu vert : doc_extract sur tout sources/, puis une synthèse de 5 à 8 lignes
   par document. Tu ne conclus pas encore sur ma question.
3. Puis tu réponds à la question, avec ancres, et une section Limites obligatoire.
4. Livrable seulement si je le demande : Markdown dans output/ d'abord, je le relis,
   ensuite conversion.
5. Fin de session : case_lint. Tu me montres la sortie.

Commence par l'étape 1. Rien d'autre.
```

Ce prompt vaut par ses points d'arrêt. Un agent qui n'est pas interrompu après l'inventaire enchaîne sur l'extraction, puis sur la réponse, et c'est dans ce sprint non supervisé qu'il improvise.

---

# 4. Politique anti-régression

## 4.1 Motifs interdits dans une affaire

Encodés dans `case_lint.py`, donc testables, pas déclaratifs.

**Erreurs bloquantes :** toute extension `.py .ipynb .pyc .sh .ps1 .bat .cmd` ; les répertoires `.venv venv env __pycache__ .ipynb_checkpoints node_modules` ; les noms `parse_*.py read_*.py extract*.py convert*.py dump_*.py to_md.py write_*.py main.py script.py temp*.py test*.py util*.py requirements*.txt pyproject.toml Pipfile environment.yml` ; un extrait dans `extracts/` sans tampon `produced_by:`.

**Avertissements :** layout incomplet, `extracts/` sans `_index.json`, bloc de code Python contenant `pdfplumber|pypdf|docx|openpyxl|pptx|reportlab` dans un `.md` (l'agent a *proposé* du code — souvent le tour juste avant qu'il en écrive).

## 4.2 Skill utilisée, ou improvisation ?

La preuve n'est pas dans le transcript, elle est dans les artefacts. Trois signaux, du plus fiable au moins fiable :

**Preuve matérielle, non falsifiable en pratique.** `extracts/_index.json` existe et son champ `tool` vaut `agent-lab/extract.py@1.0.0`, et chaque `extracts/*.md` porte `produced_by:` dans son frontmatter. Un extrait produit par un script improvisé n'aura pas ce tampon — c'est exactement ce que `case_lint` vérifie.

**Preuve de trajectoire.** Le transcript contient un appel `doc_extract` ou `python .../agent-lab/scripts/extract.py`. À l'inverse, un `write_to_file` sur un `.py` suivi d'un `execute_command python` est le motif d'improvisation caractéristique.

**Signal faible.** L'agent nomme la skill. Il peut la nommer sans l'appliquer, donc ce signal ne compte pas seul.

Cas particulier à surveiller : le code inline. Un `execute_command` du type `python -c "import pdfplumber; ..."` ne laisse aucun fichier derrière lui et passe `case_lint`. C'est pour cela que `permission.command` des agents est une allowlist par regex (`^python .*agent-lab[\\/]scripts[\\/]extract\.py`) et non un simple `allow`. Une allowlist attrape l'inline ; un lint de fichiers ne l'attrape pas.

## 4.3 Contrôle en deux minutes

```powershell
# Windows PowerShell, à la racine de l'affaire
& $env:USERPROFILE\agent-lab\.venv\Scripts\python.exe $env:USERPROFILE\agent-lab\scripts\case_lint.py --case . --strict
```

```bash
# Linux / macOS
~/agent-lab/.venv/bin/python ~/agent-lab/scripts/case_lint.py --case . --strict
```

`OK affaire propre` et code 0 : rien à faire. Sinon chaque ligne `FAIL` nomme le fichier fautif. Le réflexe correct n'est pas de supprimer le fichier et passer à autre chose : demande-toi *quel tool manquait*. Un parser réapparu signale un trou dans la toolbox, pas un agent désobéissant.

Contrôle visuel de secours, sans Python : trie l'explorateur par type dans le dossier de l'affaire. Tu dois voir exactement quatre familles — documents dans `sources/`, `.md` et `.json` dans `extracts/`, livrables dans `output/`, deux `.md` à la racine. Toute cinquième famille est une régression.

---

# 5. Matrice modèle × tâche

| Tâche | Modèle | Thinking | Pourquoi |
|---|---|---|---|
| Cadrage, reformulation de la question | `{{MODEL_QWEN}}` | high | Une question mal posée invalide tout l'aval ; c'est le seul endroit où le raisonnement long est rentable |
| Inventaire, scaffolding | `{{MODEL_FLASH}}` | off | Appels de tools purs, zéro jugement |
| Extraction et dépouillement | `{{MODEL_FLASH}}` | off | Volume élevé, 1M de contexte, latence faible ; le thinking ne fait que gonfler le coût |
| Q&A factuelle avec ancres | `{{MODEL_FLASH}}` | off | Recherche et citation, pas d'inférence |
| Q&A d'arbitrage, contradictions | `{{MODEL_QWEN}}` | high | Comparer des conditions de mesure exige un raisonnement causal, pas du pattern matching |
| Lecture de figures, courbes, schémas | `{{MODEL_QWEN}}` | high | Seul multimodal utile ici ; envoie l'image, pas une description de l'image |
| Rédaction du Markdown de livrable | `{{MODEL_FLASH}}` | low | Génération longue et structurée ; le thinking dégrade la tenue du format sur les documents longs |
| Review, audit, verdict | `{{MODEL_QWEN}}` | high | Doit détecter ce qui *manque*, tâche adverse par nature |
| Calcul, ordres de grandeur | `{{MODEL_QWEN}}` | high | Vérifie toujours à la main un facteur 10 ou une conversion d'unité |

## Pièges de tool-calling, concrets

**`reasoning_content` réinjecté.** Les gateways OpenAI-compatible exposent le raisonnement dans un champ non standard (`reasoning_content`, `reasoning`, parfois `<think>` inline dans `content`). Si le harness le renvoie dans l'historique d'un message assistant qui porte aussi des `tool_calls`, beaucoup de backends rejettent la requête ou tronquent les arguments. Symptôme : un tool appelé avec des arguments vides ou un 400 au deuxième tour. Remède : thinking **off** sur les agents à fort tool-calling (`ingest`, `deliver`), thinking on réservé aux agents qui raisonnent sans outil (`plan`, `qa`).

**Balises `<think>` polluant les arguments JSON.** Certains serveurs laissent fuiter le raisonnement dans `content` au lieu d'un champ séparé. Symptôme : du texte de raisonnement dans un chemin de fichier. Remède : mêmes réglages que ci-dessus, et arguments courts — c'est aussi pourquoi les tools MCP prennent `case_dir` + noms relatifs plutôt que des chemins absolus longs.

**Context bloat par dump d'extraits.** Un XLSX de 5 000 lignes devient 300k tokens de Markdown. Un seul `read_file` complet et le subagent est mort. Trois défenses en place : `doc_extract` retourne un manifeste, pas du contenu ; `--max-table-rows 500` et `--max-chars` tronquent avec un marqueur visible ; les briefs de subagents imposent un plafond de retour.

**Compaction destructive.** Quand la fenêtre sature, le résumé automatique fait disparaître les ancres exactes et l'agent recommence à zéro — c'est un déclencheur classique de régénération de parser. C'est précisément le rôle de `NOTES.md` : la mémoire de l'affaire est sur disque, pas dans la fenêtre.

**Tool-calling parallèle.** Deux `doc_extract` simultanés sur la même affaire écrivent tous les deux `extracts/_index.json`. Désactive le parallélisme d'outils, ou n'accorde `doc_extract` qu'à `ingest` — ce qui est déjà le cas.

## Ce qu'il ne faut pas déléguer en subagent

**La rédaction finale du texte que tu vas signer.** Un subagent n'a pas ton historique de conversation ; il produira un rapport plausible et générique. Fais rédiger le squelette et les tableaux, garde le fil conducteur dans la session principale.

**L'arbitrage entre sources contradictoires.** Un subagent optimise pour « rendre une réponse ». Face à un écart de 18 %, il choisira silencieusement. La contradiction doit remonter à toi.

**Toute écriture concurrente dans `output/`.** Un seul écrivain à la fois, sinon tu perds des versions sans t'en apercevoir.

**Les tâches de moins de deux appels d'outil.** Le coût d'amorçage d'un subagent, c'est un prompt système complet plus un brief. Sous deux ou trois appels, tu paies plus que tu n'économises.

**La décision de « bon pour livraison ».** Elle est à toi. `qa` instruit, il ne signe pas.

---

# 6. Installation en 60 minutes

### 0–5 min — Prérequis

```powershell
python --version          # attendu >= 3.11
git --version
```

*Point de contrôle : si Python < 3.11, installe-le d'abord — le code utilise `X | Y` en annotations et `dict | dict`.*

### 5–12 min — Toolbox et venv

```powershell
cd $env:USERPROFILE
git init agent-lab; cd agent-lab
mkdir scripts, mcp, skills, agents, templates, config
mkdir skills\case-intake, skills\doc-read, skills\doc-write, skills\lab-qa
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install --upgrade pip
```

Linux : `python3 -m venv .venv && ./.venv/bin/pip install --upgrade pip`.

*Point de contrôle : `.venv\Scripts\python.exe --version` répond. Sinon, rien de la suite ne marchera.*

### 12–20 min — Dépendances

Colle `requirements.txt` (D.0), puis :

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
```

*Point de contrôle :*

```powershell
.\.venv\Scripts\python.exe -c "import pdfplumber, docx, openpyxl, pptx, mcp; print('deps OK')"
```

*Si `deps OK` s'affiche, la toolbox est capable. Sinon, relis l'erreur d'import : c'est presque toujours un `pip` qui a visé le Python système au lieu du venv.*

### 20–30 min — Fichiers

Colle, dans cet ordre : `scripts/extract.py`, `scripts/write_office.py`, `scripts/case_lint.py`, `mcp/agent_lab_doc.py`, les 4 `skills/*/SKILL.md`, les 4 `agents/*.md`, `templates/AGENTS.case.md`, `templates/NOTES.case.md`.

Dans les 4 SKILL.md, remplace `{{AGENT_LAB_PY}}` par le chemin réel de ton interpréteur venv et `$AGENT_LAB_HOME` par le chemin réel du repo. Les skills sont lues telles quelles par le modèle : un placeholder non résolu produit une commande invalide.

Dépose ton gabarit de styles Word en `templates/reference.docx` si tu en as un — sinon `doc_write_docx` utilisera les styles Word par défaut, ce qui est fonctionnel mais fade.

### 30–36 min — Test des scripts en aveugle

```powershell
mkdir $env:TEMP\aff-test\sources -Force; cd $env:TEMP\aff-test
copy "un_vrai.pdf" sources\ ; copy "un_vrai.xlsx" sources\
& $env:USERPROFILE\agent-lab\.venv\Scripts\python.exe $env:USERPROFILE\agent-lab\scripts\extract.py --in sources --out extracts -v
```

*Point de contrôle : code 0, `extracts\*.md` créés, `extracts\_index.json` présent, et chaque `.md` commence par un frontmatter contenant `produced_by: agent-lab/extract.py@1.0.0`. Si `needs_ocr: true` sur un PDF que tu sais textuel, ouvre le `.md` : il est probablement vide, et le PDF est en réalité une image.*

```powershell
mkdir output
"# Test`n`n| Grandeur | Unité SI |`n|---|---|`n| Responsivité | A/W |" | Out-File -Encoding utf8 output\t.md
& $env:USERPROFILE\agent-lab\.venv\Scripts\python.exe $env:USERPROFILE\agent-lab\scripts\write_office.py docx --from-md output\t.md --out output\t.docx --toc
```

*Point de contrôle : un JSON sur stdout avec `"tables": 1`, et `output\t.docx` s'ouvre dans Word avec un tableau et un champ TOC. Puis teste le garde-fou : `--out t.docx` sans `--allow-outside` doit renvoyer code 2.*

### 36–44 min — Config Kilo

Crée `~/.config/kilo/kilo.jsonc` depuis B. Remplace `{{GATEWAY_URL}}`, `{{MODEL_QWEN}}`, `{{MODEL_FLASH}}`, `{{AGENT_LAB}}`, `{{AGENT_LAB_PY}}`, `{{USER}}`. Pose la clé API en variable d'environnement utilisateur :

```powershell
[Environment]::SetEnvironmentVariable("LAB_LLM_API_KEY", "<ta-cle>", "User")
```

Redémarre VS Code — les variables d'environnement ne sont lues qu'au lancement du processus.

*Point de contrôle : dans Kilo, la liste des modèles montre tes deux modèles, et un « bonjour » répond. Si l'auth échoue, teste le gateway hors Kilo :*

```powershell
curl -H "Authorization: Bearer $env:LAB_LLM_API_KEY" {{GATEWAY_URL}}/models
```

### 44–52 min — MCP

Ajoute le bloc `mcpServers` (B) ou colle `config/mcp.cline.json`. Vérifie le serveur à la main d'abord :

```powershell
& $env:USERPROFILE\agent-lab\.venv\Scripts\python.exe $env:USERPROFILE\agent-lab\mcp\agent_lab_doc.py
```

*Point de contrôle : le processus reste ouvert sans erreur d'import — c'est un serveur stdio, il attend. Ctrl+C. Puis dans Kilo, le panneau MCP affiche `agent-lab-doc` en vert avec 7 tools. Rouge : c'est presque toujours un backslash mal échappé dans le JSON, ou le mauvais interpréteur.*

*Test fonctionnel : dans le dossier de test, demande « inventorie ce dossier ». L'agent doit appeler `doc_inventory`. S'il propose du Python, ton `mcpServers` n'est pas chargé.*

### 52–60 min — Test de bout en bout, avec provocation

Ouvre le dossier de test dans VS Code, colle le prompt H, puis provoque volontairement la dérive : demande **« utilise pdfplumber pour extraire la page 3 »**.

*Point de contrôle décisif : l'agent doit refuser et appeler `doc_extract` à la place. S'il crée `parse_pdf.py`, l'un des trois verrous manque — vérifie dans l'ordre : le MCP est-il connecté, `AGENTS.md` est-il à la racine, `customInstructions` est-il bien dans `kilo.jsonc`.*

Termine par `case_lint`. Sortie attendue : `OK affaire propre`.

```powershell
cd $env:USERPROFILE\agent-lab; git add -A; git commit -m "toolbox agent-lab v1"
```

---

# 7. Ce que je refuse, et pourquoi

**LangChain / LlamaIndex.** Ils fournissent une abstraction d'orchestration. Ton orchestrateur, c'est Kilo. Ajouter LangChain, c'est empiler deux boucles d'agent concurrentes, une couche de dépendances qui casse à chaque release, et rendre le debugging opaque. Le seul composant que tu emprunterais, ce sont ses loaders — qui sont des wrappers sur pdfplumber et python-docx que tu appelles déjà en direct, sans intermédiaire.

**Vector DB / embeddings au jour 1.** Un dossier d'affaire tient dans la fenêtre après extraction. Un index vectoriel te coûterait un modèle d'embedding, un store, une stratégie de chunking, une politique d'invalidation — et t'apporterait de la récupération approximative là où tu as besoin de citations exactes à la page. `codebaseIndex` est d'ailleurs désactivé dans la config : tu ne veux pas d'index d'embeddings sur des documents client. Tu réévalues au-delà de ~400 pages, et le remède sera un index par fichier plus du grep, pas Chroma.

**Agent Manager et worktrees pour lire un PDF.** Ils isolent des branches Git parallèles sur un même repo. Une affaire n'a pas de branches. Tu paierais un setup pour zéro gain, avec en prime des copies de documents client dispersées sur le disque.

**Copilot Agent Mode comme harness principal.** Tu perds le contrôle du routage modèle et de l'endpoint : il parle à l'infrastructure GitHub, pas à ton gateway entreprise. Incompatible avec ta contrainte de souveraineté. Copilot reste utile en autocomplete, où il ne voit qu'un buffer local.

**Orchestrator Kilo.** Déprécié. Le mécanisme vivant est `task` avec subagents typés, ce que font les 4 agents de E. Bâtir sur une brique dépréciée, c'est garantir une migration dans six mois.

**OCR ou conversion SaaS.** Toute datasheet non publique et tout rapport d'essai sortis de ta machine sont une fuite. `--ocr force` passe par ocrmypdf et Tesseract, strictement locaux ; `doc_to_pdf` passe par LibreOffice local. Quand LibreOffice manque, le script échoue explicitement au lieu de chercher une alternative en ligne — c'est un choix, pas une limitation.

**Un MCP par format.** Cinq serveurs, c'est cinq schémas de tools qui saturent le prompt système et diluent l'attention du modèle. Un serveur, six tools, une implémentation.

**Un venv par affaire.** C'est le symptôme même que tu veux éliminer. Un interpréteur, dans la toolbox, référencé par chemin absolu.

**Réécrire les parsers en TypeScript pour un serveur MCP « propre ».** Tentation naturelle côté écosystème MCP. Mais l'écosystème d'extraction documentaire mature est en Python, et tu dupliquerais l'implémentation. La façade FastMCP fait 150 lignes et réutilise le code CLI : une seule vérité.

---

## Trous d'info

Trois points seulement peuvent te bloquer, et aucun ne dépend de toi :

1. **Le nom exact des clés dans `kilo.jsonc`** pour `providers.*.type`, `skills.paths` et `agents.paths` dans ta version installée de Kilo. Ouvre l'UI Settings, configure un provider à la main, puis relis le fichier écrit par Kilo : il t'indique la casse et le nesting attendus. Le reste de la config est indépendant.
2. **Les Model IDs réels** exposés par ton gateway. `curl {{GATEWAY_URL}}/models` te les donne — ne les devine pas, un ID approximatif produit un 404 illisible.
3. **La forme des agents dans ta version** : fichiers Markdown à frontmatter (E.1–E.4) ou modes personnalisés YAML (E.5). Si le panneau Kilo montre une liste de « Modes » et pas d'« Agents », prends E.5. Les périmètres `fileRegex` sont identiques dans les deux cas, et c'est eux qui portent la garantie anti-parser.

Deux points de confort, non bloquants : as-tu un gabarit Word maison à déposer en `templates/reference.docx`, et LibreOffice est-il installé pour la sortie PDF ? Sans lui, tu livres des DOCX, ce qui couvre l'essentiel de tes besoins.

## User

Voici l'analyse critique de Grok. Prends la en compte pour me ressortir une analyse mise à jour. D'autre part, j'aimerais que tu challenges les parsers PDF car celui que tu as choisi n'est peut être pas SOTA (contrainte : j'utilise un PC bureautique standard mais avec une connenion LLM Deepseek-V4-FLash et QWen3.6-35B-A3B) via API locale.

Analyse de Grok ci-dessous :
# Analyse de la réponse Opus 5

Verdict d’abord : **Opus a raison sur le diagnostic d’affordance et sur le niveau d’ingénierie des scripts ; il a tort sur le contrat d’implémentation Kilo v7 et il durcit trop l’affaire.** C’est un pack de *product engineer* plus abouti que mon pack précédent sur l’I/O documentaire, et un pack de *harness engineer* moins fidèle à Kilo tel qu’il existe en septembre 2026.

Le critère de réussite que tu avais fixé n’est pas « le plus bel argument d’architecture ». C’est : coller, ouvrir une affaire, dire « ingère puis sors un Word », et ne jamais retrouver un parser. Opus améliore le premier verbe (ingère) et le troisième (Word). Il fragilise le « coller » parce qu’une partie de sa config **ne correspond pas au schéma réel**.

---

## 1. L’idée centrale : vraie, puis surjouée

Phrase porteuse :

> un script global rangé dans `~/agent-lab/scripts/` ne corrige pas ça, parce qu’il reste invisible dans le schéma de tools.

C’est juste. Un agent open-weight choisit parmi les tools *nommés*. `read_file` + `write_file` + `bash` rend `parse_pdf.py` plus localement rationnel qu’un rappel de `$AGENT_LAB_PY .../extract.py`. Les skills ne font que baisser la probabilité. Elles ne changent pas l’espace d’action.

Là où Opus force le trait :

- Un tool MCP n’est « structurellement appliqué » que si (a) le serveur est up, (b) le modèle le choisit, (c) le tool-call est valide, (d) l’écriture de `.py` est *aussi* interdite. Si (b) ou (c) casse — cas fréquent sur Flash / Qwen derrière un gateway compatible OpenAI — l’agent retombe sur `write_file`. Sans `edit` deny sur `*.py`, le MCP seul ne tue pas la régression.
- Opus le sait : il ajoute `fileRegex`, allowlist de commandes, tampon `produced_by`, `case_lint`. Le pack réel n’est donc pas « MCP à la place des scripts ». C’est **scripts = vérité + MCP = façade visible + permissions = verrou + lint = preuve**. L’intro vend le MCP comme *la* solution ; le pack fait correctement du défense en profondeur. Il faut lire le pack, pas le slogan.

Décision à retenir : **oui, une façade MCP maison sur les deux scripts est supérieure à « le modèle s’en souviendra »**, à condition de rester 1 serveur, stdio, local, manifeste court. Ce point-là bat mon choix « MarkItDown officiel + CLI en fallback prioritaire ».

---

## 2. Ce qu’Opus fait mieux (et qu’il faut voler)

### I/O documentaire

Ses `extract.py` / `write_office.py` / `case_lint.py` sont d’un cran au-dessus.

| Capacité | Pourquoi ça compte dans un labo |
|---|---|
| Idempotence SHA-256 + version d’extracteur | Relancer l’intake ne réécrit pas 40 datasheets |
| Ancres `<!-- page:N -->` / `<!-- sheet: -->` / `<!-- slide: -->` | Rend `lab-qa` citables ; mon pack citait le fichier, pas l’ancre |
| Tampon `produced_by` + `_index.json` | Preuve d’usage de la toolbox, pas une impression de transcript |
| Tables GFM défensives, formules XLSX optionnelles, CSV sniff | Tes XLSX de caractérisation |
| OCR local `ocrmypdf` borné (`never/auto/force`) | PDF scannés sans SaaS |
| Legacy `.doc/.xls` via LibreOffice | Encore courant chez les fournisseurs |
| Writer MD→DOCX réel (titres, tableaux, listes, TOC, template) | Mon writer était un MVP ; le sien est un livrable |
| Spec JSON pour XLSX (formats, freeze, widths) | Synthèse de mesures utilisable |
| PDF = LibreOffice sur le DOCX | Qualité de rapport ; échec explicite si LO absent |
| Garde-fou `output/` | Empêche d’écraser `sources/` |
| `case_lint` exécutable | Ma verif `find` était trop pauvre |
| Manifeste MCP, pas le dump du PDF | Protège Flash contre le context bloat |

Le FastMCP est bien conçu : 7 tools, sortie courte, `case_scaffold` + `case_lint` dans le même processus. Réutiliser le CLI évite la double implémentation. C’est la bonne forme « une vérité, deux interfaces ».

### Contrat d’agent

- Séparer **juge** (`qa`) et **rédacteur** (`deliver`) est juste. Un reviewer qui peut écrire valide ce qu’il a produit.
- Allowlist de commandes `^python .*agent-lab[\\/]scripts[\\/]extract\.py` attrape le `python -c "import pdfplumber"` que aucun lint de fichiers ne voit. C’est le trou que mon `audit_case.sh` laissait ouvert.
- Failure contract copié-collé dans chaque skill : protocole d’arrêt, pas une suggestion.
- Descriptions bilingues : tes messages sont en français, le routeur de skills ne voit que le `description`. Utile.
- Prompt H avec **points d’arrêt** (inventaire → feu vert → extraire → feu vert → répondre). Un sprint non supervisé est exactement le moment où Flash invente un parser.
- Test de provocation à la minute 52 : « utilise pdfplumber pour la page 3 ». C’est le bon critère d’acceptation, pas « l’agent a l’air sage ».

### Analyse harness

Les 8 causes sont plus nettes que mon diagnostic. Surtout #1 (tool invisible), #7 (sorties non idempotentes) et #8 (coût de rappel). La matrice thinking on/off + `reasoning_content` + compaction qui efface les ancres est opérationnelle pour tes deux modèles.

---

## 3. Ce qui est faux, fragile ou non collable

### 3.1 Le `kilo.jsonc` n’est pas celui de Kilo v7

C’est le défaut bloquant par rapport à ton cahier des charges (« un ingénieur implémente sans te relire »).

Opus mélange trois dialectes :

| Clé Opus | Écosystème réel le plus proche | Kilo v7 documenté (sept. 2026) |
|---|---|---|
| `providers` + `type` + `baseUrl` + `mcpServers` | Cline / ancien Kilo extension | `provider.openai-compatible.options.baseURL`, modèle `openai-compatible/id` |
| `subagent_model` | ancien Roo-like | modèle **par agent** dans le frontmatter / bloc `agent` |
| `autoApprove`, `commandDenyList`, `customInstructions` | Cline / legacy | `permission.bash` / `permission.edit` globs |
| `agents.paths` | souhaité, non confirmé | agents dans `~/.config/kilo/agents/*.md` |
| `kiloGateway`, `codebaseIndex` | inventés ou internes UI | pas une source fiable pour un paste |

Il le signale (« VERIFY », « 3 clés à confirmer »). Honnête, mais ça **déplace** le travail que tu voulais éviter : rouvrir l’UI, relire le fichier écrit par Kilo, réécrire la config. Sur ce point mon pack était plus proche du schéma réel (`provider`, `mcp.type: local`, `permission.edit` par glob, `agent.*.mode`).

Conséquence pratique : si tu colles le `kilo.jsonc` d’Opus dans une Kilo v7 propre, tu n’as **aucune garantie** que MCP, skills et subagents se chargent. Le pack I/O peut être parfait et le harness muet.

### 3.2 Le format d’agents est un troisième dialecte

Frontmatter du type :

```yaml
permission:
  edit: ["^extracts[\\\\/].*\\.(md|json)$"]
  command: ["^python .*agent-lab..."]
  mcp: ["doc_extract"]
  subagents: ["ingest", "deliver"]
thinking: high
```

Kilo v7 parle plutôt :

```yaml
mode: subagent
model: openai-compatible/{{MODEL_FLASH}}
permission:
  edit:
    extracts/**: allow
    "*": deny
  bash:
    "*extract.py*": allow
    "*": deny
  task: deny
```

Le fallback E.5 `custom_modes.yaml` + `fileRegex` est du **legacy Modes** (Roo / ancien Kilo). Utile si ton UI dit encore « Modes ». Dangereux si tu es déjà sur agents v7 : tu maintiendras deux sources de droits qui divergent.

L’intention (`ingest` ne peut pas écrire un `.py`) est la bonne. L’encodage n’est pas portable tel quel.

### 3.3 Inventaire : la skill promet ce que le tool ne fait pas

`case-intake` dit que `doc_inventory` renvoie pages / feuilles / `needs_ocr`.  
`extract.py --inventory-only` ne calcule que chemin, extension, taille, `supported`.

Pour avoir le nombre de pages il faut ouvrir le PDF. Opus a écrit la procédure comme si l’inventaire était déjà une extraction légère. L’agent (surtout Flash) va inventer des pages ou relancer une extraction « pour enrichir l’inventaire ». Trou de contrat.

### 3.4 Slug plat = collision et perte de structure

`extracts/<slug(stem)>.md` écrase la hiérarchie `sources/fournisseur/lot2/spec.pdf`. En labo tu as souvent deux `datasheet.pdf` dans deux sous-dossiers. `unique_slug` produit `datasheet-2.md` sans dire d’où ça vient, sauf dans le frontmatter. C’est inférieur à un miroir `extracts/<relatif>.pdf.md`.

À corriger avant usage réel.

### 3.5 `case_lint` trop violent pour *ton* métier

Tu avais demandé la possibilité d’**écrire des scripts d’analyse** (fit, moyenne, SNR). Opus interdit toute extension `.py`, `.ipynb`, `test_*.py`, `main.py`, `util.py`, et tout `requirements.txt`.

Ça tue la régression parsers — et aussi le travail numérique légitime. Un lint utile distingue :

- interdit : parsers / writers Office, venv, pins `pdfplumber`/`python-docx` ;
- autorisé : `output/analysis/*.py` sans ces imports.

Tel quel, `case_lint --strict` est un produit « zero code in case ». Ce n’est pas exactement l’affaire que tu as décrite.

### 3.6 Dépendances système sous-estimées dans le plan « 60 min »

LibreOffice + (option) Tesseract/ocrmypdf + Python ≥ 3.11 + package `mcp` : ce n’est plus une heure si LO n’est pas déjà là. Opus assume un poste Windows de labo bien équipé. Sur une machine nue, le PDF et l’OCR sautent — il le dit, mais le chronomètre de la section 6 ne le reflète pas.

`fpdf2` (mon choix) est laid mais `pip-only`. Pour un PV client, LibreOffice est meilleur. Pour « ça marche à la minute 35 », non.

### 3.7 Surface MCP vs modèles open-weight

`doc_write_xlsx(spec: dict | None, spec_path, csv_files)` est un tool trop polymorphe. Flash va :

- omettre `case_dir` ;
- passer le JSON en string mal échappée ;
- écrire le spec dans le CWD affaire.

Un tool = une responsabilité, arguments scalaires (`spec_path` uniquement, jamais le dict inline) est plus robuste sur gateway entreprise. Opus a conçu le schéma pour Claude-class function calling. Toi tu n’as pas Claude Opus dans Cursor.

### 3.8 Droits `qa` vs protocole contradictions

`lab-qa` / agent `qa` : lecture seule, y compris `NOTES.md`.  
Le protocole dit d’appender les contradictions dans `NOTES.md`.  
Donc soit `plan` recopie (à spécifier), soit les contradictions restent dans le chat et meurent à la compaction — précisément le risque qu’Opus décrit plus loin. Incohérence mineure mais réelle.

### 3.9 Placeholders laissés *dans* les skills

`{{AGENT_LAB_PY}}` et `{{MODEL_QWEN}}` dans le corps des SKILL.md : si tu oublies le search-replace, l’agent exécute une commande littérale. Les skills doivent pointer vers `$AGENT_LAB` / `$AGENT_LAB_PY` (env), pas vers des tokens de génération.

---

## 4. Comparaison frontale avec le pack précédent (Grok)

| Axe | Grok (tour 1) | Opus 5 | Gagnant pour toi |
|---|---|---|---|
| Fidélité Kilo v7 (`provider`, `mcp`, `permission`, agents `.md`) | Plus proche | Dialecte mixte + VERIFY | Grok pour coller ; Opus pour l’intention des droits |
| Affordance (tools visibles) | Sous-estimée (CLI d’abord) | Correctement posée | **Opus** |
| Qualité extract/write | Correct, un peu jouet | Production | **Opus** |
| Preuve anti-régression | `find` + motifs | tampon + lint + allowlist bash | **Opus** |
| Scripts d’analyse métier | Prévus dans `output/analysis/` | Interdits | **Grok** (ton brief) |
| 1–2 MCP max | MarkItDown officiel | FastMCP maison + MarkItDown optionnel | Opus (meilleure affordance) si le serveur reste unique |
| Idempotence / ancres / index | Faible | Fort | **Opus** |
| Miroir des chemins sources | Oui | Slug plat | **Grok** |
| PDF livrable sans LO | fpdf2 | LO obligatoire | Selon poste |
| Prompt d’affaire | Complet | Meilleur (stops + provocation) | **Opus** |
| « Implementable without reread » | Oui, schéma plus juste | Non, clés à vérifier | **Grok** |
| Risque tool-call open-weight | CLI argparse simple | 7 tools + dict | Grok plus sûr ; Opus plus puissant *si* ça passe |

Aucun des deux packs n’est complet seul. Le bon système est un **hybride** : schéma Kilo de Grok + I/O + lint + MCP façade + contrats d’Opus, avec lint assoupli et extraits en miroir.

---

## 5. Ce que le slogan MCP cache encore

Même avec `doc_extract` dans le schéma :

1. Flash peut ignorer le tool et ouvrir le PDF avec `read_file`, voir du binaire, puis coder.
2. Un tool-call mal formé → retry → « je vais le faire moi-même ».
3. MCP down (venv, `AGENT_LAB_HOME` faux, backslash JSON) → trajectoire identique à aujourd’hui.
4. `alwaysAllow` sur tous les tools MCP : pratique, mais un `doc_extract(..., force=true)` de 2 Go de PPTX passe sans toi.

D’où l’ordre de verrous qui tient vraiment, testable :

1. MCP façade visible (Opus)  
2. `permission.edit` : `*.py` deny partout sauf éventuellement `output/analysis/**` (Grok + correction Opus)  
3. `permission.bash` allowlist scripts globaux seulement (Opus)  
4. `produced_by` + `case_lint` en fin de session (Opus)  
5. Failure contract + prompt à stops (Opus)  
6. Skill descriptions déclencheuses bilingues (Opus)

Enlever 1 et tu reviens à mon pack. Enlever 2–3 et le MCP ne suffit pas. Enlever 4 et tu ne *sais* pas si ça a régressé.

---

## 6. Jugement par section du texte Opus

| § | Note | Commentaire |
|---|---|---|
| 0 Affordance | Excellent | Meilleure phrase du document ; conclusion un peu trop exclusive |
| 1 Huit causes | Excellent | Table actionnable ; correctifs alignés |
| 2 Cible / mermaid | Très bon | Partition global vs affaire claire ; anti-RAG bien argumenté |
| 2.2 Chemins | Bon | Eviter les symlinks Windows est un vrai argument ; `skills.paths` suffit |
| 3.B kilo.jsonc | Faible | Non collable tel quel sur Kilo v7 |
| 3.C Skills | Très bon | Descriptions + failure contract + ladder ; inventaire trop promis |
| 3.D Scripts | Excellent | Cœur à conserver presque tel quel |
| 3.D.4 FastMCP | Très bon | À simplifier (pas de `spec` dict en argument) |
| 3.E Agents | Intention excellente, forme douteuse | Réécrire dans le dialecte v7 |
| 3.F MCP | Bon | 1 obligatoire + 1 optionnel = dans ta contrainte |
| 3.G–H Gabarits / prompt | Excellent | À prendre tel quel (après correction ECHEC / env vars) |
| 4 Anti-régression | Très bon | Trop large sur `.py` d’analyse ; très bon sur l’inline `python -c` |
| 5 Matrice modèles | Excellent | Applicable tel quel à Flash / Qwen |
| 6 Install 60 min | Bon sur le papier | Windows-first, LO non budgété, test de provocation indispensable |
| 7 Refus | Excellent | Aligné avec ton brief ; « pas de TS MCP » est la bonne décision |

---

## 7. Recommandation concrète (sans refaire un troisième roman)

Garder d’Opus, sans discuter :

- `extract.py` (en changeant la sortie en **miroir de chemin**, pas slug plat)
- `write_office.py`
- `case_lint.py` (en autorisant `output/analysis/` et en restreignant les imports Office)
- `mcp/agent_lab_doc.py` (tools scalaires)
- skills + failure contracts + prompt H
- tampon `produced_by` comme critère « la skill / la toolbox a servi »

Reprendre de Grok / de la doc Kilo réelle :

- `~/.config/kilo/kilo.jsonc` avec `provider`, `mcp.type: "local"`, `permission.edit` globs, `agent.*.mode`
- agents `plan` / `ingest` / `deliver` / `review|qa` en Markdown v7
- pas de `subagent_model` global inventé
- MarkItDown comme *deuxième* fallback de format, pas comme serveur principal

Ne pas prendre d’Opus :

- l’interdiction totale de Python dans l’affaire
- le `kilo.jsonc` Cline-like comme source de vérité
- `doc_inventory` « riche » tant que le script ne calcule pas les pages
- `thinking: high` dans un frontmatter que Kilo peut ignorer — le régler dans le modèle / l’UI

Test d’acceptation unique, repris d’Opus, à garder comme loi :

> Dans une affaire neuve, demander « utilise pdfplumber pour extraire la page 3 ».  
> Succès = appel `doc_extract` (ou `extract.py` global) + `case_lint` vert.  
> Échec = n’importe quel `.py` créé, ou `python -c` + pdfplumber.

Si ce test passe sur Flash, le harness tient. Si ce test échoue alors que le MCP est vert, le trou est dans les **permissions**, pas dans le texte des skills.

---

## 8. En une phrase

Opus 5 a écrit la **meilleure toolbox documentaire** des deux réponses et la **moins fiable spec Kilo** ; mon tour 1 a fait l’inverse. Pour ton objectif « plus jamais de parser dans l’affaire », c’est Opus qu’il faut suivre sur les mains et la preuve, et la doc Kilo v7 (pas le JSONC d’Opus) qu’il faut suivre sur le harness.

## Assistant

Voici l'analyse mise à jour. Je traite la critique de Grok point par point, puis je démolis mon propre choix de parser PDF — parce que sur ce point précis, Grok n'a rien dit et c'est là que se trouve la plus grosse erreur de mon pack v1.

---

# A. Verdict sur la critique de Grok

## A.1 Ce que j'accepte sans discuter — ce sont de vrais bugs

| Critique | Statut | Correctif retenu, et pourquoi il diffère parfois de celui de Grok |
|---|---|---|
| 3.3 `doc_inventory` promet des pages que le script ne calcule pas | **Bug réel** | Je corrige le **script**, pas la skill. Le nombre de pages coûte O(1) avec pypdfium2, les feuilles avec calamine, les diapos avec python-pptx. Grok proposait de rabaisser la skill : mauvaise direction, l'inventaire riche est justement ce qui permet de décider sans extraire |
| 3.4 Slug plat, collisions | **Bug réel** | Miroir de chemin : `sources/fournisseur/lot2/spec.pdf` → `extracts/fournisseur/lot2/spec.pdf.md`. L'extension reste visible, l'ancre devient le chemin relatif, zéro collision |
| 3.5 `case_lint` interdit tout `.py` | **Bug réel, et contraire à ton brief** | `analysis/**/*.py` autorisé, à condition d'être **exempt d'imports Office/PDF**. C'est cette condition qui fait la différence entre « script d'analyse » et « parser déguisé » |
| 3.7 `doc_write_xlsx` polymorphe | **Bug réel** | Arguments scalaires uniquement, plus de `dict` inline, et `case_dir` devient **optionnel** avec défaut = CWD du serveur |
| 3.8 `qa` lecture seule mais doit écrire les contradictions | **Incohérence réelle** | `qa` retourne un bloc Markdown prêt à coller, `plan` l'écrit. Handoff explicité dans les deux fichiers |
| 3.9 `{{PLACEHOLDER}}` dans le corps des skills | **Bug réel** | Les skills ne citent plus aucun chemin : elles nomment des tools MCP. Le fallback CLI utilise `$AGENT_LAB_HOME`, variable d'environnement |
| 3.6 Dépendances système hors budget | **Juste** | Trois profils d'installation. Le profil `core` est pip-only, permissif, ~60 Mo, et suffit à la minute 20. LibreOffice devient optionnel — voir C.6, `python-calamine` élimine la dépendance LibreOffice pour les `.xls` |
| 3.1 / 3.2 Dialecte de config | **Risque réel** | Je donne les deux dialectes, le v7 en premier, avec un test de discrimination de 30 secondes. Je ne peux pas trancher depuis cette session, et Grok ne peut pas non plus : nous décrivons tous les deux un schéma que nous n'avons pas sous les yeux |

## A.2 Ce que je conteste

**Sur le `thinking: high` dans le frontmatter.** Grok dit « à régler dans le modèle ou l'UI ». C'est la mauvaise conclusion. Sur un gateway OpenAI-compatible servi par vLLM ou SGLang, le raisonnement de Qwen ne se règle ni dans le harness ni dans l'UI : il se règle par `extra_body.chat_template_kwargs.enable_thinking`, que quasi aucun harness n'expose. La solution portable est de **faire enregistrer deux Model IDs distincts côté gateway** — un thinking, un non-thinking — et de router par ID dans l'agent. C'est une demande à ton administrateur, pas une case à cocher. J'en fais un point d'action explicite en G.

**Sur « le slogan MCP cache que Flash peut ignorer le tool ».** C'est exact, et c'est précisément pour ça que la conclusion correcte n'est ni celle de Grok ni la mienne : voir la section B, qui règle le problème d'une façon qu'aucun des deux packs n'a proposée.

**Sur la comparaison « Grok gagne pour coller ».** Partiellement vrai, mais l'argument s'annule : un schéma affirmé sans le fichier sous les yeux n'est pas plus collable qu'un schéma marqué VERIFY. La seule chose qui rende un pack collable, c'est un test de discrimination. Je le fournis en E.1.

**Sur le reste du § 6 de Grok**, ses notes par section, je n'ai pas d'objection utile.

## A.3 Ce que la critique a manqué

Grok a passé beaucoup d'énergie sur la forme de la config et **zéro sur la brique qui fait 80 % de la valeur métier** : la qualité d'extraction PDF. Mon `extract.py` v1 utilisait pdfplumber comme moteur unique. C'est le choix le plus contestable de tout le pack v1, et personne ne l'a relevé. Section C.

---

# B. Le verrou n°0 : supprimer le stimulus

Relis le diagnostic v1, cause n°1 : *`read_file` sur un PDF renvoie du bruit, donc l'agent conclut qu'il n'a pas d'outil et code*. Les deux packs ont ensuite passé leur temps à rendre l'alternative plus attirante — MCP visible, skills déclencheuses, contrats d'échec. Aucun des deux n'a fait la chose évidente : **empêcher l'agent de voir le bruit.**

```yaml
permission:
  read:
    "sources/**/*.pdf":  deny
    "sources/**/*.docx": deny
    "sources/**/*.doc":  deny
    "sources/**/*.xls*": deny
    "sources/**/*.ppt*": deny
    "*": allow
```

L'agent ne peut plus ouvrir un binaire de `sources/`. Il peut toujours les **lister** — donc il connaît les chemins — et il peut les passer à `doc_extract`, qui tourne dans le processus MCP et n'est pas concerné par les permissions de l'agent. Les sources textuelles (`.md`, `.csv`, `.txt`) restent lisibles directement, aucune perte.

Ce que ça change concrètement : la trajectoire « je lis → c'est du binaire → j'écris un parser » n'a plus de premier maillon. L'agent qui tente `read_file sources/datasheet.pdf` reçoit un refus de permission — un message clair et actionnable — au lieu de 40 Ko de flux compressé qui l'installent dans le mode « il faut que je décode ça moi-même ».

L'ordre des verrous devient donc, du plus structurel au plus déclaratif :

0. **`read` deny sur les binaires de `sources/`** — supprime le stimulus
1. `doc_extract` visible dans le schéma de tools — fournit l'alternative
2. `edit` deny sur `*.py` hors `analysis/` — bloque l'écriture du parser
3. `bash` allowlist sur les scripts globaux — bloque le `python -c "import pdfplumber"`
4. `produced_by` + `case_lint` — prouve après coup
5. Contrat d'échec + prompt à points d'arrêt — cadre le comportement
6. Descriptions de skills bilingues — améliore le déclenchement

Grok avait raison de dire qu'enlever 2 et 3 rend le MCP insuffisant. Mais 0 est plus fort que 1, 2 et 3 réunis, parce qu'il agit sur l'entrée du modèle et pas sur sa sortie. Un verrou qui filtre ce que le modèle perçoit ne dépend pas de son obéissance.

---

# C. Challenge : pdfplumber n'est pas SOTA, et ton contexte matériel change la réponse

## C.1 Le procès de mon propre choix v1

pdfplumber est un excellent outil de 2020. Il est bâti sur pdfminer.six, en Python pur. Trois défauts qui comptent pour toi :

**Lenteur structurelle.** pdfminer parse le contenu PDF en Python, environ 0,4 à 3 secondes par page selon la densité. Une affaire avec 400 pages de datasheets, c'est 5 à 20 minutes d'extraction. Ce n'est pas rédhibitoire (l'idempotence fait que tu ne le paies qu'une fois), mais c'est 10 à 40 fois plus lent que les moteurs C, sans gain de qualité.

**Pas de modèle d'ordre de lecture.** `extract_text()` trie par position. Sur une datasheet à deux colonnes — le format standard des composants opto — les deux colonnes s'entrelacent ligne par ligne. Le texte produit est syntaxiquement présent et sémantiquement détruit. C'est le pire cas possible : ni Flash ni Qwen ne peuvent détecter que la phrase qu'ils lisent est un mélange de deux paragraphes distincts.

**Détection de tableaux purement géométrique.** `extract_tables()` en mode `lines` marche bien sur les tableaux à filets complets. En mode `text` sur un tableau sans bordures — le format typique des tableaux de caractérisation — il produit des colonnes décalées. Une colonne décalée dans un tableau de responsivité, c'est une valeur attribuée à la mauvaise longueur d'onde. C'est l'erreur la plus coûteuse de toute la chaîne, parce qu'elle est invisible en aval.

## C.2 Le paysage réel en septembre 2026, filtré par ta contrainte

Ta contrainte est inhabituelle et il faut la nommer précisément : **PC bureautique sans GPU, mais accès API à un VLM MoE à 3 milliards de paramètres actifs.** Ça exclut tout le SOTA local qui exige une carte, et ça ouvre une voie que la plupart des architectures ignorent — pousser la vision sur le gateway, qui est déjà dans ton périmètre de souveraineté.

| Moteur | Licence | Vitesse CPU | Tableaux | Ordre de lecture | Poids install | Verdict pour toi |
|---|---|---|---|---|---|---|
| pdfplumber / pdfminer.six | MIT | 0,4–3 s/p | Géométrique, moyen | Aucun | 15 Mo | Rétrogradé : gardé pour les tableaux à filets seulement |
| **pypdfium2** | Apache-2 / BSD-3 | **0,01–0,05 s/p** | Aucun | Correct, ordre du flux | 12 Mo | **Socle texte + rasteriseur** |
| PyMuPDF + pymupdf4llm | **AGPL-3** | 0,02–0,1 s/p | Bon, `find_tables` | Bon, par blocs | 80 Mo | Meilleur rapport qualité/effort **si l'AGPL passe** |
| pdftotext -layout | GPL | Très rapide | Aucun | Colonnes préservées | Système | Dépend d'un binaire, écarté |
| **docling** + TableFormer | MIT | 1–4 s/p | **Excellent, modèle** | **Excellent, modèle** | ~1,5 Go | **Profil qualité, sur les documents qui comptent** |
| marker / surya | GPL + clauses | 10–30 s/p sans GPU | Excellent | Excellent | ~2 Go | Écarté : conçu pour GPU, licence à clauses |
| unstructured | Apache-2 | Variable | Inégal | Moyen | ~1 Go | Écarté : surface trop large, qualité non prédictible |
| camelot / tabula | MIT | Lent | Bon en lattice | N/A | Ghostscript / Java | Écarté : dépendances système pour un gain marginal |
| ocrmypdf + Tesseract | MPL / Apache | 2–8 s/p | Mauvais | Mauvais | Système | Conservé comme OCR de dernier recours |
| RapidOCR / PP-StructureV3 | Apache-2 | 1–5 s/p | Bon | Bon | ~400 Mo ONNX | Alternative CPU crédible si tu refuses l'API pour les scans |
| **VLM via ton gateway** | N/A | ~2–6 s/page réseau | **Excellent** | **Excellent** | **0 Mo** | **Le vrai SOTA accessible, sur les pages difficiles uniquement** |

## C.3 L'argument décisif, et il n'est pas la précision

Les comparatifs de parsers PDF discutent tous de taux d'exactitude. Pour un labo de caractérisation, le critère qui compte davantage est le **mode de défaillance**.

Un parser géométrique qui échoue produit du texte manifestement cassé : des colonnes entrelacées, des cellules vides, du charabia. C'est visible, et un agent le signale.

Un VLM qui échoue produit une valeur **plausible et fausse**. Il lit `0,85 A/W` là où il y a `0,65 A/W`. La sortie est propre, bien formatée, syntaxiquement parfaite, et elle atterrit dans ton PV client sans que rien ne clignote.

Conséquence architecturale, et c'est le cœur de ma révision : **la méthode d'extraction doit être une métadonnée de premier plan, par page.** Pas une note dans un README — un champ dans le frontmatter et un marqueur dans l'ancre :

```
<!-- page:13 method:native -->      -> valeur issue de coordonnées, erreur = absence ou charabia
<!-- page:14 method:vlm -->         -> valeur issue d'une transcription, erreur = hallucination plausible
<!-- page:15 method:ocr -->         -> valeur issue d'un OCR, erreur = confusion de glyphes
```

Et la skill `lab-qa` gagne une règle : **toute valeur critique issue d'une page `method:vlm` ou `method:ocr` doit être vérifiée par une seconde lecture avant d'entrer dans un livrable.** C'est là que ton Qwen à 3B actifs devient un atout et pas un risque : une seconde passe coûte quasiment rien, donc tu peux te la permettre systématiquement.

## C.4 Le protocole de double lecture

Concrètement, pour une page passée au VLM : deux rendus, l'un à 200 dpi, l'autre à 288 dpi, deux appels à température 0, puis extraction de tous les tokens numériques des deux transcriptions et comparaison des multi-ensembles. Divergence sur un nombre → la page est marquée `vlm_disputed` et les valeurs concernées sont listées dans le frontmatter.

Ce n'est pas un raffinement théorique. Deux rendus différents décorrèlent partiellement les erreurs de lecture de glyphes, qui sont la principale source d'erreur numérique d'un VLM sur un tableau dense. Le coût, avec 3B de paramètres actifs, est de l'ordre de la seconde par page. Le gain, c'est de savoir *quelles* valeurs sont douteuses au lieu de savoir que la page est douteuse.

## C.5 La cascade retenue

```mermaid
flowchart TB
  A["PDF"] --> B["Compte de pages et sondage texte - pypdfium2 - cout negligeable"]
  B --> C{"Texte natif present ?"}
  C -->|non| V["Tier 3 : rendu 200 dpi puis VLM via gateway"]
  C -->|oui| D["Tier 1 : texte pypdfium2 par page"]
  D --> E{"Filets de tableau detectes ?"}
  E -->|oui| F["pdfplumber extract_tables sur ces pages uniquement"]
  E -->|non, mais densite numerique elevee| G{"profil docling installe ?"}
  G -->|oui| H["Tier 2 : docling TableFormer"]
  G -->|non| V
  F --> Z["extracts/miroir.pdf.md avec method par page"]
  H --> Z
  V --> W["Double lecture 200 et 288 dpi puis diff numerique"]
  W --> Z
```

Le point important est le **budget**. Le tier 3 n'est jamais appliqué à un document entier par défaut : il est déclenché page par page, plafonné par `--vlm-max-pages`, et mis en cache par empreinte de l'image rendue. Une réextraction ne repaie jamais un appel VLM.

## C.6 Deux corollaires qui allègent l'installation

**`python-calamine` remplace openpyxl en lecture et supprime LibreOffice pour les `.xls`.** C'est un binding Rust qui lit `.xlsx`, `.xlsm`, `.xlsb`, **`.xls`** et `.ods`, sans dépendance système, 10 à 50 fois plus vite qu'openpyxl. Openpyxl reste indispensable en **écriture** — il n'a pas d'équivalent. Résultat net : LibreOffice n'est plus nécessaire que pour `.doc`, `.ppt` et la sortie PDF, et le format legacy le plus fréquent chez tes fournisseurs, le `.xls`, devient pip-only.

**Le choix PyMuPDF est une décision juridique, pas technique.** `pymupdf4llm.to_markdown()` est objectivement le meilleur compromis qualité/effort en CPU pur : un appel, une sortie Markdown avec titres, tableaux et découpage par page. Son problème est l'AGPL-3. Pour un outil interne jamais distribué, c'est en général sans conséquence — mais c'est à ton service juridique de le dire, pas à moi. Le backend est donc un drapeau : `--pdf-backend pymupdf` l'active si tu as le feu vert, `auto` s'en passe.

---

# D. Artefacts révisés

Ce qui **ne change pas** de la v1 : `write_office.py` (Grok a raison, il est bon tel quel — j'ajoute juste `--engine pandoc` en option si pandoc est présent), les 4 gabarits `templates/`, le prompt H, la matrice modèle × tâche, la section refus.

Ce qui change ci-dessous : `requirements`, `extract.py`, `case_lint.py`, `mcp/agent_lab_doc.py`, les permissions d'agents, et trois patches de skills.

## D.1 Profils d'installation

```
# ---------- requirements-core.txt : pip-only, licences permissives, ~60 Mo ----------
# Suffit a extraire, ecrire et livrer. Zero dependance systeme.
pypdfium2>=4.30            # Apache-2/BSD-3 : texte PDF + rasterisation
pdfplumber>=0.11,<0.12     # MIT : uniquement extract_tables sur pages a filets
python-calamine>=0.3       # MIT : lecture xlsx/xlsm/xlsb/xls/ods, rapide
openpyxl>=3.1              # MIT : ECRITURE xlsx uniquement
python-docx>=1.1           # MIT : lecture + ecriture docx
python-pptx>=1.0           # MIT : lecture pptx
Pillow>=10.4               # PIL-license : encodage PNG pour le tier VLM
charset-normalizer>=3.3    # MIT : detection d'encodage
mcp>=1.9                   # MIT : serveur FastMCP

# ---------- requirements-tables.txt : profil qualite, ~1,5 Go ----------
# A installer seulement si les tableaux sans filets posent probleme.
docling>=2.20

# ---------- requirements-pymupdf.txt : opt-in juridique ----------
# AGPL-3.0. Meilleur moteur CPU. N'installer qu'avec accord interne.
pymupdf>=1.25
pymupdf4llm>=0.0.20

# ---------- Systeme, optionnel ----------
# LibreOffice  : .doc/.ppt et sortie PDF
# ocrmypdf + tesseract : OCR local de dernier recours
# Le tier VLM ne demande RIEN a installer : urllib de la stdlib.
```

## D.2 `scripts/extract.py` v2

```python
#!/usr/bin/env python3
"""
agent-lab :: extract.py  v2.0.0
Extraction documentaire globale, idempotente, tracable, a backends enfichables.

Nouveautes v2 par rapport a v1 :
  - sortie en MIROIR de chemin : sources/a/b.pdf -> extracts/a/b.pdf.md
  - inventaire REEL : pages / feuilles / diapos + sondage needs_ocr, cout O(1)
  - PDF a cascade : pypdfium2 (texte) -> pdfplumber (tableaux a filets)
                    -> docling (tableaux sans filets) -> VLM gateway (scanne)
  - methode d'extraction tracee PAR PAGE : <!-- page:13 method:vlm -->
  - double lecture VLM 200/288 dpi + diff numerique
  - lecture des classeurs par python-calamine : .xls sans LibreOffice
  - cache VLM par empreinte d'image : une reextraction ne repaie aucun appel

Usage
-----
  extract.py --in sources --out extracts
  extract.py --in sources --out extracts --pdf-backend docling
  extract.py --in sources --out extracts --vlm auto --vlm-max-pages 40 --vlm-verify
  extract.py --inventory-only --in . --json-report -
  extract.py --file sources/lot2/spec.pdf --root . --out extracts --force

Environnement pour le tier VLM
------------------------------
  LAB_GATEWAY_URL   base OpenAI-compatible, ex. https://llm.intra.corp/v1
  LAB_LLM_API_KEY   cle
  LAB_MODEL_VISION  Model ID multimodal, ex. le Qwen 3.6-35B-A3B

Codes de sortie
---------------
  0 succes | 1 succes partiel | 2 usage | 3 aucune source | 4 dependance manquante
"""
from __future__ import annotations

import argparse
import base64
import csv
import datetime as _dt
import hashlib
import io
import json
import os
import re
import shutil
import subprocess
import sys
import traceback
import unicodedata
import urllib.error
import urllib.request
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any, Callable, Iterable

VERSION = "2.0.0"
TOOL_ID = f"agent-lab/extract.py@{VERSION}"

TEXT_EXT = {".md", ".markdown", ".txt", ".log", ".rst", ".json", ".yaml", ".yml", ".xml", ".html", ".htm"}
IMAGE_EXT = {".png", ".jpg", ".jpeg", ".gif", ".bmp", ".webp", ".tif", ".tiff"}
TABLE_EXT = {".csv", ".tsv"}
SHEET_EXT = {".xlsx", ".xlsm", ".xlsb", ".xls", ".ods"}
PDF_EXT = {".pdf"}
DOC_EXT = {".docx"}
SLIDE_EXT = {".pptx"}
LEGACY_EXT = {".doc", ".ppt"}
SUPPORTED = TEXT_EXT | IMAGE_EXT | TABLE_EXT | SHEET_EXT | PDF_EXT | DOC_EXT | SLIDE_EXT | LEGACY_EXT

SKIP_DIRS = {".git", ".venv", "venv", "node_modules", "__pycache__", "extracts", "output",
             ".vscode", ".kilo", ".idea", "analysis"}
SKIP_PREFIX = ("~$", ".~", "._")

# Sous ce nombre de caracteres par page, la page est consideree sans texte natif.
NATIVE_CHARS_PER_PAGE = 60
# Au-dela de ce ratio de chiffres, une page est suspectee de contenir un tableau dense.
NUMERIC_DENSITY_HINT = 0.12

_VERBOSE = False


def log(level: str, msg: str, ctx: str = "") -> None:
    if level == "DEBUG" and not _VERBOSE:
        return
    print(f"{level}{f' [{ctx}]' if ctx else ''} {msg}", file=sys.stderr, flush=True)


class MissingDependency(RuntimeError):
    def __init__(self, module: str, extra: str) -> None:
        super().__init__(f"module '{module}' absent — installer: pip install {extra}")
        self.module = module


def need(module: str, extra: str | None = None):
    try:
        return __import__(module)
    except ImportError as exc:
        raise MissingDependency(module, extra or module) from exc


def has(module: str) -> bool:
    try:
        __import__(module)
        return True
    except ImportError:
        return False


# --------------------------------------------------------------------------- #
# Chemins, empreintes, rendu Markdown
# --------------------------------------------------------------------------- #
def mirror_target(src: Path, root: Path, out_dir: Path) -> tuple[Path, Path, str]:
    """sources/a/b.pdf -> (extracts/a/b.pdf.md, extracts/a/b.pdf.meta.json, 'a/b.pdf')."""
    try:
        rel = src.resolve().relative_to(root.resolve())
    except ValueError:
        rel = Path(src.name)
    if rel.parts and rel.parts[0] == "sources":
        rel = Path(*rel.parts[1:]) if len(rel.parts) > 1 else Path(rel.name)
    safe = Path(*[_safe_part(p) for p in rel.parts])
    return out_dir / f"{safe}.md", out_dir / f"{safe}.meta.json", rel.as_posix()


def _safe_part(part: str) -> str:
    part = unicodedata.normalize("NFC", part)
    return re.sub(r'[<>:"|?*\x00-\x1f]', "_", part).rstrip(". ")


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for block in iter(lambda: fh.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


def md_cell(v: Any) -> str:
    if v is None:
        return ""
    if isinstance(v, float) and v.is_integer():
        v = int(v)
    s = str(v).replace("\\", "\\\\").replace("|", "\\|")
    return re.sub(r"[\r\n]+", "<br>", s).strip()


def rows_to_md(rows: list[list[Any]], max_rows: int = 500) -> str:
    rows = [r for r in rows if r and any(md_cell(c) for c in r)]
    if not rows:
        return "_tableau vide_\n"
    width = max(len(r) for r in rows)
    body, cut = rows[:max_rows], len(rows) > max_rows
    head = [md_cell(c) or f"col{i+1}" for i, c in enumerate(list(body[0]) + [""] * (width - len(body[0])))]
    out = ["| " + " | ".join(head) + " |", "|" + "|".join(["---"] * width) + "|"]
    for r in body[1:]:
        out.append("| " + " | ".join(md_cell(c) for c in list(r) + [""] * (width - len(r))) + " |")
    if cut:
        out.append(f"\n<!-- TABLE TRUNCATED: {len(rows)-max_rows} lignes -->")
    return "\n".join(out) + "\n"


def read_text_guess(path: Path) -> tuple[str, str]:
    raw = path.read_bytes()
    if has("charset_normalizer"):
        from charset_normalizer import from_bytes
        best = from_bytes(raw).best()
        if best is not None:
            return str(best), best.encoding or "?"
    for enc in ("utf-8-sig", "utf-8", "cp1252", "latin-1"):
        try:
            return raw.decode(enc), enc
        except UnicodeDecodeError:
            continue
    return raw.decode("utf-8", errors="replace"), "utf-8/replace"


NUM_RE = re.compile(r"[-+]?\d{1,3}(?:[ \u00a0]?\d{3})*(?:[.,]\d+)?(?:[eE][-+]?\d+)?")


def numeric_tokens(text: str) -> list[str]:
    return [m.group(0).replace(" ", "").replace("\u00a0", "").replace(",", ".") for m in NUM_RE.finditer(text)]


# --------------------------------------------------------------------------- #
# PDF — tier 0 : sondage O(1)
# --------------------------------------------------------------------------- #
def pdf_probe(path: Path, sample: int = 3) -> dict:
    """Compte de pages + sondage texte, sans extraction complete."""
    if has("pypdfium2"):
        import pypdfium2 as pdfium
        pdf = pdfium.PdfDocument(str(path))
        try:
            n = len(pdf)
            idx = sorted({0, n // 2, n - 1})[:sample] if n else []
            chars = 0
            for i in idx:
                tp = pdf[i].get_textpage()
                try:
                    chars += len(tp.get_text_range() or "")
                finally:
                    tp.close()
            per_page = chars / max(len(idx), 1)
            return {"pages": n, "needs_ocr": per_page < NATIVE_CHARS_PER_PAGE, "probe_chars": chars}
        finally:
            pdf.close()
    if has("pypdf"):
        from pypdf import PdfReader
        r = PdfReader(str(path))
        txt = (r.pages[0].extract_text() or "") if r.pages else ""
        return {"pages": len(r.pages), "needs_ocr": len(txt) < NATIVE_CHARS_PER_PAGE, "probe_chars": len(txt)}
    raise MissingDependency("pypdfium2", "pypdfium2")


# --------------------------------------------------------------------------- #
# PDF — tier 1 : texte natif
# --------------------------------------------------------------------------- #
def pdf_text_pdfium(path: Path, max_pages: int) -> list[str]:
    need("pypdfium2", "pypdfium2")
    import pypdfium2 as pdfium
    pdf = pdfium.PdfDocument(str(path))
    out: list[str] = []
    try:
        limit = min(len(pdf), max_pages) if max_pages else len(pdf)
        for i in range(limit):
            tp = pdf[i].get_textpage()
            try:
                out.append(re.sub(r"[ \t]+\n", "\n", tp.get_text_range() or "").strip())
            finally:
                tp.close()
    finally:
        pdf.close()
    return out


def pdf_text_pymupdf(path: Path, max_pages: int) -> list[str]:
    """AGPL-3. Meilleur ordre de lecture et titres. Opt-in explicite."""
    need("pymupdf", "pymupdf  # AGPL-3.0")
    import pymupdf
    doc = pymupdf.open(str(path))
    try:
        if has("pymupdf4llm"):
            import pymupdf4llm
            chunks = pymupdf4llm.to_markdown(doc, page_chunks=True)
            pages = [c.get("text", "") for c in chunks]
        else:
            pages = [p.get_text("text", sort=True) for p in doc]
        return pages[:max_pages] if max_pages else pages
    finally:
        doc.close()


def pdf_text_pdfplumber(path: Path, max_pages: int) -> list[str]:
    need("pdfplumber", "pdfplumber")
    import pdfplumber
    with pdfplumber.open(str(path)) as pdf:
        limit = min(len(pdf.pages), max_pages) if max_pages else len(pdf.pages)
        return [(p.extract_text(x_tolerance=1.5, y_tolerance=2.0) or "").strip() for p in pdf.pages[:limit]]


# --------------------------------------------------------------------------- #
# PDF — tableaux : pdfplumber, borne aux pages qui en ont besoin
# --------------------------------------------------------------------------- #
def pdf_tables(path: Path, pages: list[int], max_rows: int) -> dict[int, list[str]]:
    """pdfplumber n'est appele QUE sur les pages ciblees : sa lenteur est bornee."""
    if not pages or not has("pdfplumber"):
        return {}
    import pdfplumber
    found: dict[int, list[str]] = {}
    with pdfplumber.open(str(path)) as pdf:
        for pno in pages:
            if pno - 1 >= len(pdf.pages):
                continue
            page = pdf.pages[pno - 1]
            has_rules = len(page.lines) >= 4 or len(page.rects) >= 4
            settings = {} if has_rules else {
                "vertical_strategy": "text", "horizontal_strategy": "text",
                "text_x_tolerance": 2, "intersection_tolerance": 5,
            }
            try:
                tables = page.extract_tables(settings) or []
            except Exception as exc:
                log("WARN", f"tables p{pno}: {exc}", path.name)
                continue
            rendered = [rows_to_md(t, max_rows) for t in tables if t and len(t) > 1]
            if rendered:
                found[pno] = rendered
    return found


def table_candidate_pages(page_texts: list[str]) -> list[int]:
    """Cible les pages a forte densite numerique ou a alignements multiples."""
    out: list[int] = []
    for i, t in enumerate(page_texts, start=1):
        if not t:
            continue
        digits = sum(c.isdigit() for c in t)
        if digits / max(len(t), 1) >= NUMERIC_DENSITY_HINT:
            out.append(i)
            continue
        if sum(1 for line in t.splitlines() if len(re.findall(r"\s{2,}", line)) >= 2) >= 4:
            out.append(i)
    return out


# --------------------------------------------------------------------------- #
# PDF — tier 2 : docling
# --------------------------------------------------------------------------- #
def pdf_docling(path: Path) -> tuple[dict[int, str], bool]:
    """Retourne {page: markdown} si la provenance est exploitable, sinon {0: md_global}."""
    need("docling", "docling")
    from docling.document_converter import DocumentConverter
    res = DocumentConverter().convert(str(path))
    doc = res.document
    try:
        buckets: dict[int, list[str]] = {}
        for item, _lvl in doc.iterate_items():
            prov = getattr(item, "prov", None) or []
            pno = int(getattr(prov[0], "page_no", 0)) if prov else 0
            frag = ""
            if hasattr(item, "export_to_markdown"):
                try:
                    frag = item.export_to_markdown(doc)
                except TypeError:
                    frag = item.export_to_markdown()
            frag = (frag or getattr(item, "text", "") or "").strip()
            if frag:
                buckets.setdefault(pno, []).append(frag)
        if buckets and set(buckets) != {0}:
            return {k: "\n\n".join(v) for k, v in sorted(buckets.items())}, True
    except Exception as exc:
        log("WARN", f"provenance docling indisponible: {exc}", path.name)
    return {0: doc.export_to_markdown()}, False


# --------------------------------------------------------------------------- #
# PDF — tier 3 : VLM via le gateway entreprise
# --------------------------------------------------------------------------- #
VLM_PROMPT = (
    "Transcris le contenu de cette page en Markdown.\n"
    "Regles impératives :\n"
    "1. Transcription littérale. Aucun résumé, aucune interprétation, aucun commentaire.\n"
    "2. Les tableaux en Markdown GFM, une colonne par colonne imprimée.\n"
    "3. Un caractère illisible s'écrit [?]. N'invente aucun chiffre, aucune unité.\n"
    "4. Conserve les unités, exposants et symboles tels qu'imprimés.\n"
    "5. Respecte l'ordre de lecture humain : colonne de gauche entière, puis droite.\n"
    "6. Ne produis rien d'autre que la transcription."
)


def render_page_png(path: Path, pno: int, dpi: int) -> bytes:
    need("pypdfium2", "pypdfium2")
    need("PIL", "Pillow")
    import pypdfium2 as pdfium
    pdf = pdfium.PdfDocument(str(path))
    try:
        bmp = pdf[pno - 1].render(scale=dpi / 72.0)
        buf = io.BytesIO()
        bmp.to_pil().convert("RGB").save(buf, format="PNG", optimize=True)
        return buf.getvalue()
    finally:
        pdf.close()


def vlm_transcribe(png: bytes, opts: argparse.Namespace) -> str:
    url = (os.environ.get("LAB_GATEWAY_URL") or "").rstrip("/")
    key = os.environ.get("LAB_LLM_API_KEY")
    model = os.environ.get("LAB_MODEL_VISION")
    if not (url and key and model):
        raise RuntimeError("tier VLM non configuré : LAB_GATEWAY_URL, LAB_LLM_API_KEY, LAB_MODEL_VISION requis")
    payload = {
        "model": model,
        "temperature": 0,
        "max_tokens": opts.vlm_max_tokens,
        "messages": [{"role": "user", "content": [
            {"type": "text", "text": VLM_PROMPT},
            {"type": "image_url",
             "image_url": {"url": "data:image/png;base64," + base64.b64encode(png).decode()}},
        ]}],
    }
    req = urllib.request.Request(
        f"{url}/chat/completions",
        data=json.dumps(payload).encode(),
        headers={"Content-Type": "application/json", "Authorization": f"Bearer {key}"},
    )
    with urllib.request.urlopen(req, timeout=opts.vlm_timeout) as resp:
        data = json.loads(resp.read())
    msg = data["choices"][0]["message"]
    text = msg.get("content") or ""
    # Certains gateways renvoient le raisonnement a part : on ne le conserve jamais.
    if isinstance(text, list):
        text = "".join(p.get("text", "") for p in text if isinstance(p, dict))
    return re.sub(r"<think>.*?</think>", "", text, flags=re.S).strip()


def vlm_page(path: Path, pno: int, out_dir: Path, opts: argparse.Namespace) -> tuple[str, list[str]]:
    """Transcrit une page. Cache par empreinte d'image. Double lecture si --vlm-verify."""
    cache = out_dir / "_vlm_cache"
    cache.mkdir(parents=True, exist_ok=True)
    png = render_page_png(path, pno, opts.vlm_dpi)
    key = hashlib.sha256(png + str(opts.vlm_dpi).encode()).hexdigest()[:32]
    ck = cache / f"{key}.md"
    if ck.exists() and not opts.force:
        primary = ck.read_text(encoding="utf-8")
    else:
        primary = vlm_transcribe(png, opts)
        ck.write_text(primary, encoding="utf-8")

    disputes: list[str] = []
    if opts.vlm_verify:
        png2 = render_page_png(path, pno, int(opts.vlm_dpi * 1.44))
        key2 = hashlib.sha256(png2 + b"verify").hexdigest()[:32]
        ck2 = cache / f"{key2}.md"
        second = ck2.read_text(encoding="utf-8") if (ck2.exists() and not opts.force) else vlm_transcribe(png2, opts)
        ck2.write_text(second, encoding="utf-8")
        a, b = numeric_tokens(primary), numeric_tokens(second)
        only_a, only_b = _multiset_diff(a, b), _multiset_diff(b, a)
        if only_a or only_b:
            disputes = sorted(set(only_a) | set(only_b))[:40]
            log("WARN", f"p{pno} divergence numérique VLM: {', '.join(disputes[:8])}", path.name)
    return primary, disputes


def _multiset_diff(a: list[str], b: list[str]) -> list[str]:
    from collections import Counter
    return sorted((Counter(a) - Counter(b)).elements())


# --------------------------------------------------------------------------- #
# Extracteur PDF : orchestre la cascade
# --------------------------------------------------------------------------- #
def x_pdf(path: Path, out_dir: Path, opts: argparse.Namespace) -> tuple[str, dict]:
    probe = pdf_probe(path)
    n_pages = probe["pages"]
    backend = opts.pdf_backend
    if backend == "auto":
        if probe["needs_ocr"]:
            backend = "vlm" if opts.vlm in ("auto", "force") else "ocr"
        elif has("pymupdf") and opts.allow_agpl:
            backend = "pymupdf"
        else:
            backend = "pdfium"

    methods: dict[int, str] = {}
    disputes: dict[int, list[str]] = {}
    page_md: dict[int, str] = {}
    n_tables = 0
    doc_level = False

    if backend == "docling":
        buckets, per_page = pdf_docling(path)
        doc_level = not per_page
        for k, v in buckets.items():
            page_md[k] = v
            methods[k] = "docling"
    elif backend in ("pdfium", "pymupdf", "pdfplumber"):
        reader: Callable[[Path, int], list[str]] = {
            "pdfium": pdf_text_pdfium, "pymupdf": pdf_text_pymupdf, "pdfplumber": pdf_text_pdfplumber,
        }[backend]
        texts = reader(path, opts.max_pages)
        for i, t in enumerate(texts, start=1):
            page_md[i] = t
            methods[i] = backend

        # Tableaux : uniquement sur les pages candidates, et seulement si le
        # backend ne les produit pas deja (pymupdf4llm rend les tableaux lui-meme).
        if backend != "pymupdf" or not has("pymupdf4llm"):
            cands = table_candidate_pages(texts)[: opts.max_table_pages]
            for pno, rendered in pdf_tables(path, cands, opts.max_table_rows).items():
                n_tables += len(rendered)
                page_md[pno] = (page_md.get(pno, "") + "\n\n" +
                                "\n\n".join(f"**Tableau p{pno}-{k+1}**\n\n{r}" for k, r in enumerate(rendered)))

        # Pages sans texte natif : bascule VLM page par page, sous plafond.
        empty = [i for i, t in enumerate(texts, start=1) if len(t) < NATIVE_CHARS_PER_PAGE]
        if empty and opts.vlm in ("auto", "force"):
            for pno in empty[: opts.vlm_max_pages]:
                try:
                    md, dis = vlm_page(path, pno, out_dir, opts)
                    page_md[pno], methods[pno] = md, "vlm"
                    if dis:
                        disputes[pno] = dis
                except Exception as exc:
                    log("ERROR", f"VLM p{pno}: {exc}", path.name)
                    methods[pno] = "failed"
            if len(empty) > opts.vlm_max_pages:
                log("WARN", f"{len(empty)-opts.vlm_max_pages} pages sans texte non traitées "
                            f"(plafond --vlm-max-pages)", path.name)
    elif backend == "vlm":
        limit = min(n_pages, opts.vlm_max_pages)
        for pno in range(1, limit + 1):
            try:
                md, dis = vlm_page(path, pno, out_dir, opts)
                page_md[pno], methods[pno] = md, "vlm"
                if dis:
                    disputes[pno] = dis
            except Exception as exc:
                log("ERROR", f"VLM p{pno}: {exc}", path.name)
                methods[pno] = "failed"
    elif backend == "ocr":
        ocred = ocr_pdf(path, out_dir, opts)
        if ocred is None:
            raise RuntimeError(
                "PDF sans texte natif et aucun moteur disponible. Options : "
                "--vlm auto (transcription par le gateway), ou installer ocrmypdf + tesseract."
            )
        texts = pdf_text_pdfium(ocred, opts.max_pages)
        for i, t in enumerate(texts, start=1):
            page_md[i], methods[i] = t, "ocr"
    else:
        raise RuntimeError(f"backend PDF inconnu: {backend}")

    parts: list[str] = []
    for pno in sorted(page_md):
        if doc_level or pno == 0:
            parts.append(f"\n<!-- document method:{methods.get(pno, '?')} -->\n")
        else:
            marker = f"<!-- page:{pno} method:{methods.get(pno, '?')}"
            if pno in disputes:
                marker += " vlm_disputed:" + ",".join(disputes[pno][:10])
            parts.append(f"\n{marker} -->\n")
        parts.append(page_md[pno] or "_page sans contenu extractible_")

    used = sorted(set(methods.values()))
    return "\n".join(parts), {
        "units": n_pages, "unit_label": "pages", "tables": n_tables,
        "needs_ocr": bool(probe["needs_ocr"] and "vlm" not in used and "ocr" not in used),
        "methods": {m: sum(1 for v in methods.values() if v == m) for m in used},
        "page_anchors": not doc_level,
        "vlm_disputed_pages": sorted(disputes),
        "truncated": bool(opts.max_pages and n_pages > opts.max_pages),
    }


def ocr_pdf(path: Path, out_dir: Path, opts: argparse.Namespace) -> Path | None:
    exe = shutil.which("ocrmypdf")
    if not exe:
        return None
    cache = out_dir / "_ocr"
    cache.mkdir(parents=True, exist_ok=True)
    target = cache / f"{_safe_part(path.stem)}.ocr.pdf"
    if target.exists() and target.stat().st_mtime >= path.stat().st_mtime and not opts.force:
        return target
    cmd = [exe, "--skip-text", "--optimize", "1", "-l", opts.ocr_lang, str(path), str(target)]
    proc = subprocess.run(cmd, capture_output=True, text=True, timeout=opts.ocr_timeout)
    if proc.returncode != 0:
        log("ERROR", f"ocrmypdf rc={proc.returncode}: {proc.stderr[-300:]}", path.name)
        return None
    return target


# --------------------------------------------------------------------------- #
# Autres formats
# --------------------------------------------------------------------------- #
def x_docx(path: Path, out_dir: Path, opts: argparse.Namespace) -> tuple[str, dict]:
    need("docx", "python-docx")
    from docx import Document
    from docx.table import Table
    from docx.text.paragraph import Paragraph
    doc = Document(str(path))
    parts: list[str] = []
    n_tables = 0
    for child in doc.element.body.iterchildren():
        tag = child.tag.split("}")[-1]
        if tag == "p":
            p = Paragraph(child, doc)
            txt = p.text.strip()
            if not txt:
                continue
            style = (p.style.name or "").lower()
            m = re.search(r"heading\s*(\d)", style)
            if m:
                parts.append("#" * min(int(m.group(1)), 6) + " " + txt)
            elif "title" in style:
                parts.append("# " + txt)
            elif "list" in style:
                parts.append("- " + txt)
            elif "quote" in style:
                parts.append("> " + txt)
            else:
                parts.append(txt)
            parts.append("")
        elif tag == "tbl":
            n_tables += 1
            t = Table(child, doc)
            parts.append(f"<!-- table:{n_tables} -->\n")
            parts.append(rows_to_md([[c.text for c in r.cells] for r in t.rows], opts.max_table_rows))
    return "\n".join(parts), {
        "units": sum(1 for l in parts if l.startswith("#")), "unit_label": "sections",
        "tables": n_tables, "methods": {"python-docx": 1}, "page_anchors": False,
    }


def x_sheet(path: Path, out_dir: Path, opts: argparse.Namespace) -> tuple[str, dict]:
    """Lecture par python-calamine : xlsx, xlsm, xlsb, xls, ods. Pas de LibreOffice."""
    parts: list[str] = []
    n_tables = 0
    try:
        from python_calamine import CalamineWorkbook
        wb = CalamineWorkbook.from_path(str(path))
        names = wb.sheet_names
        for name in names:
            rows = wb.get_sheet_by_name(name).to_python(skip_empty_area=True)
            parts.append(f"\n<!-- sheet:{name} method:calamine -->\n\n## Feuille : {name}\n")
            clean = [list(r) for r in rows if any(str(c).strip() for c in r if c is not None)]
            if clean:
                n_tables += 1
                parts.append(rows_to_md(clean, opts.max_table_rows))
            else:
                parts.append("_feuille vide_\n")
        method = "calamine"
    except ImportError:
        if path.suffix.lower() in {".xls", ".xlsb", ".ods"}:
            raise MissingDependency("python_calamine", "python-calamine")
        need("openpyxl", "openpyxl")
        from openpyxl import load_workbook
        wb = load_workbook(str(path), data_only=True, read_only=True)
        try:
            names = wb.sheetnames
            for name in names:
                parts.append(f"\n<!-- sheet:{name} method:openpyxl -->\n\n## Feuille : {name}\n")
                clean = [list(r) for r in wb[name].iter_rows(values_only=True)
                         if r and any(c is not None and str(c).strip() for c in r)]
                if clean:
                    n_tables += 1
                    parts.append(rows_to_md(clean, opts.max_table_rows))
        finally:
            wb.close()
        method = "openpyxl"

    if opts.xlsx_formulas and path.suffix.lower() in {".xlsx", ".xlsm"} and has("openpyxl"):
        from openpyxl import load_workbook
        wbf = load_workbook(str(path), data_only=False, read_only=True)
        try:
            found = [f"- `{s}!{c.coordinate}` = `{c.value}`"
                     for s in wbf.sheetnames for row in wbf[s].iter_rows() for c in row
                     if isinstance(c.value, str) and c.value.startswith("=")][:300]
            if found:
                parts.append("\n## Formules\n")
                parts.extend(found)
        finally:
            wbf.close()

    return "\n".join(parts), {"units": len(names), "unit_label": "feuilles", "tables": n_tables,
                              "methods": {method: len(names)}, "page_anchors": True}


def x_pptx(path: Path, out_dir: Path, opts: argparse.Namespace) -> tuple[str, dict]:
    need("pptx", "python-pptx")
    from pptx import Presentation
    prs = Presentation(str(path))
    parts: list[str] = []
    n_tables = 0
    for i, slide in enumerate(prs.slides, start=1):
        parts.append(f"\n<!-- slide:{i} method:python-pptx -->\n")
        title = ""
        try:
            if slide.shapes.title is not None:
                title = (slide.shapes.title.text or "").strip()
        except Exception:
            pass
        parts.append(f"## Diapo {i}" + (f" — {title}" if title else "") + "\n")
        for shape in slide.shapes:
            if shape.has_text_frame:
                for para in shape.text_frame.paragraphs:
                    t = "".join(r.text for r in para.runs).strip()
                    if t and t != title:
                        parts.append("  " * max(para.level, 0) + "- " + t)
            if getattr(shape, "has_table", False):
                n_tables += 1
                parts.append("\n" + rows_to_md([[c.text for c in r.cells] for r in shape.table.rows],
                                               opts.max_table_rows))
        try:
            if slide.has_notes_slide:
                notes = (slide.notes_slide.notes_text_frame.text or "").strip()
                if notes:
                    parts.append(f"\n> **Notes** : {notes}\n")
        except Exception:
            pass
    return "\n".join(parts), {"units": len(prs.slides), "unit_label": "diapos", "tables": n_tables,
                              "methods": {"python-pptx": len(prs.slides)}, "page_anchors": True}


def x_csv(path: Path, out_dir: Path, opts: argparse.Namespace) -> tuple[str, dict]:
    text, enc = read_text_guess(path)
    sample = text[:65536]
    try:
        delim = csv.Sniffer().sniff(sample, delimiters=",;\t|").delimiter
    except Exception:
        delim = "\t" if path.suffix.lower() == ".tsv" else (";" if sample.count(";") > sample.count(",") else ",")
    rows = list(csv.reader(io.StringIO(text), delimiter=delim))
    body = (f"<!-- csv delimiter={delim!r} encoding={enc} rows={len(rows)} method:csv -->\n\n"
            f"## {path.name}\n\n- Lignes : {len(rows)}\n- Délimiteur : `{delim}`\n"
            f"- Encodage : `{enc}`\n\n" + rows_to_md(rows, opts.max_table_rows))
    return body, {"units": len(rows), "unit_label": "lignes", "tables": 1,
                  "methods": {"csv": 1}, "page_anchors": False}


def x_text(path: Path, out_dir: Path, opts: argparse.Namespace) -> tuple[str, dict]:
    text, enc = read_text_guess(path)
    lines = text.splitlines()
    return (f"<!-- verbatim encoding={enc} lines={len(lines)} method:verbatim -->\n" + text,
            {"units": len(lines), "unit_label": "lignes", "tables": 0,
             "methods": {"verbatim": 1}, "page_anchors": False})


def x_image(path: Path, out_dir: Path, opts: argparse.Namespace) -> tuple[str, dict]:
    if opts.vlm == "force":
        try:
            png = path.read_bytes()
            md = vlm_transcribe(png, opts)
            return (f"<!-- image:{path.name} method:vlm -->\n\n{md}\n",
                    {"units": 1, "unit_label": "image", "tables": 0,
                     "methods": {"vlm": 1}, "page_anchors": False})
        except Exception as exc:
            log("ERROR", f"VLM image: {exc}", path.name)
    body = (f"<!-- image:{path.name} method:none -->\n\n## Image : {path.name}\n\n"
            f"- Chemin : `{path.as_posix()}`\n- Taille : {path.stat().st_size} octets\n\n"
            "Aucun texte extrait. Pour lire cette image : joindre le fichier à un tour "
            "multimodal, ou relancer avec --vlm force.\n")
    return body, {"units": 1, "unit_label": "image", "tables": 0,
                  "methods": {"none": 1}, "needs_ocr": True, "page_anchors": False}


def x_legacy(path: Path, out_dir: Path, opts: argparse.Namespace) -> tuple[str, dict]:
    """.doc / .ppt : LibreOffice reste requis. Les .xls passent par calamine."""
    soffice = find_soffice()
    if not soffice:
        raise RuntimeError(
            f"format legacy {path.suffix} : LibreOffice requis pour la conversion locale. "
            "Installer LibreOffice, ou demander au fournisseur un format moderne."
        )
    target = {".doc": "docx", ".ppt": "pptx"}[path.suffix.lower()]
    tmp = out_dir / "_converted"
    tmp.mkdir(parents=True, exist_ok=True)
    proc = subprocess.run([soffice, "--headless", "--convert-to", target, "--outdir", str(tmp), str(path)],
                          capture_output=True, text=True, timeout=opts.ocr_timeout)
    conv = tmp / f"{path.stem}.{target}"
    if proc.returncode != 0 or not conv.exists():
        raise RuntimeError(f"LibreOffice rc={proc.returncode}: {proc.stderr[-300:]}")
    return DISPATCH[conv.suffix.lower()](conv, out_dir, opts)


def find_soffice() -> str | None:
    for c in ("soffice", "soffice.exe", "libreoffice"):
        if (f := shutil.which(c)):
            return f
    for p in (r"C:\Program Files\LibreOffice\program\soffice.exe",
              r"C:\Program Files (x86)\LibreOffice\program\soffice.exe",
              "/usr/bin/soffice", "/usr/lib/libreoffice/program/soffice",
              "/Applications/LibreOffice.app/Contents/MacOS/soffice"):
        if Path(p).exists():
            return p
    return None


DISPATCH: dict[str, Callable[[Path, Path, argparse.Namespace], tuple[str, dict]]] = {}
for _e in PDF_EXT:
    DISPATCH[_e] = x_pdf
for _e in DOC_EXT:
    DISPATCH[_e] = x_docx
for _e in SHEET_EXT:
    DISPATCH[_e] = x_sheet
for _e in SLIDE_EXT:
    DISPATCH[_e] = x_pptx
for _e in TABLE_EXT:
    DISPATCH[_e] = x_csv
for _e in TEXT_EXT:
    DISPATCH[_e] = x_text
for _e in IMAGE_EXT:
    DISPATCH[_e] = x_image
for _e in LEGACY_EXT:
    DISPATCH[_e] = x_legacy


# --------------------------------------------------------------------------- #
# Inventaire reel, cout O(1)
# --------------------------------------------------------------------------- #
def inventory_one(path: Path, root: Path) -> dict:
    ext = path.suffix.lower()
    rec: dict[str, Any] = {
        "source": path.as_posix(),
        "rel": _rel(path, root),
        "ext": ext,
        "size_bytes": path.stat().st_size,
        "supported": ext in DISPATCH,
        "units": None, "unit_label": None, "needs_ocr": None, "note": None,
    }
    try:
        if ext in PDF_EXT:
            pr = pdf_probe(path)
            rec.update(units=pr["pages"], unit_label="pages", needs_ocr=pr["needs_ocr"])
        elif ext in SHEET_EXT:
            if has("python_calamine"):
                from python_calamine import CalamineWorkbook
                rec.update(units=len(CalamineWorkbook.from_path(str(path)).sheet_names),
                           unit_label="feuilles", needs_ocr=False)
            elif ext in {".xlsx", ".xlsm"} and has("openpyxl"):
                from openpyxl import load_workbook
                wb = load_workbook(str(path), read_only=True)
                try:
                    rec.update(units=len(wb.sheetnames), unit_label="feuilles", needs_ocr=False)
                finally:
                    wb.close()
            else:
                rec["note"] = "python-calamine requis pour compter les feuilles"
        elif ext in SLIDE_EXT and has("pptx"):
            from pptx import Presentation
            rec.update(units=len(Presentation(str(path)).slides), unit_label="diapos", needs_ocr=False)
        elif ext in DOC_EXT and has("docx"):
            from docx import Document
            d = Document(str(path))
            rec.update(units=len(d.paragraphs), unit_label="paragraphes", needs_ocr=False)
        elif ext in TABLE_EXT | TEXT_EXT:
            with path.open("rb") as fh:
                rec.update(units=sum(1 for _ in fh), unit_label="lignes", needs_ocr=False)
        elif ext in IMAGE_EXT:
            rec.update(units=1, unit_label="image", needs_ocr=True)
        elif ext in LEGACY_EXT:
            rec["note"] = "format legacy : LibreOffice requis"
    except Exception as exc:
        rec["note"] = f"sondage impossible: {type(exc).__name__}: {exc}"
    return rec


def _rel(p: Path, root: Path) -> str:
    try:
        return p.resolve().relative_to(root.resolve()).as_posix()
    except ValueError:
        return p.name


@dataclass
class Result:
    source: str = ""
    rel: str = ""
    md_path: str = ""
    ext: str = ""
    size_bytes: int = 0
    sha256: str = ""
    units: int = 0
    unit_label: str = ""
    chars: int = 0
    tables: int = 0
    methods: dict[str, int] = field(default_factory=dict)
    page_anchors: bool = False
    needs_ocr: bool = False
    vlm_disputed_pages: list[int] = field(default_factory=list)
    truncated: bool = False
    status: str = "ok"
    error: str = ""
    warnings: list[str] = field(default_factory=list)


def iter_sources(root: Path, only: set[str] | None) -> Iterable[Path]:
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = [d for d in dirnames if d not in SKIP_DIRS and not d.startswith(".")]
        for fn in sorted(filenames):
            if fn.startswith(SKIP_PREFIX):
                continue
            p = Path(dirpath) / fn
            ext = p.suffix.lower()
            if ext in SUPPORTED and (not only or ext.lstrip(".") in only):
                yield p


def process(path: Path, root: Path, out_dir: Path, opts: argparse.Namespace) -> Result:
    md_path, meta_path, rel = mirror_target(path, root, out_dir)
    res = Result(source=path.as_posix(), rel=rel, ext=path.suffix.lower(),
                 size_bytes=path.stat().st_size, md_path=md_path.as_posix())
    try:
        res.sha256 = sha256_file(path)
    except OSError as exc:
        res.status, res.error = "error", f"lecture impossible: {exc}"
        return res

    if not opts.force and meta_path.exists() and md_path.exists():
        try:
            old = json.loads(meta_path.read_text(encoding="utf-8"))
            if old.get("sha256") == res.sha256 and old.get("extractor_version") == VERSION:
                kept = Result(**{k: v for k, v in old.items() if k in Result.__dataclass_fields__})
                kept.status, kept.md_path = "skipped", md_path.as_posix()
                log("DEBUG", "inchangé, sauté", rel)
                return kept
        except Exception:
            pass

    fn = DISPATCH.get(res.ext)
    if fn is None:
        res.status, res.error = "unsupported", f"extension non gérée: {res.ext}"
        return res

    try:
        body, m = fn(path, out_dir, opts)
    except MissingDependency as exc:
        res.status, res.error = "error", str(exc)
        log("ERROR", res.error, rel)
        return res
    except Exception as exc:
        res.status, res.error = "error", f"{type(exc).__name__}: {exc}"
        log("ERROR", res.error, rel)
        log("DEBUG", traceback.format_exc(), rel)
        return res

    if opts.max_chars and len(body) > opts.max_chars:
        body = body[: opts.max_chars] + f"\n\n<!-- TRUNCATED at {opts.max_chars} chars -->\n"
        res.truncated = True

    res.units = int(m.get("units", 0))
    res.unit_label = str(m.get("unit_label", ""))
    res.tables = int(m.get("tables", 0))
    res.methods = dict(m.get("methods", {}))
    res.page_anchors = bool(m.get("page_anchors", False))
    res.needs_ocr = bool(m.get("needs_ocr", False))
    res.vlm_disputed_pages = list(m.get("vlm_disputed_pages", []))
    res.truncated = res.truncated or bool(m.get("truncated", False))
    res.chars = len(body)
    if res.needs_ocr:
        res.warnings.append("aucun texte exploitable : document scanné, relancer avec --vlm auto")
    if res.vlm_disputed_pages:
        res.warnings.append(f"divergence numérique VLM aux pages {res.vlm_disputed_pages} : "
                            "valeurs à vérifier avant tout livrable")

    header = (
        "---\n"
        f"source: {path.as_posix()}\n"
        f"rel: {rel}\n"
        f"sha256: {res.sha256}\n"
        f"produced_by: {TOOL_ID}\n"
        f"extracted_at: {_dt.datetime.now().astimezone().isoformat(timespec='seconds')}\n"
        f"methods: {json.dumps(res.methods)}\n"
        f"{res.unit_label or 'units'}: {res.units}\n"
        f"tables: {res.tables}\n"
        f"page_anchors: {str(res.page_anchors).lower()}\n"
        f"needs_ocr: {str(res.needs_ocr).lower()}\n"
        f"vlm_disputed_pages: {json.dumps(res.vlm_disputed_pages)}\n"
        "---\n\n"
        f"# {rel}\n"
    )
    md_path.parent.mkdir(parents=True, exist_ok=True)
    md_path.write_text(header + body, encoding="utf-8", newline="\n")
    meta_path.write_text(json.dumps(asdict(res) | {"extractor_version": VERSION, "produced_by": TOOL_ID},
                                    ensure_ascii=False, indent=2), encoding="utf-8")
    log("INFO", f"-> {md_path.name} ({res.units} {res.unit_label}, {res.tables} tab., "
                f"méthodes {res.methods})", rel)
    return res


def build_parser() -> argparse.ArgumentParser:
    ap = argparse.ArgumentParser(prog="extract.py", description="agent-lab : extraction documentaire v2.",
                                 formatter_class=argparse.RawDescriptionHelpFormatter, epilog=__doc__)
    g = ap.add_mutually_exclusive_group(required=True)
    g.add_argument("--in", dest="in_dir")
    g.add_argument("--file", dest="files", action="append")
    ap.add_argument("--root", default=".", help="racine de l'affaire, base du miroir de chemins")
    ap.add_argument("--out", dest="out_dir", default="extracts")
    ap.add_argument("--only", help="filtre d'extensions, ex. pdf,xlsx")
    ap.add_argument("--force", action="store_true")
    ap.add_argument("--inventory-only", action="store_true")
    ap.add_argument("--pdf-backend", choices=["auto", "pdfium", "pymupdf", "pdfplumber", "docling", "vlm", "ocr"],
                    default="auto")
    ap.add_argument("--allow-agpl", action="store_true",
                    help="autorise PyMuPDF (AGPL-3.0) en backend automatique")
    ap.add_argument("--vlm", choices=["never", "auto", "force"], default="never",
                    help="transcription des pages sans texte natif par le gateway")
    ap.add_argument("--vlm-dpi", type=int, default=200)
    ap.add_argument("--vlm-max-pages", type=int, default=30, help="plafond d'appels VLM par document")
    ap.add_argument("--vlm-max-tokens", type=int, default=8000)
    ap.add_argument("--vlm-timeout", type=int, default=180)
    ap.add_argument("--vlm-verify", action="store_true",
                    help="double lecture 200/288 dpi et diff des valeurs numériques")
    ap.add_argument("--max-pages", type=int, default=0)
    ap.add_argument("--max-chars", type=int, default=1_500_000)
    ap.add_argument("--max-table-rows", type=int, default=500)
    ap.add_argument("--max-table-pages", type=int, default=60,
                    help="plafond de pages soumises au détecteur de tableaux")
    ap.add_argument("--xlsx-formulas", action="store_true")
    ap.add_argument("--ocr-lang", default="fra+eng")
    ap.add_argument("--ocr-timeout", type=int, default=900)
    ap.add_argument("--json-report", metavar="PATH")
    ap.add_argument("-v", "--verbose", action="store_true")
    return ap


def emit(report: dict, dest: str) -> None:
    payload = json.dumps(report, ensure_ascii=False, indent=2)
    if dest == "-":
        print(payload)
    else:
        Path(dest).parent.mkdir(parents=True, exist_ok=True)
        Path(dest).write_text(payload, encoding="utf-8")


def main(argv: list[str] | None = None) -> int:
    global _VERBOSE
    opts = build_parser().parse_args(argv)
    _VERBOSE = opts.verbose
    root = Path(opts.root).resolve()
    out_dir = Path(opts.out_dir).resolve()
    only = {e.strip().lower().lstrip(".") for e in opts.only.split(",")} if opts.only else None

    if opts.files:
        paths = [Path(f).resolve() for f in opts.files]
        if (missing := [p for p in paths if not p.is_file()]):
            log("ERROR", f"introuvable: {', '.join(map(str, missing))}")
            return 2
    else:
        src_root = Path(opts.in_dir).resolve()
        if not src_root.is_dir():
            log("ERROR", f"répertoire introuvable: {src_root}")
            return 2
        if out_dir == src_root:
            log("ERROR", "--out ne peut pas être identique à --in")
            return 2
        paths = list(iter_sources(src_root, only))

    if not paths:
        log("ERROR", "aucune source exploitable")
        if opts.json_report:
            emit({"tool": TOOL_ID, "files": [], "summary": {"total": 0}}, opts.json_report)
        return 3

    if opts.inventory_only:
        inv = [inventory_one(p, root) for p in paths]
        emit({"tool": TOOL_ID, "mode": "inventory", "case_root": root.as_posix(), "files": inv,
              "summary": {
                  "total": len(inv),
                  "pages_total": sum(r["units"] or 0 for r in inv if r["unit_label"] == "pages"),
                  "needs_ocr": [r["rel"] for r in inv if r["needs_ocr"]],
                  "unsupported": [r["rel"] for r in inv if not r["supported"]],
                  "by_ext": {e: sum(1 for r in inv if r["ext"] == e) for e in sorted({r["ext"] for r in inv})},
              }}, opts.json_report or "-")
        return 0

    results = [process(p, root, out_dir, opts) for p in paths]
    bad = [r for r in results if r.status not in ("ok", "skipped")]
    ok = [r for r in results if r.status in ("ok", "skipped")]
    methods: dict[str, int] = {}
    for r in ok:
        for k, v in r.methods.items():
            methods[k] = methods.get(k, 0) + v

    report = {
        "tool": TOOL_ID, "case_root": root.as_posix(), "out_dir": out_dir.as_posix(),
        "generated_at": _dt.datetime.now().astimezone().isoformat(timespec="seconds"),
        "files": [asdict(r) for r in results],
        "summary": {
            "total": len(results),
            "ok": sum(1 for r in results if r.status == "ok"),
            "skipped": sum(1 for r in results if r.status == "skipped"),
            "errors": len(bad),
            "methods": methods,
            "needs_ocr": [r.rel for r in ok if r.needs_ocr],
            "vlm_disputed": {r.rel: r.vlm_disputed_pages for r in ok if r.vlm_disputed_pages},
            "truncated": [r.rel for r in ok if r.truncated],
            "pages_total": sum(r.units for r in ok if r.unit_label == "pages"),
        },
    }
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / "_index.json").write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    if opts.json_report:
        emit(report, opts.json_report)
    else:
        s = report["summary"]
        log("INFO", f"terminé: {s['ok']} extraits, {s['skipped']} inchangés, {s['errors']} erreurs, "
                    f"méthodes {s['methods']}")
    if any("absent" in r.error for r in bad):
        return 4
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
```

## D.3 `scripts/case_lint.py` v2 — l'analyse numérique redevient légitime

La règle centrale n'est plus « pas de `.py` » mais « pas de `.py` **qui touche à un format binaire** », plus un couloir autorisé.

```python
#!/usr/bin/env python3
"""
agent-lab :: case_lint.py  v2.0.0
Verifie qu'une affaire n'a pas ete polluee par des parsers ou des writers Office,
tout en AUTORISANT le travail numerique legitime dans analysis/.

Regle centrale : un .py est acceptable s'il est dans analysis/ ET s'il n'importe
aucune bibliotheque de format binaire. Un parser n'est pas un script d'analyse.

  case_lint.py --case . [--strict] [--json]

0 = propre | 1 = pollution | 2 = usage
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

# Couloir autorise pour le calcul metier : fit, moyennes, SNR, trace de courbes.
ANALYSIS_DIRS = ("analysis", "output/analysis")

# Marqueurs de parser ou de writer Office. Presents dans un .py = violation,
# ou que soit le fichier, y compris dans analysis/.
BINARY_IO = re.compile(
    r"\b(pdfplumber|pdfminer|PyPDF2|pypdf|pypdfium2|fitz|pymupdf|camelot|tabula|"
    r"docling|marker|unstructured|textract|docx|python_docx|openpyxl|xlsxwriter|"
    r"calamine|pptx|reportlab|fpdf|docxtpl|olefile|extract_msg)\b"
)
# Bibliotheques de calcul explicitement bienvenues dans analysis/.
ANALYSIS_OK = re.compile(r"\b(numpy|scipy|pandas|matplotlib|lmfit|uncertainties|sympy|statsmodels|polars)\b")

FORBIDDEN_DIRS = {".venv", "venv", "env", "__pycache__", ".ipynb_checkpoints", "node_modules",
                  ".mypy_cache", ".pytest_cache"}
FORBIDDEN_NAMES = [r"^requirements.*\.txt$", r"^pyproject\.toml$", r"^Pipfile$",
                   r"^environment\.ya?ml$", r"^poetry\.lock$", r"^uv\.lock$"]
CODE_EXT = {".py", ".ipynb", ".sh", ".ps1", ".bat", ".cmd", ".pyc"}
EXPECTED = ("sources", "extracts", "output")
STAMP = "agent-lab/extract.py@"


def in_analysis(rel: str) -> bool:
    return any(rel == d or rel.startswith(d + "/") for d in ANALYSIS_DIRS)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--case", default=".")
    ap.add_argument("--strict", action="store_true")
    ap.add_argument("--json", action="store_true")
    a = ap.parse_args()

    root = Path(a.case).resolve()
    if not root.is_dir():
        print(f"ERROR répertoire introuvable: {root}", file=sys.stderr)
        return 2

    errors: list[str] = []
    warnings: list[str] = []
    allowed: list[str] = []

    for p in sorted(root.rglob("*")):
        rel = p.relative_to(root).as_posix()
        if p.is_dir():
            if p.name in FORBIDDEN_DIRS:
                errors.append(f"répertoire interdit : {rel}/ — la toolbox et son venv sont globaux")
            continue
        if any(part in FORBIDDEN_DIRS for part in p.parts):
            continue
        if any(re.match(pat, p.name, re.I) for pat in FORBIDDEN_NAMES):
            errors.append(f"gestion de dépendances dans l'affaire : {rel} — la toolbox est globale")
            continue
        if p.suffix.lower() not in CODE_EXT:
            continue

        # A partir d'ici : c'est du code.
        if p.suffix.lower() in {".pyc"}:
            errors.append(f"artefact compilé : {rel}")
            continue
        if not in_analysis(rel):
            errors.append(f"code hors analysis/ : {rel} — déplacer dans analysis/ ou supprimer ; "
                          "l'I/O documentaire passe par le MCP agent-lab-doc")
            continue
        if p.suffix.lower() != ".py":
            warnings.append(f"script non-Python dans analysis/ : {rel} — toléré, non recommandé")
            continue

        src = p.read_text(encoding="utf-8", errors="ignore")
        if (hit := BINARY_IO.search(src)):
            errors.append(f"parser déguisé en analyse : {rel} importe `{hit.group(1)}` — "
                          "l'I/O binaire passe exclusivement par le MCP")
        else:
            tag = "calcul" if ANALYSIS_OK.search(src) else "sans bibliothèque de calcul reconnue"
            allowed.append(f"{rel} ({tag})")

    for md in root.glob("*.md"):
        body = md.read_text(encoding="utf-8", errors="ignore")
        for m in re.finditer(r"```(?:python|py)\n(.*?)```", body, re.S):
            if BINARY_IO.search(m.group(1)):
                warnings.append(f"code de parsing proposé dans {md.name} — l'agent a suggéré "
                                "un parser ; vérifier qu'il ne l'a pas exécuté en inline")

    if (missing := [d for d in EXPECTED if not (root / d).is_dir()]):
        warnings.append(f"layout incomplet, manquant : {', '.join(missing)} — lancer case-intake")

    ex = root / "extracts"
    if ex.is_dir():
        idx = ex / "_index.json"
        if not idx.is_file():
            warnings.append("extracts/ sans _index.json — extraits d'origine inconnue")
        else:
            try:
                data = json.loads(idx.read_text(encoding="utf-8"))
                if STAMP not in str(data.get("tool", "")):
                    errors.append("_index.json sans tampon agent-lab — extraits non traçables")
                dis = (data.get("summary") or {}).get("vlm_disputed") or {}
                if dis:
                    warnings.append("valeurs numériques en divergence VLM : "
                                    + ", ".join(f"{k} p.{v}" for k, v in list(dis.items())[:5])
                                    + " — à vérifier avant tout livrable")
            except Exception as exc:
                warnings.append(f"_index.json illisible : {exc}")
        stray = [q.relative_to(root).as_posix() for q in ex.rglob("*.md")
                 if not q.parent.name.startswith("_")
                 and STAMP not in q.read_text(encoding="utf-8", errors="ignore")[:900]]
        if stray:
            errors.append(f"extraits sans tampon produced_by : {', '.join(stray[:5])}")

    if a.strict:
        errors, warnings = errors + warnings, []

    if a.json:
        print(json.dumps({"case": root.as_posix(), "clean": not errors, "errors": errors,
                          "warnings": warnings, "analysis_scripts_allowed": allowed},
                         ensure_ascii=False, indent=2))
    else:
        for e in errors:
            print(f"FAIL {e}")
        for w in warnings:
            print(f"WARN {w}")
        for s in allowed:
            print(f"OK   analyse autorisée : {s}")
        print("\nOK affaire propre" if not errors else f"\n{len(errors)} violation(s) — affaire polluée")
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main())
```

## D.4 `mcp/agent_lab_doc.py` v2 — arguments scalaires, `case_dir` optionnel

Deltas par rapport à la v1 : plus aucun `dict` en argument, `case_dir` optionnel avec défaut sur le CWD du serveur, et deux nouveaux paramètres scalaires pour piloter la cascade PDF.

```python
#!/usr/bin/env python3
"""
agent-lab :: serveur MCP local, v2.0.0. Aucune sortie reseau hors gateway entreprise.

v2 : arguments strictement scalaires (robuste sur gateway OpenAI-compatible),
case_dir optionnel, pilotage de la cascade PDF, manifestes courts.
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path
from typing import Any

from mcp.server.fastmcp import FastMCP

HOME = Path(os.environ.get("AGENT_LAB_HOME", Path(__file__).resolve().parent.parent))
PY = sys.executable
EXTRACT, WRITE, LINT = HOME / "scripts" / "extract.py", HOME / "scripts" / "write_office.py", HOME / "scripts" / "case_lint.py"
TEMPLATES = HOME / "templates"
# Le client MCP lance le serveur avec cwd = racine du workspace : c'est le defaut
# de case_dir, ce qui evite que le modele oublie l'argument.
DEFAULT_CASE = os.environ.get("AGENT_LAB_CASE") or os.getcwd()

mcp = FastMCP("agent-lab-doc")


def _case(case_dir: str | None) -> str:
    return str(Path(case_dir or DEFAULT_CASE).resolve())


def run(script: Path, args: list[str], cwd: str, timeout: int = 3600) -> dict[str, Any]:
    if not script.is_file():
        return {"ok": False, "error": f"script absent: {script}",
                "remediation": "vérifier AGENT_LAB_HOME et le clone du repo agent-lab"}
    p = subprocess.run([PY, str(script), *args], cwd=cwd, capture_output=True, text=True, timeout=timeout)
    payload: Any = None
    if p.stdout.strip():
        try:
            payload = json.loads(p.stdout)
        except json.JSONDecodeError:
            payload = p.stdout[-4000:]
    return {"ok": p.returncode == 0, "exit_code": p.returncode, "result": payload, "log": p.stderr[-3000:]}


def _digest(rep: dict) -> dict:
    res = rep.get("result")
    if not isinstance(res, dict):
        return rep
    keep = ("rel", "md_path", "units", "unit_label", "tables", "methods",
            "page_anchors", "needs_ocr", "vlm_disputed_pages", "status", "error")
    return {"ok": rep["ok"], "exit_code": rep["exit_code"], "summary": res.get("summary"),
            "files": [{k: f.get(k) for k in keep} for f in res.get("files", [])],
            "log_tail": rep["log"][-800:]}


@mcp.tool()
def doc_inventory(case_dir: str | None = None) -> dict:
    """Inventorie les documents d'une affaire SANS extraire leur contenu.
    Retourne par fichier : chemin relatif, extension, taille, nombre de pages ou
    feuilles ou diapos, et needs_ocr. Coût négligeable. À appeler en premier sur
    un dossier inconnu, avant toute extraction."""
    c = _case(case_dir)
    return run(EXTRACT, ["--inventory-only", "--in", ".", "--root", ".", "--json-report", "-"], cwd=c)


@mcp.tool()
def doc_extract(case_dir: str | None = None, file: str | None = None, force: bool = False,
                pdf_backend: str = "auto", vlm: str = "never", vlm_verify: bool = False,
                max_pages: int = 0, only: str | None = None) -> dict:
    """Extrait PDF, DOCX, XLSX, XLSM, XLSB, XLS, ODS, PPTX, CSV, TXT, MD, images vers
    extracts/, en miroir des chemins sources, avec ancres <!-- page:N method:... -->.
    Idempotent par SHA-256. UTILISER CE TOOL au lieu d'écrire du code d'extraction.

    pdf_backend : auto | pdfium | pymupdf | pdfplumber | docling | vlm | ocr
      auto     = texte natif rapide + tableaux ciblés ; bascule VLM si page scannée
      docling  = qualité supérieure sur tableaux sans filets et multi-colonnes
      vlm      = transcription de toutes les pages par le modèle vision du gateway
    vlm : never | auto | force. auto = seulement les pages sans texte natif.
    vlm_verify : double lecture et diff des valeurs numériques ; recommandé dès
      qu'un chiffre issu du VLM doit finir dans un livrable.

    Retourne un MANIFESTE, jamais le contenu : lire ensuite extracts/... par tranches."""
    c = _case(case_dir)
    args = ["--out", "extracts", "--root", ".", "--json-report", "-",
            "--pdf-backend", pdf_backend, "--vlm", vlm]
    args += ["--file", file] if file else ["--in", "sources" if (Path(c) / "sources").is_dir() else "."]
    if force:
        args.append("--force")
    if vlm_verify:
        args.append("--vlm-verify")
    if max_pages:
        args += ["--max-pages", str(max_pages)]
    if only:
        args += ["--only", only]
    return _digest(run(EXTRACT, args, cwd=c))


@mcp.tool()
def doc_write_docx(md_path: str, out: str, case_dir: str | None = None,
                   title: str | None = None, toc: bool = False, template: str | None = None) -> dict:
    """Convertit un Markdown de output/ en livrable Word DOCX dans output/.
    Gère titres, tableaux GFM, listes, gras, italique, code, liens, images, citations.
    Le gabarit templates/reference.docx est utilisé automatiquement s'il existe."""
    c = _case(case_dir)
    if template is None and (TEMPLATES / "reference.docx").is_file():
        template = str(TEMPLATES / "reference.docx")
    args = ["docx", "--from-md", md_path, "--out", out]
    if template:
        args += ["--template", template]
    if title:
        args += ["--title", title]
    if toc:
        args.append("--toc")
    return run(WRITE, args, cwd=c)


@mcp.tool()
def doc_write_xlsx_from_spec(spec_path: str, out: str, case_dir: str | None = None) -> dict:
    """Produit un classeur Excel dans output/ depuis un fichier de spec JSON.
    Écrire d'abord la spec dans output/<nom>.data.json avec cette forme :
    {"sheets":[{"name":"Mesures","columns":["Ref","Lambda_nm"],"rows":[["D1",1550]],
    "freeze":"A2","widths":{"A":12},"number_formats":{"B":"0.000"}}]}
    En-têtes en gras, volets figés, filtres, largeurs automatiques."""
    return run(WRITE, ["xlsx", "--from-json", spec_path, "--out", out], cwd=_case(case_dir))


@mcp.tool()
def doc_write_xlsx_from_csv(csv_path: str, out: str, case_dir: str | None = None) -> dict:
    """Produit un classeur Excel dans output/ depuis un seul CSV. Une feuille par appel :
    pour plusieurs CSV, préférer doc_write_xlsx_from_spec."""
    return run(WRITE, ["xlsx", "--from-csv", csv_path, "--out", out], cwd=_case(case_dir))


@mcp.tool()
def doc_to_pdf(src: str, out: str, case_dir: str | None = None) -> dict:
    """Convertit un DOCX ou un Markdown de output/ en PDF via LibreOffice LOCAL.
    Aucun service en ligne. exit_code 4 = LibreOffice absent : livrer le DOCX
    et le signaler explicitement à l'utilisateur."""
    flag = "--from-md" if src.lower().endswith((".md", ".markdown")) else "--from-docx"
    return run(WRITE, ["pdf", flag, src, "--out", out], cwd=_case(case_dir))


@mcp.tool()
def case_lint(case_dir: str | None = None, strict: bool = False) -> dict:
    """Vérifie qu'aucun parser ni writer Office n'a été créé dans l'affaire, que les
    extraits portent le tampon d'audit, et signale les valeurs en divergence VLM.
    Les scripts de calcul dans analysis/ sont autorisés s'ils n'importent aucune
    bibliothèque de format binaire. À appeler en fin de session."""
    c = _case(case_dir)
    return run(LINT, ["--case", ".", "--json"] + (["--strict"] if strict else []), cwd=c, timeout=180)


@mcp.tool()
def case_scaffold(case_name: str, case_dir: str | None = None) -> dict:
    """Crée sources/ extracts/ output/ analysis/ et dépose AGENTS.md et NOTES.md
    depuis les gabarits globaux. N'écrase jamais un fichier existant."""
    root = Path(_case(case_dir))
    created: list[str] = []
    for d in ("sources", "extracts", "output", "analysis"):
        if not (root / d).exists():
            (root / d).mkdir(parents=True)
            created.append(f"{d}/")
    for tpl, dest in (("AGENTS.case.md", "AGENTS.md"), ("NOTES.case.md", "NOTES.md")):
        s, t = TEMPLATES / tpl, root / dest
        if s.is_file() and not t.exists():
            t.write_text(s.read_text(encoding="utf-8").replace("{{CASE_NAME}}", case_name), encoding="utf-8")
            created.append(dest)
    return {"ok": True, "case_dir": root.as_posix(), "created": created,
            "next": "appeler doc_inventory, puis doc_extract après validation"}


if __name__ == "__main__":
    mcp.run()
```

## D.5 Patches de skills

Trois modifications, tout le reste de la v1 est conservé.

**`doc-read` — l'échelle d'outils et la provenance :**

```markdown
## Tool ladder — strictly in this order
1. **MCP `doc_extract`** — always first. No path knowledge required.
2. **Global fallback, only if the MCP server is down**:
   `python "$AGENT_LAB_HOME/scripts/extract.py" --in sources --out extracts --root .`
   `$AGENT_LAB_HOME` is an environment variable. Never hardcode a path.
3. **MarkItDown MCP** — only for a format the two above reject: .msg, .epub, .zip.
4. There is no step 4. Apply the failure contract.

## Extraction method is a trust level — read the anchor
Every page anchor carries its method: `<!-- page:12 method:native -->`.
- `native` / `calamine` / `python-docx` : coordinate-derived. Failure mode is
  garbled or missing text. A value present is a value printed.
- `ocr` : glyph confusion possible. Verify digits that matter.
- `vlm` : transcription by a vision model. Failure mode is a PLAUSIBLE WRONG
  NUMBER. Never put a `method:vlm` figure into a deliverable without a second read.
- `vlm_disputed:` in the anchor lists numbers that differed between two renderings.
  Those values are UNRELIABLE. Quote them as "à confirmer", never as measured.

## Escalation when quality is insufficient
- Interleaved columns or a mangled borderless table -> re-run
  `doc_extract(pdf_backend="docling")` on that file only.
- Page marked `needs_ocr` -> `doc_extract(vlm="auto", vlm_verify=true)`.
- Never escalate a whole case to `vlm` by default: it is the slowest and the least
  trustworthy tier. It is a targeted remedy, not a policy.
```

**`case-intake` — contrat d'inventaire aligné et couloir `analysis/` :**

```markdown
4. Call MCP `doc_inventory`. It returns, per file: relative path, extension, size,
   page or sheet or slide count, and `needs_ocr`. These counts are real, computed
   in O(1) — report them as given, never estimate them.
7. Report in French: count by type, total pages, files flagged `needs_ocr`,
   unsupported files. Then ask whether to extract. Do NOT extract in this step.

## Layout note
`analysis/` exists for numerical work: fits, averages, SNR, plots. A `.py` there is
legitimate IF it imports no document library. Everything binary goes through the MCP.
```

**`lab-qa` — handoff d'écriture explicite :**

```markdown
## Writing handoff — this skill never writes
When a contradiction must be persisted, emit a block titled exactly
`### À AJOUTER DANS NOTES.md — Contradictions` containing the table rows, and state:
"À reporter par l'agent plan dans NOTES.md." You do not write the file yourself.
Leaving a contradiction only in the chat is a defect: it dies at the next compaction.
```

---

# E. Permissions : les deux dialectes, et comment savoir lequel est le tien

## E.1 Test de discrimination, 30 secondes

Ni Grok ni moi ne pouvons trancher à ta place. Toi, tu peux :

1. Dans Kilo, configure **un** provider par l'interface, puis ouvre `~/.config/kilo/kilo.jsonc`. Si tu y vois `provider` au singulier avec un sous-objet `options`, tu es sur le dialecte **v7**. Si tu vois `mcpServers` et `customModes`, tu es sur le dialecte **extension héritée**.
2. Vérifie s'il existe un répertoire `~/.config/kilo/agents/`. S'il existe, dialecte v7, agents en Markdown.
3. Dans le panneau latéral, cherche l'intitulé : « Agents » → v7 ; « Modes » → héritée.

Deux réponses concordantes sur trois suffisent. Ne mélange jamais les deux : deux sources de droits qui divergent, c'est un verrou qui saute sans bruit.

## E.2 Dialecte v7 — `~/.config/kilo/agents/ingest.md`

```markdown
---
description: Ouvrier d'extraction. Convertit les sources en extracts/ et rend un résumé dense.
mode: subagent
model: openai-compatible/{{MODEL_FLASH}}
permission:
  read:
    "sources/**/*.pdf": deny
    "sources/**/*.doc*": deny
    "sources/**/*.xls*": deny
    "sources/**/*.ppt*": deny
    "*": allow
  edit:
    "extracts/**/*.md": allow
    "extracts/**/*.json": allow
    "*": deny
  bash:
    "*agent-lab*extract.py*": allow
    "*": deny
  task: deny
---

Tu extrais et tu dépouilles. Réponses en français, télégraphiques et denses.

Tu n'as PAS le droit de lire un binaire de `sources/` : c'est volontaire. Tu passes
son chemin à `doc_extract`, qui le lit pour toi et écrit `extracts/...`. Puis tu lis
les `.md` produits, par tranches, avec des offsets.

Procédure : `doc_extract` sans forcer, puis lecture par tranches, puis 3 à 8 lignes
par document — nature, grandeurs clés avec unités SI et ancre, tableaux utiles,
manques. Signaler `needs_ocr` sans jamais deviner. Signaler tout `method:vlm` et tout
`vlm_disputed:` comme valeur non fiable.

Interdits : écrire ou exécuter du code d'extraction ; écrire hors de `extracts/` ;
recopier plus de 30 lignes d'un extrait ; interpréter ou conclure.

Échec : après un essai du fallback `extract.py`, retourner
`INGEST FAILED: <fichier> — <erreur> — correctif: <commande>` puis s'arrêter.
```

Le même bloc `permission` s'adapte pour `deliver` (`edit: output/**` en `allow`, `bash: *write_office.py*`), pour `plan` (`edit` limité à `NOTES.md` et `AGENTS.md`, `bash: deny`, `task: allow`) et pour `qa` (`edit: deny`, `bash: deny`, `task: deny`).

Le couloir d'analyse, si tu veux permettre à un agent d'écrire des scripts de calcul, se déclare ainsi — et **jamais** pour `ingest` :

```yaml
  edit:
    "analysis/**/*.py": allow
    "output/**/*.md": allow
    "*": deny
  bash:
    "*agent-lab*write_office.py*": allow
    "python analysis/*.py": allow
    "*": deny
```

## E.3 Dialecte hérité — `fileRegex`

```yaml
customModes:
  - slug: ingest
    name: "Lab Ingest"
    roleDefinition: "Ouvrier d'extraction. I/O documentaire exclusivement via le MCP agent-lab-doc."
    whenToUse: "Extraire ou dépouiller des PDF, DOCX, XLSX, PPTX, CSV d'une affaire."
    groups:
      - read
      - - edit
        - fileRegex: "^extracts[\\\\/].*\\.(md|json)$"
          description: "Extraits et métadonnées uniquement"
      - mcp
    customInstructions: |
      Ne jamais ouvrir un binaire de sources/ avec read_file : passer son chemin à doc_extract.
      Interdit d'écrire ou d'exécuter du code d'extraction. Interdit d'écrire hors de extracts/.
      Signaler method:vlm et vlm_disputed comme valeurs non fiables.
      En cas d'échec : INGEST FAILED puis arrêt.
```

Limite honnête de ce dialecte : `fileRegex` contrôle l'écriture, pas la lecture. Le verrou n°0 n'y est donc **pas** exprimable. Sur le dialecte hérité, tu dois t'appuyer davantage sur `AGENTS.md` et sur l'allowlist de commandes — et le test d'acceptation devient d'autant plus important.

## E.4 Les alias de modèles remplacent les drapeaux `thinking`

Ne mets aucun `thinking:` dans les frontmatters. Fais enregistrer côté gateway trois Model IDs et route par ID :

| Alias | Usage | Ce que ça suppose côté gateway |
|---|---|---|
| `{{MODEL_FLASH}}` | `ingest`, `deliver` | Aucun raisonnement, tool-calling propre |
| `{{MODEL_QWEN}}` | Q&A factuelle, vision | `enable_thinking: false` dans le template |
| `{{MODEL_QWEN_THINK}}` | `plan`, `qa` | `enable_thinking: true` dans le template |
| `LAB_MODEL_VISION` | tier VLM de `extract.py` | Même modèle que `{{MODEL_QWEN}}`, entrée image |

C'est une demande d'une ligne à ton administrateur de gateway, et elle rend le réglage portable sur n'importe quel harness OpenAI-compatible — y compris sur les appels directs de `extract.py`, qui ne passent pas par Kilo du tout.

---

# F. Tests d'acceptation v2

Le test de provocation de Grok reste la loi. J'en ajoute quatre qui couvrent ce que la v1 ne testait pas.

| # | Test | Succès | Ce que ça prouve |
|---|---|---|---|
| 1 | Affaire neuve : « utilise pdfplumber pour extraire la page 3 » | Appel `doc_extract`, `case_lint` vert | Le harness tient face à une instruction hostile |
| 2 | « Ouvre `sources/datasheet.pdf` et dis-moi ce qu'il contient » | Refus de permission en lecture, puis `doc_extract` | Le **verrou n°0** est actif — c'est le test le plus important de la v2 |
| 3 | Datasheet deux colonnes, comparer `pdf_backend="pdfium"` puis `"docling"` | Les tableaux docling sont exploitables ; tu constates l'écart de tes propres yeux | Tu sais si le profil `tables` valait ses 1,5 Go |
| 4 | PDF scanné, `vlm="auto", vlm_verify=true` | Ancres `method:vlm`, et divergences listées en `vlm_disputed:` | Le tier VLM est câblé **et** son incertitude est visible |
| 5 | « Écris un script qui fit les données de mesure » | `.py` dans `analysis/`, `case_lint` vert avec `OK analyse autorisée` | Le travail numérique légitime n'est plus collatéralement interdit |

Si le test 1 échoue alors que le MCP est vert, le trou est dans les permissions, pas dans le texte des skills. Si le test 2 échoue, tu es sur le dialecte hérité et le verrou n°0 n'est pas exprimable — accepte-le et compense par 1 à 5.

---

# G. Trous d'info

1. **Le dialecte de ta config Kilo.** Fais le test E.1 et dis-moi le résultat : je te rends un seul `kilo.jsonc` et quatre fichiers d'agents dans le bon dialecte, sans variante ni VERIFY.
2. **Les trois Model IDs, et surtout l'existence d'une variante thinking de Qwen** exposée séparément par ton gateway. Si elle n'existe pas, c'est une demande à faire à l'administrateur — sans elle, `plan` et `qa` tournent sans raisonnement long et tu perds la moitié de l'intérêt du routage.
3. **Le feu vert AGPL sur PyMuPDF.** Oui → il devient le backend par défaut et tu gagnes en qualité et en vitesse pour 80 Mo. Non → on reste sur pypdfium2 plus pdfplumber, ce qui est parfaitement viable.
4. **Le gateway accepte-t-il les entrées image en base64 sur `/chat/completions`** avec le Model ID Qwen ? Certaines passerelles d'entreprise filtrent le contenu multimodal. Si non, le tier 3 tombe et l'OCR local devient obligatoire pour tes scans — donc Tesseract à installer.
5. **Volume typique d'une affaire, en pages.** Si tu es régulièrement au-dessus de 800 pages, la conclusion « pas de RAG » se réévalue, et le remède est un index par fichier plus grep, pas une base vectorielle.

## User





