# -*- coding: utf-8 -*-
"""ui_commun.py — design system des volets Ziskbit.

Une seule source pour les couleurs, les polices et les composants
d'interface de tous les volets : plus besoin de copier-coller la
palette d'un volet à l'autre, et le look suit celui du panneau
Rainmeter (mêmes teintes, même typographie).

Palette alignée sur ZiskbitPanel.ini :
    fond de fenêtre  #f8faff   (Paper)
    carte            #ffffff   (Card)
    texte            #182742   (Ink)
    texte atténué    #697791   (Muted)
    accent           #4960ee   (Blue)
    accent vert      #219991   (Teal)
    danger           #eb5757   (Rouge)
    filet            #dde4f0   (Line)

Usage type :

    import ui_commun as ui

    root = tk.Tk()
    ui.preparer_fenetre(root, "Ziskbit · Mon volet", "ziskbit-ecran.ico", "Ziskbit.MonVolet",
                        taille="560x520", minsize=(520, 480))
    entete, zone_etat = ui.entete(root, "Mon volet", "Ce que fait le volet")
    panneau = ui.panneau(root)
    ui.titre_section(panneau, "MA SECTION")
    ui.bouton(panneau, "Action", self.action, genre="principal")
"""

import ctypes
import tkinter as tk
from pathlib import Path
from tkinter import ttk

# --- Palette (mêmes noms partout ; ne jamais redéfinir dans un volet) ------

FOND = "#f8faff"        # fond de la fenêtre (Paper du panneau)
CARTE = "#ffffff"       # fond des cartes (Card)
ENCRE = "#182742"       # texte principal (Ink)
ATTENUE = "#697791"     # texte secondaire (Muted)
ACCENT = "#4960ee"      # bleu d'action (Blue)
ACCENT_SURVOL = "#3a50d8"
VERT = "#219991"        # ok / actif (Teal)
VERT_SURVOL = "#1b7f78"
DANGER = "#eb5757"
FILET = "#dde4f0"       # bordures et séparateurs (Line)
CHAMP = "#f4f6fc"       # fond d'une rangée / d'un champ
SURVOL = "#eef1fa"      # survol d'un bouton secondaire

# --- Polices ---------------------------------------------------------------

POLICE = "Segoe UI"
POLICE_TITRE = "Segoe UI Semibold"

F_TITRE = (POLICE_TITRE, 15)
F_SOUS_TITRE = (POLICE, 9)
F_SECTION = (POLICE_TITRE, 9)
F_TEXTE = (POLICE, 10)
F_PETIT = (POLICE, 8)
F_MONO = ("Consolas", 10, "bold")


def preparer_fenetre(root: tk.Tk, titre: str, icone: str, identifiant: str,
                     taille: str = "", minsize: tuple | None = None) -> None:
    """Réglages communs de la fenêtre : fond, icône, identité de barre des tâches."""
    root.title(titre)
    root.configure(bg=FOND)
    if taille:
        root.geometry(taille)
    if minsize:
        root.minsize(*minsize)
    chemin = Path(__file__).with_name(icone)
    try:
        if chemin.exists():
            root.iconbitmap(str(chemin))
        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID(identifiant)
    except Exception:
        pass
    _styler_ttk()


def _styler_ttk() -> None:
    """ttk (Combobox, Checkbutton…) habillé aux couleurs Ziskbit."""
    style = ttk.Style()
    try:
        style.theme_use("clam")
    except tk.TclError:
        return
    style.configure("TCombobox", fieldbackground=CARTE, background=CHAMP,
                    foreground=ENCRE, arrowcolor=ATTENUE, bordercolor=FILET,
                    lightcolor=FILET, darkcolor=FILET, borderwidth=1,
                    arrowsize=12, padding=(8, 4))
    style.map("TCombobox",
              fieldbackground=[("readonly", CARTE)],
              foreground=[("readonly", ENCRE)],
              bordercolor=[("focus", ACCENT)])
    style.configure("TCheckbutton", background=CARTE, foreground=ENCRE,
                    font=F_TEXTE, focuscolor=CARTE, padding=(0, 2))
    style.map("TCheckbutton",
              background=[("active", CARTE)],
              indicatorcolor=[("selected", ACCENT), ("!selected", CARTE)])
    style.configure("TScale", background=CARTE, troughcolor=CHAMP,
                    bordercolor=FILET, lightcolor=ACCENT, darkcolor=ACCENT)
    style.configure("TProgressbar", background=ACCENT, troughcolor=CHAMP,
                    bordercolor=FILET)


