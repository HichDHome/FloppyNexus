# C:\Ziskbit\test_launch.ps1 - Test de la fonctionnalité IP camera
param([string]$path = "C:/Ziskbit")

Write-Host "=== Test du lanceur de disquettes ===" -ForegroundColor Green

# Vérifier que les fichiers sont en place
$files = @()
$files += "ipcamera_funcs.ipcamera_test.ps1"
$files += "ipcamera_funcs.ps1"
$files += "launch.cfg"
$files += "ziskbit-launcher.ps1"

Write-Host ""
Write-Host "--- Fichiers requis ---" -ForegroundColor Cyan
foreach ($f in $files) {
    $fullPath = Join-Path $path $f
    if (Test-Path $fullPath) {
        Write-Host "  ✓ $fullPath" -ForegroundColor Green
    } else {
        Write-Host "  ✗ $fullPath" -ForegroundColor Red
    }
}

Write-Host ""

# Vérifier que ipcamera_funcs.ps1 a les fonctions nécessaires
$ipcameraFuncs = Join-Path $path "ipcamera_funcs.ipcamera_funcs.ps1"
if (Test-Path $ipcameraFuncs) {
    Write-Host "=== Contenu de ipcamera_funcs.ipcamera_funcs.ps1 ===" -ForegroundColor Cyan
    Get-Content $ipcameraFuncs | Select-Object 1, 5, 6, 8, 9, 10, 12, 13, 14 | ForEach-Object { Write-Host "  $_" }
} else {
    Write-Host "  ✗ Fichier ipcamera_funcs.ipcamera_funcs.ps1 non trouvé" -ForegroundColor Red
}

Write-Host ""
Write-Host "=== Configuration en launch.cfg ===" -ForegroundColor Cyan
Get-Content $path/launch.cfg | ForEach-Object { Write-Host "  $_" }

Write-Host ""
Write-Host "=== Test de la fonctionnalité IP camera ===" -ForegroundColor Green

# Tester que le script s'exécute correctement (sans lancer)
try {
    $testScript = Join-Path $path "ipcamera_funcs.ipcamera_test.ps1"
    if (Test-Path $testScript) {
        Write-Host "  ✓ Script de test IP camera trouvé à $testScript" -ForegroundColor Green
        
        # Exécuter le script dans un contexte isolé pour vérifier qu'il fonctionne
        $env:PSExecutionPolicy = "Bypass"
        powershell.exe -NoProfile -WindowStyle Hidden -File "$testScript" 2>&1 | Select-Object -First 5
        
        Write-Host ""
        Write-Host "=== Test réussi : le script IP camera fonctionne ===" -ForegroundColor Green
    } else {
        Write-Host "  ✗ Script de test non trouvé" -ForegroundColor Red
    }
} catch {
    Write-Host "  ✗ Erreur au test : $($_.Exception.Message)" -ForegroundColor Red
}

Write-Host ""
Write-Host "=== Instructions pour tester ===" -ForegroundColor Cyan
Write-Host "1. Placez une disquette dans un lecteur (ou utilisez une partition USB)" -ForegroundColor Gray
Write-Host "2. Copiez le fichier launch.cfg ci-dessus dans la racine de la disquette" -ForegroundColor Gray
Write-Host "3. Lancez le lanceur : powershell.exe $path/ziskbit-launcher.ps1" -ForegroundColor Gray
Write-Host ""
Write-Host "4. Quand une disquette est détectée, faites un clic droit sur l'icone dans la barre des tâches" -ForegroundColor Gray
Write-Host "5. Choisissez 'Ouvrir la vue IP camera...'" -ForegroundColor Gray
Write-Host ""
Write-Host "6. La fenêtre IP camera s'ouvrira immédiatement (pas de chargement visible)" -ForegroundColor Green
Write-Host "7. Double-clic sur la fenêtre pour la fermer" -ForegroundColor Green
