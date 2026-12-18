# Dépannage

Pour qui : un symptôme, un premier geste. Lancer `doctor.py` **avant** de
laisser un agent « réparer ».

```powershell
& $env:AGENT_LAB_HOME\.venv\Scripts\python.exe $env:AGENT_LAB_HOME\doctor.py
```

Chaque `ECHEC` critique affiche la commande de correctif. Les `NOTE` ne
bloquent pas.

| Symptôme | Cause probable | Premier geste |
|---|---|---|
| Mes préférences ne sont pas appliquées | Fichier vide, mauvais profil, ou chemin absent de la config globale | `python scripts\personal_memory_control.py preferences <profil> status` ; le chemin `preferences.md` doit être dans `%USERPROFILE%\.config\kilo\kilo.jsonc` ; `kilo --print-logs --log-level DEBUG` ; vérifier `AGENT_LAB_MEMORY_PROFILE` |
| Écriture refusée : Brouillon long… | Livrable de plus de trois `## ` sans reprise par note | Créer `output/reprise/<nom>.md` (format doc-write) ou lancer `/reprendre` pour reprendre le fil |
| Écriture refusée : une seule section ## par tour | Second `## ` du régime long dans le même tour | Même session : un nouveau message (« continuer ») ; session neuve : `/reprendre` |
| Albert pointe encore sur `A-RENSEIGNER` ou `albert.api.etalab.gouv.fr` alors que `.env` a `LAB_ALBERT_URL` | `--apply` avant le `.env`, ou URL figée par le merge | Remplir `.env` puis `.\install.ps1 -ApplyConfig`. Une URL perso dans `kilo.jsonc` n'est pas écrasée : le rapport `--apply` le dit |
| L'agent perd le fil, aucune compaction | Modèle sans fenêtre déclarée, `compaction.auto` désactivé, résumé envoyé à un modèle injoignable | `python config\detect_kilo.py` ; `LAB_MODEL_CONTEXT` pour les modèles listés ; `LAB_COMPACTION_MODEL=session` si un ancien modèle de résumé traîne ; `install.ps1 -ApplyConfig` ; fermer puis rouvrir VS Code |
| L'agent écrit `parse_pdf.py` / `pip install pdfplumber` | MCP absent, skills non chargées, ou workspace = `agent-lab` | `doctor.py` ; vérifier 30 tools ; ouvrir le dossier **affaire** |
| `code dossier` ouvre un VS Code sans Kilo / mauvaise version | Deux installs : `C:\Program Files\…` avant `%LOCALAPPDATA%\Programs\…` dans le PATH | Ouvrir avec `& "$env:LOCALAPPDATA\Programs\Microsoft VS Code\Code.exe" <affaire>`. Voir [ACCEPTANCE.md](ACCEPTANCE.md) |
| VS Code met longtemps avant que Kilo réponde | Git sur une affaire sans dépôt, contrôles Marketplace, Dev Containers au démarrage | Profil Default, `%APPDATA%\Code\User\settings.json`. Voir [démarrage VS Code](2026-11-19-demarrage-vscode.md) |
| `Copy-Item` : `DirectoryExist` sur `affaire-acceptation` | Relance du bloc de préparation sans `-Force` | `Copy-Item … -Recurse -Force`, ou supprimer `%TEMP%\affaire-acceptation` puis relancer |
| `Permission denied` sur `sources/*.pdf` | Verrou lecture des binaires, **voulu** | Passer le chemin à `doc_extract`. Ne pas élargir `permission.read` |
| `carte_fts` ne trouve rien alors que des extraits existent | Index FTS bâti avant le correctif (extraits jugés périmés) | Supprimer `<projet>\.agent-lab\fts.sqlite` ou `%LOCALAPPDATA%\agent-lab\fts\*.sqlite`, puis relancer `carte_fts`. |
| `doc_extract` répond `unsupported` sur un `.eml` | Format non pris en charge | Voir « Mails isolés » dans [usage.md](usage.md) : imprimer en PDF ou passer par `/mail`. |
| `doc_extract` échoue sur un `.msg` (`corps illisible`, `message chiffre`, `sources/mail/`) | RTF compressé, SMIME, ou mauvais emplacement | Voir « Mails isolés » dans [usage.md](usage.md). Déposer ailleurs que `sources/mail/`. |
| Inventaire vide | Fichiers hors `sources/` | Ranger dans `sources/` ce qu'il faut inventorier, laisser le reste, écrire `rangé` |
| L'agent « sauvegarde » une image du chat, le fichier n'existe pas | Pas de chemin disque : les octets sont dans `kilo.db`. `Copy-Item` invente un succès | `doc_stage_image(dest="schema.png")` ou `/stage-image nom.png` → `sources/images/`. Relancer Kilo si le MCP n'a pas encore les 30 tools |
| Clic sur citation : mauvaise page ou rien | Lecteur absent, ou PDF déplacé | SumatraPDF installé (priorité), ou Acrobat Reader, ou repli lecteur défaut (page 1). `LAB_SUMATRA` / `LAB_ACROBAT` seulement vers `SumatraPDF.exe` ou un exécutable Adobe listé. Tool `doc_open_source` |
| Boîte « citation non reconnue » (Win+Alt+O) | Texte sélectionné hors format `[../extracts/….pdf.md#page:N]` ou `.docx.md` / `.xlsx.md` / `.pptx.md` | Copier une citation du brouillon ; voir `doc_check_citations` |
| Win+Alt+O : mauvaise page ou lecteur par défaut | Ni SumatraPDF ni Acrobat détecté | Installer SumatraPDF (priorité) ou Reader/Acrobat ; `LAB_SUMATRA` / `LAB_ACROBAT` ; repli `startfile` ouvre en page 1 |
| Second PDF visible seulement ~40 s après, dans un onglet | Acrobat Reader réutilise l'instance déjà ouverte | Installer SumatraPDF : `open_source.py` l'utilise en priorité (`-reuse-instance`, onglets rapides). Repli Acrobat : `/n` ou désactiver l'affichage des fichiers en ligne dans Reader |
| Clic dans un PDF livrable : mauvaise page | Lecteur ne suit pas le GoToR relatif `../sources/` | SumatraPDF 3.5+ ou Acrobat. Le lien est standard ; pas de changement côté `write_office` |
| Clic dans l’aperçu `output/*.md` sans effet | Extension cite absente, VS Code pas rouvert, ou lecture dans Cursor | `install.ps1`, fermer rouvrir **VS Code**. `doctor.py` : NOTE « Extension VS Code cite ». Réglage `agentlab.home` si `AGENT_LAB_HOME` invisible à chaud |
| Coller dans le CLI Kilo : rien, le TUI suggère Ctrl+Shift+V | Windows Terminal intercepte le collage ; le TUI n'écoute que Ctrl+V | Relancer via **ouvrir le chat** (Console Host). `Alt+V` aussi. `detect_kilo.py --apply` pose `tui.jsonc` |
| `kilo.exe` introuvable depuis « Ouvrir le chat » | Extension Kilo pas installée ou hors PATH | `KILO_EXE` vers `…\kilocode.kilo-code-*\bin\kilo.exe`. Puis `install.ps1 -ApplyConfig` |
| `kilo.exe` introuvable (Win+Alt+C) | Extension Kilo absente | `KILO_EXE` vers `kilocode.kilo-code-*\bin\kilo.exe` ; même correctif que « Ouvrir le chat » |
| `grep` ou `glob` : erreur de transport vers GitHub (BurntSushi), ou ripgrep introuvable | L'extension Kilo n'embarque pas `rg`. Au premier grep elle lit `%USERPROFILE%\.cache\kilo\bin\rg.exe` ; s'il manque, elle télécharge GitHub. Sous Windows le PATH est ignoré | Section « Ripgrep absent », après ce tableau. Copie du `rg.exe` de VS Code, sans admin. Pas une étape de `install.ps1` |
| Raccourci clavier (Win+Alt+A/O/C) sans effet | Conflit avec un autre logiciel, script AHK non lancé, ou AutoHotkey v2 absent | Vérifier l'icône AHK dans la zone de notification ; tester les combinaisons ou les changer en tête de `tools/agent-lab.ahk` ; `.\install.ps1 -InstallAhk` |
| « Aucune affaire trouvée » (ajout ou chat) | Aucune fenêtre Explorateur sur une affaire et journal vide | Ouvrir l'Explorateur sur le dossier d'affaire, ou passer une fois par **Envoyer vers → agent-lab (ajouter)** |
| Infobulle « Aucun fichier sélectionné » (Win+Alt+A) | Aucun fichier sélectionné dans l'Explorateur actif | Sélectionner un ou plusieurs fichiers, pas seulement un dossier |
| Win+Alt+O ne copie rien dans le terminal VS Code | `Ctrl+Insert` non pris en charge dans ce terminal | Changer `CopyKeys` en tête de `tools/agent-lab.ahk` (ex. autre combinaison de copie) |
| Affaire « courante » inattendue | Journal ou dernier choix Envoyer vers | Journal : `%LOCALAPPDATA%\agent-lab\logs\agentlab.log` ; dernier choix sélecteur : `%LOCALAPPDATA%\agent-lab\last-case.json` |
| Menu Kilo : ingest / deliver / qa visibles en plus d'Eliza, Chef, vision | `LAB_SINGLE_AGENT=0` ou vieux `kilo.jsonc` | `.env` : `LAB_SINGLE_AGENT=1`, puis `install.ps1 -ApplyConfig`, fermer rouvrir Kilo. Repli voulu : laisser `=0` |
| Capture d'une figure PDF sans parent | `kind` oublié, ou `kind=original` deviné au collage | Le collage depuis le chat refuse `kind=original`. Relancer sans `kind`, demander, puis au tour suivant `dest`+`kind`. Extrait : `kind=excerpt` `from_file=sources/<pdf>` |
| Image cassée dans `output/*.md` | Lien `sources/…` relatif au fichier, pas à l'affaire | Coller `../sources/images/…` (ligne `markdown_from_output` du tool) |
| Image absente du Word / PDF | Ancien `write_office` ignorait `![](…)` | Régénérer avec `doc_write_docx` / `doc_write_pdf` |
| L'agent rasterise tout un PDF « pour la vision » | `pages` omis ou `all` | `doc_render_pages(file=..., pages="4")` ou `figure="2"`. `/render-pages`. Jamais un dump. La description est un second pas : skill `vision` |
| L'agent dit « I need vision capabilities. Let me load the vision skill » puis se fige, ou le fils décrit des étiquettes absentes de la figure | `task` vers `vision` : le brief est du texte libre, le père y met la question et des noms supposés | `doc_describe_image(file=chemin du PNG)` seulement. `eliza` et `chef` ont `task.vision=deny`. `/vision` dans **ce** chat, image `@`, si le PNG n'est pas sur disque |
| `doc_describe_image` : WinError 10061, connexion refusée | L'appel est parti vers `LAB_GATEWAY_URL` (Sidonie, port 8081) alors que le modèle est `albert/gemma-4-31b-it` | Le script envoie un ID `albert/…` vers le provider `albert` de `kilo.jsonc` (baseURL + clé). Sidonie fermé n'empêche pas Albert |
| `doc_describe_image` : 403 Invalid API key | `kilo.jsonc` contient `{env:ALBERT_API_KEY}` et le script envoyait ce texte comme clé | Le script résout `{env:NOM}` dans l'environnement ou `.env`. `ALBERT_API_KEY` doit y être visible |
| Kilo n'utilise pas Albert / modèle introuvable | `albert` absent de `enabled_providers` ou dans `disabled_providers`, `baseURL` en `A-RENSEIGNER`, ou `ALBERT_API_KEY` invisible de VS Code | `python config\detect_kilo.py` (section `providers :`), `setx`, `-ApplyConfig`, puis rouvrir VS Code |
| L'agent vision répond « ERROR: Cannot read … image » | L'entrée `gemma-4-31b-it` de `kilo.jsonc` n'a pas `"image"` dans `modalities.input` | Ajouter `"modalities": {"input": ["text","image"], "output": ["text"]}` à cette entrée, puis relancer VS Code |
| Wiki `WIKI FAILED` / 401 | Token absent, périmé, ou compte sans droit ATHENA-XIFU | `wiki.py diagnose`. Compte **personnel**. Fallback : export PDF dans `sources/` |
| L'agent cite le wiki comme une mesure | Skill wiki non chargée, ou `wiki_stage` sauté | Chiffre wiki = « à confirmer ». Ancrer, NOTES.md « mémoire » |
| L'agent relance `doc_extract` alors que `extracts/` est plein | La consigne commençait par « extraire », ou `layout` / `vlm` changés | Lire le `.md`. L'inventaire marque `DEJA EXTRAIT`. Sans `force=true`, les octets inchangés ne sont pas réécrits |
| L'inventaire dit `PERIME` | Le fichier dans `sources/` a changé, l'extrait garde l'ancien sha256 | Ne pas citer cet extrait. `doc_extract(file=…, force=true)` sur ce seul fichier |
| `PERIME` sur `extracts/projet/` | Le canonique hors affaire a changé depuis l'ancrage | Ne pas citer cette copie. `carte_stage` à nouveau, après un oui, si tu veux le texte nouveau |
| `carte_stage` répond `lourds` | Le fichier n'a pas rendu de texte | Remonter l'erreur. Un ancrage d'un seul fichier n'est plus coupé à 180 s. `pages=all` après « ancre tout » attend la fin |
| `PROJET ABSENT` | Pas de `projet.json` au-dessus du dossier ouvert | Le poser à la racine du projet, avec les quatre rôles. Pas dans l'affaire. [usage.md](usage.md) |
| L'agent ancre un dossier entier, ou réécrit une spec | La carte a sauté le choix, ou un rôle est mal déclaré | Un fichier, des pages au-delà de 8. La référence ne s'écrit pas. Une phrase vers un sujet : second oui, ta phrase |
| Un chiffre de `NOTES.md` d'une autre affaire entre dans le PV | Couche `conclusion` traitée comme une mesure | « À confirmer », comme le wiki. Le contrôle le marque `CONCLUSION` sans faire échouer le code |
| L'inventaire ou l'extraction reste bloqué sur un fichier | PDF, classeur, DOCX ou PPTX qui ne revient pas | Le lot continue. Le fichier est `LOURD`. `allow_heavy=true` seulement après un oui, sur ce fichier |
| Image cassée dans l'aperçu de `output/*.md` | Lien `](sources/` ou `](extracts/` sans `../` | `../sources/…` ou `../extracts/…`. `case_lint` avertit `LIEN` |
| `eliza` / `chef` refuse de lire un PNG | Verrou voulu : seuls `vision` et `doc_describe_image` voient les pixels | Passer le chemin à `doc_describe_image`. Ne pas élargir `permission.read` |
| Agent **Eliza** (`eliza`) ou **Chef** (`chef`) : `edit` `*` `deny` en écrivant un `.md` dans `output/`, le mode Code y arrive | Affaire hors git : worktree Kilo = `/`, chemin testé `Users/.../output/fichier.md`. `output/*.md` ne matche pas | `detect_kilo.py --apply`, fermer puis rouvrir VS Code. Les allows sont `**/output/*.md`, `**/NOTES.md`, `**/AGENTS.md` |
| L'agent rasterise à nouveau une page déjà en PNG | `dpi` ou `force` remplis, ou second appel | Servir `extracts/<pdf>.pN.png`. `force` seulement si l'utilisateur demande de remplacer |
| L'agent retélécharge une page wiki déjà ancrée | `wiki_get` / `wiki_stage` rappelés | Lire le fichier cité par `extracts/wiki/_index.json`. Ne pas rappeler l'outil |
| Retirer un mail ou une page déjà ancrée | Effacer le `.md` à la main laisse la ligne du journal | `mail_unstage(id=…)` ou `wiki_unstage(page_id=…)`, seulement après un oui. Le tool liste les citations restantes sans les réécrire |
| Recherche Confluence sans lien cliquable | La liste n'est pas dans le message de chat | Les URL sont dans le message de chat, `[titre](url)`. Relancer `/wiki` |
| `/biblio` ou webfetch refusé | `LAB_WEB=0`, ou permission refusée dans Kilo | `.env` : `LAB_WEB=1`, `install.ps1 -ApplyConfig`, fermer rouvrir Kilo. Chaque outil web demande une approbation (`ask`) |
| Outils `zotero_zotero_*` absents, Vivian veut Zotero | Serveur MCP `zotero` éteint par défaut (`enabled: false`) | L'allumer dans Kilo, puis ouvrir une nouvelle session. `--apply` le remet à false |
| `npm ci` : `SELF_SIGNED_CERT_IN_CHAIN` vers artifactory.cnes.fr | `cafile` du `.npmrc` ne contient que les AC internes CNES. Artifactory est signé GEANT / HARICA | Ajouter la chaîne PEM au fichier `cafile` (copie de sauvegarde à côté), puis `npm.cmd ci --prefix node_modules-web`. Détail : [install.md](install.md) |
| `npm ci` : `E401` Incorrect or missing password | `_authToken` du `.npmrc` refusé. Le registre `npm-remote` n'est pas anonyme | Identity token neuf dans Artifactory, remplacer la ligne du `.npmrc`, relancer `npm ci`. Le jeton ne se colle pas dans le dépôt |
| MCP `scix` rouge, papers vert | `index.js` de `scix-mcp` absent. `.venv-web` est un autre installateur (pip) | `doctor.py` : ligne « MCP scix index.js ». Reprendre `npm ci` ci-dessus, puis `-ApplyConfig` |
| SciX `fetch failed`, `papers` en listes vides, `websearch` OK | Node et `requests` ignorent le magasin Windows. L'inspection TLS d'entreprise présente une racine que Mozilla et certifi ne connaissent pas. `papers` avale l'erreur et renvoie `[]` | Les lanceurs `launch_scix.py` et `launch_papers.py` recopient les racines Windows. `detect_kilo.py --apply`, fermer puis rouvrir Kilo |
| Zotero `add_item` DOI/URL : `CERTIFICATE_VERIFY_FAILED`, `self-signed certificate in certificate chain` vers CrossRef | Même cause : le MCP Zotero partait nu, certifi seul, sans le magasin Windows | Le lanceur `launch_zotero.py` recopie les racines Windows. `detect_kilo.py --apply`, fermer puis rouvrir Kilo |
| `zotero_attach_file` : `link_mode='linked' needs file_path, not url` | Le paquet refuse une URL en pièce jointe « Lien Web » | `scripts/zotero_linked_url.py` pose le correctif au lancement. Fermer puis rouvrir Kilo. Appel : `attach_file` + `url=` http(s) + `link_mode=linked`, clé parente |
| `attach_file` sur une URL d'éditeur : 403 | Le client HTTP du MCP est bloqué (arXiv, Cambridge, MDPI) | `zotero_find_file` avec la clé de la fiche. Zotero télécharge à partir du DOI |
| `find_file` : module non chargé | Zotero 10 refuse un plugin sans `applications.zotero.update_url` et efface le dossier | Le manifeste du plugin porte cette URL. Fermer Zotero, rouvrir Kilo (le lanceur recopie le plugin), rouvrir Zotero |
| `papers_search_arxiv` toujours vide, ou plein de notices hors sujet, le site arXiv s'ouvre | Deux causes. Le filtre Netskope répond 403, page « Noncompliant action », à l'agent `paper-search-mcp/1.0`. Et `all:` ne porte que sur le premier mot : le reste de la requête part en vrac. Le paquet rendait `[]` ou un corpus énorme | `scripts/papers_query.py` force `https://export.arxiv.org/api/query`, un agent de navigateur suffixé `agent-lab-biblio`, et un `all:` par mot. Un statut autre que 200 remonte « catalogue HTTP ». Fermer puis rouvrir Kilo |
| `[Wn]` sans section References externes | Livrable rédigé sans skill `doc-write` / `biblio` | Ajouter `## References externes` et une ligne `W1. … — https://… — consulté le AAAA-MM-JJ`. `/qa` signale `WEB_REF` |
| L'agent cite le web comme une mesure | Confusion preuve / externe | Chiffre `[Wn]` ou `[MODÈLE]` = « à confirmer ». Preuve = `extracts/…#page:N` |
| Lien mail « lire » qui ne s'ouvre pas | Le href a été réécrit en `C:/`, `/C:/` ou `file:///` : le webview retire ces formes | Le href doit rester `extracts/mail/_preview/….txt`, chemin relatif, sans lecteur. Relancer la recherche |
| L'agent télécharge des PJ Confluence | Hors contrat v1 | URL + noms seulement. Cherry-pick manuel |
| L'agent rend la page 2 pour « figure 2 » | Confusion figure / page | `figure="2"` (légende localisée). `pages` = index de feuille PDF seulement |
| Colonnes de datasheet entrelacées | Page routée en `layout` | `doc_extract(file=..., layout="off")` sur ce fichier |
| Tableau sans filets illisible | Page restée en `native` | `doc_extract(file=..., layout="on")` |
| Page blanche / `method:none` | Scan, pas de texte natif | `vlm="auto"` **si** le gateway accepte les images. Sinon : OCR hors bande, pas Tesseract « jour 1 » |
| Chiffre plausible mais faux dans un PV | Valeur `method:vlm` non marquée | Relire l'ancre ; écarter ou « à confirmer » |
| Word sans charte | Pas de `templates/reference.docx` | Y déposer le gabarit maison, régénérer |
| Word / PDF plein de `$\rightarrow$` / `\Omega` | LaTeX recopié par le modèle, non compilé | Régénérer : l'inline simple s'aplatit en Unicode. Dans le `.md`, écrire `→` et `Ω` |
| Formule display illisible / TeX brut dans Word | `$$` absent, ou `\begin{align}` | Une équation par `$$…$$`. Pas d'alignement AMS. Relancer `doc_write_*` |
| Mermaid en texte brut dans Word / PDF | Playwright ou navigateur absent, ou diagramme invalide | `doctor.py` (NOTE Navigateur Mermaid). Correctif : `"$env:AGENT_LAB_HOME\.venv\Scripts\python.exe" -m playwright install chromium`. Derriere un proxy TLS d'entreprise : `$env:NODE_TLS_REJECT_UNAUTHORIZED=0`. Relancer `doc_write_*`. Le `.md` garde le fence. |
| Modèle qui n'enchaîne pas / n'appelle pas les tools | Mauvais Model ID, thinking allumé sur Flash | Vérifier `MODEL_FLASH` vs `MODEL_QWEN_THINK` dans `kilo.jsonc` |
| `chef` ne raisonne pas | Un seul ID Qwen côté gateway | Demander `MODEL_QWEN_THINK` distinct à l'admin |
| `pymupdf4llm` refuse de s'importer | Versions désappariées, ou stub `pymupdf4llm` 2.x avec `pymupdf` 1.x | `pip uninstall -y pymupdf-layout pymupdf4llm pymupdf` puis `pip install "pymupdf4llm>=0.0.17,<2"`. Pas de `--force-reinstall` sans borne : pip reprend le stub 2.0 |
| `install.ps1` étape 3 : `onnxruntime` / `Descripteur non valide` | pip a réécrit la DLL pendant qu'un Python du venv (MCP Kilo/Cursor) la tenait | Fermer Kilo et Cursor, `python -m pip install --force-reinstall onnxruntime`, relancer `.\install.ps1 -ApplyConfig` |
| Tous les PDF en `ECHEC` / `onnxruntime DLL load failed` | Venv Anaconda + pip `onnxruntime` : Python 3.8+ ne voit pas `Library/bin` quand Kilo lance le MCP sans conda. `import pymupdf4llm` tire onnxruntime tout de suite | `sitecustomize.py` du venv (posé par `install.ps1` / `doctor.py`) appelle `add_dll_directory` au démarrage. Relancer `/ingest`. Si ça persiste : fermer Kilo, `python doctor.py`. Le repli natif n'est qu'un filet (avertissement dans le `.meta.json`) |
| `install.ps1 -InstallWeb` : `npm.ps1` n'est pas signé / `PSSecurityException` | PowerShell charge le wrapper `npm.ps1` (ExecutionPolicy Restricted ou AllSigned) | `git pull` : l'installeur appelle `npm.cmd`. Ne pas baisser ExecutionPolicy |
| `install.ps1 -InstallWeb` : `pip check` FileNotFoundError `Common AppData` | pywin32 vient d'être posé, platformdirs tombe sur le registre HKCU | Relancer `.\install.ps1 -InstallWeb` : l'installeur retente `pip check` trois fois |
| `install.ps1` meurt sur `py -3.13` | Ancien installeur | `git pull` : le stderr de `py.exe` n'est plus fatal |
| `install.ps1` meurt à l'étape 3 sur `Traceback` / `NativeCommandError` | PowerShell 5.1 traite le stderr Python (`2>&1`) comme erreur fatale | `git pull` : le contrôle pymupdf n'utilise plus `2>&1` |
| `case_lint` rouge **dans ce dépôt** | Le lint est fait pour une affaire | Normal. Ne pas « corriger » agent-lab |
| Dialecte hérité, test d'acceptation n°2 échoue | `fileRegex` ne contrôle pas la lecture | Accepté. Compenser par les tests 1 et 5 de [ACCEPTANCE.md](ACCEPTANCE.md) |
| Gateway timeout / 401 sur le VLM | Multimodal filtré, ou `LAB_LLM_API_KEY` vide dans `.env` | Laisser `vlm=off`. Le reste de la chaîne n'en dépend pas |
| `/ingest` coincé sur Starting / Delegating work | Commande en `subtask` + agent `mode: subagent` : l'invite de permission du fils n'apparaît pas | `git pull` puis `detect_kilo.py --apply`, fermer VS Code |
| Config Kilo « perdue » | `--apply` sans sauvegarde visible | Chercher `kilo.jsonc.bak-AAAAMMJJ-HHMMSS` à côté du fichier |
| `--apply` refuse d'écrire : `command/<nom>` / `template` is a required property | Raccourci perso sans template | `git pull` : `--apply` ajoute un stub `$ARGUMENTS` et conserve `model`. `/vision` du harnais, lui, est écrasé (`agent: vision`) : Gemma Albert survit via `MODEL_VISION=albert/gemma-4-31b-it` et le provider `albert` déjà présent |
| `--apply` refuse d'écrire : `additionalProperties` (`indexing`, `subagent_*`, flags `experimental`) | Schéma figé plus vieux que Kilo | `git pull` : `--apply` conserve ces clés. Ne pas les retirer à la main |

