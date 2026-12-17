# -*- coding: utf-8 -*-
"""Assistant « Téléphone » de Ziskbit.

Une seule fenêtre pour installer et configurer le téléphone en disque réseau :
1) les QR codes des applications Android à scanner (WebDAV Server, Syncthing, NFC Tools) ;
2) la connexion (IP, port, dossier, lecteur) enregistrée dans telephone.json ;
3) le test et la connexion immédiate du lecteur T:.

Le module telephone-disque.ps1 reste la mécanique ; ici on facilite la mise en route.
"""

import json
import os
import socket
import subprocess
import threading

import erreurs
import interface
import tkinter as tk
from pathlib import Path
from tkinter import filedialog, messagebox

BG = "#eff1f7"
PANEL = "#ffffff"
TEXT = "#202943"
MUTED = "#78829a"
ACCENT = "#5868f5"
DANGER = "#d65e7c"
LINE = "#e1e5ef"

FICHIER_CONFIG = Path(__file__).resolve().parent / "telephone.json"
FICHIER_PHOTOS = Path(__file__).resolve().parent / "photos.json"
SCRIPT_PHOTOS = Path(__file__).resolve().parent / "photos.vbs"
SCRIPT_TELEPHONE = Path(__file__).resolve().parent / "telephone-disque.ps1"
QR_PAR_DEFAUT = {
    "webdav-server.png": ("WebDAV Server", "Sert le stockage du téléphone en disque réseau (T:)."),
    "syncthing.png": ("Syncthing", "Envoie les photos au PC (import automatique)."),
    "nfc-tools.png": ("NFC Tools", "Écrit les tags NFC (lanceur sans fil, optionnel)."),
}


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
    def __init__(self, parent, fill=PANEL, pad=16, radius=20):
        parent_bg = parent.cget("background") if "background" in parent.keys() else BG
        super().__init__(parent, bg=parent_bg, bd=0, highlightthickness=0)
        self.fill, self.pad, self.radius = fill, pad, radius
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
        self._dessiner()

    def _resize(self, event):
        self.canvas.coords(self.window, self.pad, self.pad)
        self.canvas.itemconfigure(self.window, width=max(1, event.width - self.pad * 2))
        self._dessiner(event.width, event.height)

    def _dessiner(self, width=None, height=None):
        width = width or self.canvas.winfo_width()
        height = height or self.canvas.winfo_height()
        if width < 3 or height < 3:
            return
        for item in self._background:
            self.canvas.delete(item)
        self._background.clear()
        ombre = self.canvas.create_polygon(
            *_round_points(3, 5, width-3, height-2, self.radius),
            smooth=True, splinesteps=20, fill="#dfe6f0", outline="")
        self._background.append(ombre)
        panneau = self.canvas.create_polygon(
            *_round_points(2, 1, width-4, height-6, self.radius),
            smooth=True, splinesteps=20, fill=self.fill, outline=LINE, width=1)
        self._background.append(panneau)
        self.canvas.tag_lower(ombre)
        self.canvas.tag_raise(panneau, ombre)
        self.canvas.tag_raise(self.window, panneau)


class PillButton(tk.Canvas):
    PALETTES = {
        "accent": ("#5868f5", "#ffffff"),
        "primary": ("#202943", "#ffffff"),
        "quiet": ("#eff1f7", "#303b58"),
        "danger": ("#fdeef1", "#b3392f"),
    }

    def __init__(self, parent, text, command, variant="quiet", width=None, height=34):
        self.label, self.command, self.variant = text, command, variant
        self.button_width = width or max(72, len(text) * 7 + 26)
        self.button_height = height
        parent_bg = parent.cget("background") if "background" in parent.keys() else BG
        super().__init__(parent, width=self.button_width, height=height, bg=parent_bg,
                         highlightthickness=0, bd=0, cursor="hand2")
        self._peindre(False)
        self.bind("<Enter>", lambda _e: self._peindre(True))
        self.bind("<Leave>", lambda _e: self._peindre(False))
        self.bind("<ButtonRelease-1>", self._clic)

    def _peindre(self, survol):
        fond, avant = self.PALETTES[self.variant]
        if survol:
            fond = {"accent": "#6e7cff", "primary": "#334263", "quiet": "#e3e6f0", "danger": "#f9dde2"}[self.variant]
        self.delete("all")
        self.create_polygon(*_round_points(1, 1, self.button_width-1, self.button_height-1, self.button_height/2),
                            smooth=True, splinesteps=16, fill=fond, outline="")
        self.create_text(self.button_width/2, self.button_height/2, text=self.label,
                         fill=avant, font=("Segoe UI Semibold", 9))

    def _clic(self, _event):
        if self.command:
            self.command()


