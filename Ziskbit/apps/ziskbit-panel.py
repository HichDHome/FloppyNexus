# -*- coding: utf-8 -*-
"""Ziskbit Panel — widget d'en-tête posé au fond du bureau (jalon 2).

Remplace progressivement le panneau Rainmeter : même largeur (760 px),
même palette que les volets tkinter, posé au fond du bureau (HWND_BOTTOM,
sous toutes les fenêtres), cliquable, sans barre des tâches ni alt-tab.

Jalon 2 — en-tête uniquement :
  - horloge + date ;
  - météo locale animée (icônes du skin, service 8415) ;
  - trois jauges CPU / RAM / GPU (psutil + 8415/systeme) avec températures ;
  - les 5 pastilles d'état des services (8420/sante).

Les cartes (disques, éclairage, climat, caméra, C411, MIDI) viendront au
jalon 3, dans ce même fichier. Rainmeter reste en place tant que ce
panneau n'atteint pas la parité : bascule et retour arrière en une minute.

Journal : %TEMP%\\ziskbit-panel.log. Réglages (position) :
%LOCALAPPDATA%\\Ziskbit\\ziskbit-panel.json.
"""

import ctypes
import json
import math
import os
import sys
import threading
import time
import traceback
import urllib.request
from datetime import datetime
from pathlib import Path

import psutil
import tkinter as tk
from PIL import Image, ImageDraw, ImageFilter, ImageTk

sys.path.insert(0, str(Path(__file__).parent))

# --- Palette : identique aux volets (configuration_gui.py) --------------
BG = "#eff1f7"
PANEL = "#ffffff"
TEXT = "#202943"
MUTED = "#78829a"
ACCENT = "#5868f5"
DANGER = "#d65e7c"
LINE = "#e1e5ef"
VERT = "#2e9e6b"

# Couleur-clé : rendue totalement transparente et cliquable à travers.
TRANSPARENCE = "#010203"

LARGEUR = 760
HAUTEUR = 340

DOSSIER_CONFIG = Path(os.environ.get("LOCALAPPDATA", str(Path.home()))) / "Ziskbit"
FICHIER_CONFIG = DOSSIER_CONFIG / "ziskbit-panel.json"
FICHIER_LOG = Path(os.environ.get("TEMP", str(DOSSIER_CONFIG))) / "ziskbit-panel.log"
def _trouver_icones():
    """Premier dossier d'icônes météo disponible : copie embarquée à côté
    de l'application, puis dépôt (en développement), puis skin Rainmeter
    vivant (secours)."""
    ici = Path(__file__).resolve()
    candidats = [
        ici.parent / "meteo",
        ici.parents[2] / "rainmeter" / "Meteo",
        Path.home() / "Documents" / "Rainmeter" / "Skins" / "ZiskbitPanel" / "Meteo",
    ]
    for candidat in candidats:
        if (candidat / "clear").is_dir():
            return candidat
    return candidats[-1]


DOSSIER_ICONES = _trouver_icones()

URL_SYSTEME = "http://127.0.0.1:8415/systeme"
URL_SANTE = "http://127.0.0.1:8420/sante"
URL_METEO = "http://127.0.0.1:8415/meteo"

JOURS_FR = ("lundi", "mardi", "mercredi", "jeudi", "vendredi",
            "samedi", "dimanche")
MOIS_FR = ("janvier", "fevrier", "mars", "avril", "mai", "juin",
           "juillet", "aout", "septembre", "octobre", "novembre", "decembre")

PASTILLES = ("lanceur", "reseau", "midi", "nfc", "c411")
NOMS_PASTILLES = {"lanceur": "Lanceur", "reseau": "Réseau", "midi": "MIDI",
                  "nfc": "NFC", "c411": "C411"}


def journaliser(message):
    try:
        with open(FICHIER_LOG, "a", encoding="utf-8") as flux:
            flux.write(time.strftime("%d/%m/%Y %H:%M:%S  ") + str(message) + "\n")
    except OSError:
        pass


def _get_json(url, timeout=2):
    with urllib.request.urlopen(url, timeout=timeout) as reponse:
        return json.loads(reponse.read().decode("utf-8"))


def _get_texte(url, timeout=2):
    with urllib.request.urlopen(url, timeout=timeout) as reponse:
        return reponse.read().decode("utf-8")


