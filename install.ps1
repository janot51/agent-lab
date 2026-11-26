<#
.SYNOPSIS
  agent-lab :: installation de la toolbox documentaire (Windows).

.DESCRIPTION
  Idempotent : relancer ce script ne casse rien et ne duplique rien.
  Aucune elevation requise : la variable d'environnement est posee au niveau
  UTILISATEUR, et aucune dependance systeme n'est installee.

  Etapes : interpreteur -> venv -> dependances -> AGENT_LAB_HOME -> auto-test
  -> construction de la config Kilo -> diagnostic.

.PARAMETER SelfTest
  Lance la suite de tests complete apres l'installation. Recommande la premiere
  fois : c'est ce qui prouve que la chaine fonctionne sur CETTE machine.

.PARAMETER ApplyConfig
  Ecrit la configuration dans Kilo Code apres sauvegarde horodatee. Sans ce
  drapeau, la config est seulement construite et validee dans config/build/.

.PARAMETER Offline
  Installe depuis les wheels de vendor/ sans contacter PyPI.

.PARAMETER InstallAhk
  Installe un raccourci menu Demarrer vers tools\agent-lab.ahk (AutoHotkey v2).
  Accord de la DSI requis ; aucun demarrage automatique ni entree registre.

.PARAMETER UninstallAhk
  Retire le raccourci menu Demarrer des raccourcis clavier agent-lab.

.PARAMETER InstallWeb
  Installe scix-mcp dans node_modules-web (npm, version figee), pip install -r requirements-web.txt,
  et le serveur Zotero local dans .venv-zotero (requirements-zotero.lock.txt).

.EXAMPLE
  .\install.ps1 -InstallWeb
.EXAMPLE
  .\install.ps1 -SelfTest
.EXAMPLE
  .\install.ps1 -ApplyConfig
.EXAMPLE
  .\install.ps1 -InstallAhk
#>
[CmdletBinding()]
param(
    [switch]$SelfTest,
    [switch]$ApplyConfig,
    [switch]$Offline,
    [switch]$InstallSendTo,
    [switch]$UninstallSendTo,
    [switch]$InstallAhk,
    [switch]$UninstallAhk,
    [switch]$InstallWeb
)

$ErrorActionPreference = 'Stop'
# py.exe ecrit sur stderr quand une version demandee n'est pas installee.
# PowerShell 7 traite ce stderr comme une erreur fatale : sans ceci, l'installeur
# s'arrete des la premiere version absente (3.13 sur une machine en 3.12).
$PSNativeCommandUseErrorActionPreference = $false
$Home_ = $PSScriptRoot
$Venv = Join-Path $Home_ '.venv'
$VenvPy = Join-Path $Venv 'Scripts\python.exe'
$VenvPyw = Join-Path $Venv 'Scripts\pythonw.exe'

function Step($n, $text) { Write-Host "`n[$n] $text" -ForegroundColor Cyan }
function Ok($text)    { Write-Host "      OK    $text" -ForegroundColor Green }
function Warn($text)  { Write-Host "      NOTE  $text" -ForegroundColor Yellow }
function Die($text, $fix) {
    Write-Host "      ECHEC $text" -ForegroundColor Red
    if ($fix) { Write-Host "            correctif : $fix" -ForegroundColor Red }
    exit 1
}

Write-Host "agent-lab :: installation" -ForegroundColor White
Write-Host "racine : $Home_"

# --------------------------------------------------------------------------- #
Step 1 "Interpreteur Python (3.11 minimum)"
$python = $null
foreach ($candidate in @('3.13', '3.12', '3.11')) {
    try {
        $found = & py "-$candidate" -c "import sys;print(sys.executable)" 2>$null
        if ($LASTEXITCODE -eq 0 -and $found) { $python = ($found | Select-Object -Last 1).Trim(); break }
    } catch {
        continue
    }
}
if (-not $python) {
    try {
        $found = & python -c "import sys;print(sys.executable if sys.version_info>=(3,11) else '')" 2>$null
        if ($LASTEXITCODE -eq 0 -and $found) { $python = ($found | Select-Object -Last 1).Trim() }
    } catch { }
}
if (-not $python) {
    Die "aucun Python 3.11+ trouve" "installer Python depuis python.org ou le Microsoft Store, puis relancer"
}
$pyVersion = (& $python -c "import platform;print(platform.python_version(), platform.machine())").Trim()
Ok "$python  ($pyVersion)"

