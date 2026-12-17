# =====================================================================
#  construire-exe.ps1 - Compile les executables Ziskbit
#
#  Produit :
#    - Ziskbit\apps\Ziskbit.exe            (volet Configuration, PyInstaller)
#    - Ziskbit\lanceur\Ziskbit-Lanceur.exe (lanceur PowerShell, ps2exe)
#
#  Ces deux fichiers, une fois presents dans Ziskbit\, sont repris par
#  preparer-build.ps1 (copie vers installateur\build\programme) puis
#  embarques par Ziskbit.nsi : aucun changement NSIS n'est necessaire.
#
#  Executable depuis la racine du depot :
#    powershell -File installateur\construire-exe.ps1
#  Prerequis :
#    - Python 3.12 + PyInstaller  (pip install pyinstaller)
#    - module PowerShell ps2exe   (Install-Module ps2exe -Scope CurrentUser)
# =====================================================================

$ErrorActionPreference = 'Stop'

$Racine = Split-Path $PSScriptRoot -Parent
$Spec = Join-Path $PSScriptRoot 'exe\Ziskbit-Configuration.spec'

# 1. Ziskbit.exe (volet Configuration) - PyInstaller --------------------
Write-Host 'Compilation de Ziskbit.exe (PyInstaller)...'
pyinstaller --noconfirm `
    --distpath (Join-Path $Racine 'Ziskbit\apps') `
    --workpath (Join-Path $PSScriptRoot 'exe\build') `
    $Spec
if ($LASTEXITCODE -ne 0) { throw 'PyInstaller a echoue pour Ziskbit.exe' }

# 2. Ziskbit-Lanceur.exe (lanceur PowerShell) - ps2exe ------------------
Write-Host 'Compilation de Ziskbit-Lanceur.exe (ps2exe)...'
if (-not (Get-Module -ListAvailable -Name ps2exe)) {
    Install-Module ps2exe -Scope CurrentUser -Force
}
Invoke-ps2exe `
    -inputFile (Join-Path $Racine 'Ziskbit\lanceur\ziskbit-launcher.ps1') `
    -outputFile (Join-Path $Racine 'Ziskbit\lanceur\Ziskbit-Lanceur.exe') `
    -iconFile (Join-Path $Racine 'Ziskbit\apps\ziskbit-lightbulb.ico') `
    -noConsole -winForms `
    -title 'Ziskbit Lanceur' `
    -description 'Ziskbit — Lanceur (icone de la zone de notification)' `
    -company 'Ziskbit' -product 'Ziskbit' `
    -copyright 'Ziskbit — projet personnel de l'auteur' `
    -version '1.0.0.0'
if ($LASTEXITCODE -ne 0) { throw 'ps2exe a echoue pour Ziskbit-Lanceur.exe' }

Write-Host 'Executables prets :'
Get-Item (Join-Path $Racine 'Ziskbit\apps\Ziskbit.exe'),
         (Join-Path $Racine 'Ziskbit\lanceur\Ziskbit-Lanceur.exe') |
    Select-Object FullName, Length | Format-Table -AutoSize
