# 11. Installation et configuration

[Index](../README.md) · Précédent : [Sources externes](10-sources-externes.md) · Suivant : [Budget tokens](12-budget-tokens.md)

Procédure complète (Linux, hors-ligne, raccourcis, gabarit Word) :
[install.md](../install.md).

## Installer (Windows)

Prérequis : Python 3.11+, git, VS Code avec l'extension **Kilo Code**. Ni
LibreOffice, ni Tesseract, ni GPU.

```powershell
git clone https://github.com/janot51/agent-lab.git
cd agent-lab
.\install.ps1 -SelfTest          # venv, dépendances, extension cite, tests, doctor
copy .env.example .env           # puis renseigner LAB_ALBERT_URL, etc.
setx ALBERT_API_KEY <clé>        # variable utilisateur, jamais dans .env
.\install.ps1 -ApplyConfig       # écrit la config Kilo (detect_kilo.py --apply)
```

Puis **fermer et rouvrir VS Code** : `AGENT_LAB_HOME` et les serveurs MCP ne
se voient pas à chaud. Ouvrir un dossier d'affaire, vérifier **30 tools** sur
le MCP `lab`.

Options de `install.ps1` : `-SelfTest`, `-ApplyConfig`, `-Offline`,
`-InstallSendTo` / `-UninstallSendTo` (menu Envoyer vers), `-InstallAhk` /
`-UninstallAhk` (raccourcis, accord DSI), `-InstallWeb` (venvs web et Zotero).

## Albert par défaut, Sidonie en option

| Élément | Valeur sur `master` |
|---|---|
| Modèle par défaut (`model`, `small_model`) | `albert/deepseek-v4-flash` |
| Agents texte | `albert/deepseek-v4-flash` (dans `agents/*.md`) |
| Agent `vision` | `albert/gemma-4-31b-it` (entrée image) |
| URL Albert | `LAB_ALBERT_URL` dans `.env` → `provider.albert.options.baseURL` |
| Clé Albert | variable Windows `ALBERT_API_KEY`, lue par Kilo via `{env:ALBERT_API_KEY}` |
| Sidonie | `LAB_GATEWAY_URL`, `LAB_LLM_API_KEY`, `MODEL_FLASH`, `MODEL_QWEN`, `MODEL_QWEN_THINK` ; utile aussi à l'extraction VLM |
| Grok (opt-in) | `MODEL_GROK=xai/…` ; vide = agent désactivé |

Changer le modèle d'un agent : modifier `model:` dans `agents/<nom>.md`, puis
`-ApplyConfig`.

## `config/detect_kilo.py` : le configurateur

Un modèle ne peut pas deviner la forme exacte de la config Kilo d'une
machine. Le script **lit** la machine, **construit** la config, la **valide**
contre le schéma figé `config/kilo.schema.json`, puis seulement l'écrit.

```powershell
python config/detect_kilo.py                # diagnostic seul, n'écrit rien
python config/detect_kilo.py --build --out <fichier>   # construit sans toucher Kilo
python config/detect_kilo.py --apply        # sauvegarde horodatée puis fusion
```

Ce que fait `--apply`, dans l'ordre :

1. détecte le dialecte (Kilo v7 `permission`, ou extension héritée
   `customModes`) ;
2. construit le bloc `agent` depuis `agents/*.md` (frontmatter → config,
   corps → prompt) et désactive les agents natifs Kilo ;
3. applique les interrupteurs de `.env` : `LAB_SINGLE_AGENT`, `LAB_WEB`
   (web, SciX, papers, Zotero), `MODEL_GROK`, `LAB_MODEL_CONTEXT` ;
4. substitue `{{AGENT_LAB_HOME}}`, `{{PYTHON}}`, URL et Model IDs ;
5. valide le patch contre le schéma ;
6. sauvegarde la config existante, puis fusionne : les clés personnelles
   sont conservées ; `agent`, `mcp`, `skills`, `command`, `permission` sont
   celles du dépôt ; un provider déjà déclaré n'est pas écrasé ;
7. inscrit le chemin de `preferences.md` dans `instructions`
   ([Mémoire](06-memoire.md#préférences-chargées-au-démarrage)) ;
8. copie les plugins `config/kilo-plugin/*` dans le dossier `plugin/` de Kilo.

Codes de sortie : `0` succès, `1` dialecte indécis ou config invalide, `2`
usage, `3` rien trouvé. Config globale écrite :
`%USERPROFILE%\.config\kilo\kilo.jsonc`.

## Réglages notables de `kilo.base.jsonc`

| Clé | Valeur | Pourquoi |
|---|---|---|
| `default_agent` | `eliza` | Siège quotidien |
| `snapshot` | `false` | Pas de snapshots git lents ; l'historique passe par `.agentlab/` |
| `compaction.auto` | `true` | Ne joue que si le modèle déclare sa fenêtre (`LAB_MODEL_CONTEXT`, ex. `albert/deepseek-v4-flash=131072`) |
| `skills.paths` | `{{AGENT_LAB_HOME}}/skills` | Les skills restent dans le dépôt |
| `mcp` | `lab`, `scix`, `papers`, `memoire` | Voir [MCP `lab`](05-mcp-lab.md) |

Réglage VS Code à laisser à `false` : `kilo-code.new.browserAutomation.enabled`
(sinon Kilo démarre un MCP Playwright avant chaque prompt).

Le fichier `.kilo/kilo.jsonc` du dépôt ne contient que `"snapshot": false`
(config locale quand on ouvre le dépôt lui-même).

## Vérifier : `doctor.py`

```powershell
& $env:AGENT_LAB_HOME\.venv\Scripts\python.exe $env:AGENT_LAB_HOME\doctor.py
```

Chaque `ECHEC` critique affiche sa commande de correctif ; les `NOTE` ne
bloquent pas. À lancer **avant** de laisser un agent « réparer ».

## Mettre à jour

```powershell
git pull
.\install.ps1 -SelfTest
.\install.ps1 -ApplyConfig
```

Puis rouvrir VS Code. Un `.env` modifié n'est pris en compte qu'au prochain
`-ApplyConfig` (`detect_kilo.py` lit `.env` au `--apply`). Détail :
[install.md](../install.md#mettre-à-jour).
