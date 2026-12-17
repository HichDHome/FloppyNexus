# -*- coding: utf-8 -*-
"""Afficheur segmenté du boîtier (module Soeyi/U600, USB HID 0x5131:0x2007).

Ziskbit remplace l'application MARS GAMING (LCD-CS.exe) pour piloter l'écran
du boîtier : un thread écrit une fois par seconde le rapport HID de 65 octets
que l'écran décode (températures, fréquence CPU, puissances). Les mesures
viennent de LibreHardwareMonitor (WMI, comme pour le skin) et de nvidia-smi.
Aucune dépendance : accès USB direct via ctypes (SetupAPI + hid.dll + WriteFile).

Pour que l'écran reste à Ziskbit, l'autostart du logiciel du constructeur
(tâche planifiée « SoeyiAutomaticStartTask » qui lance LCD-CS.exe) doit rester
désactivé : deux contrôleurs écriraient leurs trames en concurrence.

Zones de l'écran (étiquettes en verre fixes) :
    - 2 chiffres du haut     : température CPU (°C)
    - 4 chiffres bas-gauche  : fréquence CPU (MHz)
    - 2 chiffres bas-droite  : température GPU (°C)

Protocole rétro-ingénieré (projet libre « u600-case-display », MIT) :
    [0]=0x00 (report ID), [1]=0x40 (constante), [2]=temp CPU (0-99),
    [3..4]=MHz CPU (u16 petit-boutiste), [6..7]=zone 4 chiffres (u16
    grand-boutiste, 0-9999), [9]=watts CPU, [10]=temp GPU (0-99),
    [11..12]=écho MHz, [17]=watts GPU, le reste à zéro.

Journal : %TEMP%\\ziskbit-lcd-soeyi.log
"""

import ctypes
from ctypes import wintypes
import os
import subprocess
import threading
import time

VID = 0x5131
PID = 0x2007
INTERVALLE_ECRITURE = 1.0
INTERVALLE_MESURES = 5.0
TACHE_LHM = "Ziskbit - LibreHardwareMonitor"
FICHIER_LOG = os.path.join(
    os.environ.get("TEMP", os.path.expanduser("~")), "ziskbit-lcd-soeyi.log"
)

_stop = threading.Event()
_verrou_relance = threading.Lock()
_derniere_relance_lhm = 0.0


def ecrire_log(message: str) -> None:
    try:
        with open(FICHIER_LOG, "a", encoding="utf-8") as fichier:
            fichier.write(f"{time.strftime('%Y-%m-%d %H:%M:%S')} {message}\n")
    except OSError:
        pass


# ---------------------------------------------------------------------------
# Accès USB HID (ctypes, bibliothèque standard seule)
# ---------------------------------------------------------------------------

class _GUID(ctypes.Structure):
    _fields_ = [
        ("Data1", ctypes.c_ulong),
        ("Data2", ctypes.c_ushort),
        ("Data3", ctypes.c_ushort),
        ("Data4", ctypes.c_ubyte * 8),
    ]


class _InterfaceData(ctypes.Structure):
    _fields_ = [
        ("cbSize", wintypes.DWORD),
        ("InterfaceClassGuid", _GUID),
        ("Flags", wintypes.DWORD),
        ("Reserved", ctypes.c_void_p),
    ]


class _Attributs(ctypes.Structure):
    _fields_ = [
        ("Size", wintypes.ULONG),
        ("VendorID", wintypes.USHORT),
        ("ProductID", wintypes.USHORT),
        ("VersionNumber", wintypes.USHORT),
    ]


_INVALIDE = ctypes.c_void_p(-1).value
_DIGCF_PRESENT = 0x2
_DIGCF_DEVICEINTERFACE = 0x10
_GENERIC_READ = 0x80000000
_GENERIC_WRITE = 0x40000000
_PARTAGE_LECTURE_ECRITURE = 0x3
_OUVRIR_EXISTANT = 3


def _charger_dll_hid():
    # Attention : ctypes.windll.hid peut charger un autre hid.dll (paquet pip
    # « hid » présent dans le PATH) ; on vise explicitement System32.
    dossier = os.path.join(os.environ.get("WINDIR", r"C:\Windows"), "System32")
    return ctypes.WinDLL(os.path.join(dossier, "hid.dll"))


