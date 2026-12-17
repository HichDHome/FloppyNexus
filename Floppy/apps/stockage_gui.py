# -*- coding: utf-8 -*-
"""Interface locale « Gestion réseau » de FloppyNexus : disques surveillés par le skin.

Permet d'ajouter, renommer, réordonner et supprimer les disques (partages réseau
du PC serveur ou disques locaux comme C:\\) affichés sur le panneau Rainmeter,
avec l'usage en direct. Le voisin stockage-service.py reste la source unique :
la GUI lui parle via son API quand il tourne, et écrit sinon sa configuration.
"""

import json
import os
import re
import shutil
import socket
import subprocess
import threading
import tkinter as tk
import urllib.error
import urllib.request
from pathlib import Path
from tkinter import ttk, messagebox, simpledialog

import importlib.util

BG = "#eff1f7"
PANEL = "#ffffff"
TEXT = "#202943"
MUTED = "#78829a"
ACCENT = "#5868f5"
DANGER = "#d65e7c"
LINE = "#e1e5ef"
COULEURS_BARRE = ["#3b82f6", "#14b8a6", "#9b59b6", "#f39c12"]
DISQUES_DEFAUT = [
    {"nom": "Cloud (J)", "chemin": "\\\\SERVEUR\\j"},
    {"nom": "Plex (P)", "chemin": "\\\\SERVEUR\\p"},
]
FICHIER_CONFIG = Path(os.environ.get("LOCALAPPDATA", str(Path.home()))) / "FloppyNexus" / "stockage.json"
PORT_DEFAUT = 8415
FICHIER_METEO = Path(os.environ.get("LOCALAPPDATA", str(Path.home()))) / "FloppyNexus" / "meteo.json"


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
        "danger": ("#fdeef1", "#b3392f"),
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
            bg = {"accent": "#6e7cff", "primary": "#334263", "quiet": "#e3e6f0", "danger": "#f9dde2", "retro": "#e3edc5"}[self.variant]
        self.delete("all")
        self.create_polygon(*_round_points(1, 1, self.button_width-1, self.button_height-1, self.button_height/2),
                            smooth=True, splinesteps=16, fill=bg, outline="")
        self.create_text(self.button_width/2, self.button_height/2, text=self.label,
                         fill=fg, font=("Segoe UI Semibold", 9))

    def _click(self, _event):
        if self.command:
            self.command()


def service_voisin():
    """Charge stockage-service.py voisin (source unique de la config et des lectures)."""
    chemin = Path(__file__).resolve().parent / "stockage-service.py"
    spec = importlib.util.spec_from_file_location("stockage_service_voisin", chemin)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def lire_port() -> int:
    try:
        data = json.loads(FICHIER_CONFIG.read_text(encoding="utf-8"))
        return int(data.get("port") or PORT_DEFAUT)
    except (OSError, ValueError):
        return PORT_DEFAUT


def api_get(base: str, chemin: str, timeout: float = 4.0) -> dict:
    with urllib.request.urlopen(base.rstrip("/") + chemin, timeout=timeout) as reponse:
        return json.loads(reponse.read().decode("utf-8"))


