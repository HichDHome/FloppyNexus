# -*- coding: utf-8 -*-
"""Interface « Écran du boîtier » de Ziskbit.

Petit outil de contrôle de l'écran segmenté du boîtier (piloté par le service
Gestion réseau via lcd-soeyi.py) : choix de ce qu'affiche chaque zone
(températures, fréquence, puissances, utilisation…), écran activé ou non,
test « 88 » de toutes les zones, état en direct et accès au journal.

Les réglages sont écrits dans %LOCALAPPDATA%\\Ziskbit\\lcd-soeyi.json et le
service les applique tout seul en une seconde (aucun redémarrage nécessaire).
"""

import ctypes
import importlib.util
import json
import os
import subprocess
import threading
import time
import tkinter as tk
import urllib.request
from pathlib import Path
from tkinter import ttk, messagebox

import erreurs

BG = "#eff1f7"
PANEL = "#ffffff"
TEXT = "#202943"
MUTED = "#78829a"
ACCENT = "#5868f5"
DANGER = "#d65e7c"
OK = "#2fa38a"
LINE = "#e1e5ef"

PORT_STOCKAGE = 8415
FICHIER_CONFIG = Path(os.environ.get("LOCALAPPDATA", str(Path.home()))) / "Ziskbit" / "lcd-soeyi.json"
FICHIER_LOG = Path(os.environ.get("TEMP", str(Path.home()))) / "ziskbit-lcd-soeyi.log"

_chargeur = importlib.util.spec_from_file_location(
    "ziskbit_lcd_soeyi_gui", Path(__file__).with_name("lcd-soeyi.py")
)
LCD = importlib.util.module_from_spec(_chargeur)
_chargeur.loader.exec_module(LCD)


def charger_config() -> dict:
    config = dict(LCD.CONFIG_DEFAUT)
    try:
        config.update(json.loads(FICHIER_CONFIG.read_text(encoding="utf-8")))
    except (OSError, ValueError):
        pass
    return config


def enregistrer_config(config: dict) -> None:
    FICHIER_CONFIG.parent.mkdir(parents=True, exist_ok=True)
    FICHIER_CONFIG.write_text(
        json.dumps(config, ensure_ascii=False, indent=2), encoding="utf-8"
    )