# --------------------------------------------------------------------------- #
Step 2 "Environnement virtuel"
if (Test-Path $VenvPy) {
    Ok "deja present : $Venv"
} else {
    & $python -m venv $Venv
    if (-not (Test-Path $VenvPy)) { Die "creation du venv impossible" "verifier les droits d'ecriture sur $Home_" }
    Ok "cree : $Venv"
}
# Python 3.8+ / Anaconda : onnxruntime ne trouve Library/bin que via
# add_dll_directory, pose au demarrage par sitecustomize (chaque python.exe
# du venv, y compris le MCP Kilo).
$SiteCustomizeSrc = Join-Path $Home_ 'scripts\venv_sitecustomize.py'
$SiteCustomizeDst = Join-Path $Venv 'Lib\site-packages\sitecustomize.py'
if (Test-Path $SiteCustomizeSrc) {
    Copy-Item $SiteCustomizeSrc $SiteCustomizeDst -Force
}

# --------------------------------------------------------------------------- #
Step 3 "Dependances Python"
$req = if ($SelfTest) { 'requirements-dev.txt' } else { 'requirements.txt' }
& $VenvPy -m pip install --upgrade pip --quiet --disable-pip-version-check
if ($Offline) {
    $vendor = Join-Path $Home_ 'vendor'
    if (-not (Test-Path $vendor)) {
        Die "mode hors-ligne demande mais vendor/ est absent" "sur une machine connectee : $VenvPy -m pip download -r $req -d vendor"
    }
    & $VenvPy -m pip install --no-index --find-links $vendor -r (Join-Path $Home_ $req) --quiet
} else {
    & $VenvPy -m pip install -r (Join-Path $Home_ $req) --quiet --disable-pip-version-check
}
if ($LASTEXITCODE -ne 0) {
    Die "pip a echoue" "derriere un proxy : definir HTTPS_PROXY, ou utiliser -Offline avec vendor/"
}
# pymupdf4llm refuse de s'importer si sa version differe de celle de pymupdf.
# PowerShell 5.1 + ErrorActionPreference Stop : un Traceback sur stderr
# capture par 2>&1 devient NativeCommandError fatal, avant LASTEXITCODE.
# pymupdf_layout tire onnxruntime : pip vient d'ecrire la DLL, un python du
# venv (MCP Kilo/Cursor) la tient encore -> ImportError « Descripteur non valide ».
$pair = ''
$pairExit = 1
$pymupdfCheck = "import sys; sys.stderr=sys.stdout; import pymupdf, pymupdf4llm; print(pymupdf.__version__, pymupdf4llm.VERSION)"
foreach ($attempt in 1, 2, 3) {
    try {
        $pair = & $VenvPy -c $pymupdfCheck
        $pairExit = $LASTEXITCODE
    } catch {
        $pair = $_.Exception.Message
        $pairExit = 1
    }
    if ($pairExit -eq 0) { break }
    if ($attempt -lt 3) { Start-Sleep -Seconds 2 }
}
if ($pairExit -ne 0) {
    # Sans borne, pip reprend pymupdf4llm 2.0 (stub vide) tant que pymupdf reste <2.
    $fix = "$VenvPy -m pip uninstall -y pymupdf-layout pymupdf4llm pymupdf; $VenvPy -m pip install `"pymupdf4llm>=0.0.17,<2`""
    if ("$pair" -match 'onnxruntime|DLL load|Descripteur non valide|invalid handle') {
        $fix = "fermer Kilo et Cursor (le MCP tient la DLL), puis $VenvPy -m pip install --force-reinstall onnxruntime"
    }
    Die "pymupdf et pymupdf4llm ne s'importent pas ensemble : $pair" $fix
}
Ok "installees (pymupdf/pymupdf4llm $pair)"

if ($InstallWeb) {
    Step '3w' 'Dependances web (scix MCP + papers)'
    # PowerShell resout `npm` vers npm.ps1, non signe : Restricted/AllSigned
    # leve PSSecurityException. npm.cmd (batch) contourne ExecutionPolicy.
    $npmCmd = Get-Command npm.cmd -ErrorAction SilentlyContinue
    if (-not $npmCmd) {
        Die 'npm introuvable' 'Installer Node.js LTS (npm.cmd), puis relancer -InstallWeb'
    }
    $webRoot = Join-Path $Home_ 'node_modules-web'
    if (-not (Test-Path (Join-Path $webRoot 'package-lock.json'))) {
        Die 'package-lock.json absent' "git pull ; le lock node_modules-web doit etre versionne"
    }
    & $npmCmd.Source ci --prefix $webRoot
    if ($LASTEXITCODE -ne 0) {
        Die 'npm ci scix-mcp a echoue' "`"$($npmCmd.Source)`" ci --prefix `"$webRoot`""
    }
    $VenvWeb = Join-Path $Home_ '.venv-web'
    $VenvWebPy = Join-Path $VenvWeb 'Scripts\python.exe'
    if (-not (Test-Path $VenvWebPy)) {
        & $VenvPy -m venv $VenvWeb
        if (-not (Test-Path $VenvWebPy)) { Die 'creation .venv-web impossible' "verifier les droits sur $Home_" }
    }
    $lock = Join-Path $Home_ 'requirements-web.lock.txt'
    $req = Join-Path $Home_ 'requirements-web.txt'
    if (Test-Path $lock) {
        & $VenvWebPy -m pip install -r $lock --quiet --disable-pip-version-check
    } else {
        & $VenvWebPy -m pip install -r $req --quiet --disable-pip-version-check
    }
    if ($LASTEXITCODE -ne 0) {
        Die 'pip requirements-web a echoue' "$VenvWebPy -m pip install -r requirements-web.lock.txt"
    }
    Ok "node_modules-web (npm ci) et .venv-web (papers MCP) installes"

    Step '3z' 'Serveur Zotero local (lecture seule)'
    $Zlock = Join-Path $Home_ 'requirements-zotero.lock.txt'
    if (-not (Test-Path $Zlock)) {
        Die 'verrou Zotero incomplet' 'git pull ; requirements-zotero.lock.txt doit etre versionne'
    }
    $zlockText = Get-Content $Zlock -Raw
    if ($zlockText -notmatch '(?m)^zotero-mcp-server==') {
        Die 'verrou Zotero incomplet' 'git pull ; requirements-zotero.lock.txt doit etre versionne'
    }
    $VenvZotero = Join-Path $Home_ '.venv-zotero'
    $VenvZoteroPy = Join-Path $VenvZotero 'Scripts\python.exe'
    if (-not (Test-Path $VenvZoteroPy)) {
        & $VenvPy -m venv $VenvZotero
        if (-not (Test-Path $VenvZoteroPy)) {
            Die 'creation .venv-zotero impossible' "verifier les droits sur $Home_"
        }
    }
    if ($Offline) {
        $vendorZ = Join-Path $Home_ 'vendor-zotero'
        if (-not (Test-Path $vendorZ)) {
            $wheelCmd = "$VenvZoteroPy -m pip wheel --no-deps -r requirements-zotero.lock.txt -w vendor-zotero"
            Die 'vendor-zotero absent' "sur une machine connectee : $wheelCmd"
        }
        $pyVer = & $VenvPy -c "import sys;print('%d.%d'%sys.version_info[:2])"
        $verFile = Join-Path $vendorZ 'PYTHON_VERSION'
        if (-not (Test-Path $verFile)) {
            Die 'vendor-zotero construit pour un autre Python' "reconstruire vendor-zotero avec Python $pyVer"
        }
        $builtFor = (Get-Content $verFile -Raw).Trim()
        if ($builtFor -ne $pyVer) {
            Die 'vendor-zotero construit pour un autre Python' "reconstruire vendor-zotero avec Python $pyVer"
        }
        & $VenvZoteroPy -m pip install --require-virtualenv --no-index --find-links $vendorZ --no-deps -r $Zlock --disable-pip-version-check
    } else {
        & $VenvZoteroPy -m pip install --require-virtualenv --no-deps -r $Zlock --disable-pip-version-check
    }
    if ($LASTEXITCODE -ne 0) {
        Die 'pip requirements-zotero a echoue' "$VenvZoteroPy -m pip install --no-deps -r requirements-zotero.lock.txt"
    }
    # pywin32 vient d'etre pose : pip charge platformdirs, ctypes.windll peut
    # manquer un instant, le repli registre HKCU « Common AppData » n'existe
    # souvent pas -> FileNotFoundError. Un second essai suffit.
    $checkExit = 1
    foreach ($attempt in 1, 2, 3) {
        & $VenvZoteroPy -m pip check
        $checkExit = $LASTEXITCODE
        if ($checkExit -eq 0) { break }
        if ($attempt -lt 3) { Start-Sleep -Seconds 2 }
    }
    if ($checkExit -ne 0) {
        Die 'pip check .venv-zotero a echoue' "$VenvZoteroPy -m pip check"
    }
    Ok ".venv-zotero (serveur Zotero) installe"
}

