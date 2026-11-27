# agent-lab

Toolbox documentaire **globale** pour des affaires d'ingénierie.

Tu ouvres un dossier de PDF, DOCX, XLSX, PPTX. Tu poses une question. L'agent
extrait, croise, calcule, sort un Word / Excel / PDF. Il n'écrit **jamais** de
parseur dans l'affaire : les mains vivent ici, une fois, pour toutes les affaires.

Siège quotidien : **Explorateur + discussion dans le dossier d'affaire**.
VS Code n'est que le châssis Kilo, le temps que le terminal porte les mêmes
verrous. Inférence : API entreprise OpenAI-compatible (DeepSeek Flash à
l'exécution, Qwen au plan et au contrôle). Rien ne sort de ta machine et de
ce gateway.

## Deux portes d'entrée

| Je suis… | Je commence ici |
|---|---|
| Je découvre le harnais et veux comprendre chaque pièce | **[docs/README.md](docs/README.md)** — guide par thème : usage quotidien, agents, permissions, MCP, mémoire, citations |
| Devant une affaire, toolbox déjà posée | **[docs/usage.md](docs/usage.md)** — inventaire, carte du projet, extraction, livrable |
| Sur une machine neuve | **[docs/install.md](docs/install.md)** — clone, `.\install.ps1 -SelfTest`, `.env`, `-ApplyConfig`, rouvrir VS Code |
| En train de casser | **[docs/depannage.md](docs/depannage.md)** puis `doctor.py` |
| En train de modifier le harness | **[docs/harness.md](docs/harness.md)**, **[docs/maintainer.md](docs/maintainer.md)**, [scripts et tests](docs/guide/13-scripts-et-tests.md) |
| En train de filmer une séance Kilo pour voir si un verrou a tenu | **[docs/film.md](docs/film.md)** — Pellicule, puis l'enquêteur dans Cursor |

Index complet et guide par thème : [docs/README.md](docs/README.md). Export
PDF / Word de la doc : `scripts/export_docs.py`.

## Installer en quatre commandes

Dépôt privé : [https://github.com/janot51/agent-lab](https://github.com/janot51/agent-lab).

```powershell
git clone https://github.com/janot51/agent-lab.git
cd agent-lab
.\install.ps1 -SelfTest
copy .env.example .env   # puis renseigner LAB_ALBERT_URL, le gateway Sidonie et MODEL_VISION
.\install.ps1 -ApplyConfig
```

**Fermer et rouvrir VS Code.** Ouvrir un dossier d'**affaire**, pas ce dépôt.
Vérifier 30 tools `lab`. Coller [docs/premiere-session.md](docs/premiere-session.md)
si les commandes `/` n'apparaissent pas.

Détail, Linux, hors-ligne, qui lit `.env` : [docs/install.md](docs/install.md).
Python 3.11+, aucune dépendance système.

## Ce que ça empêche, en une phrase

Sans toolbox, `read_file` sur un PDF renvoie du binaire et l'agent code un
parseur. Ici l'agent n'a pas le droit de lire ces binaires, `doc_extract` est
dans son schéma de tools, et `case_lint` refuse tout I/O documentaire dans
l'affaire — y compris déguisé dans `analysis/`. Un fit numpy, lui, est légitime.

Pourquoi ces trois verrous, et pas « une skill bien écrite » : [docs/harness.md](docs/harness.md).

## Layout d'une affaire

```
sources/     originaux, jamais modifiés
extracts/    Markdown produit par doc_extract — seule base de citation
output/      livrables DOCX / XLSX / PDF
analysis/    calcul numérique uniquement
NOTES.md     question, décisions, contradictions
```

Un chiffre dans un extrait porte une ancre `<!-- page:12 method:native -->`.
`native` / `layout` : imprimable. `vlm` / `vlm_disputed` : « à confirmer »,
jamais comme mesurée. Légende : [docs/extraction.md](docs/extraction.md).

## Preuve

```powershell
.\.venv\Scripts\python.exe doctor.py
.\.venv\Scripts\python.exe -m pytest tests -q
```

Pytest vérifie les scripts. [docs/ACCEPTANCE.md](docs/ACCEPTANCE.md) vérifie que
**l'agent** s'en sert — à dérouler une fois par machine, dans Kilo.

## Licence

AGPL-3.0, parce que PyMuPDF l'est. Usage interne, dépôt privé. Voir `LICENSE`.
Historique de conception : [docs/archive/](docs/archive/). En cas de divergence,
le code de ce dépôt gagne.
