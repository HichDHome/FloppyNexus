#!/usr/bin/env python3
# =====================================================================
#  ambilight.py (PROTOTYPE) : les lampes suivent la couleur de l'ecran
#
#  Ambilight maison, sans Razer Chroma (ecosysteme ferme, incompatible
#  Tuya) : capture de l'ecran -> couleur moyenne -> lampes en local
#  (tinytuya, memes lampes que lampe.py).
#
#  Utilisation :
#      python ambilight.py                 # Ctrl+C pour arreter
#      python ambilight.py --duree 15      # essai de 15 secondes
#      python ambilight.py --fps 10 --lissage 0.4 --luminosite 0.5
#      python ambilight.py --ecrans        # liste des ecrans
#
#  Prerequis : pip install mss   (tinytuya et la config de lampe.py)
#  Ajuster les reglages ci-dessous si le rendu clignote ou decale.
# =====================================================================

import argparse
import colorsys
import sys
import threading
import time

try:
    import mss
except ImportError:
    sys.exit("mss manquant : python -m pip install mss")

from lampe import (PAUSE_RGB, find_protocol, load_lamps, load_protocols,
                   new_device, write_log)

# ---------------------------------------------------------------------
#  REGLAGES (modifiables aussi en ligne de commande)
# ---------------------------------------------------------------------
FPS          = 12     # mesures par seconde (inutile d'aller plus, Tuya suit pas)
LISSE        = 0.30   # 0 = fige, 1 = aucune lissage (clignote) ; 0.3 = doux
LUMINOSITE   = 0.65   # 0..1 : les lampes restent plus sombres que l'ecran
LUM_MIN      = 6      # % mini envoye : en dessous, une ampoule s'eteint
SEUIL_GRIS   = 0.10   # saturation sous laquelle on passe en blanc neutre
TOLERANCE    = 3      # variation RGB minimale pour merite un envoi
ECHANTILLONS = 48     # largeur de la grille de mesure de l'ecran

# Position des lampes autour de l'ecran : chaque lampe suit la zone
# correspondante. "gauche" / "droite" ; une lampe absente de la liste
# suit la couleur moyenne de tout l'ecran.
ZONES_LAMPES = {
    "Ceiling Lamp RGB":                    "gauche",
    "Battletron Gaming Light Bar (2024)":  "droite",
}


