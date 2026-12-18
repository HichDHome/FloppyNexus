#!/usr/bin/env python3
# =====================================================================
#  nfc-generateur.py : cree un lancement pour les trois medias a la fois
#
#  Une seule definition (jeu Steam, jeu Xbox, programme, URL...) et
#  l'outil produit, selon les cases cochees :
#    - Disquette : disquettes/<nom>/launch.cfg a copier sur une cle USB ;
#    - Tag NFC   : l'URL a ecrire dans un tag avec l'app NFC Tools ;
#    - QR code   : une image PNG imprimee, scannable a l'appareil photo.
#
#  Pour NFC et QR, l'action est aussi ajoutee a nfc.json : le serveur
#  NFC la relit a chaque requete, aucun redemarrage n'est necessaire.
#  Scanner le QR ou coller le NFC lance le jeu/programme sur le PC,
#  sans aucun cable.
#
#  Configuration lue : nfc.json (token et port du serveur NFC).
#  Journal : %TEMP%\nfc.log
# =====================================================================

from __future__ import annotations

import importlib.util
import json
import os
import re
import secrets
import shlex
import shutil
import socket
import subprocess
import sys
import threading
from datetime import datetime
from pathlib import Path

import tkinter as tk
from tkinter import filedialog, messagebox, ttk

try:
    import winreg
except ImportError:
    winreg = None

try:
    from PIL import Image, ImageTk
except Exception:
    Image = None
    ImageTk = None

try:
    import qrcode
except Exception:
    qrcode = None

DOSSIER = Path(__file__).resolve().parent
NFC_CONFIG = DOSSIER / "nfc.json"
MEDIAS_CONFIG = DOSSIER / "nfc-generateur.json"
LOG_PATH = Path(os.environ.get("TEMP", ".")) / "nfc-generateur.log"

TYPES = ("steam", "xbox", "exe", "url")

LIBELLES = {"steam": "Jeu Steam", "xbox": "Jeu Xbox / Microsoft Store",
            "exe": "Programme", "url": "Lien / protocole"}


# ---------------------------------------------------------------------
#  Utilitaires (fonctions pures, testables)
# ---------------------------------------------------------------------
def ip_locale() -> str:
    """IP du PC sur le reseau local (celle que le telephone doit joindre)."""
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        sock.connect(("8.8.8.8", 80))
        return sock.getsockname()[0]
    except Exception:
        return "127.0.0.1"
    finally:
        sock.close()


def nom_valide(nom: str) -> str:
    """Nom d'action utilisable dans une URL, un dossier et un tag."""
    propose = re.sub(r"[^a-z0-9\-]+", "-", nom.strip().lower()).strip("-")
    return propose


def lire_nfc_config() -> dict:
    """Lit nfc.json ; renvoie {} s'il n'existe pas encore."""
    if not NFC_CONFIG.exists():
        return {}
    try:
        with NFC_CONFIG.open("r", encoding="utf-8-sig") as fh:
            data = json.load(fh)
        return data if isinstance(data, dict) else {}
    except Exception:
        return {}


def url_action(ip: str, port: int, token: str, nom: str) -> str:
    return f"http://{ip}:{port}/launch/{nom}?t={token}"


def construire_launch_cfg(type_action: str, champs: dict) -> str:
    """Le contenu du launch.cfg, identique a ce qu'attend ziskbit-launcher.ps1."""
    lignes = ["# Genere par nfc-generateur.py le "
              f"{datetime.now():%d/%m/%Y %H:%M}", ""]
    if type_action == "steam":
        lignes += ["type=steam", f"appid={champs['appid']}"]
        if champs.get("page"):
            lignes.append("page=store")
    elif type_action == "xbox":
        lignes.append("type=xbox")
        if champs.get("aumid"):
            lignes.append(f"aumid={champs['aumid']}")
        if champs.get("productid"):
            lignes.append(f"productid={champs['productid']}")
        if champs.get("name"):
            lignes.append(f"name={champs['name']}")
    elif type_action == "url":
        lignes += ["type=url", f"url={champs['url']}"]
    else:  # exe
        lignes.append(f"path={champs['path']}")
        if champs.get("args"):
            lignes.append(f"args={champs['args']}")
    return "\r\n".join(lignes) + "\r\n"


def construire_action_nfc(type_action: str, champs: dict) -> dict:
    """L'entree a ajouter dans nfc.json pour le serveur NFC."""
    if type_action == "steam":
        return {"type": "steam", "appid": champs["appid"]}
    if type_action == "xbox":
        action: dict = {"type": "xbox"}
        for cle in ("aumid", "productid", "name"):
            if champs.get(cle):
                action[cle] = champs[cle]
        return action
    if type_action == "url":
        return {"type": "url", "url": champs["url"]}
    run = [champs["path"]]
    if champs.get("args"):
        try:
            run += shlex.split(champs["args"], posix=False)
        except ValueError:
            run.append(champs["args"])
    return {"type": "script", "run": run}


def ajouter_action_nfc(nom: str, action: dict) -> None:
    """Ajoute (ou remplace) l'action dans nfc.json."""
    config = lire_nfc_config()
    if not config:
        raise RuntimeError("nfc.json introuvable : lance une fois le serveur NFC "
                           "(menu Ziskbit -> Serveur NFC) pour le creer.")
    actions = config.get("actions") if isinstance(config.get("actions"), dict) else {}
    actions[nom] = action
    config["actions"] = actions
    with NFC_CONFIG.open("w", encoding="utf-8") as fh:
        json.dump(config, fh, indent=2, ensure_ascii=False)