def _chemins_hid() -> list[str]:
    """Chemins des interfaces HID présentes (SetupAPI, comme le projet Rust)."""
    hid = _charger_dll_hid()
    setupapi = ctypes.WinDLL("setupapi")
    kernel32 = ctypes.WinDLL("kernel32")

    hid.HidD_GetHidGuid.argtypes = [ctypes.POINTER(_GUID)]
    setupapi.SetupDiGetClassDevsW.argtypes = [
        ctypes.POINTER(_GUID), wintypes.LPCWSTR, wintypes.HWND, wintypes.DWORD,
    ]
    setupapi.SetupDiGetClassDevsW.restype = wintypes.HANDLE
    setupapi.SetupDiEnumDeviceInterfaces.argtypes = [
        wintypes.HANDLE, ctypes.c_void_p, ctypes.POINTER(_GUID),
        wintypes.DWORD, ctypes.POINTER(_InterfaceData),
    ]
    setupapi.SetupDiGetDeviceInterfaceDetailW.argtypes = [
        wintypes.HANDLE, ctypes.POINTER(_InterfaceData), ctypes.c_void_p,
        wintypes.DWORD, ctypes.POINTER(wintypes.DWORD), ctypes.c_void_p,
    ]
    setupapi.SetupDiDestroyDeviceInfoList.argtypes = [wintypes.HANDLE]
    kernel32.CreateFileW.argtypes = [
        wintypes.LPCWSTR, wintypes.DWORD, wintypes.DWORD, ctypes.c_void_p,
        wintypes.DWORD, wintypes.DWORD, wintypes.HANDLE,
    ]
    kernel32.CreateFileW.restype = wintypes.HANDLE
    hid.HidD_GetAttributes.argtypes = [
        wintypes.HANDLE, ctypes.POINTER(_Attributs),
    ]

    guid = _GUID()
    hid.HidD_GetHidGuid(ctypes.byref(guid))
    ensemble = setupapi.SetupDiGetClassDevsW(
        ctypes.byref(guid), None, None, _DIGCF_PRESENT | _DIGCF_DEVICEINTERFACE
    )
    if not ensemble or ctypes.c_void_p(ensemble).value == _INVALIDE:
        return []

    chemins = []
    donnees = _InterfaceData()
    donnees.cbSize = ctypes.sizeof(_InterfaceData)
    indice = 0
    while setupapi.SetupDiEnumDeviceInterfaces(
        ensemble, None, ctypes.byref(guid), indice, ctypes.byref(donnees)
    ):
        indice += 1
        taille = wintypes.DWORD(0)
        setupapi.SetupDiGetDeviceInterfaceDetailW(
            ensemble, ctypes.byref(donnees), None, 0, ctypes.byref(taille), None
        )
        if taille.value < 6:
            continue
        # Le tampon commence par le cbSize de la structure détail (8 en 64 bits)
        # suivi du chemin UTF-16 : le projet Rust procède exactement ainsi.
        tampon = (ctypes.c_ubyte * taille.value)()
        ctypes.memset(tampon, 0, taille.value)
        ctypes.memmove(
            tampon, ctypes.byref(ctypes.c_uint32(8 if ctypes.sizeof(ctypes.c_void_p) == 8 else 6)), 4
        )
        if not setupapi.SetupDiGetDeviceInterfaceDetailW(
            ensemble, ctypes.byref(donnees), tampon, taille.value, None, None
        ):
            continue
        adresse = ctypes.addressof(tampon) + 4
        try:
            chemins.append(ctypes.wstring_at(adresse))
        except (ValueError, OSError):
            continue
    setupapi.SetupDiDestroyDeviceInfoList(ensemble)
    return chemins


def ouvrir_peripherique():
    """Ouvre l'écran (VID/PID du module Soeyi) en écriture, ou None."""
    kernel32 = ctypes.WinDLL("kernel32")
    hid = _charger_dll_hid()
    kernel32.WriteFile.argtypes = [
        wintypes.HANDLE, ctypes.c_void_p, wintypes.DWORD,
        ctypes.POINTER(wintypes.DWORD), ctypes.c_void_p,
    ]
    kernel32.CloseHandle.argtypes = [wintypes.HANDLE]
    for chemin in _chemins_hid():
        handle = kernel32.CreateFileW(
            chemin, _GENERIC_READ | _GENERIC_WRITE,
            _PARTAGE_LECTURE_ECRITURE, None, _OUVRIR_EXISTANT, 0, None,
        )
        if not handle or ctypes.c_void_p(handle).value == _INVALIDE:
            handle = kernel32.CreateFileW(
                chemin, _GENERIC_WRITE,
                _PARTAGE_LECTURE_ECRITURE, None, _OUVRIR_EXISTANT, 0, None,
            )
        if not handle or ctypes.c_void_p(handle).value == _INVALIDE:
            continue
        attributs = _Attributs()
        attributs.Size = ctypes.sizeof(_Attributs)
        if hid.HidD_GetAttributes(handle, ctypes.byref(attributs)):
            if attributs.VendorID == VID and attributs.ProductID == PID:
                return handle
        kernel32.CloseHandle(handle)
    return None


