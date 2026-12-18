# -*- coding: utf-8 -*-
"""Surcouche visuelle des événements MIDI : pastille flottante en bas d'écran.

Quand une action mappée se déclenche, une petite pastille transparente
apparaît brièvement en bas-centre de l'écran : pictogramme de l'action,
titre, et arc de cercle animé avec le pourcentage MIDI (pour les knobs et
faders). Elle s'efface d'elle-même après ~1,4 s sans activité.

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

L_BASE, H_BASE = 380, 128
TRANSPARENCE = "#010101"   # couleur clé : invisible
DUREE = 1.4                # secondes avant effacement (par défaut)

# Thèmes : nom -> couleurs (fond, contour, accent, texte).
THEMES = {
    "Nuit":     {"fond": "#14181f", "contour": "#39414e", "accent": "#3ddc97", "texte": "#e8ecf4"},
    "Ardoise":  {"fond": "#1d2230", "contour": "#4a5470", "accent": "#6e9cff", "texte": "#eef1fa"},
    "Aurore":   {"fond": "#f2f4fa", "contour": "#c6cddf", "accent": "#5868f5", "texte": "#202943"},
    "Ambre":    {"fond": "#1c1712", "contour": "#5a4632", "accent": "#ffb454", "texte": "#f6efe4"},
    "Rose":     {"fond": "#20161b", "contour": "#5c3a48", "accent": "#ff6b9d", "texte": "#fbeef3"},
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
    """Fusionne et enregistre les réglages (appliqués à chaud par le service).

    Les valeurs sont re-bornées à la prochaine lecture (config_lire).
    """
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


def _boucle(surc):
    import tkinter as tk
    import time as _time

    root = tk.Tk()
    root.overrideredirect(True)          # sans barre ni bord
    root.attributes("-topmost", True)
    root.attributes("-transparentcolor", TRANSPARENCE)
    try:
        root.attributes("-alpha", 0.96)
    except Exception:
        pass
    cv = tk.Canvas(root, bg=TRANSPARENCE, highlightthickness=0)
    cv.pack()

    etat = {"picto": "", "titre": "", "cible": None, "courant": None,
            "visible": False, "deadline": 0.0, "ids": None, "cle": None}

    def construire(cfg):
        """(Re)dessine la pastille pour le thème/l'échelle courants."""
        theme = THEMES.get(cfg["theme"], THEMES["Nuit"])
        s = cfg["echelle"]
        L, H = int(L_BASE * s), int(H_BASE * s)
        ec_w = root.winfo_screenwidth()
        ec_h = root.winfo_screenheight()
        root.geometry("%dx%d+%d+%d" % (L, H, (ec_w - L) // 2, ec_h - H - 90))
        cv.config(width=L, height=H)
        cv.delete("all")
        rayon = int(30 * s)
        pts = [2 + rayon, 2, L - 2 - rayon, 2, L - 2, 2, L - 2, 2 + rayon,
               L - 2, H - 2 - rayon, L - 2, H - 2, L - 2 - rayon, H - 2,
               2 + rayon, H - 2, 2, H - 2, 2, H - 2 - rayon, 2, 2 + rayon]
        cv.create_polygon(pts, smooth=True, fill=theme["fond"],
                          outline=theme["contour"], width=max(1, int(2 * s)))
        picto_id = cv.create_text(int(36 * s), H // 2, text="",
                                  font=("Segoe UI Emoji", max(8, int(32 * s))),
                                  fill=theme["texte"], anchor="w")
        titre_id = cv.create_text(int(112 * s), H // 2, text="",
                                  font=("Segoe UI", max(8, int(18 * s))),
                                  fill=theme["texte"], anchor="w", width=int(160 * s))
        anneau_fond = cv.create_arc(L - int(118 * s), H // 2 - int(40 * s),
                                    L - int(30 * s), H // 2 + int(40 * s),
                                    style="arc", start=90, extent=-360,
                                    outline=theme["contour"], width=max(2, int(7 * s)))
        anneau = cv.create_arc(L - int(118 * s), H // 2 - int(40 * s),
                               L - int(30 * s), H // 2 + int(40 * s),
                               style="arc", start=90, extent=0,
                               outline=theme["accent"], width=max(2, int(7 * s)))
        texte_pct = cv.create_text(L - int(74 * s), H // 2, text="",
                                   font=("Segoe UI", max(8, int(17 * s)), "bold"),
                                   fill=theme["texte"])
        etat["ids"] = (picto_id, titre_id, anneau_fond, anneau, texte_pct)
        etat["cle"] = (cfg["theme"], cfg["echelle"])

    def dessine(cfg):
        picto_id, titre_id, anneau_fond, anneau, texte_pct = etat["ids"]
        theme = THEMES.get(cfg["theme"], THEMES["Nuit"])
        cible = etat["cible"]
        if cible is not None:
            courant = etat["courant"]
            if courant is None:
                courant = cible
            courant += (cible - courant) * 0.3
            if abs(cible - courant) < 0.6:
                courant = cible
            etat["courant"] = courant
            cv.itemconfig(anneau, extent=-max(0.5, min(100.0, courant)) * 3.6)
            cv.itemconfig(texte_pct, text="%d %%" % round(courant))
        cv.itemconfig(anneau_fond, state=("normal" if cible is not None else "hidden"))
        cv.itemconfig(anneau, state=("normal" if cible is not None else "hidden"))
        cv.itemconfig(texte_pct, state=("normal" if cible is not None else "hidden"))

    def tick():
        maintenant = _time.time()
        cfg = surc.cfg_fraiche()
        if (cfg["theme"], cfg["echelle"]) != etat["cle"]:
            construire(cfg)
        # Vide la file : le dernier evenement gagne.
        dernier = None
        try:
            while True:
                dernier = file_evenements.get_nowait()
        except queue.Empty:
            pass
        if dernier is not None:
            picto, pourcent, titre = dernier
            if picto != etat["picto"]:
                etat["picto"] = picto
                cv.itemconfig(etat["ids"][0], text=picto)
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
                root.deiconify()
                root.lift()
            dessine(cfg)
        elif etat["visible"] and (maintenant >= etat["deadline"] or not cfg["actif"]):
            etat["visible"] = False
            etat["courant"] = None
            root.withdraw()
        root.after(33 if etat["visible"] else 120, tick)

    # la boucle lit la même file que Surcouche.afficher remplit
    file_evenements = surc.file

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
