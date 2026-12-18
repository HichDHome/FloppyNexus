param(
    [ValidateSet('connecter','deconnecter','statut','partager','surveiller')]
    [string]$Action = 'connecter'
)
$ErrorActionPreference = 'Stop'
Add-Type -AssemblyName System.Windows.Forms

$configPath = Join-Path $PSScriptRoot 'telephone.json'
$logPath    = Join-Path $env:TEMP 'ziskbit-telephone.log'

function Write-Log {
    param([string]$Message)
    try {
        "$((Get-Date).ToString('yyyy-MM-dd HH:mm:ss')) $Message" | Out-File -FilePath $logPath -Append -Encoding utf8
    } catch {}
}

function Read-Config {
    $cfg = @{ ip = ''; lecteur = 'T:'; partage = ''; port = 8080; utilisateur = ''; mot_de_passe = ''; phototheque = ''; surveillance = $true; import_auto = $true }
    if (Test-Path -LiteralPath $configPath) {
        try {
            $data = Get-Content -LiteralPath $configPath -Raw -Encoding UTF8 | ConvertFrom-Json
            if ($data.ip)         { $cfg.ip         = [string]$data.ip }
            if ($data.lecteur)    { $cfg.lecteur    = [string]$data.lecteur }
            if ($data.partage)    { $cfg.partage    = [string]$data.partage }
            if ($data.port)       { $cfg.port       = [int]$data.port }
            if ($data.utilisateur)  { $cfg.utilisateur  = [string]$data.utilisateur }
            if ($data.mot_de_passe) { $cfg.mot_de_passe = [string]$data.mot_de_passe }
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
    # UTF-8 sans BOM : le BOM d'Out-File -Encoding utf8 (Windows PowerShell
    # 5.1) faisait echouer la lecture json stricte cote applications Python.
    $json = $Cfg | ConvertTo-Json
    [System.IO.File]::WriteAllText($configPath, $json, (New-Object System.Text.UTF8Encoding($false)))
}

function Assurer-WebClient {
    # Le lecteur WebDAV de Windows (service WebClient) doit tourner pour
    # les cibles http:// et \\IP@port\... ; on le demarre si besoin.
    $svc = Get-Service WebClient -ErrorAction SilentlyContinue
    if (-not $svc) { return }
    if ($svc.Status -ne 'Running') {
        try { Start-Service WebClient -ErrorAction Stop } catch {
            try {
                Start-Process powershell.exe -Verb RunAs -WindowStyle Hidden -Wait `
                    -ArgumentList '-NoProfile', '-Command', 'Start-Service WebClient'
            } catch {}
        }
    }
}

function Get-ArgumentsConnexion {
    param($Cfg)
    $arguments = @('/persistent:yes')
    if ($Cfg.utilisateur) {
        $arguments = @('/user:' + $Cfg.utilisateur)
        if ($Cfg.mot_de_passe) { $arguments += $Cfg.mot_de_passe }
        $arguments += '/persistent:yes'
    }
    return $arguments
}

function Invoke-NetUse {
    # net use ecrit ses messages sur stderr : avec $ErrorActionPreference = Stop,
    # la redirection 2>&1 transforme chaque message en erreur bloquante. On isole
    # l'appel pour que seul le code de sortie fasse foi.
    param([string[]]$NetArguments)
    $precedent = $ErrorActionPreference
    $ErrorActionPreference = 'Continue'
    try { return @(net use @NetArguments 2>&1) }
    finally { $ErrorActionPreference = $precedent }
}

function Get-MessageErreurNet {
    # Traduit les codes d'erreur reseau de net use en phrases comprehensibles.
    param([string]$Sortie, [string]$Lecteur)
    if ($Sortie -match 'syst[èe]me (\d+)') { $code = $Matches[1] } else { return '' }
    switch ($code) {
        '85'   { return "Le lecteur $Lecteur est déjà occupé par un ancien montage. Ziskbit le libère et réessaie automatiquement ; si l'erreur revient, clic droit sur le lecteur dans Ce PC → Déconnecter, puis relance la connexion." }
        '67'   { return "Le partage demandé n'existe pas (ou pas sous ce nom) sur le téléphone. Vérifie le nom du partage affiché par l'application serveur du téléphone." }
        '53'   { return "Le téléphone n'a pas répondu à cette adresse. Vérifie que l'application serveur est démarrée sur le téléphone et que l'IP est correcte." }
        '51'   { return "Le PC n'arrive plus à joindre le réseau. Vérifie la connexion Wi-Fi des deux appareils." }
        '86'   { return "Le mot de passe du téléphone est incorrect. Corrige le champ « mot_de_passe » de telephone.json (ou vide les champs utilisateur et mot_de_passe pour l'accès invité)." }
        '1326' { return "Identifiants refusés par le téléphone : active l'accès invité dans l'application, ou note l'utilisateur et le mot de passe dans telephone.json." }
        '1219' { return "Windows refuse une deuxième session vers le même appareil avec d'autres identifiants. Le lecteur va être libéré puis le montage réessayé." }
        '1244' { return "Authentification refusée par le téléphone : définis un utilisateur et un mot de passe dans l'application serveur, puis note-les dans telephone.json." }
        default { return "Erreur réseau $code signalée par Windows." }
    }
}

function Connect-Telephone {
    # Essaie toutes les formes possibles (WebDAV http://, \\IP@port\, SMB
    # standard \\IP\ sur le port 445) et renvoie la premiere qui fonctionne.
    param($Cfg, [string]$Ip)

    $cibles = @()
    $port445 = ($Cfg.port -eq 445) -or (Test-PortSmb -Adresse $Ip -Port 445 -DelaiMs 150)
    if ($port445) {
        $partages = @($Cfg.partage) + @('Internal','sdcard','storage','Download','DCIM','Public','root','share') |
            Where-Object { $_ } | Select-Object -Unique
        foreach ($p in $partages) { $cibles += "\\$Ip\$p" }
    }
    if ($Cfg.port -ne 445 -and (Test-PortSmb -Adresse $Ip -Port $Cfg.port -DelaiMs 400)) {
        Assurer-WebClient
        $chemins = @($Cfg.partage) + @('', 'dav', 'sdcard', 'Internal', 'storage', 'webdav') |
            Select-Object -Unique
        foreach ($c in $chemins) {
            $cibles += ("http://{0}:{1}/{2}" -f $Ip, $Cfg.port, $c).TrimEnd('/') + '/'
        }
    }

    # @( ) obligatoire : sans lui, un tableau a un element est deplie en
    # chaine et @arguments passe chaque caractere a net use ("option / inconnue").
    $arguments = @(Get-ArgumentsConnexion -Cfg $Cfg)
    $lecteurNet = $Cfg.lecteur.TrimEnd(':') + ':'
    # Un montage orphelin (invisible via Get-PSDrive) fait echouer tout nouvel
    # essai par « erreur systeme 85 » : on libere le lecteur d'abord.
    Invoke-NetUse @($lecteurNet) | Out-Null
    if ($LASTEXITCODE -eq 0) {
        Write-Log "  -> ancien montage $lecteurNet détecté, libération..."
        Invoke-NetUse @($lecteurNet, '/delete', '/y') | Out-Null
    }
    $detail = ''
    foreach ($cible in $cibles) {
        Write-Log "  -> essai $cible"
        $sortie = Invoke-NetUse (@($lecteurNet, $cible) + $arguments)
        if ($LASTEXITCODE -eq 0) { return @{ Ok = $true; Cible = $cible; Detail = '' } }
        $detail = ($sortie -join ' ')
        if ($detail -match 'système 1219|système 85') {
            Invoke-NetUse @($lecteurNet, '/delete', '/y') | Out-Null
            $sortie = Invoke-NetUse (@($lecteurNet, $cible) + $arguments)
            if ($LASTEXITCODE -eq 0) { return @{ Ok = $true; Cible = $cible; Detail = '' } }
            $detail = ($sortie -join ' ')
        }
    }
    return @{ Ok = $false; Cible = ''; Detail = $detail }
}

function Show-Popup {
    param([string]$Message, [string]$Titre = 'Ziskbit · Téléphone', [string]$Type = 'Information')
    [System.Windows.Forms.MessageBox]::Show($Message, $Titre, 'OK', $Type) | Out-Null
}

function Test-WebDav {
    # Un vrai serveur WebDAV repond au PROPFIND par 207 (acces libre) ou
    # 401 (identifiants requis). Une box, une imprimante ou tout autre
    # appareil HTTP qui ecouterait sur le meme port repond autrement :
    # on ne memorise jamais son IP a la place du telephone.
    param([string]$Ip, [int]$Port)
    try {
        $r = Invoke-WebRequest -Uri "http://$($Ip):$Port/" -CustomMethod PropFind `
             -Headers @{ Depth = '0' } -TimeoutSec 4 -UseBasicParsing
        return $r.StatusCode -in 200, 207
    } catch {
        $code = $null
        try { $code = [int]$_.Exception.Response.StatusCode } catch {}
        return $code -in 401, 207
    }
}

function Test-PortSmb {
    param([string]$Adresse, [int]$DelaiMs = 300, [int]$Port = 8080)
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
    param([int]$Port = 8080)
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
            if (-not $ip -or (-not (Test-PortSmb -Adresse $ip -Port $cfg.port) -and -not (Test-PortSmb -Adresse $ip -Port 445))) {
                Write-Log 'Recherche du téléphone sur le réseau...'
                $ip = Find-Telephone -Port $cfg.port
                if (-not $ip -and $cfg.port -ne 445) {
                    # Recours port 445 : utile pour connecter, mais jamais
                    # enregistre (n'importe quel appareil SMB peut repondre).
                    $ip = Find-Telephone -Port 445
                }
                # Memorisation uniquement a la premiere configuration (IP
                # encore vide) et seulement si le serveur trouve est bien
                # un WebDAV. Une IP deja enregistree n'est jamais remplacee :
                # quand le serveur WebDAV du telephone est momentanement
                # eteint, le balayage peut tomber sur un autre appareil du
                # reseau qui ecoute sur le meme port.
                if ($ip -and -not $cfg.ip -and (Test-WebDav -Ip $ip -Port $cfg.port)) {
                    $cfg.ip = $ip
                    Save-Config $cfg
                }
            }
            if (-not $ip) {
                Show-Popup "Téléphone introuvable sur le réseau.`n`nVérifie : l'application serveur (WebDAV) est démarrée sur le téléphone, le PC et le téléphone sont sur le même Wi-Fi.`n`nTu peux aussi noter l'IP du téléphone dans Ziskbit\telephone.json (champ « ip »)." 'Ziskbit · Téléphone' 'Warning'
                exit 1
            }
            $essai = Connect-Telephone -Cfg $cfg -Ip $ip
            if (-not $essai.Ok) {
                $detail = $essai.Detail
                $lisible = Get-MessageErreurNet -Sortie $detail -Lecteur $cfg.lecteur
                $conseil = ''
                if ($detail -match 'système 5|1326') {
                    $conseil = "`n`nAccès refusé : dans l'application du téléphone, active l'accès invité, ou note l'utilisateur et le mot de passe dans Ziskbit\telephone.json (champs « utilisateur » et « mot_de_passe »)."
                } elseif ($detail -match 'système 1244|1272') {
                    $conseil = "`n`nWindows refuse l'authentification : définis un utilisateur et un mot de passe dans l'application du téléphone, puis note-les dans Ziskbit\telephone.json (champs « utilisateur » et « mot_de_passe »)."
                } elseif ($detail -match 'système 67|53') {
                    $conseil = "`n`nLe serveur répond mais Windows n'a pas pu monter le lecteur.`n- Si l'application du téléphone est un serveur SMB : Windows ne sait se connecter qu'au port 445, qu'Android ne peut pas ouvrir sans root. Installe une application « WebDAV Server » à la place (QR code dans l'assistant) et note son port (souvent 8080) dans le champ « Port ».`n- Sinon, vérifie que le serveur est démarré et que le champ « Port » correspond bien au port affiché par l'application."
                }
                Write-Log "  -> échec connexion : $detail"
                if ($lisible) {
                    Show-Popup "Connexion impossible au téléphone ($ip).`n`n$lisible`n`nDétail technique : $detail$conseil" 'Ziskbit · Téléphone' 'Error'
                } else {
                    Show-Popup "Connexion impossible au téléphone ($ip).`n`nDétail : $detail$conseil" 'Ziskbit · Téléphone' 'Error'
                }
                exit 1
            }
            Show-Popup "Téléphone connecté sur $($cfg.lecteur): → $($essai.Cible)`n`nLecture et écriture : tu navigues et modifies le stockage du téléphone depuis Ce PC, tant que l'application serveur reste active."
        }

        'deconnecter' {
            $lecteurNet = $cfg.lecteur.TrimEnd(':') + ':'
            Invoke-NetUse @($lecteurNet, '/delete', '/y') | Out-Null
            Write-Log "Lecteur $lecteurNet déconnecté."
            Show-Popup "Lecteur $lecteurNet déconnecté."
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
                Show-Popup "Indique d'abord le dossier de la Photothèque dans Ziskbit\telephone.json (champ « phototheque »), par exemple C:\Phototheque." 'Ziskbit · Partage Photothèque' 'Warning'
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
            $mutexWatch = New-Object System.Threading.Mutex($false, 'Local\ZiskbitTelWatcher')
            if (-not $mutexWatch.WaitOne(0)) { exit 0 }

            $notify = New-Object System.Windows.Forms.NotifyIcon
            try { $notify.Icon = [System.Drawing.SystemIcons]::Information } catch {}
            $notify.Visible = $true
            function Show-Ballon {
                param([string]$Message, [string]$Titre = 'Ziskbit · Téléphone')
                try {
                    $fichierNotifs = Join-Path $env:LOCALAPPDATA 'Ziskbit\notifications.json'
                    if (Test-Path -LiteralPath $fichierNotifs) {
                        $cfgNotifs = Get-Content -LiteralPath $fichierNotifs -Raw -Encoding UTF8 | ConvertFrom-Json
                        if ($null -ne $cfgNotifs.telephone -and -not [bool]$cfgNotifs.telephone) { return }
                    }
                } catch {}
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

            $marqueurPath = Join-Path $env:TEMP 'ziskbit-import-auto.txt'

            while ($true) {
                Start-Sleep -Seconds 60
                try {
                    $cfg = Read-Config
                    if ($cfg.surveillance -eq $false) { exit 0 }
                    # Recharger photos.json a chaque cycle : les dossiers ajoutes
                    # dans l'assistant telephone sont pris en compte tout de suite.
                    try {
                        $photosPath = Join-Path $PSScriptRoot 'photos.json'
                        if (Test-Path -LiteralPath $photosPath) {
                            $photosCfg = Get-Content -LiteralPath $photosPath -Raw -Encoding UTF8 | ConvertFrom-Json
                        }
                    } catch {}
                    $ip = $cfg.ip
                    if (-not $ip -or -not (Test-PortSmb -Adresse $ip -Port $cfg.port)) {
                        $ip = Find-Telephone -Port $cfg.port
                        # L'IP detectee ne remplace jamais une IP deja
                        # enregistree : quand le serveur WebDAV du telephone
                        # est momentanement eteint, le balayage peut tomber
                        # sur un autre appareil (fausse detection constatee).
                        if ($ip -and -not $cfg.ip -and (Test-WebDav -Ip $ip -Port $cfg.port)) {
                            $cfg.ip = $ip
                            Save-Config $cfg
                        }
                    }
                    $lecteur = Get-LecteurTelephone -Lecteur $cfg.lecteur
                    if ($ip -and -not $lecteur) {
                        $essai = Connect-Telephone -Cfg $cfg -Ip $ip
                        if ($essai.Ok) {
                            Write-Log "Auto-montage $($cfg.lecteur): -> $($essai.Cible)"
                            Show-Ballon "Téléphone connecté sur $($cfg.lecteur): ($($essai.Cible))"
                        }
                    }
                    if (($lecteur -or $ip) -and $cfg.import_auto -ne $false -and $photosCfg) {
                        # Toutes les sources (photos ET captures d'ecran), pas seulement la premiere.
                        $sources = @()
                        foreach ($s in @($photosCfg.sources)) {
                            if ($s -is [string]) { $sources += [Environment]::ExpandEnvironmentVariables($s) }
                            elseif ($s -and $s.path) { $sources += [Environment]::ExpandEnvironmentVariables([string]$s.path) }
                        }
                        if ($sources.Count -gt 0) {
                            if (-not (Test-Path -LiteralPath $marqueurPath)) {
                                (Get-Date).ToString('o') | Out-File -FilePath $marqueurPath -Encoding utf8
                            }
                            $marque = [datetime]::MinValue
                            try { $marque = [datetime](Get-Content -LiteralPath $marqueurPath -Raw) } catch {}
                            $nouveaux = @($sources | ForEach-Object {
                                Get-ChildItem -LiteralPath $_ -File -Recurse -ErrorAction SilentlyContinue
                            } | Where-Object { $_.LastWriteTime -gt $marque })
                            if ($nouveaux.Count -ge 3) {
                                Show-Ballon "$($nouveaux.Count) nouvelles photos détectées — import automatique…"
                                # Lance photos.py sans fenetre via le lanceur
                                # silencieux (remplace photos.vbs, VBScript
                                # etant deprecie par Microsoft).
                                $lanceurSilencieux = Join-Path (Split-Path $PSScriptRoot) 'lanceur\lance-silencieux.exe'
                                if (Test-Path $lanceurSilencieux) {
                                    Start-Process -FilePath $lanceurSilencieux -ArgumentList ('"{0}"' -f (Join-Path $PSScriptRoot 'photos.py'))
                                } else {
                                    $pythonw = Join-Path (Split-Path $PSScriptRoot) 'runtime\Python\pythonw.exe'
                                    if (-not (Test-Path $pythonw)) { $pythonw = Join-Path $env:LOCALAPPDATA 'Programs\Python\Python312\pythonw.exe' }
                                    Start-Process -FilePath $pythonw -ArgumentList ('"{0}"' -f (Join-Path $PSScriptRoot 'photos.py'))
                                }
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
    $brut = $_.Exception.Message
    Write-Log "ERREUR ($Action) : $brut"
    $lecteur = if ($cfg) { $cfg.lecteur } else { 'T:' }
    $lisible = Get-MessageErreurNet -Sortie $brut -Lecteur $lecteur
    if ($lisible) {
        Show-Popup "Une erreur est survenue pendant « $Action ».`n`n$lisible`n`nDétail technique : $brut`n`nJournal complet : $logPath" 'Ziskbit · Téléphone' 'Error'
    } else {
        Show-Popup "Une erreur inattendue est survenue pendant « $Action ».`n`nDétail : $brut`n`nJournal complet : $logPath" 'Ziskbit · Téléphone' 'Error'
    }
    exit 1
}