def fermer_peripherique(handle) -> None:
    if handle:
        ctypes.WinDLL("kernel32").CloseHandle(handle)


def ecrire_trame(handle, trame: bytes) -> bool:
    kernel32 = ctypes.WinDLL("kernel32")
    kernel32.WriteFile.argtypes = [
        wintypes.HANDLE, ctypes.c_void_p, wintypes.DWORD,
        ctypes.POINTER(wintypes.DWORD), ctypes.c_void_p,
    ]
    ecrits = wintypes.DWORD(0)
    tampon = (ctypes.c_char * len(trame)).from_buffer_copy(trame)
    ok = kernel32.WriteFile(handle, tampon, len(trame), ctypes.byref(ecrits), None)
    return bool(ok) and ecrits.value == len(trame)


# ---------------------------------------------------------------------------
# Mesures (LibreHardwareMonitor via WMI + nvidia-smi)
# ---------------------------------------------------------------------------

def _clampler(valeur: int, maximum: int) -> int:
    if valeur < 0:
        return 0
    return min(valeur, maximum)


def _lire_lhm() -> dict:
    """Tous les capteurs utiles en UNE requête WMI (Temp/Clock/Power)."""
    mesures = {
        "cpu_temp": -1, "cpu_mhz": 0, "cpu_w": 0,
        "gpu_temp": -1, "gpu_mhz": 0, "gpu_w": 0, "lhm_ok": False,
    }
    requete = (
        "$ErrorActionPreference='SilentlyContinue';"
        "Get-CimInstance -Namespace root\\LibreHardwareMonitor -ClassName Sensor | "
        "ForEach-Object { \"{0}|{1}|{2}\" -f $_.SensorType,$_.Name,$_.Value }"
    )
    try:
        sortie = subprocess.run(
            ["powershell", "-NoProfile", "-Command", requete],
            capture_output=True, text=True, timeout=10,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        ).stdout
    except Exception:
        return mesures

    prio_cpu = 0
    for ligne in sortie.splitlines():
        morceaux = ligne.split("|", 2)
        if len(morceaux) != 3:
            continue
        type_capteur, nom, brut = morceaux
        try:
            # PowerShell en locale FR écrit les décimales avec une virgule.
            valeur = float(brut.replace(",", "."))
        except ValueError:
            continue
        valeur = int(round(valeur))
        n = nom.lower()
        if type_capteur == "Temperature":
            if "gpu" in n:
                if mesures["gpu_temp"] < 0 and "memory" not in n and "hot spot" not in n:
                    mesures["gpu_temp"] = valeur
            elif "cpu package" in n and prio_cpu < 3:
                mesures["cpu_temp"], prio_cpu = valeur, 3
            elif "tctl" in n and prio_cpu < 2:
                mesures["cpu_temp"], prio_cpu = valeur, 2
            elif "cpu" in n and prio_cpu < 2:
                mesures["cpu_temp"], prio_cpu = valeur, 2
            elif ("tdie" in n or "ccd" in n) and prio_cpu < 1:
                mesures["cpu_temp"], prio_cpu = valeur, 1
        elif type_capteur == "Clock":
            if "cpu" in n or "core" in n:
                if "bus" not in n:
                    mesures["cpu_mhz"] = max(mesures["cpu_mhz"], valeur)
            elif "gpu" in n and "core" in n:
                mesures["gpu_mhz"] = max(mesures["gpu_mhz"], valeur)
        elif type_capteur == "Power":
            if "gpu" in n:
                mesures["gpu_w"] = max(mesures["gpu_w"], valeur)
            elif "package" in n or "cpu" in n:
                mesures["cpu_w"] = max(mesures["cpu_w"], valeur)
    mesures["lhm_ok"] = bool(sortie.strip())
    return mesures


def _lire_nvidia(mesures: dict) -> None:
    """GPU via nvidia-smi (plus fiable et plus frais que le WMI)."""
    try:
        sortie = subprocess.run(
            ["nvidia-smi",
             "--query-gpu=temperature.gpu,power.draw,clocks.current.graphics",
             "--format=csv,noheader,nounits"],
            capture_output=True, text=True, timeout=6,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        ).stdout
        parties = sortie.strip().splitlines()[0].split(",")
        if len(parties) == 3:
            temp, puissance, frequence = (p.strip() for p in parties)
            temp = int(float(temp))
            if temp > 0:
                mesures["gpu_temp"] = temp
            if puissance and puissance not in ("N/A", "[N/A]", "[Not Supported]"):
                mesures["gpu_w"] = int(round(float(puissance)))
            if frequence and frequence not in ("N/A", "[N/A]", "[Not Supported]"):
                mesures["gpu_mhz"] = int(float(frequence))
    except Exception:
        pass


