param([Parameter(Mandatory=$true)][string]$InstallRoot)
$ErrorActionPreference = 'Stop'
try {
    $profileConfig = Join-Path $env:LOCALAPPDATA 'FloppyNexus\launch.cfg'
    $rootConfig = Join-Path $InstallRoot 'launch.cfg'
    $configPath = if (Test-Path -LiteralPath $profileConfig) { $profileConfig } else { $rootConfig }
    if (-not (Test-Path -LiteralPath $configPath)) { throw 'Configuration de caméra introuvable. Utilise « Préparer les appareils ».' }
    $config = @{}
    Get-Content -LiteralPath $configPath | ForEach-Object {
        if ($_ -match '^\s*(\w+)\s*=\s*(.+?)\s*$') { $config[$matches[1].ToLowerInvariant()] = $matches[2] }
    }
    $url = $config.stream_url
    if ($config.type -ne 'ipcamera' -or $url -notmatch '^rtsps?://[^\s]+$') { throw 'Adresse RTSP invalide. Vérifie la configuration caméra.' }
    $vlcCandidates = @(
        (Join-Path $InstallRoot 'apps\vlc\vlc.exe'),
        (Join-Path $env:ProgramFiles 'VideoLAN\VLC\vlc.exe'),
        (Join-Path ${env:ProgramFiles(x86)} 'VideoLAN\VLC\vlc.exe')
    )
    $vlcCommand = Get-Command 'vlc.exe' -ErrorAction SilentlyContinue | Select-Object -First 1
    if ($vlcCommand) { $vlcCandidates += $vlcCommand.Source }
    $vlc = $vlcCandidates | Where-Object { $_ -and (Test-Path -LiteralPath $_) } | Select-Object -First 1
    if (-not $vlc) { throw 'VLC est introuvable. Installe VLC ou répare le module caméra.' }

    $args = New-Object 'System.Collections.Generic.List[string]'
    $args.Add('--one-instance')
    $credentialPath = Join-Path $env:APPDATA 'FloppyLauncher\camera-credentials.xml'
    if (Test-Path -LiteralPath $credentialPath) {
        $credential = Import-Clixml -LiteralPath $credentialPath -ErrorAction Stop
        if ($credential -isnot [System.Management.Automation.PSCredential]) { throw 'Identifiants caméra invalides. Réenregistre-les depuis Préparer les appareils.' }
        $args.Add('--rtsp-user'); $args.Add($credential.UserName)
        $args.Add('--rtsp-pwd'); $args.Add($credential.GetNetworkCredential().Password)
    }
    $args.Add($url)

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
    $quoted = @($args | ForEach-Object { Quote-WindowsArgument ([string]$_) }) -join ' '
    $start = New-Object System.Diagnostics.ProcessStartInfo
    $start.FileName = $vlc
    $start.WorkingDirectory = Split-Path -Parent $vlc
    $start.Arguments = $quoted
    $start.UseShellExecute = $false
    $start.WindowStyle = [System.Diagnostics.ProcessWindowStyle]::Normal
    [System.Diagnostics.Process]::Start($start) | Out-Null
} catch {
    Add-Type -AssemblyName System.Windows.Forms
    [System.Windows.Forms.MessageBox]::Show($_.Exception.Message, 'Caméra IP — FloppyNexus', 'OK', 'Error') | Out-Null
}
