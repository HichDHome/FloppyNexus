# =====================================================================
#  mettre-a-jour-apps.ps1 - Met a jour les applications de C:\Floppy
#  sans reinstaller le setup.
#
#  Telecharge l'archive du depot GitHub (branche au choix, main par
#  defaut) et recopie Floppy\apps, Floppy\lanceur et Floppy\docs dans
#  le dossier d'installation (registre HKLM\Software\FloppyNexus, sinon
#  C:\Floppy). Ne touche ni au runtime Python, ni aux configurateurs,
#  ni aux cles USB.
#
#  Usage : powershell -File mettre-a-jour-apps.ps1 [-Branche main]
# =====================================================================
param([string]$Branche = 'main')

$ErrorActionPreference = 'Stop'

function Info($msg)  { Write-Host $msg -ForegroundColor Cyan }
function Ok($msg)    { Write-Host $msg -ForegroundColor Green }
function Erreur($msg) { Write-Host $msg -ForegroundColor Red }

try {
    $inst = $null
    try {
        $cle = Get-ItemProperty 'HKLM:\SOFTWARE\FloppyNexus' -ErrorAction SilentlyContinue
        if ($cle -and $cle.InstallDir -and (Test-Path $cle.InstallDir)) { $inst = $cle.InstallDir }
    } catch {}
    if (-not $inst) {
        $racines = @('C:\Floppy', (Join-Path $env:LOCALAPPDATA 'FloppyNexus'))
        foreach ($r in $racines) { if (Test-Path $r) { $inst = $r; break } }
    }
    if (-not $inst) {
        Erreur "Installation FloppyNexus introuvable (HKLM\Software\FloppyNexus ou C:\Floppy)."
        Read-Host "Appuyez sur Entree pour fermer"
        exit 1
    }
    Info "Installation trouvee : $inst"

    $zip = Join-Path $env:TEMP "FloppyNexus-$Branche.zip"
    $tmp = Join-Path $env:TEMP 'FloppyNexus-maj'
    if (Test-Path $tmp) { Remove-Item $tmp -Recurse -Force }
    Info "Telechargement de la branche $Branche..."
    Invoke-WebRequest -Uri "https://github.com/HichDHome/FloppyNexus/archive/refs/heads/$Branche.zip" `
        -OutFile $zip -UseBasicParsing
    Expand-Archive -LiteralPath $zip -DestinationPath $tmp -Force
    $racine = Get-ChildItem $tmp -Directory | Select-Object -First 1

    if (-not (Test-Path (Join-Path $inst 'apps'))) {
        New-Item -ItemType Directory -Force -Path (Join-Path $inst 'apps') | Out-Null
    }
    Info "Copie des applications..."
    Copy-Item (Join-Path $racine.FullName 'Floppy\apps\*') (Join-Path $inst 'apps') -Recurse -Force
    if (Test-Path (Join-Path $racine.FullName 'Floppy\lanceur')) {
        New-Item -ItemType Directory -Force -Path (Join-Path $inst 'lanceur') | Out-Null
        Copy-Item (Join-Path $racine.FullName 'Floppy\lanceur\*') (Join-Path $inst 'lanceur') -Recurse -Force
    }
    if (Test-Path (Join-Path $racine.FullName 'Floppy\docs')) {
        New-Item -ItemType Directory -Force -Path (Join-Path $inst 'docs') | Out-Null
        Copy-Item (Join-Path $racine.FullName 'Floppy\docs\*') (Join-Path $inst 'docs') -Recurse -Force
    }

    Remove-Item $zip -Force
    Remove-Item $tmp -Recurse -Force
    Ok "Mise a jour terminee dans $inst"
    Ok "Les nouveaux modules (Configuration, Preparation des appareils, meteo...) sont disponibles."
    Ok "Si le Lanceur tournait : icone de la zone de notification -> Redemarrer."
}
catch {
    Erreur "Echec de la mise a jour : $($_.Exception.Message)"
    Erreur "Verifie ta connexion internet, ou telecharge manuellement le ZIP du depot."
}
Read-Host "Appuyez sur Entree pour fermer"
