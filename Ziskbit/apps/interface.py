# -*- coding: utf-8 -*-
"""Interface commune aux volets FloppyNexus.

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
