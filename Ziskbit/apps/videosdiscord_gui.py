#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# =====================================================================
#  videosdiscord_gui.py : petite fenêtre pour partager les vidéos du
#  téléphone dans Discord, sans la limite des 25 Mo.
#
#  Un seul écran :
#    - bouton Démarrer / Arrêter (serveur + tunnel HTTPS Cloudflare) ;
#    - l'adresse publique affichée, avec bouton Copier ;
#    - la liste des vidéos, un clic « Copier le lien » par fichier.
#
#  Le lien copié dans Discord s'y lit avec un lecteur intégré.
#  Configuration : videosdiscord.json (dossier, port, cloudflared)
# =====================================================================

from __future__ import annotations

import importlib.util
import os
import re
import subprocess
import threading
import tkinter as tk
import urllib.request
from pathlib import Path

import erreurs

_chargeur = importlib.util.spec_from_file_location(
    "videosdiscord_serveur", Path(__file__).with_name("videosdiscord-serveur.py")
)
serveur_video = importlib.util.module_from_spec(_chargeur)
_chargeur.loader.exec_module(serveur_video)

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

URL_TUNNEL = re.compile(r"https://[a-z0-9-]+\.trycloudflare\.com")
URL_CLOUDFLARED = ("https://github.com/cloudflare/cloudflared/releases/latest/"
                   "download/cloudflared-windows-amd64.exe")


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


