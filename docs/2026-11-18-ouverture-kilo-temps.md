# Chronos d’ouverture Kilo — 10 et 18 novembre 2026

Trois séries, même binaire `kilocode.kilo-code-7.8.27-win32-x64` (`kilo.exe`
266 Mo, `--version` = `7.8.27`). Aucun prompt envoyé au modèle. Le panneau
reste sur « Chargement » tant que `GET /config` n’a pas répondu.

| Série | Machine | Quand | Config |
|---|---|---|---|
| Bureau 10 nov. | Windows entreprise, antivirus sur `git.exe` | [2026-11-10-ouverture-kilo.md](archive/2026-11-10-ouverture-kilo.md) | Plugin qui posait un `.git` dans l’affaire. Affaire : `R&T\tests` |
| Perso avant merge | PC perso, peu de restrictions | 18 nov. ~20 h 47 | Même plugin `.git`. Dossier `C:\Users\janot\agent-lab` (vrai dépôt du harnais) |
| Perso après merge | Même PC perso | 18 nov. ~22 h 40 | `master` `31f71f5` (store `.agentlab`, plus de `git.exe` dans le plugin). `kilo serve` à la main, `KILO_CLIENT=vscode`, `NODE_USE_SYSTEM_CA=1` |

Le merge ne change pas `git.exe` ni le dépôt **agent-lab** (il a toujours un
`.git`). Il change l’**affaire** documentaire : plus de `.git` à la racine,
historique dans `.agentlab`. Au bureau, le gain attendu sur « Chargement »
est celui déjà mesuré le 10 nov. entre `R&T\tests` (5–6,5 s) et un dossier
sans git (1,3–1,8 s), **si** l’affaire n’a plus de `.git`.

Colonne **Bureau après merge** : à remplir sur le poste du taf, même
protocole (section suivante).

## Tableau de comparaison

Durées en secondes, sauf mention. Un tiret : non mesuré dans cette série.

| Étape | Bureau 10 nov. | Perso avant (20 h 47) | Perso après (22 h 40) | Bureau après merge |
|---|---|---|---|---|
| `kilo.exe --version` (1er, 2e) | 1,179 / 1,126 | 0,649 / 0,663 | 0,620 / 0,609 | |
| `git --version` | — | 0,032 / 0,023 | 0,034 / 0,024 | |
| `git rev-parse --show-toplevel` | 0,893 | 0,034 / 0,025 | 0,033 / 0,024 | |
| `git rev-parse --git-common-dir` | 0,887 | 0,032 / 0,029 | 0,034 / 0,023 | |
| `git config --bool core.bare` | — | 0,034 / 0,027 | 0,034 / 0,024 | |
| `git rev-parse --is-inside-work-tree` | 0,987 | 0,032 / 0,028 | 0,034 / 0,023 | |
| `git remote get-url origin` | 1,339 | 0,034 / 0,026 | 0,032 / 0,024 | |
| Écoute TCP + premier health | 0,94 / 2,50 / 2,36 (écoute seule) | 1,360 | 1,375 | |
| `GET /global/health` ensuite | 0,25–0,41 | 0,001 | 0,001 | |
| `GET /config` dossier **sans git** | 1,807 puis 1,313 (86 155 o) | 0,075 puis 0,011 (103 716 o) | 0,092 puis 0,009 (104 017 o) | |
| `GET /config` **dépôt harnais** `agent-lab` | — | 0,317 puis 0,036 | 0,341 puis 0,018 | |
| `GET /config` **affaire avec `.git`** | 5,245 / 5,114 / 6,518 à froid ; 0,855 à chaud (`R&T\tests`, 86 155 o) | — | 0,280 puis 0,011 (affaire factice, 104 017 o) | |
| `GET /config` **affaire `.agentlab` seul** | — | — | **0,072** puis 0,010 | |
| `GET /mcp` (config réelle) | 9,917 puis 7,430 | 1,793 | 1,951 | |
| Marketplace 4 catalogues | 1,2–1,6 | 0,46–0,68 | 0,17–0,38 (session 22 h 03) | |
| Activation vue → naissance `kilo.exe` | ~17 | ~5 | ~3 (fenêtre 22 h 03) | |
| Watchdog parent → `session.turn.open` | 21 | 0,55 | 0,23 | |
| `https://models.dev/api.json` (6,7 Mo) | 0,99–1,14 avec `--ssl-no-revoke` ; sans : échec Schannel 0,06–0,09 s | 1,07 HTTP 200, révocation active | — (non rejoué) | |
| Hôte VS Code `Failed to fetch config: terminated` | oui, ~15:17:06 | non | non | |

Sur le PC perso, le merge retire ~0,20 s au premier `GET /config` d’une
affaire (0,28 s avec `.git` → 0,07 s avec `.agentlab`). C’est le coût de
quatre `git.exe` à ~30 ms. Au bureau, les mêmes lancements valaient ~1 s
chacun.

Ce que le merge **ne** change pas : les ~17 s avant `kilo.exe` et la coupure
`terminated` du 10 nov. (hôte d’extensions). `GET /mcp` non plus (autre
requête, le panneau n’attend pas).

## Protocole à rejouer au bureau

