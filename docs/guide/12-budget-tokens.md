# 12. Budget tokens

[Index](../README.md) · Précédent : [Configuration](11-configuration.md) · Suivant : [Scripts et tests](13-scripts-et-tests.md)

Synthèse des mesures des 9 et 10 novembre 2026 (Kilo 7.8.27, agent Eliza,
Albert `deepseek-v4-flash`, fenêtre 120 000). L'enquête complète, avec les
identifiants de session et le détail du calcul, est archivée :
[archive/tokens.md](../archive/tokens.md), précédée de la note de départ
[archive/2026-11-09-surcharge-tokens.md](../archive/2026-11-09-surcharge-tokens.md).

## Ce qui part à chaque tour

Chaque appel au modèle renvoie un **préfixe** fixe avant la question :

| Poste | Ordre de grandeur |
|---|---|
| Fiche de l'agent (corps de `agents/eliza.md`) | ~3 400 tokens |
| Index des skills (noms, descriptions ; pas les corps) | ~2 000 tokens |
| `soul.txt` de Kilo et environnement | ~700 tokens |
| Descriptions des outils du registre Kilo | ~10 400 tokens avant le deny |
| Schémas JSON, appendice de `task`, écart du tokenizer | ~3 400 tokens |
| Schémas des serveurs MCP encore connectés | voir ci-dessous |
| `preferences.md` (mémoire personnelle) | selon le profil, ≤ 2 000 caractères |

Statut des chiffres : seuls 19 958 et 42 777 sont des entiers lus dans
l'API (`kilo.db`) ; les autres sont lus sur la barre de Kilo ou reconstitués
(caractères / 4).

## Occupation de la fenêtre

| Régime | Tokens | Fenêtre |
|---|---:|---|
| MCP coupés, avant deny | 19 958 (mesuré) | 17 % |
| MCP coupés, après deny du catalogue VS Code | 12,2 k | 10 % |
| **Affaire ordinaire : `lab` seul** (défaut) | 19,6 k | 16 % |
| Quatre serveurs dont Zotero | 35 k | 29 % |

Poids des serveurs MCP : Zotero ~12,7 k, `lab` ~7,3 k, SciX ~1,6 k,
papers ~1,1 k.

## Ce qui a été décidé

- **Deny scalaire du catalogue VS Code** pour Eliza et Chef (9 novembre) :
  20 k → 12,2 k. Seul un deny scalaire retire un outil du champ `tools` ;
  `ask` ne retire rien ([Permissions](04-permissions.md)).
- **Zotero éteint par défaut** (10 novembre) : `enabled: false`, à allumer
  pour une séance `/biblio` dans une **nouvelle session**.
- **`lab` reste toujours visible** : ses 7,3 k sont le verrou n°1 ; sans
  `doc_extract` dans le schéma, la trajectoire « bon marché » de l'agent est
  d'écrire un parseur.
- **Ne pas raccourcir les `SKILL.md`** pour gagner des tokens : leurs corps
  ne partent pas tant que le skill n'est pas chargé.

## Le cache de préfixe

Le fournisseur réutilise un préfixe **identique à l'octet près**. Un tour
suivant ne paie qu'environ 250 tokens neufs (la phrase et le bloc
`<environment_details>` horodaté). Conséquence pratique :

| Geste | Effet |
|---|---|
| Choisir le catalogue au premier message, puis ne plus y toucher | Cache conservé |
| Allumer ou couper un serveur MCP en cours de fil | Cache cassé : le tour suivant repaie tout le préfixe et l'historique |
| Besoin de Zotero au milieu d'une affaire | Nouvelle session dans le même dossier |

## Pistes écartées

Chargement différé des outils (`defer_loading`) : propre à l'API Anthropic,
indisponible via Albert (OpenAI-compatible). Catalogue d'outils variable à
chaque tour : casserait le cache.

## Lenteur d'ouverture du panneau Kilo

Sujet distinct du coût en tokens. L'enquête du 10 novembre (archivée :
[archive/2026-11-10-ouverture-kilo.md](../archive/2026-11-10-ouverture-kilo.md))
a conduit à remplacer le `.git` d'affaire par le store `.agentlab/` sans
`git.exe`. Mesures et réglages actuels :
[2026-11-18-ouverture-kilo-temps.md](../2026-11-18-ouverture-kilo-temps.md),
[2026-11-18-versions-sans-git-exe.md](../2026-11-18-versions-sans-git-exe.md),
[2026-11-19-demarrage-vscode.md](../2026-11-19-demarrage-vscode.md).
