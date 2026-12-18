# =====================================================================
#  mettre-a-jour-apps.ps1 - Met a jour les applications de C:\Ziskbit
#  sans reinstaller le setup.
#
#  Telecharge l'archive du depot GitHub (branche au choix, main par
#  defaut) et recopie Ziskbit\apps, Ziskbit\lanceur, Ziskbit\docs et
#  Ziskbit\disquettes dans
#  le dossier d'installation (registre HKLM\Software\Ziskbit, sinon
#  C:\Ziskbit). Ne touche ni au runtime Python, ni aux configurateurs,
#  ni aux cles USB.
#
#  Usage : powershell -File mettre-a-jour-apps.ps1 [-Branche main]
# =====================================================================
param([string]$Branche = 'main')

$ErrorActionPreference = 'Stop'

# Un seul lancement a la fois : deux executions simultanees se verrouillent
# le ZIP telecharge et se marchent sur les copies.
$mutexMaj = New-Object System.Threading.Mutex($true, 'Global\Ziskbit-MiseAJour', [ref]$false)
if (-not $mutexMaj.WaitOne(0)) {
    Write-Host "Une mise a jour est deja en cours : ferme-la ou patiente." -ForegroundColor Yellow
    exit 0
}

function Info($msg)  { Write-Host $msg -ForegroundColor Cyan }
function Ok($msg)    { Write-Host $msg -ForegroundColor Green }
function Erreur($msg) { Write-Host $msg -ForegroundColor Red }

function Pause-Fin {
    # Sans cette garde, une execution lancee par un script (entree
    # redirigee) reste bloquee indefiniment sur le Read-Host.
    try {
        if (-not [Console]::IsInputRedirected) {
            Read-Host "Appuyez sur Entree pour fermer" | Out-Null
        }
    } catch { }
}

