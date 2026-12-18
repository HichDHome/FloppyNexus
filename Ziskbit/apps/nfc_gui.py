# -*- coding: utf-8 -*-
"""Interface locale « Tags NFC & QR codes » de Ziskbit.

Remplace la page web des tags côté PC : chaque action de nfc.json est une
carte avec son QR code et ses boutons Renommer / Copier l'URL / Tester /
Supprimer. La page d'écriture, elle, reste une page web — le téléphone
doit pouvoir l'ouvrir (bouton dédié, serveur démarré au besoin).
"""

import importlib.util
import io
import os
import shutil
import socket
import subprocess
import sys
import threading
import time
import tkinter as tk
import webbrowser
from pathlib import Path
from tkinter import filedialog, messagebox, simpledialog, ttk

import erreurs
import interface

try:
    from PIL import Image, ImageTk
except Exception:
    Image = None
    ImageTk = None

try:
    import qrcode
except Exception:
    qrcode = None

BG = "#eff1f7"
PANEL = "#ffffff"
TEXT = "#202943"
MUTED = "#78829a"
ACCENT = "#5868f5"
DANGER = "#d65e7c"
LINE = "#e1e5ef"

# Bulles du volet : une bulle par action, jaquette grande et lisible
# (environ 4 fois l'ancienne vignette de 44x66).
LARGEUR_BULLE = 212
IMAGE_LARGEUR = 184
IMAGE_HAUTEUR = 276
IMAGE_VIDE = 140            # hauteur du cadre quand il n'y a pas d'image


