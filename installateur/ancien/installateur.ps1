# =====================================================================
#  installateur.ps1 - Assistant d'installation de FloppyNexus
#
#  Interface graphique pure (WinForms), lancee par "Installer FloppyNexus.vbs".
#  Aucun terminal, aucune fenetre noire, aucun Python a installer a la main :
#  l'assistant telecharge un Python "embarque" (distribution officielle
#  python.org) dans le dossier d'installation et n'installe que les
#  bibliotheques des composants coches.
#
#  Source des fichiers installes : le sous-dossier "Floppy" a cote de ce script.
# =====================================================================

$ErrorActionPreference = 'Stop'
$ProgressPreference = 'SilentlyContinue'

Add-Type -AssemblyName System.Windows.Forms
Add-Type -AssemblyName System.Drawing

$script:Source = Join-Path $PSScriptRoot 'Floppy'
if (-not (Test-Path -LiteralPath $script:Source)) {
    [System.Windows.Forms.MessageBox]::Show(
        ("Dossier 'Floppy' introuvable a cote de l'installeur : {0}" -f $script:Source),
        'FloppyNexus', 'OK', 'Error') | Out-Null
    exit 1
}

# --- Telechargements officiels -----------------------------------------
$PythonVersion = '3.12.8'
$PythonZipUrl  = "https://www.python.org/ftp/python/$PythonVersion/python-$PythonVersion-embed-amd64.zip"
$GetPipUrl     = 'https://bootstrap.pypa.io/get-pip.py'
$RainmeterUrl  = 'https://www.rainmeter.net/release/Rainmeter-4.5.18.exe'
$RainmeterSite = 'https://www.rainmeter.net/'

# --- Composants et leurs bibliotheques pip ------------------------------
$PaquetsComposants = [ordered]@{
    'chkTuya'   = @('tinytuya')
    'chkPhotos' = @('pillow', 'pillow-heif')
    'chkDaikin' = @('aiohttp')
    'chkNfc'    = @('qrcode')
}

# ------------------------------------------------------------------------
#  Journal
# ------------------------------------------------------------------------

function Log {
    param([string]$Message)
    $txtLog.AppendText(("[{0}] {1}" -f (Get-Date -Format 'HH:mm:ss'), $Message) + [Environment]::NewLine)
    $txtLog.SelectionStart = $txtLog.TextLength
    $txtLog.ScrollToCaret()
    $form.Refresh()
    [System.Windows.Forms.Application]::DoEvents()
}

# ------------------------------------------------------------------------
#  Etapes d'installation
# ------------------------------------------------------------------------

function Get-Fichier {
    param([string]$Url, [string]$Destination)
    Log ("Telechargement : {0}" -f $Url)
    Invoke-WebRequest -Uri $Url -OutFile $Destination -UseBasicParsing
}

function Copy-Programme {
    param([string]$Cible)
    Log ("Copie du programme vers {0} ..." -f $Cible)
    New-Item -ItemType Directory -Force -Path $Cible | Out-Null
    Copy-Item -Path (Join-Path $script:Source '*') -Destination $Cible -Recurse -Force -Exclude '*.log'
}

function Install-PythonEmbarque {
    param([string]$Cible)
    $runtime = Join-Path $Cible 'runtime\Python'
    $python  = Join-Path $runtime 'python.exe'
    if (Test-Path -LiteralPath $python) {
        Log ("Python embarque deja present : {0}" -f $runtime)
        return $runtime
    }
    New-Item -ItemType Directory -Force -Path $runtime | Out-Null
    $zip = Join-Path $env:TEMP ("python-{0}-embed-amd64.zip" -f $PythonVersion)
    Get-Fichier $PythonZipUrl $zip
    Log ("Extraction de Python dans {0} ..." -f $runtime)
    Expand-Archive -LiteralPath $zip -DestinationPath $runtime -Force

    # Active site-packages dans la distribution embarquee (sinon pip est inutilisable)
    $pth = Get-ChildItem -LiteralPath $runtime -Filter 'python*._pth' | Select-Object -First 1
    if (-not $pth) { throw ("Fichier ._pth introuvable dans {0}" -f $runtime) }
    $contenu = Get-Content -LiteralPath $pth.FullName -Raw
    $contenu = $contenu -replace '(?m)^#import\s+site\s*$', ("Lib\site-packages{0}import site" -f [Environment]::NewLine)
    Set-Content -LiteralPath $pth.FullName -Value $contenu -Encoding ASCII

    $getpip = Join-Path $env:TEMP 'get-pip.py'
    Get-Fichier $GetPipUrl $getpip
    Log 'Installation de pip (quelques secondes, rien a faire)...'
    $p = Start-Process -FilePath $python -ArgumentList @(('"{0}"' -f $getpip), '--no-warn-script-location') -Wait -PassThru -WindowStyle Hidden
    if ($p.ExitCode -ne 0) { throw ("get-pip.py a echoue (code {0})" -f $p.ExitCode) }
    Log 'Python embarque pret.'
    return $runtime
}

