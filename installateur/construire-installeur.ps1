# =====================================================================
#  construire-installeur.ps1 - Construit FloppyNexus-Setup.exe sur ce PC
#
#  Lance par "Construire l'installeur.vbs" (double-clic, aucun terminal).
#  Tout se fait ici, sans GitHub :
#    1. copie du programme (dossier Floppy) dans installateur\build ;
#    2. telechargements : Python embarque, bibliotheques, Rainmeter
#       (via preparer-build.ps1 ; aucun Python requis sur ce PC) ;
#    3. installation de NSIS si besoin (outil de compilation gratuit) ;
#    4. compilation de installateur\FloppyNexus-Setup.exe.
#
#  Une connexion internet est necessaire (telechargements, une fois).
# =====================================================================

$ErrorActionPreference = 'Stop'
$ProgressPreference = 'SilentlyContinue'

Add-Type -AssemblyName System.Windows.Forms
Add-Type -AssemblyName System.Drawing

$Ici    = $PSScriptRoot
$Racine = Split-Path $Ici -Parent
$Build  = Join-Path $Ici 'build'

[System.Windows.Forms.Application]::EnableVisualStyles()

$form = New-Object System.Windows.Forms.Form
$form.Text = 'Construction de l''installeur FloppyNexus'
$form.Size = New-Object System.Drawing.Size(560, 300)
$form.StartPosition = 'CenterScreen'
$form.FormBorderStyle = 'FixedDialog'
$form.MaximizeBox = $false

$etat = New-Object System.Windows.Forms.Label
$etat.Text = 'Preparation...'
$etat.Location = New-Object System.Drawing.Point(16, 14)
$etat.Size = New-Object System.Drawing.Size(510, 22)
$form.Controls.Add($etat)

$pbar = New-Object System.Windows.Forms.ProgressBar
$pbar.Location = New-Object System.Drawing.Point(16, 42)
$pbar.Size = New-Object System.Drawing.Size(510, 20)
$pbar.Style = 'Marquee'
$pbar.MarqueeAnimationSpeed = 30
$form.Controls.Add($pbar)

$log = New-Object System.Windows.Forms.TextBox
$log.Multiline = $true
$log.ReadOnly = $true
$log.ScrollBars = 'Vertical'
$log.Font = New-Object System.Drawing.Font('Consolas', 9)
$log.Location = New-Object System.Drawing.Point(16, 74)
$log.Size = New-Object System.Drawing.Size(510, 170)
$form.Controls.Add($log)

function Journal {
    param([string]$Message)
    $log.AppendText(("> {0}" -f $Message) + [Environment]::NewLine)
    $log.SelectionStart = $log.TextLength
    $log.ScrollToCaret()
    $form.Refresh()
    [System.Windows.Forms.Application]::DoEvents()
}

function Chercher-Makensis {
    $candidats = @(
        (Join-Path $env:ProgramFiles (Join-Path 'NSIS' 'makensis.exe')),
        (Join-Path ${env:ProgramFiles(x86)} (Join-Path 'NSIS' 'makensis.exe'))
    )
    foreach ($c in $candidats) { if (Test-Path -LiteralPath $c) { return $c } }
    return $null
}

$form.Show()
$form.Refresh()

