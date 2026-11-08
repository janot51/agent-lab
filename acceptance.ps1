<#
.SYNOPSIS
  Prépare l'affaire jouet des tests d'acceptation (docs/ACCEPTANCE.md).

.DESCRIPTION
  Idempotent : régénère les fixtures, copie les sources, pose AGENTS.md / NOTES.md
  si absents, ouvre VS Code (install utilisateur sous %LOCALAPPDATA%, pas `code` du PATH).

.PARAMETER Install
  Machine neuve ou dépôt sans .venv : enchaîne install.ps1 -SelfTest puis prépare l'affaire.

.PARAMETER ApplyKilo
  Après -Install ou seul : écrit kilo.jsonc via detect_kilo.py --apply (fermer VS Code ensuite).

.PARAMETER Reset
  Supprime le dossier d'affaire avant de le recréer.

.PARAMETER NoOpen
  Ne lance pas VS Code ; affiche le chemin de l'affaire.

.PARAMETER CasePath
  Dossier d'affaire (défaut : %TEMP%\affaire-acceptation).

.PARAMETER VsCode
  Chemin vers Code.exe (défaut : résolution LOCALAPPDATA puis Program Files).

.EXAMPLE
  .\acceptance.ps1
.EXAMPLE
  .\acceptance.ps1 -Install -ApplyKilo
.EXAMPLE
  .\acceptance.ps1 -Reset -NoOpen
#>
[CmdletBinding()]
param(
    [switch]$Install,
    [switch]$ApplyKilo,
    [switch]$Reset,
    [switch]$NoOpen,
    [string]$CasePath = '',
    [string]$VsCode = ''
)

$ErrorActionPreference = 'Stop'

function Write-Step($text) { Write-Host "`n>> $text" -ForegroundColor Cyan }
function Write-Ok($text)   { Write-Host "   OK  $text" -ForegroundColor Green }
function Write-Warn($text) { Write-Host "   NOTE $text" -ForegroundColor Yellow }
function Write-Die($text, $fix) {
    Write-Host "   ECHEC $text" -ForegroundColor Red
    if ($fix) { Write-Host "         $fix" -ForegroundColor Red }
    exit 1
}

function Get-AgentLabHome {
    if ($env:AGENT_LAB_HOME -and (Test-Path -LiteralPath $env:AGENT_LAB_HOME)) {
        return (Resolve-Path -LiteralPath $env:AGENT_LAB_HOME).Path
    }
    $user = [Environment]::GetEnvironmentVariable('AGENT_LAB_HOME', 'User')
    if ($user -and (Test-Path -LiteralPath $user)) {
        $env:AGENT_LAB_HOME = $user
        return (Resolve-Path -LiteralPath $user).Path
    }
    $repo = $PSScriptRoot
    if (Test-Path -LiteralPath (Join-Path $repo '.venv\Scripts\python.exe')) {
        $env:AGENT_LAB_HOME = $repo
        Write-Warn "AGENT_LAB_HOME non défini : utilisation du dépôt courant ($repo)"
        return $repo
    }
    Write-Die 'AGENT_LAB_HOME introuvable' '.\install.ps1 depuis agent-lab, puis rouvrir le terminal'
}

function Get-VSCodeExe {
    if ($VsCode) {
        if (-not (Test-Path -LiteralPath $VsCode)) {
            Write-Die "VsCode introuvable : $VsCode"
        }
        return (Resolve-Path -LiteralPath $VsCode).Path
    }
    $candidates = @(
        (Join-Path $env:LOCALAPPDATA 'Programs\Microsoft VS Code\Code.exe')
        (Join-Path ${env:ProgramFiles} 'Microsoft VS Code\Code.exe')
    )
    foreach ($p in $candidates) {
        if ($p -and (Test-Path -LiteralPath $p)) {
            return (Resolve-Path -LiteralPath $p).Path
        }
    }
    return $null
}

function Copy-CaseTemplate {
    param(
        [string]$LabRoot,
        [string]$Case,
        [string]$TemplateName,
        [string]$DestName,
        [string]$CaseName
    )
    $src = Join-Path $LabRoot "templates\$TemplateName"
    $dst = Join-Path $Case $DestName
    if (Test-Path -LiteralPath $dst) { return 'skip' }
    if (-not (Test-Path -LiteralPath $src)) {
        Write-Warn "$DestName non créé : gabarit $TemplateName absent"
        return 'missing'
    }
    $text = [System.IO.File]::ReadAllText($src)
    $text = $text.Replace('{{CASE_NAME}}', $CaseName)
    [System.IO.File]::WriteAllText($dst, $text)
    return 'created'
}

