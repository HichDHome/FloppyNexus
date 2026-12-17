# =====================================================================
#  preparer-build.ps1 - Prepare installateur\build pour makensis
#
#  Telecharge dans installateur\build :
#    - python\            Python 3.12 embarque officiel (python.org),
#                         avec python312._pth deja patche (site-packages
#                         actif) et tkinter ajoute (paquet NuGet officiel)
#    - get-pip.py         bootstrap pip (bootstrap.pypa.io)
#    - wheels\*.whl       toutes les bibliotheques, cibles Windows 64 bits /
#                         Python 3.12, pour une installation hors-ligne
#    - Rainmeter.exe      installeur officiel (release GitHub rainmeter/rainmeter)
#
#  Executable depuis la racine du depot : powershell -File installateur\preparer-build.ps1
#  (utilise par le workflow GitHub Actions ; necessite internet)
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

# 1b. tkinter pour la distribution embarquee ---------------------------
# L'embeddable python.org ne contient pas tkinter : sans lui, toutes les
# interfaces (generateur, eclairage, climat) plantent avec
# "No module named 'tkinter'". On copie les morceaux manquants depuis le
# paquet NuGet officiel de la meme version, sinon un Python local.
Write-Host "Recuperation de tkinter pour Python $PythonVersion..."
try {
    $nuget = Join-Path $Build 'python-nuget.zip'
    $nugetDir = Join-Path $Build 'python-nuget'
    Invoke-WebRequest -Uri "https://api.nuget.org/v3-flatcontainer/python/$PythonVersion/python.$PythonVersion.nupkg" `
        -OutFile $nuget -UseBasicParsing
    if (Test-Path $nugetDir) { Remove-Item $nugetDir -Recurse -Force }
    Expand-Archive -LiteralPath $nuget -DestinationPath $nugetDir -Force
    Remove-Item $nuget -Force
    $outils = Join-Path $nugetDir 'tools'
    if (-not (Test-Path (Join-Path $outils 'Lib\tkinter'))) { throw 'tkinter absent du paquet NuGet' }
    $sourceTk = Join-Path $outils 'Lib\tkinter'
    $sourceTcl = Join-Path $outils 'tcl'
    $dossierDll = Join-Path $outils 'DLLs'
} catch {
    Write-Host "Paquet NuGet indisponible ($($_.Exception.Message)) : Python installe localement..."
    $local = Join-Path $env:LOCALAPPDATA 'Programs\Python\Python312'
    if (-not (Test-Path (Join-Path $local 'Lib\tkinter'))) {
        throw 'tkinter introuvable (paquet NuGet et Python local sans resultats)'
    }
    $sourceTk = Join-Path $local 'Lib\tkinter'
    $sourceTcl = Join-Path $local 'tcl'
    $dossierDll = Join-Path $local 'DLLs'
}
Copy-Item -Recurse -Force $sourceTk (Join-Path $pythonDir 'Lib\tkinter')
Copy-Item -Recurse -Force $sourceTcl (Join-Path $pythonDir 'tcl')
foreach ($f in '_tkinter.pyd', 'tcl86t.dll', 'tk86t.dll') {
    Copy-Item -Force (Join-Path $dossierDll $f) (Join-Path $pythonDir $f)
}
if (Test-Path (Join-Path $Build 'python-nuget')) { Remove-Item (Join-Path $Build 'python-nuget') -Recurse -Force }

# La Lib doit etre importable (paquet tkinter) ; sitecustomize orientera
# tcl/tk vers les scripts copies ci-dessus.
Add-Content -LiteralPath $pth.FullName -Value 'Lib' -Encoding ASCII
@'
# tkinter de la distribution embarquee : indique l'emplacement des scripts Tcl/Tk.
import os
import sys
_racine = os.path.dirname(os.path.abspath(sys.executable))
os.environ.setdefault("TCL_LIBRARY", os.path.join(_racine, "tcl", "tcl8.6"))
os.environ.setdefault("TK_LIBRARY", os.path.join(_racine, "tcl", "tk8.6"))
'@ | Set-Content -LiteralPath (Join-Path $pythonDir 'sitecustomize.py') -Encoding ASCII
Write-Host "Python embarque pret (avec tkinter) : $pythonDir"

# 2. get-pip.py --------------------------------------------------------
Write-Host 'Telechargement de get-pip.py...'
Invoke-WebRequest -Uri 'https://bootstrap.pypa.io/get-pip.py' -OutFile (Join-Path $Build 'get-pip.py') -UseBasicParsing

# 3. Bibliotheques, ciblees Windows 64 bits / Python 3.12 --------------
Write-Host 'Telechargement des bibliotheques (wheels win_amd64 / cp312)...'
$wheels = Join-Path $Build 'wheels'
python -m pip download `
    --only-binary=:all: --platform win_amd64 --python-version 3.12 `
    -d $wheels tinytuya pillow pillow-heif aiohttp qrcode openrgb-python mss mido python-rtmidi opencv-python numpy
if ($LASTEXITCODE -ne 0) { throw 'pip download a echoue' }
Write-Host "Wheels prets : $((Get-ChildItem $wheels -Filter *.whl).Count) fichiers"

# 4. Rainmeter ---------------------------------------------------------
# rainmeter.net est derriere un anti-bot Cloudflare qui bloque les
# telechargements automatiques : on passe par le depot GitHub officiel
# de Rainmeter, qui publie le meme installeur en release.
Write-Host 'Recherche de la derniere version de Rainmeter...'
$release = Invoke-RestMethod -Uri 'https://api.github.com/repos/rainmeter/rainmeter/releases/latest' `
    -Headers @{ 'User-Agent' = 'Ziskbit-Installer' }
$asset = @($release.assets | Where-Object { $_.name -like 'Rainmeter-*.exe' }) | Select-Object -First 1
if (-not $asset) { throw 'Aucun installeur Rainmeter trouve dans la derniere release GitHub de rainmeter/rainmeter' }
Write-Host ("Telechargement de {0}..." -f $asset.name)
Invoke-WebRequest -Uri $asset.browser_download_url -OutFile (Join-Path $Build 'Rainmeter.exe') -UseBasicParsing

# 5. Programme : copie fraiche de Ziskbit (source unique de verite) --------
# L'installeur embarque ce dossier (Ziskbit.nsi : File /r build/programme/*.*).
# Sans cette synchronisation, le setup installerait un miroir perime.
Write-Host 'Copie du programme (Ziskbit -> build\programme)...'
$programme = Join-Path $Build 'programme'
if (Test-Path $programme) { Remove-Item $programme -Recurse -Force }
New-Item -ItemType Directory -Force -Path $programme | Out-Null
Copy-Item -Path (Join-Path $Racine 'Ziskbit\*') -Destination $programme -Recurse -Force
Get-ChildItem -Path $programme -Recurse -Force -Include '*.log' -ErrorAction SilentlyContinue |
    Remove-Item -Force -ErrorAction SilentlyContinue
Get-ChildItem -Path $programme -Recurse -Force -Directory -Filter '__pycache__' -ErrorAction SilentlyContinue |
    Remove-Item -Recurse -Force -ErrorAction SilentlyContinue
Write-Host "Programme pret : $((Get-ChildItem $programme -Recurse -File -ErrorAction SilentlyContinue).Count) fichiers"

Write-Host "Build pret : $Build"