def _round_points(x1, y1, x2, y2, radius):
    r = min(radius, (x2 - x1) / 2, (y2 - y1) / 2)
    return [x1+r,y1, x2-r,y1, x2-r/2,y1, x2,y1+r/2,
            x2,y1+r, x2,y2-r, x2,y2-r/2, x2-r/2,y2,
            x2-r,y2, x1+r,y2, x1+r/2,y1, x1,y2-r/2,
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


def charger_serveur():
    """Charge nfc-serveur.py comme module (nom de fichier avec tiret)."""
    spec = importlib.util.spec_from_file_location(
        "nfc_serveur", Path(__file__).with_name("nfc-serveur.py"))
    module = importlib.util.module_from_spec(spec)
    sys.modules["nfc_serveur"] = module
    spec.loader.exec_module(module)
    return module


def charger_biblio():
    """Charge nfc-biblio.py comme module (nom de fichier avec tiret)."""
    spec = importlib.util.spec_from_file_location(
        "nfc_biblio", Path(__file__).with_name("nfc-biblio.py"))
    module = importlib.util.module_from_spec(spec)
    sys.modules["nfc_biblio"] = module
    spec.loader.exec_module(module)
    return module


def port_ouvert(port: int) -> bool:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.settimeout(0.4)
        return s.connect_ex(("127.0.0.1", int(port))) == 0


def journaliser_volet(message: str) -> None:
    """Trace du volet dans %TEMP%\\nfc.log (meme journal que le serveur)."""
    try:
        chemin = Path(os.environ.get("TEMP", ".")) / "nfc.log"
        horodatage = time.strftime("%H:%M:%S")
        with chemin.open("a", encoding="utf-8") as fh:
            for ligne in str(message).splitlines():
                fh.write(f"{horodatage} [volet] {ligne}\n")
    except OSError:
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

    def __init__(self, parent, text, command, variant="quiet", width=None, height=36,
                 police=10):
        self.label, self.command, self.variant = text, command, variant
        self.police = police
        self.button_width = width or max(72, len(text) * 7 + 28)
        self.button_height = height
        parent_bg = parent.cget("background") if "background" in parent.keys() else BG
        super().__init__(parent, width=self.button_width, height=height, bg=parent_bg,
                         highlightthickness=0, bd=0, cursor="hand2")
        self._paint(False)
        self.bind("<Enter>", lambda _e: self._paint(True))
        self.bind("<Leave>", lambda _e: self._paint(False))
        self.bind("<Button-1>", lambda _e: self.command())

    def _paint(self, survol):
        fond, texte = self.PALETTES[self.variant]
        if survol:
            fond = "#4350d8" if self.variant == "accent" else "#e3e8f5"
        self.delete("all")
        w, h = self.button_width, self.button_height
        r = h / 2
        self.create_polygon(r,0, w-r,0, w-r/2,0, w,r/2, w,h-r/2, w-r/2,h,
                            r,h, r/2,h, 0,h-r/2, 0,r/2, 0,r/2, r/2,0,
                            smooth=True, fill=fond, outline="")
        self.create_text(w/2, h/2, text=self.label, fill=texte,
                         font=("Segoe UI", self.police, "bold"))


def copier_presse_papiers(texte: str, racine=None) -> tuple[bool, str]:
    """Copie du texte sans jamais bloquer l'interface.

    root.clipboard_append() peut attendre indefiniment quand une autre
    application (gestionnaire de presse-papiers, DAW...) garde le
    presse-papiers verrouille : la fenetre entiere se fige. L'API
    Windows echoue au contraire immediatement si le presse-papiers est
    occupe : on reessaie ~1 s puis on rend la main avec un message clair.
    """
    if os.name != "nt":
        try:
            racine.clipboard_clear()
            racine.clipboard_append(texte)
            return True, ""
        except Exception as exc:
            return False, erreurs.complet(exc, "Copie dans le presse-papiers")
    try:
        import ctypes
        user32 = ctypes.WinDLL("user32", use_last_error=True)
        kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
        # Types explicites : sans eux, les handles 64 bits sont tronques en
        # int 32 (access violation des la premiere copie sur Windows 64 bits).
        user32.OpenClipboard.argtypes = [ctypes.c_void_p]
        user32.SetClipboardData.argtypes = [ctypes.c_uint, ctypes.c_void_p]
        user32.SetClipboardData.restype = ctypes.c_void_p
        kernel32.GlobalAlloc.argtypes = [ctypes.c_uint, ctypes.c_size_t]
        kernel32.GlobalAlloc.restype = ctypes.c_void_p
        CF_UNICODETEXT = 13
        GMEM_FIXED = 0x0000
        brut = texte.encode("utf-16-le") + b"\x00\x00"
        for _essai in range(50):          # ~1 s au total
            if user32.OpenClipboard(None):
                try:
                    user32.EmptyClipboard()
                    pointeur = kernel32.GlobalAlloc(GMEM_FIXED, len(brut))
                    if not pointeur:
                        return False, ("Copie impossible : plus assez de mémoire "
                                       "pour le presse-papiers.")
                    ctypes.memmove(pointeur, brut, len(brut))
                    if not user32.SetClipboardData(CF_UNICODETEXT, pointeur):
                        kernel32.GlobalFree.argtypes = [ctypes.c_void_p]
                        kernel32.GlobalFree(pointeur)
                        return False, ("Copie impossible : le presse-papiers a refusé le texte "
                                       "(réessaie, puis redémarre le volet si ça persiste).")
                    return True, ""
                finally:
                    user32.CloseClipboard()
            time.sleep(0.02)
        return False, ("Presse-papiers occupé par une autre application : "
                       "ferme-la (ou réessaie dans un instant), la fenêtre reste utilisable.")
    except Exception as exc:
        return False, erreurs.complet(exc, "Copie dans le presse-papiers")


class TagsNfc:
    def __init__(self, root: tk.Tk):
        self.root = root
        root.title("Ziskbit · Tags NFC & QR codes")
        _iconer(root, "ziskbit-nfc.ico", "Ziskbit.Nfc")
        root.configure(bg=BG)
        root.geometry("1180x820")
        root.minsize(500, 420)

        # Toute erreur dans un callback Tk est journalisee et affichee
        # dans la barre de statut : une fenetre qui devient vide sans
        # explication ne doit plus jamais arriver.
        root.report_callback_exception = self._erreur_callback

        self.serveur = charger_serveur()
        self.qr_images: list = []
        self.port = int(self.serveur.CONFIG_PAR_DEFAUT.get("port", 48721))

        self._style()
        self._construire()
        self.rafraichir()

    def _erreur_callback(self, _exc, valeur, _trace):
        """Exception dans un callback Tk : trace dans nfc.log + statut."""
        try:
            import traceback
            journaliser_volet("Erreur dans l'interface :\n"
                              + "".join(traceback.format_exception(valeur)).strip())
        except Exception:
            pass
        self._statut(erreurs.complet(valeur, "Erreur d'interface"), erreur=True)


    def _style(self):
        style = ttk.Style(self.root)
        try:
            style.theme_use("clam")
        except tk.TclError:
            pass

    # --- construction -------------------------------------------------
    def _construire(self):
        parent = interface.volet_defilant(self.root)

        entete = RoundedPanel(parent, pad=16)
        entete.pack(fill="x", padx=18, pady=(18, 8))
        tk.Label(entete.content, text="Tags NFC & QR codes",
                 font=("Segoe UI", 15, "bold"), bg=PANEL, fg=TEXT).pack(anchor="w")
        tk.Label(entete.content,
                 text="Chaque action de nfc.json : écris-la dans un tag NFC ou imprime son QR code.",
                 font=("Segoe UI", 9), bg=PANEL, fg=MUTED).pack(anchor="w", pady=(2, 8))
        self.lbl_serveur = tk.Label(entete.content, font=("Segoe UI", 9, "bold"),
                                    bg=PANEL, fg=MUTED, anchor="w")
        self.lbl_serveur.pack(fill="x")
        lignes = tk.Frame(entete.content, bg=PANEL)
        lignes.pack(anchor="w", pady=(10, 0))
        PillButton(lignes, "Créer une action…", self.ouvrir_generateur,
                   variant="accent").pack(side="left", padx=(0, 8))
        PillButton(lignes, "Page d'écriture (téléphone)",
                   self.ouvrir_ecriture).pack(side="left", padx=(0, 8))
        PillButton(lignes, "Rafraîchir", self.rafraichir).pack(side="left")

        self.carte_actions = tk.Frame(parent, bg=BG)
        self.carte_actions.pack(fill="x", padx=18, pady=(0, 8))
        self.cadre_cartes = tk.Frame(self.carte_actions, bg=BG)
        self.cadre_cartes.pack(fill="x")
        # Disposition en bulles : recalculee quand la fenetre change de
        # largeur (debounce : un seul recalcul par rafale de Configure).
        self.cadre_cartes.bind("<Configure>", self._programmer_disposition)
        self.bulles: list[tk.Frame] = []
        self._disposition_prevue = None
        self._disposition_attente = None

        self.lbl_statut = tk.Label(parent, font=("Segoe UI", 9), bg=BG, fg=MUTED,
                                   anchor="w", justify="left")
        self.lbl_statut.pack(fill="x", padx=6, pady=(4, 2))

    def _statut(self, texte, erreur=False):
        self.lbl_statut.config(text=texte, fg=DANGER if erreur else MUTED)

    # --- donnees -------------------------------------------------------
    def config_actuelle(self) -> dict:
        config, _cree = self.serveur.charger_config()
        self.port = int(config.get("port", self.port))
        return config

    def rafraichir(self):
        try:
            config = self.config_actuelle()
            en_ligne = port_ouvert(self.port)
            self.lbl_serveur.config(
                text=(f"Serveur NFC : en ligne sur le port {self.port}" if en_ligne
                      else f"Serveur NFC : arrêté (port {self.port} — il démarre tout seul quand tu écris une puce)"),
                fg="#1e7a4c" if en_ligne else DANGER)
            for bulle in self.bulles:
                bulle.destroy()
            self.bulles.clear()
            self.qr_images.clear()
            self._disposition_prevue = None
            actions = config.get("actions") if isinstance(config.get("actions"), dict) else {}
            if not actions:
                tk.Label(self.cadre_cartes, text="Aucune action déclarée dans nfc.json.",
                         font=("Segoe UI", 10), bg=BG, fg=MUTED).grid(row=0, column=0,
                                                                      pady=12)
            for nom, action in actions.items():
                try:
                    self.bulles.append(self._bulle(nom, action, config))
                except Exception as exc:
                    # Une bulle defective ne doit jamais vider le volet.
                    journaliser_volet(f"Bulle '{nom}' : {erreurs.complet(exc, 'Affichage')}")
                    tk.Label(self.cadre_cartes,
                             text=f"« {nom} » non affichable (voir %TEMP%\\nfc.log).",
                             font=("Segoe UI", 9), bg=BG, fg=DANGER
                             ).grid(row=len(self.bulles), column=0, pady=2)
            self._disposer_bulles()
        except Exception as exc:
            self._statut(erreurs.complet(exc, "Lecture de nfc.json"), erreur=True)

    # --- disposition en bulles -----------------------------------------
    def _programmer_disposition(self, _event=None):
        if self._disposition_attente is None:
            self._disposition_attente = self.root.after(120, self._disposer_bulles)

    def _disposer_bulles(self):
        if self._disposition_attente is not None:
            self.root.after_cancel(self._disposition_attente)
            self._disposition_attente = None
        if not self.bulles:
            return
        try:
            largeur = self.cadre_cartes.winfo_width()
        except tk.TclError:
            return
        if largeur < LARGEUR_BULLE:
            return   # fenetre pas encore affichee : le Configure suivra
        colonnes = max(1, largeur // (LARGEUR_BULLE + 12))
        cle = (len(self.bulles), colonnes)
        if cle == self._disposition_prevue:
            return
        self._disposition_prevue = cle
        for colonne in range(colonnes):
            self.cadre_cartes.columnconfigure(colonne, weight=1)
        for i, bulle in enumerate(self.bulles):
            bulle.grid(row=i // colonnes, column=i % colonnes,
                       padx=6, pady=6, sticky="n")

    def _bulle(self, nom: str, action: dict, config: dict) -> tk.Frame:
        """Une bulle = un tag : grande jaquette, QR code, boutons."""
        bulle = tk.Frame(self.cadre_cartes, bg=PANEL, highlightthickness=1,
                         highlightbackground=LINE, bd=0)
        interieur = tk.Frame(bulle, bg=PANEL)
        interieur.pack(fill="x", padx=10, pady=10)

        # Grande jaquette (ou cadre neutre tant qu'il n'y en a pas).
        photo = self._photo_jaquette(nom)
        if photo is not None:
            tk.Label(interieur, image=photo, bg=PANEL).pack()
        else:
            cadre_vide = tk.Frame(interieur, bg="#f0f2f8",
                                  width=IMAGE_LARGEUR, height=IMAGE_VIDE)
            cadre_vide.pack()
            cadre_vide.pack_propagate(False)
            tk.Label(cadre_vide, text="Pas d'image\n(bouton Jaquette)",
                     font=("Segoe UI", 8), bg="#f0f2f8", fg=MUTED,
                     justify="center").place(relx=0.5, rely=0.5, anchor="center")

        type_action = str(action.get("type", "?")).lower()
        libelles = {"steam": "jeu Steam", "xbox": "Xbox / Store",
                    "url": "lien Playnite" if str(action.get("url", "")).startswith("playnite://")
                    else "lien web", "script": "programme"}
        tk.Label(interieur, text=nom, font=("Segoe UI", 11, "bold"),
                 bg=PANEL, fg=TEXT, wraplength=IMAGE_LARGEUR - 6,
                 justify="center").pack(pady=(8, 0))
        tk.Label(interieur, text=libelles.get(type_action, type_action),
                 font=("Segoe UI", 8), bg=PANEL, fg=MUTED).pack()

        ip = self.serveur.ip_serveur(config)
        url = f"http://{ip}:{self.port}/launch/{nom}?t={config.get('token', '')}"
        apercu = self._qr_photo(url)
        if apercu is not None:
            etiquette_qr = tk.Label(interieur, image=apercu, bg=PANEL, cursor="hand2")
            etiquette_qr.pack(pady=(8, 0))
            etiquette_qr.bind("<Button-1>",
                              lambda e, n=nom, u=url: self.imprimer_qr(n, u))

        boutons = tk.Frame(interieur, bg=PANEL)
        boutons.pack(fill="x", pady=(8, 0))
        for colonne in range(3):
            boutons.columnconfigure(colonne, weight=1)
        PillButton(boutons, "Tester", lambda n=nom: self.tester(n),
                   width=86, height=26, police=8).grid(row=0, column=0, columnspan=3,
                                                       sticky="ew", pady=(0, 3))
        PillButton(boutons, "Copier l'URL", lambda u=url: self.copier(u),
                   width=86, height=26, police=8).grid(row=1, column=0, columnspan=3,
                                                       sticky="ew", pady=(0, 3))
        PillButton(boutons, "Imprimer le QR", lambda n=nom, u=url: self.imprimer_qr(n, u),
                   width=86, height=26, police=8).grid(row=2, column=0, columnspan=3,
                                                       sticky="ew", pady=(0, 3))
        PillButton(boutons, "Renommer", lambda n=nom: self.renommer(n),
                   width=58, height=26, police=8).grid(row=3, column=0, sticky="ew")
        bouton_jaquette = PillButton(boutons, "Jaquette", lambda: None,
                                     width=58, height=26, police=8)
        bouton_jaquette.command = (lambda n=nom, a=action, b=bouton_jaquette:
                                   self.jaquette_menu(n, a, b))
        bouton_jaquette.grid(row=3, column=1, sticky="ew", padx=(2, 2))
        PillButton(boutons, "Supprimer", lambda n=nom: self.supprimer(n),
                   variant="danger", width=58, height=26, police=8
                   ).grid(row=3, column=2, sticky="ew")
        return bulle

    def imprimer_qr(self, nom: str, url: str):
        """Ouvre une page prete a imprimer : le QR en grand + le nom.

        Page HTML dans %TEMP% : le navigateur ouvre le dialogue
        d'impression tout seul (sinon Ctrl+P). Le QR est genere en
        haute resolution pour rester net sur le papier.
        """
        if qrcode is None:
            self._statut("Module qrcode manquant : pip install qrcode")
            return
        try:
            import base64
            import html as module_html
            import tempfile
            image = qrcode.make(url,
                                error_correction=qrcode.constants.ERROR_CORRECT_M,
                                box_size=10, border=4)
            tampon = io.BytesIO()
            image.save(tampon, "PNG")
            data_uri = ("data:image/png;base64,"
                        + base64.b64encode(tampon.getvalue()).decode("ascii"))
            nom_sure = module_html.escape(nom)
            url_sure = module_html.escape(url)
            page = f"""<!doctype html>
<html lang="fr"><head><meta charset="utf-8">
<title>Ziskbit — QR {nom_sure}</title>
<style>
  body {{ font-family: "Segoe UI", Arial, sans-serif; text-align: center;
         margin: 24px; }}
  img {{ width: 400px; height: 400px; image-rendering: pixelated; }}
  h1 {{ font-size: 24px; margin: 10px 0; }}
  p {{ color: #555; font-size: 13px; }}
  .noprint {{ display: none; }}
  @media screen {{ .noprint {{ display: block; color: #999; font-size: 12px; }} }}
</style></head>
<body onload="window.print()">
<h1>{nom_sure}</h1>
<img src="{data_uri}" alt="QR code de {nom_sure}">
<p>Scannez ce code avec la caméra du téléphone pour lancer « {nom_sure} ».</p>
<p style="font-size: 11px">{url_sure}</p>
<p class="noprint">Si le dialogue d'impression ne s'est pas ouvert,
appuyez sur Ctrl+P.</p>
</body></html>"""
            sans_risque = "".join(
                c if c.isalnum() or c in "._-" else "_" for c in nom) or "action"
            chemin = Path(tempfile.gettempdir()) / f"Ziskbit-QR-{sans_risque}.html"
            chemin.write_text(page, encoding="utf-8")
            os.startfile(str(chemin))
            self._statut(f"QR de « {nom} » prêt à imprimer "
                         "(le dialogue s'ouvre dans le navigateur).")
        except Exception as exc:
            self._statut(f"Impression du QR impossible : {exc}")

    def _qr_photo(self, url: str):
        if qrcode is None or ImageTk is None:
            return None
        try:
            # Taille dynamique : le QR remplit la largeur de la bulle,
            # avec des modules entiers (net, sans redimensionnement).
            qr = qrcode.QRCode(error_correction=qrcode.constants.ERROR_CORRECT_M,
                               border=2)
            qr.add_data(url)
            qr.make(fit=True)
            modules = qr.modules_count + 4        # bordure de 2 de chaque cote
            qr.box_size = max(2, IMAGE_LARGEUR // modules)
            image = qr.make_image(fill_color="black", back_color="white")
            if image.width > IMAGE_LARGEUR:
                # URL tres longue : on reste dans la largeur de la bulle
                image = image.resize((IMAGE_LARGEUR, image.height), Image.LANCZOS)
            photo = ImageTk.PhotoImage(image, master=self.root)
            self.qr_images.append(photo)
            return photo
        except Exception:
            return None

    # --- jaquettes ------------------------------------------------------
    def _dossier_disquettes(self) -> Path:
        return Path(self.serveur.DOSSIER) / "disquettes"

    def _photo_jaquette(self, nom: str):
        """Grande jaquette de la bulle, ou None si absente."""
        chemin = self.serveur.chemin_jaquette(nom)
        if chemin is None or Image is None or ImageTk is None:
            return None
        try:
            # Lecture en memoire + load() : un fichier a moitie ecrit par
            # une generation concurrente ne peut pas laisser une
            # PhotoImage morte dans la bulle.
            with Image.open(io.BytesIO(chemin.read_bytes())) as image:
                image.load()
                image.thumbnail((IMAGE_LARGEUR, IMAGE_HAUTEUR), Image.LANCZOS)
                photo = ImageTk.PhotoImage(image, master=self.root)
            self.qr_images.append(photo)
            return photo
        except Exception as exc:
            journaliser_volet(f"Image de '{nom}' illisible : {exc}")
            return None

    def _retirer_jaquettes(self, nom: str):
        """Supprime les fichiers jaquette existants (png et jpg)."""
        dossier = self._dossier_disquettes() / nom
        for fichier in ("jaquette.png", "jaquette.jpg"):
            (dossier / fichier).unlink(missing_ok=True)

    def jaquette_menu(self, nom: str, action: dict, bouton):
        menu = tk.Menu(self.root, tearoff=0)
        menu.add_command(label="Générer automatiquement",
                         command=lambda: self.jaquette_generer(nom, action))
        menu.add_command(label="Choisir une image…",
                         command=lambda: self.jaquette_choisir(nom))
        menu.add_separator()
        menu.add_command(label="Supprimer la jaquette",
                         command=lambda: self.jaquette_supprimer(nom))
        try:
            menu.tk_popup(bouton.winfo_rootx(),
                          bouton.winfo_rooty() + bouton.winfo_height())
        finally:
            menu.grab_release()

    def jaquette_generer(self, nom: str, action: dict):
        """Jaquette (jeux) ou pictogramme (programme, site web) en arriere-plan."""
        self._statut(f"Jaquette de « {nom} » : recherche en cours…")
        self.root.update_idletasks()
        resultat: dict = {}

        def travail():
            try:
                biblio = charger_biblio()
                self._retirer_jaquettes(nom)
                resultat["chemin"] = biblio.jaquette_action(nom, action)
            except Exception as exc:
                resultat["erreur"] = exc

        def surveiller():
            """Relit le resultat du thread : tout appel Tk reste ici,
            dans le thread de l'interface (after depuis un thread peut
            planter selon la version de Tcl)."""
            if "chemin" in resultat:
                self._apres_jaquette(nom, resultat["chemin"])
            elif "erreur" in resultat:
                journaliser_volet(f"Generation '{nom}' : {resultat['erreur']}")
                self._statut(erreurs.complet(resultat["erreur"],
                                             f"Jaquette de « {nom} »"), erreur=True)
            else:
                self.root.after(200, surveiller)

        threading.Thread(target=travail, daemon=True, name=f"jaquette-{nom}").start()
        self.root.after(200, surveiller)

    def _apres_jaquette(self, nom: str, chemin):
        if chemin is not None:
            self._statut(f"Jaquette de « {nom} » mise à jour (affichée aussi sur le téléphone).")
        else:
            self._statut(f"Pas de jaquette trouvée pour « {nom} » : essaie « Choisir une image… ».",
                         erreur=True)
        self.rafraichir()

    def jaquette_choisir(self, nom: str):
        fichier = filedialog.askopenfilename(
            parent=self.root, title=f"Jaquette pour « {nom} »",
            filetypes=[("Images", "*.png *.jpg *.jpeg *.webp *.bmp"),
                       ("Tous les fichiers", "*.*")])
        if not fichier:
            return
        dossier = self._dossier_disquettes() / nom
        try:
            dossier.mkdir(parents=True, exist_ok=True)
            self._retirer_jaquettes(nom)
            destination = dossier / "jaquette.png"
            if Image is not None:
                with Image.open(fichier) as image:
                    image.thumbnail((600, 900))
                    if image.mode not in ("RGB", "RGBA"):
                        image = image.convert("RGB")
                    image.save(destination)
            else:
                extension = Path(fichier).suffix.lower()
                destination = dossier / ("jaquette.png" if extension == ".png" else "jaquette.jpg")
                shutil.copyfile(fichier, destination)
        except Exception as exc:
            erreurs.afficher(self.root, "Jaquette", exc, f"Jaquette de « {nom} »")
            return
        self._statut(f"Jaquette de « {nom} » remplacée (affichée aussi sur le téléphone).")
        self.rafraichir()

    def jaquette_supprimer(self, nom: str):
        self._retirer_jaquettes(nom)
        self._statut(f"Jaquette de « {nom} » supprimée : la page du téléphone reste sans image.")
        self.rafraichir()


    # --- actions -------------------------------------------------------
    def renommer(self, nom: str):
        nouveau = simpledialog.askstring(
            "Renommer l'action", f"Nouveau nom pour « {nom} » :\n(minuscules, chiffres et tirets)",
            initialvalue=nom, parent=self.root)
        if not nouveau or nouveau.strip() == nom:
            return
        try:
            ok, message = self.serveur.renommer_action(nom, nouveau)
        except Exception as exc:
            erreurs.afficher(self.root, "Renommer l'action", exc, "Renommage")
            return
        if ok:
            self._statut(f"{message} (réécris la puce ou réimprime le QR.)")
            self.rafraichir()
        else:
            messagebox.showwarning("Renommer l'action", message, parent=self.root)

    def supprimer(self, nom: str):
        if not messagebox.askyesno(
                "Supprimer l'action",
                f"Supprimer « {nom} » ?\n\nLe tag NFC ou le QR code déjà écrits ne "
                "répondront plus, et le sous-dossier disquette correspondant est supprimé.",
                parent=self.root):
            return
        try:
            ok, message = self.serveur.supprimer_action(nom)
        except Exception as exc:
            erreurs.afficher(self.root, "Supprimer l'action", exc, "Suppression")
            return
        if ok:
            self._statut(message)
            self.rafraichir()
        else:
            messagebox.showwarning("Supprimer l'action", message, parent=self.root)

    def copier(self, url: str):
        ok, message = copier_presse_papiers(url, racine=self.root)
        if ok:
            self._statut("URL copiée : colle-la dans NFC Tools (Écrire > Ajouter un enregistrement > URL).")
        else:
            self._statut(message, erreur=True)

    def tester(self, nom: str):
        try:
            config = self.config_actuelle()
            ok, message = self.serveur.lancer_action(nom, config.get("actions") or {})
        except Exception as exc:
            erreurs.afficher(self.root, "Tester l'action", exc, f"Test de « {nom} »")
            return
        self._statut(message, erreur=not ok)

    def _demarrer_serveur_si_besoin(self):
        if port_ouvert(self.port):
            return True
        # Processus fusionné : transmet au superviseur s'il tourne déjà.
        script = Path(__file__).with_name("ziskbit-services.py")
        if not script.is_file():
            self._statut(f"ziskbit-services.py introuvable : {script}", erreur=True)
            return False
        subprocess.Popen([sys.executable, str(script), "nfc"], cwd=str(script.parent),
                         creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        self.root.update_idletasks()
        self.root.after(1200, self.rafraichir)
        return True

    def ouvrir_ecriture(self):
        try:
            config = self.config_actuelle()
            if not self._demarrer_serveur_si_besoin():
                return
            ip = self.serveur.ip_serveur(config)
            url = f"http://{ip}:{self.port}/ecriture?t={config.get('token', '')}"
            webbrowser.open(url)
            self._statut("Page d'écriture ouverte : ouvre-la sur le téléphone (même réseau), ou scanne le QR affiché.")
            self.rafraichir()
        except Exception as exc:
            erreurs.afficher(self.root, "Page d'écriture", exc, "Ouverture de la page d'écriture")

    def ouvrir_generateur(self):
        script = Path(__file__).with_name("nfc-generateur.py")
        if not script.is_file():
            self._statut(f"nfc-generateur.py introuvable : {script}", erreur=True)
            return
        subprocess.Popen([sys.executable, str(script)], cwd=str(script.parent),
                         creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))


def main():
    journaliser_volet("Volet Tags NFC ouvert")
    try:
        root = tk.Tk()
        TagsNfc(root)
        root.mainloop()
    except Exception as exc:
        # pythonw n'affiche rien : le plantage est trace dans nfc.log et
        # montre a l'utilisateur au lieu de laisser une fenetre vide.
        import traceback
        journaliser_volet("Plantage du volet :\n" + traceback.format_exc())
        try:
            erreurs.afficher(None, "Volet Tags NFC", exc, "Ouverture du volet")
        except Exception:
            pass
        raise


if __name__ == "__main__":
    main()
