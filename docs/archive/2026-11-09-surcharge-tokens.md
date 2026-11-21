---
status: ouverte
date: "2026-11-09"
declencheur: retour
affaire: harness
cible:
  - agents/eliza.md
  - skills/
  - config/kilo.base.jsonc
---

> **Archivé le 21 novembre 2026** (refonte de la documentation). Peut être obsolète ; le code gagne. Synthèse à jour : [Budget tokens](../guide/12-budget-tokens.md).


## Mesure

Les chiffres de cette note étaient une hypothèse, caractères divisés par 4.
La mesure du soir est dans [tokens.md](tokens.md). MCP coupés : 19 958 tokens
d'entrée. MCP allumés : 42 777. Le corps des skills n'est pas dans le préfixe.
Le poste des 17 000 tokens de skills ne se corrige pas. La suite est le deny
scalaire du catalogue VS Code sur Eliza et Chef, dans la décision de
[tokens.md](tokens.md). Ce n'est pas un raccourcissement des skills.

## Constat

Un « bonjour » dans Kilo, agent Eliza, modèle Albert `deepseek-v4-flash`, fenêtre 120 000 tokens, a coûté environ 42 800 tokens de prompt avant la question : 38 900 tokens neufs, 3 800 en cache, 4 tokens de sortie (« Bonjour. »). La barre Kilo affichait 42,8 k / 120 k. Une session GLM-5.3 du même jour affichait environ 41 400 tokens d'entrée pour la même phrase.

Ce préfixe est le harnais renvoyé à chaque tour, pas la phrase de l'utilisateur. Open WebUI, sur les mêmes modèles Sidonie, sans ce paquet, démarre tout de suite.

Décomposition locale, caractères divisés par 4, à vérifier avant d'agir :

- `agents/eliza.md` : environ 4 000 tokens.
- Les dix `skills/*/SKILL.md` : environ 17 000 tokens si leur texte complet est inliné à chaque tour. Ce point n'est pas prouvé. Il faut lire ce que Kilo envoie vraiment.
- Descriptions des 30 outils MCP dans `mcp/agent_lab_doc.py` : environ 3 400 tokens, hors schémas de paramètres.
- Le reste vient des outils natifs de Kilo et, parce que `LAB_WEB=1`, de SciX, Papers et Zotero.

Le cache n'a repris qu'environ 9 % du préfixe. Albert relit encore environ 39 000 tokens avant de pouvoir répondre.

## Analyse comparée

Source : revue publique faite le 9 novembre 2026 pour ce dépôt. Les chiffres ci-dessous sont ceux des sources citées. Cursor et Devin ne publient pas de total d'appel. Ne pas les inventer.

Un « bonjour » à environ 43 000 tokens est déjà lourd pour un agent documentaire sur une fenêtre de 120 000. C'est l'ordre de grandeur d'un harnais de code généraliste à son pic de 2026, pas celui des baselines allégées publiées ensuite, ni la pratique actuelle pour des skills et un gros catalogue d'outils.

Sur la mesure, 42 800 tokens occupent 36 % de la fenêtre avant la question. Il reste environ 77 000 tokens pour les documents, l'historique et la réponse.

### Ordres de grandeur publiés

Chiffres d'une requête courte, outils compris quand la source le dit. Les prompts fuités sans appel API ne sont pas une baseline.