class OutilEcran:
    def __init__(self, root: tk.Tk):
        self.root = root
        root.title("Ziskbit · Écran du boîtier")
        root.configure(bg=BG)
        root.geometry("560x520")
        root.minsize(520, 480)
        _iconer(root, "ziskbit-ecran.ico", "Ziskbit.EcranBoitier")

        entete = tk.Frame(root, bg=BG)
        entete.pack(fill="x", padx=18, pady=(14, 4))
        tk.Label(entete, text="Écran du boîtier", bg=BG, fg=TEXT,
                 font=("Segoe UI Semibold", 15)).pack(side="left")
        self.point = tk.Canvas(entete, width=14, height=14, bg=BG, bd=0, highlightthickness=0)
        self.point.pack(side="right", padx=(0, 6))
        self.etat_label = tk.Label(entete, text="…", bg=BG, fg=MUTED, font=("Segoe UI", 9))
        self.etat_label.pack(side="right")

        panneau = tk.Frame(root, bg=PANEL)
        panneau.pack(fill="both", expand=True, padx=18, pady=(8, 0))
        tk.Label(panneau, text="CE QUE CHAQUE ZONE AFFICHE", bg=PANEL, fg=MUTED,
                 font=("Segoe UI Semibold", 9)).pack(anchor="w", padx=14, pady=(12, 2))

        self.config = charger_config()
        self.zones = []
        for cle, libelle, sources in [
            ("haut", "2 chiffres du haut", LCD.SOURCES_2_CHIFFRES),
            ("quatre", "4 chiffres (bas gauche)", LCD.SOURCES_4_CHIFFRES),
            ("bas", "2 chiffres bas droite", LCD.SOURCES_2_CHIFFRES),
        ]:
            ligne = tk.Frame(panneau, bg=PANEL)
            ligne.pack(fill="x", padx=14, pady=6)
            tk.Label(ligne, text=libelle, bg=PANEL, fg=TEXT,
                     font=("Segoe UI", 10), width=22, anchor="w").pack(side="left")
            boite = ttk.Combobox(ligne, state="readonly", width=26,
                                 values=[sources[s] for s in sources])
            inverse = {v: k for k, v in sources.items()}
            boite.set(sources.get(self.config.get(cle), list(sources.values())[0]))
            boite.pack(side="left", padx=(8, 10))
            valeur = tk.Label(ligne, text="—", bg=PANEL, fg=MUTED,
                              font=("Consolas", 10, "bold"), width=7, anchor="e")
            valeur.pack(side="right")
            boite.bind("<<ComboboxSelected>>",
                       lambda _e, b=boite, inv=inverse, c=cle: self._change_zone(c, inv, b))
            self.zones.append((cle, sources, valeur))

        self.actif = tk.BooleanVar(value=bool(self.config.get("actif", True)))
        ttk.Checkbutton(panneau, text="Écran activé (sinon toutes les zones affichent 0)",
                        variable=self.actif, command=self.enregistrer).pack(anchor="w", padx=14, pady=(6, 2))

        boutons = tk.Frame(panneau, bg=PANEL)
        boutons.pack(fill="x", padx=14, pady=(10, 6))
        self.bouton_test = tk.Button(boutons, text="Test (tous les 8)", font=("Segoe UI", 9),
                                     bg=PANEL, fg=TEXT, relief="flat", bd=0,
                                     activebackground=LINE, padx=12, pady=6, cursor="hand2",
                                     command=self.tester)
        self.bouton_test.pack(side="left")
        self.bouton_journal = tk.Button(boutons, text="Ouvrir le journal", font=("Segoe UI", 9),
                                        bg=PANEL, fg=TEXT, relief="flat", bd=0,
                                        activebackground=LINE, padx=12, pady=6, cursor="hand2",
                                        command=self.ouvrir_journal)
        self.bouton_journal.pack(side="left", padx=(8, 0))

        aide = tk.Frame(root, bg=BG)
        aide.pack(fill="x", padx=18, pady=(8, 12))
        tk.Label(aide, text="Les changements s'appliquent tout seuls en une seconde — "
                            "aucun redémarrage du service nécessaire.",
                 bg=BG, fg=MUTED, font=("Segoe UI", 8)).pack(anchor="w")

        self._rafraichir()

    # --- actions -----------------------------------------------------------

    def _change_zone(self, cle: str, inverse: dict, boite: ttk.Combobox) -> None:
        self.config[cle] = inverse[boite.get()]
        self.enregistrer()

    def enregistrer(self) -> None:
        self.config["actif"] = bool(self.actif.get())
        try:
            enregistrer_config(self.config)
        except OSError as exc:
            messagebox.showerror("Ziskbit · Écran du boîtier", erreurs.court(exc))

    def tester(self) -> None:
        self.config["test_jusqua"] = time.time() + 5
        self.enregistrer()

    def ouvrir_journal(self) -> None:
        if FICHIER_LOG.exists():
            subprocess.Popen(["notepad.exe", str(FICHIER_LOG)])
        else:
            messagebox.showinfo("Ziskbit · Écran du boîtier",
                                "Le journal n'existe pas encore : l'écran n'a jamais tourné.")

    # --- état en direct ----------------------------------------------------

    def _etat_api(self) -> dict | None:
        try:
            with urllib.request.urlopen(
                f"http://127.0.0.1:{PORT_STOCKAGE}/lcd", timeout=1.5
            ) as reponse:
                return json.loads(reponse.read().decode("utf-8"))
        except Exception:
            return None

    def _rafraichir(self) -> None:
        etat = self._etat_api()
        if etat is None:
            self.etat_label.config(text="Service Gestion réseau arrêté", fg=MUTED)
            self._point(DANGER)
        elif etat.get("absent"):
            self.etat_label.config(text="Écran non détecté sur ce PC", fg=MUTED)
            self._point(DANGER)
        elif etat.get("connecte") and etat.get("ecriture_ok", False):
            self.etat_label.config(
                text=f"Connecté — dernière trame {etat.get('derniere', '')}", fg=OK
            )
            self._point(OK)
        else:
            self.etat_label.config(text="Écran présent mais écriture en échec", fg=MUTED)
            self._point(DANGER)
        mesures = (etat or {}).get("mesures", {})
        for cle, sources, etiquette in self.zones:
            valeur = mesures.get(self.config.get(cle))
            if isinstance(valeur, (int, float)):
                etiquette.config(text=f"{valeur:g}", fg=TEXT)
            else:
                etiquette.config(text="—", fg=MUTED)
        self.root.after(2000, self._rafraichir)

    def _point(self, couleur: str) -> None:
        self.point.delete("all")
        self.point.create_oval(2, 2, 12, 12, fill=couleur, outline="")


def _iconer(fenetre, fichier: str, identifiant: str) -> None:
    try:
        chemin = Path(__file__).with_name(fichier)
        if chemin.exists():
            fenetre.iconbitmap(str(chemin))
        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID(identifiant)
    except Exception:
        pass


def main() -> None:
    root = tk.Tk()
    OutilEcran(root)
    root.mainloop()


if __name__ == "__main__":
    main()
