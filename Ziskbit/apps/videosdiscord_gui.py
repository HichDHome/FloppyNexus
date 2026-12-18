#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# =====================================================================
#  videosdiscord_gui.py : envoie automatiquement les vidéos du
#  téléphone dans un salon Discord, via un webhook.
#
#  Un seul écran :
#    - champ Webhook (l'URL à créer dans Discord, voir le guide) ;
#    - bouton Démarrer / Arrêter la surveillance du dossier ;
#    - liste des vidéos (envoyées, en attente, trop lourdes).
#
#  Le dossier est alimenté par l'import photos (Syncthing) : chaque
#  nouvelle vidéo y est copiée par photos.py (champ videos_export).
#  Les vidéos trop lourdes pour Discord sont compressées avec ffmpeg.
#  La clé du webhook est un secret : config dans %LOCALAPPDATA%\Ziskbit.
# =====================================================================

from __future__ import annotations

import hashlib
import json
import os
import shutil
import subprocess
import sys
import threading
import time
import tkinter as tk
import urllib.request
import urllib.error
import uuid
from pathlib import Path

import erreurs

BG = "#eff1f7"
PANEL = "#ffffff"
TEXT = "#202943"
MUTED = "#78829a"
ACCENT = "#5868f5"
ACCENT_FONCE = "#4353d8"
DANGER = "#d65e7c"
DANGER_FONCE = "#b94a68"
VERT = "#3f9d6d"
LINE = "#e1e5ef"