# --- Composants -------------------------------------------------------------

def entete(root: tk.Tk, titre: str, sous_titre: str = "") -> tk.Frame:
    """En-tête standard : titre + sous-titre. Renvoie le cadre (pour ajouter
    un état à droite avec .pack(side='right'))."""
    bandeau = tk.Frame(root, bg=FOND)
    bandeau.pack(fill="x", padx=18, pady=(14, 4))
    colonne = tk.Frame(bandeau, bg=FOND)
    colonne.pack(side="left", fill="x", expand=True)
    tk.Label(colonne, text=titre, bg=FOND, fg=ENCRE,
             font=F_TITRE).pack(anchor="w")
    if sous_titre:
        tk.Label(colonne, text=sous_titre, bg=FOND, fg=ATTENUE,
                 font=F_SOUS_TITRE).pack(anchor="w")
    return bandeau


def puce(parent: tk.Widget, bg: str) -> tk.Canvas:
    """Petit rond d'état (vert/rouge…) — dessiner avec changer_puce()."""
    point = tk.Canvas(parent, width=14, height=14, bg=bg, bd=0, highlightthickness=0)
    return point


def changer_puce(point: tk.Canvas, couleur: str) -> None:
    point.delete("all")
    point.create_oval(2, 2, 12, 12, fill=couleur, outline="")


def panneau(root: tk.Tk, remplir: bool = True) -> tk.Frame:
    """Carte blanche principale, bordée d'un filet."""
    cadre = tk.Frame(root, bg=CARTE, highlightbackground=FILET,
                     highlightthickness=1)
    cadre.pack(fill="both" if remplir else "x", expand=remplir,
               padx=18, pady=(8, 0))
    return cadre


def titre_section(parent: tk.Widget, texte: str) -> None:
    tk.Label(parent, text=texte, bg=parent["bg"], fg=ATTENUE,
             font=F_SECTION).pack(anchor="w", padx=14, pady=(12, 2))


def rangee(parent: tk.Widget) -> tk.Frame:
    """Rangée zébrée à l'intérieur d'un panneau (fond légèrement teinté)."""
    ligne = tk.Frame(parent, bg=CHAMP, highlightbackground=FILET,
                     highlightthickness=1)
    ligne.pack(fill="x", padx=14, pady=4)
    return ligne


def etiquette(parent: tk.Widget, texte: str, principale: bool = False,
              mono: bool = False) -> tk.Label:
    return tk.Label(parent, text=texte, bg=parent["bg"],
                    fg=ENCRE if principale else ATTENUE,
                    font=F_MONO if mono else F_TEXTE)


def bouton(parent: tk.Widget, texte: str, commande, genre: str = "secondaire",
           gauche: bool = True, padding: tuple = (12, 6)) -> tk.Button:
    """Bouton plat unifié.

    genre : 'principal' (bleu plein), 'vert' (teal plein, actions positives),
            'danger' (rouge), 'secondaire' (blanc bordé, défaut).
    """
    styles = {
        "principal": (ACCENT, "white", ACCENT_SURVOL),
        "vert": (VERT, "white", VERT_SURVOL),
        "danger": (DANGER, "white", "#d24444"),
        "secondaire": (CARTE, ENCRE, SURVOL),
    }
    fond, devant, survol = styles[genre]
    bouton = tk.Button(parent, text=texte, font=(POLICE, 9),
                       bg=fond, fg=devant, relief="flat", bd=0,
                       activebackground=survol, activeforeground=devant,
                       padx=padding[0], pady=padding[1], cursor="hand2",
                       command=commande)
    if genre == "secondaire":
        bouton.configure(highlightbackground=FILET, highlightthickness=1)
        bouton.bind("<Enter>", lambda _e: bouton.configure(bg=SURVOL))
        bouton.bind("<Leave>", lambda _e: bouton.configure(bg=CARTE))
    else:
        bouton.bind("<Enter>", lambda _e: bouton.configure(bg=survol))
        bouton.bind("<Leave>", lambda _e: bouton.configure(bg=fond))
    if gauche:
        bouton.pack(side="left")
    return bouton


def note(parent: tk.Widget, texte: str) -> None:
    """Petite ligne d'aide en bas de fenêtre."""
    tk.Label(parent, text=texte, bg=parent["bg"], fg=ATTENUE,
             font=F_PETIT).pack(anchor="w", padx=18, pady=(8, 12))


def pied_de_page(root: tk.Tk, texte: str) -> None:
    note(root, texte)
