#!/usr/bin/env python3
# =====================================================================
#  ambilight.py : les lampes suivent la couleur de l'ecran
#
#  Ambilight maison, sans Razer Chroma (ecosysteme ferme, incompatible
#  Tuya) : capture de l'ecran -> couleur moyenne par zone -> lampes en
#  local (tinytuya, memes lampes que lampe.py).
#
#  - Chaque lampe a un placement : gauche, droite, ou tout l'ecran
#    (fichier ambilight.json, reglable aussi depuis lampe_gui.py).
#  - Image gris/blanc -> mode blanc neutre ; image coloree -> couleur.
#  - Lissage anti-scintillement, luminosite reduite, plancher anti-extinction.
#
#  Ligne de commande :
#      python ambilight.py                 # Ctrl+C pour arreter
#      python ambilight.py --duree 15      # essai de 15 secondes
#      python ambilight.py --echange       # inverse gauche et droite
#      python ambilight.py --diagnostic    # ce que chaque lampe accepte
#      python ambilight.py --ecrans        # liste des ecrans
#
#  Le meme moteur est utilise par le panneau lumiere (lampe_gui.py).
#  Prerequis : pip install mss   (tinytuya et la config de lampe.py)
# =====================================================================

import argparse
import colorsys
import json
import sys
import threading
import time
from pathlib import Path

try:
    import mss
except ImportError:
    mss = None

from lampe import (find_protocol, load_lamps, load_protocols,
                   new_device, write_log)

# ---------------------------------------------------------------------
#  REGLAGES PAR DEFAUT (modifies en ligne de commande ou dans la GUI)
# ---------------------------------------------------------------------
FPS          = 12     # mesures par seconde (inutile d'aller plus, Tuya suit pas)
LISSE        = 0.30   # 0 = fige, 1 = aucune lissage (clignote) ; 0.3 = doux
LUMINOSITE   = 0.65   # 0..1 : les lampes restent plus sombres que l'ecran
BLANC_MAX    = 5      # % maxi en mode blanc : le blanc est beaucoup plus
                      # lumineux qu'une couleur a egalite, on le plafonne
                      # separement sans toucher aux couleurs.
SEUIL_GRIS   = 0.10   # saturation sous laquelle on passe en blanc neutre
TOLERANCE    = 3      # variation RGB minimale pour merite un envoi
ECHANTILLONS = 48     # largeur de la grille de mesure de l'ecran

# Placement par defaut des lampes connues (ambilight.json remplace ceci).
ZONES_LAMPES = {
    "Ceiling Lamp RGB":                    "gauche",
    "Battletron Gaming Light Bar (2024)":  "droite",
}

DOSSIER = Path(__file__).resolve().parent
FICHIER_CONFIG = DOSSIER / "ambilight.json"


# ---------------------------------------------------------------------
#  Configuration persistee (partagee avec lampe_gui.py)
# ---------------------------------------------------------------------
def charger_config():
    """ambilight.json, avec valeurs par defaut pour tout ce qui manque."""
    config = {
        "placements": dict(ZONES_LAMPES),
        "luminosite": LUMINOSITE,
        "blanc_max": BLANC_MAX,
        "lissage": LISSE,
        "fps": FPS,
        "ecran": 1,
    }
    try:
        with FICHIER_CONFIG.open("r", encoding="utf-8") as fh:
            donnees = json.load(fh)
        if isinstance(donnees, dict):
            for cle in ("luminosite", "blanc_max", "lissage", "fps", "ecran"):
                if cle in donnees:
                    config[cle] = donnees[cle]
            if isinstance(donnees.get("placements"), dict):
                config["placements"].update(donnees["placements"])
    except FileNotFoundError:
        pass
    except Exception as exc:
        write_log("ambilight.json illisible ({}) : valeurs par defaut".format(exc))
    return config


def enregistrer_config(config):
    try:
        with FICHIER_CONFIG.open("w", encoding="utf-8") as fh:
            json.dump(config, fh, indent=2, ensure_ascii=False)
    except Exception as exc:
        write_log("ambilight.json non ecrit : {}".format(exc))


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


