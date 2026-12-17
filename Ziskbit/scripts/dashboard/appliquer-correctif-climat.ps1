﻿﻿$ErrorActionPreference = 'Stop'

$sourceRoot = $PSScriptRoot
$projectRoot = 'C:\Ziskbit'
$files = @(
    @{ Source = (Join-Path $sourceRoot 'lanceur\ziskbit-launcher.ps1'); Destination = (Join-Path $projectRoot 'lanceur\ziskbit-launcher.ps1') },
    @{ Source = (Join-Path $sourceRoot 'lib\integration.py'); Destination = (Join-Path $projectRoot 'lib\integration.py') },
    @{ Source = (Join-Path $sourceRoot 'scripts\dashboard\daikin_controller.py'); Destination = (Join-Path $projectRoot 'scripts\dashboard\daikin_controller.py') },
    @{ Source = (Join-Path $sourceRoot 'scripts\dashboard\daikin-climat.ico'); Destination = (Join-Path $projectRoot 'scripts\dashboard\daikin-climat.ico') }
)

foreach ($file in $files) {
    if (-not (Test-Path -LiteralPath $file.Source -PathType Leaf)) {
        throw "Fichier source manquant : $($file.Source)"
    }
    $destinationDirectory = Split-Path -Parent $file.Destination
    New-Item -ItemType Directory -Path $destinationDirectory -Force | Out-Null
    if (Test-Path -LiteralPath $file.Destination -PathType Leaf) {
        $backup = "$($file.Destination).bak-$(Get-Date -Format 'yyyyMMdd-HHmmss')"
        Copy-Item -LiteralPath $file.Destination -Destination $backup
        Write-Host "Sauvegarde : $backup"
    }
    Copy-Item -LiteralPath $file.Source -Destination $file.Destination -Force
    Write-Host "Installé : $($file.Destination)"
}

$journalSource = Join-Path $sourceRoot 'journal-validations.md'
$journalDestination = Join-Path $projectRoot 'Devlog_v2.md'
$journalMarker = '## Jalons validés — 14/12/2026'
if (Test-Path -LiteralPath $journalSource -PathType Leaf) {
    $currentJournal = if (Test-Path -LiteralPath $journalDestination -PathType Leaf) { Get-Content -LiteralPath $journalDestination -Raw } else { '' }
    if (-not $currentJournal.Contains($journalMarker)) {
        $entry = Get-Content -LiteralPath $journalSource -Raw
        if ($currentJournal) {
            Add-Content -LiteralPath $journalDestination -Value "`r`n`r`n$entry" -Encoding utf8
        } else {
            Set-Content -LiteralPath $journalDestination -Value $entry -Encoding utf8
        }
        Write-Host "Jalons datés ajoutés : $journalDestination"
    } else {
        Write-Host 'Jalons du 14/12/2026 déjà présents dans le devlog.'
    }
}

Write-Host ''
Write-Host 'Correctifs installés. Dans le menu Ziskbit, choisis Redémarrer pour recharger le lanceur et le nouveau menu.'
Read-Host 'Appuie sur Entrée pour fermer'
