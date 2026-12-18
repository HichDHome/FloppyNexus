# -*- coding: utf-8 -*-
"""telephone-surveillance.py — surveillance du téléphone, sans PowerShell.

Portage de l'action « surveiller » de telephone-disque.ps1 : boucle de 60 s
qui détecte le téléphone sur le réseau, monte le lecteur automatiquement et
déclenche l'import des nouvelles photos. Tournait en PowerShell permanent
(~80-120 Mo de RAM avec WinForms chargé) ; ici, bibliothèque standard
seulement, intégré au processus fusionné ziskbit-services.py.

Ce qui reste volontairement en PowerShell (actions interactives du menu,
ponctuelles, avec popups) : connecter, deconnecter, statut, partager —
telephone-disque.ps1 n'est donc pas supprimé.

Comportements préservés à l'identique :
    - mutex Local\\ZiskbitTelWatcher : une seule surveillance à la fois,
      l'ancien watcher PowerShell et celui-ci ne cohabitent pas ;
    - sortie propre si surveillance devient false dans telephone.json
      (le superviseur ne relance jamais un arrêt propre) ;
    - l'IP détectée ne remplace jamais une IP déjà enregistrée, et n'est
      mémorisée que si le serveur trouvé répond vraiment au PROPFIND
      WebDAV (une box ou une imprimante ne doit pas prendre sa place) ;
    - montage orphelin libéré avant chaque essai (erreur système 85),
      nouvelle tentative après libération sur erreurs 85 et 1219 ;
    - import auto déclenché à partir de 3 nouveaux fichiers, toutes
      sources de photos.json confondues, marqueur %TEMP%\\ziskbit-import-auto.txt ;
    - ballons de notification selon notifications.json (téléphone) ;
    - journal %TEMP%\\ziskbit-telephone.log (le même que le script PS).

Différence assumée : les ballons passent par un PowerShell one-shot
(rare, pic RAM transitoire d'une seconde ou deux) au lieu d'une icône
de notification résidente — c'est elle qui coûtait la RAM.
"""

import base64
import ctypes
import datetime
import http.client
import json
import os
import re
import socket
import subprocess
import sys
import threading
from concurrent.futures import ThreadPoolExecutor

DOSSIER = os.path.dirname(os.path.abspath(__file__))
if DOSSIER not in sys.path:
    sys.path.insert(0, DOSSIER)

CONFIG_PATH = os.path.join(DOSSIER, "telephone.json")
PHOTOS_PATH = os.path.join(DOSSIER, "photos.json")
MARQUEUR_PATH = os.path.join(
    os.environ.get("TEMP", DOSSIER), "ziskbit-import-auto.txt")
JOURNAL = os.path.join(
    os.environ.get("TEMP", DOSSIER), "ziskbit-telephone.log")

INTERVALLE = 60.0
Nouveaux_Minimum = 3
CRÉER_SANS_FENÊTRE = 0x08000000  # CREATE_NO_WINDOW

_verrou_journal = threading.Lock()
_arret = threading.Event()

# Partages SMB candidats (ordre du script PowerShell, dédoublé au vol).
PARTAGES_SMB = ("Internal", "sdcard", "storage", "Download", "DCIM",
                "Public", "root", "share")
# Chemins WebDAV candidats ("" = racine, en premier).
CHEMINS_DAV = ("", "dav", "sdcard", "Internal", "storage", "webdav")


def journaliser(message):
    ligne = "%s %s" % (datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
                       message)
    try:
        with _verrou_journal:
            with open(JOURNAL, "a", encoding="utf-8") as f:
                f.write(ligne + "\n")
    except OSError:
        pass


def demander_arret():
    """Arrêt gracieux, appelé par ziskbit-services.py (/arreter/telephone)."""
    _arret.set()


def lire_config():
    cfg = {"ip": "", "lecteur": "T:", "partage": "", "port": 8080,
           "utilisateur": "", "mot_de_passe": "", "phototheque": "",
           "surveillance": True, "import_auto": True}
    try:
        with open(CONFIG_PATH, "r", encoding="utf-8-sig") as f:
            data = json.load(f)
        for cle in ("ip", "lecteur", "partage", "utilisateur",
                    "mot_de_passe", "phototheque"):
            if data.get(cle):
                cfg[cle] = str(data[cle])
        if data.get("port"):
            cfg["port"] = int(data["port"])
        if data.get("surveillance") is not None:
            cfg["surveillance"] = bool(data["surveillance"])
        if data.get("import_auto") is not None:
            cfg["import_auto"] = bool(data["import_auto"])
    except (OSError, ValueError) as exc:
        journaliser("  -> configuration illisible : %s" % exc)
    return cfg


