# ============================================================
# ipcamera_test.exe (simulated) - C:\Ziskbit\ipcamera_funcs.ipcamera_test.ps1
#
#   Programme de test pour la camera IP. Simule une vue vidéo
#   avec une fenêtre redimensionnable et des bordures personnalisées.
#
#   Usage :
#     - Clic gauche sur la fenêtre : afficher/contrôler (immediate, pas de chargement)
#     - Double-clic : quitter la vue camera
#
#   Configuration via launch.cfg :
#     path=C:\chemin\ipcamera_test.exe
#     window_title=IP Camera - Webcam (optionnel)
#     width=800 (optionnel, défaut 800)
#     height=600 (optionnel, défaut 600)
# ============================================================

$WindowTitle = "IP Camera - Webcam"
$Width = 800
$Height = 600

# Créer la fenêtre principale avec bordures personnalisées (rouges)
$window = New-Object System.Windows.Forms.Form
$window.Title = $WindowTitle
$window.Width = $Width
$window.Height = $Height
$window.MinWidth = 320
$window.MinHeight = 192

# Bordures personnalisées (rouges) pour une identification visuelle rapide
$borderColor = [System.Drawing.Color]::FromArgb(255, 60, 80, 255)     # rouge translucide
$window.BackColor = [System.Drawing.Color]::FromArgb(30, 30, 40, 255)      # fond noir discret

# Bordure supérieure personnalisée (rouge)
$topBorder = New-Object System.Windows.Forms.Label
$topBorder.Text = ""
$topBorder.Height = 6
$topBorder.BackColor = [System.Drawing.Color]::FromArgb(255, 60, 80, 180)     # bordure rouge
$window.Controls.Add($topBorder)

# Bordure inférieure personnalisée (rouge)
$bottomBorder = New-Object System.Windows.Forms.Label
$bottomBorder.Text = ""
$bottomBorder.Height = 6
$bottomBorder.BackColor = [System.Drawing.Color]::FromArgb(255, 60, 80, 180)     # bordure rouge
$window.Controls.Add($bottomBorder)

# Bordure gauche personnalisée (rouge)
$leftBorder = New-Object System.Windows.Forms.Label
$leftBorder.Text = ""
$leftBorder.Height = $window.Height - 12
$leftBorder.BackColor = [System.Drawing.Color]::FromArgb(255, 60, 80, 180)     # bordure rouge
$window.Controls.Add($leftBorder)

# Bordure droite personnalisée (rouge)
$rightBorder = New-Object System.Windows.Forms.Label
$rightBorder.Text = ""
$rightBorder.Height = $window.Height - 12
$rightBorder.BackColor = [System.Drawing.Color]::FromArgb(255, 60, 80, 180)     # bordure rouge
$window.Controls.Add($rightBorder)

# Contenu central (zone pour la vue de la caméra)
$contentPanel = New-Object System.Windows.Forms.Panel
$contentPanel.BackColor = [System.Drawing.Color]::FromArgb(20, 20, 30, 255)      # fond noir discret

$camerasimulated = [System.Drawing.Image]::fromBitmap([System.Drawing.Bitmap]::new($Width - 48, $Height - 12))
$camerasimulated.BackColor = [System.Drawing.Color]::FromArgb(20, 20, 30, 255)

# Simuler une vue vidéo (grille de test avec lignes et points)
$graphics = New-Object System.Drawing.Graphics($camerasimulated)
$brush = [System.Drawing.Brush]::new([System.Drawing.Color]::FromArgb(80, 80, 100, 150))
$pencil = [System.Drawing.Pen]::new([System.Drawing.Color]::FromArgb(200, 200, 220, 100), 1)

$spacing = 40
for ($x = 0; $x -lt $camerasimulated.Width; $x += $spacing) {
    [System.Drawing.Graphics]::Lines($graphics) | ForEach-Object { }
}
$y = 0
while ($y -lt $camerasimulated.Height) {
    $graphics.DrawLine($pencil, 16, $y, 32, $y)
    $y += $spacing
}

# Points de test
$pointsColor = [System.Drawing.Color]::FromArgb(255, 80, 80, 180)
$pencilPoints = [System.Drawing.Pen]::new($pointsColor, 2)
for ($y = 0; $y -lt $camerasimulated.Height - 16; $y += $spacing) {
    for ($x = 16; $x -lt $camerasimulated.Width - 16; $x += $spacing) {
        $graphics.DrawEllipse($pencilPoints, $x, $y, 4, 4)
    }
}

$graphics.Dispose()
$window.ContentPanel.BackgroundImage = $camerasimulated

# Texte d'information au centre de la fenêtre
$infoLabel = New-Object System.Windows.Forms.Label
$infoLabel.Text = "IP Camera Active"
$infoLabel.ForeColor = [System.Drawing.Color]::FromArgb(255, 80, 80, 255)    # rouge clair
$infoLabel.Font = [System.Drawing.Font]::new("Segoe UI", 14)
$infoLabel.BackColor = [System.Drawing.Color]::FromArgb(20, 20, 30, 255)
$window.Controls.Add($infoLabel)

# Gestion des événements de clic sur la fenêtre
Add-EventHandler -EventName MouseClick -SourceObject $window -Action {
    param($sender, $e)
    
    if ($e.Button -eq [System.Windows.Forms.MouseButtons]::Left) {
        # Clic gauche : afficher un feedback immédiat (pas de chargement)
        Write-Host "  -> Clic gauche : vue IP camera active" -ForegroundColor Cyan
        
        # Afficher une information immédiate
        $msgBox = New-Object System.Windows.Forms.MessageBox
        $msgBox.Text = "Vue IP camera active. Double-clic pour quitter."
        $msgBox.Title = "IP Camera"
        $msgBox.Buttons = [System.Windows.Forms.MessageBoxButton]::OK
        $msgBox.DefaultButton = [System.Windows.Forms.MessageBoxButton]::OK
        $msgBox.Show() | Out-Null
        
    } elseif ($e.Button -eq [System.Windows.Forms.MouseButtons]::DoubleClick) {
        # Double-clic : quitter la vue camera
        Write-Host "  -> Double-clic : quittation de la vue IP camera" -ForegroundColor Magenta
        
        # Arrêter le processus
        [System.Windows.Forms.Application]::Exit()
    }
}

# Fenêtre toujours active (pas de maximisation/minimisation) pour l'identification rapide
$window.MaximizeBox = $false
$window.CloseBox = $true
$window.MinimizeBox = $true

# Display en premier plan (pour être immédiatement visible)
$window.Topmost = $true
$window.ShowInTaskbar = $true

# Position centrale sur l'écran
$screenWidth  = [System.Drawing.Screen]::DefaultScreen.Width
$screenHeight = [System.Drawing.Screen]::DefaultScreen.Height
$x = ($screenWidth - $width) / 2
$y = ($screenHeight - $height) / 2
$window.StartPosition = [System.Windows.Forms.FormStartPosition]::Manual
$window.Left = $x
$window.Top = $y

# Interdire le redimensionnement par l'utilisateur (la fenêtre est déjà redimensionnable via les bordures)
$window.ResizeMode = [System.Drawing.Layout]::ResizeMode::Fixed

# Afficher la fenêtre
$window.Visible = $true

# Attendre jusqu'à ce que l'utilisateur ferme la fenêtre
while ($window.Visible -and $window.Process -ne $null) {
    Start-Sleep 100
}

Write-Host "  -> Vue IP camera fermée" -ForegroundColor Cyan