class AssistantTelephone:
    def __init__(self, root: tk.Tk):
        self.root = root
        root.title("Ziskbit · Assistant téléphone")
        _iconer(root, "ziskbit-telephone.ico", "Ziskbit.Telephone")
        root.configure(bg=BG)
        root.geometry("720x760")
        root.minsize(430, 360)

        self.config_chargee = self._lire_config()
        self._images = []

        self._construire()

    # ---------- config ----------

    def _lire_config(self) -> dict:
        try:
            # utf-8-sig : telephone-disque.ps1 a longtemps ecrit le fichier
            # avec un BOM, qui fait echouer une lecture utf-8 stricte
            # (champs vides a chaque ouverture de l'assistant).
            return json.loads(FICHIER_CONFIG.read_text(encoding="utf-8-sig"))
        except (OSError, ValueError):
            return {}

    def _enregistrer(self):
        cfg = dict(self.config_chargee)
        cfg["ip"] = self.champ_ip.get().strip()
        cfg["port"] = self.champ_port.get().strip() or "8080"
        cfg["partage"] = self.champ_partage.get().strip()
        cfg["lecteur"] = self.champ_lecteur.get().strip() or "T:"
        if not cfg["ip"]:
            self._statut("Indique l'IP du téléphone (ex : 192.168.1.101).", erreur=True)
            return
        try:
            FICHIER_CONFIG.write_text(json.dumps(cfg, ensure_ascii=False, indent=2), encoding="utf-8")
            self._statut(f"Enregistré dans {FICHIER_CONFIG.name} ✓")
        except OSError as exc:
            self._statut("Enregistrement impossible : " + erreurs.court(exc), erreur=True)

    def _statut(self, message: str, erreur: bool = False):
        self.statut.configure(text=message, fg=DANGER if erreur else "#22a06b" if "✓" in message else MUTED)

    # ---------- interface ----------

    def _construire(self):
        parent = interface.volet_defilant(self.root)
        entete = RoundedPanel(parent)
        entete.pack(fill="x", padx=18, pady=(18, 8))
        tk.Label(entete.content, text="Assistant téléphone", bg=PANEL, fg=TEXT,
                 font=("Segoe UI Semibold", 17)).pack(anchor="w")
        tk.Label(entete.content, text="Installe les deux applications Android en scannant les QR codes, enregistre la connexion, puis connecte le lecteur. Ensuite tout est automatique.",
                 bg=PANEL, fg=MUTED, font=("Segoe UI", 9), wraplength=640, justify="left").pack(anchor="w", pady=(2, 0))

        self.panneau_qr = RoundedPanel(parent)
        self.panneau_qr.pack(fill="x", padx=18, pady=8)
        tk.Label(self.panneau_qr.content, text="1 · SUR TON TÉLÉPHONE — scanne avec l'appareil photo",
                 bg=PANEL, fg=MUTED, font=("Segoe UI Semibold", 9)).pack(anchor="w")
        ligne_qr = tk.Frame(self.panneau_qr.content, bg=PANEL)
        ligne_qr.pack(fill="x", pady=(8, 0))
        for nom, (titre, aide) in QR_PAR_DEFAUT.items():
            colonne = tk.Frame(ligne_qr, bg=PANEL)
            colonne.pack(side="left", padx=(0, 18))
            image = self._charger_qr(nom)
            if image is not None:
                tk.Label(colonne, image=image, bg=PANEL).pack()
                self._images.append(image)
            else:
                tk.Label(colonne, text="QR indisponible", bg=PANEL, fg=MUTED,
                         font=("Segoe UI", 9)).pack()
            tk.Label(colonne, text=titre, bg=PANEL, fg=TEXT,
                     font=("Segoe UI Semibold", 10)).pack()
            tk.Label(colonne, text=aide, bg=PANEL, fg=MUTED,
                     font=("Segoe UI", 8), wraplength=190, justify="left").pack()
        tk.Label(self.panneau_qr.content,
                 text="Pour WebDAV Server : démarre le serveur, note le port affiché (souvent 8080) et "
                      "recopie-le dans le champ « Port » ci-dessous. Partage la mémoire interne entière, "
                      "et désactive l'optimisation de batterie pour l'app (sinon elle s'arrête en veille).",
                 bg=PANEL, fg=MUTED, font=("Segoe UI", 8), wraplength=660, justify="left").pack(anchor="w", pady=(8, 0))

        panneau_cfg = RoundedPanel(parent)
        panneau_cfg.pack(fill="x", padx=18, pady=8)
        tk.Label(panneau_cfg.content, text="2 · CONNEXION PC — enregistrée dans telephone.json",
                 bg=PANEL, fg=MUTED, font=("Segoe UI Semibold", 9)).pack(anchor="w")
        lignes = tk.Frame(panneau_cfg.content, bg=PANEL)
        lignes.pack(fill="x", pady=(8, 0))
        cfg = self.config_chargee
        for libelle, cle, largeur in [("IP du téléphone", "ip", 16), ("Port", "port", 7),
                                      ("Partage", "partage", 12), ("Lecteur", "lecteur", 7)]:
            tk.Label(lignes, text=libelle, bg=PANEL, fg=MUTED, font=("Segoe UI", 9)).pack(side="left")
            champ = tk.Entry(lignes, width=largeur, font=("Segoe UI", 10), relief="flat",
                             highlightthickness=1, highlightbackground=LINE, highlightcolor=ACCENT)
            champ.insert(0, str(cfg.get(cle, {"ip": "", "port": "8080", "partage": "", "lecteur": "T:"}[cle])))
            champ.pack(side="left", padx=(6, 14))
            setattr(self, {"IP du téléphone": "champ_ip", "Port": "champ_port",
                           "Partage": "champ_partage", "Lecteur": "champ_lecteur"}[libelle], champ)
        actions = tk.Frame(panneau_cfg.content, bg=PANEL)
        actions.pack(anchor="w", pady=(10, 0))
        PillButton(actions, "Enregistrer", self._enregistrer, variant="primary").pack(side="left")
        PillButton(actions, "Tester la connexion", self.tester).pack(side="left", padx=(8, 0))
        PillButton(actions, "Connecter T: maintenant", self.connecter, variant="accent").pack(side="left", padx=(8, 0))
        PillButton(actions, "Ouvrir le guide", self.ouvrir_guide).pack(side="left", padx=(8, 0))
        self.statut = tk.Label(panneau_cfg.content, text=" ", bg=PANEL, fg=MUTED, font=("Segoe UI", 9))
        self.statut.pack(anchor="w", pady=(8, 0))

        panneau_dossiers = RoundedPanel(parent)
        panneau_dossiers.pack(fill="x", padx=18, pady=8)
        tk.Label(panneau_dossiers.content, text="3 · DOSSIERS À IMPORTER — directement depuis le téléphone (T:)",
                 bg=PANEL, fg=MUTED, font=("Segoe UI Semibold", 9)).pack(anchor="w")
        tk.Label(panneau_dossiers.content,
                 text="Aucune configuration sur le téléphone : tant que T: est connecté, les nouveaux fichiers "
                      "de ces dossiers sont copiés dans la Photothèque, sans doublon.",
                 bg=PANEL, fg=MUTED, font=("Segoe UI", 8), wraplength=660, justify="left").pack(anchor="w")
        self.liste_dossiers = tk.Listbox(panneau_dossiers.content, height=4, relief="flat",
                                         highlightthickness=1, highlightbackground=LINE,
                                         highlightcolor=ACCENT, font=("Segoe UI", 9),
                                         selectbackground=ACCENT, activestyle="none")
        self.liste_dossiers.pack(fill="x", pady=(8, 0))
        ligne_dossiers = tk.Frame(panneau_dossiers.content, bg=PANEL)
        ligne_dossiers.pack(fill="x", pady=(8, 0))
        self.champ_dossier = tk.Entry(ligne_dossiers, font=("Segoe UI", 10), relief="flat",
                                      highlightthickness=1, highlightbackground=LINE,
                                      highlightcolor=ACCENT)
        self.champ_dossier.insert(0, r"T:\Pictures\Screenshots")
        self.champ_dossier.pack(side="left", fill="x", expand=True)
        actions_dossiers = tk.Frame(panneau_dossiers.content, bg=PANEL)
        actions_dossiers.pack(anchor="w", pady=(8, 0))
        PillButton(actions_dossiers, "Parcourir…", self.parcourir_dossier).pack(side="left")
        PillButton(actions_dossiers, "Ajouter", self.ajouter_dossier, variant="primary").pack(side="left", padx=(8, 0))
        PillButton(actions_dossiers, "Retirer la sélection", self.retirer_dossier).pack(side="left", padx=(8, 0))
        PillButton(actions_dossiers, "Importer maintenant", self.importer_maintenant, variant="accent").pack(side="left", padx=(8, 0))
        self._rafraichir_dossiers()

        panneau_aide = RoundedPanel(parent)
        panneau_aide.pack(fill="x", padx=18, pady=(8, 18))
        tk.Label(panneau_aide.content, text="4 · ENSUITE, C'EST AUTOMATIQUE",
                 bg=PANEL, fg=MUTED, font=("Segoe UI Semibold", 9)).pack(anchor="w")
        tk.Label(panneau_aide.content,
                 text="Dès que le Lanceur tourne, le lecteur T: se reconnecte tout seul quand le téléphone "
                      "revient sur le Wi-Fi (ballon de notification), et les photos synchronisées par Syncthing "
                      "ainsi que les dossiers du panneau 3 sont importés dans la Photothèque sans que tu y touches.",
                 bg=PANEL, fg=TEXT, font=("Segoe UI", 9), wraplength=660, justify="left").pack(anchor="w", pady=(4, 0))

    def _charger_qr(self, nom: str):
        candidats = [
            Path(__file__).resolve().parent / "qr-apps" / nom,
            Path(__file__).resolve().parents[2] / "installateur" / "qr-apps" / nom,
            Path(r"C:\Ziskbit\qr-apps") / nom,
        ]
        for chemin in candidats:
            if chemin.is_file():
                try:
                    return tk.PhotoImage(file=str(chemin))
                except tk.TclError:
                    return None
        return None

    # ---------- actions ----------

    def tester(self):
        ip = self.champ_ip.get().strip()
        try:
            port = int(self.champ_port.get().strip() or "8080")
        except ValueError:
            self._statut("Port invalide (ex : 8080).", erreur=True)
            return
        if not ip:
            self._statut("Indique l'IP du téléphone d'abord.", erreur=True)
            return
        self._statut(f"Test de {ip}:{port} en cours…")

        def travail():
            try:
                with socket.create_connection((ip, port), timeout=2.0):
                    resultat = "Serveur joignable ✓ — clique « Connecter T: maintenant »."
                    erreur = False
            except OSError:
                resultat = f"Injoignable sur {ip}:{port} — serveur démarré sur le téléphone ? Même Wi-Fi ?"
                erreur = True
            self.root.after(0, lambda: self._statut(resultat, erreur=erreur))

        threading.Thread(target=travail, daemon=True).start()

    def connecter(self):
        if not SCRIPT_TELEPHONE.is_file():
            self._statut(f"telephone-disque.ps1 introuvable : {SCRIPT_TELEPHONE}", erreur=True)
            return
        self._enregistrer()
        subprocess.Popen(["powershell.exe", "-NoProfile", "-ExecutionPolicy", "Bypass",
                          "-File", str(SCRIPT_TELEPHONE), "-Action", "connecter"],
                         creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        self._statut("Connexion lancée — une fenêtre confirmera le montage de T:.")

    def ouvrir_guide(self):
        guide = Path(__file__).resolve().parent.parent / "docs" / "TUTORIELS.md"
        cible = guide if guide.is_file() else Path(__file__).resolve().parent.parent / "docs" / "TELEPHONE-SETUP.txt"
        try:
            subprocess.Popen(["notepad.exe", str(cible)])
        except OSError:
            self._statut(f"Guide introuvable : {cible}", erreur=True)

    # ---------- dossiers a importer ----------

    def _rafraichir_dossiers(self):
        self.liste_dossiers.delete(0, "end")
        self._chemins_sources = []
        try:
            import photos
            data = photos.lire_config_brute(FICHIER_PHOTOS)
        except Exception as exc:
            self._statut("photos.json illisible : " + erreurs.court(exc), erreur=True)
            return
        for source in data.get("sources", []):
            if isinstance(source, dict):
                chemin = str(source.get("path", ""))
                sub = str(source.get("subfolder", "")).strip()
                affiche = f"{chemin}   →   Photothèque\\{sub}" if sub else chemin
            else:
                chemin = str(source)
                affiche = chemin
            self._chemins_sources.append(chemin)
            self.liste_dossiers.insert("end", affiche)

    def parcourir_dossier(self):
        lecteur = self.champ_lecteur.get().strip().rstrip(":\\") or "T"
        try:
            chemin = filedialog.askdirectory(title="Choisir un dossier du téléphone",
                                             initialdir=f"{lecteur}:/")
        except Exception:
            chemin = ""
        if chemin:
            self.champ_dossier.delete(0, "end")
            self.champ_dossier.insert(0, chemin.replace("/", "\\"))

    def ajouter_dossier(self):
        chemin = self.champ_dossier.get().strip()
        if not chemin:
            self._statut("Indique un chemin (ex : T:\\Pictures\\Screenshots) ou clique « Parcourir… ».", erreur=True)
            return
        try:
            import photos
            message = photos.ajouter_source(chemin, Path(chemin.rstrip("\\/")).name, path=FICHIER_PHOTOS)
        except Exception as exc:
            self._statut("Ajout impossible : " + erreurs.court(exc), erreur=True)
            return
        self._rafraichir_dossiers()
        self._statut(message + (" ✓" if "ajouté" in message else ""))

    def retirer_dossier(self):
        selection = self.liste_dossiers.curselection()
        if not selection:
            self._statut("Sélectionne d'abord un dossier dans la liste.", erreur=True)
            return
        chemin = self._chemins_sources[selection[0]]
        try:
            import photos
            message = photos.retirer_source(chemin, path=FICHIER_PHOTOS)
        except Exception as exc:
            self._statut("Retrait impossible : " + erreurs.court(exc), erreur=True)
            return
        self._rafraichir_dossiers()
        self._statut(message + (" ✓" if "retiré" in message else ""))

    def importer_maintenant(self):
        if not SCRIPT_PHOTOS.is_file():
            self._statut(f"photos.vbs introuvable : {SCRIPT_PHOTOS}", erreur=True)
            return
        subprocess.Popen(["wscript.exe", str(SCRIPT_PHOTOS)],
                         creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        self._statut("Import lancé — l'album s'ouvrira s'il y a de nouvelles photos.")


def main():
    root = tk.Tk()
    AssistantTelephone(root)
    root.mainloop()


if __name__ == "__main__":
    main()
