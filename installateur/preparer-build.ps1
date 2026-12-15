# =====================================================================
#  preparer-build.ps1 - Prepare installateur\build pour makensis
#
#  Telecharge dans installateur\build :
#    - python\            Python 3.12 embarque officiel (python.org),
#                         avec python312._pth deja patche (site-packages actif)
#    - get-pip.py         bootstrap pip (bootstrap.pypa.io)
#    - wheels\*.whl       toutes les bibliotheques, cibles Windows 64 bits /
#                         Python 3.12, pour une installation hors-ligne
#    - Rainmeter.exe      installeur officiel (release GitHub rainmeter/rainmeter)
#
#  Aucun Python n'est requis sur ce PC : le telechargement des
#  bibliotheques utilise le Python embarque lui-meme (pip active par
#  get-pip.py). Necessite internet. Appele par construire-installeur.ps1
#  ou par le workflow GitHub Actions.
# =====================================================================

$ErrorActionPreference = 'Stop'
$ProgressPreference = 'SilentlyContinue'

$Racine = Split-Path $PSScriptRoot -Parent
$Build = Join-Path $PSScriptRoot 'build'
$PythonVersion = '3.12.8'

New-Item -ItemType Directory -Force -Path $Build, (Join-Path $Build 'wheels') | Out-Null

# 1. Python embarque ---------------------------------------------------
$zip = Join-Path $Build "python-$PythonVersion-embed-amd64.zip"
Write-Host "Telechargement du Python embarque $PythonVersion..."
Invoke-WebRequest -Uri "https://www.python.org/ftp/python/$PythonVersion/python-$PythonVersion-embed-amd64.zip" -OutFile $zip -UseBasicParsing
$pythonDir = Join-Path $Build 'python'
if (Test-Path $pythonDir) { Remove-Item $pythonDir -Recurse -Force }
Expand-Archive -LiteralPath $zip -DestinationPath $pythonDir -Force
Remove-Item $zip -Force

# Active site-packages dans la distribution embarquee (sinon pip est inutilisable)
$pth = Get-ChildItem -LiteralPath $pythonDir -Filter 'python*._pth' | Select-Object -First 1
if (-not $pth) { throw "Fichier ._pth introuvable dans $pythonDir" }
$contenu = Get-Content -LiteralPath $pth.FullName -Raw
$contenu = $contenu -replace '(?m)^#import\s+site\s*$', ("Lib\site-packages{0}import site" -f [Environment]::NewLine)
Set-Content -LiteralPath $pth.FullName -Value $contenu -Encoding ASCII
$pythonExe = Join-Path $pythonDir 'python.exe'
Write-Host "Python embarque pret : $pythonDir"

# 2. Activation de pip dans ce Python embarque -------------------------
Write-Host 'Telechargement de get-pip.py...'
Invoke-WebRequest -Uri 'https://bootstrap.pypa.io/get-pip.py' -OutFile (Join-Path $Build 'get-pip.py') -UseBasicParsing
Write-Host 'Activation de pip dans le Python embarque...'
& $pythonExe (Join-Path $Build 'get-pip.py') --no-warn-script-location
if ($LASTEXITCODE -ne 0) { throw "get-pip.py a echoue (code $LASTEXITCODE)" }

# 3. Bibliotheques, ciblees Windows 64 bits / Python 3.12 --------------
Write-Host 'Telechargement des bibliotheques (wheels win_amd64 / cp312)...'
$wheels = Join-Path $Build 'wheels'
& $pythonExe -m pip download `
    --only-binary=:all: --platform win_amd64 --python-version 3.12 `
    -d $wheels tinytuya pillow pillow-heif aiohttp qrcode
if ($LASTEXITCODE -ne 0) { throw 'pip download a echoue' }
Write-Host "Wheels prets : $((Get-ChildItem $wheels -Filter *.whl).Count) fichiers"

# 4. Rainmeter ---------------------------------------------------------
# rainmeter.net est derriere un anti-bot Cloudflare qui bloque les
# telechargements automatiques : on passe par le depot GitHub officiel
# de Rainmeter, qui publie le meme installeur en release.
Write-Host 'Recherche de la derniere version de Rainmeter...'
$release = Invoke-RestMethod -Uri 'https://api.github.com/repos/rainmeter/rainmeter/releases/latest' `
    -Headers @{ 'User-Agent' = 'FloppyNexus-Installer' }
$asset = @($release.assets | Where-Object { $_.name -like 'Rainmeter-*.exe' }) | Select-Object -First 1
if (-not $asset) { throw 'Aucun installeur Rainmeter trouve dans la derniere release GitHub de rainmeter/rainmeter' }
Write-Host ("Telechargement de {0}..." -f $asset.name)
Invoke-WebRequest -Uri $asset.browser_download_url -OutFile (Join-Path $Build 'Rainmeter.exe') -UseBasicParsing

Write-Host "Build pret : $Build"