Après `git pull` de `master`, `detect_kilo.py --apply`, fermer puis rouvrir
Kilo. Recopier l’extension cite si VS Code charge encore l’ancien paquet.
Vérifier l’affaire : `R&T\tests` doit avoir `.agentlab` et **plus** de `.git`
à la racine (sinon la migration n’a pas tourné : ouvrir l’aperçu d’un
`output/*.md` ou laisser l’agent écrire une fois).

Même environnement que le 10 nov. et que le 18 nov. perso : `KILO_CLIENT=vscode`,
`NODE_USE_SYSTEM_CA=1`, `kilo serve` sur un port libre, puis `curl` vers
`127.0.0.1`. Arrêter le `kilo.exe` de test à la fin. Ne pas coller ça dans
le `kilo.jsonc` quotidien.

```powershell
$exe = (Get-ChildItem "$env:USERPROFILE\.vscode\extensions" -Directory |
  Where-Object { $_.Name -like "kilocode.kilo-code-*-win32-x64" } |
  Sort-Object Name -Descending |
  Select-Object -First 1).FullName + "\bin\kilo.exe"
$exe
& $exe --version

$repo = "C:\Users\bernardv\Documents\10. CAPTEURS OPTO\R&T\tests"
# adapter si l'affaire a bougé
function T($label, [scriptblock]$sb) {
  $sw = [Diagnostics.Stopwatch]::StartNew()
  & $sb *>$null
  $sw.Stop()
  "{0}`t{1}" -f $label, $sw.ElapsedMilliseconds
}
T "version-1" { & $exe --version }
T "version-2" { & $exe --version }
foreach ($i in 1,2) {
  T "git-version-$i" { git --version }
  T "show-toplevel-$i" { git -C $repo rev-parse --show-toplevel }
  T "git-common-dir-$i" { git -C $repo rev-parse --git-common-dir }
  T "core-bare-$i" { git -C $repo config --bool core.bare }
  T "inside-$i" { git -C $repo rev-parse --is-inside-work-tree }
  T "remote-$i" { git -C $repo remote get-url origin }
}

"affaire .git     = $(Test-Path (Join-Path $repo '.git'))"
"affaire .agentlab = $(Test-Path (Join-Path $repo '.agentlab'))"

$empty = Join-Path $env:TEMP "kilo-bench-empty"
New-Item -ItemType Directory -Force -Path $empty | Out-Null
$port = 47221
$env:KILO_CLIENT = "vscode"
$env:NODE_USE_SYSTEM_CA = "1"
$log = "$env:TEMP\kilo-bench-serve.log"
$err = "$env:TEMP\kilo-bench-serve.err"
$sw = [Diagnostics.Stopwatch]::StartNew()
$p = Start-Process -FilePath $exe -ArgumentList @("serve","--port",$port,"--hostname","127.0.0.1","--print-logs") -RedirectStandardOutput $log -RedirectStandardError $err -PassThru -WindowStyle Hidden
$ready = $false
for ($i = 0; $i -lt 40; $i++) {
  Start-Sleep -Milliseconds 250
  try {
    $r = Invoke-WebRequest -Uri "http://127.0.0.1:$port/global/health" -UseBasicParsing -TimeoutSec 2
    if ($r.StatusCode -eq 200) { $ready = $true; break }
  } catch {}
}
$sw.Stop()
"listen-plus-health-ms`t$($sw.ElapsedMilliseconds)`tready=$ready"

function Hit($label, $url) {
  "$label $(curl.exe -s -o NUL -w '%{http_code} size=%{size_download} time=%{time_total}' --max-time 40 $url)"
}
$repoQ  = [uri]::EscapeDataString($repo)
$empQ   = [uri]::EscapeDataString($empty)
Hit "health" "http://127.0.0.1:$port/global/health"
Hit "config-affaire-1" "http://127.0.0.1:$port/config?directory=$repoQ"
Hit "config-affaire-2" "http://127.0.0.1:$port/config?directory=$repoQ"
Hit "config-empty-1"   "http://127.0.0.1:$port/config?directory=$empQ"
Hit "config-empty-2"   "http://127.0.0.1:$port/config?directory=$empQ"
Hit "mcp"              "http://127.0.0.1:$port/mcp?directory=$repoQ"
if (-not $p.HasExited) { Stop-Process -Id $p.Id -Force }
```

Coller les lignes `… time=…` dans la colonne **Bureau après merge**.

Lecture rapide :

- `affaire .git = False` et `config-affaire-1` proche de `config-empty-1`
  (cible ~1,3–1,8 s, plus 5–6,5 s) : le merge fait ce qu’il doit sur le
  panneau.
- `affaire .git = True` : Kilo relance encore `git.exe`. La migration n’a
  pas eu lieu, ou un vrai dépôt git est resté.
- `config-affaire-1` encore ~6 s alors que `.git` a disparu : ce n’est plus
  git. Reprendre les 17 s / `terminated` du 10 nov.

Journaux utiles : `%USERPROFILE%\.local\share\kilo\log\` (naissance de
`kilo.exe`, `session.turn.open`, marketplace) et le `exthost.log` de VS Code
(`doActivateExtension kilocode.kilo-code`).

Réglages VS Code mesurés le 19 novembre sur ce poste, hors protocole
`GET /config` : [2026-11-19-demarrage-vscode.md](2026-11-19-demarrage-vscode.md).
