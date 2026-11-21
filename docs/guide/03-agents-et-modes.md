# 3. Agents et modes Kilo

[Index](../README.md) · Précédent : [Usage quotidien](02-usage-quotidien.md) · Suivant : [Permissions](04-permissions.md)

## Principe

Un **agent** (un « mode » dans le menu Kilo) est une fiche `agents/<nom>.md` :

- un **frontmatter YAML** : description, `mode`, `model`, `permission` ;
- un **corps** : la consigne système (le « prompt ») de l'agent.

`config/detect_kilo.py --apply` lit ces fiches et les écrit dans le bloc
`agent` de la config Kilo ([Configuration](11-configuration.md)). On ne
modifie donc jamais l'agent dans Kilo : on modifie la fiche, puis on relance
`--apply`.

Un seul fil, un seul interlocuteur : Vivian parle à **Eliza**, qui délègue le
travail mécanique à des sous-agents via l'outil `task`.

## Les agents du dépôt

| Agent | Mode | Modèle | Écrit | Rôle |
|---|---|---|---|---|
| `eliza` | primary (défaut) | `albert/deepseek-v4-flash` | `NOTES.md`, `AGENTS.md`, `output/**/*.md`, `analysis/**/*.py`, `demandes/*.md` du harnais | Responsable documentaire : cadre, décide, délègue, tient `NOTES.md`. Persona |
| `chef` | primary | `albert/deepseek-v4-flash` | idem | Même carte qu'Eliza, **sans persona**. Pour une démo à un collègue |
| `ingest` | all (sous-agent masqué si `LAB_SINGLE_AGENT=1`) | `albert/deepseek-v4-flash` | `extracts/` seulement | Extraction : `doc_extract`, dépouillement dense |
| `deliver` | idem | `albert/deepseek-v4-flash` | `output/**/*.md` seulement | Rédaction et production DOCX / XLSX / PDF |
| `qa` | idem | `albert/deepseek-v4-flash` | rien | Contrôle factuel : `doc_check_citations`, unités, contradictions |
| `lint` | all | `albert/deepseek-v4-flash` | rien | Un seul appel `case_lint`, verdict brut |
| `vision` | all | `albert/gemma-4-31b-it` (entrée image) | rien | Décrit des pixels déjà visibles. Ne décide pas l'affaire |
| `grok` | primary, **opt-in** | `MODEL_GROK` (`xai/…`) | comme Eliza, sans `demandes/` | Siège d'essai dans le dossier ouvert : pas de `task`, ni mail, ni wiki, ni carte. Désactivé si `MODEL_GROK` est vide |

Dans ses comptes rendus, Eliza appelle ses sous-agents par un prénom :
**Malo** extrait (`ingest`), **Solène** rédige (`deliver`), **Irène** contrôle
(`qa`), **Iris** décrit (`vision`). Les briefs `task`, eux, restent
administratifs et sans persona.

## Eliza en pratique

- Tutoie Vivian, ton « de cabinet », un peu sec sur les chiffres ; **zéro
  persona** dans `output/`, `AGENTS.md` et tout livrable.
- Une salutation ne lance aucun outil.
- Ne lance aucune extraction avant que la question technique soit écrite
  dans `NOTES.md`.
- Délègue `/ingest`, `/deliver`, `/qa` via `task` ; ne délègue jamais
  l'arbitrage d'une contradiction ni le choix de ce qui entre dans un livrable.
- Décrit une image via `doc_describe_image`, jamais via `task` vers `vision`.
- Ne lance **aucune commande** shell et ne lit aucun binaire.
- Si un outil manque ou qu'une permission bloque le bon geste : skill
  `harness-demande`, fichier dans `demandes/` du harnais (commande `/retour`).
- Mémoire personnelle : voir [Mémoire](06-memoire.md) (elle peut proposer la
  commande `declare`, jamais la lancer).
- Avant de clore une affaire : `case_lint`.

## Le « coach »

**À vérifier.** Aucun agent, commande, skill ni consigne nommé « coach »
n'existe sur `master` (recherche sur `agents/`, `skills/`, `config/`,
`scripts/`, `mcp/`). Le comportement qui s'en approche est la **question de
fin de session** d'Eliza et de Chef : quand Vivian dit qu'elle s'arrête, une
seule question sur la façon de travailler, à partir d'au moins deux phrases
de Vivian encore présentes mot pour mot dans le fil, sans rédiger la règle à
sa place ([Mémoire](06-memoire.md#quand-eliza-ou-chef-propose-declare)). Un
« mode coach » relève d'un travail non fusionné.

## Le menu Kilo : `LAB_SINGLE_AGENT`

Interrupteur lu dans `.env` par `detect_kilo.py --apply` (défaut `1`) :

| Valeur | Menu | `ingest` / `deliver` / `qa` | `/ingest`, `/deliver`, `/qa` |
|---|---|---|---|
| `1` (défaut) | Eliza, Chef, vision (et lint) | `mode: subagent`, `hidden: true` | Passent par Eliza, qui délègue via `task` |
| `0` (repli) | Tous les rôles visibles | `mode: all` | Lancent l'agent directement |

Dans les deux cas, les **agents natifs de Kilo** (`code`, `build`, `plan`,
`ask`, `debug`, `explore`, `general`, `orchestrator`…) sont désactivés
(`disable: true`) : un mode « code » intégré reproposerait un parseur maison.
Seuls les agents système `compaction`, `summary` et `title` restent actifs :
les couper casserait la compaction, le titre et le résumé de session.

## Skills : le mode d'emploi chargé à la demande

Seule la `description` d'un skill part dans le prompt ; le corps n'est lu que
quand l'agent le charge. Skills du dépôt (`skills/`) : `case-intake`,
`doc-read`, `doc-write`, `lab-qa`, `vision`, `wiki`, `mail`, `carte`,
`biblio`, `memoire-personnelle`, `harness-demande`. Déclencheurs :
[reference.md](../reference.md#skills).

## Modifier un agent

1. Éditer `agents/<nom>.md` (ou demander via `/retour` ; Eliza n'édite pas
   `agents/`, `skills/`, `scripts/` ni `config/kilo.base.jsonc`).
2. `python config/detect_kilo.py --apply`, puis fermer et rouvrir VS Code.
3. Rejouer la recette [ACCEPTANCE.md](../ACCEPTANCE.md) si les permissions,
   les skills ou le MCP ont changé.
