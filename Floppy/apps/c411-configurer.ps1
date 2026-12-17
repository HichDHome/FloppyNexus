$ErrorActionPreference = 'Stop'
Add-Type -AssemblyName System.Windows.Forms

$base = Join-Path $env:LOCALAPPDATA 'FloppyNexus'
$configPath = Join-Path $base 'c411-service.json'
New-Item -ItemType Directory -Force -Path $base | Out-Null

$existing = $null
if (Test-Path -LiteralPath $configPath) {
    try { $existing = Get-Content -LiteralPath $configPath -Raw | ConvertFrom-Json } catch {}
}

$dialog = New-Object System.Windows.Forms.FolderBrowserDialog
$dialog.Description = "Sélectionne le dossier où c411-autodl 2.7.0 est installé."
$dialog.ShowNewFolderButton = $false
$defaultPath = 'C:\Services\c411-autodl'
if ($existing -and $existing.install_dir -and (Test-Path -LiteralPath $existing.install_dir)) {
    $defaultPath = [string]$existing.install_dir
}
if (Test-Path -LiteralPath $defaultPath) { $dialog.SelectedPath = $defaultPath }

$result = $dialog.ShowDialog()
if ($result -ne [System.Windows.Forms.DialogResult]::OK) { exit 0 }

$root = $dialog.SelectedPath
if (-not (Test-Path -LiteralPath (Join-Path $root 'c411_autodl.py')) -or
    -not (Test-Path -LiteralPath (Join-Path $root 'autodl') -PathType Container)) {
    [System.Windows.Forms.MessageBox]::Show(
        "Ce dossier ne ressemble pas à une installation de c411-autodl. Il doit contenir c411_autodl.py et le dossier autodl.",
        'Configuration C411 - FloppyNexus', 'OK', 'Warning'
    ) | Out-Null
    exit 1
}

$token = if ($existing -and $existing.token -and $existing.token.Length -ge 32) {
    [string]$existing.token
} else {
    $bytes = New-Object byte[] 32
    $rng = [System.Security.Cryptography.RandomNumberGenerator]::Create()
    $rng.GetBytes($bytes)
    $rng.Dispose()
    [Convert]::ToBase64String($bytes).TrimEnd('=').Replace('+','-').Replace('/','_')
}

$config = [ordered]@{
    install_dir = $root
    port = 8412
    token = $token
}
$json = $config | ConvertTo-Json
[System.IO.File]::WriteAllText($configPath, $json, (New-Object System.Text.UTF8Encoding($false)))

$nl = [Environment]::NewLine
[System.Windows.Forms.MessageBox]::Show(
    "Configuration enregistrée." + $nl + $nl + "Dossier : $root" + $nl + $nl + "Les clés API et les identifiants qBittorrent restent dans le .env de c411-autodl.",
    'Configuration C411 - FloppyNexus', 'OK', 'Information'
) | Out-Null
