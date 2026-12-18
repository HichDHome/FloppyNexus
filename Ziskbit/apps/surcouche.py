# -*- coding: utf-8 -*-
"""Surcouche visuelle des événements MIDI : pastille flottante en bas d'écran.

Quand une action mappée se déclenche, une pastille « pilule » apparaît en
bas-centre de l'écran : badge circulaire coloré selon le type d'action (avec
anneau de progression animé autour du pictogramme pour les knobs et faders),
titre et pourcentage. Elle apparaît en fondu avec une légère montée et
s'efface en fondu après ~1,4 s sans activité.

La forme est dessinée avec Pillow en sur-échantillonnage 4× puis réduite
(LANCZOS) : vrais demi-cercles parfaits et bords lissés (anti-aliasés),
ce que le Canvas de Tk ne sait pas faire (pas d'arcs nets, pas de
lissage). Les textes (pictogramme, titre, pourcentage) restent des polices
Tk dessinées par-dessus l'image, pour rester nets et recolorables à chaud.

Réglable depuis le volet MIDI (bouton « Pastilles… ») : activation,
thème de couleurs et échelle. Les réglages vivent dans
%LOCALAPPDATA%/Ziskbit/surcouche.json et sont lus à chaud : changer
thème/échelle dans le volet s'applique en ~1 s, sans redémarrage.

Le fil Tk tourne en tâche de fond du service (pythonw) : les volets peuvent
être fermés, la pastille s'affiche quand même. Les événements arrivent par
une file : seuls le dernier picto/valeur/titre comptent, le rendu est
limité à ~30 img/s quelle que soit la cadence MIDI.
"""
import json
import os
import queue
import threading
from pathlib import Path

L_BASE, H_BASE = 340, 96
TRANSPARENCE = "#010101"   # couleur clé : invisible
DUREE = 1.4                # secondes avant effacement (par défaut)
SUR_ECH = 4                # sur-échantillonnage du dessin Pillow (anti-aliasing)

# Thèmes : nom -> couleurs (fond, contour, accent, texte). Fond sombre et
# profond, contour discret, accent vif : la pastille doit se lire d'un coup
# d'œil sans casser le fond d'écran. Les clés sont celles que le volet MIDI
# affiche dans son aperçu (surcouche_themes_couleurs) — ne pas les renommer.
THEMES = {
    "Nuit":     {"fond": "#10141c", "contour": "#2b3547", "accent": "#4f8cff", "texte": "#f2f5fb"},
    "Ardoise":  {"fond": "#171c26", "contour": "#3b455f", "accent": "#7aa2ff", "texte": "#eef2fa"},
    "Aurore":   {"fond": "#f7f8fc", "contour": "#d3dae8", "accent": "#4f63ff", "texte": "#1c2437"},
    "Ambre":    {"fond": "#171310", "contour": "#4d3c29", "accent": "#ffb84d", "texte": "#faf3e7"},
    "Rose":     {"fond": "#1a1216", "contour": "#513545", "accent": "#ff70a6", "texte": "#fdeef4"},
}

CONFIG_DEFAUT = {"actif": True, "theme": "Nuit", "echelle": 1.0, "duree": DUREE}

APPDATA = Path(os.environ.get("LOCALAPPDATA", str(Path.home() / "AppData/Local")))
FICHIER_CONFIG = APPDATA / "Ziskbit" / "surcouche.json"

PICTOS = {
    "voicemeeter": "🎚️",
    "lampe": "💡",
    "obs": "🎥",
    "launch_exe": "🚀",
    "disquette": "🎮",
    "url": "🌐",
    "hotkey": "⌨️",
    "commande": "⚙️",
}

