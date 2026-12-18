# -*- coding: utf-8 -*-
"""Interface locale « Configuration » de Ziskbit : réglages transverses.

Regroupe les préférences qui ne dépendent d'aucun module unique :
la météo affichée sur le skin (code postal -> commune, Open-Meteo) et
l'adresse MAC du serveur pour le réveil réseau (Wake-on-LAN). Chaque
section lit et écrit directement les fichiers de configuration dans
%LOCALAPPDATA%\\Ziskbit, partagés avec les services et le skin.
"""

import json

import erreurs
import interface
import migration_appdata
import os
import re
import socket
import subprocess
import sys
import threading
import time
import tkinter as tk
import urllib.request
from pathlib import Path
from tkinter import ttk

DOSSIER_CONFIG = Path(os.environ.get("LOCALAPPDATA", str(Path.home()))) / "Ziskbit"
FICHIER_METEO = DOSSIER_CONFIG / "meteo.json"
FICHIER_STOCKAGE = DOSSIER_CONFIG / "stockage.json"
FICHIER_NOTIFS = DOSSIER_CONFIG / "notifications.json"
FICHIER_CAMERA = DOSSIER_CONFIG / "camera-surveillance.json"

try:
    import notifications as _module_notifs
    services_notifs = _module_notifs.services_disponibles
except Exception:
    def services_notifs():
        return {
            "lanceur": "Lanceur — disquette insérée ou enregistrée",
            "stockage": "Gestion réseau — disque presque plein",
            "telephone": "Téléphone — reconnexion du disque T:",
            "photos": "Import des photos",
            "videosdiscord": "Vidéos Discord — compression terminée",
            "midi": "Contrôleurs MIDI — action lancée",
            "c411": "Surveillance C411",
            "nfc": "Serveur NFC",
        }

BG = "#eff1f7"
PANEL = "#ffffff"
TEXT = "#202943"
MUTED = "#78829a"
ACCENT = "#5868f5"
DANGER = "#d65e7c"
LINE = "#e1e5ef"


def _round_points(x1, y1, x2, y2, radius):
    r = min(radius, (x2 - x1) / 2, (y2 - y1) / 2)
    return [x1+r,y1, x2-r,y1, x2-r/2,y1, x2,y1+r/2,
            x2,y1+r, x2,y2-r, x2,y2-r/2, x2-r/2,y2,
            x2-r,y2, x1+r,y2, x1+r/2,y2, x1,y2-r/2,
            x1,y2-r, x1,y1+r, x1,y1+r/2, x1+r/2,y1]


def _iconer(fenetre, fichier, identifiant):
    try:
        import ctypes
        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID(identifiant)
    except Exception:
        pass
    # Exe compilé (Ziskbit.exe) : l'icône est embarquée à la racine du
    # dossier d'extraction (_MEIPASS) ; sinon elle reste à côté du script.
    if getattr(sys, "frozen", False):
        ico = Path(getattr(sys, "_MEIPASS", "")) / fichier
    else:
        ico = Path(__file__).with_name(fichier)
    if ico.is_file():
        try:
            fenetre.iconbitmap(default=str(ico))
        except tk.TclError:
            pass


class RoundedPanel(tk.Frame):
    def __init__(self, parent, fill=PANEL, pad=18, radius=22, shadow=True):
        parent_bg = parent.cget("background") if "background" in parent.keys() else BG
        super().__init__(parent, bg=parent_bg, bd=0, highlightthickness=0)
        self.fill, self.pad, self.radius, self.shadow = fill, pad, radius, shadow
        self.canvas = tk.Canvas(self, bg=parent_bg, bd=0, highlightthickness=0, height=40)
        self.canvas.pack(fill="both", expand=True)
        self.content = tk.Frame(self.canvas, bg=fill, bd=0, highlightthickness=0)
        self.window = self.canvas.create_window((pad, pad), anchor="nw", window=self.content)
        self.canvas.bind("<Configure>", self._resize)
        self.content.bind("<Configure>", self._content_resize)
        self._background = []

    def _content_resize(self, event=None):
        height = self.content.winfo_reqheight() + self.pad * 2 + 5
        if abs(self.canvas.winfo_height() - height) > 2:
            self.canvas.configure(height=height)
        self._draw()

    def _resize(self, event):
        self.canvas.coords(self.window, self.pad, self.pad)
        self.canvas.itemconfigure(self.window, width=max(1, event.width - self.pad * 2))
        self._draw(event.width, event.height)

    def _draw(self, width=None, height=None):
        width = width or self.canvas.winfo_width()
        height = height or self.canvas.winfo_height()
        if width < 3 or height < 3:
            return
        for item in self._background:
            self.canvas.delete(item)
        self._background.clear()
        if self.shadow:
            shadow_id = self.canvas.create_polygon(
                *_round_points(3, 5, width-3, height-2, self.radius),
                smooth=True, splinesteps=20, fill="#dfe6f0", outline="")
            self._background.append(shadow_id)
        panel_id = self.canvas.create_polygon(
            *_round_points(2, 1, width-4, height-6, self.radius),
            smooth=True, splinesteps=20, fill=self.fill, outline=LINE, width=1)
        self._background.append(panel_id)
        if self.shadow:
            self.canvas.tag_lower(shadow_id)
            self.canvas.tag_raise(panel_id, shadow_id)
        self.canvas.tag_raise(self.window, panel_id)


