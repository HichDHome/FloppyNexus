param(
    [ValidateSet('connecter','deconnecter','statut','partager','surveiller')]
    [string]$Action = 'connecter'
)
$ErrorActionPreference = 'Stop'
Add-Type -AssemblyName System.Windows.Forms

$configPath = Join-Path $PSScriptRoot 'telephone.json'
$logPath    = Join-Path $env:TEMP 'floppynexus-telephone.log'

function Write-Log {
    param([string]$Message)
    try {
        "$((Get-Date).ToString('yyyy-MM-dd HH:mm:ss')) $Message" | Out-File -FilePath $logPath -Append -Encoding utf8
    } catch {}
}

function Read-Config {
    $cfg = @{ ip = ''; lecteur = 'T:'; partage = 'Internal'; port = 4455; phototheque = ''; surveillance = $true; import_auto = $true }
    if (Test-Path -LiteralPath $configPath) {
        try {
            $data = Get-Content -LiteralPath $configPath -Raw -Encoding UTF8 | ConvertFrom-Json
            if ($data.ip)         { $cfg.ip         = [string]$data.ip }
            if ($data.lecteur)    { $cfg.lecteur    = [string]$data.lecteur }
            if ($data.partage)    { $cfg.partage    = [string]$data.partage }
            if ($data.port)       { $cfg.port       = [int]$data.port }
            if ($data.phototheque){ $cfg.phototheque= [string]$data.phototheque }
            if ($null -ne $data.surveillance) { $cfg.surveillance = [bool]$data.surveillance }
            if ($null -ne $data.import_auto)  { $cfg.import_auto  = [bool]$data.import_auto }
        } catch {
            Write-Log "  -> configuration illisible : $($_.Exception.Message)"
        }
    }
    return $cfg
}

function Save-Config {
    param($Cfg)
    $Cfg | ConvertTo-Json | Out-File -FilePath $configPath -Encoding utf8
}

function Get-UncTelephone {
    param([string]$Ip, [int]$Port, [string]$Partage)
    if ($Port -eq 445) { return "\\$Ip\$Partage" }
    return "\\$Ip@${Port}\$Partage"
}

function Show-Popup {
    param([string]$Message, [string]$Titre = 'FloppyNexus · Téléphone', [string]$Type = 'Information')
    [System.Windows.Forms.MessageBox]::Show($Message, $Titre, 'OK', $Type) | Out-Null
}

function Test-PortSmb {
    param([string]$Adresse, [int]$DelaiMs = 300, [int]$Port = 4455)
    $client = New-Object System.Net.Sockets.TcpClient
    try {
        $async = $client.BeginConnect($Adresse, $Port, $null, $null)
        if ($async.AsyncWaitHandle.WaitOne($DelaiMs) -and $client.Connected) { return $true }
        return $false
    } catch { return $false }
    finally { try { $client.Close() } catch {} }
}

function Get-AdressesLocales {
    # Le téléphone parle déjà au PC (Syncthing) : la table ARP donne son IP sans scan lourd.
    $adresses = @()
    try {
        $arp = arp -a | ForEach-Object {
            if ($_ -match '^\s*(\d{1,3}(?:\.\d{1,3}){3})\s') { $Matches[1] }
        }
        $locales = Get-NetIPAddress -AddressFamily IPv4 -ErrorAction SilentlyContinue |
            Select-Object -ExpandProperty IPAddress
        foreach ($ip in $arp) {
            if ($ip -like '*.255' -or $ip -eq '224.0.0.0') { continue }
            foreach ($locale in $locales) {
                $reseauLocale = ($locale -split '\.')[0..2] -join '.'
                if ($ip.StartsWith("$reseauLocale.")) { $adresses += $ip }
            }
        }
    } catch {
        Write-Log "  -> ARP indisponible : $($_.Exception.Message)"
    }
    return $adresses | Sort-Object -Unique
}

function Find-Telephone {
    param([int]$Port = 4455)
    foreach ($ip in (Get-AdressesLocales)) {
        Write-Log "  -> test SMB sur $ip (port $Port)"
        if (Test-PortSmb -Adresse $ip -Port $Port) { return $ip }
    }
    # Recours : balayage du sous-réseau local (port 445 uniquement)
    $locale = (Get-NetIPAddress -AddressFamily IPv4 -ErrorAction SilentlyContinue |
        Where-Object { $_.IPAddress -notlike '169.254.*' -and $_.IPAddress -ne '127.0.0.1' } |
        Select-Object -First 1).IPAddress
    if (-not $locale) { return $null }
    $base = ($locale -split '\.')[0..2] -join '.'
    foreach ($dernier in 1..254) {
        $ip = "$base.$dernier"
        if ($ip -eq $locale) { continue }
        if (Test-PortSmb -Adresse $ip -Port $Port -DelaiMs 80) { return $ip }
    }
    return $null
}

