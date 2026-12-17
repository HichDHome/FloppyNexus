# =====================================================================
#  ecrans.ps1 : bascule la disposition des ecrans
#
#  Mode "toggle" : chaque insertion de la disquette inverse l'etat
#     - plusieurs ecrans actifs  -> garde uniquement le WQHD
#     - un seul ecran actif      -> restaure la disposition 3 ecrans
#
#  Utilise le module PowerShell "DisplayConfig".
#  Installation (une seule fois) :
#     Install-Module DisplayConfig -Scope CurrentUser
#
#  Actions :
#     -Action toggle   (defaut) : bascule 3 ecrans <-> WQHD seul
#     -Action setup    : (re)cree les profils depuis la disposition actuelle
#     -Action single   : force le WQHD seul
#     -Action all      : force les 3 ecrans
#     -Action list     : affiche les ecrans detectes
#
#  Profils : <dossier du script>\ecrans\3-ecrans.xml et 1-ecran.xml
#  Journal : %TEMP%\ecrans.log
# =====================================================================

param(
    [ValidateSet('toggle', 'setup', 'single', 'all', 'list')]
    [string]$Action = 'toggle',

    # Resolution de l'ecran a conserver en mode solo.
    [int]$Width = 3440,
    [int]$Height = 1440
)

Add-Type -AssemblyName System.Windows.Forms
$ErrorActionPreference = 'Stop'

$root = $PSScriptRoot
if (-not $root) { $root = Split-Path -Parent $MyInvocation.MyCommand.Path }

$profileDir = Join-Path $root 'ecrans'
$allXml     = Join-Path $profileDir '3-ecrans.xml'
$oneXml     = Join-Path $profileDir '1-ecran.xml'
$log        = Join-Path $env:TEMP 'ecrans.log'

function Write-Log($msg) {
    $line = "{0:HH:mm:ss}  {1}" -f (Get-Date), $msg
    Add-Content -Path $log -Value $line
    Write-Host $line
}

function Show-Error($msg) {
    Write-Log "ERREUR : $msg"
    [System.Windows.Forms.MessageBox]::Show($msg, "Disquette ecrans", "OK", "Error") | Out-Null
}

function Import-DisplayModule {
    if (-not (Get-Module -ListAvailable DisplayConfig)) {
        throw "Le module PowerShell 'DisplayConfig' n'est pas installe. Ouvre PowerShell et lance :`n`nInstall-Module DisplayConfig -Scope CurrentUser"
    }
    Import-Module DisplayConfig -ErrorAction Stop
}

function Get-WqhdDisplay($config) {
    $info = @($config | Get-DisplayInfo)

    # 1) l'ecran actif dont la resolution correspond au WQHD
    $candidates = @($info | Where-Object {
        $_.Active -and $_.Mode -and $_.Mode.Width -eq $Width -and $_.Mode.Height -eq $Height
    })

    # 2) secours : l'ecran principal
    if ($candidates.Count -eq 0) {
        $candidates = @($info | Where-Object { $_.Active -and $_.Primary })
    }

    if ($candidates.Count -eq 0) {
        throw "Aucun ecran actif en ${Width}x${Height} et aucun ecran principal detecte."
    }

    return $candidates[0]
}

function New-Profiles {
    $all  = Get-DisplayConfig
    $info = @($all | Get-DisplayInfo)
    $active = @($info | Where-Object { $_.Active })

    if ($active.Count -lt 2) {
        throw "Il faut les 3 ecrans actifs pour creer le profil complet (actuellement $($active.Count) ecran(s))."
    }

    if (-not (Test-Path $profileDir)) {
        New-Item -ItemType Directory -Path $profileDir -Force | Out-Null
    }

    # Profil complet (3 ecrans), sauvegarde tel quel
    $all | Export-Clixml -Path $allXml

    # Profil solo : on desactive tous les autres ecrans
    $wqhd   = Get-WqhdDisplay $all
    $others = @($active | Where-Object { $_.DisplayId -ne $wqhd.DisplayId })

    Write-Log "Ecran conserve : $($wqhd.DisplayName) ($($wqhd.Mode.Width)x$($wqhd.Mode.Height), id $($wqhd.DisplayId))"
    Write-Log "Ecrans desactives : $((($others | ForEach-Object { $_.DisplayName }) -join ', '))"

    $single = $all | Disable-Display -DisplayId $others.DisplayId
    $single | Export-Clixml -Path $oneXml

    # Verification a blanc : le profil solo doit avoir exactement un ecran actif
    $check = @($single | Get-DisplayInfo | Where-Object { $_.Active })
    if ($check.Count -ne 1 -or $check[0].DisplayId -ne $wqhd.DisplayId) {
        throw "Le profil 'WQHD seul' n'est pas correct (verification interne)."
    }

    Write-Log "Profils enregistres dans $profileDir"
}

function Apply-Profile($path) {
    if (-not (Test-Path $path)) { throw "Profil introuvable : $path" }
    $config = Import-Clixml -Path $path
    $config | Use-DisplayConfig -AllowChanges -UpdateAdapterIds
}

function Get-ActiveCount {
    return @(Get-DisplayInfo | Where-Object { $_.Active }).Count
}

try {
    Import-DisplayModule

    if ($Action -eq 'list') {
        Get-DisplayInfo |
            Select-Object DisplayId, DisplayName, Active, Primary,
                @{n='Resolution'; e={ if ($_.Mode) { "$($_.Mode.Width)x$($_.Mode.Height)" } else { '' } }},
                @{n='Position'; e={ "$($_.Position.x),$($_.Position.y)" }} |
            Format-Table -AutoSize | Out-String -Width 160 | Write-Host
        return
    }

    if ($Action -eq 'setup') {
        New-Profiles
        return
    }

    # Les profils doivent exister ; sinon on les cree (il faut 3 ecrans actifs)
    if (-not (Test-Path $allXml) -or -not (Test-Path $oneXml)) {
        Write-Log "Profils absents : creation..."
        New-Profiles
    }

    if ($Action -eq 'single') {
        Apply-Profile $oneXml
        Write-Log "Bascule vers le WQHD seul."
        return
    }

    if ($Action -eq 'all') {
        Apply-Profile $allXml
        Write-Log "Bascule vers les 3 ecrans."
        return
    }

    # Mode toggle
    $count = Get-ActiveCount
    Write-Log "Ecrans actifs avant bascule : $count"

    if ($count -gt 1) {
        Apply-Profile $oneXml
        Write-Log "Bascule vers le WQHD seul."
    }
    else {
        Apply-Profile $allXml
        Write-Log "Bascule vers les 3 ecrans."
    }
}
catch {
    Show-Error $_.Exception.Message
    exit 1
}