class PillButton(tk.Canvas):
    PALETTES = {
        "accent": ("#5868f5", "#ffffff"),
        "primary": ("#202943", "#ffffff"),
        "quiet": ("#eff1f7", "#303b58"),
        "retro": ("#edf4d8", "#52652a"),
    }

    def __init__(self, parent, text, command, variant="quiet", width=None, height=36):
        self.label, self.command, self.variant = text, command, variant
        self.button_width = width or max(72, len(text) * 7 + 28)
        self.button_height = height
        parent_bg = parent.cget("background") if "background" in parent.keys() else BG
        super().__init__(parent, width=self.button_width, height=height, bg=parent_bg,
                         highlightthickness=0, bd=0, cursor="hand2")
        self._paint(False)
        self.bind("<Enter>", lambda _e: self._paint(True))
        self.bind("<Leave>", lambda _e: self._paint(False))
        self.bind("<ButtonRelease-1>", self._click)

    def _paint(self, hover):
        bg, fg = self.PALETTES[self.variant]
        if hover:
            bg = {"accent": "#6e7cff", "primary": "#334263", "quiet": "#e3e6f0", "retro": "#e3edc5"}[self.variant]
        self.delete("all")
        self.create_polygon(*_round_points(1, 1, self.button_width-1, self.button_height-1, self.button_height/2),
                            smooth=True, splinesteps=16, fill=bg, outline="")
        self.create_text(self.button_width/2, self.button_height/2, text=self.label,
                         fill=fg, font=("Segoe UI Semibold", 9))

    def _click(self, _event):
        if self.command:
            self.command()

    def set_text(self, texte):
        self.label = texte
        self.button_width = max(72, len(texte) * 7 + 28)
        self.configure(width=self.button_width)
        self._paint(False)