# Navigateur pour mermaid : Edge/Chrome systeme, sinon Chromium Playwright.
$scripts = Join-Path $Home_ 'scripts'
$channel = & $VenvPy -c "import sys; sys.path.insert(0, r'''$scripts'''); import write_office as wo; print(wo.probe_mermaid_browser() or '')"
if ($channel) {
    Ok "navigateur mermaid : $channel"
} elseif ($Offline) {
    Warn "aucun navigateur mermaid hors-ligne : les fences mermaid resteront du texte"
} else {
    Warn "aucun Edge/Chrome : installation de Chromium Playwright"
    $env:NODE_TLS_REJECT_UNAUTHORIZED = '0'
    & $VenvPy -m playwright install chromium
    if ($LASTEXITCODE -ne 0) {
        Warn "playwright install chromium a echoue : mermaid restera en texte dans Word/PDF"
    } else {
        $channel = & $VenvPy -c "import sys; sys.path.insert(0, r'''$scripts'''); import write_office as wo; print(wo.probe_mermaid_browser() or '')"
        if ($channel) { Ok "navigateur mermaid : $channel" }
        else { Warn "navigateur mermaid toujours absent : fences conserves a l'export" }
    }
}

# --------------------------------------------------------------------------- #
Step 4 "Variable AGENT_LAB_HOME"
$current = [Environment]::GetEnvironmentVariable('AGENT_LAB_HOME', 'User')
if ($current -eq $Home_) {
    Ok "deja definie"
} else {
    [Environment]::SetEnvironmentVariable('AGENT_LAB_HOME', $Home_, 'User')
    Ok "definie au niveau utilisateur (aucun droit admin requis)"
    Warn "les applications DEJA ouvertes ne la verront pas : rouvrir VS Code"
}
$env:AGENT_LAB_HOME = $Home_

