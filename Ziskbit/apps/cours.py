#!/usr/bin/env python3
# =====================================================================
#  cours.py : disquette "Mode cours"
#
#  A l'insertion de la disquette, ce script :
#    1. ouvre tes sites de cours (ENT, Moodle, Zimbra...) dans le navigateur ;
#    2. ouvre ton dossier de cours dans l'explorateur ;
#    3. demarre tes applications (Zotero, Joplin...) ;
#    4. lance un minuteur Pomodoro (25 min de travail / 5 min de pause)
#       qui fait changer la couleur de la lampe a chaque phase.
#
#  Les adresses des sites sont retrouvees AUTOMATIQUEMENT dans tes
#  favoris (Brave, Chrome ou Edge) : il suffit que le favori s'appelle
#  "ENT", "Moodle" et "Zimbra". Sinon, ecris l'adresse dans cours.json.
#
#  Configuration : cours.json (a cote de ce script, cree au 1er lancement)
#  Journal       : %TEMP%\cours.log
#  Aucun module a installer : tout vient de Python (tkinter inclus).
# =====================================================================

from __future__ import annotations

import glob
import json
import os
import socket
import subprocess
import sys
import time
import webbrowser
from datetime import datetime
from pathlib import Path

try:
    import winsound          # Windows uniquement (bip de changement de phase)
except ImportError:
    winsound = None

DOSSIER = Path(__file__).resolve().parent
CONFIG_PATH = DOSSIER / "cours.json"
LOG_PATH = Path(os.environ.get("TEMP", ".")) / "cours.log"

# ---------------------------------------------------------------------
#  Configuration par defaut (ecrite dans cours.json au 1er lancement)
#  %USERPROFILE% / %LOCALAPPDATA% sont remplaces automatiquement :
#  le script marche donc quel que soit le nom de ton compte Windows.
# ---------------------------------------------------------------------
CONFIG_PAR_DEFAUT = {
    # "favori" = nom du favori a chercher dans le navigateur.
    # "url"    = adresse a ecrire a la main si le favori n'est pas trouve.
    "sites": [
        {"nom": "ENT",    "favori": "ENT",    "url": ""},
        {"nom": "Moodle", "favori": "Moodle", "url": ""},
        {"nom": "Zimbra", "favori": "Zimbra", "url": ""},
    ],
    # Chemin du navigateur (vide = navigateur par defaut de Windows).
    # Exemple Brave : C:\\Program Files\\BraveSoftware\\Brave-Browser\\Application\\brave.exe
    "navigateur": "",
    "dossier_cours": "%USERPROFILE%\\Documents\\Cours",
    "applications": [
        {"nom": "Zotero", "chemin": "C:\\Program Files\\Zotero\\zotero.exe"},
        {"nom": "Joplin", "chemin": "%LOCALAPPDATA%\\Programs\\Joplin\\Joplin.exe"},
    ],
    "pomodoro": {
        "actif": True,
        "travail": 25,         # minutes
        "pause": 5,            # minutes
        "longue_pause": 15,    # minutes (apres le dernier cycle)
        "cycles": 4,           # nombre de periodes de travail
        "lampe": True,         # piloter la lampe via lampe.py
    },
}


# ---------------------------------------------------------------------
#  Journal
# ---------------------------------------------------------------------
def log(message: str) -> None:
    ligne = f"{datetime.now():%H:%M:%S}  {message}"
    try:
        with LOG_PATH.open("a", encoding="utf-8") as fh:
            fh.write(ligne + "\n")
    except Exception:
        pass
    try:
        print(ligne)
    except Exception:
        pass


# ---------------------------------------------------------------------
#  Configuration
# ---------------------------------------------------------------------
def charger_config(chemin: Path = CONFIG_PATH) -> dict:
    """Lit cours.json ; le cree avec les valeurs par defaut s'il n'existe pas."""
    if not chemin.exists():
        with chemin.open("w", encoding="utf-8") as fh:
            json.dump(CONFIG_PAR_DEFAUT, fh, indent=2, ensure_ascii=False)
        log(f"Configuration creee : {chemin}")
        return json.loads(json.dumps(CONFIG_PAR_DEFAUT))

    # utf-8-sig : tolere le BOM que le Bloc-notes peut ajouter
    with chemin.open("r", encoding="utf-8-sig") as fh:
        utilisateur = json.load(fh)

    config = json.loads(json.dumps(CONFIG_PAR_DEFAUT))
    for cle, valeur in utilisateur.items():
        if isinstance(valeur, dict) and isinstance(config.get(cle), dict):
            config[cle].update(valeur)       # on fusionne les sous-reglages
        else:
            config[cle] = valeur
    return config


