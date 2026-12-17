# =====================================================================
#  mettre-a-jour-cles-usb.ps1
#
#  A executer UNE FOIS apres avoir installe la nouvelle version rangee
#  de FloppyNexus (programmes dans C:\Floppy\apps, lanceur dans
#  C:\Floppy\lanceur).
#
#  Met a jour les launch.cfg de TOUTES les cles USB branchees :
#  les anciens chemins (C:\Floppy\lampe.py, C:\Floppy\ecrans.vbs,
#  C:\Floppy\musique.vbs, C:\Floppy\photos.vbs) deviennent
#  C:\Floppy\apps\<fichier>.
#
#  Utilisation :
#    powershell -ExecutionPolicy Bypass -File mettre-a-jour-cles-usb.ps1
# =====================================================================

$ErrorActionPreference = 'Stop'

# ancien nom de fichier -> nouvel emplacement relatif dans C:\Floppy
$Mapping = @{
    'lampe.py'    = 'apps\lampe.py'
    'ecrans.vbs'  = 'apps\ecrans.vbs'
    'musique.vbs' = 'apps\musique.vbs'
    'photos.vbs'  = 'apps\photos.vbs'
}

$lecteurs = Get-CimInstance Win32_LogicalDisk -Filter 'DriveType=2'
if (-not $lecteurs) {
    Write-Host 'Aucune cle USB detectee. Branchez vos disquettes puis relancez.'
    exit 0
}

$total = 0
foreach ($lecteur in $lecteurs) {
    $racine = $lecteur.DeviceID + '\'
    Write-Host ''
    Write-Host ("Lecteur {0} ({1})" -f $racine, $lecteur.VolumeName)

    # launch.cfg a la racine de la cle ou dans un sous-dossier de disquette
    $cfgs = Get-ChildItem -LiteralPath $racine -Filter 'launch.cfg' -Recurse -File -ErrorAction SilentlyContinue
    foreach ($cfg in $cfgs) {
        $contenu = Get-Content -LiteralPath $cfg.FullName -Raw -Encoding UTF8
        $avant = $contenu
        foreach ($ancien in $Mapping.Keys) {
            $nouveau = $Mapping[$ancien]
            $contenu = $contenu -replace [regex]::Escape("C:\Floppy\$ancien"), "C:\Floppy\$nouveau"
        }
        if ($contenu -ne $avant) {
            Set-Content -LiteralPath $cfg.FullName -Value $contenu -Encoding UTF8 -NoNewline
            Write-Host ("  mis a jour : {0}" -f $cfg.FullName)
            $total++
        } else {
            Write-Host ("  deja a jour : {0}" -f $cfg.FullName)
        }
    }
    if (-not $cfgs) { Write-Host '  aucun launch.cfg trouve' }
}

Write-Host ''
Write-Host ("Termine : {0} fichier(s) launch.cfg mis a jour." -f $total)