def api_post(base: str, chemin: str, donnees: dict, timeout: float = 8.0) -> dict:
    corps = json.dumps(donnees, ensure_ascii=False).encode("utf-8")
    requete = urllib.request.Request(base.rstrip("/") + chemin, data=corps, method="POST",
                                     headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(requete, timeout=timeout) as reponse:
        return json.loads(reponse.read().decode("utf-8"))


def mesurer_local(disques: list) -> list:
    """Valeurs de secours calculées sur place quand le service ne répond pas."""
    resultats = []
    for disque in disques:
        try:
            usage = shutil.disk_usage(disque["chemin"])
            texte = f"{usage.free / 1024**3:.1f} Go libres / {usage.total / 1024**3:.0f} Go".replace(".", ",")
            calc = int(round(100 - 100 * usage.free / usage.total)) if usage.total else 0
        except OSError:
            texte, calc = "Non connecté", 0
        ok = texte != "Non connecté"
        resultats.append({"nom": disque["nom"], "chemin": disque["chemin"], "txt": texte, "calc": calc, "ok": ok})
    return resultats


class GestionReseau:
    def __init__(self, root: tk.Tk):
        self.root = root
        root.title("FloppyNexus · Gestion réseau")
        _iconer(root, "floppynexus-reseau.ico", "FloppyNexus.Reseau")
        root.configure(bg=BG)
        root.geometry("760x880")
        root.minsize(660, 720)

        self.base = f"http://127.0.0.1:{lire_port()}"
        self.disques = []
        self.editee = -1
        self.seuil = 95
        self.alertes = set()
        try:
            self.service = service_voisin()
        except Exception:
            self.service = None

        self._style()
        self._construire()
        self.charger_disques()
        self._surveiller()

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
        entete = RoundedPanel(self.root, pad=16)
        entete.pack(fill="x", padx=18, pady=(18, 8))
        tk.Label(entete.content, text="Gestion réseau", bg=PANEL, fg=TEXT,
                 font=("Segoe UI Semibold", 17)).pack(anchor="w")
        tk.Label(entete.content, text="Disques surveillés par le panneau Rainmeter — partages réseau (\\\\SERVEUR\\j) ou disques locaux (C:\\). Les 4 premiers apparaissent sur le skin.",
                 bg=PANEL, fg=MUTED, font=("Segoe UI", 9), wraplength=640, justify="left").pack(anchor="w", pady=(2, 8))
        boutons = tk.Frame(entete.content, bg=PANEL)
        boutons.pack(anchor="w")
        self.bouton_ajouter = PillButton(boutons, "＋ Ajouter un disque", self.nouveau_disque, variant="accent")
        self.bouton_ajouter.pack(side="left")
        PillButton(boutons, "Démarrer le service", self.demarrer_service).pack(side="left", padx=(8, 0))
        PillButton(boutons, "Actualiser", self.charger_disques).pack(side="left", padx=(8, 0))
        PillButton(boutons, "📱 Téléphone", self.connecter_telephone).pack(side="left", padx=(8, 0))
        PillButton(boutons, "⇪ Photos", self.importer_photos, variant="retro").pack(side="left", padx=(8, 0))
        PillButton(boutons, "🌤 Météo", self.configurer_meteo).pack(side="left", padx=(8, 0))
        PillButton(boutons, "⚡ Réveil serveur", self.reveiller_serveur).pack(side="left", padx=(8, 0))
        self.statut = tk.Label(entete.content, text=" ", bg=PANEL, fg=MUTED, font=("Segoe UI", 9))
        self.statut.pack(anchor="w", pady=(8, 0))

        formulaire = RoundedPanel(self.root, pad=16)
        formulaire.pack(fill="x", padx=18, pady=8)
        self.titre_form = tk.Label(formulaire.content, text="Nouveau disque", bg=PANEL, fg=TEXT,
                                   font=("Segoe UI Semibold", 11))
        self.titre_form.pack(anchor="w")
        ligne1 = tk.Frame(formulaire.content, bg=PANEL)
        ligne1.pack(fill="x", pady=(8, 6))
        tk.Label(ligne1, text="Nom affiché", bg=PANEL, fg=MUTED, font=("Segoe UI", 9)).pack(side="left")
        self.champ_nom = ttk.Entry(ligne1, style="Champ.TEntry")
        self.champ_nom.pack(side="left", fill="x", expand=True, padx=(10, 0))
        ligne2 = tk.Frame(formulaire.content, bg=PANEL)
        ligne2.pack(fill="x", pady=(0, 10))
        tk.Label(ligne2, text="Chemin", bg=PANEL, fg=MUTED, font=("Segoe UI", 9)).pack(side="left")
        self.champ_chemin = ttk.Entry(ligne2, style="Champ.TEntry")
        self.champ_chemin.pack(side="left", fill="x", expand=True, padx=(10, 0))
        actions = tk.Frame(formulaire.content, bg=PANEL)
        actions.pack(anchor="w")
        self.bouton_enregistrer = PillButton(actions, "Enregistrer", self.enregistrer, variant="primary")
        self.bouton_enregistrer.pack(side="left")
        PillButton(actions, "Annuler", self.annuler_edition).pack(side="left", padx=(8, 0))

        self.panneau_liste = RoundedPanel(self.root, pad=16)
        self.panneau_liste.pack(fill="both", expand=True, padx=18, pady=(8, 18))
        tk.Label(self.panneau_liste.content, text="MES DISQUES", bg=PANEL, fg=MUTED,
                 font=("Segoe UI Semibold", 9)).pack(anchor="w")
        self.liste = tk.Frame(self.panneau_liste.content, bg=PANEL)
        self.liste.pack(fill="both", expand=True, pady=(8, 0))

        sante = RoundedPanel(self.root, pad=14)
        sante.pack(fill="x", padx=18, pady=(0, 18))
        tk.Label(sante.content, text="SANTÉ DU RÉSEAU", bg=PANEL, fg=MUTED,
                 font=("Segoe UI Semibold", 9)).pack(anchor="w")
        self.sante_lignes = {}
        for cle, libelle in [("serveur", "Serveur SERVEUR"),
                             ("stockage", "Service stockage (8415)")]:
            ligne = tk.Frame(sante.content, bg=PANEL)
            ligne.pack(fill="x", pady=(6, 0))
            point = tk.Canvas(ligne, width=12, height=12, bg=PANEL, bd=0, highlightthickness=0)
            point.pack(side="left")
            tk.Label(ligne, text=libelle, bg=PANEL, fg=TEXT, font=("Segoe UI", 9)).pack(side="left", padx=(8, 0))
            etat = tk.Label(ligne, text="…", bg=PANEL, fg=MUTED, font=("Segoe UI", 8))
            etat.pack(side="right")
            self.sante_lignes[cle] = (point, etat)

    def _statut(self, message: str, erreur: bool = False):
        self.statut.configure(text=message, fg=DANGER if erreur else MUTED)

    def charger_disques(self):
        def travail():
            try:
                data = api_get(self.base, "/donnees")
                resultats = data.get("disques", [])
                seuil = int(data.get("seuil", 95))
                source = "service"
            except (urllib.error.URLError, OSError, ValueError):
                disques = self._config_locale()
                resultats = mesurer_local(disques)
                seuil = 95
                source = "local"
            self.root.after(0, lambda: self._appliquer(resultats, source, seuil))
        threading.Thread(target=travail, daemon=True).start()

    def _config_locale(self) -> list:
        if self.service is not None:
            return self.service.charger_config()["disques"]
        try:
            data = json.loads(FICHIER_CONFIG.read_text(encoding="utf-8"))
            brut = data.get("disques") or DISQUES_DEFAUT
        except (OSError, ValueError):
            brut = DISQUES_DEFAUT
        if isinstance(brut, dict):
            brut = [{"nom": cle, "chemin": valeur} for cle, valeur in brut.items()]
        return brut

    def _appliquer(self, resultats: list, source: str, seuil: int = 95):
        self.disques = [dict(d) for d in resultats]
        self.seuil = seuil
        if source == "local":
            self._statut("Service non lancé — aperçu local. Clique « Démarrer le service » pour le skin.")
        else:
            self._statut("Connecté au service ✓")
        self._rendre_liste()
        self._verifier_alertes()

    def _rendre_liste(self):
        for enfant in self.liste.winfo_children():
            enfant.destroy()
        if not self.disques:
            tk.Label(self.liste, text="Aucun disque pour l'instant — ajoute ton premier disque ci-dessus.",
                     bg=PANEL, fg=MUTED, font=("Segoe UI", 9)).pack(anchor="w", pady=6)
            return
        for i, disque in enumerate(self.disques):
            ligne = tk.Frame(self.liste, bg=PANEL)
            ligne.pack(fill="x", pady=(0, 10))
            infos = tk.Frame(ligne, bg=PANEL)
            infos.pack(side="left", fill="both", expand=True)
            tk.Label(infos, text=disque["nom"], bg=PANEL, fg=TEXT,
                     font=("Segoe UI Semibold", 10)).pack(anchor="w")
            tk.Label(infos, text=disque["chemin"], bg=PANEL, fg=MUTED,
                     font=("Segoe UI", 8)).pack(anchor="w")
            tk.Label(infos, text=disque.get("txt", " "), bg=PANEL, fg="#4a5578",
                     font=("Segoe UI", 9)).pack(anchor="w")
            piste = tk.Canvas(infos, width=280, height=8, bg="#e9eef8", bd=0, highlightthickness=0)
            piste.pack(anchor="w", pady=(4, 0))
            couleur = COULEURS_BARRE[i % len(COULEURS_BARRE)]
            piste.create_rectangle(0, 0, max(1, 280 * int(disque.get("calc", 0)) / 100), 8,
                                   fill=couleur, width=0)
            infos.bind("<Double-Button-1>", lambda _e, i=i: self.ouvrir_disque(i))
            for enfant in infos.winfo_children():
                enfant.bind("<Double-Button-1>", lambda _e, i=i: self.ouvrir_disque(i))
            piste.bind("<Double-Button-1>", lambda _e, i=i: self.ouvrir_disque(i))
            actions = tk.Frame(ligne, bg=PANEL)
            actions.pack(side="right", anchor="n")
            PillButton(actions, "▲", lambda i=i: self.monter(i), width=34, height=28).pack(side="left", padx=(0, 4))
            PillButton(actions, "▼", lambda i=i: self.descendre(i), width=34, height=28).pack(side="left", padx=(0, 4))
            PillButton(actions, "Modifier", lambda i=i: self.modifier(i), height=28).pack(side="left", padx=(0, 4))
            PillButton(actions, "Supprimer", lambda i=i: self.supprimer(i), variant="danger", height=28).pack(side="left")
            if disque["chemin"].startswith("\\\\"):
                PillButton(actions, "⏏", lambda i=i: self.ejecter(i), width=34, height=28).pack(side="left", padx=(0, 4))
                PillButton(actions, "🔗", lambda i=i: self.monter_lecteur(i), width=36, height=28).pack(side="left", padx=(0, 4))
            PillButton(actions, "🔍", lambda i=i: self.gros_fichiers(i), width=36, height=28).pack(side="left")

    def _liste_propre(self) -> list:
        norm = self.service.normaliser_disque if self.service else (lambda d: d if d.get("chemin") else None)
        propres = []
        for disque in self.disques:
            propre = norm({"nom": disque.get("nom", ""), "chemin": disque.get("chemin", "")})
            if propre:
                propres.append(propre)
        return propres

    def _sauvegarder(self):
        disques = self._liste_propre()
        self.disques = [dict(d) for d in disques]
        try:
            api_post(self.base, "/api/disques", {"disques": disques})
            self._statut("Enregistré ✓ le panneau est à jour")
            return True
        except (urllib.error.URLError, OSError, ValueError):
            if self.service is not None:
                try:
                    self.service.enregistrer_config({"port": lire_port(), "disques": disques})
                    self._statut("Enregistré localement — démarre le service pour l'appliquer au skin.")
                    return True
                except OSError as exc:
                    self._statut(f"Enregistrement impossible : {exc}", erreur=True)
                    return False
            try:
                FICHIER_CONFIG.parent.mkdir(parents=True, exist_ok=True)
                FICHIER_CONFIG.write_text(json.dumps(
                    {"port": lire_port(), "disques": disques}, ensure_ascii=False, indent=2), encoding="utf-8")
                self._statut("Enregistré localement — démarre le service pour l'appliquer au skin.")
                return True
            except OSError as exc:
                self._statut(f"Enregistrement impossible : {exc}", erreur=True)
                return False

    def nouveau_disque(self):
        self.editee = -1
        self.titre_form.configure(text="Nouveau disque")
        self.champ_nom.delete(0, "end")
        self.champ_chemin.delete(0, "end")
        self.bouton_enregistrer.set_text("Enregistrer")

    def modifier(self, index: int):
        self.editee = index
        disque = self.disques[index]
        self.titre_form.configure(text=f"Modifier « {disque['nom']} »")
        self.champ_nom.delete(0, "end")
        self.champ_nom.insert(0, disque["nom"])
        self.champ_chemin.delete(0, "end")
        self.champ_chemin.insert(0, disque["chemin"])
        self.bouton_enregistrer.set_text("Mettre à jour")

    def annuler_edition(self):
        self.nouveau_disque()

    def enregistrer(self):
        nom = self.champ_nom.get().strip()
        chemin = self.champ_chemin.get().strip()
        if not chemin:
            self._statut("Indique un chemin (ex : \\\\SERVEUR\\p ou C:\\).", erreur=True)
            return
        disque = {"nom": nom or chemin, "chemin": chemin}
        if 0 <= self.editee < len(self.disques):
            self.disques[self.editee] = disque
        else:
            self.disques.append(disque)
        if self._sauvegarder():
            self.nouveau_disque()
            self.charger_disques()

    def supprimer(self, index: int):
        self.disques.pop(index)
        if self._sauvegarder():
            self.charger_disques()

    def monter(self, index: int):
        if index > 0:
            self.disques[index - 1], self.disques[index] = self.disques[index], self.disques[index - 1]
            if self._sauvegarder():
                self.charger_disques()

    def descendre(self, index: int):
        if index < len(self.disques) - 1:
            self.disques[index + 1], self.disques[index] = self.disques[index], self.disques[index + 1]
            if self._sauvegarder():
                self.charger_disques()

    def lancer_script(self, nom_script: str, arguments: list = (), visible: bool = False):
        script = Path(__file__).resolve().parent / nom_script
        if not script.is_file():
            self._statut(f"{nom_script} introuvable à côté de l'application.", erreur=True)
            return False
        drapeaux = 0 if visible else getattr(subprocess, "CREATE_NO_WINDOW", 0)
        subprocess.Popen(["powershell.exe", "-NoProfile", "-ExecutionPolicy", "Bypass",
                          "-File", str(script), *arguments], creationflags=drapeaux)
        return True

    def connecter_telephone(self):
        if self.lancer_script("telephone_gui.py"):
            self._statut("Assistant téléphone ouvert : QR codes, connexion et test.")

    def importer_photos(self):
        vbs = Path(__file__).resolve().parent / "photos.vbs"
        if not vbs.is_file():
            self._statut("photos.vbs introuvable à côté de l'application.", erreur=True)
            return
        subprocess.Popen(["wscript.exe", str(vbs)], creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        self._statut("Import des photos lancé — l'album HTML s'ouvrira à la fin.")

    def ouvrir_disque(self, index: int):
        if not (0 <= index < len(self.disques)):
            return
        chemin = self.disques[index]["chemin"]
        try:
            os.startfile(chemin)
        except OSError:
            self._statut(f"Illisible ou hors ligne : {chemin}", erreur=True)

    def ejecter(self, index: int):
        if not (0 <= index < len(self.disques)):
            return
        chemin = self.disques[index]["chemin"]
        subprocess.Popen(["net", "use", chemin, "/delete"],
                         creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        self._statut(f"Déconnexion de {chemin} demandée.")

    def monter_lecteur(self, index: int):
        if not (0 <= index < len(self.disques)):
            return
        chemin = self.disques[index]["chemin"]
        lettre = simpledialog.askstring("Monter un lecteur",
                                        f"Lettre de lecteur pour {chemin} (ex : T) :",
                                        parent=self.root)
        if not lettre:
            return
        lettre = lettre.strip().rstrip(":").upper()
        if not lettre.isalpha() or len(lettre) != 1:
            self._statut("Lettre invalide (une seule lettre, ex : T).", erreur=True)
            return
        subprocess.Popen(["net", "use", f"{lettre}:", chemin, "/persistent:yes"],
                         creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        self._statut(f"Montage de {chemin} sur {lettre}: demandé (persistant).")

    def gros_fichiers(self, index: int):
        if not (0 <= index < len(self.disques)):
            return
        chemin = self.disques[index]["chemin"]
        fenetre = tk.Toplevel(self.root)
        fenetre.title(f"Plus gros dossiers — {self.disques[index]['nom']}")
        fenetre.geometry("520x440")
        fenetre.configure(bg=PANEL)
        tk.Label(fenetre, text=f"Taille des éléments de {chemin} (top 20)…", bg=PANEL, fg=MUTED,
                 font=("Segoe UI", 9)).pack(anchor="w", padx=16, pady=(12, 4))
        liste = tk.Listbox(fenetre, bg=PANEL, fg=TEXT, font=("Consolas", 9), bd=0, highlightthickness=0)
        liste.pack(fill="both", expand=True, padx=16, pady=(0, 16))
        liste.insert("end", "  calcul en cours…")

        def taille_totale(entree):
            if entree.is_file():
                try:
                    return entree.stat().st_size
                except OSError:
                    return 0
            total = 0
            try:
                for racine, _dossiers, fichiers in os.walk(entree.path):
                    for nom in fichiers:
                        try:
                            total += os.path.getsize(os.path.join(racine, nom))
                        except OSError:
                            pass
            except OSError:
                pass
            return total

        def travail():
            resultats = []
            try:
                for entree in os.scandir(chemin):
                    resultats.append((taille_totale(entree), entree.name))
            except OSError as exc:
                fenetre.after(0, lambda e=exc: liste.delete(0, "end") or liste.insert("end", f"  illisible : {e}"))
                return
            resultats.sort(reverse=True)
            def afficher():
                liste.delete(0, "end")
                if not resultats:
                    liste.insert("end", "  vide")
                for taille, nom in resultats[:20]:
                    go = taille / 1024 ** 3
                    texte = f"{go:8.2f} Go  {nom}" if go >= 0.01 else f"{taille / 1024:8.1f} Mo  {nom}"
                    liste.insert("end", texte)
            fenetre.after(0, afficher)

        threading.Thread(target=travail, daemon=True).start()

    def _config_json(self) -> dict:
        try:
            return json.loads(FICHIER_CONFIG.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return {}

    def _ecrire_config_json(self, data: dict) -> None:
        FICHIER_CONFIG.parent.mkdir(parents=True, exist_ok=True)
        FICHIER_CONFIG.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")

    def reveiller_serveur(self):
        config = self._config_json()
        mac = str(config.get("wol_mac", "")).strip()
        if not mac:
            mac = simpledialog.askstring(
                "Réveil serveur (Wake-on-LAN)",
                "Adresse MAC de la carte réseau du serveur\n(ex : AA-BB-CC-DD-EE-FF, voir ipconfig /all) :",
                parent=self.root)
            if not mac:
                return
            mac = mac.strip()
            if not re.fullmatch(r"[0-9a-fA-F]{2}([-:][0-9a-fA-F]{2}){5}", mac):
                self._statut("Adresse MAC invalide.", erreur=True)
                return
            config["wol_mac"] = mac
            self._ecrire_config_json(config)
        diffusion = str(config.get("wol_broadcast", "255.255.255.255")).strip() or "255.255.255.255"
        try:
            octets = bytes.fromhex(mac.replace(":", "").replace("-", ""))
            paquet = b"\xff" * 6 + octets * 16
            with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock:
                sock.setsockopt(socket.SOL_SOCKET, socket.SO_BROADCAST, 1)
                sock.sendto(paquet, (diffusion, 9))
            self._statut("Paquet magique envoyé — le serveur démarre dans quelques secondes.")
        except OSError as exc:
            self._statut(f"Envoi WOL impossible : {exc}", erreur=True)

    def configurer_meteo(self):
        fen = tk.Toplevel(self.root)
        fen.title("Météo locale")
        fen.configure(bg=PANEL)
        fen.transient(self.root)
        tk.Label(fen, text="MÉTÉO DU PANNEAU", bg=PANEL, fg=MUTED,
                 font=("Segoe UI Semibold", 9)).pack(anchor="w", padx=18, pady=(14, 4))
        tk.Label(fen, text="Température et picto affichés à côté de la date sur le skin.\n"
                           "Entrez votre code postal, puis choisissez votre commune.",
                 bg=PANEL, fg=TEXT, justify="left").pack(anchor="w", padx=18)
        ligne = tk.Frame(fen, bg=PANEL)
        ligne.pack(fill="x", padx=18, pady=10)
        champ = tk.Entry(ligne, width=10, font=("Segoe UI", 11))
        champ.pack(side="left")
        champ.focus_set()
        statut = tk.Label(fen, text="", bg=PANEL, fg=MUTED, wraplength=380, justify="left")
        statut.pack(anchor="w", padx=18)
        liste = tk.Listbox(fen, width=44, height=6, font=("Segoe UI", 10))
        liste.pack(padx=18, pady=6)
        etat_communes = {"communes": []}

        def rechercher():
            cp = champ.get().strip()
            if not (cp.isdigit() and len(cp) == 5):
                statut.config(text="Entrez un code postal à 5 chiffres.", fg=DANGER)
                return
            statut.config(text="Recherche…", fg=MUTED)

            def travail():
                trouvées = []
                try:
                    url = f"https://geo.api.gouv.fr/communes?codePostal={cp}&fields=nom,centre&format=json"
                    with urllib.request.urlopen(url, timeout=8) as reponse:
                        data = json.loads(reponse.read().decode("utf-8"))
                    for c in data:
                        centre = c.get("centre", {}).get("coordinates", [])
                        if len(centre) == 2:
                            trouvées.append((c["nom"], centre[1], centre[0]))
                except Exception:
                    trouvées = []

                def afficher():
                    etat_communes["communes"] = trouvées
                    liste.delete(0, "end")
                    for nom, _, _ in trouvées:
                        liste.insert("end", nom)
                    if trouvées:
                        statut.config(text=f"{len(trouvées)} commune(s) trouvée(s) — cliquez la vôtre puis Enregistrer.", fg=MUTED)
                    else:
                        statut.config(text="Aucune commune trouvée pour ce code postal.", fg=DANGER)

                self.root.after(0, afficher)

            threading.Thread(target=travail, daemon=True).start()

        def enregistrer():
            selection = liste.curselection()
            if not selection:
                statut.config(text="Choisissez d'abord votre commune dans la liste.", fg=DANGER)
                return
            nom, lat, lon = etat_communes["communes"][selection[0]]
            FICHIER_METEO.parent.mkdir(parents=True, exist_ok=True)
            FICHIER_METEO.write_text(json.dumps(
                {"code_postal": champ.get().strip(), "nom": nom, "lat": lat, "lon": lon},
                ensure_ascii=False), encoding="utf-8")
            self._statut(f"Météo réglée sur {nom} — le skin se mettra à jour sous 10 minutes.")
            fen.destroy()

        def rejeter(event=None):
            fen.destroy()

        actions = tk.Frame(fen, bg=PANEL)
        actions.pack(fill="x", padx=18, pady=(6, 16))
        PillButton(actions, "Rechercher", rechercher, variant="accent").pack(side="left")
        PillButton(actions, "Enregistrer", enregistrer, variant="primary").pack(side="left", padx=(8, 0))
        PillButton(actions, "Fermer", rejeter).pack(side="left", padx=(8, 0))
        liste.bind("<Double-Button-1>", lambda e: enregistrer())
        champ.bind("<Return>", lambda e: rechercher())

    def verifier_sante(self):
        def tester(hote, port):
            try:
                with socket.create_connection((hote, port), timeout=1.5):
                    return True
            except OSError:
                return False

        def travail():
            host = "SERVEUR"
            for disque in self.disques:
                m = re.match(r"^\\\\([^\\]+)", disque.get("chemin", ""))
                if m:
                    host = m.group(1)
                    break
            etats = {
                "serveur": tester(host, 445),
                "stockage": tester("127.0.0.1", 8415),
            }
            def afficher():
                for cle, (point, etat) in self.sante_lignes.items():
                    ok = etats.get(cle, False)
                    point.delete("all")
                    point.create_oval(1, 1, 11, 11, fill="#22a06b" if ok else "#d65e7c", width=0)
                    etat.configure(text="en ligne ✓" if ok else "hors ligne ✕",
                                   fg="#22a06b" if ok else DANGER)
            self.root.after(0, afficher)

        threading.Thread(target=travail, daemon=True).start()

    def _verifier_alertes(self):
        for disque in self.disques:
            chemin = disque.get("chemin", "")
            if chemin and int(disque.get("calc", 0)) >= self.seuil and chemin not in self.alertes:
                self.alertes.add(chemin)
                messagebox.showwarning(
                    "Disque presque plein",
                    f"{disque.get('nom', chemin)} est à {disque.get('calc', 0)} % (seuil {self.seuil} %) :\n{disque.get('txt', '')}",
                    parent=self.root)

    def demarrer_service(self):
        candidats = [
            Path(r"C:\Floppy\runtime\Python\pythonw.exe"),
            Path(os.environ.get("LOCALAPPDATA", "")) / "Programs" / "Python" / "Python312" / "pythonw.exe",
        ]
        pythonw = next((c for c in candidats if c.is_file()), None)
        script = Path(__file__).resolve().parent / "stockage-service.py"
        if pythonw is None or not script.is_file():
            self._statut("pythonw.exe ou stockage-service.py introuvable.", erreur=True)
            return
        subprocess.Popen([str(pythonw), str(script)],
                         creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        self._statut("Service lancé — reconnexion dans quelques secondes.")
        self.root.after(3000, self.charger_disques)

    def _surveiller(self):
        self.charger_disques()
        self.verifier_sante()
        self.root.after(10000, self._surveiller)


def main():
    root = tk.Tk()
    GestionReseau(root)
    root.mainloop()


if __name__ == "__main__":
    main()
