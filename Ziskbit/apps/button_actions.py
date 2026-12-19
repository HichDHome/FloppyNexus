# -*- coding: utf-8 -*-
"""Actions configurables des interrupteurs sans fil et transitions douces.

Les fonctions de ce module sont indépendantes de Tkinter : elles sont exécutées
dans le pool de commandes du volet Éclairage. Les appareils cloud peuvent être
lents ; le nombre d'étapes est donc choisi par l'appelant.
"""

import colorsys
import time


ACTIONS = (
    ("none", "Ne rien faire"),
    ("toggle", "Basculer allumé / éteint"),
    ("on", "Allumer la pièce"),
    ("off", "Éteindre la pièce"),
    ("off_all", "Éteindre tout le logement"),
    ("colour_gradient", "Dégradé de couleur"),
    ("brightness_up", "Montée douce de luminosité"),
    ("brightness_down", "Descente douce de luminosité"),
)
ACTION_LABELS = dict(ACTIONS)
EVENT_DEFINITIONS = (
    ("single_click", "Clic simple"),
    ("double_click", "Double-clic"),
    ("long_press", "Appui long"),
)
DEFAULT_ACTIONS = {
    "single_click": "toggle",
    "double_click": "off_all",
    "long_press": "brightness_down",
}


def label_action(value):
    """Libellé sûr pour une action inconnue ou une ancienne configuration."""
    return ACTION_LABELS.get(value, ACTION_LABELS["none"])


def duree_valide(valeur):
    """Durée d'une transition en secondes, bornée pour éviter les abus."""
    try:
        return max(0.5, min(30.0, float(valeur)))
    except (TypeError, ValueError):
        return 4.0


def _attendre(debut, duree, fraction):
    delai = debut + duree * fraction - time.monotonic()
    if delai > 0:
        time.sleep(delai)


def rampe_luminosite(device, direction, duree, etapes=24):
    """Fait monter ou descendre doucement la luminosité de 10 à 100 %."""
    duree = duree_valide(duree)
    etapes = max(2, int(etapes))
    depart, arrivee = (10, 100) if direction == "up" else (100, 10)
    device.turn_on()
    debut = time.monotonic()
    for index in range(etapes):
        fraction = (index + 1) / etapes
        niveau = round(depart + (arrivee - depart) * fraction)
        device.set_brightness_percentage(niveau, nowait=True)
        _attendre(debut, duree, fraction)
    return arrivee


def degrade_couleur(device, duree, etapes=36, luminosite=70):
    """Parcourt progressivement le cercle des couleurs en HSV."""
    duree = duree_valide(duree)
    etapes = max(2, int(etapes))
    valeur = max(0.05, min(1.0, float(luminosite) / 100.0))
    device.turn_on()
    debut = time.monotonic()
    for index in range(etapes):
        fraction = (index + 1) / etapes
        teinte = (index / etapes) % 1.0
        rouge, vert, bleu = colorsys.hsv_to_rgb(teinte, 1.0, valeur)
        device.set_colour(round(rouge * 255), round(vert * 255), round(bleu * 255),
                          nowait=True)
        _attendre(debut, duree, fraction)
    return luminosite
