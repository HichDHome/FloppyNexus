# ============================================================
#  Lanceur de Disquettes (Ziskbit Launcher)
# ============================================================
#        Ouvrir le journal  /  Redemarrer  /  Quitter
#   - clic gauche sur la disquette : affiche le menu.
#   - double-clic sur la disquette : ouvre le journal.
#   - sur Windows 11, l'icone peut se cacher sous la fleche "^" :
#     fais-la glisser vers la barre pour la garder visible.
#
#  Le journal est ecrit dans : %TEMP%\ziskbit-launcher.log
# =====================================================================
param([switch]$Restart)

Add-Type -AssemblyName System.Windows.Forms
Add-Type -AssemblyName System.Drawing
# SetForegroundWindow : sans lui, le menu de l'icone s'affiche mais ne
# repond pas aux clics (Windows envoie les clics a la fenetre active).
Add-Type -Namespace Ziskbit -Name Native -MemberDefinition '[DllImport("user32.dll")] public static extern bool SetForegroundWindow(IntPtr hWnd);'

$script:quit = $false
$script:busy = $false
$script:status = "En veille"
$script:ram_usage = "0 Mo"
$script:lastTip = ""
# Version compilee (Ziskbit-Lanceur.exe) : $PSScriptRoot est vide, on deduit
# les chemins de l'executable lui-meme (place dans Ziskbit\lanceur).
$script:Compile = -not $PSScriptRoot
if ($script:Compile) {
    $cheminExe = [System.Diagnostics.Process]::GetCurrentProcess().MainModule.FileName
    $script:Dossier = Split-Path -Parent (Split-Path -Parent $cheminExe)
    $script:Chemin  = $cheminExe
} else {
    $script:Dossier = Split-Path -Parent $PSScriptRoot
    $script:Chemin  = $PSCommandPath
}

$script:Apps = Join-Path $script:Dossier 'apps'
$script:Chemin  = $PSCommandPath
$script:cameraWindow = $null
$script:cameraConfig = $null
$script:cameraRoot = $null
$script:cameraStarted = $false

$mutex = New-Object System.Threading.Mutex($false, "Local\ZiskbitLauncher")
$attente = 0
if ($Restart) { $attente = 15000 }
try { $obtenu = $mutex.WaitOne($attente) }
catch [System.Threading.AbandonedMutexException] { $obtenu = $true }
if (-not $obtenu) { exit }

$seen = @{}
$logFile = Join-Path $env:TEMP "ziskbit-launcher.log"

function Write-Log($msg) {
    $line = "{0:dd/MM/yyyy HH:mm:ss}  {1}" -f (Get-Date), $msg
    # Compile (Ziskbit-Lanceur.exe, -noConsole) : Write-Host serait affiche
    # dans une MessageBox par l'hote ps2exe (une boite par battement de coeur !).
    if (-not $script:Compile) { Write-Host $line }
    Add-Content -Path $logFile -Value $line
}

# Bulles de notification : activables/desactivables par service depuis le
# volet Configuration (%LOCALAPPDATA%\Ziskbit\notifications.json).
# Cle absente = active.
function Test-NotifService([string]$Service) {
    try {
        $fichier = Join-Path $env:LOCALAPPDATA 'Ziskbit\notifications.json'
        if (-not (Test-Path -LiteralPath $fichier)) { return $true }
        $cfg = Get-Content -LiteralPath $fichier -Raw -Encoding UTF8 | ConvertFrom-Json
        $valeur = $cfg.$Service
        if ($null -eq $valeur) { return $true }
        return [bool]$valeur
    } catch { return $true }
}