# Couleur du badge (et de l'anneau de progression) par pictogramme : chaque
# type d'action a sa teinte, pour une lecture instantanée en périphérie de
# vision. La teinte est diluée dans le fond du thème (voir _melange).
COULEURS_PICTOS = {
    "🎚️": "#4f8cff",   # fader / volume : bleu
    "🎛️": "#8b93a7",   # knob / réglage : gris bleuté
    "💡": "#ffb84d",   # lampe : ambre
    "🎤": "#34d399",   # micro : vert
    "🎥": "#a78bfa",   # obs : violet
    "🚀": "#34d399",   # lancement : vert
    "🎮": "#f472b6",   # disquette : rose
    "🌐": "#38bdf8",   # url : cyan
    "⌨️": "#94a3b8",   # raccourci : gris bleuté
    "⚙️": "#fbbf24",   # commande : jaune
    "🔊": "#38bdf8",   # volume : cyan
    "🔇": "#64748b",   # muet : gris
    "⏺": "#ef4444",   # enregistrement : rouge
    "🎨": "#f472b6",   # couleur : rose
    "🌡️": "#fb923c",  # température : orange
    "🖥️": "#94a3b8",  # écran / PC : gris bleuté
    "🎵": "#a78bfa",   # musique : violet
    "⏰": "#fbbf24",   # minuteur : jaune
    "🔔": "#fbbf24",   # notification : jaune
}


def _melange(c1: str, c2: str, t: float) -> str:
    """Mélange deux couleurs hex (#rrggbb) : t=0 → c1, t=1 → c2."""
    try:
        r1, v1, b1 = int(c1[1:3], 16), int(c1[3:5], 16), int(c1[5:7], 16)
        r2, v2, b2 = int(c2[1:3], 16), int(c2[3:5], 16), int(c2[5:7], 16)
        m = lambda a, b: int(round(a + (b - a) * t))
        return "#%02x%02x%02x" % (m(r1, r2), m(v1, v2), m(b1, b2))
    except Exception:
        return c1


def _rgb(couleur: str):
    """'#rrggbb' -> (r, v, b)."""
    return (int(couleur[1:3], 16), int(couleur[3:5], 16), int(couleur[5:7], 16))


def config_lire() -> dict:
    """Réglages actuels, valeurs par défaut garanties et bornées."""
    cfg = dict(CONFIG_DEFAUT)
    try:
        cfg.update(json.loads(FICHIER_CONFIG.read_text(encoding="utf-8")))
    except Exception:
        pass
    if cfg.get("theme") not in THEMES:
        cfg["theme"] = CONFIG_DEFAUT["theme"]
    try:
        cfg["echelle"] = round(min(2.0, max(0.5, float(cfg["echelle"]))), 2)
    except (TypeError, ValueError):
        cfg["echelle"] = 1.0
    try:
        cfg["duree"] = round(min(5.0, max(0.5, float(cfg["duree"]))), 2)
    except (TypeError, ValueError):
        cfg["duree"] = DUREE
    cfg["actif"] = bool(cfg.get("actif", True))
    return cfg


def config_ecrire(partiel: dict) -> dict:
    """Fusionne et enregistre les réglages (appliqués à chaud par le service)."""
    cfg = config_lire()
    cfg.update(partiel or {})
    if cfg.get("theme") not in THEMES:
        cfg["theme"] = CONFIG_DEFAUT["theme"]
    FICHIER_CONFIG.parent.mkdir(parents=True, exist_ok=True)
    FICHIER_CONFIG.write_text(json.dumps(cfg, ensure_ascii=False, indent=2),
                              encoding="utf-8")
    return cfg


class Surcouche:
    """Point d'entrée : afficher(picto, pourcent, titre) depuis n'importe quel fil."""

    def __init__(self):
        self.file = queue.Queue()
        self.thread = None
        self._cfg = config_lire()
        self._cfg_quand = 0.0

    def cfg_fraiche(self) -> dict:
        """Config relue au plus toutes les 0,8 s (changements à chaud)."""
        import time as _time
        if _time.time() - self._cfg_quand > 0.8:
            self._cfg = config_lire()
            self._cfg_quand = _time.time()
        return self._cfg

    def afficher(self, picto, pourcent=None, titre=""):
        cfg = self.cfg_fraiche()
        if not cfg["actif"]:
            return
        if self.thread is None:
            self.thread = threading.Thread(
                target=_boucle, args=(self,), daemon=True, name="surcouche")
            self.thread.start()
        self.file.put((str(picto), pourcent, str(titre)[:22]))