| Harnais | Chiffre publié | Ce que mesure la source |
|---|---|---|
| Claude Code, install propre | 19 498 tokens le 24 juillet 2025 (v1.0.60). Pic 36 309 le 23 mai 2026 (v2.1.150). 18 841 le 23 octobre 2026 (v2.1.310) | Prompt « a », Haiku 5.5, MCP coupé, sans skills ni plugins. Entrée = neuf + cache lecture + cache écriture. https://tokensave.app/data/claude-code-baseline-tokens-by-version et le CSV https://tokensave.app/data/claude-code-baseline-tokens-by-version.csv et https://huggingface.co/datasets/JOHNISKING/claude-code-baseline-tokens-by-version |
| Claude Code, machine avec skills et plugins | 35 776 tokens, 18-22 octobre 2026, v2.1.295 | « Reply with the single word OK. » La source dit que ce total inclut les skills et plugins installés, et qu'une install fraîche démarre plus bas. https://tokensave.app/data/claude-code-vs-codex-tokens |
| Claude Code + connecteurs | environ 395 000 tokens, versions 2.1.83 à 2.1.140 (24 mars au 12 mai 2026) | Les 13 apps connectées du compte de test, soit 420 à 426 outils, partaient avec chaque requête. À partir de 2.1.145 elles ne sont chargées qu'au besoin, et la baseline rejoint le chiffre sans connecteurs. Même source TokenSave |
| Codex CLI | 14 748 tokens, 18-22 octobre 2026, CLI 0.162 | Même prompt « OK », entrée y compris le cache. https://tokensave.app/data/claude-code-vs-codex-tokens |
| Codex CLI | environ 13 000 tokens, 23 avril 2026 | « what is 2+2 », sans skills, sans MCP, `AGENTS.md` de 30 lignes. Un employé OpenAI répond : « this is the size of the system prompt in a modern coding harness ». https://github.com/openai/codex/issues/19212 |
| Codex CLI | 18 080 tokens au premier tour, 30 mars 2026, CLI 0.117.0 | Phrase de cinq mots. Le ticket décrit ensuite une duplication du prompt à la reprise. https://github.com/openai/codex/issues/16212 |
| Codex, texte d'instructions seul | 4 371 tokens pour `base_instructions/default.md` | Décompte non officiel, tokenizer `o200k_base`, gabarit avant expansion. Fichier public https://github.com/openai/codex/blob/main/codex-rs/protocol/src/prompts/base_instructions/default.md . Décompte https://github.com/kekmodel/codex-system-prompts |
| Cline | environ 11 700 à 12 500 tokens, janvier 2025 | Discussion du 17 janvier 2025 : 11 747 tokens, dont 4 736 pour MCP et navigateur. https://github.com/cline/cline/discussions/1310 . Ticket du 8 janvier 2025 : environ 11 500. https://github.com/cline/cline/issues/1195 . Blog tiers : 59 057 caractères, 12 465 tokens. https://www.harrywang.me/blog/cline |
| Cline v3.35 | baisse d'environ 15 % par requête, 31 octobre 2025 | Les définitions d'outils quittent le prompt système pour les schémas natifs. Le nouveau total absolu n'est pas publié. https://cline.bot/blog/cline-v3-35 |
| Aider | 1 133 tokens de messages système, juin 2024, v0.40.6 | Sortie `/tokens` d'un utilisateur, pas une baseline 2025-2026. Le budget de repo map documenté reste 1 024 tokens par défaut. https://github.com/Aider-AI/aider/issues/752 et https://aider.chat/docs/repomap.html |
| OpenCode, config lourde | environ 68 000 tokens avant le premier message | Environ 100 skills, 50+ outils, agent Sisyphus. Ce n'est pas une install vide. Le total par défaut est non publié. https://github.com/anomalyco/opencode/issues/26661 |
| Cursor | non publié | Aucun total d'appel API officiel. Un agrégateur d'avril 2026 estime 9 847 tokens en `cl100k` sur un prompt fuité, ce qui n'est pas une requête avec outils. https://tokenpricing.dev/system-prompts-cost/ . Fuite du 29 octobre 2025, sans décompte : https://leaked-system-prompts.com/prompts/cursor/cursor-2.0_20251029 |
| Devin | non publié | Cognition ne donne pas le coût fixe d'un tour. Le billet du 29 septembre 2025 parle de la fenêtre et de la compaction, pas de la taille du préfixe. https://cognition.com/blog/devin-sonnet-4-5-lessons-and-challenges |

Lecture : en octobre 2026, un harnais de code mesuré à vide se situe autour de 15 000 tokens (Codex) à 19 000 (Claude Code propre). 36 000 est le pic que Claude Code a atteint en mai 2026, puis réduit de 39 % entre le 6 et le 7 octobre 2026 (29 701 à 18 055). 43 000 se place au-dessus de ce pic, et à plus du double de la baseline Codex d'octobre 2026.

### Pratiques pour ne pas payer ce préfixe