def choisir_mode(rgb, etat, luminosite=LUMINOSITE, blanc_max=BLANC_MAX):
    """Decide ce qu'il faut envoyer aux lampes.

    etat : memoire du mode courant, (mode, rgb, blanc_lum), ou None.
    Renvoie (cible, nouvel_etat) ; cible est None si rien n'a assez change,
    sinon ('blanc', (luminosite %, temperature %)) ou ('couleur', (r, g, b)).

    Le mode blanc est plaque a `blanc_max` % (reglage separe) : une lumiere
    blanche est bien plus eclatante qu'une couleur a intensité egale. Les
    couleurs suivent `luminosite`, sans plafonnement supplementaire.
    """
    mode = etat[0] if etat else None
    h, s, v = colorsys.rgb_to_hsv(rgb[0] / 255, rgb[1] / 255, rgb[2] / 255)

    if s < SEUIL_GRIS:
        plafond = max(1, min(100, int(round(blanc_max))))
        lum = max(1, min(plafond, int(round(v * plafond))))
        if mode == 'blanc' and etat[2] is not None and abs(lum - etat[2]) < 2:
            return (None, etat)
        return (('blanc', (lum, 50)), ('blanc', rgb, lum))

    cible = tuple(int(round(c * luminosite)) for c in rgb)
    plus_fort = max(cible)
    if plus_fort < 15:                       # jamais totalement eteinte
        cible = tuple(int(round(c * 15.0 / max(1, plus_fort))) for c in cible)
    if mode == 'couleur' and etat[1] is not None and \
            max(abs(c - p) for c, p in zip(cible, etat[1])) < TOLERANCE:
        return (None, etat)
    return (('couleur', cible), ('couleur', cible, None))


def cle_protocole(lampe: dict) -> str:
    """Clé du dictionnaire de protocoles : IP Tuya, ou identifiant nommé pour les lampes non-Tuya (OpenRGB)."""
    return lampe.get("ip") or "openrgb:" + str(lampe.get("name", "")).strip()


# ---------------------------------------------------------------------
#  Fondu entre modes blanc <-> couleur
# ---------------------------------------------------------------------
FONDU_ETAPES = 8  # frames de fondu (~130 ms a 60 fps) entre deux modes
INTERVALLE_ENVOI = 0.12  # secondes mini entre deux commandes a une lampe :
# au-dela (~20/s sur une lampe rapide), les ampoules Tuya clignotent.


def rgb_cible(cible):
    """RGB equivalent d'une cible ('blanc' ou 'couleur'), pour les fondus.

    Le blanc est represente en gris neutre (meme teinte que temperature 50).
    """
    mode, valeur = cible
    if mode == 'blanc':
        gris = max(0, min(255, int(round(valeur[0] * 255 / 100))))
        return (gris, gris, gris)
    return tuple(valeur)


def rgb_etat(etat):
    """RGB equivalent de l'etat memoise de choisir_mode."""
    if not etat:
        return (0, 0, 0)
    if etat[0] == 'couleur':
        return tuple(etat[1])
    gris = max(0, min(255, int(round(etat[2] * 255 / 100))))
    return (gris, gris, gris)