# --- État partagé (thread de mesures -> interface) ----------------------
class Etat:
    def __init__(self):
        self.verrou = threading.Lock()
        self.cpu = 0.0
        self.ram = 0
        self.gpu = None          # None = indisponible
        self.temp_cpu = None
        self.temp_gpu = None
        self.sante = {}          # nom -> bool
        self.meteo_txt = None
        self.meteo_cond = None


ETAT = Etat()


def boucle_mesures():
    """Rafraîchit l'état partagé ; ne touche jamais à tkinter."""
    psutil.cpu_percent(interval=None)          # amorçage
    while True:
        with ETAT.verrou:
            ETAT.cpu = psutil.cpu_percent(interval=None)
            ETAT.ram = psutil.virtual_memory().percent
        try:
            champs = dict(p.split("=", 1)
                          for p in _get_texte(URL_SYSTEME).strip().split(";") if "=" in p)
            with ETAT.verrou:
                ETAT.gpu = int(champs.get("gpu_util", -1))
                ETAT.gpu = None if ETAT.gpu < 0 else ETAT.gpu
                ETAT.temp_cpu = int(champs.get("cpu_temp", -1))
                ETAT.temp_cpu = None if ETAT.temp_cpu <= 0 else ETAT.temp_cpu
                ETAT.temp_gpu = int(champs.get("gpu_temp", -1))
                ETAT.temp_gpu = None if ETAT.temp_gpu <= 0 else ETAT.temp_gpu
        except (OSError, ValueError):
            with ETAT.verrou:
                ETAT.gpu = ETAT.temp_cpu = ETAT.temp_gpu = None
        try:
            texte = _get_texte(URL_SANTE)
            avec = dict(p.split("=", 1) for p in texte.strip().split(";") if "=" in p)
            with ETAT.verrou:
                ETAT.sante = {nom: avec.get(nom) == "1" for nom in PASTILLES}
        except (OSError, ValueError):
            with ETAT.verrou:
                ETAT.sante = {}
        try:
            champs = dict(p.split("=", 1)
                          for p in _get_texte(URL_METEO).strip().split(";") if "=" in p)
            with ETAT.verrou:
                ETAT.meteo_txt = champs.get("txt") or None
                cond = champs.get("cond") or None
                ETAT.meteo_cond = cond if cond in ("clear", "cloud", "rain",
                                                   "snow", "storm", "fog") else None
        except (OSError, ValueError):
            with ETAT.verrou:
                ETAT.meteo_txt = ETAT.meteo_cond = None
        time.sleep(2.0)


# --- Dessin -------------------------------------------------------------
def arrondi(canvas, x1, y1, x2, y2, rayon, **kwargs):
    """Rectangle arrondi sur un Canvas (polygone lissé)."""
    points = [x1 + rayon, y1, x2 - rayon, y1, x2, y1, x2, y1 + rayon,
              x2, y2 - rayon, x2, y2, x2 - rayon, y2, x1 + rayon, y2,
              x1, y2, x1, y2 - rayon, x1, y1 + rayon, x1, y1]
    return canvas.create_polygon(points, smooth=True, **kwargs)


