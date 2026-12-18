# -*- coding: utf-8 -*-
"""Sauvegarde et restauration de la géométrie (position + taille) des volets.

Partage le fichier apps/volets-geometrie.json avec le volet MIDI :
    { "<cle du volet>": "largeurxhauteur+X+Y", ... }
La géométrie est mémorisée à la fermeture de la fenêtre principale et
restaurée à l'ouverture, pour retrouver le volet là où on l'a laissé.
"""
import json
from pathlib import Path

FICHIER = Path(__file__).resolve().with_name("volets-geometrie.json")


def lire():
    """Géométries mémorisées ({ cle: "WxH+X+Y" }), {} si illisible."""
    try:
        donnees = json.loads(FICHIER.read_text(encoding="utf-8"))
        return donnees if isinstance(donnees, dict) else {}
    except Exception:
        return {}


def restaurer(root, cle):
    """Applique la géométrie mémorisée pour ce volet, si elle existe."""
    geo = lire().get(cle)
    if not geo:
        return False
    try:
        root.geometry(str(geo))
        return True
    except Exception:
        return False


def sauvegarder(root, cle):
    """Mémorise la position et la taille courantes du volet."""
    try:
        geometries = lire()
        geometries[cle] = root.winfo_geometry()
        FICHIER.write_text(
            json.dumps(geometries, ensure_ascii=False, indent=2),
            encoding="utf-8")
    except Exception:
        pass


def brancher_fermeture(root, cle):
    """Sauvegarde la géométrie à la fermeture de la fenêtre principale.

    Chaîne avec un gestionnaire WM_DELETE_WINDOW existant le cas échéant
    ( Lampe, Vidéos Discord...), puis détruit la fenêtre.
    """
    ancien = root.wm_protocol("WM_DELETE_WINDOW")

    def fermer():
        sauvegarder(root, cle)
        if ancien:
            try:
                root.tk.call(ancien)
            except Exception:
                pass
        try:
            root.destroy()
        except Exception:
            pass

    root.protocol("WM_DELETE_WINDOW", fermer)
