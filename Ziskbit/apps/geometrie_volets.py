# -*- coding: utf-8 -*-
"""Sauvegarde et restauration de la géométrie (position + taille) des volets.

Partage le fichier apps/volets-geometrie.json avec le volet MIDI :
    { "<cle du volet>": "largeurxhauteur+X+Y", ... }
La géométrie est mémorisée à la fermeture de la fenêtre principale et
restaurée à l'ouverture, pour retrouver le volet là où on l'a laissé.
"""
import json
from pathlib import Path

FICHIER = Path(__file__).resolve().with_name("volets-geometrie.json")


def lire():
    """Géométries mémorisées ({ cle: "WxH+X+Y" }), {} si illisible."""
    try:
        donnees = json.loads(FICHIER.read_text(encoding="utf-8"))
        return donnees if isinstance(donnees, dict) else {}
    except Exception:
        return {}


def restaurer(root, cle):
    """Applique la géométrie mémorisée pour ce volet, si elle existe."""
    geo = lire().get(cle)
    if not geo:
        return False
    try:
        root.geometry(str(geo))
        return True
    except Exception:
        return False


def sauvegarder(root, cle):
    """Mémorise la position et la taille courantes du volet."""
    try:
        geometries = lire()
        geometries[cle] = root.winfo_geometry()
        FICHIER.write_text(
            json.dumps(geometries, ensure_ascii=False, indent=2),
            encoding="utf-8")
    except Exception:
        pass


def brancher_fermeture(root, cle):
    """Sauvegarde la géométrie à la fermeture de la fenêtre principale.

    Chaîne avec un gestionnaire WM_DELETE_WINDOW existant le cas échéant
    ( Lampe, Vidéos Discord...), puis détruit la fenêtre.
    """
    ancien = root.wm_protocol("WM_DELETE_WINDOW")

    def fermer():
        sauvegarder(root, cle)
        if ancien:
            try:
                root.tk.call(ancien)
            except Exception:
                pass
        try:
            root.destroy()
        except Exception:
            pass

    root.protocol("WM_DELETE_WINDOW", fermer)


# --- Fenêtre VLC (caméra IP) -------------------------------------------
# VLC est une application externe (Qt) : sa fenêtre ne passe pas par
# tkinter. Le mode « --surveiller-vlc » lance une petite surveillance qui
# applique la géométrie mémorisée à l'ouverture de VLC, suit ses
# déplacements/redimensionnements, puis la sauvegarde à sa fermeture.

import ctypes
import re
import struct
import sys
import time
from ctypes import wintypes

_CLE_VLC = "camera-vlc"
_MUTEX_VLC = "Global\\ZiskbitGeometrieVLC"


class _PROCESSENTRY32W(ctypes.Structure):
    _fields_ = [
        ("dwSize", wintypes.DWORD),
        ("cntUsage", wintypes.DWORD),
        ("th32ProcessID", wintypes.DWORD),
        ("th32DefaultHeapID", ctypes.c_size_t),
        ("th32ModuleID", wintypes.DWORD),
        ("cntThreads", wintypes.DWORD),
        ("th32ParentProcessID", wintypes.DWORD),
        ("pcPriClassBase", ctypes.c_long),
        ("dwFlags", wintypes.DWORD),
        ("szExeFile", ctypes.c_wchar * 260),
    ]


def _vlc_pids():
    """PID des processus vlc.exe en cours."""
    kernel32 = ctypes.windll.kernel32
    pids = set()
    snapshot = kernel32.CreateToolhelp32Snapshot(2, 0)  # TH32CS_SNAPPROCESS
    if not snapshot or snapshot == -1:
        return pids
    entree = _PROCESSENTRY32W()
    entree.dwSize = ctypes.sizeof(entree)
    if kernel32.Process32FirstW(snapshot, ctypes.byref(entree)):
        while True:
            if entree.szExeFile.lower() == "vlc.exe":
                pids.add(entree.th32ProcessID)
            if not kernel32.Process32NextW(snapshot, ctypes.byref(entree)):
                break
    kernel32.CloseHandle(snapshot)
    return pids


_ENUMPROC = ctypes.WINFUNCTYPE(ctypes.c_bool, ctypes.c_void_p, ctypes.c_void_p)


def _fenetre_vlc():
    """HWND d'une fenêtre visible de VLC, ou None."""
    user32 = ctypes.windll.user32
    pids = _vlc_pids()
    if not pids:
        return None
    trouvees = []

    @_ENUMPROC
    def _enum(hwnd, _lparam):
        pid = wintypes.DWORD()
        user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
        if pid.value in pids and user32.IsWindowVisible(hwnd):
            if user32.GetWindowTextLengthW(hwnd) > 0:
                trouvees.append(hwnd)
        return True

    user32.EnumWindows(_enum, 0)
    return trouvees[0] if trouvees else None


