# ============================================================
# ipcamera_funcs.ps1 - Fenetre de controle du mode camera IP
#
#   Charge par ziskbit-launcher.ps1 (mode type=ipcamera).
#   Fournit la fenetre de controle affichee a cote du flux
#   (VLC ou application dediee) :
#     - fenetre redimensionnable, bordure rouge d'identification
#     - icone dediee Ziskbit/apps/ziskbit-camera.ico
#     - identifiant Windows AppUserModelID "Ziskbit.CameraIP"
#     - double-clic n'importe ou dans la fenetre : fermeture
# ============================================================

Add-Type -AssemblyName System.Windows.Forms
Add-Type -AssemblyName System.Drawing

$script:cameraWindow = $null

# ------------------------------------------------------------
# Fonction : Set-ZiskbitCameraAppUserModelId
#   Attribue l'identifiant Windows "Ziskbit.CameraIP" au
#   processus, une seule fois, pour que la barre des taches
#   regroupe la fenetre camera sous l'identite Ziskbit.
# ------------------------------------------------------------
function Set-ZiskbitCameraAppUserModelId {
    if ($script:cameraAppUserModelIdDone) { return }
    $script:cameraAppUserModelIdDone = $true
    if (-not ('Ziskbit.Camera.NativeMethods' -as [type])) {
        Add-Type -Namespace Ziskbit.Camera -Name NativeMethods -MemberDefinition @'
[System.Runtime.InteropServices.DllImport("shell32.dll", SetLastError = true)]
public static extern int SetCurrentProcessExplicitAppUserModelID(
    [System.Runtime.InteropServices.MarshalAs(System.Runtime.InteropServices.UnmanagedType.LPWStr)] string AppID);
'@
    }
    try {
        [void][Ziskbit.Camera.NativeMethods]::SetCurrentProcessExplicitAppUserModelID('Ziskbit.CameraIP')
    } catch {
        # Non bloquant : la fenetre fonctionne sans identifiant dedie.
    }
}

# ------------------------------------------------------------
# Fonction : Get-ZiskbitCameraIcon
#   Renvoie l'icone dediee (ziskbit-camera.ico a cote du
#   script), ou $null si elle est introuvable.
# ------------------------------------------------------------
function Get-ZiskbitCameraIcon {
    $iconPath = Join-Path $PSScriptRoot 'ziskbit-camera.ico'
    if (Test-Path -LiteralPath $iconPath) {
        try { return New-Object System.Drawing.Icon($iconPath) } catch { return $null }
    }
    return $null
}

# ------------------------------------------------------------
# Fonction : Start-IPCameraWindow
#   Cree (ou ramene au premier plan) la fenetre de controle.
#
#   $Title   - titre de la fenetre ; le prefixe "Ziskbit · "
#              est ajoute s'il manque
#   $Width   - largeur en pixels (minimum 320)
#   $Height  - hauteur en pixels (minimum 192)
#   $HasApp  - vrai si un flux (VLC) ou une application est
#              lance a cote, pour adapter le message affiche
# ------------------------------------------------------------
function Start-IPCameraWindow {
    [CmdletBinding()]
    param(
        [string]$Title = 'IP Camera',
        [ValidateRange(320, 10000)][int]$Width = 800,
        [ValidateRange(192, 10000)][int]$Height = 600,
        [bool]$HasApp = $false
    )

    Set-ZiskbitCameraAppUserModelId

    # Fenetre deja ouverte : on la remet au premier plan.
    if ($script:cameraWindow -and -not $script:cameraWindow.IsDisposed) {
        $script:cameraWindow.WindowState = [System.Windows.Forms.FormWindowState]::Normal
        $script:cameraWindow.Activate()
        return $script:cameraWindow
    }

    if ($Title -notlike 'Ziskbit*') { $Title = "Ziskbit · $Title" }

    $form = New-Object System.Windows.Forms.Form
    $form.Text = $Title
    $form.ClientSize = [System.Drawing.Size]::new($Width, $Height)
    $form.MinimumSize = [System.Drawing.Size]::new(336, 230)
    $form.StartPosition = [System.Windows.Forms.FormStartPosition]::CenterScreen
    $form.FormBorderStyle = [System.Windows.Forms.FormBorderStyle]::Sizable
    $form.BackColor = [System.Drawing.Color]::FromArgb(34, 34, 40)
    $cameraIcon = Get-ZiskbitCameraIcon
    if ($cameraIcon) { $form.Icon = $cameraIcon }

    # Bordure rouge d'identification autour de la zone de vue.
    $frame = New-Object System.Windows.Forms.Panel
    $frame.Dock = [System.Windows.Forms.DockStyle]::Fill
    $frame.Padding = [System.Windows.Forms.Padding]::new(6)
    $frame.BackColor = [System.Drawing.Color]::FromArgb(180, 35, 45)

    $view = New-Object System.Windows.Forms.Panel
    $view.Dock = [System.Windows.Forms.DockStyle]::Fill
    $view.BackColor = [System.Drawing.Color]::FromArgb(24, 25, 30)

    $message = New-Object System.Windows.Forms.Label
    $message.Dock = [System.Windows.Forms.DockStyle]::Fill
    $message.TextAlign = [System.Drawing.ContentAlignment]::MiddleCenter
    $message.ForeColor = [System.Drawing.Color]::Gainsboro
    $message.Font = [System.Drawing.Font]::new('Segoe UI', 12)
    if ($HasApp) {
        $message.Text = "Camera IP active.`r`nLe flux video est affiche par l'application lancee a cote.`r`nDouble-cliquez ici pour fermer cette fenetre."
    } else {
        $message.Text = "Panneau de test camera.`r`nAucun flux video ni application configuree.`r`nDouble-cliquez ici pour fermer cette fenetre."
    }
    $view.Controls.Add($message)
    $frame.Controls.Add($view)
    $form.Controls.Add($frame)

    # Double-clic (fenetre, message ou zone de vue) : fermeture.
    $closeView = { $form.Close() }.GetNewClosure()
    $form.Add_DoubleClick($closeView)
    $message.Add_DoubleClick($closeView)
    $view.Add_DoubleClick($closeView)
    $frame.Add_DoubleClick($closeView)

    $form.Add_FormClosed({ $script:cameraWindow = $null })
    $form.Show()
    $script:cameraWindow = $form
    return $form
}

# ------------------------------------------------------------
# Fonction : Set-CameraVisible
#   Bascule la visibilite de la fenetre de controle.
# ------------------------------------------------------------
function Set-CameraVisible {
    param([bool]$Visible)
    if ($script:cameraWindow -and -not $script:cameraWindow.IsDisposed) {
        $script:cameraWindow.Visible = $Visible
    }
}
