# -*- coding: utf-8 -*-
"""Construit le paquet Rainmeter FloppyNexus-Panel.rmskin (double-clic pour installer).

Usage : python construire-rmskin.py
Le paquet contient le dossier de skin FloppyNexusPanel (panneau, Launch.vbs,
Lanceur dans un sous-dossier, Camera.ps1) et s'installe via l'installateur de skins Rainmeter.
"""

import struct
import zipfile
from pathlib import Path

DOSSIER = Path(__file__).resolve().parent
PAQUET = DOSSIER / "FloppyNexus-Panel.rmskin"
SKIN = "FloppyNexusPanel"
FICHIERS = ("FloppyNexusPanel.ini", "Launch.vbs", "Camera.ps1", "Lanceur/Lanceur.ini")
VERSION = "1.10.0"

RMSKIN_INI = f"""[rmskin]
Name=FloppyNexus Panel
Author=FloppyNexus
Version={VERSION}
LoadType=Skin
Load={SKIN}\\FloppyNexusPanel.ini
MinimumRainmeter=4.3
""".replace("\n", "\r\n")


def pied_paquet(donnees: bytes) -> bytes:
    """Footer binaire obligatoire de l'installateur Rainmeter (16 octets) :
    taille du zip (int64), drapeaux (1 octet, 0), cle 'RMSKIN\\0' (7 octets)."""
    return struct.pack("<qB7s", len(donnees), 0, b"RMSKIN\x00")


def images_meteo() -> list[tuple[Path, str]]:
    dossier = DOSSIER / "Meteo"
    if not dossier.is_dir():
        return []
    paires = []
    for chemin in sorted(dossier.rglob("*.png")):
        paires.append((chemin, f"Meteo/{chemin.relative_to(dossier).as_posix()}"))
    return paires


def construire() -> Path:
    for nom in FICHIERS:
        if not (DOSSIER / nom).is_file():
            raise SystemExit(f"Fichier manquant : {nom}")
    meteo = images_meteo()
    if not meteo:
        raise SystemExit("Dossier Meteo absent ou vide")
    with zipfile.ZipFile(PAQUET, "w", zipfile.ZIP_DEFLATED) as paquet:
        paquet.writestr("RMSKIN.ini", RMSKIN_INI)
        for nom in FICHIERS:
            paquet.write(DOSSIER / nom, f"Skins/{SKIN}/{nom}")
        for chemin, archive in meteo:
            paquet.write(chemin, f"Skins/{SKIN}/{archive}")
    with open(PAQUET, "rb") as f:
        donnees = f.read()
    with open(PAQUET, "ab") as f:
        f.write(pied_paquet(donnees))
    return PAQUET


if __name__ == "__main__":
    print(f"Paquet créé : {construire()}")
