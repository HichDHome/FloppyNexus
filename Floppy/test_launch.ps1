# Tests de cohérence du lanceur FloppyNexus (sans démarrer de programme externe).
[CmdletBinding()]
param([string]$Path = $PSScriptRoot)

$ErrorActionPreference = 'Stop'
$required = @(
    'floppy-launcher.ps1',
    'launch.cfg',
    'ipcamera_funcs.ps1',
    'ipcamera_funcs.ipcamera_funcs.ps1',
    'ipcamera_funcs.ipcamera_test.ps1'
)
$failed = 0

Write-Host '=== Vérification des fichiers ===' -ForegroundColor Cyan
foreach ($name in $required) {
    $file = Join-Path $Path $name
    if (Test-Path -LiteralPath $file -PathType Leaf) {
        Write-Host "OK  $name" -ForegroundColor Green
    } else {
        Write-Host "KO  $name (absent)" -ForegroundColor Red
        $failed++
    }
}

Write-Host "`n=== Analyse syntaxique PowerShell ===" -ForegroundColor Cyan
$syntaxFiles = @('floppy-launcher.ps1', 'ipcamera_funcs.ps1', 'ipcamera_funcs.ipcamera_funcs.ps1')
foreach ($name in $syntaxFiles) {
    $file = Join-Path $Path $name
    if (-not (Test-Path -LiteralPath $file -PathType Leaf)) { continue }
    $tokens = $null
    $errors = $null
    [void][System.Management.Automation.Language.Parser]::ParseFile($file, [ref]$tokens, [ref]$errors)
    if ($errors.Count -eq 0) {
        Write-Host "OK  $name" -ForegroundColor Green
    } else {
        Write-Host "KO  $name" -ForegroundColor Red
        $errors | ForEach-Object { Write-Host "    $($_.Message)" -ForegroundColor Red }
        $failed++
    }
}

Write-Host "`n=== Vérification des fonctions caméra ===" -ForegroundColor Cyan
$modulePath = Join-Path $Path 'ipcamera_funcs.ipcamera_funcs.ps1'
if (Test-Path -LiteralPath $modulePath) {
    $source = Get-Content -LiteralPath $modulePath -Raw
    foreach ($functionName in @('Start-IPCameraWindow', 'Set-CameraVisible')) {
        if ($source -match ("(?im)^\s*function\s+" + [regex]::Escape($functionName) + "\b")) {
            Write-Host "OK  $functionName" -ForegroundColor Green
        } else {
            Write-Host "KO  fonction $functionName absente" -ForegroundColor Red
            $failed++
        }
    }
}

Write-Host "`n=== Résultat : $failed erreur(s) ===" -ForegroundColor $(if ($failed) { 'Red' } else { 'Green' })
if ($failed) { exit 1 }
exit 0