def chemin_reel(texte: str) -> str:
    """Remplace %USERPROFILE%, %LOCALAPPDATA%... par leur valeur."""
    return os.path.expandvars(os.path.expanduser(texte))


# ---------------------------------------------------------------------
#  Favoris du navigateur
#  Brave, Chrome et Edge stockent leurs favoris dans un fichier JSON
#  nomme "Bookmarks" : on le parcourt pour retrouver une adresse.
# ---------------------------------------------------------------------
DOSSIERS_NAVIGATEURS = [
    r"%LOCALAPPDATA%\BraveSoftware\Brave-Browser\User Data",
    r"%LOCALAPPDATA%\Google\Chrome\User Data",
    r"%LOCALAPPDATA%\Microsoft\Edge\User Data",
]


def fichiers_favoris(dossiers=None) -> list[Path]:
    trouves = []
    for base in dossiers if dossiers is not None else DOSSIERS_NAVIGATEURS:
        base = chemin_reel(base)
        # Profil principal ("Default") puis les eventuels autres profils
        for profil in [os.path.join(base, "Default")] + sorted(glob.glob(os.path.join(base, "Profile *"))):
            fichier = Path(profil) / "Bookmarks"
            if fichier.is_file():
                trouves.append(fichier)
    return trouves


def _parcourir(noeud: dict):
    """Parcourt l'arbre des favoris (dossiers dans dossiers) : donne (nom, url)."""
    if noeud.get("type") == "url":
        yield noeud.get("name", ""), noeud.get("url", "")
    for enfant in noeud.get("children", []):
        yield from _parcourir(enfant)


def lire_favoris(fichiers=None) -> list[tuple[str, str]]:
    favoris = []
    for fichier in fichiers if fichiers is not None else fichiers_favoris():
        try:
            with open(fichier, encoding="utf-8") as fh:
                racines = json.load(fh).get("roots", {})
            for racine in racines.values():
                if isinstance(racine, dict):
                    favoris.extend(_parcourir(racine))
        except Exception as exc:
            log(f"  favoris illisibles ({fichier}) : {exc}")
    return favoris


def chercher_favori(mot: str, favoris: list[tuple[str, str]]) -> str | None:
    """Nom identique d'abord ('ENT'), puis nom qui contient le mot.

    L'ordre compte : chercher 'ENT' en premier par "contient" tomberait
    sur n'importe quel favori comme 'Content' ou 'Parents'.
    """
    mot = mot.casefold().strip()
    web = [(n, u) for n, u in favoris if u.startswith(("http://", "https://"))]
    for nom, url in web:
        if nom.casefold().strip() == mot:
            return url
    for nom, url in web:
        if mot in nom.casefold():
            return url
    return None


# ---------------------------------------------------------------------
#  Ouverture des sites, du dossier et des applications
# ---------------------------------------------------------------------
def adresses_des_sites(config: dict) -> list[str]:
    favoris = None            # chargés seulement si un site en a besoin
    adresses = []
    for site in config["sites"]:
        nom = site.get("nom", "?")
        url = (site.get("url") or "").strip()
        if not url and site.get("favori"):
            if favoris is None:
                favoris = lire_favoris()
                log(f"{len(favoris)} favori(s) lu(s)")
            url = chercher_favori(site["favori"], favoris) or ""
        if url:
            log(f"  {nom} -> {url}")
            adresses.append(url)
        else:
            log(f"  {nom} : adresse introuvable (renomme le favori ou remplis 'url' dans cours.json)")
    return adresses


def ouvrir_sites(config: dict) -> None:
    adresses = adresses_des_sites(config)
    if not adresses:
        return
    navigateur = chemin_reel(config.get("navigateur", ""))
    if navigateur and os.path.isfile(navigateur):
        # Un seul appel : les adresses s'ouvrent comme des onglets d'une meme fenetre
        subprocess.Popen([navigateur, *adresses])
    else:
        for url in adresses:
            webbrowser.open_new_tab(url)
            time.sleep(0.6)     # laisse le navigateur respirer entre deux onglets