function Get-SignatureDossier {
    # Empreinte des fichiers du dossier Ziskbit (chemin, taille, date) : sert a
    # detecter une mise a jour (nouvelle copie du depot) au demarrage.
    param([string]$Chemin)
    $entrees = @()
    try {
        Get-ChildItem -LiteralPath $Chemin -Recurse -File -ErrorAction SilentlyContinue | ForEach-Object {
            $entrees += ('{0}|{1}|{2}' -f $_.FullName.Substring($Chemin.Length).TrimStart('\'), $_.Length, $_.LastWriteTimeUtc.Ticks)
        }
    } catch {}
    return @($entrees | Sort-Object)
}

function Log-NouvelleMaj {
    # Compare l'empreinte actuelle a celle du demarrage precedent et journalise
    # les fichiers ajoutes, modifies ou supprimes.
    $etatDir = Join-Path $env:LOCALAPPDATA 'Ziskbit'
    $etatFile = Join-Path $etatDir 'derniere-empreinte.txt'
    $actuelle = @(Get-SignatureDossier -Chemin $script:Dossier)
    $avant = @()
    try { $avant = @(Get-Content -LiteralPath $etatFile -ErrorAction Stop) } catch {}
    if ($avant.Count -gt 0) {
        $nouveau = @($actuelle | Where-Object { $avant -notcontains $_ })
        $disparu = @($avant | Where-Object { $actuelle -notcontains $_ })
        if ($nouveau.Count -gt 0 -or $disparu.Count -gt 0) {
            Write-Log ("NOUVELLE MISE A JOUR detectee : {0} fichier(s) ajoute(s)/modifie(s), {1} supprime(s)." -f $nouveau.Count, $disparu.Count)
            foreach ($n in ($nouveau | Select-Object -First 10)) { Write-Log ("  + {0}" -f (($n -split '\|')[0])) }
            foreach ($n in ($disparu | Select-Object -First 10)) { Write-Log ("  - {0}" -f (($n -split '\|')[0])) }
            if ($nouveau.Count -gt 10 -or $disparu.Count -gt 10) { Write-Log '  (liste tronquee aux 10 premiers)' }
        } else {
            Write-Log 'Aucune mise a jour depuis le demarrage precedent.'
        }
    }
    try {
        if (-not (Test-Path -LiteralPath $etatDir)) { New-Item -ItemType Directory -Path $etatDir -Force | Out-Null }
        $actuelle | Set-Content -LiteralPath $etatFile -Encoding UTF8
    } catch {}
}

function Update-Tip {
    try {
        $t = "Statut: {0} | RAM: {1}" -f $script:status, $script:ram_usage
        if ($t.Length -gt 63) { $t = $t.Substring(0, 63) }
        if ($t -ne $script:lastTip) {
            $notify.Text = $t
            $script:lastTip = $t
        }
    } catch {}
}

function Wait-Ms($ms) {
    $script:status = "En attente"
    Update-Tip
    
    $fin = (Get-Date).AddMilliseconds($ms)
    while ((Get-Date) -lt $fin -and -not $script:quit) {
        [System.Windows.Forms.Application]::DoEvents()
        Start-Sleep -Milliseconds 50
    }
}

function Get-CheminMigration($p) {
    # Compatibilite vieilles disquettes (avant la reorganisation des apps et
    # le renommage C:\Floppy -> C:\Ziskbit) : un ancien chemin dont le fichier
    # n'existe plus est remplace par son emplacement actuel, s'il existe.
    if ($p -notmatch '(?i)^[A-Za-z]:\\(Ziskbit|Floppy)\\') { return $null }
    $relatif = $p -replace '(?i)^[A-Za-z]:\\(Ziskbit|Floppy)\\', ''
    $fichier = Split-Path -Leaf $relatif
    foreach ($candidat in @((Join-Path 'C:\Ziskbit\apps' $fichier), (Join-Path 'C:\Ziskbit' $relatif))) {
        if (Test-Path -LiteralPath $candidat) { return $candidat }
    }
    return $null
}

function Resolve-ZiskbitPath($p, $root) {
    if ([System.IO.Path]::IsPathRooted($p)) {
        if (-not (Test-Path -LiteralPath $p)) {
            $nouveau = Get-CheminMigration $p
            if ($nouveau) {
                Write-Log "  -> ancien chemin $p remplace par $nouveau"
                return $nouveau
            }
        }
        return $p
    }
    return (Join-Path $root $p)
}

function Repair-Arguments($arguments) {
    # Compatibilite vieilles disquettes : remplace C:\Ziskbit\xxx ou
    # C:\Floppy\xxx par l'emplacement actuel quand l'ancien fichier n'existe plus.
    if (-not $arguments) { return $arguments }
    return [regex]::Replace($arguments, '(?i)[A-Za-z]:\\(?:Ziskbit|Floppy)\\[^"\s]+', {
        param($m)
        if (Test-Path -LiteralPath $m.Value) { return $m.Value }
        $nouveau = Get-CheminMigration $m.Value
        if ($nouveau) { return $nouveau }
        return $m.Value
    })
}

function Start-Exe($exe, $arguments) {
    $arguments = Repair-Arguments $arguments
    $params = @{ FilePath = $exe; WorkingDirectory = (Split-Path $exe) }
    if ($arguments) { $params.ArgumentList = $arguments }
    Start-Process @params
}

function Quote-WindowsArgument {
    param([Parameter(Mandatory=$true)][string]$Value)
    $builder = New-Object System.Text.StringBuilder
    [void]$builder.Append([char]34)
    $slashes = 0
    foreach ($ch in $Value.ToCharArray()) {
        if ($ch -eq [char]92) { $slashes++; continue }
        if ($ch -eq [char]34) {
            if ($slashes -gt 0) { [void]$builder.Append([string]::new([char]92, (2 * $slashes) + 1)) }
            else { [void]$builder.Append([char]92) }
            [void]$builder.Append([char]34)
        } else {
            if ($slashes -gt 0) { [void]$builder.Append([string]::new([char]92, $slashes)) }
            [void]$builder.Append($ch)
        }
        $slashes = 0
    }
    if ($slashes -gt 0) { [void]$builder.Append([string]::new([char]92, 2 * $slashes)) }
    [void]$builder.Append([char]34)
    return $builder.ToString()
}

function Start-CameraVlc {
    param([Parameter(Mandatory=$true)][string]$VlcPath, [Parameter(Mandatory=$true)][string]$StreamUrl)

    $arguments = New-Object 'System.Collections.Generic.List[string]'
    $arguments.Add('--one-instance')
    $credentialPath = Join-Path $env:APPDATA 'ZiskbitLauncher\camera-credentials.xml'
    if (Test-Path -LiteralPath $credentialPath) {
        try {
            $credential = Import-Clixml -Path $credentialPath -ErrorAction Stop
            if ($credential -isnot [System.Management.Automation.PSCredential]) {
                throw 'Le fichier ne contient pas un objet PSCredential.'
            }
            $arguments.Add('--rtsp-user')
            $arguments.Add($credential.UserName)
            $arguments.Add('--rtsp-pwd')
            $arguments.Add($credential.GetNetworkCredential().Password)
        } catch {
            throw "Identifiants caméra illisibles. Relance enregistrer-identifiants-camera.ps1. Détail : $($_.Exception.Message)"
        }
    }
    $arguments.Add($StreamUrl)

    $quotedArguments = @($arguments | ForEach-Object { Quote-WindowsArgument $_ }) -join ' '
    $startInfo = New-Object System.Diagnostics.ProcessStartInfo
    $startInfo.FileName = $VlcPath
    $startInfo.WorkingDirectory = Split-Path -Parent $VlcPath
    $startInfo.Arguments = $quotedArguments
    $startInfo.UseShellExecute = $false
    $startInfo.WindowStyle = [System.Diagnostics.ProcessWindowStyle]::Normal
    [System.Diagnostics.Process]::Start($startInfo) | Out-Null
}

function Read-NfcConfig {
    # Lit nfc.json du dossier ; renvoie une hashtable ou $null.
    $nfcPath = Join-Path $script:Apps 'nfc.json'
    if (-not (Test-Path -LiteralPath $nfcPath)) { return $null }
    try { $cfg = Get-Content -LiteralPath $nfcPath -Raw | ConvertFrom-Json } catch { return $null }
    $port = 48721
    if ($cfg.port) { $port = [int]$cfg.port }
    return @{ Port = $port; Token = [string]$cfg.token }
}

function Test-Tkinter($pythonExe) {
    # Vrai si ce python sait importer tkinter (indispensable aux interfaces).
    $log = Join-Path $env:TEMP 'ziskbit-tk-test.log'
    try {
        $p = Start-Process -FilePath $pythonExe -ArgumentList '-c "import tkinter"' `
            -WindowStyle Hidden -PassThru -RedirectStandardError $log
        if (-not $p.WaitForExit(8000)) { try { $p.Kill() } catch {}; return $false }
        return ($p.ExitCode -eq 0)
    } catch { return $false }
}

function Get-PythonW {
    # Chemin de pythonw.exe : runtime embarque de l'installeur, Python
    # installe, puis le PATH. Le runtime embarque des premieres versions
    # n'avait pas tkinter : on ne le garde que s'il sait ouvrir une GUI,
    # sinon on descend a la candidate suivante. Resultat mis en cache.
    if ($script:pythonwCache) { return $script:pythonwCache }
    $candidats = @(
        (Join-Path $script:Dossier 'runtime\Python\pythonw.exe'),
        (Join-Path $env:LOCALAPPDATA 'Programs\Python\Python312\pythonw.exe')
    )
    $commande = Get-Command 'pythonw.exe' -ErrorAction SilentlyContinue | Select-Object -First 1
    if ($commande) { $candidats += $commande.Source }
    $sansTk = $null
    foreach ($c in $candidats) {
        if (-not ($c -and (Test-Path -LiteralPath $c))) { continue }
        if (Test-Tkinter $c) { $script:pythonwCache = $c; return $c }
        if (-not $sansTk) { $sansTk = $c }
    }
    $script:pythonwCache = $sansTk
    return $sansTk
}

function Start-ZiskbitGui {
    # Lance une interface (pythonw). pythonw n'affiche pas les erreurs :
    # si le processus sort dans les 2,5 s, on montre pourquoi au lieu de
    # laisser un clic sans effet.
    param([string]$Fichier, [string]$Titre)
    $pythonw = Get-PythonW
    if (-not $pythonw) { throw 'pythonw.exe est introuvable.' }
    Write-Log ("Ouverture du volet {0} ({1})..." -f $Titre, [IO.Path]::GetFileName($Fichier))
    $nom = [IO.Path]::GetFileNameWithoutExtension($Fichier)
    $errLog = Join-Path $env:TEMP ("ziskbit-gui-{0}.log" -f $nom)
    $proc = Start-Process -FilePath $pythonw -ArgumentList ('"{0}"' -f $Fichier) `
        -WorkingDirectory $script:Dossier -PassThru -WindowStyle Hidden `
        -RedirectStandardError $errLog
    $surveil = New-Object System.Windows.Forms.Timer
    $surveil.Interval = 2500
    # Les variables locales ne sont pas capturees par le handler : tout
    # passe par $sender.Tag.
    $surveil.Tag = @{ Proc = $proc; ErrLog = $errLog; Titre = $Titre }
    $surveil.Add_Tick({
        param($sender, $e)
        try {
            $info = $sender.Tag
            $sender.Stop()
            if ($info.Proc.HasExited) {
                $detail = (Get-Content -LiteralPath $info.ErrLog -ErrorAction SilentlyContinue |
                    Select-Object -First 6) -join "`r`n"
                Write-Log ("  -> ERREUR {0} : ferme des l'ouverture (code {1})" -f $info.Titre, $info.Proc.ExitCode)
                if ($detail) { Write-Log $detail }
                [System.Windows.Forms.MessageBox]::Show(
                    ("{0} n'a pas pu s'ouvrir.`r`n`r`n{1}" -f $info.Titre, $detail), $info.Titre,
                    'OK', 'Error') | Out-Null
            } else {
                Write-Log ("{0} ouvert" -f $info.Titre)
            }
        } catch {}
    })
    $surveil.Start()
}

function Test-PortLocal($port) {
    # Vrai si un serveur repond deja sur ce port local.
    $client = New-Object System.Net.Sockets.TcpClient
    $ok = $false
    try {
        $async = $client.BeginConnect('127.0.0.1', $port, $null, $null)
        $ok = $async.AsyncWaitHandle.WaitOne(400) -and $client.Connected
    } catch { $ok = $false } finally { $client.Close() }
    return $ok
}

function Start-NfcServeur {
    # Demarre le service NFC sans fenetre, si ce n'est pas deja fait.
    # Passe par le processus fusionne ziskbit-services.py (un seul
    # interpreteur pour stockage + NFC + MIDI + camera).
    if (Test-PortLocal 48721) { return }
    $cfg = Read-NfcConfig
    $port = if ($cfg) { $cfg.Port } else { 48721 }
    if (Test-PortLocal $port) { return }
    $pythonw = Get-PythonW
    if (-not $pythonw) { throw 'pythonw.exe est introuvable.' }
    Start-Process -FilePath $pythonw -ArgumentList ('"{0}" nfc' -f (Join-Path $script:Apps 'ziskbit-services.py')) -WorkingDirectory $script:Apps
}

# --- Contrôle du service C411 local ---
$script:c411ConfigPath = Join-Path $env:LOCALAPPDATA 'Ziskbit\c411-service.json'
$script:c411ServicePath = Join-Path $script:Apps 'c411-service.py'
$script:c411ServiceLog = Join-Path $env:TEMP 'ziskbit-c411-service.log'
function Get-C411Config {
 if (-not (Test-Path -LiteralPath $script:c411ConfigPath)) { throw "C411 n'est pas configuré. Utilise Configurer C411." }
 $cfg = Get-Content -LiteralPath $script:c411ConfigPath -Raw | ConvertFrom-Json
 if (-not $cfg.token -or -not $cfg.port) { throw "Configuration du service C411 invalide." }
 return $cfg
}
function Get-C411Status {
 $cfg = Get-C411Config
 try { return Invoke-RestMethod -Uri ("http://127.0.0.1:{0}/status" -f $cfg.port) -TimeoutSec 2 } catch { return $null }
}
function Invoke-C411Action {
 param([Parameter(Mandatory=$true)][string]$Action)
 $cfg = Get-C411Config
 $headers = @{ 'X-Ziskbit-Token' = [string]$cfg.token }
 return Invoke-RestMethod -Method Post -Uri ("http://127.0.0.1:{0}/action/{1}" -f $cfg.port, $Action) -Headers $headers -TimeoutSec 5
}
function Start-C411Service {
 $cfg = Get-C411Config
 $existing = Get-C411Status
 if ($existing) { Write-Log "C411 est déjà démarré (état : $($existing.state))."; return }
 if (-not (Test-Path -LiteralPath $script:c411ServicePath)) { throw "Module de service introuvable : $script:c411ServicePath" }
 $root = [string]$cfg.install_dir
 if (-not (Test-Path -LiteralPath (Join-Path $root 'c411_autodl.py'))) { throw "Installation c411-autodl introuvable : $root" }
 $python = @((Join-Path $root 'runtime\Python\python.exe'), (Join-Path $env:LOCALAPPDATA 'Programs\Python\Python312\python.exe')) | Where-Object { Test-Path -LiteralPath $_ } | Select-Object -First 1
 if (-not $python) { $cmd = Get-Command 'python.exe' -ErrorAction SilentlyContinue | Select-Object -First 1; if ($cmd) { $python = $cmd.Source } }
 if (-not $python) { throw "Python 3.12 est introuvable. Vérifie son installation." }
 Start-Process -FilePath $python -ArgumentList ('"{0}"' -f $script:c411ServicePath) -WorkingDirectory $script:Dossier -WindowStyle Hidden | Out-Null
 $ready = $false
 for ($i = 0; $i -lt 15; $i++) { Start-Sleep -Milliseconds 500; if (Get-C411Status) { $ready = $true; break } }
 if (-not $ready) { throw "Le service C411 ne répond pas. Consulte le journal : $script:c411ServiceLog" }
 Write-Log "Service C411 démarré."
}
function Stop-C411Service {
 $status = Get-C411Status
 if (-not $status) { Write-Log "Service C411 déjà arrêté."; return }
 [void](Invoke-C411Action -Action 'arret')
 for ($i = 0; $i -lt 20; $i++) {
  Start-Sleep -Milliseconds 500
  if (-not (Get-C411Status)) { Write-Log "Service C411 arrêté."; return }
 }
 throw "Le service C411 ne s’est pas arrêté dans le délai prévu."
}
function Show-C411Error {
 param([string]$Action, [string]$Message)
 Write-Log "ERREUR C411 ($Action) : $Message"
 [System.Windows.Forms.MessageBox]::Show($Message, 'Ziskbit - C411', 'OK', 'Error') | Out-Null
}
# --- Scan des disques amovibles, hors fil d'interface ---
# Get-CimInstance peut bloquer plus d'une seconde : sur le fil d'interface,
# il gelait l'icone (clics ignores). Le resultat est stocke dans
# $script:scan.Drives et lu par Check-Floppies au tick suivant.
$script:scan = [hashtable]::Synchronized(@{ Busy = $false; Drives = $null })
$script:scanRunspace = [runspacefactory]::CreateRunspace()
$script:scanRunspace.Open()
$script:scanPs = $null
$script:scanJob = $null

function Start-ScanDrives {
    if ($script:scan.Busy) { return }
    if ($script:scanPs) {
        try { $script:scanPs.EndInvoke($script:scanJob) } catch {}
        $script:scanPs.Dispose()
        $script:scanPs = $null
    }
    $script:scan.Busy = $true
    $ps = [powershell]::Create()
    $ps.Runspace = $script:scanRunspace
    [void]$ps.AddScript({
        param($etat)
        try {
            # Detection rapide d'un changement : deux requetes legeres (disques
            # physiques + lecteurs logiques). Si rien n'a bouge depuis le
            # dernier scan, on reutilise le resultat complet sans refaire les
            # requetes d'association (lourdes) : la reaction a une insertion
            # reste rapide sans consommer CPU en veille.
            $empreinte = (@(Get-CimInstance Win32_DiskDrive | ForEach-Object { $_.DeviceID }) -join ';')                 + '##' + (@(Get-CimInstance Win32_LogicalDisk | ForEach-Object { "{0}|{1}" -f $_.DeviceID, $_.Size }) -join ';')
            if ($empreinte -eq $etat.Thumb -and $etat.Drives) { $etat.Busy = $false; return }
            $etat.Thumb = $empreinte

            # Disques amovibles + cles USB declarees comme disques fixes
            # (nombreuses cles USB 3.0 et SSD externes) : on relie les lecteurs
            # logiques aux disques physiques d'interface USB via les partitions.
            $lecteurs = @(Get-CimInstance Win32_LogicalDisk -Filter "DriveType=2")
            $disquesUsb = @(Get-CimInstance Win32_DiskDrive | Where-Object {
                $_.InterfaceType -eq 'USB' -or ($_.MediaType -and $_.MediaType -match 'Removable|External')
            })
            if ($disquesUsb.Count) {
                $partitions = @(Get-CimInstance Win32_DiskDriveToDiskPartition)
                $liaisons = @(Get-CimInstance Win32_LogicalDiskToPartition)
                $lettresUsb = @()
                foreach ($d in $disquesUsb) {
                    $idDisque = [regex]::Escape($d.DeviceID)
                    foreach ($p in ($partitions | Where-Object { $_.Antecedent -match $idDisque })) {
                        $idPart = [regex]::Escape($p.Dependent)
                        foreach ($l in ($liaisons | Where-Object { $_.Antecedent -match $idPart })) {
                            $lettre = [regex]::Match($l.Dependent, '"([A-Z]:)"').Groups[1].Value
                            if ($lettre) { $lettresUsb += $lettre }
                        }
                    }
                }
                $deja = @($lecteurs | ForEach-Object { $_.DeviceID })
                $supplement = @(Get-CimInstance Win32_LogicalDisk | Where-Object {
                    ($lettresUsb -contains $_.DeviceID) -and ($deja -notcontains $_.DeviceID)
                })
                $lecteurs = @($lecteurs) + $supplement
            }
            $etat.Drives = @($lecteurs | Where-Object { $_.Size } | ForEach-Object {
                    [pscustomobject]@{ Device = $_.DeviceID; Serial = [string]$_.VolumeSerialNumber; VolumeName = [string]$_.VolumeName }
                })
        } catch { $etat.Drives = @() }
        $etat.Busy = $false
    }).AddArgument($script:scan)
    $script:scanJob = $ps.BeginInvoke()
    $script:scanPs = $ps
}

function Get-CfgSignature($cfg) {
    ($cfg.GetEnumerator() | Sort-Object Name | ForEach-Object {
        $valeur = $_.Value
        # Le chemin de pythonw.exe depend de la machine (runtime embarque de
        # l'installeur ou Python installe) : une mise a jour qui le remplace ne
        # doit pas rendre une disquette connue meconnaissable.
        if ($_.Name -eq 'path' -and $valeur -match '(?i)pythonw(\.exe)?"?\s*$') { $valeur = 'PYTHONW' }
        "$($_.Name)=$valeur"
    }) -join "`n"
}

function Get-NomPropre($brut, $serial) {
    # Nom de dossier utilisable : minuscules, sans accents ni espaces ;
    # repli "disquette-<serie>" si rien d'exploitable.
    if (-not $brut) { $brut = "disquette-$serial" }
    $brut = $brut.ToLower()
    $brut = $brut -replace '[\u00e0\u00e1\u00e2\u00e3\u00e4]', 'a' -replace '[\u00e9\u00e8\u00ea\u00eb]', 'e' `
                   -replace '[\u00ee\u00ef]', 'i' -replace '[\u00f4\u00f6]', 'o' `
                   -replace '[\u00f9\u00fb\u00fc]', 'u' -replace '\u00e7', 'c'
    $nom = ($brut -replace '[^a-z0-9]+', '-').Trim('-')
    if (-not $nom) { $nom = "disquette-$serial" }
    return $nom
}

function Get-NomDisquette($cfg, $volume, $serial) {
    # Nom de dossier : champ name=/titre=/title=/label=/nom= du cfg, sinon
    # etiquette de la cle, sinon "disquette-<serie>".
    $brut = @($cfg.name, $cfg.titre, $cfg.title, $cfg.label, $cfg.nom, $volume) | Where-Object { $_ } | Select-Object -First 1
    return Get-NomPropre $brut $serial
}

function Demander-NomDisquette($suggestion, $serial) {
    # Boite de dialogue a l'enregistrement d'une nouvelle disquette : le nom
    # sert de sous-dossier, d'action NFC et de QR code. Annuler ou champ vide
    # garde le nom propose par defaut (cfg, etiquette de cle ou serie).
    $nom = $suggestion
    try {
        Add-Type -AssemblyName System.Windows.Forms -ErrorAction Stop
        Add-Type -AssemblyName System.Drawing -ErrorAction Stop
        $form = New-Object System.Windows.Forms.Form
        $form.Text = 'Ziskbit - nouvelle disquette'
        $form.Size = New-Object System.Drawing.Size(510, 210)
        $form.FormBorderStyle = 'FixedDialog'
        $form.StartPosition = 'CenterScreen'
        $form.TopMost = $true
        $form.MaximizeBox = $false
        $form.MinimizeBox = $false

        $texte = New-Object System.Windows.Forms.Label
        $texte.Text = "Nouvelle disquette detectee ! Son nom sert de sous-dossier, de tag NFC et de QR code."
        $texte.Location = New-Object System.Drawing.Point(14, 14)
        $texte.Size = New-Object System.Drawing.Size(470, 36)
        $form.Controls.Add($texte)

        $champ = New-Object System.Windows.Forms.TextBox
        $champ.Text = $suggestion
        $champ.Location = New-Object System.Drawing.Point(14, 62)
        $champ.Size = New-Object System.Drawing.Size(300, 26)
        $form.Controls.Add($champ)

        $boutonOk = New-Object System.Windows.Forms.Button
        $boutonOk.Text = 'Enregistrer'
        $boutonOk.DialogResult = [System.Windows.Forms.DialogResult]::OK
        $boutonOk.Location = New-Object System.Drawing.Point(330, 60)
        $boutonOk.Size = New-Object System.Drawing.Size(150, 30)
        $form.Controls.Add($boutonOk)

        $note = New-Object System.Windows.Forms.Label
        $note.Text = "Annuler : garde le nom propose. Minuscules, chiffres et tirets."
        $note.Location = New-Object System.Drawing.Point(14, 106)
        $note.Size = New-Object System.Drawing.Size(310, 40)
        $form.Controls.Add($note)

        $boutonAnnuler = New-Object System.Windows.Forms.Button
        $boutonAnnuler.Text = 'Annuler'
        $boutonAnnuler.DialogResult = [System.Windows.Forms.DialogResult]::Cancel
        $boutonAnnuler.Location = New-Object System.Drawing.Point(330, 104)
        $boutonAnnuler.Size = New-Object System.Drawing.Size(150, 30)
        $form.Controls.Add($boutonAnnuler)

        $form.AcceptButton = $boutonOk
        $form.CancelButton = $boutonAnnuler
        if ($form.ShowDialog() -eq [System.Windows.Forms.DialogResult]::OK) {
            $nom = Get-NomPropre $champ.Text $serial
        }
        $form.Dispose()
    } catch {
        Write-Log "  -> boite de nommage indisponible : $($_.Exception.Message)"
    }
    return $nom
}

function Enregistrer-NouvelleDisquette {
    # Une cle USB vient de presenter un launch.cfg : s'il ne correspond a
    # aucune disquette connue, on conserve une copie dans disquettes\<nom>\
    # et on genere son action NFC + QR code (nfc-generateur.py, sans interface).
    param([string]$CheminCfg, [hashtable]$Cfg, [string]$Device, [string]$Serial, [string]$Volume)

    if (-not $Cfg -or $Cfg.Count -eq 0) { return }
    $dossierDisquettes = Join-Path $script:Dossier 'disquettes'
    $signature = Get-CfgSignature $Cfg
    foreach ($dossier in @(Get-ChildItem -LiteralPath $dossierDisquettes -Directory -ErrorAction SilentlyContinue)) {
        $cfgExistant = Join-Path $dossier.FullName 'launch.cfg'
        if (-not (Test-Path -LiteralPath $cfgExistant)) { continue }
        $cfgLu = @{}
        Get-Content -LiteralPath $cfgExistant | ForEach-Object {
            if ($_ -match '^\s*(\w+)\s*=\s*(.+?)\s*$') { $cfgLu[$matches[1].ToLower()] = ($matches[2] -replace '\s+#.*$', '').Trim() }
        }
        if ((Get-CfgSignature $cfgLu) -eq $signature) {
            Write-Log "  -> disquette deja connue : $($dossier.Name)"
            return
        }
    }

    $nom = Get-NomDisquette $Cfg $Volume $Serial
    $nom = Demander-NomDisquette $nom $Serial
    Write-Log "  -> nom de la nouvelle disquette : $nom"
    $cible = Join-Path $dossierDisquettes $nom
    $i = 2
    while (Test-Path -LiteralPath $cible) { $cible = Join-Path $dossierDisquettes "$nom-$i"; $i++ }
    $nom = Split-Path -Leaf $cible
    New-Item -ItemType Directory -Force -Path $cible | Out-Null
    Copy-Item -LiteralPath $CheminCfg -Destination (Join-Path $cible 'launch.cfg') -Force
    Write-Log "  -> nouvelle disquette enregistree : $cible"

    if ($notify -and (Test-NotifService 'lanceur')) {
        try {
            $notify.BalloonTipTitle = 'Ziskbit - Disquette enregistree'
            $notify.BalloonTipText = "$nom : launch.cfg conserve + tag NFC / QR code generes."
            $notify.ShowBalloonTip(4000)
        } catch {}
    }

    $pythonw = Get-PythonW
    $gen = Join-Path $script:Apps 'nfc-generateur.py'
    if ($pythonw -and (Test-Path -LiteralPath $gen)) {
        Start-Process -FilePath $pythonw -WindowStyle Hidden `
            -ArgumentList ('"{0}" --enregistrer-disquette "{1}" --cfg "{2}" --racine "{3}"' -f $gen, $nom, $CheminCfg, $Device)
    } else {
        Write-Log "  -> pythonw ou nfc-generateur.py introuvable : NFC/QR non generes pour $nom"
    }
}

function Check-Floppies {

    if ($script:quit) { return }

    $script:status = "En veille"
    Update-Tip

    # Le scan WMI tourne hors du fil d'interface (Start-ScanDrives) : ici on
    # ne lit que le dernier instantane, jamais un appel bloquant.
    if ($null -eq $script:scan.Drives) { return }
    $drives  = @($script:scan.Drives)
    $present = @($drives | ForEach-Object { "$($_.Device)|$($_.Serial)" })

    foreach ($k in @($seen.Keys)) {
        if ($k -notin $present) {
            $seen.Remove($k)
            Write-Log "Disquette retiree ($k)"
        }
    }

    foreach ($d in $drives) {
        $key = "$($d.Device)|$($d.Serial)"
        if ($seen.ContainsKey($key)) { continue }
        $seen[$key] = $true
        Write-Log "Disquette detectee dans $($d.Device)"

        $root    = "$($d.Device)\"
        
        # --- Recherche de launch.cfg: d'abord dans la racine, puis dans "CAM IP" ---
        $cfgPath = Join-Path $root "launch.cfg"
        if (-not (Test-Path $cfgPath)) {
            $camIpPath = Join-Path $root "CAM IP\launch.cfg"
            if (Test-Path $camIpPath) {
                $cfgPath = $camIpPath
                Write-Log "  -> launch.cfg trouvé dans CAM IP/$($d.DeviceID)"
            } else {
                Write-Log "  -> pas de launch.cfg a la racine ni dans CAM IP (verifie qu'il ne s'appelle pas launch.cfg.txt)"
                continue
            }
        }

        try {
            # Lecture de launch.cfg
            $cfg = @{}
            Get-Content $cfgPath | ForEach-Object {
                if ($_ -match '^\s*(\w+)\s*=\s*(.+?)\s*$') {
                    # Ignore un commentaire "# ..." en fin de ligne.
                    $cfg[$matches[1].ToLower()] = ($matches[2] -replace '\s+#.*$', '').Trim()
                }
            }

            # Vieilles disquettes d'avant le renommage : un launch.cfg qui vise
            # encore C:\Floppy\... est corrige directement sur la cle, pour ne
            # plus retomber sur l'erreur « Impossible de trouver le fichier
            # script » a chaque insertion.
            try {
                $brut = Get-Content -LiteralPath $cfgPath -Raw -Encoding UTF8
                $corrige = $brut
                foreach ($racineAncienne in @('C:\Ziskbit', 'C:\Floppy')) {
                    foreach ($fichier in @('lampe.py', 'ecrans.vbs', 'musique.vbs', 'photos.vbs')) {
                        $corrige = $corrige -replace [regex]::Escape("$racineAncienne\$fichier"), "C:\Ziskbit\apps\$fichier"
                    }
                }
                $corrige = $corrige -replace [regex]::Escape('C:\Floppy\'), 'C:\Ziskbit\'

                # Migration VBScript (deprecie par Microsoft, desactive par
                # defaut dans une future version de Windows) : un launch.cfg
                # qui lance encore un .vbs via wscript.exe est reecrit vers
                # lance-silencieux.exe + le script direct (.ps1/.py).
                $corrige = $corrige -replace '(?im)^path\s*=.*wscript\.exe.*$', 'path=C:\Ziskbit\lanceur\lance-silencieux.exe'
                $corrige = $corrige -replace '(?i)ecrans\.vbs"', 'ecrans.ps1" -Action toggle'
                $corrige = $corrige -replace '(?i)musique\.vbs"', 'musique.ps1"'
                $corrige = $corrige -replace '(?i)photos\.vbs"', 'photos.py"'
                if ($corrige -ne $brut -and ($brut -match '(?i)C:\\Floppy' -or $brut -match '(?i)\.vbs|wscript')) {
                    Set-Content -LiteralPath $cfgPath -Value $corrige -Encoding UTF8 -NoNewline
                    Write-Log '  -> launch.cfg de la disquette corrige : anciens chemins C:\Floppy / .vbs migres vers lance-silencieux.exe'
                    $cfg = @{}
                    Get-Content $cfgPath | ForEach-Object {
                        if ($_ -match '^\s*(\w+)\s*=\s*(.+?)\s*$') {
                            $cfg[$matches[1].ToLower()] = ($matches[2] -replace '\s+#.*$', '').Trim()
                        }
                    }
                }
            } catch { Write-Log "  -> correction du launch.cfg impossible : $($_.Exception.Message)" }

            # Type de disquette : "steam", "xbox", "url", "ipcamera" ou "exe" (par défaut)
            $type = if ($cfg.type) { $cfg.type.ToLower() } else { 'exe' }

            # --- launch.cfg inconnu ? conserve une copie + genere NFC/QR ---
            try {
                Enregistrer-NouvelleDisquette -CheminCfg $cfgPath -Cfg $cfg -Device $d.Device -Serial $d.Serial -Volume $d.VolumeName
            } catch { Write-Log "  -> enregistrement disquette : $($_.Exception.Message)" }

            if ($notify -and (Test-NotifService 'lanceur')) {
                try {
                    $libelle = if ($d.VolumeName) { $d.VolumeName } else { $d.Device }
                    $notify.BalloonTipTitle = 'Ziskbit - Disquette'
                    $notify.BalloonTipText = "Disquette « $libelle » insérée : lancement du mode $type."
                    $notify.ShowBalloonTip(3000)
                } catch {}
            }

            # ===========================================================
            #  MODE STEAM : launch.cfg contient  type=steam  et  appid=...
            # ===========================================================
            if ($type -eq 'steam') {
                $id = $cfg.appid
                if ($id -notmatch '^\d+$') { Write-Log "  -> appid manquant ou invalide dans launch.cfg"; continue }

                $installed = (Get-ItemProperty "HKCU:\Software\Valve\Steam\Apps\$id" -ErrorAction SilentlyContinue).Installed -eq 1

                if ($installed) {
                    Start-Process "steam://run/$id"
                    Write-Log "  -> jeu Steam $id lance"
                } else {
                    if ($cfg.page -eq 'store') {
                        Start-Process "steam://store/$id"
                        Write-Log "  -> jeu Steam $id non installe, ouverture de la page boutique"
                    } else {
                        Start-Process "steam://nav/games/details/$id"
                        Write-Log "  -> jeu Steam $id non installe, ouverture de la page bibliotheque"
                    }
                }
                continue
            }

            # ===========================================================
            #  MODE XBOX : launch.cfg contient  type=xbox
            # ===========================================================
            if ($type -eq 'xbox') {
                $aumid = $cfg.aumid
                if (-not $aumid -and $cfg.name) {
                    $match = Get-StartApps | Where-Object { $_.Name -like "*$($cfg.name)*" -and $_.AppID -match '!' } | Select-Object -First 1
                    if ($match) { $aumid = $match.AppID }
                }

                $installed = $false
                if ($aumid -match '^[\w.\-]+![\w.\-]+$') {
                    $family = $aumid.Split('!')[0]
                    try {
                        # -PackageFamilyName n'existe pas dans toutes les
                        # versions du module Appx : filtre sur la propriété,
                        # qui, elle, est toujours présente.
                        $installed = [bool](Get-AppxPackage -ErrorAction Stop | Where-Object { $_.PackageFamilyName -eq $family })
                    } catch {
                        # Module Appx absent : présence via le menu Démarrer.
                        $installed = [bool](Get-StartApps | Where-Object { $_.AppID -eq $aumid })
                    }
                }

                if ($installed) {
                    Start-Process "explorer.exe" -ArgumentList "shell:AppsFolder\$aumid"
                    Write-Log "  -> jeu Xbox lance ($aumid)"
                } elseif ($cfg.productid -match '^[A-Za-z0-9]{12}$') {
                    if ($cfg.page -eq 'store') {
                        Start-Process "ms-windows-store://pdp/?productid=$($cfg.productid)"
                        Write-Log "  -> jeu Xbox non installe, ouverture de sa page Microsoft Store"
                    } else {
                        Start-Process "msxbox://game/?productId=$($cfg.productid)"
                        Write-Log "  -> jeu Xbox non installe, ouverture de sa page dans l'application Xbox"
                    }
                } elseif ($cfg.name) {
                    Start-Process ("ms-windows-store://search/?query=" + [uri]::EscapeDataString($cfg.name))
                    Write-Log "  -> jeu Xbox non installe, recherche dans le Store"
                } else {
                    Write-Log "  -> launch.cfg incomplet : ajoute name= ou aumid="
                }
                continue
            }

            # ===========================================================
            #  MODE LIEN : launch.cfg contient  type=url  et  url=...
            # ===========================================================
            if ($type -eq 'url') {
                if ($cfg.url -notmatch '^[A-Za-z][A-Za-z0-9+.\-]*://') { Write-Log "  -> url manquante ou invalide dans launch.cfg"; continue }

                if ($cfg.launcher -and $cfg.launcher_process) {
                    $names   = $cfg.launcher_process -split '\s*,\s*'
                    $running = Get-Process -Name $names -ErrorAction SilentlyContinue

                    if ($running) { Write-Log "  -> lanceur deja lance" }
                    else {
                        $lp = Resolve-ZiskbitPath $cfg.launcher $root
                        if (Test-Path $lp) {
                            Start-Process $lp
                            $t = 0
                            while ($t -lt 60 -and -not $script:quit -and -not (Get-Process -Name $names -ErrorAction SilentlyContinue)) {
                                Wait-Ms 1000; $t++
                            }
                            $w = 20
                            if ($cfg.wait -match '^\d+$') { $w = [int]$cfg.wait }
                            Wait-Ms ($w * 1000)
                        } else { Write-Log "  -> lanceur introuvable : $lp" }
                    }
                }

                if ($script:quit) { Write-Log "  -> arret demande, lien non ouvert"; continue }
                Start-Process $cfg.url; Write-Log "  -> lien ouvert : $($cfg.url)"
                continue
            }

            # ===========================================================
            #  MODE IPCAMERA : launch.cfg contient  type=ipcamera
            #    path=C:\chemin\programme.exe
            #    window_title=IP Camera (optionnel)
            #    width=800 (optionnel, défaut 800)
            #    height=600 (optionnel, défaut 600)
            # ===========================================================
            if ($type -eq 'ipcamera') {
                $cameraFunctions = Join-Path $script:Apps 'ipcamera_funcs.ps1'
                if (-not (Test-Path -LiteralPath $cameraFunctions)) {
                    throw "Fonctions IP camera introuvables : $cameraFunctions"
                }
                . $cameraFunctions

                $title = if ($cfg.window_title) { $cfg.window_title } else { 'IP Camera' }
                $width = 800; if ($cfg.width -match '^\d+$') { $width = [int]$cfg.width }
                $height = 600; if ($cfg.height -match '^\d+$') { $height = [int]$cfg.height }
                if ($width -lt 320) { $width = 320 }
                if ($height -lt 192) { $height = 192 }

                # app= est facultatif : sans lui, le flux RTSP est transmis a VLC.
                if ($cfg.app) {
                    $cameraApp = Resolve-ZiskbitPath $cfg.app $root
                    if (-not (Test-Path -LiteralPath $cameraApp -PathType Leaf)) {
                        throw "Application caméra introuvable : $cameraApp"
                    }
                    if ([System.IO.Path]::GetExtension($cameraApp) -ne '.exe') {
                        throw "app= doit pointer vers un exécutable Windows (.exe) : $cameraApp"
                    }
                    $startParams = @{ FilePath = $cameraApp; WorkingDirectory = (Split-Path -Parent $cameraApp) }
                    if ($cfg.args) { $startParams.ArgumentList = $cfg.args }
                    Start-Process @startParams
                }

                elseif ($cfg.stream_url) {
                    if ($cfg.stream_url -notmatch '^rtsps?://[^\s]+$') {
                        throw 'stream_url invalide : indique une adresse RTSP complète.'
                    }
                    $vlc = Get-Command 'vlc.exe' -ErrorAction SilentlyContinue | Select-Object -First 1
                    $vlcPath = if ($vlc) { $vlc.Source } else { $null }
                    if (-not $vlcPath) {
                        $vlcCandidates = @(
                            (Join-Path $env:ProgramFiles 'VideoLAN\VLC\vlc.exe'),
                            (Join-Path ${env:ProgramFiles(x86)} 'VideoLAN\VLC\vlc.exe')
                        )
                        $vlcPath = $vlcCandidates | Where-Object { Test-Path -LiteralPath $_ } | Select-Object -First 1
                    }
                    if (-not $vlcPath) { throw 'VLC est introuvable. Ajoute app=chemin\vers\vlc.exe dans launch.cfg.' }
                    Start-CameraVlc -VlcPath $vlcPath -StreamUrl $cfg.stream_url
                }
                $script:cameraConfig = @{ Title = $title; Width = $width; Height = $height; HasApp = [bool]($cfg.app -or $cfg.stream_url); StreamUrl = $cfg.stream_url; App = $cfg.app; Args = $cfg.args }
                $script:cameraRoot = $root
                $script:cameraStarted = [bool]($cfg.app -or $cfg.stream_url)
                $itemCamera.Enabled = $true
                if ($cfg.stream_url) {
                    Write-Log "  -> flux RTSP transmis a VLC"
                    continue
                }
                if ($script:cameraWindow -and -not $script:cameraWindow.IsDisposed) {
                    $script:cameraWindow.WindowState = [System.Windows.Forms.FormWindowState]::Normal
                    $script:cameraWindow.Activate()
                } else {
                    $windowParams = @{ Title = $script:cameraConfig.Title; Width = $script:cameraConfig.Width; Height = $script:cameraConfig.Height; HasApp = $script:cameraConfig.HasApp }; $script:cameraWindow = Start-IPCameraWindow @windowParams
                }
                Write-Log "  -> fenêtre caméra ouverte : $title (${width}x${height})"
                continue
            }

            # ===========================================================
            #  MODE EXECUTABLE (par defaut) : launch.cfg contient  path=...
            # ===========================================================
            if (-not $cfg.path) { Write-Log "  -> ligne 'path=' absente de launch.cfg"; continue }

            $exe = Resolve-ZiskbitPath $cfg.path $root; Write-Log "  -> programme vise : $exe"

            # pythonw.exe du runtime embarque absent (Python installe a la
            # place) : on retombe sur le pythonw disponible plutot que d echouer.
            if (-not (Test-Path $exe) -and $cfg.path -match '(?i)pythonw(\.exe)?"?\s*$') {
                $pythonwRepli = Get-PythonW
                if ($pythonwRepli) { $exe = $pythonwRepli; Write-Log "  -> pythonw du runtime absent, repli : $exe" }
            }

            if (Test-Path $exe) {
                $script:status = "Traitement"
                Update-Tip
                Start-Exe $exe $cfg.args
                Write-Log "  -> lance"
            } elseif ($cfg.installer) {
                $inst = Resolve-ZiskbitPath $cfg.installer $root; Write-Log "  -> programme introuvable, installeur : $inst"
                if (Test-Path $inst) {
                    $r = [System.Windows.Forms.MessageBox]::Show("Ce programme n'est pas installe. Lancer l'installation ?", "Disquette detectee", "YesNo", "Question")
                    if ($r -eq 'Yes') { Start-Process $inst -WorkingDirectory (Split-Path $inst) }
                } else { [System.Windows.Forms.MessageBox]::Show("Installeur introuvable : $inst") | Out-Null }
            } elseif ($cfg.fallback) {
                Write-Log "  -> programme introuvable, ouverture de : $($cfg.fallback)"
                if ($cfg.fallback -match '^[A-Za-z][A-Za-z0-9+.\-]*://') { Start-Process $cfg.fallback }
                else {
                    $fb = Resolve-ZiskbitPath $cfg.fallback $root
                    if (Test-Path $fb) { Start-Process $fb -WorkingDirectory (Split-Path $fb) }
                    else { [System.Windows.Forms.MessageBox]::Show("Introuvable : $fb") | Out-Null }
                }
            } else { Write-Log "  -> programme introuvable"; [System.Windows.Forms.MessageBox]::Show("Introuvable : $exe") | Out-Null }

        } catch { Write-Log "  -> ERREUR : $($_.Exception.Message)" }
    }
}

# =====================================================================
#  ICONE DE LA ZONE DE NOTIFICATION
# =====================================================================

function New-ZiskbitIcon {
    $bleu   = [System.Drawing.Color]::FromArgb(255, 40, 70, 150)
    $metal  = [System.Drawing.Color]::FromArgb(255, 200, 205, 215)
    $gris   = [System.Drawing.Color]::FromArgb(255, 120, 120, 130)
    $bmp = [System.Drawing.Bitmap]::new(32, 32)
    $g   = [System.Drawing.Graphics]::FromImage($bmp)
    $g.Clear([System.Drawing.Color]::Transparent)

    $g.FillRectangle([System.Drawing.SolidBrush]::new($bleu), 2, 2, 28, 28)
    $g.FillRectangle([System.Drawing.SolidBrush]::new($metal), 8, 2, 16, 10)
    $g.FillRectangle([System.Drawing.SolidBrush]::new($bleu), 19, 4, 3, 6)
    $g.FillRectangle([System.Drawing.SolidBrush]::new([System.Drawing.Color]::White), 6, 16, 20, 14)

    $stylo = [System.Drawing.Pen]::new($gris, 1)
    $g.DrawLine($stylo, 9, 21, 23, 21); $g.DrawLine($stylo, 9, 25, 23, 25)
    $g.Dispose()

    return [System.Drawing.Icon]::FromHandle($bmp.GetHicon())
}

$menu        = New-Object System.Windows.Forms.ContextMenuStrip
$menuC411 = [System.Windows.Forms.ToolStripMenuItem]::new("C411 (surveillance)")
$itemC411Start = $menuC411.DropDownItems.Add("Démarrer")
$itemC411Stop = $menuC411.DropDownItems.Add("Arrêter")
$itemC411Pause = $menuC411.DropDownItems.Add("Suspendre la surveillance")
$itemC411Resume = $menuC411.DropDownItems.Add("Reprendre la surveillance")
$itemC411Restart = $menuC411.DropDownItems.Add("Redémarrer le service")
[void]$menuC411.DropDownItems.Add("-")
$itemC411Gui = $menuC411.DropDownItems.Add("Fenêtre de bureau")
$itemC411Config = $menuC411.DropDownItems.Add("Configurer C411")
$itemC411Dashboard = $menuC411.DropDownItems.Add("Tableau de bord")
$itemC411Logs = $menuC411.DropDownItems.Add("Journaux")
$itemCamera = $menu.Items.Add("Cam" + [char]233 + "ra IP")
$itemCamera.Enabled = $false  # visible toujours, sera désactivé si pas de disquette IP active
$itemLights = $menu.Items.Add(([char]201 + "clairage..."))
$itemDaikin = [System.Windows.Forms.ToolStripMenuItem]::new("Climat")
[void]$menu.Items.Add($itemDaikin)
$itemMidi = [System.Windows.Forms.ToolStripMenuItem]::new("MIDI (contr" + [char]244 + "leurs)")
[void]$menu.Items.Add($itemMidi)
# Modes autrement limites aux disquettes : accessibles a tout moment ici.
$itemCours = [System.Windows.Forms.ToolStripMenuItem]::new("Mode cours")
[void]$menu.Items.Add($itemCours)
$itemEcrans = [System.Windows.Forms.ToolStripMenuItem]::new("E" + [char]233 + "crans (3 " + [char]233 + "crans / WQHD)")
[void]$menu.Items.Add($itemEcrans)
# C411 est un volet comme les autres : il rejoint la liste (plus de groupe a part).
[void]$menu.Items.Add($menuC411)
# Disques et telephone reunis dans un seul sous-menu « Gestion réseau ».
$menuGestionReseau = [System.Windows.Forms.ToolStripMenuItem]::new("Gestion r" + [char]233 + "seau")
[void]$menu.Items.Add($menuGestionReseau)
$itemStockage = $menuGestionReseau.DropDownItems.Add("Disques (volet)")
[void]$menuGestionReseau.DropDownItems.Add("-")
$itemTelConnecter = $menuGestionReseau.DropDownItems.Add("Connecter le t" + [char]233 + "l" + [char]233 + "phone")
$itemTelDeconnecter = $menuGestionReseau.DropDownItems.Add("D" + [char]233 + "connecter le t" + [char]233 + "l" + [char]233 + "phone")
$itemTelStatut = $menuGestionReseau.DropDownItems.Add("Statut du t" + [char]233 + "l" + [char]233 + "phone")
$itemPhotosImport = $menuGestionReseau.DropDownItems.Add("Importer les photos (Syncthing)")
[void]$menuGestionReseau.DropDownItems.Add("-")
$itemTelPartage = $menuGestionReseau.DropDownItems.Add("Partager la Phototh" + [char]232 + "que (PC)")
$itemTelAssistant = $menuGestionReseau.DropDownItems.Add("Assistant d'installation (QR codes)")
# Toute la partie NFC / QR code est regroupee dans un sous-menu
$menuNfc = [System.Windows.Forms.ToolStripMenuItem]::new("NFC et QR code")
[void]$menu.Items.Add($menuNfc)
$itemNfc = $menuNfc.DropDownItems.Add("Serveur NFC")
$itemTags = $menuNfc.DropDownItems.Add("Tags NFC et QR codes (volet)")
$itemEcrire = $menuNfc.DropDownItems.Add("Ecrire une puce NFC")
$itemGenerateur = $menuNfc.DropDownItems.Add("G" + [char]233 + "n" + [char]233 + "rateur de lancements")
[void]$menu.Items.Add("-")
$itemConfig = [System.Windows.Forms.ToolStripMenuItem]::new("Configuration")
[void]$menu.Items.Add($itemConfig)
[void]$menu.Items.Add("-")
$itemRestart = $menu.Items.Add("Red" + [char]233 + "marrer")
$itemQuit    = $menu.Items.Add("Quitter")
[void]$menu.Items.Add("-")
$itemJournal = $menu.Items.Add("Ouvrir le journal")

$notify = New-Object System.Windows.Forms.NotifyIcon
try { $notify.Icon = New-ZiskbitIcon } catch { $notify.Icon = [System.Drawing.SystemIcons]::Application }
$notify.Text = "Lanceur de disquettes"
$notify.ContextMenuStrip = $menu

# --- Menu C411 ---
$itemC411Gui.Add_Click({
 try { $guiPath = Join-Path $script:Apps 'c411_gui.py'; if (-not (Test-Path -LiteralPath $guiPath)) { throw "Interface introuvable : $guiPath" }; Start-ZiskbitGui -Fichier $guiPath -Titre 'C411' }
 catch { Show-C411Error -Action 'fenêtre de bureau' -Message $_.Exception.Message }
})
$itemC411Start.Add_Click({ try { Start-C411Service } catch { Show-C411Error -Action 'démarrage' -Message $_.Exception.Message } })
$itemC411Stop.Add_Click({ try { Stop-C411Service } catch { Show-C411Error -Action 'arrêt' -Message $_.Exception.Message } })
$itemC411Pause.Add_Click({ try { [void](Invoke-C411Action -Action 'pause'); Write-Log 'Surveillance C411 suspendue.' } catch { Show-C411Error -Action 'pause' -Message $_.Exception.Message } })
$itemC411Resume.Add_Click({ try { [void](Invoke-C411Action -Action 'reprise'); Write-Log 'Surveillance C411 reprise.' } catch { Show-C411Error -Action 'reprise' -Message $_.Exception.Message } })
$itemC411Restart.Add_Click({ try { Stop-C411Service; Start-Sleep -Seconds 2; Start-C411Service } catch { Show-C411Error -Action 'redémarrage' -Message $_.Exception.Message } })
$itemC411Config.Add_Click({
 try { $configScript = Join-Path $script:Apps 'c411-configurer.ps1'; if (-not (Test-Path -LiteralPath $configScript)) { throw "Configurateur introuvable : $configScript" }; Start-Process -FilePath 'powershell.exe' -ArgumentList ('-NoProfile -ExecutionPolicy Bypass -STA -File "{0}"' -f $configScript) }
 catch { Show-C411Error -Action 'configuration' -Message $_.Exception.Message }
})
$itemC411Dashboard.Add_Click({
 try { $cfg = Get-C411Config; Start-Process ("http://127.0.0.1:{0}/" -f $cfg.port) }
 catch { Show-C411Error -Action 'tableau de bord' -Message $_.Exception.Message }
})
$itemC411Logs.Add_Click({
 try { if (Test-Path -LiteralPath $script:c411ServiceLog) { Start-Process -FilePath 'notepad.exe' -ArgumentList ('"{0}"' -f $script:c411ServiceLog) } else { [System.Windows.Forms.MessageBox]::Show('Aucun journal C411 disponible pour le moment.', 'Ziskbit - C411', 'OK', 'Information') | Out-Null } }
 catch { Show-C411Error -Action 'journaux' -Message $_.Exception.Message }
})
# --- Menu : Ouvrir le journal ---
$itemJournal.Add_Click({ Start-Process "notepad.exe" -ArgumentList ('"{0}"' -f $logFile) })
$itemLights.Add_Click({
    try {
        $guiPath = Join-Path $script:Apps 'lampe_gui.py'
        if (-not (Test-Path -LiteralPath $guiPath)) { throw "Interface introuvable : $guiPath" }
        Start-ZiskbitGui -Fichier $guiPath -Titre 'Eclairage'
    } catch {
        Write-Log "  -> ERREUR interface lumiere : $($_.Exception.Message)"
        [System.Windows.Forms.MessageBox]::Show($_.Exception.Message, 'Eclairage', 'OK', 'Error') | Out-Null
    }
})
$itemStockage.Add_Click({
    try {
        $guiPath = Join-Path $script:Apps 'stockage_gui.py'
        if (-not (Test-Path -LiteralPath $guiPath)) { throw "Interface introuvable : $guiPath" }
        Start-ZiskbitGui -Fichier $guiPath -Titre 'Gestion réseau'
    } catch {
        Write-Log "  -> ERREUR interface gestion reseau : $($_.Exception.Message)"
        [System.Windows.Forms.MessageBox]::Show($_.Exception.Message, 'Gestion réseau', 'OK', 'Error') | Out-Null
    }
})
$itemMidi.Add_Click({
    try {
        $guiPath = Join-Path $script:Apps 'midi_gui.py'
        if (-not (Test-Path -LiteralPath $guiPath)) { throw "Interface introuvable : $guiPath" }
        Start-ZiskbitGui -Fichier $guiPath -Titre 'MIDI'
    } catch {
        Write-Log "  -> ERREUR interface midi : $($_.Exception.Message)"
        [System.Windows.Forms.MessageBox]::Show($_.Exception.Message, 'MIDI', 'OK', 'Error') | Out-Null
    }
})
# --- Menu : Mode cours (sinon reserve a la disquette) ---
$itemCours.Add_Click({
    try {
        $guiPath = Join-Path $script:Apps 'cours.py'
        if (-not (Test-Path -LiteralPath $guiPath)) { throw "Interface introuvable : $guiPath" }
        Start-ZiskbitGui -Fichier $guiPath -Titre 'Mode cours'
    } catch {
        Write-Log "  -> ERREUR mode cours : $($_.Exception.Message)"
        [System.Windows.Forms.MessageBox]::Show($_.Exception.Message, 'Mode cours', 'OK', 'Error') | Out-Null
    }
})
# --- Menu : Ecrans (bascule 3 ecrans / WQHD) ---
$itemEcrans.Add_Click({
    try {
        $scriptEcrans = Join-Path $script:Apps 'ecrans.ps1'
        if (-not (Test-Path -LiteralPath $scriptEcrans)) { throw "Script introuvable : $scriptEcrans" }
        Start-Process powershell.exe -WindowStyle Hidden -ArgumentList @(
            '-NoProfile', '-ExecutionPolicy', 'Bypass', '-File', ('"{0}"' -f $scriptEcrans), '-Action', 'toggle')
        Write-Log 'Bascule des ecrans demandee (3 ecrans / WQHD).'
    } catch {
        Write-Log "  -> ERREUR ecrans : $($_.Exception.Message)"
        [System.Windows.Forms.MessageBox]::Show($_.Exception.Message, 'Ecrans', 'OK', 'Error') | Out-Null
    }
})
# --- Menu : Gestion réseau - import photos (sans la disquette) ---
$itemPhotosImport.Add_Click({
    try {
        $guiPath = Join-Path $script:Apps 'photos.py'
        if (-not (Test-Path -LiteralPath $guiPath)) { throw "Script introuvable : $guiPath" }
        Start-ZiskbitGui -Fichier $guiPath -Titre 'Import photos'
    } catch {
        Write-Log "  -> ERREUR import photos : $($_.Exception.Message)"
        [System.Windows.Forms.MessageBox]::Show($_.Exception.Message, 'Import photos', 'OK', 'Error') | Out-Null
    }
})
$itemDaikin.Add_Click({
    try {
        $guiPath = Join-Path $script:Dossier 'scripts\dashboard\daikin_controller.py'
        if (-not (Test-Path -LiteralPath $guiPath)) { throw "Interface Daikin introuvable : $guiPath" }
        Start-ZiskbitGui -Fichier $guiPath -Titre 'Climat'
    } catch {
        Write-Log "  -> ERREUR interface Daikin : $($_.Exception.Message)"
        [System.Windows.Forms.MessageBox]::Show($_.Exception.Message, 'Climatisation', 'OK', 'Error') | Out-Null
    }
})
$itemCamera.Add_Click({
    if (-not $script:cameraConfig) { return }
    try {
        if ($script:cameraConfig.StreamUrl) {
            $vlc = Get-Command 'vlc.exe' -ErrorAction SilentlyContinue | Select-Object -First 1
            $vlcPath = if ($vlc) { $vlc.Source } else { $null }
            if (-not $vlcPath) {
                $vlcCandidates = @(
                    (Join-Path $env:ProgramFiles 'VideoLAN\VLC\vlc.exe'),
                    (Join-Path ${env:ProgramFiles(x86)} 'VideoLAN\VLC\vlc.exe')
                )
                $vlcPath = $vlcCandidates | Where-Object { Test-Path -LiteralPath $_ } | Select-Object -First 1
            }
            if (-not $vlcPath) { throw 'VLC est introuvable.' }
            Start-CameraVlc -VlcPath $vlcPath -StreamUrl $script:cameraConfig.StreamUrl
            $script:cameraStarted = $true
            return
        }
        if (-not $script:cameraStarted) {
            if ($script:cameraConfig.App) {
                $cameraApp = Resolve-ZiskbitPath $script:cameraConfig.App $script:cameraRoot
                if (-not (Test-Path -LiteralPath $cameraApp -PathType Leaf) -or [System.IO.Path]::GetExtension($cameraApp) -ne '.exe') {
                    throw "Application caméra introuvable ou invalide : $cameraApp"
                }
                $startParams = @{ FilePath = $cameraApp; WorkingDirectory = (Split-Path -Parent $cameraApp) }
                if ($script:cameraConfig.Args) { $startParams.ArgumentList = $script:cameraConfig.Args }
                Start-Process @startParams
                $script:cameraStarted = $true
            } elseif ($script:cameraConfig.StreamUrl) {
                $vlc = Get-Command 'vlc.exe' -ErrorAction SilentlyContinue | Select-Object -First 1
                $vlcPath = if ($vlc) { $vlc.Source } else { $null }
                if (-not $vlcPath) {
                    $vlcCandidates = @(
                        (Join-Path $env:ProgramFiles 'VideoLAN\VLC\vlc.exe'),
                        (Join-Path ${env:ProgramFiles(x86)} 'VideoLAN\VLC\vlc.exe')
                    )
                    $vlcPath = $vlcCandidates | Where-Object { Test-Path -LiteralPath $_ } | Select-Object -First 1
                }
                if (-not $vlcPath) { throw 'VLC est introuvable.' }
                Start-CameraVlc -VlcPath $vlcPath -StreamUrl $script:cameraConfig.StreamUrl
                $script:cameraStarted = $true
            }
        }
        if (-not (Get-Command Start-IPCameraWindow -ErrorAction SilentlyContinue)) {
            . (Join-Path $script:Apps 'ipcamera_funcs.ps1')
        }
        if ($script:cameraWindow -and -not $script:cameraWindow.IsDisposed) {
            $script:cameraWindow.WindowState = [System.Windows.Forms.FormWindowState]::Normal
            $script:cameraWindow.Activate()
        } else {
            $windowParams = @{ Title = $script:cameraConfig.Title; Width = $script:cameraConfig.Width; Height = $script:cameraConfig.Height; HasApp = $script:cameraConfig.HasApp }; $script:cameraWindow = Start-IPCameraWindow @windowParams
        }
    } catch {
        Write-Log "  -> ERREUR caméra : $($_.Exception.Message)"
        [System.Windows.Forms.MessageBox]::Show($_.Exception.Message, 'Caméra IP', 'OK', 'Error') | Out-Null
    }
})

function Open-PageNfc {
    # Ouvre une page du serveur NFC (token gere, serveur demarre si besoin).
    param([string]$Chemin, [string]$Titre)
    $cfgNfc = Read-NfcConfig
    if (-not $cfgNfc -or -not $cfgNfc.Token) {
        throw "nfc.json introuvable ou sans token : lance une fois 'Serveur NFC' pour le creer."
    }
    if (-not (Test-PortLocal $cfgNfc.Port)) {
        Start-NfcServeur
        Start-Sleep -Milliseconds 900
    }
    Start-Process ("http://127.0.0.1:{0}/{1}?t={2}" -f $cfgNfc.Port, $Chemin.Trim('/'), $cfgNfc.Token)
    Write-Log ("Page NFC ouverte : {0}" -f $Titre)
}

$itemTags.Add_Click({
    try {
        $guiPath = Join-Path $script:Apps 'nfc_gui.py'
        if (-not (Test-Path -LiteralPath $guiPath)) { throw ("Volet Tags NFC introuvable : $guiPath") }
        Start-ZiskbitGui -Fichier $guiPath -Titre 'Tags NFC et QR codes'
    } catch {
        Write-Log "  -> ERREUR volet tags NFC : $($_.Exception.Message)"
        [System.Windows.Forms.MessageBox]::Show($_.Exception.Message, 'Tags NFC et QR codes', 'OK', 'Error') | Out-Null
    }
})

$itemEcrire.Add_Click({
    try {
        Open-PageNfc -Chemin 'ecriture' -Titre 'ecriture puce NFC'
    } catch {
        Write-Log "  -> ERREUR ecriture NFC : $($_.Exception.Message)"
        [System.Windows.Forms.MessageBox]::Show($_.Exception.Message, 'Ecrire une puce NFC', 'OK', 'Error') | Out-Null
    }
})

$itemNfc.Add_Click({
    try {
        $cfgNfc = Read-NfcConfig
        $nfcPort = if ($cfgNfc) { $cfgNfc.Port } else { 48721 }
        if (Test-PortLocal $nfcPort) {
            [System.Windows.Forms.MessageBox]::Show("Le serveur NFC tourne deja sur le port $nfcPort.", 'Serveur NFC', 'OK', 'Information') | Out-Null
            return
        }
        Start-NfcServeur
        Write-Log 'Serveur NFC demarre'
    } catch {
        Write-Log "  -> ERREUR serveur NFC : $($_.Exception.Message)"
        [System.Windows.Forms.MessageBox]::Show($_.Exception.Message, 'Serveur NFC', 'OK', 'Error') | Out-Null
    }
})

$itemGenerateur.Add_Click({
    try {
        $guiPath = Join-Path $script:Apps 'nfc-generateur.py'
        if (-not (Test-Path -LiteralPath $guiPath)) { throw ("G" + [char]233 + "n" + [char]233 + "rateur introuvable : $guiPath") }
        Start-ZiskbitGui -Fichier $guiPath -Titre 'Générateur de lancements'
    } catch {
        Write-Log ("  -> ERREUR g" + [char]233 + "n" + [char]233 + "rateur : $($_.Exception.Message)")
        [System.Windows.Forms.MessageBox]::Show($_.Exception.Message, 'Lancements', 'OK', 'Error') | Out-Null
    }
})

# --- Menu : Gestion réseau (actions téléphone) ---
function Invoke-TelephoneDisque {
    param([string]$Action)
    $script = Join-Path $script:Apps 'telephone-disque.ps1'
    if (-not (Test-Path -LiteralPath $script)) {
        [System.Windows.Forms.MessageBox]::Show("telephone-disque.ps1 introuvable : $script", 'Ziskbit - Telephone', 'OK', 'Error') | Out-Null
        return
    }
    Start-Process powershell.exe -WindowStyle Hidden -ArgumentList @(
        '-NoProfile', '-ExecutionPolicy', 'Bypass', '-File', ('"{0}"' -f $script), '-Action', $Action)
}
$itemTelConnecter.Add_Click({ Invoke-TelephoneDisque -Action 'connecter' })
$itemTelAssistant.Add_Click({
    try {
        $guiPath = Join-Path $script:Apps 'telephone_gui.py'
        if (-not (Test-Path -LiteralPath $guiPath)) { throw "Assistant introuvable : $guiPath" }
        Start-ZiskbitGui -Fichier $guiPath -Titre 'Assistant telephone'
    } catch { [System.Windows.Forms.MessageBox]::Show($_.Exception.Message, 'Ziskbit - Telephone', 'OK', 'Error') | Out-Null }
})
$itemTelDeconnecter.Add_Click({ Invoke-TelephoneDisque -Action 'deconnecter' })
$itemTelStatut.Add_Click({ Invoke-TelephoneDisque -Action 'statut' })
$itemTelPartage.Add_Click({ Invoke-TelephoneDisque -Action 'partager' })

# --- Menu : Configuration ---
$itemConfig.Add_Click({
    try {
        $guiPath = Join-Path $script:Apps 'configuration_gui.py'
        if (-not (Test-Path -LiteralPath $guiPath)) { throw "Interface introuvable : $guiPath" }
        Start-ZiskbitGui -Fichier $guiPath -Titre 'Configuration'
    } catch {
        Write-Log "  -> ERREUR interface configuration : $($_.Exception.Message)"
        [System.Windows.Forms.MessageBox]::Show($_.Exception.Message, 'Configuration', 'OK', 'Error') | Out-Null
    }
})

# --- Menu : Quitter ---
$itemQuit.Add_Click({
    try { Write-Log "Arret demande depuis l'icone"; $script:quit = $true; $timer.Stop(); $uiTimer.Stop(); $logTimer.Stop(); $alertTimer.Stop(); $notify.Visible = $false }
    catch { Write-Log "  -> ERREUR a l'arret : $($_.Exception.Message)" }
    finally { [System.Windows.Forms.Application]::Exit() }
})

# --- Menu : Redemarrer ---
$itemRestart.Add_Click({
    try { Write-Log "Redemarrage demande depuis l'icone"; $script:quit = $true; $timer.Stop(); $uiTimer.Stop(); $logTimer.Stop(); $alertTimer.Stop(); $notify.Visible = $false; try { $mutex.ReleaseMutex() } catch {} 
        if ($script:Compile) { Start-Process $script:Chemin -ArgumentList '-Restart' }
        elseif (Test-Path "$script:Dossier\lanceur\lance-silencieux.exe") { Start-Process "$script:Dossier\lanceur\lance-silencieux.exe" -ArgumentList ('"{0}" -Restart' -f "$script:Dossier\lanceur\ziskbit-launcher.ps1") }
        else { Start-Process "powershell.exe" -WindowStyle Hidden -ArgumentList ('-STA -NoProfile -ExecutionPolicy Bypass -File "{0}" -Restart' -f $script:Chemin) }
        Write-Log "Nouvelle instance lancee"
    } catch { Write-Log "  -> ERREUR au redemarrage : $($_.Exception.Message)" }
    finally { [System.Windows.Forms.Application]::Exit() }
})

# --- Interactions Souris ---
# Fenetre invisible : hote du menu. SetForegroundWindow sur son handle
# avant Show() rend le menu cliquable (sinon Windows ignore les clics).
$formMenu = New-Object System.Windows.Forms.Form
$formMenu.ShowInTaskbar = $false
$formMenu.FormBorderStyle = [System.Windows.Forms.FormBorderStyle]::None
$formMenu.StartPosition = 'Manual'
$formMenu.Location = New-Object System.Drawing.Point(-32000, -32000)
$formMenu.Size = New-Object System.Drawing.Size(1, 1)
$formMenu.Show()
$formMenu.Hide()

# MouseUp plutot que MouseClick : MouseClick est ignore la plupart du temps
# par NotifyIcon quand le message loop est charge.
$notify.Add_MouseUp({
    param($sender, $e)
    if ($e.Button -eq [System.Windows.Forms.MouseButtons]::Left) {
        try {
            [Ziskbit.Native]::SetForegroundWindow($formMenu.Handle) | Out-Null
            $menu.Show([System.Windows.Forms.Cursor]::Position)
        } catch { Write-Log "  -> ERREUR menu : $($_.Exception.Message)" }
    }
})

# --- Double-clic : ouvrir le journal ---
$notify.Add_DoubleClick({ Start-Process "notepad.exe" -ArgumentList ('"{0}"' -f $logFile) })

# --- Minuteurs et boucle de messages ---
$timer = New-Object System.Windows.Forms.Timer
$timer.Interval = 1000
$timer.Add_Tick({ try { Start-ScanDrives; Check-Floppies } catch { Write-Log "  -> ERREUR scan : $($_.Exception.Message)" } })

$uiTimer = New-Object System.Windows.Forms.Timer
$uiTimer.Interval = 500
$uiTimer.Add_Tick({
    try {
        $proc = [System.Diagnostics.Process]::GetCurrentProcess()
        $script:ram_usage = ('{0:N0} Mo' -f ($proc.WorkingSet64 / 1MB))
        Update-Tip
    } catch {}
})

$logTimer = New-Object System.Windows.Forms.Timer
$logTimer.Interval = 60000
$logTimer.Add_Tick({ Write-Log ("Heartbeat | statut: {0} | RAM: {1}" -f $script:status, $script:ram_usage) })

try {
    $localConfigPath = Join-Path $script:Dossier 'launch.cfg'
    if (Test-Path -LiteralPath $localConfigPath) {
        $localCfg = @{}
        Get-Content -LiteralPath $localConfigPath | ForEach-Object {
            if ($_ -match '^\s*(\w+)\s*=\s*(.+?)\s*$') { $localCfg[$matches[1].ToLower()] = ($matches[2] -replace '\s+#.*$', '').Trim() }
        }
        if ($localCfg.type -and $localCfg.type.ToLower() -eq 'ipcamera') {
            $localTitle = if ($localCfg.window_title) { $localCfg.window_title } else { 'IP Camera' }
            $localWidth = 800; if ($localCfg.width -match '^\d+$') { $localWidth = [int]$localCfg.width }
            $localHeight = 600; if ($localCfg.height -match '^\d+$') { $localHeight = [int]$localCfg.height }
            $script:cameraConfig = @{
                Title = $localTitle; Width = [Math]::Max(320,$localWidth); Height = [Math]::Max(192,$localHeight)
                HasApp = [bool]($localCfg.app -or $localCfg.stream_url); StreamUrl = $localCfg.stream_url
                App = $localCfg.app; Args = $localCfg.args
            }
            $script:cameraRoot = $script:Dossier
            $script:cameraStarted = $false
            $itemCamera.Enabled = $true
            Write-Log 'Configuration caméra locale chargée'
        }
    }
    Write-Log '=== Demarrage du Lanceur ==='
    if ($Restart) { Write-Log 'Redemarrage demande depuis le menu.' }
    Write-Log ("Dossier Ziskbit : {0}" -f $script:Dossier)
    Write-Log ("Windows {0} - PowerShell {1}" -f [Environment]::OSVersion.VersionString, $PSVersionTable.PSVersion)
    $pythonwDemarrage = Get-PythonW
    if ($pythonwDemarrage) { Write-Log ("Python des volets : {0}" -f $pythonwDemarrage) }
    else { Write-Log 'ATTENTION : pythonw.exe introuvable, les volets ne pourront pas s ouvrir.' }
    Log-NouvelleMaj
    Write-Log 'Lanceur demarre'
    $notify.Visible = $true
    Check-Floppies
    $timer.Start(); $uiTimer.Start(); $logTimer.Start()

# --- Telephone : surveillance d'auto-montage et import (si le module est present) ---
try {
    $telScript = Join-Path $script:Apps 'telephone-disque.ps1'
    $telConfig = Join-Path $script:Apps 'telephone.json'
    $surveillerTel = Test-Path -LiteralPath $telScript
    if ($surveillerTel -and (Test-Path -LiteralPath $telConfig)) {
        try {
            $telData = Get-Content -LiteralPath $telConfig -Raw -Encoding UTF8 | ConvertFrom-Json
            if ($null -ne $telData.surveillance) { $surveillerTel = [bool]$telData.surveillance }
        } catch {}
    }
    if ($surveillerTel) {
        # Surveillance en Python, dans le processus fusionne ziskbit-services
        # (remplace le watcher PowerShell permanent, ~80-120 Mo de RAM).
        $lanceurSilencieux = Join-Path $script:Dossier 'lanceur\lance-silencieux.exe'
        $servicesPy = Join-Path $script:Apps 'ziskbit-services.py'
        if (Test-Path -LiteralPath $lanceurSilencieux) {
            Start-Process -FilePath $lanceurSilencieux -ArgumentList ('"{0}" telephone' -f $servicesPy)
        } else {
            $pythonwTel = Get-PythonW
            if ($pythonwTel) {
                Start-Process -FilePath $pythonwTel -ArgumentList ('"{0}" telephone' -f $servicesPy)
            }
        }
        Write-Log 'Surveillance du telephone lancee (auto-montage + import auto, service Python).'
    }
} catch { Write-Log "Surveillance telephone : $($_.Exception.Message)" }

# --- Alertes disques (service stockage, seuil configurable) ---
$script:alertesDisques = @{}
$alertTimer = New-Object System.Windows.Forms.Timer
$alertTimer.Interval = 300000
$alertTimer.Add_Tick({
    try {
        $data = Invoke-RestMethod -Uri 'http://127.0.0.1:8415/donnees' -TimeoutSec 5
        $seuilAlerte = 95
        if ($data.seuil) { $seuilAlerte = [int]$data.seuil }
        foreach ($d in $data.disques) {
            if ([int]$d.calc -ge $seuilAlerte -and -not $script:alertesDisques.ContainsKey($d.chemin)) {
                $script:alertesDisques[$d.chemin] = $true
                if (Test-NotifService 'stockage') {
                    $notify.BalloonTipTitle = 'Ziskbit - Disque presque plein'
                    $notify.BalloonTipText = ('{0} est a {1} % ({2})' -f $d.nom, $d.calc, $d.txt)
                    $notify.ShowBalloonTip(5000)
                }
            }
        }
    } catch {}
})
$alertTimer.Start()
    [System.Windows.Forms.Application]::Run()
} finally {
    $script:quit = $true
    $timer.Stop(); $uiTimer.Stop(); $logTimer.Stop(); $alertTimer.Stop()
    $notify.Visible = $false
    $notify.Dispose(); $menu.Dispose()
    try { $script:scanRunspace.Close(); $script:scanRunspace.Dispose() } catch {}
    try { if ($script:scanPs) { $script:scanPs.Dispose() } } catch {}
    try { if ($formMenu) { $formMenu.Dispose() } } catch {}
    try { $mutex.ReleaseMutex() } catch {}
    $mutex.Dispose()
}