def creer_nfc_config() -> dict:
    """Cree nfc.json avec les defauts du serveur et un token neuf.

    Evite le cercle vicieux : générer un QR ne devrait pas exiger d'avoir
    deja lance le serveur NFC une fois.
    """
    spec = importlib.util.spec_from_file_location("nfc_serveur", DOSSIER / "nfc-serveur.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    config = json.loads(json.dumps(module.CONFIG_PAR_DEFAUT))
    config["token"] = secrets.token_urlsafe(18)
    with NFC_CONFIG.open("w", encoding="utf-8") as fh:
        json.dump(config, fh, indent=2, ensure_ascii=False)
    log(f"nfc.json cree par le generateur : {NFC_CONFIG}")
    return config


def ecrire_qr(texte: str, cible: Path) -> bool:
    """Ecrit un QR code PNG ; False si qrcode/Pillow manquent."""
    if qrcode is None or Image is None:
        return False
    image = qrcode.make(texte, error_correction=qrcode.constants.ERROR_CORRECT_M,
                        box_size=10, border=2)
    image.save(cible)
    return True


# ---------------------------------------------------------------------
#  Enregistrement automatique d'une disquette (appele par le lanceur)
# ---------------------------------------------------------------------
def parser_launch_cfg(texte: str) -> dict:
    """Les cles d'un launch.cfg, meme regles que ziskbit-launcher.ps1."""
    champs: dict[str, str] = {}
    for ligne in texte.splitlines():
        m = re.match(r"^\s*(\w+)\s*=\s*(.+?)\s*$", ligne)
        if m:
            champs[m.group(1).lower()] = re.sub(r"\s+#.*$", "", m.group(2)).strip()
    return champs


def action_depuis_cfg(champs: dict, racine: str = "") -> dict | None:
    """L'action NFC equivalente a un launch.cfg ; None si type non gere."""
    t = (champs.get("type") or "exe").lower()
    if t == "steam" and champs.get("appid", "").isdigit():
        return {"type": "steam", "appid": champs["appid"]}
    if t == "xbox":
        action: dict = {"type": "xbox"}
        for cle in ("aumid", "productid", "name"):
            if champs.get(cle):
                action[cle] = champs[cle]
        return action
    if t == "url" and re.match(r"^[A-Za-z][A-Za-z0-9+.\-]*://", champs.get("url", "")):
        return {"type": "url", "url": champs["url"]}
    if t == "exe" and champs.get("path"):
        chemin = champs["path"].strip()
        if racine and not re.match(r"^[A-Za-z]:[\\/]", chemin) and not chemin.startswith("\\\\"):
            chemin = racine.rstrip("\\/") + "\\" + chemin.replace("/", "\\")
        run = [chemin]
        if champs.get("args"):
            try:
                run += shlex.split(champs["args"], posix=False)
            except ValueError:
                run.append(champs["args"])
        return {"type": "script", "run": run}
    return None


def enregistrer_disquette(nom: str, chemin_cfg: Path, racine: str = "", ip: str = "") -> int:
    """Conserve le launch.cfg d'une nouvelle disquette et cree son tag NFC + QR.

    Appele sans interface par ziskbit-launcher.ps1 quand une cle USB presente
    un launch.cfg encore inconnu (option --enregistrer-disquette). La page
    « Ecriture des tags » du serveur NFC liste automatiquement la nouvelle
    action, avec son QR code.
    """
    nom = nom_valide(nom)
    if not nom:
        log("Disquette : nom vide, enregistrement annule")
        return 2
    if not Path(chemin_cfg).is_file():
        log(f"Disquette '{nom}' : launch.cfg introuvable : {chemin_cfg}")
        return 2
    dossier = DOSSIER / "disquettes" / nom
    dossier.mkdir(parents=True, exist_ok=True)
    cfg_cible = dossier / "launch.cfg"
    shutil.copyfile(chemin_cfg, cfg_cible)

    champs = parser_launch_cfg(cfg_cible.read_text(encoding="utf-8-sig", errors="replace"))
    action = action_depuis_cfg(champs, racine)
    if action is None:
        log(f"Disquette '{nom}' conservee dans {cfg_cible} ; "
            "type de launch.cfg non gere pour NFC/QR (copie seule).")
        return 0
    if not NFC_CONFIG.exists():
        creer_nfc_config()
    ajouter_action_nfc(nom, action)
    config = lire_nfc_config()
    url = url_action(ip or ip_locale(), int(config.get("port", 48721)),
                     str(config.get("token", "")), nom)
    qr = dossier / f"qr-{nom}.png"
    if ecrire_qr(url, qr):
        log(f"Disquette '{nom}' enregistree : launch.cfg + action NFC + {qr.name}")
    else:
        log(f"Disquette '{nom}' enregistree : launch.cfg + action NFC "
            "(QR indisponible : python -m pip install qrcode pillow)")
    return 0


def log(message: str) -> None:
    try:
        with LOG_PATH.open("a", encoding="utf-8") as fh:
            fh.write(f"{datetime.now():%H:%M:%S}  {message}\n")
    except Exception:
        pass


# ---------------------------------------------------------------------
#  Parcours des jeux Steam et des applis Xbox/Store installees
# ---------------------------------------------------------------------
def parse_appmanifest(texte: str) -> tuple[str, str] | None:
    """Lit un appmanifest_*.acf : renvoie (appid, nom) ou None."""
    appid = re.search(r'"appid"\s+"(\d+)"', texte)
    nom = re.search(r'"name"\s+"([^"]+)"', texte)
    if not appid or not nom:
        return None
    return appid.group(1), nom.group(1)


def parse_bibliotheques_steam(texte: str) -> list[str]:
    """Lit libraryfolders.vdf : renvoie la liste des dossiers de jeux."""
    chemins = []
    for brut in re.findall(r'"path"\s+"([^"]+)"', texte):
        chemins.append(brut.replace("\\\\", "\\"))
    return chemins


def dossier_steam() -> Path | None:
    """Dossier d'installation de Steam, lu dans le registre Windows."""
    if winreg is None:
        return None
    for cle in (r"Software\Valve\Steam", r"SOFTWARE\WOW6432Node\Valve\Steam"):
        try:
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER if "Software\\Valve" in cle else winreg.HKEY_LOCAL_MACHINE, cle) as k:
                valeur, _type = winreg.QueryValueEx(k, "SteamPath")
                return Path(valeur)
        except OSError:
            continue
    return None


