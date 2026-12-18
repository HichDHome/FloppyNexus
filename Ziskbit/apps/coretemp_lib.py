# -*- coding: utf-8 -*-
"""Lecture des capteurs Core Temp via sa mémoire partagée.

Core Temp (l'application de bureau) expose ses mesures dans le mapping
Windows « CoreTempMappingObjectEx » : c'est la même interface que lisent
ses plugins (Rainmeter…). Lecture en Python pur (ctypes), sans élévation,
en °C. Renvoie None si Core Temp n'est pas installé ou n'est pas lancé.

Structure « CoreTempSharedDataEx » (version 2), d'après l'interface publique
utilisée par les outils tiers (Rainmeter, Telegraf…).
"""

import ctypes
from ctypes import wintypes

FILE_MAP_READ = 0x0004


class _CoreTempSharedDataEx(ctypes.Structure):
    _fields_ = [
        ("ui_load", ctypes.c_uint32 * 256),
        ("ui_tj_max", ctypes.c_uint32 * 128),
        ("ui_core_cnt", ctypes.c_uint32),
        ("ui_cpu_cnt", ctypes.c_uint32),
        ("f_temp", ctypes.c_float * 256),
        ("f_vid", ctypes.c_float),
        ("f_cpu_speed", ctypes.c_float),
        ("f_fsb_speed", ctypes.c_float),
        ("f_multiplier", ctypes.c_float),
        ("s_cpu_name", ctypes.c_char * 100),
        ("uc_fahrenheit", ctypes.c_uint8),
        ("uc_delta_to_tj_max", ctypes.c_uint8),
        ("uc_tdp_supported", ctypes.c_uint8),
        ("uc_power_supported", ctypes.c_uint8),
        ("ui_struct_version", ctypes.c_uint32),
        ("ui_tdp", ctypes.c_uint32 * 128),
        ("f_power", ctypes.c_float * 128),
        ("f_multipliers", ctypes.c_float * 256),
    ]


def _declarer(kernel32):
    kernel32.OpenFileMappingW.restype = wintypes.HANDLE
    kernel32.OpenFileMappingW.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.LPCWSTR]
    kernel32.MapViewOfFile.restype = ctypes.c_void_p
    kernel32.MapViewOfFile.argtypes = [wintypes.HANDLE, wintypes.DWORD,
                                       wintypes.DWORD, wintypes.DWORD, ctypes.c_size_t]
    kernel32.UnmapViewOfFile.argtypes = [ctypes.c_void_p]
    kernel32.CloseHandle.argtypes = [wintypes.HANDLE]


def lire_infos_coretemp():
    """Infos Core Temp : {'nom', 'temperature' (max des cœurs, °C), 'mhz',
    'coeurs', 'puissance' (W)} ; None si Core Temp est absent ou muet."""
    kernel32 = ctypes.windll.kernel32
    _declarer(kernel32)
    h_map = h_vue = None
    try:
        h_map = kernel32.OpenFileMappingW(FILE_MAP_READ, False, "CoreTempMappingObjectEx")
        if not h_map:
            return None
        h_vue = kernel32.MapViewOfFile(h_map, FILE_MAP_READ, 0, 0, 0)
        if not h_vue:
            return None
        data = ctypes.cast(h_vue, ctypes.POINTER(_CoreTempSharedDataEx)).contents
        nb = data.ui_core_cnt
        if not 1 <= nb <= 256:
            return None
        # NaN et valeurs aberrantes exclus ; conversion °F si besoin.
        temps = [t for t in data.f_temp[:nb] if t == t and 0 < t < 150]
        if not temps:
            return None
        temperature = max(temps)
        if data.uc_fahrenheit:
            temperature = (temperature - 32) * 5 / 9
        mhz = data.f_cpu_speed
        if not (mhz == mhz and 0 < mhz < 10000):
            mhz = 0
        puissance = 0
        if data.uc_power_supported:
            w = data.f_power[0]
            if w == w and 0 < w < 1000:
                puissance = int(round(w))
        return {
            "nom": data.s_cpu_name.decode(errors="replace").strip("\x00 "),
            "temperature": int(round(temperature)),
            "mhz": int(round(mhz)),
            "coeurs": nb,
            "puissance": puissance,
        }
    except Exception:
        return None
    finally:
        try:
            if h_vue:
                kernel32.UnmapViewOfFile(h_vue)
            if h_map:
                kernel32.CloseHandle(h_map)
        except Exception:
            pass


def lire_temperature_coretemp():
    """Température CPU (max des cœurs, °C) ou None si indisponible."""
    infos = lire_infos_coretemp()
    if not infos:
        return None
    return infos["temperature"]