def _rect(hwnd):
    """(largeur, hauteur, x, y) de la fenêtre, ou None."""
    r = ctypes.create_string_buffer(16)
    if not ctypes.windll.user32.GetWindowRect(hwnd, r):
        return None
    x0, y0, x1, y1 = struct.unpack("4i", r.raw)
    return (x1 - x0, y1 - y0, x0, y0)


def _geo_vers_rect(geo):
    m = re.match(r"^(\d+)x(\d+)([+-]\d+)([+-]\d+)$", str(geo).strip())
    if not m:
        return None
    return tuple(int(v) for v in m.groups())


def _appliquer_geo(hwnd, geo):
    rect = _geo_vers_rect(geo)
    if rect is None:
        return
    user32 = ctypes.windll.user32
    # Une fenêtre maximisée ou réduite ignore SetWindowPos : on la
    # restaure d'abord.
    if user32.IsZoomed(hwnd) or user32.IsIconic(hwnd):
        user32.ShowWindow(hwnd, 9)  # SW_RESTORE
    w, h, x, y = rect
    # SWP_NOZORDER | SWP_NOACTIVATE : sans voler le focus.
    user32.SetWindowPos(hwnd, 0, x, y, w, h, 0x0004 | 0x0010)


def _sauvegarder_rect(rect, cle):
    try:
        geometries = lire()
        geometries[cle] = "%dx%d+%d+%d" % rect
        FICHIER.write_text(
            json.dumps(geometries, ensure_ascii=False, indent=2),
            encoding="utf-8")
    except Exception:
        pass


def _journal_vlc(message):
    try:
        import os
        chemin = os.path.join(os.environ.get("TEMP", "."), "ziskbit-geo-vlc.log")
        with open(chemin, "a", encoding="utf-8") as flux:
            flux.write(time.strftime("%d/%m/%Y %H:%M:%S  ") + message + "\n")
    except Exception:
        pass


def surveiller_vlc():
    """Suit la fenêtre VLC : restaure sa géométrie à l'ouverture et la
    sauvegarde à la fermeture. Une seule instance (mutex nommé) ; ne
    réapplique la géométrie mémorisée que si VLC était fermé au départ
    (sinon on ne volterait pas la position courante d'une instance
    déjà ouverte via --one-instance)."""
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    ctypes.set_last_error(0)
    mutex = kernel32.CreateMutexW(None, False, _MUTEX_VLC)
    if not mutex or ctypes.get_last_error() == 183:  # ERROR_ALREADY_EXISTS
        _journal_vlc("surveillance déjà active, instance ignorée")
        return 0
    try:
        # On se base sur la FENÊTRE, pas sur le processus : VLC démarre
        # plus vite que Python, donc au lancement normal le processus
        # existe déjà mais sa fenêtre pas encore — il faut alors appliquer
        # la géométrie mémorisée. À l'inverse, si une fenêtre VLC est
        # déjà visible (reclic via --one-instance), on ne la vole pas.
        deja_ouverte = _fenetre_vlc() is not None
        geo = None if deja_ouverte else lire().get(_CLE_VLC)
        _journal_vlc("démarrage (fenêtre VLC déjà ouverte : %s, géométrie : %s)"
                     % (deja_ouverte, geo))
        vu = False
        applique = False
        dernier = None
        debut = time.time()
        while True:
            hwnd = _fenetre_vlc()
            if hwnd:
                vu = True
                rect = _rect(hwnd)
                if rect:
                    dernier = rect
                if geo and not applique:
                    _appliquer_geo(hwnd, geo)
                    # VLC redimensionne parfois à l'arrivée du flux :
                    # on réapplique une fois après son démarrage.
                    time.sleep(2.5)
                    if _fenetre_vlc():
                        _appliquer_geo(hwnd, geo)
                    applique = True
                    _journal_vlc("géométrie %s appliquée (HWND %s)" % (geo, hwnd))
            elif vu:
                if dernier:
                    _sauvegarder_rect(dernier, _CLE_VLC)
                    _journal_vlc("fermeture VLC, géométrie sauvée : %s"
                                 % ("%dx%d+%d+%d" % dernier))
                return 0
            elif time.time() - debut > 45:
                _journal_vlc("VLC ne s'est pas ouvert, surveillance terminée")
                return 0
            time.sleep(1.0)
    finally:
        kernel32.CloseHandle(mutex)


if __name__ == "__main__":
    if "--surveiller-vlc" in sys.argv:
        sys.exit(surveiller_vlc())