function Install-Paquets {
    param([string]$Runtime, [string[]]$Paquets)
    $python = Join-Path $Runtime 'python.exe'
    foreach ($paquet in $Paquets) {
        Log ("Installation de {0} ..." -f $paquet)
        $p = Start-Process -FilePath $python -ArgumentList @('-m', 'pip', 'install', '--no-warn-script-location', $paquet) -Wait -PassThru -WindowStyle Hidden
        if ($p.ExitCode -ne 0) { throw ("pip a echoue pour {0} (code {1})" -f $paquet, $p.ExitCode) }
    }
    Log 'Bibliotheques installees.'
}

function New-RaccourciDemarrage {
    param([string]$Cible)
    $vbs = Join-Path $Cible 'lanceur-disquettes.vbs'
    if (-not (Test-Path -LiteralPath $vbs)) { throw ("lanceur-disquettes.vbs introuvable dans {0}" -f $Cible) }
    $ws = New-Object -ComObject WScript.Shell
    $lnk = $ws.CreateShortcut((Join-Path ([Environment]::GetFolderPath('Startup')) 'FloppyNexus.lnk'))
    $lnk.TargetPath = Join-Path $env:SystemRoot 'System32\wscript.exe'
    $lnk.Arguments  = '"{0}"' -f $vbs
    $lnk.WorkingDirectory = $Cible
    $lnk.Description = 'Demarre FloppyNexus avec Windows'
    $lnk.Save()
    Log 'Raccourci de demarrage automatique cree (shell:startup).'
}

function Add-ReglePareFeu {
    param([string]$PythonW)
    Log 'Ajout de la regle pare-feu (Windows demandera une confirmation) ...'
    $netshArgs = @(
        'advfirewall', 'firewall', 'add', 'rule',
        '"name=FloppyNexus NFC"', 'dir=in', 'action=allow',
        ('"program={0}"' -f $PythonW), 'enable=yes', 'profile=private'
    )
    $p = Start-Process -FilePath 'netsh' -ArgumentList $netshArgs -Verb RunAs -Wait -PassThru
    if ($p.ExitCode -ne 0) { throw ("netsh a refuse la regle (code {0})" -f $p.ExitCode) }
    Log 'Regle pare-feu ajoutee (reseaux prives uniquement).'
}

function Install-Rainmeter {
    $exe = Join-Path $env:TEMP 'Rainmeter-Setup.exe'
    try {
        Get-Fichier $RainmeterUrl $exe
    } catch {
        Start-Process $RainmeterSite
        throw "Telechargement de Rainmeter impossible. La page de telechargement officielle vient de s'ouvrir : lancez l'installation depuis la."
    }
    Log "Lancement de l'installeur Rainmeter (suivez ses ecrans) ..."
    Start-Process -FilePath $exe -Wait
    Log 'Rainmeter installe.'
}

function Get-PythonWExistant {
    # pythonw.exe hors installation fraiche (reinstallation, Python deja la)
    $locaux = @(
        (Join-Path $env:LOCALAPPDATA 'Programs\Python\Python312\pythonw.exe'),
        (Join-Path $env:ProgramFiles 'Python312\pythonw.exe')
    )
    foreach ($c in $locaux) { if (Test-Path -LiteralPath $c) { return $c } }
    $cmd = Get-Command 'pythonw.exe' -ErrorAction SilentlyContinue | Select-Object -First 1
    if ($cmd) { return $cmd.Source }
    return $null
}

# ------------------------------------------------------------------------
#  Interface graphique
# ------------------------------------------------------------------------

