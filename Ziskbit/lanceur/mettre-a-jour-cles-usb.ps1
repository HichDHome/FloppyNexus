# =====================================================================
#  mettre-a-jour-cles-usb.ps1
#
#  A executer UNE FOIS apres avoir installe la nouvelle version rangee
#  de Ziskbit (programmes dans C:\Ziskbit\apps, lanceur dans
#  C:\Ziskbit\lanceur).
#
#  Met a jour les launch.cfg de TOUTES les cles USB branchees :
#  les anciens chemins (C:\Ziskbit\lampe.py, C:\Ziskbit\ecrans.vbs,
#  C:\Floppy\ecrans.vbs, C:\Floppy\musique.vbs, ...) deviennent
#  C:\Ziskbit\apps\<fichier>, et tout reste C:\Floppy\... devient
#  C:\Ziskbit\...
#
#  Utilisation :
#    powershell -ExecutionPolicy Bypass -File mettre-a-jour-cles-usb.ps1
# =====================================================================

$ErrorActionPreference = 'Stop'

# ancien nom de fichier -> nouvel emplacement relatif dans C:\Ziskbit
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
        foreach ($racineAncienne in @('C:\Ziskbit', 'C:\Floppy')) {
            foreach ($ancien in $Mapping.Keys) {
                $nouveau = $Mapping[$ancien]
                $contenu = $contenu -replace [regex]::Escape("$racineAncienne\$ancien"), "C:\Ziskbit\$nouveau"
            }
        }
        $contenu = $contenu -replace [regex]::Escape('C:\Floppy\'), 'C:\Ziskbit\'
        if ($contenu -ne $avant) {
            # UTF-8 sans BOM : Set-Content -Encoding UTF8 (PS 5.1) ajoute un BOM
            # qui ferait perdre la 1re clé au rechargement du cfg par le lanceur.
            [System.IO.File]::WriteAllText($cfg.FullName, $contenu)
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