try {
    $inst = $null
    $racines = @('C:\Ziskbit', (Join-Path $env:LOCALAPPDATA 'Ziskbit'))
    foreach ($r in $racines) { if (Test-Path $r) { $inst = $r; break } }
    if (-not $inst) {
        foreach ($cle in @('HKLM:\SOFTWARE\Ziskbit', 'HKLM:\SOFTWARE\FloppyNexus')) {
            try { $c = Get-ItemProperty $cle -ErrorAction SilentlyContinue } catch { $c = $null }
            if ($c -and $c.InstallDir -and (Test-Path $c.InstallDir)) { $inst = $c.InstallDir; break }
        }
    }
    if (-not $inst -and (Test-Path 'C:\Floppy')) { $inst = 'C:\Floppy' }
    if (-not $inst) {
        Erreur "Installation Ziskbit introuvable (HKLM\Software\Ziskbit ou C:\Ziskbit)."
        Pause-Fin
        exit 1
    }
    Info "Installation trouvee : $inst"

    # Nom unique : un ZIP laisse bloque par une ancienne execution ne
    # doit plus empecher le telechargement.
    Get-ChildItem $env:TEMP -Filter 'Ziskbit-maj-*.zip' -ErrorAction SilentlyContinue |
        Remove-Item -Force -ErrorAction SilentlyContinue
    $zip = Join-Path $env:TEMP ("Ziskbit-maj-{0}.zip" -f [guid]::NewGuid().ToString('N'))
    $tmp = Join-Path $env:TEMP 'Ziskbit-maj'
    if (Test-Path $tmp) { Remove-Item $tmp -Recurse -Force }
    Info "Telechargement de la branche $Branche..."
    Invoke-WebRequest -Uri "https://github.com/HichDHome/Ziskbit/archive/refs/heads/$Branche.zip" `
        -OutFile $zip -UseBasicParsing
    Expand-Archive -LiteralPath $zip -DestinationPath $tmp -Force
    $racine = Get-ChildItem $tmp -Directory | Select-Object -First 1

    if (-not (Test-Path (Join-Path $inst 'apps'))) {
        New-Item -ItemType Directory -Force -Path (Join-Path $inst 'apps') | Out-Null
    }
    # Le Lanceur bloque la copie de son exe : on l'arrete et on le
    # relancera a la fin avec le nouveau code (exe compile ou Python).
    $lanceurTournait = $false
    Get-Process -Name 'Ziskbit-Lanceur' -ErrorAction SilentlyContinue |
        ForEach-Object { $script:lanceurTournait = $true ; Stop-Process -Id $_.Id -Force -ErrorAction SilentlyContinue }
    Get-CimInstance Win32_Process -Filter "Name='pythonw.exe'" |
        Where-Object { $_.CommandLine -match 'ziskbit-launcher\.py' } |
        ForEach-Object { $script:lanceurTournait = $true ; Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue }
    if ($lanceurTournait) { Start-Sleep -Seconds 1 ; Info "Lanceur arrete le temps de la mise a jour." }

    Info "Copie des applications..."
    Copy-Item (Join-Path $racine.FullName 'Ziskbit\apps\*') (Join-Path $inst 'apps') -Recurse -Force
    if (Test-Path (Join-Path $racine.FullName 'Ziskbit\lanceur')) {
        New-Item -ItemType Directory -Force -Path (Join-Path $inst 'lanceur') | Out-Null
        Copy-Item (Join-Path $racine.FullName 'Ziskbit\lanceur\*') (Join-Path $inst 'lanceur') -Recurse -Force
    }
    if (Test-Path (Join-Path $racine.FullName 'Ziskbit\docs')) {
        New-Item -ItemType Directory -Force -Path (Join-Path $inst 'docs') | Out-Null
        Copy-Item (Join-Path $racine.FullName 'Ziskbit\docs\*') (Join-Path $inst 'docs') -Recurse -Force
    }
    if (Test-Path (Join-Path $racine.FullName 'Ziskbit\disquettes')) {
        Info "Copie des disquettes..."
        New-Item -ItemType Directory -Force -Path (Join-Path $inst 'disquettes') | Out-Null
        Copy-Item (Join-Path $racine.FullName 'Ziskbit\disquettes\*') (Join-Path $inst 'disquettes') -Recurse -Force
    }

    Info "Compilation du lanceur silencieux (remplace VBScript, depécié par Microsoft)..."
    $csSilencieux = Join-Path (Join-Path $inst 'lanceur') 'lance-silencieux.cs'
    $exeSilencieux = Join-Path (Join-Path $inst 'lanceur') 'lance-silencieux.exe'
    $csc = Join-Path $env:WINDIR 'Microsoft.NET\Framework64\v4.0.30319\csc.exe'
    if ((Test-Path -LiteralPath $csSilencieux) -and (Test-Path -LiteralPath $csc)) {
        & $csc /nologo /target:winexe /optimize+ "/out:$exeSilencieux" $csSilencieux | Out-Null
        if (Test-Path -LiteralPath $exeSilencieux) { Ok "lance-silencieux.exe compile." }
        else { Info "Compilation impossible : les wrappers VBScript seront conservés." }
    }

    Info "Reparation de l'installation (anciens fichiers a la racine)..."
    $dossierApps = Join-Path $inst 'apps'
    foreach ($nom in @(
        'photos.vbs', 'musique.vbs', 'musique.ps1', 'ecrans.vbs', 'ecrans.ps1',
        'lampe.py', 'lampe_gui.py', 'GameRoulette.ps1', 'PsychoData.ps1',
        'ipcamera_funcs.ps1', 'nfc-generateur.py', 'nfc-serveur.py',
        'ziskbit-launcher.ps1', 'lanceur-disquettes.vbs', 'ziskbit-launcher-daikin-snippet.ps1',
        'enregistrer-identifiants-camera.ps1'
    )) {
        $ancien = Join-Path $inst $nom
        $nouveau = Join-Path $dossierApps $nom
        if ((Test-Path -LiteralPath $ancien) -and (Test-Path -LiteralPath $nouveau)) {
            Remove-Item -LiteralPath $ancien -Force -ErrorAction SilentlyContinue
        }
    }

    Info "Retrait des wrappers VBScript obsoletes (remplaces par lance-silencieux.exe)..."
    foreach ($vbs in @(
        (Join-Path $dossierApps 'photos.vbs'),
        (Join-Path $dossierApps 'musique.vbs'),
        (Join-Path $dossierApps 'ecrans.vbs'),
        (Join-Path $dossierApps 'camera-demarrer.vbs'),
        (Join-Path $dossierApps 'stockage-demarrer.vbs'),
        (Join-Path (Join-Path $inst 'lanceur') 'lanceur-disquettes.vbs'),
        (Join-Path $inst 'Mettre-a-jour-les-applications.vbs'),
        (Join-Path ([Environment]::GetFolderPath('Startup')) 'camera-demarrer.vbs')
    )) {
        if (Test-Path -LiteralPath $vbs) { Remove-Item -LiteralPath $vbs -Force -ErrorAction SilentlyContinue }
    }

    Info "Suppression des fichiers camera IP obsoletes..."
    foreach ($chemin in @(
        (Join-Path $inst 'ipcamera.exe'),
        (Join-Path $dossierApps 'ipcamera.exe'),
        (Join-Path $dossierApps 'ipcamera_funcs.ipcamera_funcs.ps1'),
        (Join-Path $dossierApps 'ipcamera_funcs.ipcamera_test.ps1'),
        (Join-Path $inst 'lanceur\test_launch.ps1'),
        (Join-Path $inst 'test_launch.ps1')
    )) {
        if (Test-Path -LiteralPath $chemin) {
            Remove-Item -LiteralPath $chemin -Force -ErrorAction SilentlyContinue
        }
    }

    Info "Verification du demarrage automatique..."
    $wsShell = New-Object -ComObject WScript.Shell
    $lnk = $wsShell.CreateShortcut((Join-Path ([Environment]::GetFolderPath('Startup')) 'Ziskbit.lnk'))
    $pyLanceur = Join-Path (Join-Path $inst 'lanceur') 'ziskbit-launcher.py'
    $exeLanceur = Join-Path (Join-Path $inst 'lanceur') 'Ziskbit-Lanceur.exe'
    if ((Test-Path -LiteralPath $pyLanceur) -and (Test-Path -LiteralPath $exeSilencieux)) {
        # Lanceur Python : meme tray, ~3 fois moins de RAM que PowerShell.
        $lnk.TargetPath = $exeSilencieux
        $lnk.Arguments = '"' + $pyLanceur + '"'
    } elseif (Test-Path -LiteralPath $exeLanceur) {
        # Lanceur compile : visible comme Ziskbit-Lanceur.exe dans le
        # Gestionnaire des taches (au lieu de powershell.exe).
        $lnk.TargetPath = $exeLanceur
        $lnk.Arguments = ''
    } elseif (Test-Path -LiteralPath $exeSilencieux) {
        # Lanceur silencieux natif : remplace le wrapper VBScript.
        $lnk.TargetPath = $exeSilencieux
        $lnk.Arguments = '"' + (Join-Path (Join-Path $inst 'lanceur') 'ziskbit-launcher.ps1') + '"'
    }
    $lnk.Save()

    # Raccourcis de demarrage automatique : le processus fusionne
    # ziskbit-services.py (stockage + NFC + MIDI + camera) remplace les
    # anciens .vbs et raccourcis par service. Ceux qui n'existent pas ne
    # sont pas crees (le choix de l'utilisateur est respecte).
    $cameraVbsDemarrage = Join-Path ([Environment]::GetFolderPath('Startup')) 'camera-demarrer.vbs'
    $cameraVbsExistant = Test-Path -LiteralPath $cameraVbsDemarrage
    $cheminGestionLnk = Join-Path ([Environment]::GetFolderPath('Startup')) 'Ziskbit - Gestion reseau.lnk'
    if (((Test-Path -LiteralPath $cheminGestionLnk) -or $cameraVbsExistant) -and (Test-Path -LiteralPath $exeSilencieux)) {
        $lnkSvc = $wsShell.CreateShortcut($cheminGestionLnk)
        $lnkSvc.TargetPath = $exeSilencieux
        $lnkSvc.Arguments = '"' + (Join-Path $dossierApps 'ziskbit-services.py') + '"'
        $lnkSvc.Save()
        Ok "Demarrage auto rebranche : Ziskbit - Gestion reseau.lnk (services fusionnes)"
    }
    $cheminCameraLnk = Join-Path ([Environment]::GetFolderPath('Startup')) 'Ziskbit - Surveillance camera.lnk'
    if (Test-Path -LiteralPath $cheminCameraLnk) {
        Remove-Item -LiteralPath $cheminCameraLnk -Force -ErrorAction SilentlyContinue
        Ok "Raccourci camera separe retire : la camera est couverte par les services fusionnes."
    }

    Info "Redemarrage des services (sinon l'ancien code tourne encore en memoire)..."
    try {
        Get-CimInstance Win32_Process -Filter "Name like 'python%'" -ErrorAction SilentlyContinue |
            Where-Object { $_.CommandLine -match 'stockage-service\.py|nfc-serveur\.py|midi-nexus\.py|camera-surveillance\.py|telephone-surveillance\.py|telephone-disque\.ps1.*surveiller|ziskbit-services\.py' } |
            ForEach-Object { Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue }
        $lanceSil = Join-Path (Join-Path $inst 'lanceur') 'lance-silencieux.exe'
        $svcFusion = Join-Path $dossierApps 'ziskbit-services.py'
        if ((Test-Path -LiteralPath $lanceSil) -and (Test-Path -LiteralPath $svcFusion)) {
            Start-Process -FilePath $lanceSil -ArgumentList ('"{0}"' -f $svcFusion)
            Ok "Services redemarres avec le nouveau code (processus fusionne)."
        } else {
            Info "lance-silencieux.exe ou ziskbit-services.py introuvable : les services redemarreront au prochain demarrage."
        }
    } catch {
        Info "Redemarrage des services impossible ($($_.Exception.Message)) : redemarre le PC ou relance la Gestion reseau."
    }

    # Relance du Lanceur (s'il tournait) avec le nouveau code.
    $exeLanceurRelance = Join-Path (Join-Path $inst 'lanceur') 'Ziskbit-Lanceur.exe'
    $pyLanceurRelance = Join-Path (Join-Path $inst 'lanceur') 'ziskbit-launcher.py'
    if ($lanceurTournait -and (Test-Path -LiteralPath $pyLanceurRelance) -and (Test-Path -LiteralPath $exeSilencieux)) {
        Start-Process -FilePath $exeSilencieux -ArgumentList ('"{0}"' -f $pyLanceurRelance) -WorkingDirectory (Split-Path $exeSilencieux)
        Ok "Lanceur relance."
    } elseif ($lanceurTournait -and (Test-Path -LiteralPath $exeLanceurRelance)) {
        Start-Process -FilePath $exeLanceurRelance -WorkingDirectory (Split-Path $exeLanceurRelance)
        Ok "Lanceur relance."
    }

    Info "Mise a jour du skin Rainmeter..."
    $dossierRain = Join-Path $racine.FullName 'rainmeter'
    $skins = Join-Path ([Environment]::GetFolderPath('MyDocuments')) 'Rainmeter\Skins\ZiskbitPanel'
    if (Test-Path (Join-Path $dossierRain 'ZiskbitPanel.ini')) {
        New-Item -ItemType Directory -Force -Path $skins | Out-Null
        foreach ($f in @('ZiskbitPanel.ini', 'Launch.py', 'Camera.ps1', 'MidiAppareil.ps1')) {
            Copy-Item (Join-Path $dossierRain $f) (Join-Path $skins $f) -Force
        }
        $ancienLaunchVbs = Join-Path $skins 'Launch.vbs'
        if (Test-Path -LiteralPath $ancienLaunchVbs) {
            Remove-Item -LiteralPath $ancienLaunchVbs -Force -ErrorAction SilentlyContinue
        }
        if (Test-Path (Join-Path $dossierRain 'Meteo')) {
            New-Item -ItemType Directory -Force -Path (Join-Path $skins 'Meteo') | Out-Null
            Copy-Item (Join-Path $dossierRain 'Meteo\*') (Join-Path $skins 'Meteo\') -Recurse -Force
        }
        $rainmeter = 'C:\Program Files\Rainmeter\Rainmeter.exe'
        if (-not (Test-Path $rainmeter)) { $rainmeter = 'C:\Program Files (x86)\Rainmeter\Rainmeter.exe' }
        # Panneau Lanceur supprime (1.16.5) : ses options sont desormais des
        # icones sur la carte Lanceur du panneau principal.
        $lanceurSkin = Join-Path $skins 'Lanceur'
        if (Test-Path $lanceurSkin) {
            if (Test-Path $rainmeter) {
                Start-Process $rainmeter -ArgumentList '[!DeactivateConfig "ZiskbitPanel\Lanceur" "Lanceur.ini"]' -WindowStyle Hidden
                Start-Sleep -Seconds 1
            }
            Remove-Item $lanceurSkin -Recurse -Force
            Info "Panneau Lanceur retire : options directement sur la carte du panneau."
        }
        if (Test-Path $rainmeter) {
            # Les bangs passes en ligne de commande ne sont pas delivres
            # de facon fiable par Rainmeter : on le redemarre reellement.
            Stop-Process -Name 'Rainmeter' -Force -ErrorAction SilentlyContinue
            Start-Sleep -Seconds 2
            Start-Process $rainmeter
            Ok "Skin mis a jour dans $skins et Rainmeter redemarre."
        } else {
            Ok "Skin mis a jour dans $skins (Rainmeter introuvable : il se rafraichira au lancement)."
        }
    } else {
        Info "Dossier rainmeter absent de l'archive : skin non touche."
    }

    $ancienSkin = Join-Path ([Environment]::GetFolderPath('MyDocuments')) 'Rainmeter\Skins\FloppyNexusPanel'
    if (Test-Path $ancienSkin) {
        Remove-Item $ancienSkin -Recurse -Force
        Info "Ancien skin FloppyNexusPanel supprime."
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
Pause-Fin
