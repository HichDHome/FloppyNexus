# Game Roulette - lance un jeu aléatoire dans Playnite
$PlaynitePaths = @(
    "$env:LOCALAPPDATA\Playnite\Playnite.DesktopApp.exe",
    "$env:ProgramFiles\Playnite\Playnite.exe",
    "${env:ProgramFiles(x86)}\Playnite\Playnite.exe"
)

foreach ($Path in $PlaynitePaths) {
    if (Test-Path $Path) {
        # Masquer les doublons dans Playnite
        $Args = @("HideDuplicates=true", "randomgame")
        Start-Process -FilePath $Path -ArgumentList $Args
        exit 0
    }
}
Write-Host "Playnite est introuvable : verifie son installation."
exit 1