def _dessiner_pilule(L: int, H: int, s: float, theme: dict, coul: str):
    """Dessine la pilule en sur-échantillonnage et renvoie l'image finale RGBA.

    La version sur-échantillonnée (sans anneau de progression) est aussi
    renvoyée : l'anneau est tracé par-dessus à chaque image avant réduction,
    pour rester anti-aliasé.
    """
    from PIL import Image, ImageDraw, ImageChops
    ss = SUR_ECH
    fond, contour, texte = theme["fond"], theme["contour"], theme["texte"]
    W, Hh = L * ss, H * ss
    img = Image.new("RGBA", (W, Hh), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    m = 2 * ss                                  # marge pour le liseré
    rayon = (Hh - 2 * m) // 2                   # pilule : coins pleinement ronds
    bbox = [m, m, W - m, Hh - m]

    # Corps de la pilule, opaque, avec son liseré.
    d.rounded_rectangle(bbox, radius=rayon, fill=_rgb(fond),
                        outline=_rgb(_melange(fond, "#ffffff", 0.22)),
                        width=max(1, round(1.5 * s * ss)))

    # Relief de verre : dégradé vertical DANS la pilule (clair en haut,
    # ombré en bas), masqué par la forme exacte de la pilule.
    masque = Image.new("L", (W, Hh), 0)
    ImageDraw.Draw(masque).rounded_rectangle(bbox, radius=rayon, fill=255)
    grad = Image.new("RGBA", (W, Hh), (0, 0, 0, 0))
    gd = ImageDraw.Draw(grad)
    for y in range(m, Hh - m):
        t = (y - m) / max(1, (Hh - 2 * m))
        if t < 0.45:
            a = int(18 * (1 - t / 0.45))
            gd.line([(m, y), (W - m, y)], fill=(255, 255, 255, a))
        else:
            a = int(34 * ((t - 0.45) / 0.55))
            gd.line([(m, y), (W - m, y)], fill=(0, 0, 0, a))
    alpha_masque = ImageChops.multiply(grad.getchannel("A"), masque)
    img = Image.alpha_composite(img, Image.merge(
        "RGBA", (*grad.split()[:3], alpha_masque)))

    d = ImageDraw.Draw(img)

    # Badge circulaire : disque teinté de la couleur de l'action, liseré
    # plus soutenu (couleurs opaques calculées — pas de transparence Tk).
    cx, cy = int(52 * s) * ss, (Hh // 2)
    r = int(30 * s) * ss
    d.ellipse([cx - r, cy - r, cx + r, cy + r],
              fill=_rgb(_melange(fond, coul, 0.30)),
              outline=_rgb(_melange(fond, coul, 0.60)),
              width=max(1, round(1 * s * ss)))
    return img, (cx, cy, r)


def _boucle(surc):
    import tkinter as tk
    from PIL import Image, ImageDraw, ImageTk
    import time as _time

    # Pillow ≥ 9.1 : Image.Resampling.LANCZOS ; alias historique sinon.
    RESAMPLE = getattr(Image, "Resampling", Image).LANCZOS

    root = tk.Tk()
    root.overrideredirect(True)          # sans barre ni bord
    root.attributes("-topmost", True)
    root.attributes("-transparentcolor", TRANSPARENCE)
    cv = tk.Canvas(root, bg=TRANSPARENCE, highlightthickness=0, bd=0)
    cv.pack()

    # alpha / montée : fondu d'apparition et glissé vers le haut (12 px).
    etat = {"picto": "", "titre": "", "cible": None, "courant": None,
            "visible": False, "deadline": 0.0, "cle": None,
            "alpha": 0.0, "montee": 12.0, "couleur": "#8b93a7",
            "img_ss": None, "photo": None, "ids": None, "centre": None}

    def geometrie(cfg, decalage=0.0):
        s = cfg["echelle"]
        L, H = int(L_BASE * s), int(H_BASE * s)
        ec_w = root.winfo_screenwidth()
        ec_h = root.winfo_screenheight()
        y = ec_h - H - 90 + int(decalage * s)
        root.geometry("%dx%d+%d+%d" % (L, H, (ec_w - L) // 2, y))
        cv.config(width=L, height=H)
        return L, H

    def construire(cfg):
        """(Re)dessine la pastille pour le thème/l'échelle/la couleur courants."""
        from PIL import Image
        theme = THEMES.get(cfg["theme"], THEMES["Nuit"])
        s = cfg["echelle"]
        L, H = geometrie(cfg)
        img_ss, centre = _dessiner_pilule(L, H, s, theme, etat["couleur"])
        etat["img_ss"] = img_ss
        etat["centre"] = centre
        etat["cle"] = (cfg["theme"], cfg["echelle"], etat["couleur"])
        cv.delete("all")
        etat["photo"] = ImageTk.PhotoImage(
            img_ss.resize((L, H), RESAMPLE), master=root)
        cv.create_image(0, 0, anchor="nw", image=etat["photo"], tags="img")
        cx, cy, r = centre
        # centre est en pixels sur-échantillonnés : tout ramener à l'échelle 1.
        cx, cy, r = cx // SUR_ECH, cy // SUR_ECH, r // SUR_ECH
        fond, texte = theme["fond"], theme["texte"]
        # Textes par-dessus l'image (polices Tk nettes et recolorables).
        picto_id = cv.create_text(cx, cy - int(1 * s), text=etat["picto"],
                                  font=("Segoe UI Emoji", max(9, int(26 * s))),
                                  fill=texte)
        tx = int(100 * s)
        titre_id = cv.create_text(tx, H // 2 - int(11 * s), text=etat["titre"],
                                  font=("Segoe UI", max(8, int(16 * s)), "bold"),
                                  fill=texte, anchor="w")
        pct_id = cv.create_text(tx, H // 2 + int(13 * s), text="",
                                font=("Segoe UI", max(8, int(13 * s)), "bold"),
                                fill=etat["couleur"], anchor="w")
        etat["ids"] = (picto_id, titre_id, pct_id)
        if etat["cible"] is not None and etat["courant"] is not None:
            cv.itemconfig(pct_id, text="%d %%" % round(etat["courant"]))

    def publier(cfg, courant=None):
        """Réduit l'image sur-échantillonnée (avec l'anneau si progression)."""
        from PIL import Image, ImageDraw
        s = cfg["echelle"]
        L, H = int(L_BASE * s), int(H_BASE * s)
        img = etat["img_ss"]
        if courant is not None and img is not None:
            img = img.copy()
            cx, cy, r = etat["centre"]
            rt = r + int(6 * s) * SUR_ECH
            fond = THEMES.get(cfg["theme"], THEMES["Nuit"])["fond"]
            d = ImageDraw.Draw(img)
            d.arc([cx - rt, cy - rt, cx + rt, cy + rt], start=-90, end=270,
                  fill=_rgb(_melange(fond, etat["couleur"], 0.18)),
                  width=max(2, round(5 * s * SUR_ECH)))
            # PIL mesure les angles dans le sens horaire depuis 3 h : -90 = haut.
            d.arc([cx - rt, cy - rt, cx + rt, cy + rt], start=-90,
                  end=-90 + max(0.5, min(100.0, courant)) * 3.6,
                  fill=_rgb(etat["couleur"]),
                  width=max(2, round(5 * s * SUR_ECH)))
        elif img is None:
            return
        etat["photo"] = ImageTk.PhotoImage(img.resize((L, H), RESAMPLE),
                                           master=root)
        items = cv.find_withtag("img")
        if items:
            cv.itemconfig(items[0], image=etat["photo"])
        else:
            cv.create_image(0, 0, anchor="nw", image=etat["photo"], tags="img")

    def dessine(cfg):
        picto_id, titre_id, pct_id = etat["ids"]
        s = cfg["echelle"]
        H = int(H_BASE * s)
        tx = int(100 * s)
        cible = etat["cible"]
        courant = etat["courant"]
        if cible is not None:
            if courant is None:
                courant = cible
            courant += (cible - courant) * 0.3
            if abs(cible - courant) < 0.6:
                courant = cible
            etat["courant"] = courant
            cv.itemconfig(pct_id, text="%d %%" % round(courant))
        for item in (titre_id, pct_id):
            cv.itemconfig(item, state=("normal" if (cible is not None or item == titre_id)
                                       else "hidden"))
        # Titre centré seul sans pourcentage, empilé avec lui sinon.
        y = H // 2 - int(11 * s) if cible is not None else H // 2
        cv.coords(titre_id, tx, y)
        publier(cfg, courant if cible is not None else None)

    def tick():
        maintenant = _time.time()
        cfg = surc.cfg_fraiche()
        if (cfg["theme"], cfg["echelle"], etat["couleur"]) != etat["cle"]:
            construire(cfg)
        # Vide la file : le dernier evenement gagne.
        dernier = None
        try:
            while True:
                dernier = surc.file.get_nowait()
        except queue.Empty:
            pass
        if dernier is not None:
            picto, pourcent, titre = dernier
            if picto != etat["picto"]:
                etat["picto"] = picto
                cv.itemconfig(etat["ids"][0], text=picto)
                etat["couleur"] = COULEURS_PICTOS.get(picto, "#8b93a7")
                construire(cfg)   # recolore badge + anneau
            if titre != etat["titre"]:
                etat["titre"] = titre
                cv.itemconfig(etat["ids"][1], text=titre)
            etat["cible"] = None if pourcent is None else max(0.0, min(100.0, float(pourcent)))
            if etat["cible"] is not None and etat["courant"] is None:
                etat["courant"] = etat["cible"]  # premier affichage : pas de rattrapage
            elif etat["cible"] is None:
                etat["courant"] = None
            etat["deadline"] = maintenant + cfg["duree"]
            if not etat["visible"]:
                etat["visible"] = True
                etat["alpha"] = 0.0
                etat["montee"] = 12.0
                root.deiconify()
                root.lift()
            dessine(cfg)
        elif etat["visible"] and (maintenant >= etat["deadline"] or not cfg["actif"]):
            # Fondu de sortie : l'alpha descend, la fenêtre se retire à 0.
            etat["alpha"] -= 0.18
            if etat["alpha"] <= 0.0:
                etat["visible"] = False
                etat["courant"] = None
                etat["alpha"] = 0.0
                root.withdraw()
        # Fondu d'entrée + glissé vers le haut pendant l'apparition.
        if etat["visible"]:
            if etat["alpha"] < 1.0:
                etat["alpha"] = min(1.0, etat["alpha"] + 0.14)
            try:
                root.attributes("-alpha", round(etat["alpha"], 2))
            except Exception:
                pass
            if etat["montee"] > 0.0:
                etat["montee"] = max(0.0, etat["montee"] - 1.5)
                geometrie(cfg, etat["montee"])
        root.after(33 if etat["visible"] else 120, tick)

    root.withdraw()
    root.after(120, tick)
    root.mainloop()


SURCOUCHE = Surcouche()


if __name__ == "__main__":
    # Demonstration : python surcouche.py
    import time as _time
    SURCOUCHE.afficher("💡", 40, "Luminosité")
    _time.sleep(1.8)
    SURCOUCHE.afficher("🎚️", 75, "MASTER")
    _time.sleep(1.8)
    SURCOUCHE.afficher("🎥", None, "Scène Jeu")
    _time.sleep(1.8)
    SURCOUCHE.afficher("💡", 100, "On/Off")
    _time.sleep(2.0)