$LabHome = Get-AgentLabHome
$VenvPy = Join-Path $LabHome '.venv\Scripts\python.exe'
if (-not (Test-Path -LiteralPath $VenvPy)) {
    if (-not $Install) {
        Write-Die '.venv absent' '.\acceptance.ps1 -Install   ou   .\install.ps1 -SelfTest'
    }
}

if ($Install) {
    Write-Step 'Installation toolbox (install.ps1 -SelfTest)'
    $installArgs = @{ SelfTest = $true }
    if ($ApplyKilo) { $installArgs['ApplyConfig'] = $true }
    & (Join-Path $PSScriptRoot 'install.ps1') @installArgs
    if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
    $LabHome = Get-AgentLabHome
    $VenvPy = Join-Path $LabHome '.venv\Scripts\python.exe'
} elseif ($ApplyKilo) {
    Write-Step 'Configuration Kilo (detect_kilo.py --apply)'
    & $VenvPy (Join-Path $LabHome 'config\detect_kilo.py') --apply
    if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
    Write-Warn 'Fermer puis rouvrir VS Code après --apply'
}

if (-not $CasePath) {
    $CasePath = Join-Path $env:TEMP 'affaire-acceptation'
}
$CasePath = [System.IO.Path]::GetFullPath($CasePath)
$caseName = Split-Path -Leaf $CasePath

Write-Step 'Fixtures de test'
& $VenvPy (Join-Path $LabHome 'tests\fixtures\make_fixtures.py')
if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }

Write-Step "Affaire $CasePath"
if ($Reset -and (Test-Path -LiteralPath $CasePath)) {
    Remove-Item -LiteralPath $CasePath -Recurse -Force
    Write-Ok 'dossier supprimé (-Reset)'
}

$dirs = @('sources', 'sources\images', 'extracts', 'output', 'analysis')
foreach ($d in $dirs) {
    $p = Join-Path $CasePath $d
    if (-not (Test-Path -LiteralPath $p)) {
        New-Item -ItemType Directory -Force -Path $p | Out-Null
    }
}

$fixturesSrc = Join-Path $LabHome 'tests\fixtures\generated\sources'
if (-not (Test-Path -LiteralPath $fixturesSrc)) {
    Write-Die "fixtures absentes : $fixturesSrc"
}
Copy-Item -Path (Join-Path $fixturesSrc '*') -Destination (Join-Path $CasePath 'sources') -Recurse -Force
Write-Ok 'sources/ peuplé depuis generated/'

foreach ($pair in @(
        @{ T = 'AGENTS.case.md'; D = 'AGENTS.md' }
        @{ T = 'NOTES.case.md'; D = 'NOTES.md' }
    )) {
    $r = Copy-CaseTemplate -LabRoot $LabHome -Case $CasePath -TemplateName $pair.T -DestName $pair.D -CaseName $caseName
    if ($r -eq 'created') { Write-Ok $pair.D }
}

if (-not $NoOpen) {
    $codeExe = Get-VSCodeExe
    if (-not $codeExe) {
        Write-Warn "VS Code introuvable : ouvre le dossier à la main : $CasePath"
    } else {
        Write-Step "VS Code ($codeExe)"
        Start-Process -FilePath $codeExe -ArgumentList @($CasePath)
        Write-Ok 'fenêtre lancée (Kilo : vérifier 30 tools agent-lab-doc)'
    }
}

Write-Host ''
Write-Host "Affaire prête : $CasePath" -ForegroundColor Green
Write-Host 'Checklist : docs/ACCEPTANCE.md (tests 1 a 10 dans Kilo)' -ForegroundColor Gray
Write-Host ''
Write-Host 'Rappels :'
Write-Host '  - Workspace = ce dossier, pas le depot agent-lab'
Write-Host '  - Controle rapide hors Kilo (depuis la racine de l affaire) :'
Write-Host '      & $env:AGENT_LAB_HOME\.venv\Scripts\python.exe $env:AGENT_LAB_HOME\scripts\case_lint.py'