## Ripgrep absent

L'installeur ne pose pas ripgrep. VS Code embarque déjà un `rg.exe` pour
Ctrl+Shift+F. Kilo ne le voit pas : à l'install le cache est vide, et le
premier `grep` / `glob` tente un téléchargement GitHub. Sur un poste qui ne
joint pas GitHub, copier ce binaire dans le cache Kilo. Aucun droit admin,
aucun PATH, aucun `winget`.

```powershell
$destDir = Join-Path $env:USERPROFILE ".cache\kilo\bin"
New-Item -ItemType Directory -Force -Path $destDir | Out-Null
$src = Get-ChildItem @(
  "$env:LOCALAPPDATA\Programs\Microsoft VS Code",
  "${env:ProgramFiles}\Microsoft VS Code"
) -Recurse -Filter rg.exe -ErrorAction SilentlyContinue |
  Where-Object { $_.FullName -match '\\@vscode\\ripgrep' } |
  Select-Object -First 1
if (-not $src) { throw "rg.exe VS Code introuvable" }
Copy-Item $src.FullName (Join-Path $destDir "rg.exe") -Force
& (Join-Path $destDir "rg.exe") --version
```

Une ligne `ripgrep 14.…` ou `15.…` suffit : Kilo exécute le fichier, il ne
contrôle pas le numéro. Puis palette **Developer: Restart Extension Host**,
ou fermer et rouvrir VS Code.