def maj_diffusion(st, lisse, luminosite, blanc_max):
    """Avance l'etat d'une lampe pour une mesure lissee de l'ecran.

    st : dict d'etat par lampe ('precedente', 'mode', 'fondu').
    Renvoie la cible a envoyer a la lampe, ou None.

    Un changement de mode blanc <-> couleur declenche un fondu : la lampe
    passe par des couleurs intermediaires au lieu de sauter d'un mode a
    l'autre. En regime stabile, le comportement est inchange.
    """
    cible, nouvel_etat = choisir_mode(lisse, st.get("mode"), luminosite, blanc_max)
    fondu = st.get("fondu")
    if cible is not None:
        if fondu is not None:
            fondu["vers"] = cible
            fondu["etat"] = nouvel_etat
        elif st.get("mode") and st["mode"][0] != cible[0]:
            fondu = {"de": rgb_etat(st["mode"]), "vers": cible,
                     "etat": nouvel_etat, "etape": 0}
            st["fondu"] = fondu
        else:
            st["mode"] = nouvel_etat
            return cible
    if fondu is None:
        return None
    fondu["etape"] += 1
    t = min(1.0, fondu["etape"] / FONDU_ETAPES)
    de, vers = fondu["de"], rgb_cible(fondu["vers"])
    melange = tuple(int(round(p + t * (c - p))) for c, p in zip(vers, de))
    if fondu["etape"] >= FONDU_ETAPES:
        st["mode"] = fondu["etat"]
        st["fondu"] = None
        return fondu["vers"]
    return ('couleur', melange)


# ---------------------------------------------------------------------
#  Diffusion vers UNE lampe (un fil par lampe, aucune ne bloque l'autre)
# ---------------------------------------------------------------------
class LampeDiffusion(threading.Thread):
    def __init__(self, lampe, appareil, intervalle=INTERVALLE_ENVOI):
        super().__init__(daemon=True)
        self.lampe = lampe
        self.d = appareil
        self.intervalle = intervalle
        self._dernier_envoi = 0.0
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
                # Debit limite : une lampe rapide ne doit pas recevoir
                # plus de ~8 commandes/seconde (clignotements Tuya).
                attente = self.intervalle - (time.monotonic() - self._dernier_envoi)
                if attente > 0:
                    time.sleep(attente)
                if mode == 'blanc':
                    self.d.set_white_percentage(valeur[0], valeur[1])
                else:
                    self.d.set_colour(*valeur)
                self._dernier_envoi = time.monotonic()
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
#  Moteur (utilise par la ligne de commande et par lampe_gui.py)
# ---------------------------------------------------------------------
class AmbilightMoteur:
    """Capture l'ecran et diffuse les zones vers les lampes.

    demarrer() / arreter() peuvent etre appeles depuis une interface
    graphique ; les placements viennent de ambilight.json ou du parametre.
    """

    def __init__(self, placements=None, luminosite=None, lissage=None,
                 fps=None, ecran=None, echange=False, journal=None,
                 blanc_max=None):
        config = charger_config()
        self.placements = dict(config["placements"])
        if placements:
            self.placements.update(placements)
        self.luminosite = max(0.05, min(1.0, float(luminosite if luminosite is not None else config["luminosite"])))
        self.blanc_max = max(1, min(100, int(round(float(blanc_max if blanc_max is not None else config.get("blanc_max", BLANC_MAX))))))
        self.lissage = max(0.0, min(1.0, float(lissage if lissage is not None else config["lissage"])))
        self.fps = max(0.5, float(fps if fps is not None else config["fps"]))
        self.ecran = int(ecran if ecran is not None else config.get("ecran", 1))
        if echange:
            self.placements = {n: {"gauche": "droite", "droite": "gauche"}.get(z, z)
                               for n, z in self.placements.items()}
        self.journal = journal or (lambda m: write_log("ambilight : {}".format(m)))
        self.actif = False
        self.dernier_message = ""
        self.diffuseurs = []
        self.etats = {}
        self._fil_capture = None

    def _dire(self, message):
        self.dernier_message = message
        self.journal(message)

    def demarrer(self, capturer=True):
        if self.actif:
            return
        if self.diffuseurs:
            # Session precedente non nettoyee (capture interrompue par une
            # erreur) : arret des anciens diffuseurs pour ne pas doubler
            # les commandes envoyees aux lampes.
            for dif in self.diffuseurs:
                dif.arreter()
            for dif in self.diffuseurs:
                dif.join(timeout=3.0)
            self.diffuseurs = []
            self.etats = {}
        if mss is None and capturer:
            raise RuntimeError("mss manquant : python -m pip install mss")
        lampes = load_lamps()
        if not lampes:
            raise RuntimeError("Aucune lampe configuree (lancez : python lampe.py detect).")
        protocoles = load_protocols()
        for lampe in lampes:
            p = protocoles.get(cle_protocole(lampe))
            if p:
                d = new_device(lampe, p["version"], p["dev_type"])
            else:
                d, p = find_protocol(lampe)
            dif = LampeDiffusion(lampe, d)
            dif.start()
            self.diffuseurs.append(dif)
            self.etats[lampe["name"]] = {"precedente": None, "mode": None, "fondu": None}
        self.actif = True
        if capturer:
            self._fil_capture = threading.Thread(target=self._boucle_capture, daemon=True)
            self._fil_capture.start()
        self._dire("Ambilight demarre sur {} lampe(s).".format(len(self.diffuseurs)))

    def placements_effectifs(self):
        return {dif.lampe["name"]: self.placements.get(dif.lampe["name"], "tout")
                for dif in self.diffuseurs}

    def _boucle_capture(self):
        periode = 1.0 / self.fps
        try:
            with mss.mss() as sct:
                if self.ecran >= len(sct.monitors):
                    raise RuntimeError("Ecran {} inexistant.".format(self.ecran))
                placements = self.placements_effectifs()
                self._dire(" ; ".join("{} -> {}".format(n, z) for n, z in placements.items()))
                while self.actif:
                    if self.ecran >= len(sct.monitors):
                        raise RuntimeError("Ecran {} inexistant.".format(self.ecran))
                    mon = sct.monitors[self.ecran]
                    image = sct.grab(mon)
                    zones_rgb = moyennes_zones(image.bgra, image.width, image.height, zones=2)
                    moyenne = moyenne_bgra(image.bgra, image.width, image.height)
                    for dif in self.diffuseurs:
                        nom = dif.lampe["name"]
                        z = placements.get(nom, "tout")
                        brut = moyenne if z == "tout" else zones_rgb[0 if z == "gauche" else 1]
                        st = self.etats.setdefault(nom, {"precedente": None, "mode": None, "fondu": None})
                        lisse = lisse_mesure(brut, st["precedente"], self.lissage)
                        st["precedente"] = lisse
                        cible = maj_diffusion(st, lisse, self.luminosite, self.blanc_max)
                        if cible is not None:
                            dif.pousser(cible)
                    time.sleep(periode)
        except Exception as exc:
            self._dire("Arret : {}".format(exc))
            self.actif = False

    def arreter(self, retablir_blanc=True):
        if not self.actif and not self.diffuseurs:
            return
        self.actif = False
        if retablir_blanc:
            self._dire("Arret : retour a un blanc doux...")
            for dif in self.diffuseurs:
                dif.pousser(('blanc', (70, 50)))
            time.sleep(1.0)
        for dif in self.diffuseurs:
            dif.arreter()
        for dif in self.diffuseurs:
            dif.join(timeout=3.0)
        self.diffuseurs = []
        self.etats = {}
        self._dire("Ambilight arrete.")


