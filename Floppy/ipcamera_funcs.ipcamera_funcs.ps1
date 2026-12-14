# Fenêtre de contrôle du mode caméra IP.
# Elle fournit une maquette ; aucun flux vidéo n'est inclus dans les fichiers fournis.

function Start-IPCameraWindow {
    [CmdletBinding()]
    param(
        [string]$Title = 'IP Camera',
        [ValidateRange(320, 10000)][int]$Width = 800,
        [ValidateRange(192, 10000)][int]$Height = 600,
        [bool]$HasApp = $false
    )

    if ($script:cameraWindow -and -not $script:cameraWindow.IsDisposed) {
        $script:cameraWindow.WindowState = [System.Windows.Forms.FormWindowState]::Normal
        $script:cameraWindow.Activate()
        return $script:cameraWindow
    }

    $form = New-Object System.Windows.Forms.Form
    $form.Text = $Title
    $form.ClientSize = [System.Drawing.Size]::new($Width, $Height)
    $form.MinimumSize = [System.Drawing.Size]::new(336, 230)
    $form.StartPosition = [System.Windows.Forms.FormStartPosition]::CenterScreen
    $form.FormBorderStyle = [System.Windows.Forms.FormBorderStyle]::Sizable
    $form.BackColor = [System.Drawing.Color]::FromArgb(34, 34, 40)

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
        $message.Text = "Camera application started.`r`nThe video feed is shown by that application.`r`nDouble-click here to close this panel."
    } else {
        $message.Text = "Camera test panel.`r`nNo video feed or camera application is configured.`r`nDouble-click here to close this panel."
    }
    $view.Controls.Add($message)
    $frame.Controls.Add($view)
    $form.Controls.Add($frame)

    $closeView = { $form.Close() }.GetNewClosure()
    $form.Add_DoubleClick($closeView)
    $message.Add_DoubleClick($closeView)
    $view.Add_DoubleClick($closeView)
    $frame.Add_DoubleClick($closeView)
    $form.Show()
    return $form
}

function Set-CameraVisible {
    param([bool]$Visible)
    if ($script:cameraWindow -and -not $script:cameraWindow.IsDisposed) {
        $script:cameraWindow.Visible = $Visible
    }
}