# --------------------------------------------------------------------------- #
function Install-VscodeCiteExtension {
    $src = Join-Path $Home_ 'editors\vscode-cite'
    $pkgPath = Join-Path $src 'package.json'
    if (-not (Test-Path $pkgPath)) {
        Warn "extension cite absente dans le depot ($src)"
        return
    }
    $pkg = Get-Content $pkgPath -Raw -Encoding UTF8 | ConvertFrom-Json
    $ver = $pkg.version
    $destRoot = Join-Path $env:USERPROFILE '.vscode\extensions'
    if (-not (Test-Path $destRoot)) {
        New-Item -ItemType Directory -Path $destRoot -Force | Out-Null
    }
    Get-ChildItem $destRoot -Directory -Filter 'agent-lab.cite-*' -ErrorAction SilentlyContinue |
        Remove-Item -Recurse -Force
    $dest = Join-Path $destRoot "agent-lab.cite-$ver"
    Copy-Item -Path $src -Destination $dest -Recurse -Force
    $extJson = Join-Path $destRoot 'extensions.json'
    if (Test-Path $extJson) {
        $env:CITE_EXT_JSON = $extJson
        $env:CITE_DEST = $dest
        $env:CITE_VER = $ver
        $regScript = Join-Path $Home_ 'scripts\register_vscode_cite.py'
        & $VenvPy $regScript
        if ($LASTEXITCODE -ne 0) {
            Warn "extensions.json non mis a jour (register_vscode_cite.py code $LASTEXITCODE)"
        }
    }
    Ok "extension VS Code cite : $dest"
    Warn "fermer puis rouvrir VS Code (pas Cursor) pour charger les clics PDF dans l'aperçu output/"
}

