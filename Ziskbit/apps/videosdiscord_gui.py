#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# =====================================================================
#  videosdiscord_gui.py : compresse une vidéo pour Discord.
#
#  Discord limite un envoi en compte gratuit (25 Mo ici) — aucun
#  bot ne peut faire mieux). Cette fenêtre prend une vidéo, réencode-la
#  H.264 720p jusqu'à passer sous la taille visée, et pose le résultat
#  à côté de l'original : il ne reste qu'à le glisser dans le salon.
#
#  Un seul écran :
#    - bouton Choisir une vidéo (ouvre le dossier des vidéos du
#      téléphone par défaut) ;
#    - taille visée en Mo ;
#    - Compresser → résultat « nom_discord.mp4 » + Ouvrir le dossier.
#
#  ffmpeg est nécessaire (winget install Gyan.FFmpeg).
# =====================================================================

from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import threading
import time
import tkinter as tk
from tkinter import filedialog
from pathlib import Path

import erreurs

BG = "#eff1f7"
PANEL = "#ffffff"
TEXT = "#202943"
MUTED = "#78829a"
ACCENT = "#5868f5"
ACCENT_FONCE = "#4353d8"
DANGER = "#d65e7c"
VERT = "#3f9d6d"
LINE = "#e1e5ef"

EXTENSIONS = (".mp4", ".webm", ".mov", ".mkv", ".avi", ".m4v")

DOSSIER_CONFIG = Path(os.environ.get("LOCALAPPDATA", str(Path.home()))) / "Ziskbit"
FICHIER_CONFIG = DOSSIER_CONFIG / "videosdiscord.json"

