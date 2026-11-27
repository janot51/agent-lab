# 1. Vue d'ensemble

[Index](../README.md) · Suivant : [Usage quotidien](02-usage-quotidien.md)

## En une phrase

agent-lab est une **boîte à outils documentaire globale** pour des affaires
d'ingénierie : Vivian ouvre un dossier de PDF, DOCX, XLSX ou PPTX dans Kilo
Code, pose une question, et l'assistant extrait, croise, calcule et sort un
Word, un Excel ou un PDF, **sans jamais écrire de parseur dans l'affaire**.

## Le problème résolu

Sans harnais, un agent qui ouvre un PDF reçoit du binaire illisible, puis
propose d'écrire `parse_pdf.py` ou `pip install pdfplumber`. agent-lab ferme
cette pente par trois verrous (détail : [harness.md](../harness.md)) :

1. **Permission** : l'agent n'a pas le droit de lire les binaires de
   `sources/` ([Permissions](04-permissions.md)).
2. **Outil** : `doc_extract` est dans son catalogue, via le serveur MCP `lab`
   ([MCP `lab`](05-mcp-lab.md)).
3. **Contrôle** : `case_lint` refuse tout I/O documentaire dans l'affaire, y
   compris déguisé dans `analysis/`. Un calcul numpy, lui, est légitime.

## Les pièces

| Pièce | Où | Rôle |
|---|---|---|
| Kilo Code | extension VS Code (Windows) | Châssis : chat, agents, permissions, appels de modèle |
| Albert API | fournisseur OpenAI-compatible | Modèle par défaut `albert/deepseek-v4-flash` ; vision `albert/gemma-4-31b-it` |
| Sidonie | fournisseur optionnel | Gateway interne (`LAB_GATEWAY_URL`), modèles `MODEL_FLASH`, `MODEL_QWEN`… |
| Agents | `agents/*.md` | Fiches des rôles : Eliza (défaut), Chef, ingest, deliver, qa, lint, vision, grok |
| Skills | `skills/*/SKILL.md` | Mode d'emploi d'un domaine, chargé à la demande par l'agent |
| Commandes `/` | `config/kilo.base.jsonc` (`command`) | Rituels : `/intake`, `/ingest`, `/qa`, `/deliver`… |
| MCP `lab` | `mcp/agent_lab_doc.py` | 30 outils : extraire, rendre, écrire, citer, wiki, mail, carte |
| MCP `memoire` | `mcp/agent_lab_memory.py` | 7 outils : lire et proposer la mémoire personnelle |
| MCP `scix`, `papers`, `zotero` | `scripts/launch_*.py` | Recherche bibliographique, seulement avec `LAB_WEB=1` |
| Plugins Kilo | `config/kilo-plugin/` | Garde du brouillon long, historique `.agentlab` |
| Extension VS Code | `editors/vscode-cite/` | Citations cliquables, carte de la note, versions |
| Scripts | `scripts/`, `tools/` | Le vrai travail (extraction, lint, export), appelable aussi à la main |
| Configurateur | `config/detect_kilo.py` | Construit et fusionne la config Kilo (`--apply`) |

## Comment ça s'emboîte

```text
Vivian ── chat Kilo ──> Eliza (agent par défaut)
                          │  charge un skill, appelle un outil MCP
                          ├──> MCP lab ──> scripts/*.py ──> sources/ → extracts/ → output/
                          ├──> MCP memoire ──> profil hors affaire (lecture, propositions)
                          └──> task ──> ingest / deliver / qa (sous-agents)
Kilo applique les permissions avant chaque outil ; preferences.md est relu à chaque appel.
```

Le serveur MCP tourne dans son propre processus : il n'est pas soumis aux
permissions de lecture de l'agent. C'est pour cela que l'agent peut faire
extraire un PDF qu'il n'a pas le droit d'ouvrir.

## Principes à retenir

- On ouvre **le dossier de l'affaire**, jamais le dépôt `agent-lab`.
- Un seul fil de discussion, un seul interlocuteur (Eliza) : les `/` sont des
  phrases, pas des changements de rôle.
- `NOTES.md` est la mémoire durable de l'affaire : ce qui n'y est pas écrit
  est perdu à la compaction.
- Un chiffre se cite avec sa page : `[../extracts/spec.pdf.md#page:12]`.
- Le Markdown est la source ; le Word ou le PDF se régénère.
- Rien ne sort de la machine sauf vers le fournisseur de modèle configuré
  (Albert ou Sidonie), et vers le web seulement si `LAB_WEB=1`.