Si le script dit `rg.exe VS Code introuvable`, copier `rg.exe` depuis le
cache d'un poste où le téléchargement a déjà réussi :
`%USERPROFILE%\.cache\kilo\bin\rg.exe`.

## Zotero ne répond pas

Symptômes : `/biblio` ou un outil `zotero_zotero_*` échoue, ou `python doctor.py`
signale l'API locale ou le handshake.

| Message doctor | Cause probable | Action |
|---|---|---|
| Python `.venv-zotero` absent | `-InstallWeb` pas fait ou VS Code encore ouvert | Fermer VS Code, `.\install.ps1 -InstallWeb`, rouvrir |
| API 403 | API locale désactivée | Zotero > Réglages > Avances > autoriser les autres applications |
| HTTP 404 | Zotero 6 (pas d'API `/api/`) | Passer à Zotero 7 |
| Zotero n'est pas lancé | Application fermée | Ouvrir Zotero |
| Ecart `.env` / `kilo.jsonc` | `LAB_WEB` sans `--apply` récent | `.\install.ps1 -ApplyConfig`, fermer rouvrir VS Code |
| Permissions `allow` hors `kilo.jsonc` | Config maison ou globale | Retirer la clé à la main dans le fichier indiqué ; `--apply` n'écrit que `kilo.jsonc` dans le dossier Kilo lu |
| Config Kilo : autre dossier que Kilo lit | `XDG_CONFIG_HOME` ou v7 APPDATA | NOTE doctor : aligner le dossier ou signaler l'équipe harnais |
| `KILO_CONFIG*` défini | Surcharge après la globale | Vérifier qu'aucun `zotero_*` n'est en `allow` |
| Handshake incomplet | Zotero fermé ou verrou pip | Ouvrir Zotero ; refaire `-InstallWeb` si versions incohérentes |
| `vendor-zotero` / autre Python | Wheels pour une autre version mineure | Régénérer le vendor sur la bonne version de Python |

Après un accord **Toujours** sur un outil Zotero : `.\install.ps1 -ApplyConfig`,
puis **fermer et rouvrir VS Code** (sinon une `allow` en mémoire court-circuite
l'`ask`).

En cas de blocage : rester dans l'affaire, proposer de continuer le web seul
(skill `biblio`).

## Repli MCP down

Jamais un script dans l'affaire. Ingest lance `extract.py`, deliver lance
`write_office.py`, une fois, si le MCP est hors service. Le bloc entier,
donné à Vivian, n'est que le secours si ce repli échoue. Depuis la racine
de l'affaire :

```powershell
$py = "$env:AGENT_LAB_HOME\.venv\Scripts\python.exe"
& $py "$env:AGENT_LAB_HOME\scripts\extract.py" --in sources --out extracts --root .
& $py "$env:AGENT_LAB_HOME\scripts\wiki.py" search --query "qualification"
& $py "$env:AGENT_LAB_HOME\scripts\case_lint.py"
& $py "$env:AGENT_LAB_HOME\scripts\write_office.py" docx --in extracts\pv.md --out output\pv.docx
```

Si ça échoue aussi : s'arrêter, coller le message. Ne pas compenser.

## Ce qu'il ne faut pas faire

- `pip install` dans l'affaire
- Élargir `permission.read` sur `sources/**/*.pdf` « pour déboguer »
- Pointer `skills.paths` vers une copie locale de skills dans l'affaire
- Restaurer un `.venv` copié d'un autre PC