def lire_mesures() -> dict:
    """Un relevé complet, avec relance de LibreHardwareMonitor si nécessaire."""
    global _derniere_relance_lhm
    mesures = _lire_lhm()
    if not mesures["lhm_ok"]:
        with _verrou_relance:
            if time.time() - _derniere_relance_lhm > 600:
                _derniere_relance_lhm = time.time()
                relancer = True
                try:
                    deja_lance = "LibreHardwareMonitor.exe" in subprocess.run(
                        ["tasklist", "/fi", "IMAGENAME eq LibreHardwareMonitor.exe"],
                        capture_output=True, text=True, timeout=10,
                        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
                    ).stdout
                    relancer = not deja_lance
                except Exception:
                    pass
                if relancer:
                    ecrire_log("LibreHardwareMonitor absent : relance via la tâche planifiée.")
                    try:
                        subprocess.run(
                            ["schtasks", "/run", "/tn", TACHE_LHM],
                            capture_output=True, timeout=10,
                            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
                        )
                        time.sleep(12)
                        mesures = _lire_lhm()
                    except Exception:
                        pass
    _lire_nvidia(mesures)
    return mesures


# ---------------------------------------------------------------------------
# Trame + thread
# ---------------------------------------------------------------------------

def construire_trame(mesures: dict) -> bytes:
    trame = bytearray(65)
    trame[0] = 0x00  # report ID
    trame[1] = 0x40  # constante du protocole
    trame[2] = _clampler(mesures["cpu_temp"], 99)          # 2 chiffres du haut
    mhz = _clampler(mesures["cpu_mhz"], 9999)
    trame[3] = mhz & 0xFF                                   # u16 petit-boutiste
    trame[4] = (mhz >> 8) & 0xFF
    quatre = _clampler(mesures["cpu_mhz"], 9999)            # zone 4 chiffres
    trame[6] = (quatre >> 8) & 0xFF                         # u16 grand-boutiste
    trame[7] = quatre & 0xFF
    trame[9] = _clampler(mesures["cpu_w"], 255)             # watts CPU
    trame[10] = _clampler(mesures["gpu_temp"], 99)          # 2 chiffres bas-droite
    trame[11], trame[12] = trame[3], trame[4]               # écho MHz
    trame[17] = _clampler(mesures["gpu_w"], 255)            # watts GPU
    return bytes(trame)


def _boucle() -> None:
    handle = None
    mesures = None
    prochaine_mesure = 0.0
    echecs = 0
    while not _stop.is_set():
        try:
            maintenant = time.time()
            if mesures is None or maintenant >= prochaine_mesure:
                mesures = lire_mesures()
                prochaine_mesure = maintenant + INTERVALLE_MESURES
            if handle is None:
                handle = ouvrir_peripherique()
                if handle:
                    ecrire_log("Écran du boîtier connecté (VID 0x5131, PID 0x2007).")
            if handle is not None:
                if ecrire_trame(handle, construire_trame(mesures)):
                    echecs = 0
                else:
                    echecs += 1
                    if echecs >= 3:
                        fermer_peripherique(handle)
                        handle = None
                        ecrire_log("Écritures en échec : reconnexion prévue.")
            elif mesures["cpu_temp"] < 0 and mesures["gpu_temp"] < 0:
                ecrire_log("Aucune mesure disponible (ni LHM ni nvidia-smi).")
        except Exception as exc:
            ecrire_log(f"Erreur boucle écran : {exc}")
        _stop.wait(INTERVALLE_ECRITURE)
    fermer_peripherique(handle)


def demarrer() -> bool:
    """Démarre le thread d'affichage ; False si l'écran n'est pas détecté."""
    handle = ouvrir_peripherique()
    if not handle:
        ecrire_log("Écran du boîtier non détecté (VID 0x5131, PID 0x2007).")
        return False
    fermer_peripherique(handle)
    _stop.clear()
    threading.Thread(target=_boucle, name="ziskbit-lcd-soeyi", daemon=True).start()
    return True


def arreter() -> None:
    _stop.set()


if __name__ == "__main__":
    # Test autonome : python lcd-soeyi.py  (Ctrl+C pour arrêter)
    if demarrer():
        print("Écran du boîtier démarré. Ctrl+C pour arrêter.")
        try:
            while True:
                time.sleep(1)
        except KeyboardInterrupt:
            arreter()
    else:
        print("Écran du boîtier non détecté.")
