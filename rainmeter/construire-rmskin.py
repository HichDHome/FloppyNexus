# -*- coding: utf-8 -*-
"""Construit le paquet Rainmeter FloppyNexus-Panel.rmskin (double-clic pour installer).

Usage : python construire-rmskin.py
Le paquet contient le dossier de skin FloppyNexusPanel (panneau, Launch.vbs,
Lanceur.ini, Camera.ps1) et s'installe via l'installateur de skins Rainmeter.
"""

import zipfile
from pathlib import Path

DOSSIER = Path(__file__).resolve().parent
PAQUET = DOSSIER / "FloppyNexus-Panel.rmskin"
SKIN = "FloppyNexusPanel"
FICHIERS = ("FloppyNexusPanel.ini", "Launch.vbs", "Lanceur.ini", "Camera.ps1")
VERSION = "1.2.0"

RMSKIN_INI = f"""[rmskin]
Name=FloppyNexus Panel
Author=FloppyNexus
Version={VERSION}
LoadType=Skin
Load={SKIN}\\FloppyNexusPanel.ini
MinimumRainmeter=4.3
"""


def construire() -> Path:
    for nom in FICHIERS:
        if not (DOSSIER / nom).is_file():
            raise SystemExit(f"Fichier manquant : {nom}")
    with zipfile.ZipFile(PAQUET, "w", zipfile.ZIP_DEFLATED) as paquet:
        paquet.writestr("RMSKIN.ini", RMSKIN_INI)
        for nom in FICHIERS:
            paquet.write(DOSSIER / nom, f"{SKIN}/{nom}")
    return PAQUET


if __name__ == "__main__":
    print(f"Paquet créé : {construire()}")