def ouvrir_dossier(config: dict) -> None:
    dossier = chemin_reel(config.get("dossier_cours", ""))
    if dossier and os.path.isdir(dossier):
        os.startfile(dossier)
        log(f"Dossier ouvert : {dossier}")
    else:
        log(f"Dossier de cours introuvable (ignore) : {dossier}")


def lancer_applications(config: dict) -> None:
    for app in config.get("applications", []):
        chemin = chemin_reel(app.get("chemin", ""))
        if os.path.isfile(chemin):
            subprocess.Popen([chemin], cwd=os.path.dirname(chemin))
            log(f"Application lancee : {app.get('nom', chemin)}")
        else:
            log(f"Application introuvable (ignoree) : {chemin}")


# ---------------------------------------------------------------------
#  Pomodoro : la logique (testable) ...
# ---------------------------------------------------------------------
def construire_phases(pomodoro: dict) -> list[tuple[str, int]]:
    """Donne la suite des phases : [('travail', 1500), ('pause', 300), ...] (en secondes).

    Chaque periode de travail est suivie d'une pause courte, sauf la
    derniere qui est suivie de la longue pause.
    """
    cycles = max(1, int(pomodoro["cycles"]))
    phases = []
    for i in range(1, cycles + 1):
        phases.append(("travail", int(pomodoro["travail"]) * 60))
        if i < cycles:
            phases.append(("pause", int(pomodoro["pause"]) * 60))
        else:
            phases.append(("longue_pause", int(pomodoro["longue_pause"]) * 60))
    return phases


def action_lampe(phase: str) -> str:
    """Quelle ambiance lampe.py doit appliquer pour chaque phase."""
    return "travail" if phase == "travail" else "pause"


def lampe(action: str, actif: bool) -> None:
    """Envoie une ambiance a la lampe, sans attendre ni afficher de fenetre."""
    if not actif:
        return
    script = DOSSIER / "lampe.py"
    if not script.exists():
        log(f"lampe.py introuvable a cote de cours.py : lampe ignoree")
        return
    drapeaux = getattr(subprocess, "CREATE_NO_WINDOW", 0)
    subprocess.Popen([sys.executable, str(script), action], creationflags=drapeaux)
    log(f"Lampe : {action}")


def instance_unique(port: int = 48713):
    """Evite deux minuteurs en meme temps : on 'reserve' un port local.

    Si le port est deja pris, c'est qu'un autre minuteur tourne. Windows
    libere le port tout seul quand le script se termine.
    """
    verrou = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    try:
        verrou.bind(("127.0.0.1", port))
    except OSError:
        verrou.close()
        return None
    return verrou


# ---------------------------------------------------------------------
#  ... et la fenetre du minuteur (tkinter)
# ---------------------------------------------------------------------
LIBELLES = {"travail": "Travail", "pause": "Pause", "longue_pause": "Longue pause"}
COULEURS = {            # (fond, texte)
    "travail":      ("#1f1f1f", "#ffffff"),
    "pause":        ("#1e5a3c", "#ffffff"),
    "longue_pause": ("#1e3f5a", "#ffffff"),
    "fin":          ("#1f1f1f", "#aaaaaa"),
}