def jeux_steam() -> list[tuple[str, str]]:
    """Jeux Steam installes, tous dossiers de bibliotheque confondus.

    Renvoie [(nom du jeu, appid)] trie par nom, meme convention que
    applis_store() : le premier element est ce qu'on affiche dans la liste.
    """
    base = dossier_steam()
    if base is None:
        return []
    manifestes = [base / "steamapps"]
    fichier_biblio = base / "steamapps" / "libraryfolders.vdf"
    try:
        for chemin in parse_bibliotheques_steam(fichier_biblio.read_text(encoding="utf-8", errors="ignore")):
            manifestes.append(Path(chemin) / "steamapps")
    except OSError:
        pass

    jeux: dict[str, str] = {}
    for dossier in manifestes:
        if not dossier.is_dir():
            continue
        for fichier in sorted(dossier.glob("appmanifest_*.acf")):
            try:
                lu = parse_appmanifest(fichier.read_text(encoding="utf-8", errors="ignore"))
            except OSError:
                continue
            if lu:
                jeux.setdefault(lu[0], lu[1])
    return sorted(((nom, appid) for appid, nom in jeux.items()),
                  key=lambda couple: couple[0].casefold())


def applis_store() -> list[tuple[str, str]]:
    """Applis Xbox / Microsoft Store installees : [(nom, AUMID)] via Get-StartApps."""
    if os.name != "nt":
        return []
    commande = ("[Console]::OutputEncoding=[System.Text.Encoding]::UTF8; "
                "Get-StartApps | Where-Object { $_.AppID -like '*!*' } | "
                "Sort-Object Name | ConvertTo-Json -Compress")
    try:
        resultat = subprocess.run(
            ["powershell", "-NoProfile", "-Command", commande],
            capture_output=True, text=True, encoding="utf-8", timeout=30,
            creationflags=subprocess.CREATE_NO_WINDOW if hasattr(subprocess, "CREATE_NO_WINDOW") else 0)
    except (OSError, subprocess.TimeoutExpired) as exc:
        log(f"Get-StartApps impossible : {exc}")
        return []
    try:
        donnees = json.loads(resultat.stdout)
    except json.JSONDecodeError:
        return []
    if isinstance(donnees, dict):
        donnees = [donnees]
    liste = []
    for appli in donnees:
        nom = str(appli.get("Name", "")).strip()
        aumid = str(appli.get("AppID", "")).strip()
        if nom and "!" in aumid:
            liste.append((nom, aumid))
    return liste


# ---------------------------------------------------------------------
#  Memoire des medias coches (nfc-generateur.json)
# ---------------------------------------------------------------------
def charger_medias() -> dict:
    if not MEDIAS_CONFIG.exists():
        return {}
    try:
        with MEDIAS_CONFIG.open("r", encoding="utf-8-sig") as fh:
            data = json.load(fh)
        return data if isinstance(data, dict) else {}
    except Exception:
        return {}


def sauver_medias(medias: dict) -> None:
    try:
        with MEDIAS_CONFIG.open("w", encoding="utf-8") as fh:
            json.dump(medias, fh, indent=2, ensure_ascii=False)
    except Exception as exc:
        log(f"Sauvegarde des medias impossible : {exc}")


# ---------------------------------------------------------------------
#  Interface
# ---------------------------------------------------------------------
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


