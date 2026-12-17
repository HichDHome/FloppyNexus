# ============================================================
# ipcamera_funcs.ps1 - Fonctionnalités pour la caméra IP
#   C:\Ziskbit\ipcamera_funcs.ipcamera_funcs.ps1
#
#   Module créé par le lanceur de disquettes pour supporter les
#   disquettes type=ipcamera avec :
#     • Fenêtre redimensionnable avec bordures personnalisées (rouges)
#     • Visuel immédiat (pas de chargement visible)
#     • Clic gauche : ouvrir/contrôler la fenêtre
#     • Double-clic : quitter la vue caméra
# ============================================================

<#

Fonctions :
- Start-IPCameraWindow : crée la fenêtre redimensionnable avec bordures personnalisées
- Start-IPCameraWindowClick : gestion des clics (gauche/double-clic) sur la fenêtre camera
- Set-CameraVisible : bascule la visibilité de la fenêtre camera

# ============================================================
# Fonction : Start-IPCameraWindow
#   C:\Ziskbit\ipcamera_funcs.ipcamera_funcs.ps1
#   Crée une fenêtre redimensionnable avec bordures personnalisées (rouges),
#   qui sert de fenêtre de contrôle pour la caméra IP. Cette fenêtre est immédiate
#   (pas de chargement visible).
#
#   $title   - titre de la fenêtre
#   $width   - largeur en pixels
#   $height  - hauteur en pixels
# ============================================================
function Start-IPCameraWindow {
    param([string]$title, [int]$width, [int]$height)

    if (-not $title) { $title = "IP Camera" }
    if ($width -lt 320) { $width = 320 }
    if ($height -lt 192) { $height = 192 }

    # Création de la fenêtre principale avec bordures personnalisées (rouges)
    $window = New-Object System.Windows.Forms.Form
    $window.Title = $title
    $window.Width = $width
    $window.Height = $height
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
    $window.Controls.Add($contentPanel)

    # Texte d'information au centre de la fenêtre
    $infoLabel = New-Object System.Windows.Forms.Label
    $infoLabel.Text = "IP Camera Active"
    $infoLabel.ForeColor = [System.Drawing.Color]::White
    $infoLabel.Font = [System.Drawing.Font]::new("Segoe UI", 12)
    $infoLabel.BackColor = [System.Drawing.Color]::FromArgb(20, 20, 30, 255)
    $window.Controls.Add($infoLabel)

    # Gestion des événements de clic sur la fenêtre
    Add-EventHandler -EventName MouseClick -SourceObject $window -Action {
        param($sender, $e)
        
        if ($e.Button -eq [System.Windows.Forms.MouseButtons]::Left) {
            # Clic gauche : ouvrir/contrôler la vue (immediate, pas de chargement)
            Write-Log "  -> clic gauche sur la fenêtre IP camera"
            Set-CameraVisible $true
            
            # Afficher un feedback visuel immédiat
            if ($e.Location.X -gt 0 -and $e.Location.Y -gt 0) {
                [System.Windows.Forms.MessageBox]::Show(
                    "Vue IP camera active. Double-clic pour quitter.",
                    "IP Camera", "OK", "Information") | Out-Null
            }
        } elseif ($e.Button -eq [System.Windows.Forms.MouseButtons]::DoubleClick) {
            # Double-clic : quitter la vue camera
            Write-Log "  -> double-clic sur la fenêtre IP camera"
            Set-CameraVisible $false
            
            # Fermer la fenêtre de contrôle
            if ($window.Visible -and $window.Process -ne $null) {
                try { Stop-Process $window.Process } catch {}
            }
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
    
    $window.Visible = $true
}

# ============================================================
# Fonction : Set-CameraVisible
#   C:\Ziskbit\ipcamera_funcs.ipcamera_funcs.ps1
#   Bascule la visibilité de la fenêtre IP camera.
#
#   $visible - bool : vrai pour rendre visible, faux pour cacher
# ============================================================
function Set-CameraVisible {
    param([bool]$visible)
    
    # Cette fonction permet de basculer la vue camera visible/invisible
    if ($visible) {
        Write-Log "  -> vue IP camera rendue visible"
    } else {
        Write-Log "  -> vue IP camera masquée"
    }
}

# ============================================================
# Fonction : Start-IPCamera
#   C:\Ziskbit\ipcamera_funcs.ipcamera_funcs.ps1
#   Lance la fenêtre IP camera depuis un chemin dans launch.cfg.
#
#   $cfg - table hash de configuration (de Check-Floppies)
#   $root  - chemin racine de la disquette
# ============================================================
function Start-IPCamera {
    param([hashtable]$cfg, [string]$root)

    # Chemin complet du programme de la caméra IP
    $exe = Resolve-ZiskbitPath $cfg.path $root
    Write-Log "  -> programme IP camera : $exe"

    if (-not (Test-Path $exe)) {
        Write-Log "  -> programme introuvable ($exe)"
        [System.Windows.Forms.MessageBox]::Show("Programme IP camera introuvable") | Out-Null
        return
    }

    # Title, largeur et hauteur (avec valeurs par défaut)
    $title = if ($cfg.window_title) { $cfg.window_title } else { "IP Camera" }
    $width  = ([int]$cfg.width + 0)          # défaut 800
    $height = ([int]$cfg.height + 0)         # défaut 600

    if ($width -lt 320) { $width = 320 }
    if ($height -lt 192) { $height = 192 }

    Write-Log "  -> ouverture de la fenêtre IP camera : $($title), ${width}x${height}"

    # Lancement immédiat du programme (pas d'attente visible)
    Start-Process $exe -ArgumentList "@($cfg.args -join ' ')"

    # Création de la fenêtre de contrôle redimensionnable avec bordures personnalisées (immediate, pas de chargement)
    Start-IPCameraWindow -Title $title -Width $width -Height $height
}

# ============================================================
# Fonction : Stop-IPCameraProcess
#   C:\Ziskbit\ipcamera_funcs.ipcamera_funcs.ps1
#   Arrête le processus IP camera en cours (double-clic sur la fenêtre).
#   Cette fonction est appelée automatiquement par Set-CameraVisible($false).
# ============================================================