[System.Windows.Forms.Application]::EnableVisualStyles()

$form = New-Object System.Windows.Forms.Form
$form.Text = 'Installation de FloppyNexus'
$form.Size = New-Object System.Drawing.Size(680, 640)
$form.StartPosition = 'CenterScreen'
$form.FormBorderStyle = 'FixedDialog'
$form.MaximizeBox = $false

$lblIntro = New-Object System.Windows.Forms.Label
$lblIntro.Text = "Cet assistant installe FloppyNexus sur ce PC. Cochez ce que vous voulez utiliser, puis cliquez sur Installer.`r`nAucun terminal, aucun Python a installer : tout est fait pour vous."
$lblIntro.Location = New-Object System.Drawing.Point(16, 12)
$lblIntro.Size = New-Object System.Drawing.Size(630, 40)
$form.Controls.Add($lblIntro)

$lblCible = New-Object System.Windows.Forms.Label
$lblCible.Text = 'Dossier d''installation :'
$lblCible.Location = New-Object System.Drawing.Point(16, 60)
$lblCible.AutoSize = $true
$form.Controls.Add($lblCible)

$txtCible = New-Object System.Windows.Forms.TextBox
$txtCible.Text = 'C:\Floppy'
$txtCible.Location = New-Object System.Drawing.Point(150, 56)
$txtCible.Size = New-Object System.Drawing.Size(430, 23)
$form.Controls.Add($txtCible)

$btnCible = New-Object System.Windows.Forms.Button
$btnCible.Text = 'Parcourir...'
$btnCible.Location = New-Object System.Drawing.Point(590, 55)
$btnCible.Size = New-Object System.Drawing.Size(70, 25)
$btnCible.Add_Click({
    $fbd = New-Object System.Windows.Forms.FolderBrowserDialog
    $fbd.Description = 'Choisissez le dossier d''installation de FloppyNexus'
    $fbd.SelectedPath = $txtCible.Text
    if ($fbd.ShowDialog($form) -eq 'OK') { $txtCible.Text = $fbd.SelectedPath }
})
$form.Controls.Add($btnCible)

$grpComposants = New-Object System.Windows.Forms.GroupBox
$grpComposants.Text = 'Composants a installer'
$grpComposants.Location = New-Object System.Drawing.Point(16, 90)
$grpComposants.Size = New-Object System.Drawing.Size(630, 150)
$form.Controls.Add($grpComposants)

$chk = @{}

function New-CaseComposant {
    param([string]$Nom, [string]$Libelle, [bool]$Cochee, [int]$X, [int]$Y, [System.Windows.Forms.Control]$Parent)
    $c = New-Object System.Windows.Forms.CheckBox
    $c.Text = $Libelle
    $c.Location = New-Object System.Drawing.Point($X, $Y)
    $c.AutoSize = $true
    $c.Checked = $Cochee
    $Parent.Controls.Add($c)
    $chk[$Nom] = $c
}

New-CaseComposant 'chkTuya'   'Eclairage Tuya / LSC (lampe.py, cours.py, interface lumiere)' $true 20 26 $grpComposants
New-CaseComposant 'chkPhotos' 'Photos du telephone (import + album HTML)'                    $true 20 52 $grpComposants
New-CaseComposant 'chkDaikin' 'Climat Daikin (tableau de bord)'                              $true 20 78 $grpComposants
New-CaseComposant 'chkNfc'    'Serveur NFC et QR codes (lancements par telephone)'           $true 20 104 $grpComposants

$grpOptions = New-Object System.Windows.Forms.GroupBox
$grpOptions.Text = 'Options'
$grpOptions.Location = New-Object System.Drawing.Point(16, 250)
$grpOptions.Size = New-Object System.Drawing.Size(630, 130)
$form.Controls.Add($grpOptions)

New-CaseComposant 'chkDemarrage' 'Demarrer FloppyNexus automatiquement avec Windows' $true 20 26 $grpOptions
New-CaseComposant 'chkPareFeu'   'Autoriser le serveur NFC dans le pare-feu (reseaux prives, demande une confirmation Windows)' $false 20 52 $grpOptions
New-CaseComposant 'chkRainmeter' 'Installer Rainmeter (telecharge l''installeur officiel rainmeter.net, pour personnaliser le bureau)' $false 20 78 $grpOptions