def lancer_pomodoro(config: dict) -> None:
    import tkinter as tk

    reglages = config["pomodoro"]
    avec_lampe = bool(reglages.get("lampe", True))
    phases = construire_phases(reglages)
    cycles = max(1, int(reglages["cycles"]))

    verrou = instance_unique()
    if verrou is None:
        log("Un minuteur tourne deja : pas de second minuteur")
        return

    fenetre = tk.Tk()
    fenetre.title("Mode cours")
    fenetre.attributes("-topmost", True)
    fenetre.resizable(False, False)

    titre = tk.Label(fenetre, font=("Segoe UI", 14, "bold"), padx=36, pady=6)
    temps = tk.Label(fenetre, font=("Segoe UI", 42, "bold"), padx=36)
    detail = tk.Label(fenetre, font=("Segoe UI", 10), padx=36, pady=4)
    boutons = tk.Frame(fenetre)
    titre.pack(pady=(14, 0))
    temps.pack()
    detail.pack()
    boutons.pack(pady=(4, 14))

    # Fenetre en bas a droite de l'ecran principal
    fenetre.update_idletasks()
    x = fenetre.winfo_screenwidth() - fenetre.winfo_reqwidth() - 24
    y = fenetre.winfo_screenheight() - fenetre.winfo_reqheight() - 90
    fenetre.geometry(f"+{x}+{y}")

    etat = {"i": -1, "fin": 0.0, "reste": 0.0, "en_pause": False, "termine": False}

    def colorier(cle: str) -> None:
        fond, texte = COULEURS[cle]
        for w in (fenetre, titre, temps, detail, boutons):
            w.configure(bg=fond)
        for w in (titre, temps, detail):
            w.configure(fg=texte)

    def bip() -> None:
        if winsound:
            try:
                winsound.MessageBeep(winsound.MB_ICONASTERISK)
            except Exception:
                pass
        else:
            fenetre.bell()

    def phase_suivante() -> None:
        etat["i"] += 1
        if etat["i"] >= len(phases):
            terminer()
            return
        nom, duree = phases[etat["i"]]
        etat["fin"] = time.monotonic() + duree
        etat["en_pause"] = False
        periode = etat["i"] // 2 + 1
        colorier(nom)
        titre.configure(text=LIBELLES[nom])
        detail.configure(text=f"Cycle {periode} / {cycles}")
        lampe(action_lampe(nom), avec_lampe)
        log(f"Phase : {LIBELLES[nom]} ({duree // 60} min)")
        if etat["i"] > 0:
            bip()
            fenetre.lift()

    def terminer() -> None:
        etat["termine"] = True
        colorier("fin")
        titre.configure(text="Session terminee")
        temps.configure(text="Bravo !")
        detail.configure(text="Tu peux fermer cette fenetre")
        lampe("normal", avec_lampe)
        log("Session terminee")
        bip()

    def tic() -> None:
        if not etat["termine"] and not etat["en_pause"]:
            reste = int(etat["fin"] - time.monotonic() + 0.999)
            if reste <= 0:
                phase_suivante()
            else:
                temps.configure(text=f"{reste // 60:02d}:{reste % 60:02d}")
        fenetre.after(250, tic)

    def basculer_pause() -> None:
        if etat["termine"]:
            return
        if etat["en_pause"]:
            etat["fin"] = time.monotonic() + etat["reste"]
            etat["en_pause"] = False
            bouton_pause.configure(text="Pause")
        else:
            etat["reste"] = max(0.0, etat["fin"] - time.monotonic())
            etat["en_pause"] = True
            bouton_pause.configure(text="Reprendre")

    def passer() -> None:
        if not etat["termine"]:
            etat["en_pause"] = False
            etat["reste"] = 0.0
            bouton_pause.configure(text="Pause")
            phase_suivante()

    def fermer() -> None:
        # Fermer la fenetre = fin de session : la lampe revient au blanc neutre
        if not etat["termine"]:
            lampe("normal", avec_lampe)
        log("Minuteur ferme")
        fenetre.destroy()

    bouton_pause = tk.Button(boutons, text="Pause", width=11, command=basculer_pause)
    bouton_passer = tk.Button(boutons, text="Phase suivante", width=13, command=passer)
    bouton_pause.pack(side="left", padx=6)
    bouton_passer.pack(side="left", padx=6)
    fenetre.protocol("WM_DELETE_WINDOW", fermer)

    phase_suivante()
    tic()
    fenetre.mainloop()
    verrou.close()


# ---------------------------------------------------------------------
#  Programme principal
# ---------------------------------------------------------------------
def main() -> int:
    log("=== Mode cours ===")
    try:
        config = charger_config()
        ouvrir_sites(config)
        ouvrir_dossier(config)
        lancer_applications(config)
        if config["pomodoro"].get("actif", True):
            lancer_pomodoro(config)      # bloque jusqu'a la fermeture de la fenetre
        return 0
    except Exception as exc:
        log(f"ERREUR FATALE : {exc}")
        try:
            import ctypes
            ctypes.windll.user32.MessageBoxW(0, f"Erreur :\n\n{exc}", "Mode cours", 0x10)
        except Exception:
            pass
        return 1


if __name__ == "__main__":
    sys.exit(main())
