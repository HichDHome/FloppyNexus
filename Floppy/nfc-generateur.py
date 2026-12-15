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

import json
import os
import re
import shlex
import socket
import sys
from datetime import datetime
from pathlib import Path

import tkinter as tk
from tkinter import filedialog, messagebox, ttk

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
    """Le contenu du launch.cfg, identique a ce qu'attend floppy-launcher.ps1."""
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
                           "(menu Floppy -> Serveur NFC) pour le creer.")
    actions = config.get("actions") if isinstance(config.get("actions"), dict) else {}
    actions[nom] = action
    config["actions"] = actions
    with NFC_CONFIG.open("w", encoding="utf-8") as fh:
        json.dump(config, fh, indent=2, ensure_ascii=False)


def ecrire_qr(texte: str, cible: Path) -> bool:
    """Ecrit un QR code PNG ; False si qrcode/Pillow manquent."""
    if qrcode is None or Image is None:
        return False
    image = qrcode.make(texte, error_correction=qrcode.constants.ERROR_CORRECT_M,
                        box_size=10, border=2)
    image.save(cible)
    return True


def log(message: str) -> None:
    try:
        with LOG_PATH.open("a", encoding="utf-8") as fh:
            fh.write(f"{datetime.now():%H:%M:%S}  {message}\n")
    except Exception:
        pass


# ---------------------------------------------------------------------
#  Interface
# ---------------------------------------------------------------------
class Generateur:
    def __init__(self):
        self.root = tk.Tk()
        self.root.title("Générateur de lancements - FloppyNexus")
        self.root.geometry("760x640")
        self.root.minsize(680, 560)

        self.nfc_cfg = lire_nfc_config()
        self.token = str(self.nfc_cfg.get("token", ""))
        self.port = int(self.nfc_cfg.get("port", 48721))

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

        tk.Label(self.root, text="Type de lancement", font=("Segoe UI", 10, "bold")
                 ).pack(anchor="w", padx=16)
        self.var_type = tk.StringVar(value="steam")
        boite = ttk.Combobox(self.root, textvariable=self.var_type, state="readonly",
                             values=[f"{t} — {LIBELLES[t]}" for t in TYPES], width=32)
        boite.current(0)
        boite.pack(anchor="w", padx=16, pady=(2, 6))
        boite.bind("<<ComboboxSelected>>", lambda _e: self._changer_type())

        cadre = tk.Frame(self.root)
        cadre.pack(fill="x", padx=16)
        self._construire_champs(cadre)

        tk.Label(self.root, text="Medias a produire", font=("Segoe UI", 10, "bold")
                 ).pack(anchor="w", padx=16, pady=(10, 0))
        medias = tk.Frame(self.root)
        medias.pack(anchor="w", padx=16, pady=2)
        self.var_cfg = tk.BooleanVar(value=True)
        self.var_nfc = tk.BooleanVar(value=True)
        self.var_qr = tk.BooleanVar(value=True)
        tk.Checkbutton(medias, text="Disquette (launch.cfg)", variable=self.var_cfg
                       ).pack(side="left", padx=(0, 12))
        tk.Checkbutton(medias, text="Tag NFC (URL)", variable=self.var_nfc
                       ).pack(side="left", padx=(0, 12))
        tk.Checkbutton(medias, text="QR code (PNG)", variable=self.var_qr
                       ).pack(side="left")

        ligne_ip = tk.Frame(self.root)
        ligne_ip.pack(fill="x", padx=16, pady=(10, 0))
        tk.Label(ligne_ip, text="IP du PC sur le reseau local").pack(side="left")
        self.champs["ip"] = tk.StringVar(value=ip_locale())
        tk.Entry(ligne_ip, textvariable=self.champs["ip"], width=16).pack(side="left", padx=8)
        tk.Label(ligne_ip, fg="#666",
                 text="Elle est dans l'URL des tags : donnez une IP fixe au PC (voir NFC-SETUP.txt)"
                 ).pack(side="left")

        if not self.token:
            tk.Label(self.root, fg="#b44f5d",
                     text="nfc.json introuvable : lance une fois le serveur NFC "
                          "(menu Floppy -> Serveur NFC) pour activer NFC et QR."
                     ).pack(anchor="w", padx=16, pady=(6, 0))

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

    def _construire_champs(self, parent):
        for t in TYPES:
            cadre = tk.Frame(parent)
            self.cadre_type[t] = cadre
            if t == "steam":
                self._champ(cadre, "AppID Steam", "appid", 16).pack(anchor="w", pady=2)
                tk.Label(cadre, fg="#666",
                         text="Le numero dans l'URL de la page Steam du jeu (ex. 39150)."
                         ).pack(anchor="w")
                self.var_page = tk.BooleanVar()
                tk.Checkbutton(cadre, text="Ouvrir la boutique si le jeu n'est pas installe",
                               variable=self.var_page).pack(anchor="w", pady=(2, 0))
            elif t == "xbox":
                self._champ(cadre, "Nom (recherche)", "name").pack(anchor="w", pady=2)
                self._champ(cadre, "AUMID (precis)", "aumid").pack(anchor="w", pady=2)
                self._champ(cadre, "ProductID Store", "productid", 16).pack(anchor="w", pady=2)
                tk.Label(cadre, fg="#666",
                         text="Le nom suffit la plupart du temps ; AUMID ou ProductID "
                              "pour un resultat exact."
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
        t = self.var_type.get().split(" ")[0]
        for cle, cadre in self.cadre_type.items():
            if cle == t:
                cadre.grid(row=0, column=0, sticky="w")
            else:
                cadre.grid_remove()

    # --- generation ---------------------------------------------------
    def generer(self):
        t = self.var_type.get().split(" ")[0]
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
                    raise RuntimeError("nfc.json introuvable : lance une fois le serveur NFC "
                                       "(menu Floppy -> Serveur NFC).")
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
        if (self.var_nfc.get() or self.var_qr.get()) and self.token:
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
    Generateur().run()
    return 0


if __name__ == "__main__":
    sys.exit(main())