Step '4b' 'Extension VS Code (citations PDF dans apercu output/)'
Install-VscodeCiteExtension

# --------------------------------------------------------------------------- #
Step 5 "Auto-test"
if ($SelfTest) {
    # Console francaise (cp1252) : sans ceci pytest voit COHÉRENT comme COH?RENT.
    $env:PYTHONUTF8 = '1'
    $env:PYTHONIOENCODING = 'utf-8'
    & $VenvPy (Join-Path $Home_ 'tests\fixtures\make_fixtures.py') | Out-Null
    & $VenvPy -m pytest (Join-Path $Home_ 'tests') -q -p no:cacheprovider
    if ($LASTEXITCODE -ne 0) { Die "la suite de tests echoue" "$VenvPy -m pytest tests -q   pour le detail" }
    & $VenvPy (Join-Path $Home_ 'tests\mcp_smoke.py') | Select-Object -Last 2
    if ($LASTEXITCODE -ne 0) { Die "le test MCP de bout en bout echoue" "$VenvPy tests\mcp_smoke.py   pour le detail" }
    Ok "suite complete et chaine MCP validees sur cette machine"
} else {
    Warn "ignore. Relance avec -SelfTest la premiere fois : c'est ce qui prouve que la chaine fonctionne ici"
}

# --------------------------------------------------------------------------- #
Step 6 "Configuration Kilo Code"
if ($ApplyConfig) {
    & $VenvPy (Join-Path $Home_ 'config\detect_kilo.py') --apply
    if ($LASTEXITCODE -ne 0) { Warn "config non ecrite : relire le diagnostic ci-dessus" }
} else {
    & $VenvPy (Join-Path $Home_ 'config\detect_kilo.py') --build
    Warn "construite et validee, mais PAS installee. Relance avec -ApplyConfig quand tu es pret"
}

# --------------------------------------------------------------------------- #
function Install-AgentLabSendTo {
    $sendTo = [Environment]::GetFolderPath('SendTo')
    $wsh = New-Object -ComObject WScript.Shell
    $addLnk = Join-Path $sendTo 'agent-lab (ajouter).lnk'
    $chatLnk = Join-Path $sendTo 'agent-lab (ouvrir le chat).lnk'
    $addTarget = $VenvPy
    $addArgs = "-u `"$($Home_)\tools\agentlab_add.py`""
    $s1 = $wsh.CreateShortcut($addLnk)
    $s1.TargetPath = $addTarget
    $s1.Arguments = $addArgs
    $s1.WorkingDirectory = $Home_
    $s1.WindowStyle = 1
    $s1.Save()
    $s2 = $wsh.CreateShortcut($chatLnk)
    # Console Host (`conhost --`) : Windows Terminal intercepte Ctrl+Shift+V
    # et Shift+Insert, le TUI Kilo ne colle alors rien.
    $conhost = Join-Path $env:SystemRoot 'System32\conhost.exe'
    $s2.TargetPath = $conhost
    $s2.Arguments = "-- `"$VenvPy`" `"$($Home_)\tools\agentlab_chat.py`""
    $s2.WorkingDirectory = $Home_
    $s2.Save()
    Ok "Envoyer vers : $addLnk et $chatLnk"
}

function Uninstall-AgentLabSendTo {
    $sendTo = [Environment]::GetFolderPath('SendTo')
    foreach ($name in @('agent-lab (ajouter).lnk', 'agent-lab (ouvrir le chat).lnk')) {
        $path = Join-Path $sendTo $name
        if (Test-Path $path) { Remove-Item $path -Force }
    }
    Ok "raccourcis Envoyer vers retires"
}

function Find-AutoHotkeyV2 {
    $override = $env:LAB_AHK
    if ($override -and (Test-Path -LiteralPath $override)) {
        return $override
    }
    $candidates = @(
        (Join-Path $env:ProgramFiles 'AutoHotkey\v2\AutoHotkey64.exe'),
        (Join-Path $env:ProgramFiles 'AutoHotkey\v2\AutoHotkey32.exe'),
        (Join-Path $env:LOCALAPPDATA 'Programs\AutoHotkey\v2\AutoHotkey64.exe'),
        (Join-Path $env:LOCALAPPDATA 'Programs\AutoHotkey\v2\AutoHotkey32.exe')
    )
    foreach ($path in $candidates) {
        if (Test-Path -LiteralPath $path) { return $path }
    }
    return $null
}