def lisse_mesure(brut, precedente, lissage):
    """Premiere mesure ou lissage entre la mesure brute et la precedente."""
    if precedente is None:
        return brut
    return lisser(brut, precedente, lissage)


def connecter():
    """Connexions aux lampes (gardee pour compatibilite avec les tests)."""
    lampes = load_lamps()
    if not lampes:
        raise RuntimeError("Aucune lampe configuree (lampe.py detect d'abord).")
    protocoles = load_protocols()
    paires = []
    for lampe in lampes:
        p = protocoles.get(cle_protocole(lampe))
        if p:
            d = new_device(lampe, p["version"], p["dev_type"])
        else:
            d, p = find_protocol(lampe)
        paires.append((lampe, d))
    return paires


def diagnostic():
    """Ce que chaque lampe accepte reellement (pour debugger une barre LED)."""
    for lampe, d in connecter():
        print("=" * 60)
        print("LAMPE : {}".format(lampe["name"]))
        try:
            print(json.dumps(d.status(), indent=2, ensure_ascii=False, default=str))
        except Exception as exc:
            print("status impossible : {}".format(exc))
        print("set_colour test : ", end="")
        try:
            d.set_colour(255, 0, 0)
            print("OK (rouge envoye)")
        except Exception as exc:
            print("ECHEC ({})".format(exc))