class Generateur:
    def __init__(self):
        self.root = tk.Tk()
        self.root.title("Générateur de lancements - Ziskbit")
        _iconer(self.root, "ziskbit-nfc.ico", "Ziskbit.Generateur")
        self.root.geometry("760x640")
        self.root.minsize(680, 560)

        self.nfc_cfg = lire_nfc_config()
        self.token = str(self.nfc_cfg.get("token", ""))
        self.port = int(self.nfc_cfg.get("port", 48721))
        self.medias = charger_medias()

        self.champs: dict[str, tk.StringVar] = {}
        self.cadre_type: dict[str, tk.Frame] = {}

        self._construire()
        self._changer_type()

    # --- construction -------------------------------------------------
    def _construire(self):
        haut = tk.Frame(self.root)
        haut.pack(fill="x", padx=16, pady=(14, 4))

        tk.Label(haut, text="Nom de l'action", font=("Segoe UI", 10, "bold")).pack(anchor="w")
        self.champs["nom"] = tk.StringVar()
        entree_nom = tk.Entry(haut, textvariable=self.champs["nom"], font=("Segoe UI", 11))
        entree_nom.pack(fill="x", pady=(2, 8))
        tk.Label(haut, text="Lettres minuscules, chiffres et tirets "
                            "(utilise dans l'URL, le dossier et le tag).",
                 fg="#666").pack(anchor="w")

        tk.Label(self.root, text="Qu'est-ce qu'on lance ?", font=("Segoe UI", 10, "bold")
                 ).pack(anchor="w", padx=16, pady=(8, 0))
        type_sauve = str(self.medias.get("type", "steam"))
        self.var_type = tk.StringVar(value=type_sauve if type_sauve in TYPES else "steam")
        rang_types = tk.Frame(self.root)
        rang_types.pack(anchor="w", padx=16, pady=(2, 6))
        for t in TYPES:
            tk.Radiobutton(rang_types, text=LIBELLES[t], value=t, variable=self.var_type,
                           command=self._changer_type).pack(side="left", padx=(0, 14))

        rang_choix = tk.Frame(self.root)
        rang_choix.pack(anchor="w", padx=16)
        tk.Button(rang_choix, text="Choisir un jeu dans les bibliotheques…",
                  font=("Segoe UI", 10, "bold"),
                  command=self._choisir_bibliotheques).pack(side="left")
        tk.Button(rang_choix, text="Actualiser la bibliotheque",
                  command=self._actualiser_biblio).pack(side="left", padx=(8, 0))
        tk.Label(rang_choix, fg="#666",
                 text="(Steam possedes + famille, Xbox, Epic, GOG, Amazon… via Playnite)"
                 ).pack(side="left", padx=(8, 0))
        self.label_choix = tk.Label(self.root, fg="#317a72", justify="left", anchor="w")
        self.label_choix.pack(fill="x", padx=16)

        cadre = tk.Frame(self.root)
        cadre.pack(fill="x", padx=16)
        self._construire_champs(cadre)

        tk.Label(self.root, text="Launchers a produire", font=("Segoe UI", 10, "bold")
                 ).pack(anchor="w", padx=16, pady=(10, 0))
        medias = tk.Frame(self.root)
        medias.pack(anchor="w", padx=16, pady=2)
        saved = self.medias.get("medias", {})
        self.var_cfg = tk.BooleanVar(value=bool(saved.get("cfg", True)))
        self.var_nfc = tk.BooleanVar(value=bool(saved.get("nfc", True)))
        self.var_qr = tk.BooleanVar(value=bool(saved.get("qr", True)))
        tk.Checkbutton(medias, text="Launcher disquette (launch.cfg)", variable=self.var_cfg
                       ).pack(side="left", padx=(0, 12))
        tk.Checkbutton(medias, text="Launcher NFC (URL)", variable=self.var_nfc
                       ).pack(side="left", padx=(0, 12))
        tk.Checkbutton(medias, text="Launcher QR code (PNG)", variable=self.var_qr
                       ).pack(side="left")

        ligne_ip = tk.Frame(self.root)
        ligne_ip.pack(fill="x", padx=16, pady=(10, 0))
        tk.Label(ligne_ip, text="IP du PC sur le reseau local").pack(side="left")
        self.champs["ip"] = tk.StringVar(value=str(self.medias.get("ip") or ip_locale()))
        tk.Entry(ligne_ip, textvariable=self.champs["ip"], width=16).pack(side="left", padx=8)
        tk.Label(ligne_ip, fg="#666",
                 text="Elle est dans l'URL des tags : donnez une IP fixe au PC (voir NFC-SETUP.txt)"
                 ).pack(side="left")

        if not self.token:
            self.avertissement_nfc = tk.Label(
                self.root, fg="#b44f5d", justify="left",
                text="nfc.json introuvable : il sera cree automatiquement a la "
                     "generation (ou lance une fois le serveur NFC, menu Ziskbit).")
            self.avertissement_nfc.pack(anchor="w", padx=16, pady=(6, 0))
        else:
            self.avertissement_nfc = None

        tk.Button(self.root, text="Générer", font=("Segoe UI", 11, "bold"),
                  command=self.generer, bg="#317a72", fg="white",
                  activebackground="#3f9a90", activeforeground="white",
                  padx=22, pady=4).pack(pady=12)

        self.resultat = tk.Text(self.root, height=14, font=("Consolas", 9),
                                bg="#1f1f1f", fg="#d5d5d5")
        self.resultat.pack(fill="both", expand=True, padx=16, pady=(0, 14))

    def _champ(self, parent, libelle, cle, largeur=52, bouton=False):
        ligne = tk.Frame(parent)
        tk.Label(ligne, text=libelle, width=16, anchor="w").pack(side="left")
        self.champs[cle] = tk.StringVar()
        tk.Entry(ligne, textvariable=self.champs[cle], width=largeur).pack(side="left", padx=4)
        if bouton:
            tk.Button(ligne, text="Parcourir…",
                      command=lambda: self._parcourir(cle)).pack(side="left")
        return ligne

    def _parcourir(self, cle):
        chemin = filedialog.askopenfilename(parent=self.root)
        if chemin:
            self.champs[cle].set(chemin)

    # --- selecteurs d'applications installees -------------------------
    def _choisir_dans_liste(self, titre, entrees: list[tuple[str, str]]) -> tuple[str, str] | None:
        """Fenetre de choix avec recherche ; renvoie l'entree choisie ou None."""
        if not entrees:
            messagebox.showinfo(titre, "Aucune entree trouvee sur ce PC.", parent=self.root)
            return None
        fenetre = tk.Toplevel(self.root)
        fenetre.title(titre)
        fenetre.geometry("520x420")
        fenetre.transient(self.root)

        ligne = tk.Frame(fenetre)
        ligne.pack(fill="x", padx=10, pady=(10, 4))
        tk.Label(ligne, text="Recherche :").pack(side="left")
        recherche = tk.StringVar()
        tk.Entry(ligne, textvariable=recherche).pack(side="left", fill="x", expand=True, padx=6)

        cadre = tk.Frame(fenetre)
        cadre.pack(fill="both", expand=True, padx=10)
        ascenseur = tk.Scrollbar(cadre)
        ascenseur.pack(side="right", fill="y")
        liste = tk.Listbox(cadre, yscrollcommand=ascenseur.set, font=("Segoe UI", 10))
        liste.pack(side="left", fill="both", expand=True)
        ascenseur.config(command=liste.yview)

        def rafraichir(*_args):
            filtre = recherche.get().casefold()
            liste.delete(0, "end")
            for nom, _valeur in entrees:
                if filtre in nom.casefold():
                    liste.insert("end", nom)

        recherche.trace_add("write", rafraichir)
        rafraichir()

        choix: list[tuple[str, str] | None] = [None]

        def valider(_event=None):
            selection = liste.curselection()
            if selection:
                nom = liste.get(selection[0])
                choix[0] = next((e for e in entrees if e[0] == nom), None)
            fenetre.destroy()

        liste.bind("<Double-Button-1>", valider)
        liste.bind("<Return>", valider)
        tk.Button(fenetre, text="Choisir", command=valider).pack(pady=8)
        fenetre.grab_set()
        fenetre.wait_window()
        return choix[0]

    def _choisir_jeu_steam(self):
        self.root.config(cursor="watch")
        self.root.update()
        try:
            jeu = self._choisir_dans_liste("Jeux Steam installes", jeux_steam())
        finally:
            self.root.config(cursor="")
        if jeu:
            nom_jeu, appid = jeu
            self.champs["appid"].set(appid)
            self._remplir_nom_si_vide(nom_jeu)

    def _choisir_appli_store(self):
        self.root.config(cursor="watch")
        self.root.update()
        try:
            appli = self._choisir_dans_liste("Applis Xbox / Store installees", applis_store())
        finally:
            self.root.config(cursor="")
        if appli:
            self.champs["name"].set(appli[0])
            self.champs["aumid"].set(appli[1])
            self._remplir_nom_si_vide(appli[0])

    def _remplir_nom_si_vide(self, nom: str):
        """Met a jour 'Nom de l'action' avec le nom du jeu choisi.

        On ecrase si le champ est vide OU s'il porte encore le nom pose par
        un choix precedent : sinon, enchainer deux launchers ecraserait le
        premier (le 2e partirait sous le nom du 1er). Un nom saisi a la
        main n'est jamais touche.
        """
        propose = nom_valide(nom)
        actuel = self.champs["nom"].get().strip()
        if not actuel or actuel == getattr(self, "_nom_auto", ""):
            self.champs["nom"].set(propose)
            self._nom_auto = propose

    # --- bibliotheques de jeux (Steam, famille, Playnite) --------------
    def _module_biblio(self):
        spec = importlib.util.spec_from_file_location("nfc_biblio", DOSSIER / "nfc-biblio.py")
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        return module

    def _actualiser_biblio(self, parent=None):
        """Relance tous les scans et affiche un resume clair."""
        biblio = self._module_biblio()
        self.root.config(cursor="watch")
        self.root.update()
        try:
            resume, problemes = biblio.actualiser()
        except Exception as exc:
            import erreurs
            erreurs.afficher(parent or self.root, "Actualisation de la bibliotheque",
                             exc, "Le scan des bibliotheques a echoue.")
            return None
        finally:
            self.root.config(cursor="")
        message = resume or "Aucune bibliotheque trouvee."
        if problemes:
            message += "\n\nA noter :\n" + "\n".join("- " + p for p in problemes)
        messagebox.showinfo("Bibliotheques actualisees", message, parent=self.root)
        return resume

    def _configurer_steam(self):
        biblio = self._module_biblio()
        config = biblio.lire_config_steam()
        fenetre = tk.Toplevel(self.root)
        fenetre.title("Ziskbit · Configuration Steam")
        _iconer(fenetre, "ziskbit-nfc.ico", "Ziskbit.ConfigSteam")
        fenetre.transient(self.root)
        fenetre.grab_set()
        cad = tk.Frame(fenetre, padx=14, pady=10)
        cad.pack(fill="both", expand=True)

        tk.Label(cad, justify="left", text=(
            "1) Cree une cle API gratuite sur steamcommunity.com/dev/apikey\n"
            "(connecte-toi a Steam, remplis le petit formulaire, copie la cle).\n"
            "2) Le SteamID est detecte automatiquement, sinon colle-le.\n"
            "Les deux sont enregistres dans nfc.json, sur ce PC uniquement."
        )).grid(row=0, column=0, columnspan=2, sticky="w", pady=(0, 8))

        tk.Label(cad, text="Cle API Steam").grid(row=1, column=0, sticky="w")
        var_cle = tk.StringVar(value=config.get("steam_api_key", ""))
        tk.Entry(cad, textvariable=var_cle, width=44, show="*").grid(row=1, column=1, sticky="w")

        tk.Label(cad, text="SteamID (17 chiffres)").grid(row=2, column=0, sticky="w")
        rang_id = tk.Frame(cad)
        rang_id.grid(row=2, column=1, sticky="w")
        var_id = tk.StringVar(value=config.get("steam_id", ""))
        tk.Entry(rang_id, textvariable=var_id, width=24).pack(side="left")

        def detecter():
            id_trouve = biblio.steamid_detecte()
            if id_trouve:
                var_id.set(id_trouve)
            else:
                messagebox.showinfo("SteamID",
                                    "SteamID introuvable sur ce PC : ouvre Steam une fois,\n"
                                    "ou colle ton identifiant depuis ta page Steam.", parent=fenetre)
        tk.Button(rang_id, text="Detecter", command=detecter).pack(side="left", padx=(6, 0))

        tk.Label(cad, fg="#666", justify="left", text=(
            "\nOptionnel — famille Steam et nombre de licences :\n"
            "colle la valeur du cookie steamLoginSecure de ton navigateur\n"
            "(F12 -> Application -> Cookies -> steamcommunity.com).\n"
            "Attention : ce jeton vaut connexion a ton compte ; il est garde\n"
            "en local et a recoller quand Steam l'invalide."
        )).grid(row=3, column=0, columnspan=2, sticky="w", pady=(6, 0))
        tk.Label(cad, text="Jeton de session").grid(row=4, column=0, sticky="w")
        var_jeton = tk.StringVar(value=config.get("steam_session_token", ""))
        tk.Entry(cad, textvariable=var_jeton, width=44, show="*").grid(row=4, column=1, sticky="w")

        def enregistrer():
            biblio.sauver_config_steam({
                "steam_api_key": var_cle.get().strip(),
                "steam_id": var_id.get().strip(),
                "steam_session_token": var_jeton.get().strip(),
            })
            fenetre.destroy()
        tk.Button(cad, text="Enregistrer", command=enregistrer).grid(row=5, column=1, sticky="e", pady=(10, 0))
        fenetre.wait_window()

    def _choisir_bibliotheques(self):
        """Dialogue de choix fusionne : Steam possedes, famille, Playnite."""
        biblio = self._module_biblio()
        cache = biblio.lire_cache()
        if not cache or not biblio.cache_frais(cache):
            horodatage = cache.get("horodatage", "jamais")
            if messagebox.askyesno(
                    "Bibliotheques",
                    "La bibliotheque n'a pas ete actualisee recemment (derniere : "
                    f"{horodatage}).\nLa scanner maintenant ? (compte Steam + Playnite)",
                    parent=self.root):
                if self._actualiser_biblio() is None:
                    return
                cache = biblio.lire_cache()
        entrees = biblio.jeux_pour_choix()
        if not entrees:
            messagebox.showinfo(
                "Bibliotheques",
                "Aucune bibliotheque a parcourir pour l'instant :\n"
                "- configure Steam (bouton « Configurer Steam »), et/ou\n"
                "- lance Playnite une fois pour qu'il connaisse tes jeux,\n"
                "puis clique « Actualiser la bibliotheque ».", parent=self.root)
            return

        fenetre = tk.Toplevel(self.root)
        fenetre.title("Ziskbit · Choisir un jeu")
        _iconer(fenetre, "ziskbit-nfc.ico", "Ziskbit.ChoixJeu")
        fenetre.geometry("620x500")
        fenetre.transient(self.root)

        licences = cache.get("licences")
        suffixe_licences = (f" — {licences} licences Steam sur le compte" if licences else "")
        var_entete = tk.StringVar(value=f"{len(entrees)} jeux de tes bibliotheques{suffixe_licences}")
        tk.Label(fenetre, textvariable=var_entete, fg="#317a72").pack(anchor="w", padx=10, pady=(10, 0))

        ligne = tk.Frame(fenetre)
        ligne.pack(fill="x", padx=10, pady=(6, 0))
        tk.Label(ligne, text="Plateforme :").pack(side="left")

        # Filtre par plateforme : toujours ouvert sur « Toutes ». Une
        # pre-selection sur le type en cours cachait les autres bibliotheques
        # (impossible d'enchainer deux jeux de plateformes differentes).
        compte_sources: dict[str, int] = {}
        for e in entrees:
            compte_sources[e["source"]] = compte_sources.get(e["source"], 0) + 1
        options = ["Toutes"] + [f"{s} ({n})" for s, n
                                in sorted(compte_sources.items(), key=lambda kv: -kv[1])]
        var_source = tk.StringVar(value="Toutes")
        ttk.Combobox(ligne, textvariable=var_source, values=options,
                     state="readonly", width=22).pack(side="left", padx=(6, 12))
        var_installees = tk.BooleanVar()
        case_installees = tk.Checkbutton(ligne, text="Installes seulement",
                                         variable=var_installees)
        case_installees.pack(side="left")

        ligne2 = tk.Frame(fenetre)
        ligne2.pack(fill="x", padx=10, pady=(6, 4))
        tk.Label(ligne2, text="Recherche :").pack(side="left")
        recherche = tk.StringVar()
        entree = tk.Entry(ligne2, textvariable=recherche)
        entree.pack(side="left", fill="x", expand=True, padx=6)

        cadre = tk.Frame(fenetre)
        cadre.pack(fill="both", expand=True, padx=10)
        ascenseur = tk.Scrollbar(cadre)
        ascenseur.pack(side="right", fill="y")
        liste = tk.Listbox(cadre, yscrollcommand=ascenseur.set, font=("Segoe UI", 10))
        liste.pack(side="left", fill="both", expand=True)
        ascenseur.config(command=liste.yview)
        tk.Label(fenetre, fg="#666",
                 text="Double-clic (ou Entrée) : remplit le nom, le type et l'identifiant de l'action."
                 ).pack(anchor="w", padx=10)

        def libelle(e: dict) -> str:
            extraits = [e["source"]]
            if e.get("installe"):
                extraits.append("installe")
            if e.get("pegi"):
                extraits.append(e["pegi"])
            return f"{e['nom']}   —   " + " · ".join(extraits)

        def rafraichir(*_args):
            filtre = recherche.get().casefold()
            source = var_source.get()
            source_nom = source.rsplit(" (", 1)[0] if source != "Toutes" else None
            liste.delete(0, "end")
            for e in entrees:
                if source_nom and e["source"] != source_nom:
                    continue
                if var_installees.get() and not e.get("installe"):
                    continue
                if filtre in e["nom"].casefold():
                    liste.insert("end", libelle(e))
            n = liste.size()
            var_entete.set(f"{n} jeu{'x' if n > 1 else ''} affiche{'s' if n > 1 else ''}"
                           f" sur {len(entrees)}{suffixe_licences}")

        choix: list[dict | None] = [None]

        def valider(_event=None):
            selection = liste.curselection()
            if selection:
                affiche = liste.get(selection[0])
                for e in entrees:
                    if libelle(e) == affiche:
                        choix[0] = e
                        break
            fenetre.destroy()

        recherche.trace_add("write", rafraichir)
        var_source.trace_add("write", rafraichir)
        case_installees.config(command=rafraichir)
        rafraichir()
        liste.bind("<Double-Button-1>", valider)
        liste.bind("<Return>", valider)
        tk.Button(fenetre, text="Choisir", command=valider).pack(pady=8)
        entree.focus_set()
        fenetre.grab_set()
        fenetre.wait_window()

        if choix[0]:
            self._appliquer_choix(choix[0])

    def _appliquer_choix(self, e: dict):
        """Remplit le formulaire selon la source du jeu choisi."""
        self.var_type.set(e["type_action"])
        self._changer_type()
        classe: dict = {}
        if e["type_action"] == "steam":
            self.champs["appid"].set(e.get("appid", ""))
            try:
                biblio = self._module_biblio()
                cache = biblio.lire_cache()
                classe = biblio.classification_steam(e.get("appid", ""), cache)
                if classe:
                    biblio.sauver_cache(cache)
            except Exception:
                classe = {}
        elif e["type_action"] == "xbox":
            self.champs["aumid"].set(e.get("aumid", ""))
            self.champs["name"].set(e["nom"])
        else:
            self.champs["url"].set(e.get("url", ""))
        self._remplir_nom_si_vide(e["nom"])

        details = [e["nom"], e["source"]]
        if e.get("pegi"):
            details.append(e["pegi"])
        if classe.get("descripteurs"):
            details.append("contenu : " + classe["descripteurs"])
        self.label_choix.config(text="  ·  ".join(details))

    def _construire_champs(self, parent):
        for t in TYPES:
            cadre = tk.Frame(parent)
            self.cadre_type[t] = cadre
            if t == "steam":
                self._champ(cadre, "AppID Steam", "appid", 16).pack(anchor="w", pady=2)
                rang_steam = tk.Frame(cadre)
                rang_steam.pack(anchor="w")
                tk.Button(rang_steam, text="Jeux Steam installes…",
                          command=self._choisir_jeu_steam).pack(side="left")
                tk.Button(rang_steam, text="Configurer Steam…",
                          command=self._configurer_steam).pack(side="left", padx=(8, 0))
                tk.Label(cadre, fg="#666", justify="left",
                         text="Rempli par le choix de jeu ci-dessus, ou colle le numero\n"
                              "de l'URL de la page Steam du jeu (ex. 39150)."
                         ).pack(anchor="w", pady=(2, 0))
                self.var_page = tk.BooleanVar()
                tk.Checkbutton(cadre, text="Ouvrir la boutique si le jeu n'est pas installe",
                               variable=self.var_page).pack(anchor="w", pady=(2, 0))
            elif t == "xbox":
                self._champ(cadre, "Nom (recherche)", "name").pack(anchor="w", pady=2)
                self._champ(cadre, "AUMID (precis)", "aumid").pack(anchor="w", pady=2)
                self._champ(cadre, "ProductID Store", "productid", 16).pack(anchor="w", pady=2)
                tk.Button(cadre, text="Parcourir les applis installees…",
                          command=self._choisir_appli_store).pack(anchor="w", pady=(0, 2))
                tk.Label(cadre, fg="#666",
                         text="Le nom suffit la plupart du temps ; la liste des applis "
                              "installees remplit le nom et l'AUMID."
                         ).pack(anchor="w")
            elif t == "exe":
                self._champ(cadre, "Chemin du programme", "path", 46, bouton=True
                            ).pack(anchor="w", pady=2)
                self._champ(cadre, "Arguments", "args", 46).pack(anchor="w", pady=2)
            elif t == "url":
                self._champ(cadre, "URL / protocole", "url", 46).pack(anchor="w", pady=2)
                tk.Label(cadre, fg="#666",
                         text="Ex. zaap://app/games/game/dofus/dofus3?launch ou https://..."
                         ).pack(anchor="w")

    def _changer_type(self):
        t = self.var_type.get()
        for cle, cadre in self.cadre_type.items():
            if cle == t:
                cadre.grid(row=0, column=0, sticky="w")
            else:
                cadre.grid_remove()

    # --- generation ---------------------------------------------------
    def generer(self):
        t = self.var_type.get()
        nom = nom_valide(self.champs["nom"].get())
        if not nom:
            messagebox.showwarning("Générateur", "Donne un nom a l'action.", parent=self.root)
            return

        champs = {cle: var.get().strip() for cle, var in self.champs.items()}
        champs["page"] = bool(getattr(self, "var_page", tk.BooleanVar()).get())
        erreurs = self._valider(t, champs)
        if erreurs:
            messagebox.showwarning("Générateur", "\n".join(erreurs), parent=self.root)
            return

        lignes: list[str] = []
        try:
            if self.var_cfg.get():
                dossier = DOSSIER / "disquettes" / nom
                dossier.mkdir(parents=True, exist_ok=True)
                cfg = dossier / "launch.cfg"
                cfg.write_text(construire_launch_cfg(t, champs), encoding="utf-8")
                lignes.append(f"[Disquette] {cfg}")
                lignes.append("           Copie le dossier sur une cle USB pour en faire une disquette.")
            if self.var_nfc.get() or self.var_qr.get():
                if not self.token:
                    config_creee = creer_nfc_config()
                    self.token = str(config_creee["token"])
                    self.port = int(config_creee.get("port", 48721))
                    if getattr(self, "avertissement_nfc", None) is not None:
                        self.avertissement_nfc.destroy()
                        self.avertissement_nfc = None
                    lignes.append("[nfc.json]  cree automatiquement avec un nouveau token")
                action = construire_action_nfc(t, champs)
                ajouter_action_nfc(nom, action)
                url = url_action(champs["ip"], self.port, self.token, nom)
                lignes.append(f"[nfc.json]  action '{nom}' ajoutee (serveur NFC : rien a redemarrer)")
            if self.var_nfc.get():
                lignes.append("[Tag NFC]   URL a ecrire avec l'app NFC Tools :")
                lignes.append(f"            {url}")
            if self.var_qr.get():
                dossier = DOSSIER / "disquettes" / nom
                dossier.mkdir(parents=True, exist_ok=True)
                qr = dossier / f"qr-{nom}.png"
                if ecrire_qr(url, qr):
                    lignes.append(f"[QR code]   {qr}")
                    lignes.append("           Imprime-le : un scan avec l'appareil photo lance l'action.")
                    self._apercu(qr)
                else:
                    lignes.append("[QR code]   indisponible : python -m pip install qrcode pillow")
        except Exception as exc:
            log(f"ERREUR : {exc}")
            messagebox.showerror("Générateur", str(exc), parent=self.root)
            return

        lignes.append("")
        lignes.append("Test : sur le telephone, scanne le QR ou colle le NFC ;")
        lignes.append("le jeu ou le programme doit se lancer sur le PC.")
        self.resultat.delete("1.0", "end")
        self.resultat.insert("1.0", "\n".join(lignes))
        sauver_medias({
            "medias": {"cfg": self.var_cfg.get(), "nfc": self.var_nfc.get(), "qr": self.var_qr.get()},
            "type": t, "ip": champs.get("ip", ""),
        })
        # Jaquette du jeu pour la page du telephone : telechargement en
        # arriere-plan (Steam, sinon recherche par nom), sans jamais
        # bloquer l'interface ni la generation.
        if (t == "steam"
                or (t == "url" and str(champs.get("url", "")).startswith("playnite://"))
                or t == "xbox"):
            nom_jeu = self.champs["nom"].get().strip()
            appid = str(champs.get("appid", "") or "")
            type_genere = t

            def _jaquette():
                try:
                    self._module_biblio().telecharger_jaquette(
                        nom, nom_jeu=nom_jeu, appid=appid)
                except Exception as exc:
                    log(f"Jaquette '{nom}' impossible : {exc}")

            threading.Thread(target=_jaquette, daemon=True,
                             name=f"jaquette-{type_genere}").start()
        log(f"Genere '{nom}' ({t}) : cfg={self.var_cfg.get()} nfc={self.var_nfc.get()} qr={self.var_qr.get()}")

    def _valider(self, t: str, champs: dict) -> list[str]:
        erreurs = []
        if t == "steam" and not champs.get("appid", "").isdigit():
            erreurs.append("L'AppID Steam doit contenir uniquement des chiffres.")
        if t == "xbox" and not any(champs.get(c) for c in ("name", "aumid", "productid")):
            erreurs.append("Pour un jeu Xbox : remplis au moins le nom, l'AUMID ou le ProductID.")
        if t == "exe" and not champs.get("path"):
            erreurs.append("Indique le chemin du programme.")
        if t == "url" and not re.match(r"^[A-Za-z][A-Za-z0-9+.\-]*://", champs.get("url", "")):
            erreurs.append("L'URL doit commencer par un protocole (https://, zaap://...).")
        if self.var_nfc.get() or self.var_qr.get():
            if not re.match(r"^\d{1,3}(\.\d{1,3}){3}$", champs.get("ip", "")):
                erreurs.append("L'IP du PC n'a pas l'air valide (ex. 192.168.1.XXX).")
        return erreurs

    def _apercu(self, qr_path: Path):
        if ImageTk is None:
            return
        fenetre = tk.Toplevel(self.root)
        fenetre.title("QR code")
        image = Image.open(qr_path)
        image.thumbnail((320, 320))
        photo = ImageTk.PhotoImage(image, master=fenetre)
        tk.Label(fenetre, image=photo, bg="white").pack(padx=12, pady=12)
        fenetre.image_ref = photo

    def run(self):
        self.root.mainloop()