def lire_json(chemin: Path) -> dict:
    try:
        return json.loads(chemin.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def ecrire_json(chemin: Path, data: dict) -> bool:
    try:
        chemin.parent.mkdir(parents=True, exist_ok=True)
        chemin.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
        return True
    except OSError:
        return False


class Configuration:
    def __init__(self, root: tk.Tk):
        self.root = root
        root.title("Ziskbit · Configuration")
        _iconer(root, "ziskbit-config.ico", "Ziskbit.Configuration")
        root.configure(bg=BG)
        root.geometry("720x820")
        root.minsize(440, 360)

        self._style()
        self._construire()
        self._afficher_meteo_actuelle()

    def _style(self):
        style = ttk.Style(self.root)
        try:
            style.theme_use("clam")
        except tk.TclError:
            pass
        style.configure("Champ.TEntry", fieldbackground="#ffffff", background="#ffffff",
                        foreground=TEXT, bordercolor=LINE, lightcolor=LINE, darkcolor=LINE,
                        padding=6)

    def _construire(self):
        parent = interface.volet_defilant(self.root)
        entete = RoundedPanel(parent, pad=16)
        entete.pack(fill="x", padx=18, pady=(18, 8))
        tk.Label(entete.content, text="Configuration", bg=PANEL, fg=TEXT,
                 font=("Segoe UI Semibold", 17)).pack(anchor="w")
        tk.Label(entete.content, text="Réglages transverses de Ziskbit : la météo affichée à côté de la date "
                                      "sur le skin, le réveil réseau du PC serveur, les bulles de notification "
                                      "et la surveillance de la caméra IP.",
                 bg=PANEL, fg=MUTED, font=("Segoe UI", 9), wraplength=620, justify="left").pack(anchor="w", pady=(2, 0))

        meteo = RoundedPanel(parent, pad=16)
        meteo.pack(fill="x", padx=18, pady=8)
        tk.Label(meteo.content, text="MÉTÉO DU SKIN", bg=PANEL, fg=MUTED,
                 font=("Segoe UI Semibold", 9)).pack(anchor="w")
        self.meteo_actuelle = tk.Label(meteo.content, text=" ", bg=PANEL, fg="#4a5578",
                                       font=("Segoe UI", 9))
        self.meteo_actuelle.pack(anchor="w", pady=(4, 0))
        tk.Label(meteo.content, text="Température et picto (soleil, pluie, neige…) mis à jour toutes les 10 minutes.\n"
                                     "Entrez votre code postal, puis choisissez votre commune dans la liste.",
                 bg=PANEL, fg=MUTED, font=("Segoe UI", 9), justify="left").pack(anchor="w", pady=(2, 8))
        ligne = tk.Frame(meteo.content, bg=PANEL)
        ligne.pack(fill="x", pady=(0, 8))
        tk.Label(ligne, text="Code postal", bg=PANEL, fg=MUTED, font=("Segoe UI", 9)).pack(side="left")
        self.champ_cp = ttk.Entry(ligne, style="Champ.TEntry", width=12)
        self.champ_cp.pack(side="left", padx=(10, 0))
        self.champ_cp.bind("<Return>", lambda _e: self.rechercher_communes())
        PillButton(ligne, "Rechercher", self.rechercher_communes, variant="accent").pack(side="left", padx=(8, 0))
        self.liste_communes = tk.Listbox(meteo.content, width=44, height=5, font=("Segoe UI", 10),
                                         bg="#ffffff", fg=TEXT, bd=0, highlightthickness=1,
                                         highlightbackground=LINE, highlightcolor=ACCENT)
        self.liste_communes.pack(anchor="w", pady=(0, 8))
        self.liste_communes.bind("<Double-Button-1>", lambda _e: self.enregistrer_meteo())
        actions = tk.Frame(meteo.content, bg=PANEL)
        actions.pack(anchor="w")
        PillButton(actions, "Enregistrer cette commune", self.enregistrer_meteo, variant="primary").pack(side="left")
        self.statut_meteo = tk.Label(meteo.content, text=" ", bg=PANEL, fg=MUTED,
                                     font=("Segoe UI", 9), wraplength=600, justify="left")
        self.statut_meteo.pack(anchor="w", pady=(8, 0))
        self.communes_trouvees = []

        reveil = RoundedPanel(parent, pad=16)
        reveil.pack(fill="x", padx=18, pady=8)
        tk.Label(reveil.content, text="RÉVEIL SERVEUR (WAKE-ON-LAN)", bg=PANEL, fg=MUTED,
                 font=("Segoe UI Semibold", 9)).pack(anchor="w")
        tk.Label(reveil.content, text="Adresse MAC de la carte réseau du PC serveur (voir ipconfig /all sur le serveur). "
                                      "Mémorisée une fois, le bouton « ⚡ Réveil serveur » du volet réseau n'en demandera plus.",
                 bg=PANEL, fg=MUTED, font=("Segoe UI", 9), wraplength=620, justify="left").pack(anchor="w", pady=(4, 8))
        ligne_mac = tk.Frame(reveil.content, bg=PANEL)
        ligne_mac.pack(fill="x", pady=(0, 6))
        tk.Label(ligne_mac, text="Adresse MAC", bg=PANEL, fg=MUTED, font=("Segoe UI", 9)).pack(side="left")
        self.champ_mac = ttk.Entry(ligne_mac, style="Champ.TEntry")
        self.champ_mac.pack(side="left", fill="x", expand=True, padx=(10, 0))
        config = lire_json(FICHIER_STOCKAGE)
        if config.get("wol_mac"):
            self.champ_mac.insert(0, config["wol_mac"])
        ligne_diff = tk.Frame(reveil.content, bg=PANEL)
        ligne_diff.pack(fill="x", pady=(0, 8))
        tk.Label(ligne_diff, text="Diffusion", bg=PANEL, fg=MUTED, font=("Segoe UI", 9)).pack(side="left")
        self.champ_diffusion = ttk.Entry(ligne_diff, style="Champ.TEntry", width=18)
        self.champ_diffusion.pack(side="left", padx=(10, 0))
        self.champ_diffusion.insert(0, str(config.get("wol_broadcast", "255.255.255.255")))
        actions_reveil = tk.Frame(reveil.content, bg=PANEL)
        actions_reveil.pack(anchor="w")
        PillButton(actions_reveil, "Enregistrer", self.enregistrer_reveil, variant="primary").pack(side="left")
        PillButton(actions_reveil, "⚡ Tester le réveil", self.tester_reveil, variant="retro").pack(side="left", padx=(8, 0))
        self.statut_reveil = tk.Label(reveil.content, text=" ", bg=PANEL, fg=MUTED,
                                      font=("Segoe UI", 9), wraplength=600, justify="left")
        self.statut_reveil.pack(anchor="w", pady=(8, 0))

        notifs = RoundedPanel(parent, pad=16)
        notifs.pack(fill="x", padx=18, pady=8)
        tk.Label(notifs.content, text="BULLES DE NOTIFICATION WINDOWS", bg=PANEL, fg=MUTED,
                 font=("Segoe UI Semibold", 9)).pack(anchor="w")
        tk.Label(notifs.content, text="Choisis quels services ont le droit d'afficher un ballon en bas à droite. "
                                      "Décoché = service silencieux (le service continue de fonctionner).",
                 bg=PANEL, fg=MUTED, font=("Segoe UI", 9), wraplength=620, justify="left").pack(anchor="w", pady=(4, 8))
        self.coches_notifs = {}
        config_notifs = lire_json(FICHIER_NOTIFS)
        for cle, libelle in services_notifs().items():
            var = tk.BooleanVar(value=bool(config_notifs.get(cle, True)))
            case = ttk.Checkbutton(notifs.content, text=libelle, variable=var)
            case.pack(anchor="w", pady=1)
            self.coches_notifs[cle] = var
        actions_notifs = tk.Frame(notifs.content, bg=PANEL)
        actions_notifs.pack(anchor="w", pady=(8, 0))
        PillButton(actions_notifs, "Enregistrer", self.enregistrer_notifs, variant="primary").pack(side="left")
        PillButton(actions_notifs, "Tester une bulle", self.tester_notifs, variant="retro").pack(side="left", padx=(8, 0))
        self.statut_notifs = tk.Label(notifs.content, text=" ", bg=PANEL, fg=MUTED,
                                      font=("Segoe UI", 9), wraplength=600, justify="left")
        self.statut_notifs.pack(anchor="w", pady=(8, 0))

        camera = RoundedPanel(parent, pad=16)
        camera.pack(fill="x", padx=18, pady=8)
        tk.Label(camera.content, text="SURVEILLANCE CAMÉRA IP", bg=PANEL, fg=MUTED,
                 font=("Segoe UI Semibold", 9)).pack(anchor="w")
        tk.Label(camera.content, text="Enregistre des clips vidéo quand la caméra du portail voit une personne, "
                                      "un animal, ou un véhicule arrêté. Une voiture qui passe ne déclenche rien. "
                                      "Les clips d'animaux vont dans un sous-dossier « animaux ». "
                                      "Les clips plus vieux que la durée de conservation sont supprimés automatiquement.",
                 bg=PANEL, fg=MUTED, font=("Segoe UI", 9), wraplength=620, justify="left").pack(anchor="w", pady=(4, 8))
        config_camera = lire_json(FICHIER_CAMERA)
        self.case_camera_active = tk.BooleanVar(value=bool(config_camera.get("actif", True)))
        ttk.Checkbutton(camera.content, text="Activer la surveillance (le service enregistre les clips)",
                        variable=self.case_camera_active).pack(anchor="w", pady=(0, 6))
        lignes_cam = tk.Frame(camera.content, bg=PANEL)
        lignes_cam.pack(fill="x")
        lignes_cam.columnconfigure(1, weight=1)
        tk.Label(lignes_cam, text="Flux caméra", bg=PANEL, fg=MUTED, font=("Segoe UI", 9)).grid(row=0, column=0, sticky="w")
        self.champ_flux = ttk.Entry(lignes_cam, style="Champ.TEntry")
        self.champ_flux.grid(row=0, column=1, sticky="we", padx=(10, 0), pady=2)
        self.champ_flux.insert(0, str(config_camera.get("stream_url", "rtsp://192.168.1.XXX:554/11")))
        tk.Label(lignes_cam, text="Dossier clips", bg=PANEL, fg=MUTED, font=("Segoe UI", 9)).grid(row=1, column=0, sticky="w")
        self.champ_dossier = ttk.Entry(lignes_cam, style="Champ.TEntry")
        self.champ_dossier.grid(row=1, column=1, sticky="we", padx=(10, 0), pady=2)
        self.champ_dossier.insert(0, str(config_camera.get("dossier", "")))
        tk.Label(lignes_cam, text="Vide = dossier par défaut (%LOCALAPPDATA%\\Ziskbit\\camera)",
                 bg=PANEL, fg=MUTED, font=("Segoe UI", 8)).grid(row=2, column=1, sticky="w", padx=(10, 0))
        tk.Label(lignes_cam, text="Sensibilité (1-20)", bg=PANEL, fg=MUTED, font=("Segoe UI", 9)).grid(row=3, column=0, sticky="w")
        self.champ_sensibilite = ttk.Entry(lignes_cam, style="Champ.TEntry", width=8)
        self.champ_sensibilite.grid(row=3, column=1, sticky="w", padx=(10, 0), pady=2)
        self.champ_sensibilite.insert(0, str(config_camera.get("sensibilite", 6)))
        tk.Label(lignes_cam, text="1 = détecte tout, 20 = ne détecte que les gros mouvements",
                 bg=PANEL, fg=MUTED, font=("Segoe UI", 8)).grid(row=4, column=1, sticky="w", padx=(10, 0))
        tk.Label(lignes_cam, text="Voiture arrêtée depuis (s)", bg=PANEL, fg=MUTED, font=("Segoe UI", 9)).grid(row=5, column=0, sticky="w")
        self.champ_seuil_vehicule = ttk.Entry(lignes_cam, style="Champ.TEntry", width=8)
        self.champ_seuil_vehicule.grid(row=5, column=1, sticky="w", padx=(10, 0), pady=2)
        self.champ_seuil_vehicule.insert(0, str(config_camera.get("seuil_arret_vehicule", 6)))
        tk.Label(lignes_cam, text="Durée d'un véhicule présent avant enregistrement (une qui passe ne compte pas)",
                 bg=PANEL, fg=MUTED, font=("Segoe UI", 8)).grid(row=6, column=1, sticky="w", padx=(10, 0))
        tk.Label(lignes_cam, text="Poursuite après (s)", bg=PANEL, fg=MUTED, font=("Segoe UI", 9)).grid(row=7, column=0, sticky="w")
        self.champ_apres = ttk.Entry(lignes_cam, style="Champ.TEntry", width=8)
        self.champ_apres.grid(row=7, column=1, sticky="w", padx=(10, 0), pady=2)
        self.champ_apres.insert(0, str(config_camera.get("apres_secondes", 6)))
        tk.Label(lignes_cam, text="Le clip continue encore ce temps après la dernière détection",
                 bg=PANEL, fg=MUTED, font=("Segoe UI", 8)).grid(row=8, column=1, sticky="w", padx=(10, 0))
        tk.Label(lignes_cam, text="Conservation (jours)", bg=PANEL, fg=MUTED, font=("Segoe UI", 9)).grid(row=9, column=0, sticky="w")
        self.champ_conservation = ttk.Entry(lignes_cam, style="Champ.TEntry", width=8)
        self.champ_conservation.grid(row=9, column=1, sticky="w", padx=(10, 0), pady=2)
        self.champ_conservation.insert(0, str(config_camera.get("jours_conservation", 7)))
        tk.Label(lignes_cam, text="Taille max (Mo)", bg=PANEL, fg=MUTED, font=("Segoe UI", 9)).grid(row=10, column=0, sticky="w")
        self.champ_taille = ttk.Entry(lignes_cam, style="Champ.TEntry", width=8)
        self.champ_taille.grid(row=10, column=1, sticky="w", padx=(10, 0), pady=2)
        self.champ_taille.insert(0, str(config_camera.get("taille_max_mo", 2048)))
        tk.Label(lignes_cam, text="Au-delà, les clips les plus anciens sont supprimés",
                 bg=PANEL, fg=MUTED, font=("Segoe UI", 8)).grid(row=11, column=1, sticky="w", padx=(10, 0))
        chemin_demarrage = (Path(os.environ.get("APPDATA", "")) /
                            "Microsoft/Windows/Start Menu/Programs/Startup/camera-demarrer.vbs")
        self.case_demarrage_auto = tk.BooleanVar(value=chemin_demarrage.exists())
        ttk.Checkbutton(camera.content, text="Démarrer automatiquement avec Windows",
                        variable=self.case_demarrage_auto).pack(anchor="w", pady=(6, 0))
        actions_cam = tk.Frame(camera.content, bg=PANEL)
        actions_cam.pack(anchor="w", pady=(10, 0))
        PillButton(actions_cam, "Enregistrer", self.enregistrer_camera, variant="primary").pack(side="left")
        PillButton(actions_cam, "Tester le flux", self.tester_flux_camera, variant="retro").pack(side="left", padx=(8, 0))
        PillButton(actions_cam, "Démarrer maintenant", self.demarrer_camera, variant="quiet").pack(side="left", padx=(8, 0))
        PillButton(actions_cam, "Arrêter", self.arreter_camera, variant="quiet").pack(side="left", padx=(8, 0))
        self.statut_camera = tk.Label(camera.content, text=" ", bg=PANEL, fg=MUTED,
                                      font=("Segoe UI", 9), wraplength=600, justify="left")
        self.statut_camera.pack(anchor="w", pady=(8, 0))

    def _statut_notifs(self, message, erreur=False):
        self.statut_notifs.configure(text=message, fg=DANGER if erreur else MUTED)

    def enregistrer_notifs(self):
        toggles = {cle: var.get() for cle, var in self.coches_notifs.items()}
        if ecrire_json(FICHIER_NOTIFS, toggles):
            self._statut_notifs("Préférences enregistrées ✓ — appliquées immédiatement, sans redémarrage.")
        else:
            self._statut_notifs("Écriture du fichier notifications.json impossible.", erreur=True)

    def tester_notifs(self):
        self.enregistrer_notifs()
        import notifications
        if notifications.notifier("Ziskbit · Configuration",
                                  "Voici à quoi ressemble une bulle de Ziskbit."):
            self._statut_notifs("Bulle envoyée — si tu ne l'as pas vue, vérifie les notifications Windows.")
        else:
            self._statut_notifs("Bulle non envoyée (hors Windows ou service indisponible).", erreur=True)

    def _statut_meteo(self, message, erreur=False):
        self.statut_meteo.configure(text=message, fg=DANGER if erreur else MUTED)

    def _afficher_meteo_actuelle(self):
        config = lire_json(FICHIER_METEO)
        if config.get("nom"):
            self.meteo_actuelle.configure(text=f"Commune actuelle : {config['nom']} ({config.get('code_postal', '?')})")
            self.champ_cp.delete(0, "end")
            self.champ_cp.insert(0, str(config.get("code_postal", "")))
        else:
            self.meteo_actuelle.configure(text="Aucune commune choisie — le skin n'affiche pas encore la météo.")

    def rechercher_communes(self):
        cp = self.champ_cp.get().strip()
        if not (cp.isdigit() and len(cp) == 5):
            self._statut_meteo("Entrez un code postal à 5 chiffres.", erreur=True)
            return
        self._statut_meteo("Recherche…")

        def travail():
            trouvees = []
            try:
                url = f"https://geo.api.gouv.fr/communes?codePostal={cp}&fields=nom,centre&format=json"
                with urllib.request.urlopen(url, timeout=8) as reponse:
                    data = json.loads(reponse.read().decode("utf-8"))
                for c in data:
                    centre = c.get("centre", {}).get("coordinates", [])
                    if len(centre) == 2:
                        trouvees.append((c["nom"], centre[1], centre[0]))
            except Exception:
                trouvees = []

            def afficher():
                self.communes_trouvees = trouvees
                self.liste_communes.delete(0, "end")
                for nom, _, _ in trouvees:
                    self.liste_communes.insert("end", nom)
                if trouvees:
                    self._statut_meteo(f"{len(trouvees)} commune(s) trouvée(s) — cliquez la vôtre (double-clic) puis Enregistrer.")
                else:
                    self._statut_meteo("Aucune commune trouvée pour ce code postal.", erreur=True)

            self.root.after(0, afficher)

        threading.Thread(target=travail, daemon=True).start()

    def enregistrer_meteo(self):
        selection = self.liste_communes.curselection()
        if not selection:
            self._statut_meteo("Lancez d'abord la recherche et cliquez votre commune dans la liste.", erreur=True)
            return
        nom, lat, lon = self.communes_trouvees[selection[0]]
        ok = ecrire_json(FICHIER_METEO, {"code_postal": self.champ_cp.get().strip(),
                                         "nom": nom, "lat": lat, "lon": lon})
        if ok:
            self._afficher_meteo_actuelle()
            self._statut_meteo(f"Météo réglée sur {nom} — le skin se mettra à jour sous 10 minutes.")
        else:
            self._statut_meteo("Écriture du fichier de configuration impossible.", erreur=True)

    def _statut_reveil(self, message, erreur=False):
        self.statut_reveil.configure(text=message, fg=DANGER if erreur else MUTED)

    def enregistrer_reveil(self):
        mac = self.champ_mac.get().strip()
        if not re.fullmatch(r"[0-9a-fA-F]{2}([-:][0-9a-fA-F]{2}){5}", mac):
            self._statut_reveil("Adresse MAC invalide (ex : AA-BB-CC-DD-EE-FF).", erreur=True)
            return
        config = lire_json(FICHIER_STOCKAGE)
        config["wol_mac"] = mac.upper()
        config["wol_broadcast"] = self.champ_diffusion.get().strip() or "255.255.255.255"
        if ecrire_json(FICHIER_STOCKAGE, config):
            self._statut_reveil("Adresse MAC enregistrée ✓")
        else:
            self._statut_reveil("Écriture du fichier stockage.json impossible.", erreur=True)

    def tester_reveil(self):
        mac = self.champ_mac.get().strip()
        if not re.fullmatch(r"[0-9a-fA-F]{2}([-:][0-9a-fA-F]{2}){5}", mac):
            self._statut_reveil("Corrigez d'abord l'adresse MAC, puis Enregistrer.", erreur=True)
            return
        self.enregistrer_reveil()
        diffusion = self.champ_diffusion.get().strip() or "255.255.255.255"
        try:
            octets = bytes.fromhex(mac.replace(":", "").replace("-", ""))
            paquet = b"\xff" * 6 + octets * 16
            with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock:
                sock.setsockopt(socket.SOL_SOCKET, socket.SO_BROADCAST, 1)
                sock.sendto(paquet, (diffusion, 9))
            self._statut_reveil("Paquet magique envoyé — le serveur démarre dans quelques secondes.")
        except OSError as exc:
            self._statut_reveil("Envoi impossible : " + erreurs.court(exc), erreur=True)
            erreurs.afficher(self.root, "Réveil du serveur", exc, "L'envoi du paquet magique")

    def _statut_camera(self, message, erreur=False):
        self.statut_camera.configure(text=message, fg=DANGER if erreur else MUTED)

    def _lire_champs_camera(self):
        try:
            return {
                "sensibilite": max(1, min(20, int(self.champ_sensibilite.get()))),
                "seuil_arret_vehicule": max(2, int(self.champ_seuil_vehicule.get())),
                "apres_secondes": max(1, int(self.champ_apres.get())),
                "jours_conservation": max(1, int(self.champ_conservation.get())),
                "taille_max_mo": max(64, int(self.champ_taille.get())),
            }
        except ValueError:
            return None

    def enregistrer_camera(self):
        valeurs = self._lire_champs_camera()
        if valeurs is None:
            self._statut_camera("Les réglages chiffrés (sensibilité, durées, taille) doivent être des nombres.", erreur=True)
            return
        config = lire_json(FICHIER_CAMERA)
        config.update(valeurs)
        config["actif"] = bool(self.case_camera_active.get())
        config["stream_url"] = self.champ_flux.get().strip() or "rtsp://192.168.1.XXX:554/11"
        config["dossier"] = self.champ_dossier.get().strip()
        if not ecrire_json(FICHIER_CAMERA, config):
            self._statut_camera("Écriture du fichier camera-surveillance.json impossible.", erreur=True)
            return
        # Case « démarrage auto » : copie ou retire le lanceur de shell:startup.
        source = Path(__file__).with_name("camera-demarrer.vbs")
        destination = (Path(os.environ.get("APPDATA", "")) /
                       "Microsoft/Windows/Start Menu/Programs/Startup/camera-demarrer.vbs")
        try:
            if self.case_demarrage_auto.get():
                if source.is_file():
                    destination.parent.mkdir(parents=True, exist_ok=True)
                    destination.write_bytes(source.read_bytes())
            elif destination.exists():
                destination.unlink()
        except OSError as exc:
            self._statut_camera("Réglages enregistrés, mais impossible de mettre à jour le démarrage auto : "
                                + erreurs.court(exc), erreur=True)
            return
        # Application immédiate (services à la demande, port 8420) : la case
        # n'attend plus un redémarrage. Si la caméra tournait déjà, elle est
        # redémarrée pour appliquer les nouveaux réglages, et OpenCV est
        # libéré à l'arrêt. En thread : la séquence peut prendre quelques
        # secondes, l'interface doit rester réactive.
        threading.Thread(target=self._appliquer_camera,
                         args=(bool(config["actif"]),),
                         daemon=True).start()

    def _appliquer_camera(self, actif):
        """Démarre, arrête ou redémarre le service caméra via le superviseur
        (port 8420), avec replis si le superviseur ne répond pas."""
        def statut(message, erreur=False):
            self.root.after(0, lambda: self._statut_camera(message,
                             erreur=erreur))

        def supervisor(url_sans_scheme, timeout=3):
            with urllib.request.urlopen(
                    "http://127.0.0.1:8420" + url_sans_scheme,
                    timeout=timeout) as reponse:
                return json.loads(reponse.read().decode("utf-8"))

        try:
            etat_avant = supervisor("/etat", 2).get("camera", {})
        except (OSError, ValueError):
            etat_avant = None

        if etat_avant is None:
            # Pas de superviseur : replis directs (processus ou fichier stop).
            try:
                if actif:
                    stop = DOSSIER_CONFIG / "camera-surveillance.stop"
                    if stop.exists():
                        stop.unlink()
                    script = Path(__file__).with_name("ziskbit-services.py")
                    pythonw = sys.executable.replace("python.exe", "pythonw.exe")
                    subprocess.Popen([pythonw, str(script), "camera"],
                                     creationflags=subprocess.CREATE_NO_WINDOW)
                    statut("Réglages enregistrés ✓ — surveillance démarrée (service direct).")
                else:
                    (DOSSIER_CONFIG / "camera-surveillance.stop").write_text(
                        "", encoding="ascii")
                    statut("Réglages enregistrés ✓ — arrêt de la surveillance demandé.")
            except OSError as exc:
                statut("Réglages enregistrés, mais application impossible : "
                       + erreurs.court(exc), erreur=True)
            return

        try:
            if not actif:
                if etat_avant.get("etat") == "actif":
                    supervisor("/arreter/camera")
                    statut("Réglages enregistrés ✓ — surveillance arrêtée, mémoire restituée.")
                else:
                    statut("Réglages enregistrés ✓ — la surveillance est déjà à l'arrêt.")
                return
            if etat_avant.get("etat") != "actif":
                supervisor("/demarrer/camera")
                statut("Réglages enregistrés ✓ — surveillance démarrée immédiatement.")
                return
            # Déjà active : redémarrage pour appliquer les nouveaux réglages.
            statut("Réglages enregistrés — application en cours (redémarrage du service)…")
            supervisor("/arreter/camera")
            for _ in range(24):  # jusqu'à ~12 s : fin du service en cours
                time.sleep(0.5)
                etat = supervisor("/etat", 2).get("camera", {})
                if etat.get("etat") != "actif":
                    break
            supervisor("/demarrer/camera")
            statut("Réglages enregistrés ✓ — surveillance redémarrée avec les nouveaux réglages.")
        except OSError as exc:
            statut("Réglages enregistrés, mais application impossible : "
                   + erreurs.court(exc), erreur=True)

    def tester_flux_camera(self):
        self._statut_camera("Test du flux… (jusqu'à 8 secondes)")

        def travail():
            message, erreur = "Flux OK — la caméra répond et envoie bien l'image.", False
            try:
                import cv2
                os.environ["OPENCV_FFMPEG_CAPTURE_OPTIONS"] = "rtsp_transport;tcp"
                capture = cv2.VideoCapture(self.champ_flux.get().strip())
                try:
                    if not capture.isOpened():
                        raise ConnectionError("la caméra n'a pas répondu sur cette adresse")
                    ok, _image = capture.read()
                    if not ok:
                        raise ConnectionError("le flux s'ouvre mais n'envoie pas d'image")
                finally:
                    capture.release()
            except Exception as exc:
                message, erreur = "Flux injoignable : " + erreurs.court(exc), True

            self.root.after(0, lambda: self._statut_camera(message, erreur=erreur))

        threading.Thread(target=travail, daemon=True).start()

    def demarrer_camera(self):
        self.enregistrer_camera()
        try:
            stop = DOSSIER_CONFIG / "camera-surveillance.stop"
            if stop.exists():
                stop.unlink()
            # Processus fusionné : transmet au superviseur s'il tourne déjà.
            script = Path(__file__).with_name("ziskbit-services.py")
            pythonw = sys.executable.replace("python.exe", "pythonw.exe")
            subprocess.Popen([pythonw, str(script), "camera"],
                             creationflags=subprocess.CREATE_NO_WINDOW)
            self._statut_camera("Service de surveillance démarré — les clips arrivent dans le dossier configuré.")
        except OSError as exc:
            self._statut_camera("Démarrage impossible : " + erreurs.court(exc), erreur=True)

    def arreter_camera(self):
        try:
            (DOSSIER_CONFIG / "camera-surveillance.stop").write_text("", encoding="ascii")
            self._statut_camera("Arrêt demandé — le service se ferme dans quelques secondes.")
        except OSError as exc:
            self._statut_camera("Impossible d'écrire le fichier d'arrêt : " + erreurs.court(exc), erreur=True)


def main():
    root = tk.Tk()
    Configuration(root)
    root.mainloop()


if __name__ == "__main__":
    main()