# ---------------------------------------------------------------------
#  Ligne de commande
# ---------------------------------------------------------------------
def main():
    parseur = argparse.ArgumentParser(description="Ambilight Ziskbit")
    parseur.add_argument("--fps", type=float, help="mesures par seconde (defaut : ambilight.json)")
    parseur.add_argument("--lissage", type=float, help="0 fige, 1 brut (defaut : ambilight.json)")
    parseur.add_argument("--luminosite", type=float, help="0..1 (defaut : ambilight.json)")
    parseur.add_argument("--blanc-max", type=int, help="plafond % du mode blanc (defaut : ambilight.json)")
    parseur.add_argument("--ecran", type=int, help="numero d'ecran (1 = principal)")
    parseur.add_argument("--duree", type=float, default=0, help="duree d'essai en secondes (0 = jusqu'a Ctrl+C)")
    parseur.add_argument("--test", type=float, default=0, metavar="DUREE",
                         help="cycle rouge/vert/bleu/blanc direct sur les lampes (diagnostic, sans capture)")
    parseur.add_argument("--echange", action="store_true", help="inverse gauche et droite")
    parseur.add_argument("--diagnostic", action="store_true",
                         help="affiche ce que chaque lampe accepte, puis quitte")
    parseur.add_argument("--ecrans", action="store_true", help="liste les ecrans et quitte")
    args = parseur.parse_args()

    if args.ecrans:
        with mss.mss() as sct:
            for i, mon in enumerate(sct.monitors):
                nom = "tout" if i == 0 else "ecran {}".format(i)
                print("{} : {}x{} a +{}+{}".format(nom, mon["width"], mon["height"], mon["left"], mon["top"]))
        return 0

    if args.diagnostic:
        diagnostic()
        return 0

    if args.test:
        moteur = AmbilightMoteur(journal=print)
        try:
            moteur.demarrer(capturer=False)
        except Exception as exc:
            print("ERREUR : {}".format(exc))
            return 1
        cycle = (('couleur', (255, 0, 0)), ('couleur', (0, 255, 0)),
                 ('couleur', (0, 0, 255)), ('blanc', (100, 50)))
        print("Test direct des lampes (rouge, vert, bleu, blanc) pendant {} s — Ctrl+C pour couper".format(args.test))
        debut = time.monotonic()
        i = 0
        try:
            while moteur.actif and time.monotonic() - debut < args.test:
                cible = cycle[i % len(cycle)]
                for dif in moteur.diffuseurs:
                    dif.pousser(cible)
                print("Envoye a toutes les lampes : {}".format(cible))
                time.sleep(2.0)
                i += 1
        except KeyboardInterrupt:
            pass
        finally:
            moteur.arreter()
        print("Question cle : les lampes ont-elles change de couleur ?")
        print("  OUI -> le probleme vient de l'analyse d'ecran (lissage/placement)")
        print("  NON -> le probleme vient des lampes Tuya : lancez python ambilight.py --diagnostic")
        return 0

    moteur = AmbilightMoteur(luminosite=args.luminosite, lissage=args.lissage,
                             fps=args.fps, ecran=args.ecran, echange=args.echange,
                             journal=print, blanc_max=args.blanc_max)
    try:
        moteur.demarrer()
    except Exception as exc:
        print("ERREUR : {}".format(exc))
        return 1

    debut = time.monotonic()
    try:
        while moteur.actif:
            time.sleep(0.25)
            if args.duree and time.monotonic() - debut >= args.duree:
                break
    except KeyboardInterrupt:
        pass
    finally:
        moteur.arreter()
    return 0


if __name__ == "__main__":
    sys.exit(main())