try {
    # 1. Copie du programme --------------------------------------------
    $etat.Text = '1/4 - Copie du programme...'
    Journal 'Copie du dossier Floppy vers installateur\build\programme...'
    $programme = Join-Path $Build 'programme'
    if (Test-Path -LiteralPath $programme) { Remove-Item -LiteralPath $programme -Recurse -Force }
    Copy-Item -Path (Join-Path $Racine 'Floppy') -Destination $programme -Recurse -Force

    # 2. Telechargements -------------------------------------------------
    $etat.Text = '2/4 - Telechargements (Python embarque, bibliotheques, Rainmeter)...'
    Journal 'Cela prend une a deux minutes (internet requis)...'
    & (Join-Path $Ici 'preparer-build.ps1')

    # 3. NSIS --------------------------------------------------------------
    $makensis = Chercher-Makensis
    if (-not $makensis) {
        $etat.Text = '3/4 - Installation de NSIS (une seule fois)...'
        Journal 'NSIS est introuvable ; installation automatique...'
        $installe = $false
        try {
            Journal 'Essai via winget (Windows)...'
            Start-Process -FilePath 'winget' `
                -ArgumentList @('install', '--id', 'NSIS.NSIS', '--silent',
                                '--accept-package-agreements', '--accept-source-agreements') `
                -Wait -WindowStyle Hidden
            $installe = $true
        } catch {
            Journal ('winget indisponible ({0})' -f $_.Exception.Message)
        }
        $makensis = Chercher-Makensis
        if (-not $makensis) {
            Journal 'Essai via l''installeur officiel nsis.sourceforge.io...'
            $setup = Join-Path $env:TEMP 'nsis-3.11-setup.exe'
            Invoke-WebRequest -Uri 'https://prdownloads.sourceforge.net/nsis/nsis-3.11-setup.exe' `
                -OutFile $setup -UseBasicParsing
            $tete = [System.IO.File]::ReadAllBytes($setup)
            if ($tete.Length -lt 2 -or $tete[0] -ne 0x4D -or $tete[1] -ne 0x5A) {
                throw "Telechargement de NSIS invalide. Installez-le a la main depuis https://nsis.sourceforge.io puis relancez ce script."
            }
            Journal 'Confirmation Windows (UAC) : acceptez pour installer NSIS...'
            Start-Process -FilePath $setup -ArgumentList '/S' -Verb RunAs -Wait
            $makensis = Chercher-Makensis
        }
        if (-not $makensis) { throw 'NSIS introuvable apres installation ; relancez ce script.' }
    }
    Journal ("NSIS trouve : {0}" -f $makensis)

    # 4. Compilation -------------------------------------------------------
    $etat.Text = '4/4 - Compilation de FloppyNexus-Setup.exe...'
    Journal 'Compilation NSIS en cours...'
    $logOut = Join-Path $env:TEMP 'floppynexus-makensis.log'
    $p = Start-Process -FilePath $makensis -ArgumentList 'FloppyNexus.nsi' `
        -WorkingDirectory $Ici -Wait -PassThru -WindowStyle Hidden `
        -RedirectStandardOutput $logOut -RedirectStandardError (Join-Path $env:TEMP 'floppynexus-makensis-err.log')
    if ($p.ExitCode -ne 0) { throw ("makensis a echoue (code {0}) ; journal : {1}" -f $p.ExitCode, $logOut) }
    $exe = Join-Path $Ici 'FloppyNexus-Setup.exe'
    if (-not (Test-Path -LiteralPath $exe)) { throw ("L'exe n'a pas ete produit ; journal : {0}" -f $logOut) }

    $etat.Text = 'Termine !'
    Journal ("Installeur construit : {0}" -f $exe)
    $pbar.Visible = $false
    [System.Windows.Forms.MessageBox]::Show(
        ("FloppyNexus-Setup.exe est construit !`r`n`r`nFichier : {0}`r`n`r`nDistribuez ce fichier seul : il contient tout (programme, Python, bibliotheques, Rainmeter)." -f $exe),
        'FloppyNexus', 'OK', 'Information') | Out-Null
    Start-Process explorer.exe ("/select,""{0}""" -f $exe)
    $form.Close()
} catch {
    $etat.Text = 'Echec'
    $pbar.Visible = $false
    Journal ("ERREUR : {0}" -f $_.Exception.Message)
    [System.Windows.Forms.MessageBox]::Show(
        ("La construction a echoue : {0}`r`n`r`nVerifiez votre connexion internet puis relancez." -f $_.Exception.Message),
        'FloppyNexus', 'OK', 'Error') | Out-Null
}
