# -*- coding: utf-8 -*-
"""Notifications Windows (ballon de la zone de notification) de FloppyNexus.

Le meme visuel que le Lanceur : un ballon en bas a droite, quelques
secondes. Utilisable depuis n'importe quel script Python du projet.
Ne rien casser jamais : hors Windows ou en cas d'echec, la notification
est simplement perdue (la fonction appelee continue normalement).
"""

import base64
import os
import subprocess


def notifier(titre: str, message: str, erreur: bool = False) -> bool:
    """Affiche un ballon Windows ; False si indisponible (tests, Linux...)."""
    if os.name != "nt":
        return False
    try:
        icone = "Error" if erreur else "Information"
        titre_ps = "'" + str(titre).replace("'", "''") + "'"
        message_ps = "'" + str(message).replace("'", "''") + "'"
        script = (
            "Add-Type -AssemblyName System.Windows.Forms;"
            "Add-Type -AssemblyName System.Drawing;"
            "$n = New-Object System.Windows.Forms.NotifyIcon;"
            f"$n.Icon = [System.Drawing.SystemIcons]::{icone};"
            "$n.Visible = $true;"
            f"$n.BalloonTipTitle = {titre_ps};"
            f"$n.BalloonTipText = {message_ps};"
            "$n.ShowBalloonTip(4000);"
            "Start-Sleep -Seconds 5;"
            "$n.Dispose()"
        )
        encode = base64.b64encode(script.encode("utf-16-le")).decode("ascii")
        subprocess.Popen(
            ["powershell", "-NoProfile", "-NonInteractive", "-EncodedCommand", encode],
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        return True
    except Exception:
        return False