$btnInstaller = New-Object System.Windows.Forms.Button
$btnInstaller.Text = 'Installer'
$btnInstaller.Location = New-Object System.Drawing.Point(16, 392)
$btnInstaller.Size = New-Object System.Drawing.Size(120, 32)
$form.Controls.Add($btnInstaller)

$pbar = New-Object System.Windows.Forms.ProgressBar
$pbar.Location = New-Object System.Drawing.Point(150, 398)
$pbar.Size = New-Object System.Drawing.Size(496, 20)
$pbar.Style = 'Marquee'
$pbar.MarqueeAnimationSpeed = 30
$pbar.Visible = $false
$form.Controls.Add($pbar)

$txtLog = New-Object System.Windows.Forms.TextBox
$txtLog.Multiline = $true
$txtLog.ReadOnly = $true
$txtLog.ScrollBars = 'Vertical'
$txtLog.Font = New-Object System.Drawing.Font('Consolas', 9)
$txtLog.Location = New-Object System.Drawing.Point(16, 436)
$txtLog.Size = New-Object System.Drawing.Size(630, 150)
$form.Controls.Add($txtLog)

# ------------------------------------------------------------------------
#  Clic sur Installer
# ------------------------------------------------------------------------

$btnInstaller.Add_Click({
    $btnInstaller.Enabled = $false
    $pbar.Visible = $true
    try {
        $cible = $txtCible.Text.Trim()
        if (-not $cible) { throw "Choisissez un dossier d'installation." }
        if ($cible -eq $script:Source -or $script:Source.StartsWith($cible, [System.StringComparison]::OrdinalIgnoreCase)) {
            throw "Le dossier d'installation doit etre different du dossier source ($($script:Source))."
        }

        $paquets = @()
        foreach ($nom in $PaquetsComposants.Keys) {
            if ($chk[$nom].Checked) { $paquets += $PaquetsComposants[$nom] }
        }

        # 1. Fichiers du programme
        Copy-Programme $cible

        # 2. Python embarque + bibliotheques des composants coches
        $runtime = $null
        if ($paquets.Count -gt 0) {
            if (-not [Environment]::Is64BitOperatingSystem) {
                throw 'Les bibliotheques requierent Windows 64 bits (Python embarque officiel).'
            }
            Log 'Installation du Python embarque (aucune action requise)...'
            $runtime = Install-PythonEmbarque $cible
            Install-Paquets $runtime $paquets
        }

        # 3. Demarrage automatique
        if ($chk['chkDemarrage'].Checked) { New-RaccourciDemarrage $cible }

        # 4. Pare-feu pour le serveur NFC
        if ($chk['chkPareFeu'].Checked) {
            $pythonw = $null
            if ($runtime) { $pythonw = Join-Path $runtime 'pythonw.exe' }
            if (-not ($pythonw -and (Test-Path -LiteralPath $pythonw))) { $pythonw = Get-PythonWExistant }
            if (-not $pythonw) { throw 'Pare-feu : aucun pythonw.exe trouve. Installez au moins un composant.' }
            Add-ReglePareFeu $pythonw
        }

        # 5. Rainmeter (optionnel)
        if ($chk['chkRainmeter'].Checked) { Install-Rainmeter }

        Log 'Installation terminee.'
        $pbar.Visible = $false
        $reponse = [System.Windows.Forms.MessageBox]::Show(
            "Installation terminee !`r`n`r`nLancer FloppyNexus maintenant ?",
            'FloppyNexus', 'YesNo', 'Information')
        if ($reponse -eq 'Yes') {
            Start-Process -FilePath (Join-Path $env:SystemRoot 'System32\wscript.exe') `
                -ArgumentList ('"{0}"' -f (Join-Path $cible 'lanceur-disquettes.vbs')) `
                -WorkingDirectory $cible
            $form.Close()
        }
    } catch {
        $pbar.Visible = $false
        Log ("ERREUR : {0}" -f $_.Exception.Message)
        [System.Windows.Forms.MessageBox]::Show(
            ("L'installation a echoue : {0}`r`n`r`nVerifiez votre connexion internet puis relancez l'assistant." -f $_.Exception.Message),
            'FloppyNexus', 'OK', 'Error')
    } finally {
        $btnInstaller.Enabled = $true
    }
})

[void]$form.ShowDialog()