def enregistrer_config(cfg):
    # UTF-8 sans BOM, comme Save-Config du script PowerShell.
    try:
        with open(CONFIG_PATH, "w", encoding="utf-8") as f:
            json.dump(cfg, f, ensure_ascii=False, indent=2)
    except OSError as exc:
        journaliser("  -> enregistrement impossible : %s" % exc)


# ---------------------------------------------------------------- réseau ---

def test_port(adresse, port, delai_ms=300):
    try:
        with socket.create_connection(
                (adresse, port), timeout=delai_ms / 1000.0):
            return True
    except OSError:
        return False


def test_webdav(ip, port):
    """Un vrai serveur WebDAV répond au PROPFIND par 207 (accès libre) ou
    401 (identifiants requis) ; une box ou une imprimante répond autrement."""
    try:
        conn = http.client.HTTPConnection(ip, port, timeout=4)
        try:
            conn.request("PROPFIND", "/", headers={"Depth": "0"})
            reponse = conn.getresponse()
            reponse.read()
            return reponse.status in (200, 207, 401)
        finally:
            conn.close()
    except OSError:
        return False


def adresses_locales():
    ips = set()
    try:
        for infos in socket.getaddrinfo(socket.gethostname(), None,
                                        socket.AF_INET):
            ip = infos[4][0]
            if ip != "127.0.0.1" and not ip.startswith("169.254."):
                ips.add(ip)
    except OSError:
        pass
    return sorted(ips)


def candidats_arp():
    """Le téléphone parle déjà au PC (Syncthing) : la table ARP donne son
    IP sans balayage lourd. On ne garde que le même /24 qu'une adresse locale."""
    candidats = set()
    locales = adresses_locales()
    prefixes = {".".join(ip.split(".")[:3]) for ip in locales}
    try:
        resultat = subprocess.run(["arp", "-a"], capture_output=True,
                                  creationflags=CRÉER_SANS_FENÊTRE)
        texte = (resultat.stdout or b"").decode("cp850", "replace")
        for correspondance in re.finditer(
                r"^\s*(\d{1,3}(?:\.\d{1,3}){3})\s", texte, re.MULTILINE):
            ip = correspondance.group(1)
            if ip.endswith(".255") or ip == "224.0.0.0":
                continue
            if ".".join(ip.split(".")[:3]) in prefixes:
                candidats.add(ip)
    except OSError as exc:
        journaliser("  -> ARP indisponible : %s" % exc)
    return sorted(candidats)


def _port_ouvert(ip, port):
    return ip if test_port(ip, port, 80) else None


def trouver_telephone(port):
    for ip in candidats_arp():
        journaliser("  -> test SMB sur %s (port %d)" % (ip, port))
        if test_port(ip, port):
            return ip
    # Recours : balayage du sous-réseau local, en parallèle (le script PS
    # balayait en série à 80 ms par adresse, soit jusqu'à ~20 s par cycle).
    locales = adresses_locales()
    if not locales:
        return None
    base = ".".join(locales[0].split(".")[:3])
    locale = locales[0]
    cibles = ["%s.%d" % (base, n) for n in range(1, 255) if "%s.%d" % (base, n) != locale]
    try:
        with ThreadPoolExecutor(max_workers=48) as pool:
            resultats = pool.map(lambda ip: _port_ouvert(ip, port), cibles)
            for ip in resultats:
                if ip:
                    return ip
    except OSError:
        pass
    return None


# ------------------------------------------------------------ montage -----

def net_use(arguments):
    """net use écrit ses messages sur stdout et stderr : on capture tout,
    seul le code de sortie fait foi (comme Invoke-NetUse)."""
    try:
        resultat = subprocess.run(
            ["net", "use"] + list(arguments), capture_output=True,
            creationflags=CRÉER_SANS_FENÊTRE, timeout=45)
    except (OSError, subprocess.TimeoutExpired) as exc:
        return 1, str(exc)
    texte = (resultat.stdout or b"") + (resultat.stderr or b"")
    return resultat.returncode, texte.decode("cp850", "replace")


def assurer_webclient():
    """Le lecteur WebDAV de Windows (service WebClient) doit tourner pour
    les cibles http:// et \\\\IP@port\\... ; on le démarre si besoin."""
    try:
        resultat = subprocess.run(["sc", "query", "WebClient"],
                                  capture_output=True,
                                  creationflags=CRÉER_SANS_FENÊTRE)
        if b"RUNNING" in (resultat.stdout or b"").upper():
            return
        if subprocess.run(["net", "start", "WebClient"], capture_output=True,
                          creationflags=CRÉER_SANS_FENÊTRE).returncode == 0:
            return
        # Pas les droits : élévation UAC silencieuse, comme le script PS.
        ctypes.windll.shell32.ShellExecuteW(
            None, "runas", "powershell.exe",
            "-NoProfile -WindowStyle Hidden -Command Start-Service WebClient",
            None, 0)
    except OSError:
        pass


