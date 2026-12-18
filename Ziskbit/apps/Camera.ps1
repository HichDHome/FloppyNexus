param([Parameter(Mandatory=$true)][string]$InstallRoot)
# ============================================================
# Camera.ps1 - Lecteur de la camera IP pour le panneau de bureau
#
#   Lit launch.cfg (installation ou profil), transmet le flux
#   RTSP a VLC. Journal technique : %TEMP%\ziskbit-camera.log
# ============================================================
$ErrorActionPreference = 'Stop'
$logFile = Join-Path $env:TEMP 'ziskbit-camera.log'

function Write-CameraLog($msg) {
    try {
        $line = '{0:dd/MM/yyyy HH:mm:ss}  {1}' -f (Get-Date), $msg
        Add-Content -LiteralPath $logFile -Value $line -ErrorAction SilentlyContinue
    } catch { }
}

try {
    if ([string]::IsNullOrWhiteSpace($InstallRoot)) {
        throw "Dossier d'installation Ziskbit non transmis par le panneau. Relance le panneau de bureau."
    }
    if (-not (Test-Path -LiteralPath $InstallRoot -PathType Container)) {
        throw "Le dossier d'installation Ziskbit est introuvable : $InstallRoot"
    }
    Write-CameraLog "Demarrage du lecteur camera (installation : $InstallRoot)"

    $configPath = $null
    foreach ($candidate in @(
        (Join-Path $env:LOCALAPPDATA 'Ziskbit\launch.cfg'),
        (Join-Path $InstallRoot 'launch.cfg')
    )) {
        if ($candidate -and (Test-Path -LiteralPath $candidate)) { $configPath = $candidate; break }
    }
    if (-not $configPath) {
        throw "Configuration de caméra introuvable. Utilise « Préparer les appareils »."
    }
    Write-CameraLog "Configuration lue : $configPath"

    # Lecture tolérante : commentaires en fin de ligne ignorés, comme le lanceur.
    $config = @{}
    Get-Content -LiteralPath $configPath | ForEach-Object {
        if ($_ -match '^\s*(\w+)\s*=\s*(.+?)\s*$') {
            $config[$matches[1].ToLowerInvariant()] = ($matches[2] -replace '\s+#.*$', '').Trim()
        }
    }

    $url = $config.stream_url
    if ($config.type -ne 'ipcamera' -or $url -notmatch '^rtsps?://[^\s]+$') {
        throw "Adresse RTSP invalide dans $configPath. Vérifie la ligne stream_url."
    }

    # VLC embarque, puis installations standard ; variables d'environnement
    # vérifiées avant Join-Path pour ne jamais casser sur une variable absente.
    $vlcCandidates = @()
    $vlcEmbarque = Join-Path $InstallRoot 'apps\vlc\vlc.exe'
    if (Test-Path -LiteralPath $vlcEmbarque) { $vlcCandidates += $vlcEmbarque }
    if ($env:ProgramFiles) { $vlcCandidates += (Join-Path $env:ProgramFiles 'VideoLAN\VLC\vlc.exe') }
    $programFilesX86 = ${env:ProgramFiles(x86)}
    if ($programFilesX86) { $vlcCandidates += (Join-Path $programFilesX86 'VideoLAN\VLC\vlc.exe') }
    $vlcCommand = Get-Command 'vlc.exe' -ErrorAction SilentlyContinue | Select-Object -First 1
    if ($vlcCommand) { $vlcCandidates += $vlcCommand.Source }
    $vlc = $vlcCandidates | Where-Object { $_ -and (Test-Path -LiteralPath $_) } | Select-Object -First 1
    if (-not $vlc) {
        throw "VLC est introuvable. Installe VLC, ou lance le lanceur de disquettes qui le détecte automatiquement."
    }
    Write-CameraLog "VLC retenu : $vlc"

    $vlcArguments = New-Object 'System.Collections.Generic.List[string]'
    $vlcArguments.Add('--one-instance')
    $credentialPath = Join-Path $env:APPDATA 'ZiskbitLauncher\camera-credentials.xml'
    if (Test-Path -LiteralPath $credentialPath) {
        try {
            $credential = Import-Clixml -LiteralPath $credentialPath -ErrorAction Stop
            if ($credential -isnot [System.Management.Automation.PSCredential]) {
                throw 'Le fichier ne contient pas un objet PSCredential.'
            }
            $vlcArguments.Add('--rtsp-user')
            $vlcArguments.Add($credential.UserName)
            $vlcArguments.Add('--rtsp-pwd')
            $vlcArguments.Add($credential.GetNetworkCredential().Password)
            Write-CameraLog "Identifiants RTSP transmis depuis le coffre Windows."
        } catch {
            Write-CameraLog "Identifiants illisibles, ignorés : $($_.Exception.Message)"
        }
    }
    $vlcArguments.Add($url)

    function Quote-WindowsArgument([string]$Value) {
        $builder = New-Object System.Text.StringBuilder
        [void]$builder.Append([char]34)
        $slashes = 0
        foreach ($ch in $Value.ToCharArray()) {
            if ($ch -eq [char]92) { $slashes++; continue }
            if ($ch -eq [char]34) {
                [void]$builder.Append(([string][char]92 * ((2 * $slashes) + 1)))
                [void]$builder.Append([char]34)
            } else {
                if ($slashes -gt 0) { [void]$builder.Append(([string][char]92 * $slashes)) }
                [void]$builder.Append($ch)
            }
            $slashes = 0
        }
        if ($slashes -gt 0) { [void]$builder.Append(([string][char]92 * (2 * $slashes))) }
        [void]$builder.Append([char]34)
        return $builder.ToString()
    }
    $quoted = @($vlcArguments | ForEach-Object { Quote-WindowsArgument ([string]$_) }) -join ' '
    $start = New-Object System.Diagnostics.ProcessStartInfo
    $start.FileName = $vlc
    $start.WorkingDirectory = Split-Path -Parent $vlc
    $start.Arguments = $quoted
    $start.UseShellExecute = $false
    $start.WindowStyle = [System.Diagnostics.ProcessWindowStyle]::Normal
    [System.Diagnostics.Process]::Start($start) | Out-Null

    # Surveillance de la géométrie de la fenêtre VLC (position + taille
    # mémorisées comme les autres volets, dans apps/volets-geometrie.json).
    $geoScript = Join-Path $InstallRoot 'apps\geometrie_volets.py'
    if (Test-Path -LiteralPath $geoScript) {
        $pythonwCandidates = @(
            (Join-Path $InstallRoot 'runtime\Python\pythonw.exe'),
            'C:\Ziskbit\runtime\Python\pythonw.exe',
            (Join-Path $env:LOCALAPPDATA 'Programs\Python\Python312\pythonw.exe')
        )
        $pythonwCmd = Get-Command 'pythonw.exe' -ErrorAction SilentlyContinue
        if ($pythonwCmd) { $pythonwCandidates += $pythonwCmd.Source }
        $pythonw = $pythonwCandidates | Where-Object { $_ -and (Test-Path -LiteralPath $_) } | Select-Object -First 1
        if ($pythonw) {
            Start-Process -FilePath $pythonw -ArgumentList ('"{0}" --surveiller-vlc' -f $geoScript) -WindowStyle Hidden
        }
    }
    Write-CameraLog "VLC lancé avec le flux : $url"
} catch {
    # Détail technique complet dans le journal, message lisible à l'écran.
    Write-CameraLog ("ERREUR : {0} | {1} (ligne {2})" -f $_.Exception.Message, $_.InvocationInfo.ScriptName, $_.InvocationInfo.ScriptLineNumber)
    Add-Type -AssemblyName System.Windows.Forms
    [System.Windows.Forms.MessageBox]::Show(
        "$($_.Exception.Message)`n`nLe détail technique est enregistré dans :`n$logFile",
        'Caméra IP — Ziskbit', 'OK', 'Error') | Out-Null
}