def main() -> int:
    if "--enregistrer-disquette" in sys.argv:
        # Mode sans interface, appele par ziskbit-launcher.ps1 a l'insertion
        # d'une cle USB portant un launch.cfg encore inconnu.
        import argparse
        parser = argparse.ArgumentParser(
            description="Enregistre une nouvelle disquette : copie du launch.cfg + action NFC + QR code.")
        parser.add_argument("--enregistrer-disquette", dest="nom", required=True,
                            help="Nom de la disquette (dossier dans disquettes/)")
        parser.add_argument("--cfg", required=True, help="Chemin du launch.cfg sur la cle USB")
        parser.add_argument("--racine", default="",
                            help="Racine de la cle USB (resout un path= relatif)")
        parser.add_argument("--ip", default="", help="IP du PC pour l'URL des tags")
        args = parser.parse_args()
        try:
            return enregistrer_disquette(args.nom, Path(args.cfg), args.racine, args.ip)
        except Exception as exc:
            log(f"ERREUR enregistrement disquette : {exc}")
            return 1

    try:
        Generateur().run()
    except Exception:
        # pythonw n'affiche rien : sans ce journal, une erreur au demarrage
        # donne juste l'impression qu'un clic n'a fait aucun effet.
        import traceback
        erreur = traceback.format_exc()
        log("ERREUR au demarrage :\n" + erreur)
        try:
            racine = tk.Tk()
            racine.withdraw()
            messagebox.showerror("Générateur de lancements",
                                 "Le générateur n'a pas pu s'ouvrir :\n\n" + erreur[-1200:])
        except Exception:
            pass
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