def lecteur_monte(lecteur):
    code, _ = net_use([lecteur])
    return code == 0


def arguments_connexion(cfg):
    arguments = ["/persistent:yes"]
    if cfg["utilisateur"]:
        arguments = ["/user:" + cfg["utilisateur"]]
        if cfg["mot_de_passe"]:
            arguments.append(cfg["mot_de_passe"])
        arguments.append("/persistent:yes")
    return arguments


def connecter_telephone(cfg, ip):
    """Essaie toutes les formes possibles (WebDAV http://, \\\\IP@port\\,
    SMB standard \\\\IP\\ sur le port 445) ; renvoie la cible qui marche."""
    lecteur_net = cfg["lecteur"].rstrip(":") + ":"
    cibles = []

    port_445 = cfg["port"] == 445 or test_port(ip, 445, 150)
    if port_445:
        for partage in dict.fromkeys(
                (cfg["partage"],) + PARTAGES_SMB):
            if partage:
                cibles.append("\\\\%s\\%s" % (ip, partage))
    if cfg["port"] != 445 and test_port(ip, cfg["port"], 400):
        assurer_webclient()
        for chemin in dict.fromkeys((cfg["partage"],) + CHEMINS_DAV):
            cible = "http://%s:%d/%s" % (ip, cfg["port"], chemin)
            cibles.append(cible.rstrip("/") + "/")

    # Un montage orphelin (invisible via Get-PSDrive) fait échouer tout
    # nouvel essai par « erreur système 85 » : on libère le lecteur d'abord.
    code, _ = net_use([lecteur_net])
    if code == 0:
        journaliser("  -> ancien montage %s détecté, libération..." % lecteur_net)
        net_use([lecteur_net, "/delete", "/y"])
    detail = ""
    for cible in cibles:
        journaliser("  -> essai %s" % cible)
        code, sortie = net_use([lecteur_net, cible] + arguments_connexion(cfg))
        if code == 0:
            return cible
        detail = sortie.strip().replace("\n", " ")
        if re.search(r"syst[èeé]me (85|1219)", detail):
            net_use([lecteur_net, "/delete", "/y"])
            code, sortie = net_use([lecteur_net, cible] + arguments_connexion(cfg))
            if code == 0:
                return cible
            detail = sortie.strip().replace("\n", " ")
    return None


# ------------------------------------------------------- notifications ----

