# Enregistre les identifiants RTSP pour le lanceur, chiffrés pour ce compte Windows.
$ErrorActionPreference = 'Stop'
$credentialFolder = Join-Path $env:APPDATA 'FloppyLauncher'
$credentialPath = Join-Path $credentialFolder 'camera-credentials.xml'

if (Test-Path -LiteralPath $credentialPath) {
    $answer = Read-Host 'Des identifiants existent déjà. Les remplacer ? (o/N)'
    if ($answer -notmatch '^(o|oui|y|yes)$') {
        Write-Host 'Aucun changement effectué.'
        exit 0
    }
}

$credential = Get-Credential -Message 'Identifiants de la caméra IP (192.168.1.XXX)'
if ($null -eq $credential -or [string]::IsNullOrWhiteSpace($credential.UserName)) {
    throw 'Enregistrement annule : un nom utilisateur est requis.'
}

New-Item -ItemType Directory -Path $credentialFolder -Force | Out-Null
$credential | Export-Clixml -Path $credentialPath -Force
Write-Host 'Identifiants enregistrés et chiffrés pour ce compte Windows.'
Write-Host 'Ils ne sont pas écrits dans launch.cfg.'
