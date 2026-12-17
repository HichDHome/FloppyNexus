# -*- coding: utf-8 -*-
"""Notifications Windows (ballon de la zone de notification) de Ziskbit.

Le meme visuel que le Lanceur : un ballon en bas a droite, quelques
secondes. Utilisable depuis n'importe quel script Python du projet.
Ne rien casser jamais : hors Windows ou en cas d'echec, la notification
est simplement perdue (la fonction appelee continue normalement).
"""

import base64
import json
import os
import subprocess
import time
from pathlib import Path

FICHIER_CONFIG = Path(os.environ.get("LOCALAPPDATA", str(Path.home()))) / "Ziskbit" / "notifications.json"
_cache = {"quand": 0.0, "cfg": {}}

# Anti-saturation : un ballon par service toutes les 10 s, 6 par minute au
# maximum tous services confondus (chaque ballon = un powershell pendant ~5 s).
_INTERVALLE = 10.0
_MAX_PAR_MINUTE = 6
_rythme = {}
_fenetre = [0.0, 0]


def services_disponibles() -> dict:
    """Services notifiables et leur libellé (pour le volet Configuration)."""
    return {
        "lanceur": "Lanceur — disquette insérée ou enregistrée",
        "stockage": "Gestion réseau — disque presque plein",
        "telephone": "Téléphone — reconnexion du disque T:",
        "photos": "Import des photos",
        "midi": "Contrôleurs MIDI — action lancée",
        "c411": "Surveillance C411",
        "nfc": "Serveur NFC",
    }


def config_actuelle() -> dict:
    """Toggles par service ; absent = activé. Cache 5 s (appels fréquents MIDI)."""
    try:
        if time.monotonic() - _cache["quand"] > 5.0:
            brut = json.loads(FICHIER_CONFIG.read_text(encoding="utf-8-sig"))
            _cache["cfg"] = brut if isinstance(brut, dict) else {}
            _cache["quand"] = time.monotonic()
    except Exception:
        _cache["cfg"] = {}
        _cache["quand"] = time.monotonic()
    return _cache["cfg"]


def enregistrer_config(toggles: dict) -> bool:
    try:
        FICHIER_CONFIG.parent.mkdir(parents=True, exist_ok=True)
        FICHIER_CONFIG.write_text(
            json.dumps({k: bool(v) for k, v in toggles.items()},
                       ensure_ascii=False, indent=2), encoding="utf-8")
        _cache["quand"] = 0.0
        return True
    except Exception:
        return False


def service_actif(service) -> bool:
    if not service:
        return True
    brut = config_actuelle().get(str(service), True)
    return bool(brut)


def notifier(titre: str, message: str, erreur: bool = False, service=None) -> bool:
    """Affiche un ballon Windows ; False si indisponible ou service désactivé.

    Garde-fous anti-saturation : chaque ballon coûte un powershell pendant
    ~5 s. Un service en boucle d'erreurs (port MIDI absent, réseau coupé…)
    peut sinon engendrer des dizaines de powershell par seconde et épuiser
    Windows (0xc0000142, « Unknown Hard Error »). On limite donc le rythme :
    un ballon par service toutes les _INTERVALLE secondes, et au plus
    _MAX_PAR_MINUTE par minute — les suivants sont perdus (le journal garde
    la trace, lui, est écrit par l'appelant).
    """
    if os.name != "nt":
        return False
    if not service_actif(service):
        return False
    maintenant = time.monotonic()
    cle = str(service or "*")
    derniere = _rythme.get(cle, 0.0)
    if maintenant - derniere < _INTERVALLE:
        return False
    if maintenant - _fenetre[0] > 60.0:
        _fenetre[0] = maintenant
        _fenetre[1] = 0
    _fenetre[1] += 1
    if _fenetre[1] > _MAX_PAR_MINUTE:
        return False
    _rythme[cle] = maintenant
    try:
        icone = "Error" if erreur else "Information"
        titre_ps = "'" + str(titre).replace("'", "''") + "'"
        message_ps = "'" + str(message).replace("'", "''") + "'"
        script = (
            "Add-Type -AssemblyName System.Windows.Forms;"
            "Add-Type -AssemblyName System.Drawing;"
            "$n = New-Object System.Windows.Forms.NotifyIcon;"
            f"$n.Icon = [System.Drawing.SystemIcons]::{icone};"
            "$n.Text = 'Ziskbit';"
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