def ballon(message, titre="Ziskbit · Téléphone"):
    try:
        chemin_notifs = os.path.join(
            os.environ.get("LOCALAPPDATA", ""), "Ziskbit", "notifications.json")
        with open(chemin_notifs, "r", encoding="utf-8-sig") as f:
            cfg_notifs = json.load(f)
        if cfg_notifs.get("telephone") is False:
            return
    except (OSError, ValueError):
        pass
    try:
        script = (
            "Add-Type -AssemblyName System.Windows.Forms;"
            "$n=New-Object System.Windows.Forms.NotifyIcon;"
            "$n.Icon=[System.Drawing.SystemIcons]::Information;"
            "$n.Visible=$true;"
            "$n.BalloonTipTitle='%s';$n.BalloonTipText='%s';"
            "$n.ShowBalloonTip(4000);Start-Sleep -Seconds 5;"
            "$n.Visible=$false" % (titre.replace("'", "''"),
                                   message.replace("'", "''")))
        encode = base64.b64encode(script.encode("utf-16-le")).decode("ascii")
        subprocess.Popen(
            ["powershell.exe", "-NoProfile", "-EncodedCommand", encode],
            creationflags=CRÉER_SANS_FENÊTRE,
            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    except OSError:
        pass


# ----------------------------------------------------------- import auto --

def lire_marqueur():
    try:
        with open(MARQUEUR_PATH, "r", encoding="utf-8-sig") as f:
            marque = datetime.datetime.fromisoformat(f.read().strip())
            if marque.tzinfo is not None:
                marque = marque.astimezone().replace(tzinfo=None)
            return marque
    except (OSError, ValueError):
        return datetime.datetime.min


def ecrire_marqueur():
    try:
        with open(MARQUEUR_PATH, "w", encoding="utf-8") as f:
            f.write(datetime.datetime.now().astimezone().isoformat())
    except OSError:
        pass


def lancer_import_photos():
    lanceur_silencieux = os.path.join(
        os.path.dirname(DOSSIER), "lanceur", "lance-silencieux.exe")
    photos_py = os.path.join(DOSSIER, "photos.py")
    if os.path.exists(lanceur_silencieux):
        subprocess.Popen([lanceur_silencieux, photos_py],
                         creationflags=CRÉER_SANS_FENÊTRE)
        return
    pythonw = os.path.join(os.path.dirname(DOSSIER),
                           "runtime", "Python", "pythonw.exe")
    if not os.path.exists(pythonw):
        pythonw = os.path.join(os.environ.get("LOCALAPPDATA", ""), "Programs",
                               "Python", "Python312", "pythonw.exe")
    if os.path.exists(pythonw):
        subprocess.Popen([pythonw, photos_py], creationflags=CRÉER_SANS_FENÊTRE)


def verifier_import_auto(cfg, photos_cfg):
    if cfg.get("import_auto") is False or not photos_cfg:
        return
    sources = []
    for source in photos_cfg.get("sources") or []:
        if isinstance(source, str):
            sources.append(os.path.expandvars(source))
        elif isinstance(source, dict) and source.get("path"):
            sources.append(os.path.expandvars(str(source["path"])))
    if not sources:
        return
    if not os.path.exists(MARQUEUR_PATH):
        ecrire_marqueur()
    marque = lire_marqueur()
    nouveaux = 0
    for source in sources:
        try:
            for racine, _dossiers, fichiers in os.walk(source):
                for nom in fichiers:
                    try:
                        if os.path.getmtime(
                                os.path.join(racine, nom)) > marque.timestamp():
                            nouveaux += 1
                    except OSError:
                        pass
        except OSError:
            pass
        if nouveaux >= Nouveaux_Minimum:
            break
    if nouveaux >= Nouveaux_Minimum:
        ballon("%d nouvelles photos détectées — import automatique…" % nouveaux)
        journaliser("Import auto : %d nouveaux fichiers." % nouveaux)
        lancer_import_photos()
        ecrire_marqueur()


# ---------------------------------------------------------------- boucle --

def main():
    # Une seule surveillance à la fois : l'ancien watcher PowerShell
    # (telephone-disque.ps1 -Action surveiller) utilise le même mutex.
    mutex = ctypes.windll.kernel32.CreateMutexW(None, False,
                                                "Local\\ZiskbitTelWatcher")
    if ctypes.windll.kernel32.GetLastError() == 183:  # ERROR_ALREADY_EXISTS
        return 0

    photos_cfg = None
    try:
        with open(PHOTOS_PATH, "r", encoding="utf-8-sig") as f:
            photos_cfg = json.load(f)
    except (OSError, ValueError):
        pass

    journaliser("surveiller : surveillance démarrée (Python, 60 s).")
    while not _arret.is_set():
        if _arret.wait(INTERVALLE):
            break
        try:
            cfg = lire_config()
            if cfg["surveillance"] is False:
                journaliser("surveiller : surveillance désactivée, arrêt propre.")
                return 0
            # Recharger photos.json à chaque cycle : les dossiers ajoutés
            # dans l'assistant téléphone sont pris en compte tout de suite.
            try:
                with open(PHOTOS_PATH, "r", encoding="utf-8-sig") as f:
                    photos_cfg = json.load(f)
            except (OSError, ValueError):
                pass

            ip = cfg["ip"]
            if not ip or not test_port(ip, cfg["port"]):
                ip = trouver_telephone(cfg["port"])
                # L'IP détectée ne remplace jamais une IP déjà enregistrée :
                # quand le serveur WebDAV du téléphone est momentanément
                # éteint, le balayage peut tomber sur un autre appareil.
                if ip and not cfg["ip"] and test_webdav(ip, cfg["port"]):
                    cfg["ip"] = ip
                    enregistrer_config(cfg)

            monte = lecteur_monte(cfg["lecteur"])
            if ip and not monte:
                cible = connecter_telephone(cfg, ip)
                if cible:
                    journaliser("Auto-montage %s: -> %s" % (cfg["lecteur"], cible))
                    ballon("Téléphone connecté sur %s: (%s)" % (cfg["lecteur"], cible))

            if (monte or ip) and photos_cfg:
                verifier_import_auto(cfg, photos_cfg)
        except Exception as exc:  # noqa: BLE001 — boucle de fond : tout intercepter
            journaliser("surveiller : %s" % exc)
    journaliser("surveiller : arrêt demandé.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