MIME = {".mp4": "video/mp4", ".webm": "video/webm", ".mov": "video/quicktime",
        ".mkv": "video/x-matroska", ".avi": "video/x-msvideo", ".m4v": "video/x-m4v",
        ".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".png": "image/png"}

DOSSIER_CONFIG = Path(os.environ.get("LOCALAPPDATA", str(Path.home()))) / "Ziskbit"
FICHIER_CONFIG = DOSSIER_CONFIG / "videosdiscord.json"
FICHIER_ENVOIS = DOSSIER_CONFIG / "videosdiscord-envoyes.json"

CONFIG_DEFAUT = {
    # URL du webhook (secret) : Discord -> salon -> Intégrations -> Webhooks
    "webhook": "",
    "dossier": r"\\SERVEUR\P\Captures\vidéo smartphone",
    "limite_mo": 10,          # taille max d'un envoi Discord (compte gratuit)
    "intervalle_s": 60,       # fréquence de surveillance du dossier
    "compresser": True,       # compresser avec ffmpeg si la vidéo dépasse la limite
}

FFMPEG_CANDIDATS = ("ffmpeg.exe", r"C:\Ziskbit\apps\ffmpeg.exe")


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


def lire_config() -> dict:
    data = dict(CONFIG_DEFAUT)
    if FICHIER_CONFIG.exists():
        try:
            with FICHIER_CONFIG.open("r", encoding="utf-8-sig") as fh:
                utilisateur = json.load(fh)
            if isinstance(utilisateur, dict):
                data.update(utilisateur)
        except (OSError, ValueError):
            pass
    return data


def sauver_config(data: dict) -> None:
    FICHIER_CONFIG.parent.mkdir(parents=True, exist_ok=True)
    with FICHIER_CONFIG.open("w", encoding="utf-8") as fh:
        json.dump(data, fh, indent=2, ensure_ascii=False)
        fh.write("\n")


def lire_envois() -> dict:
    if FICHIER_ENVOIS.exists():
        try:
            with FICHIER_ENVOIS.open("r", encoding="utf-8") as fh:
                data = json.load(fh)
            if isinstance(data, dict):
                return data
        except (OSError, ValueError):
            pass
    return {}


def sauver_envois(envois: dict) -> None:
    FICHIER_ENVOIS.parent.mkdir(parents=True, exist_ok=True)
    with FICHIER_ENVOIS.open("w", encoding="utf-8") as fh:
        json.dump(envois, fh, indent=2, ensure_ascii=False)
        fh.write("\n")


def sha256_fichier(chemin: Path, taille_bloc: int = 1024 * 1024) -> str:
    h = hashlib.sha256()
    with chemin.open("rb") as fh:
        for bloc in iter(lambda: fh.read(taille_bloc), b""):
            h.update(bloc)
    return h.hexdigest()


def trouver_ffmpeg() -> str | None:
    trouve = shutil.which("ffmpeg")
    if trouve:
        return trouve
    for candidat in FFMPEG_CANDIDATS:
        if Path(candidat).is_file():
            return candidat
    liens = Path(os.environ.get("LOCALAPPDATA", "")) / "Microsoft" / "WinGet" / "Links" / "ffmpeg.exe"
    return str(liens) if liens.is_file() else None


def compresser(ffmpeg: str, chemin: Path, limite_octets: int) -> Path | None:
    """Compresse la vidéo (H.264 720p) jusqu'à passer sous la limite.
    Essaie plusieurs qualités ; retourne None si impossible."""
    for crf in (26, 30, 34):
        sortie = chemin.with_name(chemin.stem + f"_discord_crf{crf}.mp4")
        try:
            subprocess.run(
                [ffmpeg, "-y", "-i", str(chemin), "-vcodec", "libx264",
                 "-crf", str(crf), "-preset", "fast",
                 "-vf", "scale=-2:'min(720,ih)'",
                 "-acodec", "aac", "-b:a", "96k", "-movflags", "+faststart",
                 str(sortie)],
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
                timeout=1800, check=True,
                stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        except (OSError, subprocess.SubprocessError):
            if sortie.exists():
                sortie.unlink(missing_ok=True)
            continue
        if sortie.is_file() and sortie.stat().st_size <= limite_octets:
            return sortie
        sortie.unlink(missing_ok=True)
    return None


def envoyer_webhook(url: str, chemin: Path, note: str = "") -> None:
    """Envoie le fichier au webhook Discord (multipart, urllib standard)."""
    frontiere = "----Ziskbit" + uuid.uuid4().hex
    nom = chemin.name
    mime = MIME.get(chemin.suffix.lower(), "application/octet-stream")
    payload = json.dumps({"content": note}) if note else ""
    parties = []
    if payload:
        parties.append(
            f"--{frontiere}\r\n"
            'Content-Disposition: form-data; name="payload_json"\r\n'
            "Content-Type: application/json\r\n\r\n"
            f"{payload}\r\n")
    parties.append(
        f"--{frontiere}\r\n"
        f'Content-Disposition: form-data; name="files[0]"; filename="{nom}"\r\n'
        f"Content-Type: {mime}\r\n\r\n")
    avant = "".join(parties).encode("utf-8")
    apres = f"\r\n--{frontiere}--\r\n".encode("utf-8")
    corps = avant + chemin.read_bytes() + apres
    requete = urllib.request.Request(
        url, data=corps, method="POST",
        headers={"Content-Type": f"multipart/form-data; boundary={frontiere}",
                 "Content-Length": str(len(corps))})
    with urllib.request.urlopen(requete, timeout=600) as reponse:
        if reponse.status != 200:
            raise RuntimeError(f"Discord a répondu {reponse.status}")


class Surveillance:
    """Boucle de fond : surveille le dossier et envoie les nouvelles vidéos."""

    def __init__(self, config: dict, callback):
        self.config = config
        self.callback = callback  # callback(str, erreur=False) -> None
        self.arret = threading.Event()
        self.thread = threading.Thread(target=self._boucle, daemon=True)
        self.envois = lire_envois()

    def demarrer(self):
        self.thread.start()

    def arreter(self):
        self.arret.set()

    def _boucle(self):
        intervalle = max(15, int(self.config.get("intervalle_s", 60)))
        premiere = True
        while not self.arret.is_set():
            try:
                self._passage(premiere)
            except Exception as exc:
                self.callback("Surveillance : " + erreurs.court(exc), erreur=True)
            premiere = False
            if self.arret.wait(intervalle):
                return

    def _passage(self, premiere: bool):
        dossier = Path(self.config.get("dossier", ""))
        if not str(dossier) or not dossier.is_dir():
            self.callback(f"Dossier inaccessible : {dossier}", erreur=True)
            return
        webhook = str(self.config.get("webhook", "")).strip()
        if not webhook.startswith("http"):
            self.callback("Webhook manquant : colle l'URL créée dans Discord.", erreur=True)
            return
        limite = int(self.config.get("limite_mo", 10)) * 1000 * 1000
        nouveaux = [f for f in sorted(dossier.iterdir())
                    if f.is_file() and f.suffix.lower() in MIME
                    and sha256_fichier(f) not in self.envois]
        if not nouveaux:
            return
        ffmpeg = trouver_ffmpeg() if self.config.get("compresser", True) else None
        for fichier in nouveaux:
            if self.arret.is_set():
                return
            self._envoyer_un(fichier, webhook, limite, ffmpeg)
        sauver_envois(self.envois)

    def _envoyer_un(self, fichier: Path, webhook: str, limite: int, ffmpeg):
        taille = fichier.stat().st_size
        a_envoyer = fichier
        note = ""
        if taille > limite:
            if ffmpeg:
                self.callback(f"Compression de {fichier.name}…")
                a_envoyer = compresser(ffmpeg, fichier, limite)
                if a_envoyer is None:
                    self.envois[sha256_fichier(fichier)] = {
                        "nom": fichier.name, "etat": "trop_lourd", "date": time.strftime("%Y-%m-%d %H:%M")}
                    self.callback(f"{fichier.name} reste trop lourde même compressée : ignorée.", erreur=True)
                    return
                note = f"(compressée depuis {taille // 1000000} Mo)"
            else:
                self.envois[sha256_fichier(fichier)] = {
                    "nom": fichier.name, "etat": "trop_lourd", "date": time.strftime("%Y-%m-%d %H:%M")}
                self.callback(f"{fichier.name} dépasse {limite // 1000000} Mo et ffmpeg est absent : ignorée. "
                              "Installe ffmpeg (winget install Gyan.FFmpeg) puis relance.", erreur=True)
                return
        self.callback(f"Envoi de {a_envoyer.name}…")
        envoyer_webhook(webhook, a_envoyer, note)
        self.envois[sha256_fichier(fichier)] = {
            "nom": fichier.name, "etat": "envoyee", "date": time.strftime("%Y-%m-%d %H:%M"),
            "taille": fichier.stat().st_size}
        if a_envoyer != fichier:
            a_envoyer.unlink(missing_ok=True)  # supprime la copie compressée
        try:
            import notifications
            notifications.notifier("Ziskbit — Vidéos Discord",
                                   f"{fichier.name} envoyée dans Discord.", service="videosdiscord")
        except Exception:
            pass
        self.callback(f"{fichier.name} envoyée ✓")


class VideosDiscord:
    def __init__(self, root: tk.Tk):
        self.root = root
        self.surveillance = None

        root.title("Ziskbit · Vidéos Discord")
        root.configure(bg=BG)
        root.geometry("580x480")
        root.minsize(540, 430)
        _iconer(root, "ziskbit-video.ico", "Ziskbit.VideosDiscord")
        root.protocol("WM_DELETE_WINDOW", self.fermer)

        cadre = tk.Frame(root, bg=PANEL, bd=0, highlightthickness=1,
                         highlightbackground=LINE)
        cadre.pack(fill="both", expand=True, padx=14, pady=14)

        tk.Label(cadre, text="Vidéos du téléphone dans Discord", bg=PANEL,
                 fg=TEXT, font=("Segoe UI", 14, "bold")).pack(anchor="w", padx=18, pady=(16, 2))
        tk.Label(cadre, text="Chaque nouvelle vidéo du dossier est envoyée toute seule dans ton salon Discord.",
                 bg=PANEL, fg=MUTED, font=("Segoe UI", 9)).pack(anchor="w", padx=18)

        # --- Ligne statut + bouton -------------------------------------
        ligne = tk.Frame(cadre, bg=PANEL)
        ligne.pack(fill="x", padx=18, pady=(12, 4))
        self.point = tk.Canvas(ligne, width=12, height=12, bg=PANEL, highlightthickness=0)
        self.point.pack(side="left")
        self.point.rond = self.point.create_oval(2, 2, 10, 10, fill="#c3c9d6", outline="")
        self.statut = tk.Label(ligne, text="Surveillance arrêtée", bg=PANEL, fg=MUTED,
                               font=("Segoe UI", 10, "bold"))
        self.statut.pack(side="left", padx=6)
        self.bouton = tk.Button(ligne, text="Démarrer la surveillance", command=self.basculer,
                                bg=ACCENT, fg="white", activebackground=ACCENT_FONCE,
                                activeforeground="white", relief="flat", cursor="hand2",
                                font=("Segoe UI", 10, "bold"), padx=14, pady=4)
        self.bouton.pack(side="right")

        # --- Webhook ----------------------------------------------------
        bloc = tk.Frame(cadre, bg=PANEL)
        bloc.pack(fill="x", padx=18, pady=(6, 2))
        tk.Label(bloc, text="Webhook Discord", bg=PANEL, fg=MUTED,
                 font=("Segoe UI", 8, "bold")).pack(anchor="w")
        self.champ_webhook = tk.Entry(bloc, show="•", bg=BG, fg=TEXT, relief="flat",
                                      font=("Consolas", 9))
        self.champ_webhook.pack(fill="x", ipady=5)

        # --- Dossier ----------------------------------------------------
        ligne_dossier = tk.Frame(cadre, bg=PANEL)
        ligne_dossier.pack(fill="x", padx=18, pady=(8, 2))
        tk.Label(ligne_dossier, text="Dossier surveillé", bg=PANEL, fg=MUTED,
                 font=("Segoe UI", 8, "bold")).pack(anchor="w")
        self.champ_dossier = tk.Entry(ligne_dossier, bg=BG, fg=TEXT, relief="flat",
                                      font=("Consolas", 9))
        self.champ_dossier.pack(side="left", fill="x", expand=True, ipady=5)
        tk.Button(ligne_dossier, text="Ouvrir", command=self.ouvrir_dossier,
                  bg=BG, fg=TEXT, relief="flat", cursor="hand2",
                  font=("Segoe UI", 9), padx=10).pack(side="left", padx=(6, 0))

        # --- Liste ------------------------------------------------------
        tk.Label(cadre, text="Vidéos du dossier", bg=PANEL, fg=MUTED,
                 font=("Segoe UI", 8, "bold")).pack(anchor="w", padx=18, pady=(10, 2))
        cadre_liste = tk.Frame(cadre, bg=BG, highlightthickness=1, highlightbackground=LINE)
        cadre_liste.pack(fill="both", expand=True, padx=18)
        self.liste = tk.Listbox(cadre_liste, bg=BG, fg=TEXT, relief="flat",
                                font=("Segoe UI", 9), activestyle="none",
                                selectbackground="#dfe3f7", selectforeground=TEXT)
        self.liste.pack(side="left", fill="both", expand=True, padx=(1, 0), pady=1)
        ascenseur = tk.Scrollbar(cadre_liste, command=self.liste.yview)
        ascenseur.pack(side="right", fill="y")
        self.liste.config(yscrollcommand=ascenseur.set)

        # --- Actions ----------------------------------------------------
        actions = tk.Frame(cadre, bg=PANEL)
        actions.pack(fill="x", padx=18, pady=10)
        tk.Button(actions, text="Enregistrer les réglages", command=self.enregistrer,
                  bg=ACCENT, fg="white", relief="flat", cursor="hand2",
                  font=("Segoe UI", 9, "bold"), padx=12).pack(side="left")
        tk.Button(actions, text="Envoyer maintenant", command=self.envoyer_maintenant,
                  bg=BG, fg=TEXT, relief="flat", cursor="hand2",
                  font=("Segoe UI", 9), padx=10).pack(side="left", padx=(8, 0))
        tk.Button(actions, text="Actualiser la liste", command=self.rafraichir_liste,
                  bg=BG, fg=TEXT, relief="flat", cursor="hand2",
                  font=("Segoe UI", 9), padx=10).pack(side="left", padx=(8, 0))
        tk.Button(actions, text="Comment ça marche ?", command=self.ouvrir_guide,
                  bg=BG, fg=TEXT, relief="flat", cursor="hand2",
                  font=("Segoe UI", 9), padx=10).pack(side="left", padx=(8, 0))

        # --- Barre d'état -----------------------------------------------
        self.barre = tk.Label(cadre, text="", bg=PANEL, fg=MUTED, anchor="w",
                              font=("Segoe UI", 8))
        self.barre.pack(fill="x", padx=18, pady=(0, 12))

        self.config = lire_config()
        self.champ_webhook.insert(0, str(self.config.get("webhook", "")))
        self.champ_dossier.insert(0, str(self.config.get("dossier", "")))
        self.rafraichir_liste()

    # ------------------------------------------------------------------
    def note(self, texte: str, erreur: bool = False):
        self.root.after(0, lambda: self.barre.config(text=texte, fg=DANGER if erreur else MUTED))

    def _etat(self, texte: str, couleur: str):
        self.point.itemconfig(self.point.rond, fill=couleur)
        self.statut.config(text=texte, fg=couleur)

    def dossier(self) -> Path:
        return Path(self.champ_dossier.get().strip())

    def enregistrer(self):
        self.config["webhook"] = self.champ_webhook.get().strip()
        self.config["dossier"] = self.champ_dossier.get().strip()
        try:
            sauver_config(self.config)
        except OSError as exc:
            self.note("Enregistrement impossible : " + erreurs.court(exc), erreur=True)
            return
        self.note("Réglages enregistrés dans %LOCALAPPDATA%\\Ziskbit\\videosdiscord.json.")

    # ------------------------------------------------------------------
    def basculer(self):
        if self.surveillance is None:
            self.demarrer()
        else:
            self.arreter()

    def demarrer(self):
        self.enregistrer()
        if not str(self.config.get("webhook", "")).strip().startswith("https://"):
            self.note("Webhook manquant : clique « Comment ça marche ? » pour le créer en 2 minutes.", erreur=True)
            return
        self.surveillance = Surveillance(self.config, self.note)
        self.surveillance.demarrer()
        self.bouton.config(text="Arrêter", bg=DANGER, activebackground=DANGER_FONCE)
        self._etat("Surveillance active", VERT)
        self.rafraichir_liste()
        self.note("Surveillance démarrée : les nouvelles vidéos partent seules "
                  f"(vérification toutes les {self.config.get('intervalle_s', 60)} s).")

    def arreter(self):
        if self.surveillance is not None:
            self.surveillance.arreter()
            self.surveillance = None
        self.bouton.config(text="Démarrer la surveillance", bg=ACCENT, activebackground=ACCENT_FONCE)
        self._etat("Surveillance arrêtée", MUTED)
        self.note("Surveillance arrêtée.")

    def envoyer_maintenant(self):
        if self.surveillance is None:
            self.note("Démarre d'abord la surveillance.", erreur=True)
            return
        threading.Thread(target=self._passage_immediat, daemon=True).start()

    def _passage_immediat(self):
        # reessaie les videos marquees trop lourdes (limite revue, ffmpeg installe…)
        for cle, valeur in list(self.surveillance.envois.items()):
            if valeur.get("etat") != "envoyee":
                del self.surveillance.envois[cle]
        try:
            self.surveillance._passage(premiere=False)
        except Exception as exc:
            self.note("Envoi impossible : " + erreurs.court(exc), erreur=True)

    # ------------------------------------------------------------------
    def rafraichir_liste(self):
        self.liste.delete(0, "end")
        dossier = self.dossier()
        envois = lire_envois()
        if not dossier.is_dir():
            self.liste.insert("end", "(dossier inaccessible : serveur éteint ?)")
            return
        fichiers = [f for f in sorted(dossier.iterdir())
                    if f.is_file() and f.suffix.lower() in MIME]
        if not fichiers:
            self.liste.insert("end", "(aucune vidéo pour l'instant)")
            return
        for fichier in fichiers:
            taille = fichier.stat().st_size
            lisible = f"{taille / 1_000_000:.1f} Mo" if taille >= 1_000_000 else f"{taille // 1000} ko"
            # etat : hachage complet est coûteux, on regarde par nom déjà envoyé
            deja = any(v.get("nom") == fichier.name and v.get("etat") == "envoyee"
                       for v in envois.values())
            marque = "✓ envoyée" if deja else "·  en attente"
            self.liste.insert("end", f"{fichier.name}   ·   {lisible}   ·   {marque}")

    def ouvrir_dossier(self):
        dossier = self.dossier()
        if dossier.is_dir():
            os.startfile(str(dossier))
        else:
            self.note("Dossier inaccessible : " + str(dossier), erreur=True)

    def ouvrir_guide(self):
        if getattr(self, "_guide", None) is not None and self._guide.winfo_exists():
            self._guide.lift()
            return
        self._guide = tk.Toplevel(self.root)
        self._guide.title("Ziskbit · Vidéos Discord — Comment ça marche ?")
        self._guide.configure(bg=PANEL)
        self._guide.transient(self.root)
        _iconer(self._guide, "ziskbit-video.ico", "Ziskbit.VideosDiscord")
        cadre = tk.Frame(self._guide, bg=PANEL)
        cadre.pack(fill="both", expand=True, padx=18, pady=14)
        tk.Label(cadre, text="Du téléphone à Discord, sans rien faire",
                 bg=PANEL, fg=TEXT, font=("Segoe UI", 12, "bold")).pack(anchor="w")
        etapes = (
            "1. Ton téléphone envoie ses photos et vidéos au PC (Syncthing, sans fil).\n"
            "2. L'import Photos les range et copie chaque vidéo dans le dossier\n"
            "    surveillé (voir « Dossier surveillé »).\n"
            "3. Cette fenêtre surveille le dossier : chaque nouvelle vidéo est\n"
            "    envoyée dans ton salon Discord, compressée si elle est trop lourde.\n"
            "4. Elle reste dans Discord pour toujours : ton PC peut s'éteindre."
        )
        tk.Label(cadre, text=etapes, bg=PANEL, fg=TEXT, justify="left",
                 font=("Segoe UI", 10)).pack(anchor="w", pady=(10, 12))
        tk.Label(cadre, text="Créer le webhook (une seule fois, 2 minutes)", bg=PANEL, fg=TEXT,
                 font=("Segoe UI", 10, "bold")).pack(anchor="w")
        webhook = (
            "1. Dans Discord, va sur ton serveur et ton salon « vidéos ».\n"
            "2. Clique sur la roue dentée du salon → Intégrations → Webhooks.\n"
            "3. « Nouveau webhook » : renomme-le « Ziskbit » si tu veux.\n"
            "4. « Copier l'URL du webhook » et colle-la dans le champ Webhook\n"
            "    de cette fenêtre, puis « Enregistrer les réglages »."
        )
        tk.Label(cadre, text=webhook, bg=PANEL, fg=TEXT, justify="left",
                 font=("Segoe UI", 10)).pack(anchor="w", pady=(6, 12))
        tk.Label(cadre, text="Bon à savoir", bg=PANEL, fg=TEXT,
                 font=("Segoe UI", 10, "bold")).pack(anchor="w")
        astuces = (
            "• Discord limite un envoi à ~10 Mo (compte gratuit) : les vidéos\n"
            "  plus lourdes sont compressées automatiquement (720p H.264, il\n"
            "  faut ffmpeg : winget install Gyan.FFmpeg).\n"
            "• L'URL du webhook est secrète : quiconque la possède peut écrire\n"
            "  dans ton salon. Elle reste sur ce PC.\n"
            "• Une vidéo déjà envoyée ne repart jamais (mémoire des envois)."
        )
        tk.Label(cadre, text=astuces, bg=PANEL, fg=MUTED, justify="left",
                 font=("Segoe UI", 9)).pack(anchor="w", pady=(6, 12))
        tk.Button(cadre, text="Fermer", command=self._guide.destroy,
                  bg=BG, fg=TEXT, relief="flat", cursor="hand2",
                  font=("Segoe UI", 9), padx=14).pack(anchor="e")

    # ------------------------------------------------------------------
    def fermer(self):
        try:
            if self.surveillance is not None:
                self.surveillance.arreter()
        except Exception:
            pass
        self.root.destroy()


def main():
    root = tk.Tk()
    VideosDiscord(root)
    root.mainloop()


if __name__ == "__main__":
    main()
