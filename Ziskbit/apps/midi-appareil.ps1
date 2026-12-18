# Bascule l'etat d'un appareil MIDI (service midi-nexus, port 8416).
param([string]$Appareil)
try {
    Invoke-RestMethod -Method Post -Uri "http://127.0.0.1:8416/appareil" `
        -ContentType "application/json" `
        -Body ('{"appareil":"' + $Appareil + '"}') | Out-Null
} catch { }