function Install-AgentLabAhk {
    Write-Host "      NOTE  Accord de la DSI requis avant d'utiliser AutoHotkey. Voir docs/install.md." -ForegroundColor Yellow
    $scriptPath = Join-Path $Home_ 'tools\agent-lab.ahk'
    if (-not (Test-Path -LiteralPath $scriptPath)) {
        Warn "script AutoHotkey absent : $scriptPath"
        return
    }
    $hash = (Get-FileHash -LiteralPath $scriptPath -Algorithm SHA256).Hash
    Ok "empreinte SHA-256 du script : $hash"
    $ahk = Find-AutoHotkeyV2
    $programs = [Environment]::GetFolderPath('Programs')
    $lnk = Join-Path $programs 'agent-lab (raccourcis clavier).lnk'
    if ($ahk) {
        $wsh = New-Object -ComObject WScript.Shell
        $shortcut = $wsh.CreateShortcut($lnk)
        $shortcut.TargetPath = $ahk
        $shortcut.Arguments = "`"$scriptPath`""
        $shortcut.WorkingDirectory = $Home_
        $shortcut.Save()
        Ok "raccourci clavier : $lnk"
    } else {
        Warn "AutoHotkey v2 introuvable : double-cliquer $scriptPath apres installation d'AutoHotkey"
    }
}

function Uninstall-AgentLabAhk {
    $programs = [Environment]::GetFolderPath('Programs')
    $lnk = Join-Path $programs 'agent-lab (raccourcis clavier).lnk'
    if (Test-Path -LiteralPath $lnk) {
        Remove-Item -LiteralPath $lnk -Force
        Ok "raccourci clavier retire : $lnk"
    } else {
        Ok "aucun raccourci clavier agent-lab"
    }
}

if ($InstallSendTo) {
    Step 'S' 'Menu Envoyer vers (agent-lab)'
    Install-AgentLabSendTo
}
if ($UninstallSendTo) {
    Step 'S' 'Retrait Envoyer vers'
    Uninstall-AgentLabSendTo
}

if ($InstallAhk) {
    Step 'A' 'Raccourcis clavier AutoHotkey (opt-in)'
    Install-AgentLabAhk
}
if ($UninstallAhk) {
    Step 'A' 'Retrait raccourcis clavier AutoHotkey'
    Uninstall-AgentLabAhk
}

# --------------------------------------------------------------------------- #
Step 7 "Diagnostic"
& $VenvPy (Join-Path $Home_ 'doctor.py')
$doctor = $LASTEXITCODE

Write-Host ""
if ($doctor -eq 0) {
    Write-Host "Installation terminee." -ForegroundColor Green
} else {
    Write-Host "Installation incomplete : corrige les lignes ECHEC ci-dessus, puis relance .\install.ps1" -ForegroundColor Yellow
}
Write-Host @"

Etapes suivantes, dans l'ordre :
  1. Copier .env.example vers .env et renseigner LAB_ALBERT_URL (+ setx ALBERT_API_KEY), gateway Sidonie, MODEL_VISION.
     detect_kilo.py lit .env au --apply ; un .env edite plus tard ne suffit pas.
  2. .\install.ps1 -ApplyConfig     (sauvegarde automatique de kilo.jsonc)
  3. FERMER et rouvrir VS Code. Verifier 30 tools MCP 'lab'.
  4. Ouvrir un dossier d'AFFAIRE (pas ce depot). Voir docs/usage.md
  5. Une fois par machine : .\acceptance.ps1 puis derouler docs/ACCEPTANCE.md dans Kilo.
     Doc complete : docs/README.md
"@
if ($InstallWeb) {
    Write-Host @"

Web et Zotero (option -InstallWeb) :
  a. Zotero 7 ouvert, Reglages > Avances > autoriser les autres applications de cet ordinateur.
  b. Dans .env : LAB_WEB=1 (web et Zotero), puis .\install.ps1 -ApplyConfig
  c. FERMER et rouvrir VS Code, puis python doctor.py (lignes web et Zotero).
  d. Fermer VS Code avant de relancer -InstallWeb (les serveurs gardent leurs DLL).
"@
}
exit $doctor
