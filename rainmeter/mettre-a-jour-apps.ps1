# =====================================================================
#  mettre-a-jour-apps.ps1 - Met a jour les applications de C:\Floppy
#  sans reinstaller le setup.
#
#  Telecharge l'archive du depot GitHub (branche au choix, main par
#  defaut) et recopie Floppy\apps, Floppy\lanceur, Floppy\docs et
#  Floppy\disquettes dans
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
    if (Test-Path (Join-Path $racine.FullName 'Floppy\disquettes')) {
        Info "Copie des disquettes..."
        New-Item -ItemType Directory -Force -Path (Join-Path $inst 'disquettes') | Out-Null
        Copy-Item (Join-Path $racine.FullName 'Floppy\disquettes\*') (Join-Path $inst 'disquettes') -Recurse -Force
    }

    Info "Mise a jour du skin Rainmeter..."
    $dossierRain = Join-Path $racine.FullName 'rainmeter'
    $skins = Join-Path ([Environment]::GetFolderPath('MyDocuments')) 'Rainmeter\Skins\FloppyNexusPanel'
    if (Test-Path (Join-Path $dossierRain 'FloppyNexusPanel.ini')) {
        New-Item -ItemType Directory -Force -Path $skins | Out-Null
        foreach ($f in @('FloppyNexusPanel.ini', 'Launch.vbs', 'Camera.ps1')) {
            Copy-Item (Join-Path $dossierRain $f) (Join-Path $skins $f) -Force
        }
        New-Item -ItemType Directory -Force -Path (Join-Path $skins 'Lanceur') | Out-Null
        Copy-Item (Join-Path $dossierRain 'Lanceur\Lanceur.ini') (Join-Path $skins 'Lanceur\Lanceur.ini') -Force
        $rainmeter = 'C:\Program Files\Rainmeter\Rainmeter.exe'
        if (-not (Test-Path $rainmeter)) { $rainmeter = 'C:\Program Files (x86)\Rainmeter\Rainmeter.exe' }
        if (Test-Path $rainmeter) {
            Start-Process $rainmeter -ArgumentList '!RefreshApp' -WindowStyle Hidden
            Ok "Skin mis a jour dans $skins et Rainmeter rafraichi."
        } else {
            Ok "Skin mis a jour dans $skins (Rainmeter introuvable : il se rafraichira au lancement)."
        }
    } else {
        Info "Dossier rainmeter absent de l'archive : skin non touche."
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
