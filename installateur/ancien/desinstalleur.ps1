# =====================================================================
#  desinstalleur.ps1 - Desinstallation de FloppyNexus
#
#  Lance par "Desinstaller FloppyNexus.vbs". Interface graphique,
#  aucun terminal. Retire le demarrage automatique, la regle pare-feu
#  et supprime le dossier d'installation apres confirmation.
# =====================================================================

$ErrorActionPreference = 'Stop'

Add-Type -AssemblyName System.Windows.Forms

$CibleDefaut = 'C:\Floppy'
$NomRegle = 'FloppyNexus NFC'

$cible = $CibleDefaut
$reponse = [System.Windows.Forms.MessageBox]::Show(
    ("Desinstaller FloppyNexus du dossier {0} ?`r`n`r`nQuittez d'abord le lanceur (icone disquette dans la zone de notification, clic droit -> Quitter)." -f $CibleDefaut),
    'FloppyNexus', 'OKCancel', 'Question')
if ($reponse -ne 'OK') { exit 0 }

# 1. Raccourci de demarrage automatique
$raccourci = Join-Path ([Environment]::GetFolderPath('Startup')) 'FloppyNexus.lnk'
if (Test-Path -LiteralPath $raccourci) {
    Remove-Item -LiteralPath $raccourci -Force
    [System.Windows.Forms.MessageBox]::Show('Demarrage automatique retire.', 'FloppyNexus', 'OK', 'Information') | Out-Null
}

# 2. Regle pare-feu (confirmation admin demandee par Windows si presente)
$regle = Start-Process -FilePath 'netsh' -ArgumentList @(
    'advfirewall', 'firewall', 'delete', 'rule', ('"name={0}"' -f $NomRegle)
) -Verb RunAs -Wait -PassThru -ErrorAction SilentlyContinue
if ($regle) { [System.Windows.Forms.MessageBox]::Show('Regle pare-feu retiree.', 'FloppyNexus', 'OK', 'Information') | Out-Null }

# 3. Dossier d'installation
if (Test-Path -LiteralPath $cible) {
    # ferme les processus Python lances depuis le dossier d'installation
    Get-Process pythonw, python -ErrorAction SilentlyContinue |
        Where-Object { $_.Path -and $_.Path.StartsWith($cible, [System.StringComparison]::OrdinalIgnoreCase) } |
        Stop-Process -Force -ErrorAction SilentlyContinue
    try {
        Remove-Item -LiteralPath $cible -Recurse -Force
        [System.Windows.Forms.MessageBox]::Show('FloppyNexus desinstalle.', 'FloppyNexus', 'OK', 'Information') | Out-Null
    } catch {
        [System.Windows.Forms.MessageBox]::Show(
            ("Impossible de supprimer {0} : {1}`r`nQuittez le lanceur (icone disquette) puis supprimez le dossier." -f $cible, $_.Exception.Message),
            'FloppyNexus', 'OK', 'Warning') | Out-Null
    }
} else {
    [System.Windows.Forms.MessageBox]::Show(("Dossier {0} introuvable : rien a supprimer." -f $cible), 'FloppyNexus', 'OK', 'Information') | Out-Null
}