CONFIG_DEFAUT = {
    # dossier ouvert par défaut au choix de la vidéo : les vidéos du
    # téléphone exportées par l'import photos
    "dossier": r"\\SERVEUR\P\Captures\vidéo smartphone",
    "taille_mo": 25,          # taille visée du fichier de sortie (max Discord)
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


def trouver_ffmpeg() -> str | None:
    trouve = shutil.which("ffmpeg")
    if trouve:
        return trouve
    for candidat in FFMPEG_CANDIDATS:
        if Path(candidat).is_file():
            return candidat
    liens = Path(os.environ.get("LOCALAPPDATA", "")) / "Microsoft" / "WinGet" / "Links" / "ffmpeg.exe"
    return str(liens) if liens.is_file() else None


def compresser(ffmpeg: str, chemin: Path, taille_visee_octets: int, callback) -> Path | None:
    """Réencode la vidéo (H.264 720p) jusqu'à passer sous la taille
    visée. Essaie plusieurs qualités ; retourne None si impossible.
    callback(str) affiche la progression."""
    duree_estimee = ""
    for crf in (26, 30, 34):
        sortie = chemin.with_name(chemin.stem + "_discord.mp4")
        callback(f"Compression (qualité {crf})…{duree_estimee}")
        try:
            subprocess.run(
                [ffmpeg, "-y", "-i", str(chemin), "-vcodec", "libx264",
                 "-crf", str(crf), "-preset", "fast",
                 "-vf", "scale=-2:'min(720,ih)'",
                 "-acodec", "aac", "-b:a", "96k", "-movflags", "+faststart",
                 str(sortie)],
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
                timeout=3600, check=True,
                stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        except (OSError, subprocess.SubprocessError):
            if sortie.exists():
                sortie.unlink(missing_ok=True)
            continue
        taille = sortie.stat().st_size
        if taille <= taille_visee_octets:
            return sortie
        callback(f"Trop lourde même en qualité {crf} ({taille / 1_000_000:.0f} Mo), on resserre…")
        sortie.unlink(missing_ok=True)
    return None


class VideosDiscord:
    def __init__(self, root: tk.Tk):
        self.root = root
        self.video = None          # Path de la vidéo choisie
        self.resultat = None       # Path du fichier compressé
        self.en_cours = False
        self.config = lire_config()

        root.title("Ziskbit · Vidéos Discord")
        root.configure(bg=BG)
        root.geometry("580x360")
        root.minsize(540, 320)
        _iconer(root, "ziskbit-video.ico", "Ziskbit.VideosDiscord")
        root.protocol("WM_DELETE_WINDOW", self.fermer)

        cadre = tk.Frame(root, bg=PANEL, bd=0, highlightthickness=1,
                         highlightbackground=LINE)
        cadre.pack(fill="both", expand=True, padx=14, pady=14)

        tk.Label(cadre, text="Compresseur vidéo pour Discord", bg=PANEL,
                 fg=TEXT, font=("Segoe UI", 14, "bold")).pack(anchor="w", padx=18, pady=(16, 2))
        tk.Label(cadre, text="Passe ta vidéo ici, récupère une version légère à glisser dans le salon "
                             "— réglée pour passer sous la limite d'envoi de Discord (25 Mo).",
                 bg=PANEL, fg=MUTED, font=("Segoe UI", 9), wraplength=520,
                 justify="left").pack(anchor="w", padx=18)

        # --- Vidéo choisie ----------------------------------------------
        bloc_video = tk.Frame(cadre, bg=PANEL)
        bloc_video.pack(fill="x", padx=18, pady=(14, 2))
        self.label_video = tk.Label(bloc_video, text="Aucune vidéo choisie", bg=PANEL, fg=MUTED,
                                    font=("Segoe UI", 10), anchor="w")
        self.label_video.pack(side="left", fill="x", expand=True)
        tk.Button(bloc_video, text="Choisir une vidéo…", command=self.choisir,
                  bg=BG, fg=TEXT, relief="flat", cursor="hand2",
                  font=("Segoe UI", 9, "bold"), padx=12).pack(side="left")

        # --- Taille visée ------------------------------------------------
        ligne_taille = tk.Frame(cadre, bg=PANEL)
        ligne_taille.pack(fill="x", padx=18, pady=(10, 2))
        tk.Label(ligne_taille, text="Taille visée (Mo)", bg=PANEL, fg=MUTED,
                 font=("Segoe UI", 8, "bold")).pack(side="left")
        self.champ_taille = tk.Entry(ligne_taille, width=6, bg=BG, fg=TEXT, relief="flat",
                                     font=("Consolas", 10), justify="center")
        self.champ_taille.pack(side="left", padx=(8, 0), ipady=3)
        tk.Label(ligne_taille, text="— la sortie s'appelle « nom_discord.mp4 », à côté de l'original",
                 bg=PANEL, fg=MUTED, font=("Segoe UI", 8)).pack(side="left", padx=(8, 0))

        # --- Actions ------------------------------------------------------
        actions = tk.Frame(cadre, bg=PANEL)
        actions.pack(fill="x", padx=18, pady=(14, 2))
        self.bouton = tk.Button(actions, text="Compresser", command=self.compresser,
                                bg=ACCENT, fg="white", activebackground=ACCENT_FONCE,
                                activeforeground="white", relief="flat", cursor="hand2",
                                font=("Segoe UI", 10, "bold"), padx=16, state="disabled")
        self.bouton.pack(side="left")
        self.bouton_ouvrir = tk.Button(actions, text="Ouvrir le dossier", command=self.ouvrir_resultat,
                                       bg=BG, fg=TEXT, relief="flat", cursor="hand2",
                                       font=("Segoe UI", 9), padx=10, state="disabled")
        self.bouton_ouvrir.pack(side="left", padx=(8, 0))
        tk.Button(actions, text="Comment ça marche ?", command=self.ouvrir_guide,
                  bg=BG, fg=TEXT, relief="flat", cursor="hand2",
                  font=("Segoe UI", 9), padx=10).pack(side="left", padx=(8, 0))

        # --- Barre d'état -----------------------------------------------
        self.barre = tk.Label(cadre, text="", bg=PANEL, fg=MUTED, anchor="w",
                              font=("Segoe UI", 8))
        self.barre.pack(fill="x", padx=18, pady=(10, 12))

        self.champ_taille.insert(0, str(self.config.get("taille_mo", 10)))
        if not self.trouver_ffmpeg():
            self.note("ffmpeg est absent : installe-le avec « winget install Gyan.FFmpeg ».", erreur=True)

    # ------------------------------------------------------------------
    def note(self, texte: str, erreur: bool = False):
        self.barre.config(text=texte, fg=DANGER if erreur else MUTED)

    def trouver_ffmpeg(self):
        return trouver_ffmpeg()

    def choisir(self):
        dossier = str(self.config.get("dossier", ""))
        if not Path(dossier).is_dir():
            dossier = str(Path.home())
        fichier = filedialog.askopenfilename(
            title="Choisir la vidéo à compresser", initialdir=dossier,
            filetypes=[("Vidéos", " ".join("*" + e for e in EXTENSIONS)), ("Tous les fichiers", "*.*")])
        if not fichier:
            return
        self.video = Path(fichier)
        self.resultat = None
        self.bouton_ouvrir.config(state="disabled")
        taille = self.video.stat().st_size
        lisible = f"{taille / 1_000_000:.1f} Mo" if taille >= 1_000_000 else f"{taille // 1000} ko"
        self.label_video.config(text=f"{self.video.name}  ·  {lisible}", fg=TEXT)
        self.bouton.config(state="normal")
        self.note("Vidéo choisie : clique « Compresser ».")

    def compresser(self):
        if self.en_cours or self.video is None:
            return
        ffmpeg = self.trouver_ffmpeg()
        if not ffmpeg:
            self.note("ffmpeg est absent : installe-le avec « winget install Gyan.FFmpeg ».", erreur=True)
            return
        try:
            taille_visee = int(self.champ_taille.get().strip()) * 1_000_000
            assert taille_visee > 0
        except (ValueError, AssertionError):
            self.note("Taille visée invalide : entre un nombre de Mo (ex. 10).", erreur=True)
            return
        self.config["taille_mo"] = int(self.champ_taille.get().strip())
        self.config["dossier"] = str(self.video.parent)
        try:
            sauver_config(self.config)
        except OSError:
            pass  # réglages : pas grave si non sauvés
        self.en_cours = True
        self.bouton.config(state="disabled", text="Compression…")
        threading.Thread(target=self._compresser_fond, args=(ffmpeg, taille_visee), daemon=True).start()

    def _compresser_fond(self, ffmpeg: str, taille_visee: int):
        try:
            debut = time.time()
            resultat = compresser(ffmpeg, self.video, taille_visee, self.note)
            if resultat is None:
                self.note(f"{self.video.name} reste trop lourde même en qualité minimale. "
                          "Essaie une taille visée plus grande, ou coupe la vidéo.", erreur=True)
                return
            self.resultat = resultat
            taille = resultat.stat().st_size
            lisible = f"{taille / 1_000_000:.1f} Mo" if taille >= 1_000_000 else f"{taille // 1000} ko"
            minutes = (time.time() - debut) / 60
            self.note(f"{resultat.name} prête ({lisible}, {minutes:.0f} min) — glisse-la dans ton salon Discord.")
            try:
                import notifications
                notifications.notifier("Ziskbit — Vidéos Discord",
                                       f"{resultat.name} prête à envoyer ({lisible}).", service="videosdiscord")
            except Exception:
                pass
        except Exception as exc:
            self.note("Compression impossible : " + erreurs.court(exc), erreur=True)
        finally:
            self.en_cours = False
            self.root.after(0, lambda: (self.bouton.config(state="normal", text="Compresser"),
                                        self.bouton_ouvrir.config(state="normal" if self.resultat else "disabled")))

    def ouvrir_resultat(self):
        if self.resultat is None or not self.resultat.is_file():
            self.note("Aucun résultat à ouvrir — compresse d'abord une vidéo.", erreur=True)
            return
        # ouvre l'Explorateur avec le fichier sélectionné
        subprocess.Popen(["explorer", "/select,", str(self.resultat)])

    # ------------------------------------------------------------------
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
        tk.Label(cadre, text="Envoyer une vidéo lourde dans Discord", bg=PANEL,
                 fg=TEXT, font=("Segoe UI", 12, "bold")).pack(anchor="w")
        etapes = (
            "1. Discord limite un envoi en compte gratuit (25 Mo ici) — et\n"
            "    personne ne peut dépasser cette limite, même un bot.\n"
            "2. « Choisir une vidéo… » : prends celle de ton téléphone\n"
            "    (le dossier des vidéos exportées s'ouvre par défaut).\n"
            "3. « Compresser » : la vidéo est réencodée en 720p H.264\n"
            "    jusqu'à passer sous la taille visée (25 Mo par défaut).\n"
            "4. Le résultat s'appelle « nom_discord.mp4 », à côté de\n"
            "    l'original : glisse-le dans ton salon, Discord le lit\n"
            "    directement dans la conversation.\n"
            "5. L'original n'est jamais modifié, et le PC peut s'éteindre\n"
            "    après : la vidéo est hébergée par Discord."
        )
        tk.Label(cadre, text=etapes, bg=PANEL, fg=TEXT, justify="left",
                 font=("Segoe UI", 10)).pack(anchor="w", pady=(10, 12))
        tk.Label(cadre, text="Bon à savoir", bg=PANEL, fg=TEXT,
                 font=("Segoe UI", 10, "bold")).pack(anchor="w")
        astuces = (
            "• ffmpeg est nécessaire (winget install Gyan.FFmpeg) — la\n"
            "  fenêtre te prévient s'il manque.\n"
            "• Une vidéo très longue peut rester trop lourde même au\n"
            "  niveau minimal : augmente la taille visée ou coupe-la.\n"
            "• Pour dépasser la limite sans compression : Nitro (500 Mo,\n"
            "  payant) ou un serveur boosté (50/100 Mo).\n"
            "• Rien ne part sur Internet à l'insu de tous : cette fenêtre\n"
            "  ne fait que compresser, c'est toi qui envoies."
        )
        tk.Label(cadre, text=astuces, bg=PANEL, fg=MUTED, justify="left",
                 font=("Segoe UI", 9)).pack(anchor="w", pady=(6, 12))
        tk.Button(cadre, text="Fermer", command=self._guide.destroy,
                  bg=BG, fg=TEXT, relief="flat", cursor="hand2",
                  font=("Segoe UI", 9), padx=14).pack(anchor="e")

    # ------------------------------------------------------------------
    def fermer(self):
        self.root.destroy()


def main():
    root = tk.Tk()
    VideosDiscord(root)
    root.mainloop()


if __name__ == "__main__":
    main()