Skills : index court, corps à la demande. Anthropic ne met au démarrage que le nom et la description. Le corps de `SKILL.md` n'entre qu'au déclenchement, les fichiers liés encore plus tard. Le corps conseillé reste sous 500 lignes. https://platform.claude.com/docs/en/agents-and-tools/agent-skills/overview et https://platform.claude.com/docs/en/agents-and-tools/agent-skills/best-practices et https://www.anthropic.com/research/equipping-agents-for-the-real-world-with-agent-skills . OpenCode fait la même chose : à chaque pas, la liste ne contient que l'identifiant, le nom et la description. L'outil `skill` ajoute le corps. https://opencode.ai/docs/skills/ . Cursor applique le même découpage à ses règles : toujours, selon les fichiers, sur description, ou seulement si on les mentionne. Le fichier cité par une règle n'est pas inliné. https://cursor.com/docs/rules .

Outils : ne pas envoyer tout le catalogue. Anthropic, 24 novembre 2025 : un montage à cinq serveurs MCP peut faire environ 55 000 tokens de définitions. Ils ont vu 134 000 tokens d'outils avant optimisation. Dans leur exemple, 50+ outils MCP font environ 72 000 tokens, et environ 77 000 avant tout travail. Avec le Tool Search Tool, l'exemple tombe à environ 8 700 tokens, soit une baisse d'environ 85 %. Ils le recommandent à partir de 10 outils ou de 10 000 tokens de définitions. https://www.anthropic.com/research/advanced-tool-use et https://platform.claude.com/docs/en/agents-and-tools/tool-use/tool-search-tool . La mesure TokenSave va dans le même sens : 30 outils MCP de test, 4 541 tokens de définitions complètes, n'ajoutent que 391 tokens à Claude Code et rien de mesurable à Codex, parce que le détail n'est chargé qu'au besoin.

Contexte juste à temps et compaction. Anthropic, 29 septembre 2025 : garder des identifiants légers et charger par outil. Claude Code compacte l'historique proche de la limite, puis repart avec le résumé et les cinq fichiers les plus récents. https://www.anthropic.com/research/effective-context-engineering-for-ai-agents . La compaction d'API résume les tours anciens côté serveur. https://platform.claude.com/docs/en/build-with-claude/compaction . Cela réduit l'historique, pas le préfixe fixe. Kilo compacte déjà quand le modèle déclare `limit.context` (`LAB_MODEL_CONTEXT`). Ce n'est pas le levier du préfixe fixe.

Cache de préfixe, à condition qu'il soit stable. Manus, 18 juillet 2025 : le taux de hit du cache KV est la métrique principale. Ratio entrée/sortie moyen d'environ 100:1. Un horodatage en tête de prompt invalide tout le cache. Ils déconseillent d'ajouter et de retirer des outils en cours de boucle, parce que les définitions sont en tête et que le cache saute. Leur alternative est de masquer des actions au décodage, pas de faire un RAG d'outils à chaque pas. https://manus.im/blog/Context-Engineering-for-AI-Agents-Lessons-from-Building-Manus . Anthropic range le cache avec la recherche d'outils et l'élagage des vieux résultats. https://platform.claude.com/docs/en/agents-and-tools/tool-use/manage-tool-context .

Fichiers comme mémoire. Manus et le billet Cognition du 29 septembre 2025 : le modèle écrit des notes sur disque et ne garde qu'un chemin. Une page ou un document peut sortir du contexte si l'URL ou le chemin reste. Eliza le fait déjà avec `NOTES.md` et `extracts/`.

Le RAG d'outils existe. Anthropic le produit. Manus l'a essayé et l'a écarté pour le milieu de boucle, à cause du cache. Les deux s'accordent sur un point : ne pas inliner un gros corpus de procédures à chaque tour.

### Jugement

Pour un agent de code généraliste très outillé, 20 000 à 36 000 tokens fixes ont été courants en 2025 et début 2026. 43 000 est au-dessus du pic mesuré de Claude Code, et nettement au-dessus de ce que Claude Code propre et Codex envoient en octobre 2026.