# ---------------------------------------------------------------------
#  Mesure de l'ecran (fonctions pures, testables seules)
# ---------------------------------------------------------------------
def moyenne_bgra(bgra, largeur, hauteur, echantillons=ECHANTILLONS):
    """Couleur RGB moyenne de l'image, echantillonnee sur une grille.

    bgra : bytes brute d'une capture mss (B, G, R, alpha par pixel).
    Renvoie (r, g, b) entiers 0-255.
    """
    if largeur <= 0 or hauteur <= 0 or not bgra:
        return (0, 0, 0)
    colonnes = max(1, min(echantillons, largeur))
    lignes = max(1, int(round(colonnes * hauteur / max(1, largeur))))
    pas_x = max(1, largeur // colonnes)
    pas_y = max(1, hauteur // lignes)
    total_r = total_g = total_b = nombre = 0
    for y in range(pas_y // 2, hauteur, pas_y):
        ligne = y * largeur
        for x in range(pas_x // 2, largeur, pas_x):
            i = (ligne + x) * 4
            total_b += bgra[i]
            total_g += bgra[i + 1]
            total_r += bgra[i + 2]
            nombre += 1
    if not nombre:
        return (0, 0, 0)
    return (total_r // nombre, total_g // nombre, total_b // nombre)


def moyennes_zones(bgra, largeur, hauteur, zones=2, echantillons=ECHANTILLONS):
    """Moyennes RGB de `zones` bandes verticales (gauche -> droite).

    La moitie gauche de l'ecran donne la zone 0, la moitie droite la
    derniere. Renvoie une liste de (r, g, b).
    """
    zones = max(1, min(8, zones))
    if largeur <= 0 or hauteur <= 0 or not bgra:
        return [(0, 0, 0)] * zones
    colonnes = max(zones, min(echantillons, largeur))
    lignes = max(1, int(round(colonnes * hauteur / max(1, largeur))))
    pas_x = max(1, largeur // colonnes)
    pas_y = max(1, hauteur // lignes)
    cumuls = [[0, 0, 0, 0] for _ in range(zones)]    # r, g, b, nombre
    for y in range(pas_y // 2, hauteur, pas_y):
        ligne = y * largeur
        for x in range(pas_x // 2, largeur, pas_x):
            i = (ligne + x) * 4
            zone = min(zones - 1, x * zones // largeur)
            c = cumuls[zone]
            c[0] += bgra[i + 2]
            c[1] += bgra[i + 1]
            c[2] += bgra[i]
            c[3] += 1
    resultats = []
    for r, g, b, n in cumuls:
        resultats.append((r // n, g // n, b // n) if n else (0, 0, 0))
    return resultats


def lisser(courant, precedent, facteur):
    """Melange la nouvelle mesure a l'ancienne (0 = fige, 1 = brut)."""
    facteur = max(0.0, min(1.0, facteur))
    return tuple(int(round(p + facteur * (c - p))) for c, p in zip(courant, precedent))


def choisir_mode(rgb, etat):
    """Decide ce qu'il faut envoyer aux lampes.

    etat : memoire du mode courant, (mode, rgb, blanc_lum), ou None.
    Renvoie (cible, nouvel_etat) ; cible est None si rien n'a assez change,
    sinon ('blanc', (luminosite %, temperature %)) ou ('couleur', (r, g, b)).
    """
    mode = etat[0] if etat else None
    h, s, v = colorsys.rgb_to_hsv(rgb[0] / 255, rgb[1] / 255, rgb[2] / 255)

    if s < SEUIL_GRIS:
        lum = int(round(max(LUM_MIN, min(100, v * 100 * LUMINOSITE))))
        if mode == 'blanc' and etat[2] is not None and abs(lum - etat[2]) < 2:
            return (None, etat)
        return (('blanc', (lum, 50)), ('blanc', rgb, lum))

    cible = tuple(int(round(c * LUMINOSITE)) for c in rgb)
    plus_fort = max(cible)
    if plus_fort < 15:                       # jamais totalement eteinte
        cible = tuple(int(round(c * 15.0 / max(1, plus_fort))) for c in cible)
    if mode == 'couleur' and etat[1] is not None and \
            max(abs(c - p) for c, p in zip(cible, etat[1])) < TOLERANCE:
        return (None, etat)
    return (('couleur', cible), ('couleur', cible, None))


def attacher_lissage(rgb_lisse, precedent, facteur=LISSE):
    """Applique le lissage entre la mesure brute et la precedente."""
    if precedent is None:
        return rgb_lisse
    return lisser(rgb_lisse, precedent, facteur)


# ---------------------------------------------------------------------
#  Diffusion vers UNE lampe (un filtre par lampe, aucune ne bloque l'autre)
# ---------------------------------------------------------------------
class LampeDiffusion(threading.Thread):
    def __init__(self, lampe, appareil):
        super().__init__(daemon=True)
        self.lampe = lampe
        self.d = appareil
        self.cible = None
        self.dernier_envoye = None
        self.verrou = threading.Lock()
        self.reveil = threading.Event()
        self.actif = True
        self.erreurs = 0

    def pousser(self, cible):
        with self.verrou:
            self.cible = cible
            self.reveil.set()

    def run(self):
        try:
            etat = self.d.status()
            if isinstance(etat, dict) and etat.get("dps", {}).get("20", True) is False:
                self.d.turn_on()
                time.sleep(0.3)
        except Exception as exc:
            write_log("ambilight {} : allumage impossible ({})".format(self.lampe["name"], exc))
        while self.actif:
            self.reveil.wait(1.0)
            if not self.actif:
                break
            with self.verrou:
                cible = self.cible
                self.cible = None
                self.reveil.clear()
            if cible is None:
                continue
            try:
                mode, valeur = cible
                if mode == 'blanc':
                    self.d.set_white_percentage(valeur[0], valeur[1])
                else:
                    self.d.set_colour(*valeur)
                self.dernier_envoye = cible
                self.erreurs = 0
            except Exception as exc:
                self.erreurs += 1
                if self.erreurs <= 2 or self.erreurs % 10 == 0:
                    write_log("ambilight {} : {}".format(self.lampe["name"], exc))
                if self.erreurs >= 20:
                    write_log("ambilight {} : abandonnee (20 echecs)".format(self.lampe["name"]))
                    return

    def arreter(self):
        self.actif = False
        self.reveil.set()


# ---------------------------------------------------------------------
#  Connexion aux lampes (meme config que lampe.py)
# ---------------------------------------------------------------------
def connecter():
    lampes = load_lamps()
    if not lampes:
        raise RuntimeError("Aucune lampe configuree (lampe.py detect d'abord).")
    protocoles = load_protocols()
    paires = []
    for lampe in lampes:
        p = protocoles.get(lampe["ip"])
        if p:
            d = new_device(lampe, p["version"], p["dev_type"])
        else:
            d, p = find_protocol(lampe)
        paires.append((lampe, d))
    return paires


# ---------------------------------------------------------------------
#  Boucle principale
# ---------------------------------------------------------------------
def main():
    global LUMINOSITE, LISSE
    parseur = argparse.ArgumentParser(description="Ambilight FloppyNexus (prototype)")
    parseur.add_argument("--fps", type=float, default=FPS, help="mesures par seconde (defaut %(default)s)")
    parseur.add_argument("--lissage", type=float, default=LISSE, help="0 fige, 1 brut (defaut %(default)s)")
    parseur.add_argument("--luminosite", type=float, default=LUMINOSITE, help="0..1 (defaut %(default)s)")
    parseur.add_argument("--ecran", type=int, default=1, help="numero d'ecran (1 = principal)")
    parseur.add_argument("--duree", type=float, default=0, help="duree d'essai en secondes (0 = jusqu'a Ctrl+C)")
    parseur.add_argument("--ecrans", action="store_true", help="liste les ecrans et quitte")
    parseur.add_argument("--echange", action="store_true", help="inverse gauche et droite")
    parseur.add_argument("--diagnostic", action="store_true",
                         help="affiche ce que chaque lampe accepte, puis quitte")
    args = parseur.parse_args()

    LUMINOSITE = max(0.05, min(1.0, args.luminosite))
    LISSE = max(0.0, min(1.0, args.lissage))

    if args.ecrans:
        with mss.mss() as sct:
            for i, mon in enumerate(sct.monitors):
                nom = "tout" if i == 0 else "ecran {}".format(i)
                print("{} : {}x{} a +{}+{}".format(nom, mon["width"], mon["height"], mon["left"], mon["top"]))
        return 0

    paires = connecter()

    if args.diagnostic:
        for lampe, d in paires:
            print("=" * 60)
            print("LAMPE : {}".format(lampe["name"]))
            try:
                import json as _json
                st = d.status()
                print(_json.dumps(st, indent=2, ensure_ascii=False, default=str))
            except Exception as exc:
                print("status impossible : {}".format(exc))
            print("set_colour test : ", end="")
            try:
                d.set_colour(255, 0, 0)
                print("OK (rouge envoye)")
            except Exception as exc:
                print("ECHEC ({})".format(exc))
        return 0

    # zone de chaque lampe (gauche/droite), echangeable
    zones = {}
    for lampe, _d in paires:
        z = ZONES_LAMPES.get(lampe["name"], "tout")
        if args.echange:
            z = {"gauche": "droite", "droite": "gauche"}.get(z, z)
        zones[lampe["name"]] = z

    diffuseurs = []
    for lampe, d in paires:
        dif = LampeDiffusion(lampe, d)
        dif.start()
        diffuseurs.append(dif)
    print("Ambilight demarre sur {} lampe(s) - Ctrl+C pour arreter.".format(len(diffuseurs)))
    for lampe, _d in paires:
        print("  {} -> {}".format(lampe["name"], zones[lampe["name"]]))

    periode = 1.0 / max(0.5, args.fps)
    # etat de lissage et de mode memoire PAR lampe
    etats = {dif.lampe["name"]: {"precedente": None, "mode": None} for dif in diffuseurs}
    debut = time.monotonic()
    try:
        with mss.mss() as sct:
            if args.ecran >= len(sct.monitors):
                raise RuntimeError("Ecran {} inexistant (--ecrans pour la liste).".format(args.ecran))
            mon = sct.monitors[args.ecran]
            while True:
                image = sct.grab(mon)
                zones_rgb = moyennes_zones(image.bgra, image.width, image.height, zones=2)
                moyenne = moyenne_bgra(image.bgra, image.width, image.height)
                for dif in diffuseurs:
                    nom = dif.lampe["name"]
                    z = zones[nom]
                    brut = moyenne if z == "tout" else zones_rgb[0 if z == "gauche" else 1]
                    st = etats[nom]
                    lisse = attacher_lissage(brut, st["precedente"])
                    st["precedente"] = lisse
                    cible, st["mode"] = choisir_mode(lisse, st["mode"])
                    if cible is not None:
                        dif.pousser(cible)
                if args.duree and time.monotonic() - debut >= args.duree:
                    break
                time.sleep(periode)
    except KeyboardInterrupt:
        pass
    finally:
        print("Arret : retour a un blanc doux...")
        for dif in diffuseurs:
            dif.pousser(('blanc', (70, 50)))
        time.sleep(1.0)
        for dif in diffuseurs:
            dif.arreter()
        for dif in diffuseurs:
            dif.join(timeout=3.0)
        print("Ambilight arrete.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
