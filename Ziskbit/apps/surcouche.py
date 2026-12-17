# -*- coding: utf-8 -*-
"""Surcouche visuelle des événements MIDI : pastille flottante en bas d'écran.

Quand une action mappée se déclenche, une petite pastille transparente
apparaît brièvement en bas-centre de l'écran : pictogramme de l'action,
titre, et arc de cercle animé avec le pourcentage MIDI (pour les knobs et
faders). Elle s'efface d'elle-même après ~1,4 s sans activité.

Le fil Tk tourne en tâche de fond du service (pythonw) : les volets peuvent
être fermés, la pastille s'affiche quand même. Les événements arrivent par
une file : seuls le dernier picto/valeur/titre comptent, le rendu est
limité à ~30 img/s quelle que soit la cadence MIDI.
"""
import queue
import threading

L, H = 380, 128
FOND = "#14181f"
CONTOUR = "#39414e"
TRANSPARENCE = "#010101"   # couleur clé : invisible
BLANC = "#e8ecf4"
GRIS = "#8a919f"
ACCENT = "#3ddc97"
DUREE = 1.4                # secondes avant effacement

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


class Surcouche:
    """Point d'entrée : afficher(picto, pourcent, titre) depuis n'importe quel fil."""

    def __init__(self):
        self.file = queue.Queue()
        self.thread = None

    def afficher(self, picto, pourcent=None, titre=""):
        if self.thread is None:
            self.thread = threading.Thread(
                target=_boucle, args=(self.file,), daemon=True, name="surcouche")
            self.thread.start()
        self.file.put((str(picto), pourcent, str(titre)[:22]))


def _boucle(file):
    import tkinter as tk

    root = tk.Tk()
    root.overrideredirect(True)          # sans barre ni bord
    root.attributes("-topmost", True)
    root.attributes("-transparentcolor", TRANSPARENCE)
    try:
        root.attributes("-alpha", 0.96)
    except Exception:
        pass
    ec_w = root.winfo_screenwidth()
    ec_h = root.winfo_screenheight()
    root.geometry("%dx%d+%d+%d" % (L, H, (ec_w - L) // 2, ec_h - H - 90))
    cv = tk.Canvas(root, width=L, height=H, bg=TRANSPARENCE, highlightthickness=0)
    cv.pack()

    rayon = 30
    pts = [2 + rayon, 2, L - 2 - rayon, 2, L - 2, 2, L - 2, 2 + rayon,
           L - 2, H - 2 - rayon, L - 2, H - 2, L - 2 - rayon, H - 2,
           2 + rayon, H - 2, 2, H - 2, 2, H - 2 - rayon, 2, 2 + rayon]
    cv.create_polygon(pts, smooth=True, fill=FOND, outline=CONTOUR, width=2)

    cv.create_text(36, H // 2, text="", font=("Segoe UI Emoji", 32),
                   fill=BLANC, anchor="w")
    cv.create_text(112, H // 2, text="", font=("Segoe UI", 18),
                   fill=BLANC, anchor="w", width=160)
    anneau_fond = cv.create_arc(L - 118, H // 2 - 40, L - 30, H // 2 + 40,
                                style="arc", start=90, extent=-360,
                                outline=CONTOUR, width=7)
    anneau = cv.create_arc(L - 118, H // 2 - 40, L - 30, H // 2 + 40,
                           style="arc", start=90, extent=0,
                           outline=ACCENT, width=7)
    texte_pct = cv.create_text(L - 74, H // 2, text="", font=("Segoe UI", 17, "bold"),
                               fill=BLANC)
    picto_id, titre_id = 2, 3  # 2e et 3e éléments créés (après la pilule)

    etat = {"picto": "", "titre": "", "cible": None, "courant": None,
            "visible": False, "deadline": 0.0}

    def dessine():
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
        import time as _time
        maintenant = _time.time()
        # Vide la file : le dernier evenement gagne.
        dernier = None
        try:
            while True:
                dernier = file.get_nowait()
        except queue.Empty:
            pass
        if dernier is not None:
            picto, pourcent, titre = dernier
            if picto != etat["picto"]:
                etat["picto"] = picto
                cv.itemconfig(picto_id, text=picto)
            if titre != etat["titre"]:
                etat["titre"] = titre
                cv.itemconfig(titre_id, text=titre)
            etat["cible"] = None if pourcent is None else max(0.0, min(100.0, float(pourcent)))
            if etat["cible"] is not None and etat["courant"] is None:
                etat["courant"] = etat["cible"]  # premier affichage : pas de rattrapage
            elif etat["cible"] is None:
                etat["courant"] = None
            etat["deadline"] = maintenant + DUREE
            if not etat["visible"]:
                etat["visible"] = True
                root.deiconify()
                root.lift()
            dessine()
        elif etat["visible"] and maintenant >= etat["deadline"]:
            etat["visible"] = False
            etat["courant"] = None
            root.withdraw()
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