Pour Eliza, agent documentaire, DeepSeek V4 Flash, fenêtre 120 000, c'est lourd et en retrait de l'état de l'art. Un tiers de la fenêtre part avant la question. Le même modèle dans Open WebUI, sans ce préfixe, n'a pas cette facture de préremplissage. Avec 91 % du préfixe hors cache, le temps jusqu'au premier token paie presque les 39 000 tokens neufs.

Un agent documentaire a besoin de la fenêtre pour les pièces, pas pour des procédures inutilisées au moment du « bonjour ».

### Poste le plus suspect

Si les 10 `SKILL.md` partent en entier, c'est eux. Environ 17 000 tokens, près de 40 % du préfixe, pour un tour qui n'en utilise aucun. C'est ce qu'Anthropic et OpenCode refusent de mettre dans chaque requête : seul l'index nom + description reste, le corps arrive quand l'outil skill est appelé.

Le deuxième poste est la surface d'outils élargie par `LAB_WEB=1` : 30 outils MCP maison, schémas en plus des 3 400 tokens de descriptions, outils natifs de Kilo, puis SciX, Papers et Zotero. Anthropic place le seuil de chargement différé à 10 outils ou 10 000 tokens de définitions. Le nombre exact des schémas de ce harnais n'a pas été mesuré dans le prompt réel.

Les consignes d'agent, environ 4 000 tokens, sont dans la fourchette des instructions de base publiées pour Codex. Ce n'est pas le poste qui explique un « bonjour » à 43 000.

## Consigne pour l'agent de codage

Travail prévu plus tard, avec Opus 5.5. Cette demande ne change pas le harnais. L'agent de codage compare d'abord ces recommandations à ce que Kilo Code sait faire aujourd'hui. Il ne copie pas un mécanisme d'Anthropic ou d'OpenCode si Kilo ne l'expose pas.

Garde-fous :

- Ne pas casser agent-lab. Les verrous d'Eliza restent : pas d'écriture hors `output/`, `NOTES.md`, `AGENTS.md` et `demandes/` du dépôt. Pas de lecture des binaires de `sources/`. Pas de bash. `vision` reste refusé à Eliza. `LAB_WEB=1` continue d'exiger une approbation sur les outils web et Zotero.
- Avant toute réduction, capturer le prompt réellement envoyé par Kilo pour un « bonjour » Eliza, et le découper : consignes, corps des skills, index des skills, outils lab, outils Kilo, SciX, Papers, Zotero. Les 17 000 tokens de skills ne sont un poste que si le corps est inliné. S'il ne l'est pas, ne pas « corriger » ce qui n'est pas dans le prompt.
- Ne raccourcir une description d'outil ou un skill que si le geste documenté survit. Les skills `doc-read`, `doc-write`, `biblio`, `carte`, `mail`, `wiki` portent des interdits de preuve. Les résumer sans garder ces interdits casse le métier.
- Ne pas retirer SciX, Papers ou Zotero du catalogue pour alléger le « bonjour » si Vivian s'en sert dans la même session. Chercher d'abord si Kilo sait ne les charger qu'au besoin. Si Kilo envoie toujours tout `skills.paths` et tous les serveurs MCP activés, le dire, et proposer le plus petit réglage qui existe vraiment dans Kilo (skill non chargé, serveur MCP désactivé par défaut, description plus courte).
- Ne pas ajouter ni retirer des outils au milieu d'une boucle juste pour le cache : Manus a mesuré que ça invalide le préfixe. Un préfixe stable et plus court vaut mieux qu'un préfixe qui change à chaque tour.
- Mesurer avant et après sur le même « bonjour », même modèle, session neuve. Viser un préfixe plus proche de 15 000 à 20 000 tokens si Kilo le permet, sans perdre un outil utilisé par `docs/usage.md`.
- Pas de `detect_kilo.py --apply` tant que le diff ne touche pas `agents/` ou `config/kilo.base.jsonc`. S'il les touche, demander confirmation avant l'apply, garder le `.bak-*`, et faire fermer puis rouvrir Kilo.
- Ne pas mélanger ce sujet avec le bug Sidonie du flux de réflexion GLM (timeout nginx à 60 s). C'est un autre correctif, côté gateway.
