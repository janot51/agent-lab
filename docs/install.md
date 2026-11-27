# Installation

Pour qui : première machine, ou nouveau PC de travail. Compte 15 à 30 minutes
la première fois si Edge ou Chrome est déjà là. Chromium Playwright (~330 Mo)
et `-SelfTest` (pytest souvent autour de 10 minutes) allongent ce délai.
Ensuite, 5 minutes.

## Prérequis

- Windows 10/11 (PowerShell 5.1 ou 7) ou Linux/macOS
- Python **3.11+** (wheels 3.12 et 3.13). Sur ce dépôt, 3.12.6 a servi aux tests
- git, pip, VS Code, extension **Kilo Code**
- Accès PyPI, ou un dossier `vendor/` de wheels (mode hors-ligne)
- Aucune dépendance Office : pas de LibreOffice, pas de Tesseract, pas de GPU.
  Mermaid utilise Edge ou Chrome s'ils sont déjà là ; sinon l'installeur pose
  Chromium Playwright.

Ripgrep n'est pas une étape de l'installeur. Si `grep` ou `glob` échoue
parce que GitHub est filtré, le geste sans admin est dans
[depannage.md](depannage.md) (section « Ripgrep absent »).

Dépôt privé : [https://github.com/janot51/agent-lab](https://github.com/janot51/agent-lab).
Il te faut un compte autorisé (`gh auth login` si le clone HTTPS échoue).

## Installer

```powershell
git clone https://github.com/janot51/agent-lab.git
cd agent-lab
.\install.ps1 -SelfTest
```

Linux / macOS : `chmod +x install.sh && ./install.sh --self-test`.

L'installeur :

1. Choisit un Python 3.11+ (3.13, puis 3.12, puis 3.11)
2. Crée `.venv` dans le dépôt, installe `requirements.txt` (+ pytest si `-SelfTest`)
3. Pose `AGENT_LAB_HOME` au niveau **utilisateur** (aucun admin)
4. Copie l’extension **agent-lab cite** dans
   `%USERPROFILE%\.vscode\extensions\agent-lab.cite-<version>` (clics PDF dans
   l’aperçu des `output/*.md`, et **carte mentale** d’une note `output/*.md` :
   commande palette ou bouton « agent-lab : carte de la note » dans la barre de
   titre de l’éditeur ; la carte se met à jour à chaque sauvegarde du Markdown).
   **Fermer puis rouvrir VS Code** après la première install ou une mise à jour.
   Cursor n’est pas la cible.
5. Si `-SelfTest` : fabrique les fixtures, lance pytest, lance le smoke MCP
6. Construit la config Kilo dans `config/build/` **sans l'écrire** dans Kilo
7. Lance `doctor.py`

`-SelfTest` n'a pas besoin de `.env`, de Node.js ni de `SCIX_API_TOKEN`.
Ces trois-là servent au gateway et à `-InstallWeb`. Si ni Edge ni Chrome n'est
installé, l'installeur télécharge Chromium (~330 Mo). Un 403 « Noncompliant
action » sur les miroirs Microsoft (`dbazure`, `prss.microsoft.com`) est un
WARN : le téléchargement reprend sur `cdn.playwright.dev` et l'install continue.

Ne copie pas un `.venv` d'une machine à l'autre : les versions de Python
diffèrent. Relance l'installeur.

Hors-ligne :

```powershell
# machine connectée
.\.venv\Scripts\python.exe -m pip download -r requirements.txt -d vendor
# machine isolée
.\install.ps1 -Offline
```

## Renseigner le gateway

Copier `.env.example` vers `.env` (ce fichier n'est pas commité) :

```
LAB_ALBERT_URL=https://albert.example/v1
# setx ALBERT_API_KEY <ta clé>   (variable utilisateur, pas dans .env)
LAB_GATEWAY_URL=https://llm.intra.corp/v1
LAB_LLM_API_KEY=...
MODEL_FLASH=<id DeepSeek Flash, tool-calling, sans thinking>
MODEL_QWEN=<id Qwen, vision et Q&A, thinking éteint>
MODEL_QWEN_THINK=<id Qwen DISTINCT, thinking allumé>
MODEL_VISION=albert/gemma-4-31b-it
```

`MODEL_QWEN_THINK` n'est pas un drapeau Kilo. Sur vLLM / SGLang, `enable_thinking`
se règle dans le template de chat. Demande à l'administrateur **deux Model IDs**.
Puis `.\install.ps1 -ApplyConfig`. `LAB_ALBERT_URL` et `LAB_GATEWAY_URL`
remplacent un `A-RENSEIGNER` ou le seed Albert que Kilo a posé au premier
lancement (`albert.api.etalab.gouv.fr`). Une URL déjà choisie dans `kilo.jsonc`
n'est pas écrasée : le rapport `--apply` le dit. Ce n'est pas une substitution
live : Kilo ne relit pas le `.env` pour ces URL (contrairement à
`ALBERT_API_KEY`).

`LAB_GATEWAY_URL` et `LAB_LLM_API_KEY` restent requis pour l'extraction VLM et
`doc_describe_image` sur un `MODEL_VISION` nu. `MODEL_*` Sidonie peuvent rester
vides : `doctor` affiche alors « à renseigner » (non bloquant). Changer le modèle
d'un agent, c'est modifier `model:` dans `agents/<nom>.md` (les 7 lignes pour
revenir à Sidonie), puis `.\install.ps1 -ApplyConfig`. Détail :
[.env.example](../.env.example).

### Agent Grok, opt-in

Vide, `MODEL_GROK` laisse l'agent désactivé. `doctor` ne le signale pas.
Pour l'ouvrir sur une affaire de test :

```powershell
kilo auth login -p xai
```

Choisir **xAI Grok OAuth (SuperGrok Subscription)**. Aucune clé dans `.env`
ni dans le dépôt. Puis, dans `.env`, l'id qualifié affiché par Kilo, par
exemple `MODEL_GROK=xai/grok-4`. Ajouter `xai` à `enabled_providers` dans
le `kilo.jsonc` local (pas dans `config/kilo.base.jsonc`), puis
`.\install.ps1 -ApplyConfig`. Le prochain apply conserve cette ligne : le
sélecteur d'Eliza peut alors proposer Grok. Ne pas changer le modèle
d'Eliza sur une affaire réelle. Ouvrir l'agent **Grok** dans le dossier de
l'affaire de test.

### Bibliothèque Zotero (avec LAB_WEB)

Avec `LAB_WEB=1`, `install.ps1 -InstallWeb` crée aussi `.venv-zotero`
(`requirements-zotero.lock.txt`, dossier `vendor-zotero/` en mode hors-ligne).
`detect_kilo.py --apply` déclare le serveur MCP `zotero` en local stdio. Test
manuel rapide :

1. `setx LAB_WEB 1`, puis `.\install.ps1 -InstallWeb` — **fermer VS Code**
   avant l'étape (le serveur garde `.venv-zotero` ouvert).
2. Ouvrir **Zotero 7**, activer l'API locale (Réglages > Avances).
3. `.\install.ps1 -ApplyConfig`, fermer et rouvrir VS Code.
4. `python doctor.py` : ligne Zotero, Python `.venv-zotero`, API
   `127.0.0.1:23119`, handshake 35 outils si Zotero est ouvert.
5. Dans une affaire de test : `/biblio` avec une requête connue ; chaque outil
   Zotero passe par l'invite `ask` ; le chat montre des URLs en clair.

Sans Zotero ou sans venv : doctor affiche une **NOTE** (`-InstallWeb`), pas
d'échec critique sur le handshake.

### Qui lit `.env` ?

| Consommateur | Lit `.env` ? | Sinon |
|---|---|---|
| `config/detect_kilo.py` (`--build` / `--apply`) | **Oui**, après les variables d'environnement | Placeholders `A-RENSEIGNER-*` |
| `doctor.py` | Non pour le gateway ; `.env` via `wiki.py diagnose` pour Confluence | `setx` / profil shell |
| `extract.py` (tier VLM) | **Oui** pour `LAB_*` (env processus d'abord) | variables utilisateur si tu veux surcharger sans toucher `.env` |
| `wiki.py` | **Oui** (env processus d'abord, puis `$AGENT_LAB_HOME/.env`) | le token n'est **jamais** cuit dans `kilo.jsonc` |
| Kilo, après `--apply` | Non | les Model IDs sont **cuits** dans `kilo.jsonc`. `{env:ALBERT_API_KEY}` est lu par Kilo dans l'environnement Windows, pas dans `.env` |

Conséquence : remplir `.env` **puis** `.\install.ps1 -ApplyConfig` pour le
gateway. Un `.env` édité plus tard ne change pas `kilo.jsonc` tant que tu ne
relances pas `--apply`. Exception : le token Confluence, lu à chaque appel
par `wiki.py`.

Le tier VLM d'extraction (scans) est indépendant du provider Kilo. Pour
l'activer, `LAB_GATEWAY_URL`, `LAB_LLM_API_KEY` et `LAB_MODEL_VISION` doivent
être visibles du processus MCP **ou** renseignées dans `$AGENT_LAB_HOME/.env`
(lues par `extract.py` à chaque appel). Le laisser éteint est le défaut, et c'est correct.

### Fenêtre de contexte et compaction

Sans fenêtre de contexte déclarée sur un modèle, Kilo ne compacte pas
automatiquement : la séance finit par perdre le fil. Lance
`python config\detect_kilo.py` : il liste les modèles personnalisés concernés,
l'état de `compaction.auto`, `KILO_DISABLE_AUTOCOMPACT` et le modèle de résumé.

Dans `.env`, renseigne **uniquement** les modèles de providers personnalisés qui
n'ont **pas** encore de bloc `limit` dans ton `kilo.jsonc`, par exemple
`LAB_MODEL_CONTEXT=sidonie/GLM-5.3-Flash=200000` ou
`LAB_MODEL_CONTEXT=albert/deepseek-v4-flash=<valeur>` et
`LAB_MODEL_OUTPUT=albert/deepseek-v4-flash=<valeur>`. La base ne déclare pas de
fenêtre pour Albert ; un `limit` déjà présent dans ton `kilo.jsonc` est conservé.
Un modèle qui déclare déjà sa fenêtre n'est **jamais** modifié par
`install.ps1 -ApplyConfig`. `LAB_MODEL_OUTPUT` est facultatif ; vide signifie
sortie inconnue (`limit.output` = 0, défaut Kilo). `LAB_COMPACTION_MODEL` :
laisse vide pour que le **modèle de la session** rédige les résumés ; mets
`session` une fois pour retirer un ancien réglage posé par une ancienne
application.

Seuils indicatifs après application : GLM à 200000 tokens compacte vers
168000 (84 %) ; DeepSeek déjà déclaré compacte vers 114688 (87,5 %). Tu peux
forcer un résumé avec `/compact` avant une longue lecture. `KILO_DISABLE_AUTOCOMPACT`
désactive toute compaction automatique. Pour changer une fenêtre déjà écrite dans
`kilo.jsonc`, modifie le fichier à la main : le harness ne réécrit jamais un
`limit` existant.

Wiki Confluence (optionnel) : `CONFLUENCE_USER` et `CONFLUENCE_TOKEN` dans
`.env` (compte personnel). Pas besoin de `--apply` pour le token : `wiki.py`
le relit. Ensuite `python scripts/wiki.py diagnose`. Si l'admin refuse le
token « outil IA », exporter la page en PDF dans `sources/` puis `doc_extract`.

Recherche web (optionnel) : `setx LAB_WEB 1`, `setx KILO_WEBSEARCH_PROVIDER exa`,
token `SCIX_API_TOKEN` (SciX / NASA ADS), puis une fois
`.\install.ps1 -InstallWeb` (npm ci sur `node_modules-web` + venv isole
`.venv-web` pour `paper-search-mcp`, mcp 1.x),
fermer toutes les sessions, `.\install.ps1 -ApplyConfig`, rouvrir VS Code.
Avec `LAB_WEB=0` (défaut), les outils web **et** le serveur Zotero sont absents
dans `kilo.jsonc` (tout `zotero_*` en `deny`).

`-InstallWeb` pose deux serveurs. `scix-mcp` 1.1.0 (Node) interroge SciX, le
catalogue NASA qui prolonge l'Astrophysics Data System : notices, bibcode,
citations. `paper-search-mcp` 0.1.4 (`.venv-web`) interroge arXiv, OpenAlex,
Crossref et HAL, en recherche seule. Au démarrage, `scripts/launch_scix.py`
et `scripts/launch_papers.py` ajoutent les racines du magasin Windows : Node
et `requests` ne le lisent pas seuls, et une inspection TLS d'entreprise
coupe sinon les deux MCP. Le lanceur papers remplace aussi l'agent HTTP
d'arXiv : le filtre refuse `paper-search-mcp/1.0` sur l'API. Le
téléchargement et Sci-Hub restent refusés.
Choix du catalogue et liste des outils : [usage.md](usage.md)
(Recherche externe) et [reference.md](reference.md).

`npm ci` ne concerne que SciX. Papers passe par pip dans `.venv-web`.
Sur Windows, `install.ps1` appelle `npm.cmd` : le wrapper PowerShell `npm.ps1`
n'est pas signé et ExecutionPolicy l'arrête.

Sur un poste dont `~\.npmrc` envoie npm vers Artifactory
(`https://artifactory.cnes.fr/artifactory/api/npm/npm-remote/`), deux pannes
se succèdent. Le fichier attendu à la fin est
`node_modules-web\node_modules\scix-mcp\build\index.js`.

1. **Certificat.** La clé `cafile` du `.npmrc` remplace le magasin de Node.
   Le bundle CNES habituel ne contient que les autorités internes (AC RACINE,
   AC CARTE, AC TECHNIQUE). Artifactory présente un certificat public :
   `artifactory.cnes.fr`, émis par `GEANT TLS RSA 1`, racine
   `HARICA TLS RSA Root CA 2021`. npm s'arrête sur
   `SELF_SIGNED_CERT_IN_CHAIN` et n'écrit pas `index.js`.
   `NODE_TLS_REJECT_UNAUTHORIZED=0` ne corrige pas ça : npm vérifie avec le
   `cafile`. Copier le bundle, y ajouter les trois PEM de la chaîne, relancer
   `npm.cmd ci --prefix node_modules-web`. Ne pas passer `--cafile` sur la
   commande : npm oublie alors le `.npmrc`, donc le jeton.
2. **Jeton.** Une fois le TLS levé, le même `npm ci` peut répondre `E401`
   (`Incorrect or missing password`). Le registre n'accepte pas une lecture
   anonyme, et la ligne `_authToken` du `.npmrc` est refusée. Générer un
   identity token dans Artifactory, remplacer cette ligne, relancer `npm ci`.
   Le jeton ne va ni dans le dépôt, ni dans le chat.

Puis `.\install.ps1 -ApplyConfig`, fermer et rouvrir VS Code. `doctor.py`
contrôle `index.js`, Node, `.venv-web` et `SCIX_API_TOKEN`.

## Menu Envoyer vers (Windows, optionnel)

Après `-ApplyConfig` :

```powershell
.\install.ps1 -InstallSendTo
```

Crée deux raccourcis dans le menu **Envoyer vers** : ajouter des fichiers à
une affaire (`tools\agentlab_add.py`, console visible pendant le travail) et
ouvrir Kilo dans le dossier (`tools\agentlab_chat.py`, Console Host : le
collage `Ctrl+Shift+V` / `Shift+Insert` arrive au TUI). Depuis une référence,
hors affaire, ajouter propose la liste des affaires du projet `.agent-lab`.
Retrait : `-UninstallSendTo`. Relancer `-InstallSendTo` pour mettre à jour
le raccourci chat.

## Raccourcis clavier AutoHotkey (Windows, optionnel, accord DSI)

**Avant d'installer**, obtenir l'accord de la DSI pour AutoHotkey v2 et pour le
script `tools/agent-lab.ahk`.

Fiche DSI (lecture rapide) :

- script en **texte brut** (`tools/agent-lab.ahk`, relisible) ;
- **aucun** accès réseau dans le script ;
- **aucune** écriture dans le registre, **aucun** démarrage automatique, **aucun**
  droit administrateur, **aucune** entrée de menu contextuel ;
- chaque action est exécutée par Python (`tools/agentlab_ahk.py`), avec les mêmes
  verrous que le chat et « Envoyer vers » ;
- l'installeur affiche l'empreinte **SHA-256** du script pour contrôle.

Installation (opt-in) :

```powershell
.\install.ps1 -InstallAhk
```

Si AutoHotkey v2 est installé hors emplacement standard, définir la variable
d'environnement utilisateur `LAB_AHK` vers `AutoHotkey64.exe` (ou
`AutoHotkey32.exe`), puis relancer la commande ci-dessus.

Retrait du raccourci menu Démarrer uniquement :

```powershell
.\install.ps1 -UninstallAhk
```

`-UninstallAhk` retire seulement le raccourci du menu Démarrer : il **ne ferme pas**
le script AutoHotkey déjà lancé (icône dans la zone de notification).

Le script se lance **à la main** : raccourci « agent-lab (raccourcis clavier) »
dans le menu Démarrer, ou double-clic sur `tools\agent-lab.ahk` si AutoHotkey v2
est installé. Rien n'est ajouté au dossier Démarrage Windows.

## Brancher Kilo

```powershell
.\install.ps1 -ApplyConfig
```

Effet :

- détecte le dialecte (v7 `permission` vs extension héritée `customModes`)
- sauvegarde horodatée de la config existante
- fusionne : tes clés perso sont conservées ; `agent`, `mcp`, `skills`,
  `command`, `permission` sont les nôtres. Un provider déjà nommé (ex.
  `sidonie`, `albert`) n'est pas écrasé ; on n'ajoute que les IDs absents,
  et `modalities` si ton entrée n'en a pas. `enabled_providers` : on ajoute
  `sidonie` et `albert` à ta liste. Pour couper un provider, mets-le dans
  `disabled_providers`.
- n'écrase rien si la fusion viole le schéma officiel

Puis **fermer et rouvrir VS Code**. `AGENT_LAB_HOME` et le serveur MCP ne se
voient pas à chaud.

Contrôles :

1. Panneau Kilo → MCP `lab` → 30 tools
2. `.\.venv\Scripts\python.exe doctor.py` : zéro `ECHEC` critique
3. Ouvrir un dossier d'affaire (pas ce dépôt) et coller [premiere-session.md](premiere-session.md)
4. Dérouler [ACCEPTANCE.md](ACCEPTANCE.md) une fois par machine

## Gabarit Word maison

Optionnel. Déposer le modèle de styles dans
`templates/reference.docx`. `doc_write_docx` s'en sert automatiquement.
Sans lui, les Word sortent lisibles, sans charte.

## Mettre à jour

```powershell
git pull
.\install.ps1 -SelfTest
.\install.ps1 -ApplyConfig
```

Rouvrir VS Code. Relire `doctor.py` s'il signale un désaccord de versions
`pymupdf` / `pymupdf4llm` : les deux doivent être **identiques**.