function Get-LecteurTelephone {
    param([string]$Lecteur)
    try { Get-PSDrive -Name $Lecteur -ErrorAction Stop } catch { return $null }
}

try {
    $cfg = Read-Config

    switch ($Action) {

        'connecter' {
            $existant = Get-LecteurTelephone -Lecteur $cfg.lecteur
            if ($existant) {
                Show-Popup "Le téléphone est déjà connecté sur $($cfg.lecteur): ($($existant.Root))."
                exit 0
            }
            $ip = $cfg.ip
            if (-not $ip -or -not (Test-PortSmb -Adresse $ip -Port $cfg.port)) {
                Write-Log 'Recherche du téléphone sur le réseau...'
                $ip = Find-Telephone -Port $cfg.port
                if ($ip) {
                    $cfg.ip = $ip
                    Save-Config $cfg
                }
            }
            if (-not $ip) {
                Show-Popup "Téléphone introuvable sur le réseau.`n`nVérifie : l'application serveur SMB est active sur le téléphone, le PC et le téléphone sont sur le même Wi-Fi.`n`nTu peux aussi noter l'IP du téléphone dans Floppy\telephone.json (champ « ip »)." 'FloppyNexus · Téléphone' 'Warning'
                exit 1
            }
            $unc = Get-UncTelephone -Ip $ip -Port $cfg.port -Partage $cfg.partage
            Write-Log "Connexion de $($cfg.lecteur): vers $unc"
            $resultat = net use "$($cfg.lecteur):" $unc '/persistent:yes' 2>&1
            if ($LASTEXITCODE -ne 0) {
                $detail = ($resultat -join ' ')
                $conseil = ''
                if ($detail -match 'système 67') {
                    $conseil = "`n`nErreur 67 : le partage « $($cfg.partage) » n'existe pas sur le téléphone. Ouvre l'application SMB Server sur le téléphone et note le nom exact du partage (champ « Nom du partage »), puis corrige le champ « Partage » de l'assistant et réessaie."
                } elseif ($detail -match 'système 5|1326') {
                    $conseil = "`n`nAccès refusé : dans l'application SMB Server, active l'accès invité/anonyme (ou note l'utilisateur et le mot de passe et ajoute-les à telephone.json)."
                } elseif ($detail -match '1272') {
                    $conseil = "`n`nWindows bloque l'accès invité non sécurisé : dans l'application SMB Server, définis un utilisateur et un mot de passe, puis ajoute-les à telephone.json (champs « utilisateur » et « mot_de_passe »)."
                }
                Write-Log "  -> échec net use : $detail"
                Show-Popup "Connexion impossible à $unc.`n`nDétail : $detail$conseil" 'FloppyNexus · Téléphone' 'Error'
                exit 1
            }
            Show-Popup "Téléphone connecté sur $($cfg.lecteur): → $unc`n`nLecture et écriture : tu navigues et modifies tout le stockage du téléphone depuis Ce PC, tant que l'application serveur SMB reste active."
        }

        'deconnecter' {
            net use "$($cfg.lecteur):" /delete /y 2>&1 | Out-Null
            Write-Log "Lecteur $($cfg.lecteur): déconnecté."
            Show-Popup "Lecteur $($cfg.lecteur): déconnecté."
        }

        'statut' {
            $existant = Get-LecteurTelephone -Lecteur $cfg.lecteur
            if ($existant) {
                Show-Popup "Téléphone connecté : $($existant.Root) ($($existant.DisplayRoot))`n`nLibre : $([math]::Round($existant.Free/1GB,1)) Go"
            } else {
                Show-Popup "Le téléphone n'est pas connecté (lecteur $($cfg.lecteur): absent).`n`nAction « connecter » pour le retrouver sur le réseau."
            }
        }

        'partager' {
            $identite = [Security.Principal.WindowsPrincipal][Security.Principal.WindowsIdentity]::GetCurrent()
            if (-not $identite.IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)) {
                Start-Process powershell.exe -Verb RunAs -ArgumentList @(
                    '-NoProfile', '-ExecutionPolicy', 'Bypass', '-File', $PSCommandPath, '-Action', 'partager')
                exit 0
            }
            $chemin = $cfg.phototheque
            if (-not $chemin -or -not (Test-Path -LiteralPath $chemin)) {
                Show-Popup "Indique d'abord le dossier de la Photothèque dans Floppy\telephone.json (champ « phototheque »), par exemple C:\Phototheque." 'FloppyNexus · Partage Photothèque' 'Warning'
                exit 1
            }
            $nom = 'Phototheque'
            $existant = Get-SmbShare -Name $nom -ErrorAction SilentlyContinue
            if ($existant) {
                Show-Popup "Le partage « $nom » existe déjà : \\$(hostname)\$nom"
                exit 0
            }
            New-SmbShare -Name $nom -Path $chemin -ReadAccess Everyone | Out-Null
            Write-Log "Partage $nom créé sur $chemin."
            Show-Popup "Photothèque partagée : \\$(hostname)\$nom`n`nVisible depuis « Réseau » sur les autres appareils (lecture seule)."
        }
        'surveiller' {
            $mutexWatch = New-Object System.Threading.Mutex($false, 'Local\FloppyNexusTelWatcher')
            if (-not $mutexWatch.WaitOne(0)) { exit 0 }

            $notify = New-Object System.Windows.Forms.NotifyIcon
            try { $notify.Icon = [System.Drawing.SystemIcons]::Information } catch {}
            $notify.Visible = $true
            function Show-Ballon {
                param([string]$Message, [string]$Titre = 'FloppyNexus · Téléphone')
                try {
                    $notify.BalloonTipTitle = $Titre
                    $notify.BalloonTipText = $Message
                    $notify.ShowBalloonTip(4000)
                } catch {}
            }

            $photosCfg = $null
            try {
                $photosPath = Join-Path $PSScriptRoot 'photos.json'
                if (Test-Path -LiteralPath $photosPath) {
                    $photosCfg = Get-Content -LiteralPath $photosPath -Raw -Encoding UTF8 | ConvertFrom-Json
                }
            } catch {}

            $marqueurPath = Join-Path $env:TEMP 'floppynexus-import-auto.txt'

            while ($true) {
                Start-Sleep -Seconds 20
                try {
                    $cfg = Read-Config
                    if ($cfg.surveillance -eq $false) { exit 0 }
                    $ip = $cfg.ip
                    if (-not $ip -or -not (Test-PortSmb -Adresse $ip -Port $cfg.port)) {
                        $ip = Find-Telephone -Port $cfg.port
                        if ($ip) { $cfg.ip = $ip; Save-Config $cfg }
                    }
                    $lecteur = Get-LecteurTelephone -Lecteur $cfg.lecteur
                    if ($ip -and -not $lecteur) {
                        $unc = Get-UncTelephone -Ip $ip -Port $cfg.port -Partage $cfg.partage
                        net use "$($cfg.lecteur):" $unc '/persistent:yes' 2>&1 | Out-Null
                        if ($LASTEXITCODE -eq 0) {
                            Write-Log "Auto-montage $($cfg.lecteur): -> $unc"
                            Show-Ballon "Téléphone connecté sur $($cfg.lecteur): ($unc)"
                        }
                    }
                    if (($lecteur -or $ip) -and $cfg.import_auto -ne $false -and $photosCfg) {
                        $source = $null
                        foreach ($s in @($photosCfg.sources)) {
                            if ($s -is [string]) { $source = $s } elseif ($s.path) { $source = $s.path }
                            break
                        }
                        if ($source) {
                            $source = [Environment]::ExpandEnvironmentVariables($source)
                            if (-not (Test-Path -LiteralPath $marqueurPath)) {
                                (Get-Date).ToString('o') | Out-File -FilePath $marqueurPath -Encoding utf8
                            }
                            $marque = [datetime]::MinValue
                            try { $marque = [datetime](Get-Content -LiteralPath $marqueurPath -Raw) } catch {}
                            $nouveaux = @(Get-ChildItem -LiteralPath $source -File -Recurse -ErrorAction SilentlyContinue |
                                Where-Object { $_.LastWriteTime -gt $marque })
                            if ($nouveaux.Count -ge 3) {
                                Show-Ballon "$($nouveaux.Count) nouvelles photos détectées — import automatique…"
                                Start-Process -FilePath 'wscript.exe' -ArgumentList ('"{0}"' -f (Join-Path $PSScriptRoot 'photos.vbs'))
                                Write-Log "Import auto : $($nouveaux.Count) nouveaux fichiers."
                                (Get-Date).ToString('o') | Out-File -FilePath $marqueurPath -Encoding utf8
                            }
                        }
                    }
                } catch {
                    Write-Log "surveiller : $($_.Exception.Message)"
                }
            }
        }
    }
}
catch {
    Write-Log "ERREUR ($Action) : $($_.Exception.Message)"
    Show-Popup "Erreur : $($_.Exception.Message)" 'FloppyNexus · Téléphone' 'Error'
    exit 1
}
