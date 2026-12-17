# =====================================================================
#  musique.ps1 : jukebox Windows Media Player
#
#  - joue TOUTE ta bibliotheque WMP en ordre aleatoire (et en boucle)
#  - le volume monte progressivement, de 0 jusqu'au volume voulu
#  - quand on retire la disquette : fondu sonore puis arret
#
#  Parametres (tous optionnels) :
#     -Drive A:      lecteur de la disquette. La musique s'arrete avec un
#                    fondu quand tu la retires. Vide = ne s'arrete jamais.
#     -Volume 60     volume final, de 0 a 100
#     -Rampe 30      duree de la montee du volume, en secondes
#     -Fondu 4       duree du fondu a l'arret, en secondes
#     -Dossier ...   dossier de musique de secours (si la bibliotheque WMP
#                    est vide). Par defaut : ton dossier Musique.
#
#  Journal : %TEMP%\musique.log
# =====================================================================

param(
    [string]$Drive   = "",
    [int]$Volume     = 60,
    [int]$Rampe      = 30,
    [int]$Fondu      = 4,
    [string]$Dossier = [Environment]::GetFolderPath("MyMusic")
)

Add-Type -AssemblyName System.Windows.Forms

# Garde-fous sur les valeurs
$Volume = [Math]::Min(100, [Math]::Max(0, $Volume))
if ($Drive -and -not $Drive.EndsWith(":")) { $Drive = $Drive + ":" }

# Journal
$log = Join-Path $env:TEMP "musique.log"
function Write-Log($msg) {
    $line = "{0:HH:mm:ss}  {1}" -f (Get-Date), $msg
    Write-Host $line
    Add-Content -Path $log -Value $line
}

# ---------------------------------------------------------------------
#  Wait-Ms : attend N millisecondes TOUT EN traitant les messages Windows.
#  Le lecteur WMP a besoin que ces messages soient traites pour avancer
#  (ouvrir un morceau, demarrer la lecture...) ; un simple Start-Sleep
#  les bloquerait.
# ---------------------------------------------------------------------
function Wait-Ms($ms) {
    $fin = (Get-Date).AddMilliseconds($ms)
    while ((Get-Date) -lt $fin) {
        [System.Windows.Forms.Application]::DoEvents()
        Start-Sleep -Milliseconds 20
    }
}

# Instance unique : si la musique tourne deja (ou finit son fondu), on
# attend jusqu'a 15 s que l'ancienne instance se termine
Write-Log "Script lance"
$mutex = New-Object System.Threading.Mutex($false, "Local\JukeboxDisquette")
if (-not $mutex.WaitOne(15000)) {
    Write-Log "Une autre instance de musique.ps1 tourne deja : abandon"
    exit
}

# ---------------------------------------------------------------------
#  Test-Disk : la disquette est-elle encore dans le lecteur ?
#  (sans -Drive, on considere qu'elle y est toujours)
# ---------------------------------------------------------------------
function Test-Disk {
    if (-not $Drive) { return $true }
    $d = Get-CimInstance Win32_LogicalDisk -Filter "DeviceID='$Drive'" -ErrorAction SilentlyContinue
    return [bool]($d -and $d.Size)
}

$wmp = $null
try {
    Write-Log "Demarrage (volume final $Volume, montee $Rampe s, lecteur '$Drive')"

    # --- Moteur Windows Media Player (sans fenetre) ---
    $wmp = New-Object -ComObject WMPlayer.OCX.7
    $wmp.settings.autoStart = $false
    $wmp.settings.mute = $false
    $wmp.settings.volume = 0                  # on part du silence
    $wmp.settings.setMode("shuffle", $true)   # ordre aleatoire
    $wmp.settings.setMode("loop", $true)      # en boucle

    # --- Bibliotheque WMP : tous les fichiers audio ---
    $pl = $wmp.mediaCollection.getByAttribute("MediaType", "Audio")

    # --- Secours : si la bibliotheque est vide, on lit le dossier Musique ---
    if ($pl.count -eq 0) {
        Write-Log "Bibliotheque WMP vide, lecture du dossier $Dossier"
        $pl = $wmp.newPlaylist("Jukebox", "")
        Get-ChildItem -Path $Dossier -Recurse -File -ErrorAction SilentlyContinue |
            Where-Object { $_.Extension -match '^\.(mp3|wma|flac|m4a|wav|ogg|aac)$' } |
            ForEach-Object { $pl.appendItem($wmp.newMedia($_.FullName)) }
    }
    if ($pl.count -eq 0) { throw "aucune musique trouvee (bibliotheque WMP et dossier $Dossier)" }
    Write-Log "$($pl.count) morceaux charges"

    # --- Lecture ---
    $wmp.currentPlaylist = $pl
    $wmp.controls.play()

    # Verification : le lecteur joue-t-il vraiment ? (3 = lecture en cours)
    Wait-Ms 2000
    Write-Log "Etat du lecteur : $($wmp.playState) (3 = lecture) ; morceau : $($wmp.currentMedia.name)"

    # --- Montee progressive du volume (courbe douce, lente au debut et a la fin) ---
    $debut   = Get-Date
    $dernier = -1
    $n       = 0
    while ($true) {
        $t = ((Get-Date) - $debut).TotalSeconds / [Math]::Max($Rampe, 1)
        if ($t -ge 1) { break }
        $e = $t * $t * (3 - 2 * $t)
        $v = [int][Math]::Round($e * $Volume)
        if ($v -ne $dernier) { $wmp.settings.volume = $v; $dernier = $v }
        $n++
        if ($n % 20 -eq 0 -and -not (Test-Disk)) { break }   # disquette retiree pendant la montee
        Wait-Ms 100
    }
    if (Test-Disk) {
        $wmp.settings.volume = $Volume
        Write-Log "Volume final atteint ($Volume) ; etat du lecteur : $($wmp.playState) ; morceau : $($wmp.currentMedia.name)"
    }

    # --- La musique joue tant que la disquette reste dans le lecteur ---
    # (environ toutes les 30 s, on note l'etat du lecteur dans le journal)
    $i = 0
    while (Test-Disk) {
        Wait-Ms 2000
        $i++
        if ($i % 15 -eq 0) {
            Write-Log "Etat du lecteur : $($wmp.playState) ; morceau : $($wmp.currentMedia.name)"
        }
    }

    # --- Disquette retiree : fondu sonore puis arret ---
    Write-Log "Disquette retiree, fondu de $Fondu s"
    $v0    = $wmp.settings.volume
    $debut = Get-Date
    while ($true) {
        $t = ((Get-Date) - $debut).TotalSeconds / [Math]::Max($Fondu, 1)
        if ($t -ge 1) { break }
        $wmp.settings.volume = [int][Math]::Round($v0 * (1 - $t * $t * (3 - 2 * $t)))
        Wait-Ms 100
    }
    $wmp.controls.stop()
    Write-Log "Termine"

} catch {
    Write-Log "ERREUR : $($_.Exception.Message)"
} finally {
    if ($wmp) {
        try { $wmp.close() } catch { }
        [void][System.Runtime.InteropServices.Marshal]::ReleaseComObject($wmp)
    }
    try { $mutex.ReleaseMutex() } catch { }
}
