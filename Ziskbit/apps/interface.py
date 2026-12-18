# -*- coding: utf-8 -*-
"""Interface commune aux volets Ziskbit.

`volet_defilant` transforme la fenêtre d'un panneau en zone défilante :
les sections s'empilent dans le frame renvoyé, la largeur du contenu suit
la fenêtre quand on la redimensionne, et une barre de défilement (avec la
molette) apparaît dès que le contenu est plus haut que la fenêtre. Plus
rien n'est rogné, quelle que soit la forme de la fenêtre.
"""

import tkinter as tk

FOND = "#eff1f7"


def volet_defilant(root: tk.Misc, fond: str = FOND) -> tk.Frame:
    """Prépare `root` et renvoie le frame de contenu à remplir.

    Usage dans un panneau :
        parent = interface.volet_defilant(self.root)
        entete = RoundedPanel(parent)
        entete.pack(fill="x", padx=18, pady=(18, 8))
    """
    canvas = tk.Canvas(root, bg=fond, highlightthickness=0, bd=0)
    barre = tk.Scrollbar(root, orient="vertical", command=canvas.yview)
    canvas.configure(yscrollcommand=barre.set)
    barre.pack(side="right", fill="y")
    canvas.pack(side="left", fill="both", expand=True)

    corps = tk.Frame(canvas, bg=fond)
    fenetre = canvas.create_window((0, 0), window=corps, anchor="nw")

    def hauteur_contenu(_event=None):
        canvas.configure(scrollregion=canvas.bbox("all"))

    def largeur_fenetre(event):
        canvas.itemconfigure(fenetre, width=event.width)
        hauteur_contenu()

    corps.bind("<Configure>", hauteur_contenu)
    canvas.bind("<Configure>", largeur_fenetre)

    def molette(event):
        canvas.yview_scroll(-1 * (event.delta // 120), "units")

    canvas.bind("<Enter>", lambda _e: canvas.bind_all("<MouseWheel>", molette))
    canvas.bind("<Leave>", lambda _e: canvas.unbind_all("<MouseWheel>"))
    return corps


def texte_fluide(label, marge=36):
    """Le wraplength du label suit la largeur de son conteneur (responsive).

    Sans ça, un texte long à wraplength figé est rogné quand on réduit la
    fenêtre. À appeler après la création du label (master doit être posé).
    """
    def adapte(_event=None):
        try:
            label.configure(wraplength=max(120, label.master.winfo_width() - marge))
        except Exception:
            pass
    try:
        # add="+" : plusieurs labels partagent le même conteneur — sans ça,
        # chaque bind remplace le précédent et une seule note s'adapte.
        label.master.bind("<Configure>", adapte, add="+")
        label.after_idle(adapte)
    except Exception:
        pass


def rangee_fluide(frame, espace=8, dessous=4):
    """Transforme `frame` en rangée « fluide » : renvoie une fonction ajouter().

    Les widgets s'alignent de gauche à droite ; quand la largeur du frame ne
    suffit plus, la rangée se replie sur une nouvelle ligne — plus jamais de
    boutons rognés en fenêtre étroite.
    """
    widgets = []

    def _relayout(_event=None):
        largeur = frame.winfo_width()
        if largeur < 40:
            return
        colonne = ligne = 0
        curseur = 0
        for w in widgets:
            l = w.winfo_reqwidth() + espace
            if curseur > 0 and curseur + l - espace > largeur:
                ligne += 1
                colonne = 0
                curseur = 0
            w.grid(row=ligne, column=colonne, sticky="w",
                   padx=(0, espace), pady=(0, dessous))
            curseur += l
            colonne += 1

    frame.bind("<Configure>", _relayout)

    def ajouter(w):
        widgets.append(w)
        try:
            frame.after_idle(_relayout)
        except Exception:
            pass
    return ajouter