class Jauge:
    """Arc de progression 270°, rendu PIL antialiasé (le Canvas tkinter
    pixelise), anneau et texte parfaitement concentriques."""

    LARGEUR_TRAIT = 9
    RAYON = 36
    SUR_ECHANTILLONNAGE = 4
    ANGLE_DEBUT = 130            # ouverture symétrique vers le bas
    AMPLITUDE = 280

    def __init__(self, canvas, cx, cy, titre):
        self.canvas = canvas
        self.cx, self.cy = cx, cy
        self.titre = titre
        self.derniere_valeur = None
        self.derniere_image = None      # référence PhotoImage (anti-GC)
        cote = 2 * (self.RAYON + self.LARGEUR_TRAIT // 2 + 2)
        self.cote = cote
        self.id_anneau = canvas.create_image(cx, cy, image="")
        self.id_texte = canvas.create_text(
            cx, cy, text="—", font=("Segoe UI Semibold", 15), fill=TEXT)
        self.id_titre = canvas.create_text(
            cx, cy + self.RAYON + 16, text=titre,
            font=("Segoe UI", 10), fill=MUTED)

    def _rendre(self, valeur, couleur):
        """Dessine l'anneau à 4x puis réduit (antialiasing)."""
        ech = self.SUR_ECHANTILLONNAGE
        cote = self.cote * ech
        img = Image.new("RGBA", (cote, cote), (0, 0, 0, 0))
        dessin = ImageDraw.Draw(img)
        marge = (self.LARGEUR_TRAIT // 2 + 2) * ech
        boite = (marge, marge, cote - marge, cote - marge)
        fin = self.ANGLE_DEBUT + self.AMPLITUDE
        dessin.arc(boite, self.ANGLE_DEBUT, fin,
                   fill=LINE, width=self.LARGEUR_TRAIT * ech)
        if valeur > 0:
            dessin.arc(boite, self.ANGLE_DEBUT,
                       self.ANGLE_DEBUT + max(1.0, self.AMPLITUDE * valeur / 100.0),
                       fill=couleur, width=self.LARGEUR_TRAIT * ech)
        img = img.resize((self.cote, self.cote), Image.LANCZOS)
        self.derniere_image = ImageTk.PhotoImage(img)
        self.canvas.itemconfigure(self.id_anneau, image=self.derniere_image)

    def mettre(self, valeur, sous_texte=None):
        if valeur is None:
            if self.derniere_valeur is not None:
                self._rendre(0, LINE)
                self.derniere_valeur = None
            self.canvas.itemconfigure(self.id_texte, text="—", fill=MUTED)
        else:
            if (self.derniere_valeur is None
                    or abs(valeur - self.derniere_valeur) >= 1.0):
                couleur = ACCENT if valeur < 85 else DANGER
                self._rendre(valeur, couleur)
                self.derniere_valeur = valeur
            self.canvas.itemconfigure(self.id_texte,
                                      text="%d%%" % round(valeur), fill=TEXT)
        if sous_texte is not None:
            self.canvas.itemconfigure(self.id_titre,
                                      text="%s  %s" % (self.titre, sous_texte))


class MeteoAnimee:
    """Pictogrammes météo dessinés sur mesure (PIL), à la palette du
    panneau : 60 frames antialiasées (2 s à 30 i/s) par condition, bien
    plus fluides que les 8 PNG du skin. Le dessin est suréchantillonné
    4x puis réduit, comme les jauges."""

    TAILLE = 64
    SS = 4
    IMAGES = 60

    OR = (240, 178, 58, 255)
    OR_CLAIR = (247, 203, 111, 255)
    NUAGE = (255, 255, 255, 242)
    NUAGE_SOMBRE = (172, 184, 210, 245)
    OMBRE = (32, 41, 67, 40)
    GOUTTE = (88, 104, 245, 225)
    FLOCON = (140, 170, 220, 240)   # bleu glacier : visible sur fond blanc
    BRUME = (148, 162, 190, 150)

    def __init__(self):
        self._condition = None
        self._frames = ()

    def frames(self, cond):
        if cond != self._condition:
            methode = getattr(self, "_" + cond, None)
            if methode is None:
                raise ValueError("condition inconnue : %s" % cond)
            self._frames = self._generer(methode)
            self._condition = cond
        return self._frames

    def _generer(self, methode):
        s = self.TAILLE * self.SS
        frames = []
        for i in range(self.IMAGES):
            t = i / self.IMAGES
            img = Image.new("RGBA", (s, s), (0, 0, 0, 0))
            methode(ImageDraw.Draw(img), t, s)
            img = img.filter(ImageFilter.GaussianBlur(2))
            frames.append(ImageTk.PhotoImage(
                img.resize((self.TAILLE, self.TAILLE), Image.LANCZOS)))
        return frames

    @staticmethod
    def _onde(t, tours=1.0):
        return math.sin(2 * math.pi * tours * t)

    def _nuage(self, d, t, s, sombre=False, opacite=1.0, dy=0.0):
        couleur = self.NUAGE_SOMBRE if sombre else self.NUAGE
        if opacite < 1.0:
            couleur = couleur[:3] + (int(couleur[3] * opacite),)
        u = s / 64.0
        dx = 1.5 * u * self._onde(t)
        dy = dy + 0.8 * u * self._onde(t, 2)
        d.ellipse([20*u+dx, 32*u+dy, 52*u+dx, 42*u+dy], fill=self.OMBRE)
        for (x0, y0, x1, y1) in ((14, 18, 40, 40), (28, 12, 56, 38),
                                 (10, 26, 54, 38)):
            d.ellipse([x0*u+dx, y0*u+dy, x1*u+dx, y1*u+dy], fill=couleur)

    def _clear(self, d, t, s):
        u = s / 64.0
        c = 32 * u
        puls = 1.0 + 0.06 * self._onde(t)
        r_halo = 20 * u * puls
        d.ellipse([c-r_halo, c-r_halo, c+r_halo, c+r_halo],
                  fill=(240, 178, 58, 55))
        r0, r1 = 21 * u, 27 * u
        for k in range(12):
            a = 2 * math.pi * k / 12 + 2 * math.pi * t
            x0, y0 = c + r0 * math.cos(a), c + r0 * math.sin(a)
            x1, y1 = c + r1 * math.cos(a), c + r1 * math.sin(a)
            d.line([x0, y0, x1, y1], fill=self.OR, width=max(1, int(2.5 * u)))
            rr = 1.6 * u
            d.ellipse([x1-rr, y1-rr, x1+rr, y1+rr], fill=self.OR)
        r = 13 * u
        d.ellipse([c-r, c-r, c+r, c+r], fill=self.OR)
        d.ellipse([c-0.72*r, c-0.72*r, c+0.72*r, c+0.72*r], fill=self.OR_CLAIR)

    def _cloud(self, d, t, s):
        self._nuage(d, t, s)

    def _rain(self, d, t, s):
        u = s / 64.0
        self._nuage(d, t, s, dy=-3 * u)
        for k in range(6):
            phase = (t + k / 6) % 1
            x = 20 * u + 5 * u * k + 1.5 * u * self._onde(phase, 2)
            y = 36 * u + 20 * u * phase
            alpha = 225 if phase < 0.85 else int(225 * (1 - (phase - 0.85) / 0.15))
            d.line([x, y, x - 2 * u, y + 6 * u],
                   fill=self.GOUTTE[:3] + (alpha,), width=max(1, int(2 * u)))

    def _snow(self, d, t, s):
        u = s / 64.0
        self._nuage(d, t, s, dy=-3 * u)
        for k in range(7):
            phase = (t + k / 7) % 1
            x = 18 * u + 4.5 * u * k + 3 * u * self._onde(phase, 2)
            y = 36 * u + 20 * u * phase
            r = 1.8 * u
            d.ellipse([x-r, y-r, x+r, y+r], fill=self.FLOCON)

    def _storm(self, d, t, s):
        u = s / 64.0
        self._nuage(d, t, s, sombre=True, dy=-3 * u)
        for k in range(4):
            phase = (t + k / 4) % 1
            x = 18 * u + 4 * u * k
            y = 38 * u + 15 * u * phase
            d.line([x, y, x - 1.5 * u, y + 5 * u],
                   fill=self.GOUTTE, width=max(1, int(1.5 * u)))
        flash = max(0.0, math.sin(2 * math.pi * 3 * t)) ** 6
        if flash > 0.05:
            eclair = self.OR[:3] + (int(255 * flash),)
            pts = ((34, 38), (29, 48), (33, 48), (27, 60),
                   (37, 46), (32, 46), (37, 38))
            d.polygon([(x * u, y * u) for x, y in pts], fill=eclair)

    def _fog(self, d, t, s):
        u = s / 64.0
        self._nuage(d, t, s, opacite=0.55, dy=-4 * u)
        for k in range(3):
            y = 38 * u + 8 * u * k
            dec = 6 * u * self._onde(t + k / 3)
            d.rounded_rectangle([12*u+dec, y, 52*u+dec, y + 3.5*u],
                                radius=1.75 * u, fill=self.BRUME)


# --- Panneau ------------------------------------------------------------
class Panneau:
    def __init__(self, racine, essai_au_dessus=False):
        self.essai_au_dessus = essai_au_dessus
        self.racine = racine
        racine.overrideredirect(True)
        racine.configure(bg=TRANSPARENCE)
        try:
            racine.attributes("-transparentcolor", TRANSPARENCE)
        except tk.TclError:
            pass
        racine.attributes("-topmost", False)

        self.canvas = tk.Canvas(racine, width=LARGEUR, height=HAUTEUR,
                                bg=TRANSPARENCE, highlightthickness=0)
        self.canvas.pack()

        arrondi(self.canvas, 2, 2, LARGEUR - 2, HAUTEUR - 2, 20,
                fill=PANEL, outline=LINE)

        # Horloge + date
        self.id_heure = self.canvas.create_text(
            34, 58, anchor="w", text="--:--",
            font=("Segoe UI Semibold", 42), fill=TEXT)
        self.id_date = self.canvas.create_text(
            36, 100, anchor="w", text="",
            font=("Segoe UI", 13), fill=MUTED)

        # Météo (icône animée + température)
        self.icone_meteo = None
        self.frames_meteo = ()
        self.frame_courant = 0
        self.id_meteo_img = self.canvas.create_image(
            LARGEUR - 118, 54, image="")
        self.id_meteo_txt = self.canvas.create_text(
            LARGEUR - 36, 54, anchor="e", text="",
            font=("Segoe UI Semibold", 22), fill=TEXT)
        self.cond_chargee = None

        # Jauges
        self.jauge_cpu = Jauge(self.canvas, 190, 195, "CPU")
        self.jauge_ram = Jauge(self.canvas, 380, 195, "RAM")
        self.jauge_gpu = Jauge(self.canvas, 570, 195, "GPU")

        # Pastilles services
        self.pastille_ids = {}
        x = 34
        for nom in PASTILLES:
            id_fond = arrondi(self.canvas, x, 268, x + 130, 296, 13,
                              fill=BG, outline=LINE)
            id_point = self.canvas.create_oval(
                x + 12, 276, x + 22, 286, fill=MUTED, outline="")
            id_texte = self.canvas.create_text(
                x + 30, 282, anchor="w", text=NOMS_PASTILLES[nom],
                font=("Segoe UI Semibold", 10), fill=MUTED)
            self.pastille_ids[nom] = (id_fond, id_point, id_texte)
            x += 142

        # Menu contextuel (clic droit)
        self.menu = tk.Menu(racine, tearoff=0)
        self.menu.add_command(label="Rafraîchir", command=self.rafraichir_tout)
        self.menu.add_command(label="Quitter", command=racine.destroy)
        self.canvas.bind("<Button-3>", self._menu)
        self.canvas.bind("<Button-1>", self._debut_deplacement)
        self.canvas.bind("<B1-Motion>", self._deplacement)
        self.canvas.bind("<ButtonRelease-1>", self._fin_deplacement)

        self._image_courante = None      # référence PhotoImage (anti-GC)
        self.meteo_animee = MeteoAnimee()
        self._meteo_generation = 0
        self.ancrage = None

        self._place()
        if not self.essai_au_dessus:
            self._fond_bureau()
            racine.after(500, self._tick_demi)
        racine.after(1000, self._tick_seconde)

    # --- position et couche ---
    def _place(self):
        position = {}
        try:
            position = json.loads(FICHIER_CONFIG.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            pass
        self.x = int(position.get("x", 3519))
        self.y = int(position.get("y", 60))
        self.racine.geometry("+%d+%d" % (self.x, self.y))

    def _sauver_position(self):
        try:
            DOSSIER_CONFIG.mkdir(parents=True, exist_ok=True)
            FICHIER_CONFIG.write_text(
                json.dumps({"x": self.x, "y": self.y}), encoding="utf-8")
        except OSError:
            pass

    def _hwnd(self):
        return ctypes.windll.user32.GetParent(self.racine.winfo_id())

    def _fond_bureau(self):
        """Envoie la fenêtre tout au fond, sans jamais voler le focus."""
        hwnd = self._hwnd()
        if not hwnd:
            self.racine.after(500, self._fond_bureau)
            return
        user32 = ctypes.windll.user32
        GWL_EXSTYLE = -20
        style = user32.GetWindowLongPtrW(hwnd, GWL_EXSTYLE)
        user32.SetWindowLongPtrW(
            hwnd, GWL_EXSTYLE, style | 0x08000000 | 0x00000080)  # NOACTIVATE|TOOLWINDOW
        user32.SetWindowPos(hwnd, 1, 0, 0, 0, 0, 0x0013)  # HWND_BOTTOM|NOMOVE|NOSIZE|NOACTIVATE
        self.racine.after(5000, self._fond_bureau)

    # --- interactions ---
    def _menu(self, evenement):
        self.menu.tk_popup(evenement.x_root, evenement.y_root)

    def _debut_deplacement(self, evenement):
        self.ancrage = (evenement.x_root - self.x, evenement.y_root - self.y)

    def _deplacement(self, evenement):
        if self.ancrage:
            self.x = evenement.x_root - self.ancrage[0]
            self.y = evenement.y_root - self.ancrage[1]
            self.racine.geometry("+%d+%d" % (self.x, self.y))

    def _fin_deplacement(self, evenement):
        if self.ancrage:
            self.ancrage = None
            self._sauver_position()

    def rafraichir_tout(self):
        threading.Thread(target=boucle_mesures, daemon=True).start()

    # --- rafraîchissement ---
    def _tick_seconde(self):
        maintenant = datetime.now()
        self.canvas.itemconfigure(self.id_heure, text=maintenant.strftime("%H:%M"))
        # En français : la locale C de Python donnerait l'anglais.
        date_fr = "%s %d %s %d" % (JOURS_FR[maintenant.weekday()],
                                   maintenant.day,
                                   MOIS_FR[maintenant.month - 1],
                                   maintenant.year)
        self.canvas.itemconfigure(self.id_date, text=date_fr)
        with ETAT.verrou:
            cpu, ram, gpu = ETAT.cpu, ETAT.ram, ETAT.gpu
            t_cpu, t_gpu = ETAT.temp_cpu, ETAT.temp_gpu
            sante = dict(ETAT.sante)
            meteo_txt, cond = ETAT.meteo_txt, ETAT.meteo_cond
        self.jauge_cpu.mettre(cpu, "%d°" % t_cpu if t_cpu else "")
        self.jauge_ram.mettre(ram)
        self.jauge_gpu.mettre(gpu, "%d°" % t_gpu if t_gpu else "")
        for nom, ids in self.pastille_ids.items():
            ok = sante.get(nom)
            id_fond, id_point, id_texte = ids
            if ok is None:
                self.canvas.itemconfigure(id_point, fill=MUTED)
                self.canvas.itemconfigure(id_texte, fill=MUTED)
            elif ok:
                self.canvas.itemconfigure(id_point, fill=VERT)
                self.canvas.itemconfigure(id_texte, fill=TEXT)
            else:
                self.canvas.itemconfigure(id_point, fill=DANGER)
                self.canvas.itemconfigure(id_texte, fill=DANGER)
        if meteo_txt is None:
            self.canvas.itemconfigure(self.id_meteo_txt, text="—", fill=MUTED)
        else:
            self.canvas.itemconfigure(self.id_meteo_txt, text=meteo_txt.split(" ")[0] + "°",
                                      fill=TEXT)
        self._meteo(cond)
        self.racine.after(1000, self._tick_seconde)

    def _tick_demi(self):
        """Fond périodique : renvoyer la fenêtre au fond (elle ne bouge plus)."""
        self._fond_bureau_once()
        self.racine.after(5000, self._tick_demi)

    def _fond_bureau_once(self):
        hwnd = self._hwnd()
        if hwnd:
            ctypes.windll.user32.SetWindowPos(hwnd, 1, 0, 0, 0, 0, 0x0013)

    def _tick_meteo(self, generation):
        if generation != self._meteo_generation or not self.frames_meteo:
            return
        self.frame_courant = (self.frame_courant + 1) % len(self.frames_meteo)
        self._image_courante = self.frames_meteo[self.frame_courant]
        self.canvas.itemconfigure(self.id_meteo_img, image=self._image_courante)
        self.racine.after(33, lambda: self._tick_meteo(generation))

    def _meteo(self, cond):
        """Pictogramme animé dessiné (30 i/s) ; repli sur les PNG du skin
        si le dessin procédural échoue."""
        if cond == self.cond_chargee:
            return
        self.cond_chargee = cond
        self.frame_courant = 0
        self.frames_meteo = ()
        self._meteo_generation += 1
        if cond:
            try:
                self.frames_meteo = tuple(
                    self.meteo_animee.frames(cond))
            except Exception as exc:
                journaliser("Picto animé %s impossible, repli PNG : %s"
                            % (cond, exc))
                for i in range(8):
                    try:
                        self.frames_meteo += (tk.PhotoImage(file=str(
                            DOSSIER_ICONES / cond / ("%d.png" % i))),)
                    except tk.TclError:
                        break
        if self.frames_meteo:
            self._tick_meteo(self._meteo_generation)


def main():
    journaliser("=== Ziskbit panel (en-tête) ===")
    journaliser("Icônes météo : %s" % DOSSIER_ICONES)
    essai_au_dessus = "--dessus" in sys.argv   # test : premier plan au lieu du fond
    try:
        ctypes.windll.shcore.SetProcessDpiAwareness(1)
    except Exception:
        pass
    racine = tk.Tk()
    Panneau(racine, essai_au_dessus=essai_au_dessus)
    if essai_au_dessus:
        racine.attributes("-topmost", True)
    threading.Thread(target=boucle_mesures, daemon=True).start()
    racine.mainloop()
    journaliser("Panneau fermé.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
