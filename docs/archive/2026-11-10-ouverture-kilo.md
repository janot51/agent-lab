# Ouverture lente du panneau Kilo

> **Archivé le 21 novembre 2026** (refonte de la documentation). Peut être obsolète ; le code gagne. Synthèse à jour : [Budget tokens](../guide/12-budget-tokens.md#lenteur-douverture-du-panneau-kilo).

Comparaison du 18 novembre (PC perso, avant et après le store `.agentlab`) :
[2026-11-18-ouverture-kilo-temps.md](../2026-11-18-ouverture-kilo-temps.md).

Note du 10 novembre 2026. Mesures faites le jour même sur la machine
Windows d'entreprise, PowerShell, réseau sans proxy WinHTTP. Rien n'a été
modifié dans `kilo.jsonc`, `.env`, ni les agents. `detect_kilo.py --apply`
n'a pas été lancé. Les essais ont utilisé des copies de config dans le
dossier temporaire, puis les processus `kilo.exe` de test ont été arrêtés.

Le symptôme de départ est celui de Vivian : le panneau Kilo dans VS Code
reste longtemps sur « Chargement ». Ce n'est pas la durée d'un tour de
modèle une fois le champ de saisie utilisable. Ces deux lenteurs n'ont pas
été mélangées. Le premier token et l'indication « considering next steps »
n'ont pas été mesurés : aucun prompt n'a été envoyé au modèle.

Binaire : extension `kilocode.kilo-code-7.8.27-win32-x64`, fichier
`bin\kilo.exe`, 266 Mo, `kilo.exe --version` affiche `7.8.27`. Plugin
déclaré dans `~\.config\kilo\package.json` : `@kilocode/plugin` 7.2.40,
présent dans `node_modules`. Affaire ouverte pendant la session lente :
`C:\Users\bernardv\Documents\10. CAPTEURS OPTO\R&T\tests`.

## Ce que la doc Kilo dit, et ce que le paquet 7.8.27 fait

Pages lues le 10 novembre 2026.

- [Settings](https://kilo.ai/docs/getting-started/settings). La config
  globale est `~/.config/kilo/kilo.jsonc`. Une config de projet
  (`kilo.jsonc` ou `.kilo/kilo.jsonc`) prend le pas. `experimental.mcp_timeout`
  apparaît dans l'exemple à 30000, sans unité dans cette page.
- [MCP dans l'extension](https://kilo.ai/docs/automate/mcp/using-in-kilo-code).
  Le champ `timeout` est en millisecondes. Le texte annonce 10 secondes
  pour un serveur local et 15 pour un serveur distant si la clé est absente.
- [MCP dans le CLI](https://kilo.ai/docs/automate/mcp/using-in-cli).
  La même clé est « Timeout in ms for fetching tools ». Le défaut annoncé
  est 5000. `enabled: false` laisse le serveur dans le fichier sans le
  démarrer. `kilo mcp list` existe.
- [Architecture de l'extension](https://kilo.ai/docs/contributing/architecture/vscode-extension).
  L'extension est un client de `kilo serve`. Le démarrage est paresseux,
  à la demande du client. Un prewarm d'autocomplétion peut lancer le
  serveur dès l'activation. Le health est un poll toutes les 10 secondes,
  timeout 3 secondes, sur `/global/health`. Quinze secondes sans événement
  SSE coupent le flux et reconnectent.
- Schéma `https://app.kilo.ai/config.json`, référencé par le `$schema` du
  `kilo.jsonc` local. `experimental.mcp_timeout` y est décrit comme un
  délai en millisecondes pour les requêtes MCP, et marqué `deprecated`.

Dans le JavaScript de l'extension 7.8.27, le seul `prewarm` trouvé concerne
la capture audio, pas le serveur. `ServerManager` fait
`spawn(kilo.exe, ["serve", "--port", "0"])` au premier `doConnect`, et
abandonne si la ligne `listening` n'arrive pas en 30 secondes. Le journal
VS Code du 10 novembre à 15:16:03 montre l'activation
`onView:kilo-code.SidebarProvider`, pas un démarrage avec VS Code.
Les réglages `kilo-code.new.autocomplete.*` sont à false.

Le code amont (`packages/opencode/src/mcp/index.ts`, `packages/opencode/src/config/mcp.ts`)
utilise `mcp.timeout` pour la connexion, en millisecondes. S'il est absent,
la constante de connexion est 30 secondes. `experimental.mcp_timeout` ne
sert que de repli pour les appels suivants. Un essai local avec
`timeout: 5000` et un processus qui ne parle pas MCP a renvoyé :
`Operation timed out after 5000ms`.

`packages/opencode/src/project/project.ts` reconnaît le dossier au premier
accès. S'il n'y a pas de `.git`, il s'arrête tout de suite et pose le
worktree à `/`. S'il y a un `.git` et que `git` est sur le PATH, il lance
`rev-parse --git-common-dir`, `config --bool core.bare` et
`rev-parse --show-toplevel`. `rev-list --max-parents=0 HEAD` ne part que
si l'identifiant n'est pas déjà dans `.git/kilo`. `Git.remote` ajoute
`remote get-url origin`.

## Quatre horloges

| Horloge | Ce qui a été chronométré | Résultat |
|---|---|---|
| Panneau VS Code | Fenêtre du 10 novembre 15:15:58, dossier `R&T\tests` | Activation Kilo 15:16:03. Processus `kilo.exe` vers 15:16:20. À 15:17:06 et 15:17:39 : `KiloProvider: Failed to fetch config: TypeError: terminated` (socket fermée, pile undici). L'heure où le champ de saisie accepte du texte n'a pas été prise : l'interface n'a pas été pilotée, et le journal ne contient pas de succès |
| Serveur sain | `kilo serve` sur un port libre, puis `GET /global/health` | Écoute TCP en 0,9 s, 2,5 s et 2,4 s. Health 200 en 0,25 à 0,41 s ensuite |
| Premier token | Un prompt | Non mesuré |
| « considering next steps » | Un tour d'agent | Non mesuré |

`kilo.db` fait 163 Mo. L'ouvrir en lecture seule prend 1 ms, une requête
`pragma` 72 ms. `kilo.jsonc` fait 100 Ko. Lire `webview.js` (23,5 Mo) et
`extension.js` (9,7 Mo) depuis le disque prend 47 ms et 36 ms. Le temps
pour que l'hôte d'extension évalue ce JavaScript n'a pas été isolé.

Aucun `kilo.jsonc` de projet dans `R&T\tests`. `agent-lab` a un
`.kilo/kilo.jsonc`, qui ne s'applique pas à cette affaire. `LAB_WEB` est
vide dans l'environnement Windows. `build_config()` sans `--apply` lit
`.env`, y trouve `LAB_WEB=1`, et prépare scix et papers avec
`enabled: true` et `timeout: 600000`. Zotero reste `enabled: false`.

## Waterfall du 10 novembre

Session VS Code réelle, une fois. Le dossier de travail est
`workspaceStorage\6338b664…`, qui pointe vers `R&T\tests`.

L'hôte d'extension démarre à 15:16:02. Kilo s'active à 15:16:03 parce que
la vue est ouverte. L'hôte est marqué injoignable de 15:16:06 à 15:16:11,
puis encore autour de 15:16:50, 15:16:59 et 15:17:13. Git, Copilot et
l'extension de conteneurs s'activent dans la même minute. `kilo.exe`
n'existe qu'à partir d'environ 15:16:20. Le journal serveur
(`2026-11-10T141620.log`, heures UTC) passe de la surveillance du processus
parent à l'abonnement `session.turn.open` en 21 secondes. Le marketplace
part à ce moment-là, pas avant.

Les quatre catalogues `https://api.kilo.ai/api/marketplace/{agents,mcps,skills,plugins}`
répondent HTTP 200 en 1,2 à 1,6 s dans ce journal. Le même jour, deux
autres sessions serveur montrent le même ordre de grandeur. Un `curl.exe`
Schannel nu vers ces URL, vers `https://models.dev/api.json` et vers
`https://app.kilo.ai/config.json` échoue en 0,06 à 0,09 s avec
`CRYPT_E_NO_REVOCATION_CHECK`. Avec `--ssl-no-revoke`, `models.dev` rend
5,9 Mo en 0,99 s et 1,14 s, depuis `104.21.51.36` et `172.67.220.122`.
`curl -6` vers `models.dev` échoue en 4 à 7 ms. `inception.kilo.dev` n'a
pas de nom DNS. WinHTTP est en accès direct.

Pendant un `kilo serve` de test, `netstat` montre une session TCP établie
vers ces adresses de `models.dev` alors que `GET /config` répond déjà 200.
Kilo joint donc le catalogue. Ce transfert ne retient pas la réponse de
config. Le marketplace, lui, est demandé par l'extension après que le
serveur a déjà assez avancé pour abonner le bus. Il n'ouvre pas le trou
de 21 secondes.

Essais contrôlés, `kilo serve` lancé à la main avec le même genre
d'environnement que l'extension (`KILO_CLIENT=vscode`, filewatcher coupé,
`NODE_USE_SYSTEM_CA=1`). Le dossier de travail ou le paramètre `directory`
est `R&T\tests`, sauf mention contraire.

| Étape | Durée | Lecture |
|---|---|---|
| `kilo.exe --version` | 1 179 ms, puis 1 126 ms | Le binaire de 266 Mo ne met pas plusieurs secondes à répondre une fois en cache |
| Écoute du port | 943 ms, 2 496 ms, 2 357 ms | Trois ports libres. Les relances immédiates sur le même port ont été écartées : le port peut rester pris |
| `GET /global/health` | 250 à 410 ms, code 200 | Le serveur est sain bien avant la config du dossier |
| `GET /config` sur un dossier vide, sans git, même `kilo.jsonc`, corps 86 155 octets | 1 807 ms, puis 1 313 ms | Le poids du JSON et des prompts d'agents est dans les deux cas |
| `GET /config` sur `R&T\tests`, même corps | 5 245 ms, 5 114 ms, 6 518 ms à froid ; 855 ms au second appel du même processus | Le surcoût est le premier contact avec ce dossier |
| Git pendant ce `GET /config` | `rev-parse --show-toplevel` 893 ms, `--git-common-dir` 887 ms, `remote get-url origin` 1 339 ms, `--is-inside-work-tree` 987 ms | Enfants du processus serveur pendant la requête. Rejoués à la main dans l'affaire |
| `GET /config/overlay` à chaud | 730 ms, 419 Ko | Le panneau le demande en parallèle de `/config` |
| `GET /experimental/capabilities` | 462 ms | Idem |
| `GET /mcp`, config réelle | 9 917 ms, puis 7 430 ms | `lab`, `scix` et `papers` passent à `connected`. `zotero` reste `disabled`. Aucun processus zotero |
| `GET /mcp`, lab seul, config temporaire | 3 370 ms | Un Python du venv, relancé par `anaconda3\python.exe` |
| `GET /mcp`, aucun serveur | 576 ms | |
| Serveur MCP muet, `timeout: 5000` | mur 7 549 ms | Erreur exacte : `Operation timed out after 5000ms`. Le `GET /config` d'à côté a répondu en 4,5 s |
| Indexation alors que `indexing.enabled` est false | ligne « initializing project indexing », puis statut +14 ms | Le code passe, le travail est négligeable |
| `conda info --json --offline` | 5 061 ms | Vu comme enfant seulement quand une config temporaire migre les permissions bash. Absent du `GET /config` du `kilo.jsonc` quotidien |

`fetchSnapshot`, dans l'extension, attend en parallèle `/config`,
`/global/config`, `/config/overlay` et `/experimental/capabilities`. Il
envoie ensuite `configLoaded` à la webview. Il n'appelle pas `/mcp`.
`common.loading` dans la webview française vaut « Chargement ».

Chaque serveur MCP local est un `python.exe` du venv qui se relance tout
de suite sous `C:\Users\bernardv\AppData\Local\anaconda3\python.exe`.
`launch_scix.py` démarre ensuite `node.exe` v22.14.0, celui de
`Documents\91. LOGICIELS`, pas le Node d'Anaconda. Dans ces essais, scix
est arrivé à `connected`. Le Node muet d'une enquête précédente n'a pas
été revu.

## Goulot reproduit

Le premier `GET /config?directory=<affaire>` dure 5,1 à 6,5 secondes sur
`R&T\tests`, et 1,8 seconde sur un dossier qui n'est pas un dépôt, avec
le même corps de 86 Ko. Pendant ces secondes, `kilo.exe` enchaîne des
`git.exe`. Le fichier `.git\kilo` de l'affaire contient déjà
`33fa98ff27a7f091bd37aeb04abad83ab2bdd111`. D'après `project.ts`, ce fichier
évite `rev-list`. Il n'évite pas `git-common-dir`, `core.bare`,
`show-toplevel` ni `remote get-url origin`. `git` résout vers
`C:\Program Files\Git\cmd\git.exe`.

`GET /mcp` prend 7,4 à 9,9 secondes avec les trois serveurs connectés,
3,4 secondes avec lab seul, 0,6 seconde sans serveur. Ce temps n'est pas
dans le `Promise.all` qui débloque le panneau. Couper scix et papers ne
retire pas les 6,5 secondes du premier `GET /config`.

La session VS Code de 15:16 va plus loin que ces 6,5 secondes. Environ
17 secondes séparent l'activation de la vue et la naissance de `kilo.exe`.
Ensuite le fetch config est coupé (`terminated`) alors qu'un `curl` vers
le même endpoint, sur un serveur de test, reçoit 200. Ce couperet n'a pas
été reproduit hors de VS Code. L'hôte d'extension était injoignable dans
les mêmes secondes. Les 6,5 secondes expliquent le froid serveur. Elles
n'expliquent pas à elles seules l'attente jusqu'à l'erreur de 15:17:06.

## Pistes de la première enquête

1. « Seuls trois leviers réduisent l'ouverture » : non pour le panneau.
   Sans aucun MCP, le `GET /config` du dépôt git reste à 6,5 secondes.
   Le timeout de 600000 ne s'applique pas à cet appel. `models.dev` est
   contacté en parallèle, et la config répond quand même.
2. `LAB_WEB` vide sous Windows et `LAB_WEB=1` dans `.env` : oui. C'est un
   piège au moment d'un `--apply`. Le processus courant n'a pas la
   variable, `env_value` lit `.env` et rend `1`. Un apply sans changer
   `.env` réécrit scix et papers allumés. Cela concerne le prochain
   `GET /mcp`, pas le `GET /config` déjà en cours.
3. Le timeout de 10 minutes dépasse `experimental.mcp_timeout` à 80 secondes :
   l'unité est la milliseconde, prouvée par le message `5000ms`. La clé
   du serveur gagne. Le schéma marque `experimental.mcp_timeout` comme
   déprécié. Un serveur muet bloque `GET /mcp`, pas `GET /config`.
4. Schannel échoue en environ 0,1 seconde, `--ssl-no-revoke` récupère le
   fichier : oui pour `curl.exe`, sur les URL vues dans les logs et dans
   `netstat`. Kilo, lui, a une session TLS établie et des HTTP 200
   marketplace. Le curl qui échoue n'est pas la pile qui tient le panneau.
5. Indexation, LSP, formateur, autocomplétion, navigateur, Zotero : aucun
   de ces processus n'accompagne le froid de 6,5 secondes. L'indexation
   écrit une ligne malgré `enabled: false`, puis finit en 14 ms. Zotero
   `enabled: false` n'est pas lancé. L'autocomplétion ne lance pas
   `kilo serve` dans ce paquet.
6. Chiffres refaits. Version environ 1,2 seconde, pas 3. Base ouverte en
   1 ms. Les trois MCP de cette session se connectent en 7 à 10 secondes
   ensemble. Le décalage 7.2.40 / 7.8.27 est réel. Aucun avertissement
   dans les logs de `serve`. Le coût du plugin n'a pas été isolé
   (`--pure` non chronométré).

IPv6 ne pend pas : l'échec est immédiat, et Kilo part en IPv4. Les prompts
d'agents sont dans les 86 Ko des deux dossiers comparés. Le surcoût de
`tests` vient du git. Les fichiers `.bak` de config n'ont pas été comptés
un par un. Le journal ne montre la lecture que de `kilo.jsonc`.

## Git de l'affaire, et le GET /config

`R&T\tests` est un dépôt créé par le plugin `config/kilo-plugin/lab-versions.ts`,
copié dans `~\.config\kilo\plugin\` par `--apply`. La première ligne du
`.gitignore` de l'affaire est
`# agent-lab : versionnage des Markdown de l'affaire`.
Le dépôt ne contient que `NOTES.md` et les Markdown de `output/`.

Le plugin ne tourne pas à l'ouverture du panneau. Il tourne avant une
écriture d'agent. Il crée le dépôt s'il manque, il commit l'état courant
avant un `edit`, un `write`, un patch ou un `doc_write_docx` /
`doc_write_pdf`, et il refuse qu'un agent réécrive en entier un Markdown
qui existe déjà. Une erreur git n'empêche pas l'écriture. Ses commandes
sont de la forme `git -C <affaire> -c user.name=agent-lab`. Ce n'est pas
la forme vue pendant `GET /config`.

L'extension `editors/vscode-cite` s'en sert pour l'aperçu documentaire.
La description du paquet le dit : surlignage de ce que l'agent a changé
depuis la dernière validation, dans les brouillons `output/`. Les
commandes sont « valider les changements », « refuser les changements
(revenir à la version validée) » et « restaurer une version ».
`versions.js` compare le fichier ouvert à la copie validée sous
`.git/agentlab-valide/`. `git-store.js` lit et écrit les objets git en
JavaScript. Le commentaire en tête du fichier explique pourquoi : sur un
poste d'entreprise, `git.exe` met environ une seconde à démarrer à cause
de l'antivirus, donc l'aperçu ne le lance pas.

`snapshot: false` est déjà dans `config/kilo.base.jsonc`. Le commentaire
dit que le plugin fait de chaque affaire un dépôt, et que sans ce
drapeau Kilo y ajouterait ses propres snapshots, lents à
l'initialisation. Le drapeau coupe ces snapshots. Il ne dit pas à Kilo
d'ignorer un `.git` qu'il trouve. Le schéma n'a pas d'autre interrupteur.

Le premier `GET /config` ne peut pas être retiré. C'est la requête qui
apporte le modèle, les agents, les permissions et les MCP. Sans elle, le
panneau reste sur « Chargement ». On peut éviter de la repayer en laissant
VS Code ouvert : le second appel, dans le même `kilo.exe`, dure 0,85 s.
Effacer le `.git`, ou retirer `git.exe` du PATH vu par Kilo, saute les
lancements et ramène l'ouverture vers les 2 secondes du dossier sans git.
Le code le dit : pas de `.git`, ou pas de binaire `git`, et les
`rev-parse` ne partent pas. Le surlignage de l'extension cite peut encore
lire un dépôt déjà écrit, parce qu'il n'appelle pas `git.exe`. Les
commits d'avant écriture, eux, sont faits par le plugin dans `kilo.exe`.
Sans `git` sur son PATH, ils ne se font plus. L'agent écrit quand même.

## Angles laissés ouverts

Le `TypeError: terminated` de l'hôte VS Code, alors qu'un `curl` reçoit
200 et que le serveur continue. Pas de profil CPU : VS Code a annulé le
profiling dès que l'hôte est redevenu joignable. Le premier token et
« considering next steps » n'ont pas été joués. `--pure` contre le plugin
7.2.40 n'a pas été chronométré. Le défaut de timeout quand la clé MCP est
absente (doc CLI 5 secondes, doc extension 10 ou 15, constante 30 dans le
source) n'a pas été mesuré : la config réelle porte 600000. Le
`ConfigInvalidError` du journal TUI de 13:58 UTC, en ouvrant
`~\.config\kilo` comme dossier, n'a pas été rejoué. Un scan antivirus au
premier lancement de `git.exe` après un reboot n'a pas été isolé. Les
durées de 0,9 à 1,3 seconde sont celles de l'après-midi, `git.exe` déjà
passé une fois.

## Réponses en langage naturel

Le panneau met du temps à sortir de « Chargement » pour une raison
précise, revérifiée, et pas pour celles qu'on avait d'abord en tête.

Kilo, au premier affichage, doit lire la configuration de l'affaire.
Cette lecture, sur `R&T\tests`, prend 5 à 6 secondes. Le fichier de
config n'est pas gros. Un dossier qui n'est pas un dépôt git, avec
exactement le même fichier, répond en moins de 2 secondes. La différence,
ce sont plusieurs programmes `git.exe` lancés l'un après l'autre.
Chacun met environ une seconde à démarrer sur cette machine. Kilo s'en
sert seulement pour reconnaître le dépôt : où il commence, où est son
`.git`, s'il a un remote `origin`. Il le refait à chaque fois que VS Code
a été fermé, même si le petit fichier `.git\kilo` contient déjà la
réponse. Le deuxième affichage, sans quitter VS Code, retombe sous la
seconde.

Ce dépôt git n'est pas un détail. C'est la mémoire des textes de
l'affaire. Le plugin du harnais l'a créé. Il n'y met que `NOTES.md` et
les brouillons Markdown de `output/`. Avant que l'agent modifie un de
ces fichiers, ou produise un Word ou un PDF, une version est enregistrée.
Si l'agent tente de réécrire un fichier entier au lieu de le modifier,
le plugin refuse. Dans VS Code, l'aperçu surligne ce qui a changé depuis
votre dernière validation. Vous pouvez valider, revenir à la version
validée, ou choisir une version datée dans l'historique. L'aperçu ne
lance pas `git.exe` : il lit le dépôt en JavaScript, justement parce que
`git.exe` est lent. Les 5 à 6 secondes de l'ouverture ne calculent donc
pas ce surlignage. Elles existent parce que le dépôt est là, et que Kilo
tient à le reconnaître avec `git.exe`.

On ne peut pas supprimer cette première lecture de config. Sans elle, le
panneau ne sait pas quel modèle utiliser, ni quels outils sont là, et il
reste sur « Chargement ». On ne peut pas non plus, avec un réglage du
harnais, demander à Kilo de sauter les `git.exe`. Le drapeau qui coupe
ses propres snapshots est déjà en place. Il ne coupe pas cette
reconnaissance.

Couper les outils web scix et papers, baisser leur délai de 10 minutes,
éteindre l'indexation ou l'autocomplétion : tout cela était déjà le
sujet de la première enquête. Les mesures de l'après-midi disent que ce
n'est pas là que partent les 5 à 6 secondes. Les trois outils web se
connectent, en 7 à 10 secondes ensemble, sur une autre requête, celle
qui liste les outils. Le panneau n'attend pas cette liste pour recevoir
sa config. Un outil qui ne répondrait pas peut rester coincé jusqu'à
10 minutes sur cette liste. Ce n'est pas ce qui s'est passé dans les
essais : les trois ont répondu connectés. Le timeout à 600000 est bien
des millisecondes, donc 10 minutes. Le chiffre 80000 à côté ne le
raccourcit pas.

Le réseau d'entreprise fait échouer `curl` en un dixième de seconde à
cause du contrôle de révocation des certificats. Kilo, de son côté,
joint `models.dev` et le marketplace, et il obtient des réponses. Ce
n'est pas le blocage du panneau. Il ne faut pas désactiver la révocation
pour cela.

En pratique, le seul geste qui change ces 5 à 6 secondes sans rien
retirer est de laisser VS Code ouvert. Fermer la fenêtre tue Kilo. Le
prochain panneau repaye les lancements de `git.exe`. Une exclusion
d'antivirus sur `C:\Program Files\Git\cmd\git.exe` rendrait peut-être
chaque lancement presque immédiat, et le premier ouvert proche de
2 secondes, tout en gardant le versionnage. Ce gain n'a pas été mesuré.
Sur un poste CNES, c'est une demande à la DSI.

Retirer le `.git` de l'affaire ferait gagner les mêmes secondes, et
enlèverait le surlignage, la validation, le refus, la restauration, et
les enregistrements automatiques d'avant écriture. Les fichiers
resteraient sur le disque. Seule leur mémoire des versions disparaîtrait.

Le correctif qui garde les deux se trouve dans Kilo : ne plus relancer
trois `git.exe` à chaque démarrage quand `.git\kilo` est déjà écrit.
Rien dans le harnais ne le fait à sa place.

La session de 15 h 16 rappelle qu'il peut y avoir pire que ces
6 secondes. L'hôte VS Code s'est figé plusieurs fois, et la demande de
config a été coupée au bout d'environ une minute, avec l'erreur
`Failed to fetch config`. Un appel équivalent, fait à part, réussit en
quelques secondes. Cette coupure-là n'a pas été reproduite, et aucun
réglage du harnais ne la corrige.

## Suite (18/11/2026)

L'historique d'affaire vit dans `.agentlab`, plus dans un `.git`. Le
plugin et l'extension cite n'appellent plus `git.exe` pour ces fonctions.
`git --git-dir=.agentlab log` reste possible à la main. Voir
`docs/2026-11-18-versions-sans-git-exe.md`.