class VideosDiscord:
    def __init__(self, root: tk.Tk):
        self.root = root
        self.serveur = None
        self.tunnel = None
        self.url = None
        self.lecteur_tunnel = None
        self._ferme = False  # vrai quand l'arret vient de l'utilisateur

        root.title("Ziskbit · Vidéos Discord")
        root.configure(bg=BG)
        root.geometry("560x520")
        root.minsize(520, 460)
        _iconer(root, "ziskbit-video.ico", "Ziskbit.VideosDiscord")
        root.protocol("WM_DELETE_WINDOW", self.fermer)

        cadre = tk.Frame(root, bg=PANEL, bd=0, highlightthickness=1,
                         highlightbackground=LINE)
        cadre.pack(fill="both", expand=True, padx=14, pady=14)

        tk.Label(cadre, text="Vidéos du téléphone dans Discord", bg=PANEL,
                 fg=TEXT, font=("Segoe UI", 14, "bold")).pack(anchor="w", padx=18, pady=(16, 2))
        tk.Label(cadre, text="Colle un lien dans Discord : la vidéo s'y lit avec un lecteur intégré.",
                 bg=PANEL, fg=MUTED, font=("Segoe UI", 9)).pack(anchor="w", padx=18)

        # --- Ligne statut + bouton -------------------------------------
        ligne = tk.Frame(cadre, bg=PANEL)
        ligne.pack(fill="x", padx=18, pady=(12, 4))
        self.point = tk.Canvas(ligne, width=12, height=12, bg=PANEL, highlightthickness=0)
        self.point.pack(side="left")
        self.point.rond = self.point.create_oval(2, 2, 10, 10, fill="#c3c9d6", outline="")
        self.statut = tk.Label(ligne, text="Serveur arrêté", bg=PANEL, fg=MUTED,
                               font=("Segoe UI", 10, "bold"))
        self.statut.pack(side="left", padx=6)
        self.bouton = tk.Button(ligne, text="Démarrer", command=self.basculer,
                                bg=ACCENT, fg="white", activebackground=ACCENT_FONCE,
                                activeforeground="white", relief="flat", cursor="hand2",
                                font=("Segoe UI", 10, "bold"), padx=18, pady=4)
        self.bouton.pack(side="right")

        # --- Adresse publique ------------------------------------------
        bloc_url = tk.Frame(cadre, bg=PANEL)
        bloc_url.pack(fill="x", padx=18, pady=(6, 2))
        tk.Label(bloc_url, text="Adresse à partager", bg=PANEL, fg=MUTED,
                 font=("Segoe UI", 8, "bold")).pack(anchor="w")
        ligne_url = tk.Frame(bloc_url, bg=PANEL)
        ligne_url.pack(fill="x")
        self.url_var = tk.StringVar(value="— démarre le serveur pour obtenir l'adresse —")
        self.champ_url = tk.Entry(ligne_url, textvariable=self.url_var, state="readonly",
                                  bg=BG, fg=TEXT, relief="flat", font=("Consolas", 9))
        self.champ_url.pack(side="left", fill="x", expand=True, ipady=5)
        self.bouton_copier_url = tk.Button(ligne_url, text="Copier", command=self.copier_url,
                                           bg=BG, fg=TEXT, relief="flat", cursor="hand2",
                                           font=("Segoe UI", 9), padx=10, state="disabled")
        self.bouton_copier_url.pack(side="left", padx=(6, 0))

        # --- Liste des vidéos ------------------------------------------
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
        self.bouton_copier_fichier = tk.Button(actions, text="Copier le lien de la vidéo",
                                               command=self.copier_fichier,
                                               bg=ACCENT, fg="white", relief="flat",
                                               cursor="hand2", font=("Segoe UI", 9, "bold"),
                                               padx=12, state="disabled")
        self.bouton_copier_fichier.pack(side="left")
        tk.Button(actions, text="Actualiser", command=self.rafraichir_liste,
                  bg=BG, fg=TEXT, relief="flat", cursor="hand2",
                  font=("Segoe UI", 9), padx=10).pack(side="left", padx=(8, 0))
        tk.Button(actions, text="Ouvrir le dossier", command=self.ouvrir_dossier,
                  bg=BG, fg=TEXT, relief="flat", cursor="hand2",
                  font=("Segoe UI", 9), padx=10).pack(side="left", padx=(8, 0))
        tk.Button(actions, text="Comment ça marche ?", command=self.ouvrir_guide,
                  bg=BG, fg=TEXT, relief="flat", cursor="hand2",
                  font=("Segoe UI", 9), padx=10).pack(side="left", padx=(8, 0))
        self.bouton_cloudflared = tk.Button(actions, text="Télécharger cloudflared",
                                            command=self.telecharger_cloudflared,
                                            bg=BG, fg=TEXT, relief="flat", cursor="hand2",
                                            font=("Segoe UI", 9), padx=10)

        # --- Barre d'état -----------------------------------------------
        self.barre = tk.Label(cadre, text="", bg=PANEL, fg=MUTED, anchor="w",
                              font=("Segoe UI", 8))
        self.barre.pack(fill="x", padx=18, pady=(0, 12))

        self.config = serveur_video.lire_config()
        self.rafraichir_liste()
        if serveur_video.chemin_cloudflared(self.config) is None:
            self.bouton_cloudflared.pack(side="left", padx=(8, 0))
            self.note(f"cloudflared introuvable : le bouton « Télécharger cloudflared » l'installe (une fois, ~55 Mo).")

    # ------------------------------------------------------------------
    #  Aides interface
    # ------------------------------------------------------------------
    def note(self, texte: str, erreur: bool = False):
        self.barre.config(text=texte, fg=DANGER if erreur else MUTED)

    def _etat(self, allume: bool, texte: str, couleur: str):
        self.point.itemconfig(self.point.rond, fill=couleur)
        self.statut.config(text=texte, fg=couleur)

    def dossier(self) -> Path:
        return Path(self.config.get("dossier", ""))

    # ------------------------------------------------------------------
    #  Démarrer / arrêter
    # ------------------------------------------------------------------
    def basculer(self):
        if self.serveur is None:
            self.demarrer()
        else:
            self.arreter()

    def demarrer(self):
        dossier = self.dossier()
        if not str(dossier):
            self.note("Aucun dossier configuré dans videosdiscord.json.", erreur=True)
            return
        if not dossier.is_dir():
            self.note(f"Dossier inaccessible : {dossier} — serveur éteint ou partage coupé ?", erreur=True)
            return
        cloudflared = serveur_video.chemin_cloudflared(self.config)
        if cloudflared is None:
            self.note("cloudflared manquant : clique « Télécharger cloudflared ».", erreur=True)
            return

        self._ferme = False
        try:
            self.serveur = serveur_video.demarrer(dossier, int(self.config.get("port", 8000)))
        except OSError as exc:
            self.serveur = None
            self.note("Démarrage impossible : " + erreurs.court(exc), erreur=True)
            return

        self.url = None
        self.url_var.set("connexion au tunnel…")
        self.tunnel = subprocess.Popen(
            [str(cloudflared), "tunnel", "--url", f"http://localhost:{self.config.get('port', 8000)}"],
            stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        self.lecteur_tunnel = threading.Thread(target=self._lire_tunnel, daemon=True)
        self.lecteur_tunnel.start()

        self.bouton.config(text="Arrêter", bg=DANGER, activebackground=DANGER_FONCE)
        self._etat(True, "En ligne", VERT)
        self.bouton_copier_fichier.config(state="normal")
        self.rafraichir_liste()
        self.note("Serveur démarré — l'adresse arrive en quelques secondes.")

    def arreter(self):
        self._ferme = True
        if self.tunnel is not None:
            self.tunnel.terminate()
            self.tunnel = None
        if self.serveur is not None:
            try:
                serveur_video.arreter(self.serveur)
            except Exception:
                pass
            self.serveur = None
        self.url = None
        self.bouton.config(text="Démarrer", bg=ACCENT, activebackground=ACCENT_FONCE)
        self._etat(False, "Serveur arrêté", MUTED)
        self.bouton_copier_fichier.config(state="disabled")
        self.bouton_copier_url.config(state="disabled")
        self.url_var.set("— démarre le serveur pour obtenir l'adresse —")
        self.note("Serveur et tunnel arrêtés.")

    def _lire_tunnel(self):
        """Lit la sortie de cloudflared dans un thread ; met a jour l'URL."""
        try:
            for ligne in self.tunnel.stdout:
                m = URL_TUNNEL.search(ligne)
                if m and self.url is None:
                    self.url = m.group(0)
                    self.root.after(0, self._url_prete)
        except Exception:
            pass
        # le flux est ferme : soit arret demande, soit le tunnel est mort
        if not self._ferme and self.tunnel is not None and self.serveur is not None:
            try:
                self.root.after(0, self._tunnel_mort)
            except RuntimeError:
                pass  # fenetre deja fermee : rien a signaler

    def _url_prete(self):
        self.url_var.set(self.url)
        self.bouton_copier_url.config(state="normal")
        self.note("Adresse prête : copie-la ou colle-la directement dans Discord. "
                  "Elle change à chaque démarrage.")

    def _tunnel_mort(self):
        if self.serveur is not None:
            self.note("Le tunnel s'est interrompu : redémarre le serveur.", erreur=True)

    # ------------------------------------------------------------------
    #  Actions
    # ------------------------------------------------------------------
    def copier_url(self):
        if self.url:
            self.root.clipboard_clear()
            self.root.clipboard_append(self.url)
            self.note("Adresse copiée — colle-la dans Discord ou dans un navigateur.")

    def copier_fichier(self):
        selection = self.liste.curselection()
        if not selection or not self.url:
            self.note("Choisis une vidéo dans la liste (serveur démarré).", erreur=True)
            return
        from urllib.parse import quote
        nom = self.liste.get(selection[0])
        lien = f"{self.url}/{quote(nom)}"
        self.root.clipboard_clear()
        self.root.clipboard_append(lien)
        self.note(f"Lien copié : {lien}")

    def rafraichir_liste(self):
        self.liste.delete(0, "end")
        dossier = self.dossier()
        if not dossier.is_dir():
            self.liste.insert("end", "(dossier inaccessible)")
            return
        videos = [f for f in sorted(os.listdir(dossier))
                  if (dossier / f).is_file()
                  and Path(f).suffix.lower() in serveur_video.MIME]
        if not videos:
            self.liste.insert("end", "(aucune vidéo pour l'instant)")
            return
        for nom in videos:
            taille = (dossier / nom).stat().st_size
            lisible = f"{taille / 1_000_000:.1f} Mo" if taille >= 1_000_000 else f"{taille // 1000} ko"
            self.liste.insert("end", f"{nom}   ·   {lisible}")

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
        tk.Label(cadre, text="Le chemin d'une vidéo, du téléphone à Discord",
                 bg=PANEL, fg=TEXT, font=("Segoe UI", 12, "bold")).pack(anchor="w")
        etapes = (
            "1. Ton téléphone envoie ses photos et vidéos au PC (Syncthing, sans fil).\n"
            "2. L'import Photos les range en photothèque et copie chaque vidéo dans\n"
            "    le dossier du serveur (indiqué dans videosdiscord.json).\n"
            "3. « Démarrer » partage ce dossier via une adresse HTTPS publique\n"
            "    (tunnel Cloudflare) : elle s'affiche dans la fenêtre.\n"
            "4. Colle le lien d'une vidéo dans Discord : elle s'y lit avec un\n"
            "    lecteur intégré — sans la limite des 25 Mo."
        )
        tk.Label(cadre, text=etapes, bg=PANEL, fg=TEXT, justify="left",
                 font=("Segoe UI", 10)).pack(anchor="w", pady=(10, 12))
        tk.Label(cadre, text="Bon à savoir", bg=PANEL, fg=TEXT,
                 font=("Segoe UI", 10, "bold")).pack(anchor="w")
        astuces = (
            "• L'adresse change à chaque démarrage (tunnel gratuit) : recopie-la\n"
            "  si tu relances le serveur.\n"
            "• Le PC doit rester allumé pour que les liens restent lisibles.\n"
            "• Les vidéos doivent être en MP4/H.264 (le format standard des\n"
            "  téléphones, rien à faire)."
        )
        tk.Label(cadre, text=astuces, bg=PANEL, fg=MUTED, justify="left",
                 font=("Segoe UI", 9)).pack(anchor="w", pady=(6, 12))
        tk.Button(cadre, text="Fermer", command=self._guide.destroy,
                  bg=BG, fg=TEXT, relief="flat", cursor="hand2",
                  font=("Segoe UI", 9), padx=14).pack(anchor="e")

    def telecharger_cloudflared(self):
        self.bouton_cloudflared.config(state="disabled")
        self.note("Téléchargement de cloudflared… (55 Mo, une seule fois)")
        threading.Thread(target=self._telecharger, daemon=True).start()

    def _telecharger(self):
        cible = Path(__file__).with_name("cloudflared.exe")
        try:
            urllib.request.urlretrieve(URL_CLOUDFLARED, cible)
        except Exception as exc:
            self.root.after(0, lambda: self.note(
                "Téléchargement impossible : " + erreurs.court(exc), erreur=True))
            self.root.after(0, lambda: self.bouton_cloudflared.config(state="normal"))
            return
        self.root.after(0, self._telecharge_ok)

    def _telecharge_ok(self):
        self.bouton_cloudflared.pack_forget()
        self.note("cloudflared installé — tu peux démarrer.")

    # ------------------------------------------------------------------
    def fermer(self):
        self._ferme = True
        try:
            if self.tunnel is not None:
                self.tunnel.terminate()
            if self.serveur is not None:
                serveur_video.arreter(self.serveur)
        except Exception:
            pass
        self.root.destroy()


def main():
    root = tk.Tk()
    VideosDiscord(root)
    root.mainloop()


if __name__ == "__main__":
    main()
