# =====================================================================
#  construire-exe.ps1 - Compile les executables Ziskbit
#
#  Produit :
#    - Ziskbit\apps\Ziskbit.exe            (volet Configuration, PyInstaller)
#
#  Le lanceur n'est plus compile : ziskbit-launcher.py (Python) remplace
#  Ziskbit-Lanceur.exe (ps2exe) ; tous les points d'entree (raccourci
#  Startup, menu Demarrer, page de fin de l'installeur, skin) passent par
#  lance-silencieux.exe + ziskbit-launcher.py.
#
#  Ce fichier, une fois present dans Ziskbit\, est repris par
#  preparer-build.ps1 (copie vers installateur\build\programme) puis
#  embarque par Ziskbit.nsi : aucun changement NSIS n'est necessaire.
#
#  Executable depuis la racine du depot :
#    powershell -File installateur\construire-exe.ps1
#  Prerequis :
#    - Python 3.12 + PyInstaller  (pip install pyinstaller)
# =====================================================================

$ErrorActionPreference = 'Stop'

$Racine = Split-Path $PSScriptRoot -Parent
$Spec = Join-Path $PSScriptRoot 'exe\Ziskbit-Configuration.spec'

# Ziskbit.exe (volet Configuration) - PyInstaller -----------------------
Write-Host 'Compilation de Ziskbit.exe (PyInstaller)...'
pyinstaller --noconfirm `
    --distpath (Join-Path $Racine 'Ziskbit\apps') `
    --workpath (Join-Path $PSScriptRoot 'exe\build') `
    $Spec
if ($LASTEXITCODE -ne 0) { throw 'PyInstaller a echoue pour Ziskbit.exe' }

Write-Host 'Executable pret :'
Get-Item (Join-Path $Racine 'Ziskbit\apps\Ziskbit.exe') |
    Select-Object FullName, Length | Format-Table -AutoSize
