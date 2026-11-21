# Documentation agent-lab

Pour qui : Vivian, ingénieur systèmes, qui utilise le harnais agent-lab dans
Kilo Code (VS Code, Windows, Albert API par défaut) sans coder au quotidien.
Ce dossier sert à la fois de **manuel d'utilisation** et d'**explication** de
chaque composante, comme on la présenterait à un collègue.

Documentation de la branche `master` (commit `cad0153`, 19 novembre 2026).
En cas de divergence, **le code gagne**, puis cette doc, puis l'archive.
Les points non confirmés dans le dépôt sont marqués « à vérifier ».

## Guide (lecture dans l'ordre)

| # | Page | Ce qu'on y trouve |
|---|---|---|
| 1 | [Vue d'ensemble](guide/01-vue-ensemble.md) | Ce qu'est agent-lab, les pièces et comment elles s'emboîtent |
| 2 | [Usage quotidien dans Kilo](guide/02-usage-quotidien.md) | Une journée type : ouvrir une affaire, les commandes `/`, les quatre arrêts |
| 3 | [Agents et modes](guide/03-agents-et-modes.md) | Eliza, Chef, ingest, deliver, qa, lint, vision, grok |
| 4 | [Permissions Kilo](guide/04-permissions.md) | `"*": "deny"` d'abord, dernière règle gagnante, verrous |
| 5 | [Serveur MCP `lab`](guide/05-mcp-lab.md) | Les 30 outils documentaires (ancien nom `agent-lab-doc`) |
| 6 | [Mémoire personnelle et préférences](guide/06-memoire.md) | MCP `memoire` (7 outils), `declare`, `CONFIRMER`, `preferences.md` |
| 7 | [Affaires et projet](guide/07-affaires-et-projet.md) | Layout d'affaire, `projet.json`, sujets / activités / pilotage, carte, `TABLEAU.md` |
| 8 | [Ingestion](guide/08-ingestion.md) | `/intake`, `/ingest`, PDF, `.msg`, mails PST, ancres `method:` |
| 9 | [Citations cliquables](guide/09-citations.md) | Format, contrôle `/qa`, extension VS Code, Word et PDF |
| 10 | [Wiki, Zotero, recherche web](guide/10-sources-externes.md) | Sources hors affaire, toujours « à confirmer » |
| 11 | [Installation et configuration](guide/11-configuration.md) | `.env`, `detect_kilo.py --apply`, Albert, plugins Kilo |
| 12 | [Budget tokens](guide/12-budget-tokens.md) | Ce que pèse le prompt, pourquoi Zotero est éteint par défaut |
| 13 | [Scripts, outils et tests](guide/13-scripts-et-tests.md) | `scripts/`, `tools/`, `doctor.py`, pytest, recette |
| 14 | [À venir et points à vérifier](guide/14-a-venir.md) | PR #19 (carte / FTS) et #21 (traces), liste des « à vérifier » |

## Références détaillées (inchangées)

Ces pages restent la référence exhaustive ; plusieurs tests (`tests/test_config.py`,
`tests/test_noter_prompts.py`, `tests/test_ahk_static.py`) vérifient leur contenu.

| Page | Contenu |
|---|---|
| [usage.md](usage.md) | Conduire une affaire, pas à pas, phrases à coller |
| [install.md](install.md) | Installation, `.env`, fenêtre de contexte, raccourcis |
| [reference.md](reference.md) | Arguments exacts des outils, variables, codes de sortie |
| [depannage.md](depannage.md) | Symptôme → premier geste |
| [harness.md](harness.md) | Pourquoi ces verrous ; prompt toujours présent |
| [extraction.md](extraction.md) | `method:native` / `layout` / `vlm` |
| [ACCEPTANCE.md](ACCEPTANCE.md) | Recette de l'agent dans Kilo, une fois par machine |
| [premiere-session.md](premiere-session.md) | Contrat à coller si les `/` n'apparaissent pas |
| [film.md](film.md) | Filmer une séance (Pellicule) et enquêter |
| [maintainer.md](maintainer.md) | Modifier le code, boucle de preuve |
| [latence.md](latence.md) | Mesure de latence (`LAB_TRACE`) |
| [2026-11-18-ouverture-kilo-temps.md](2026-11-18-ouverture-kilo-temps.md) | Chronos d'ouverture du panneau Kilo |
| [2026-11-18-versions-sans-git-exe.md](2026-11-18-versions-sans-git-exe.md) | Historique `.agentlab` sans `git.exe` |
| [2026-11-19-demarrage-vscode.md](2026-11-19-demarrage-vscode.md) | Réglages de démarrage VS Code |
| [archive/](archive/README.md) | Décisions d'origine et notes remplacées |

Les fichiers `agents/*.md` et `skills/*/SKILL.md` sont le mode d'emploi **des
modèles**, pas de l'humain. Ne pas les réécrire « pour plus de clarté ».

## Exporter cette doc en PDF ou Word

```powershell
& $env:AGENT_LAB_HOME\.venv\Scripts\python.exe $env:AGENT_LAB_HOME\scripts\export_docs.py
```

Le script assemble ce README et le guide dans l'ordre ci-dessus, puis appelle
`scripts/write_office.py` (le même moteur que les livrables). Sortie :
`docs/_export/agent-lab-documentation.docx` et `.pdf`, non versionnés. Détail :
[Scripts, outils et tests](guide/13-scripts-et-tests.md#exporter-la-documentation).
