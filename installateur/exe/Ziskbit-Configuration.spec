# -*- mode: python ; coding: utf-8 -*-
# Spec PyInstaller pour Ziskbit.exe (volet Configuration).
#
# But : l'application apparait dans le Gestionnaire des taches sous son
# propre nom avec son icone, au lieu d'un python.exe generique.
#
# Rebuild :
#   powershell -File installateur\construire-exe.ps1
# ou directement depuis la racine du depot :
#   pyinstaller --noconfirm --distpath Ziskbit\apps --workpath installateur\exe\build installateur\exe\Ziskbit-Configuration.spec
#
# Sortie : Ziskbit\apps\Ziskbit.exe (reprise par preparer-build.ps1 -> NSIS).

import os

RACINE = os.path.abspath(os.path.join(SPECPATH, '..', '..'))
APPS = os.path.join(RACINE, 'Ziskbit', 'apps')

a = Analysis(
    [os.path.join(APPS, 'configuration_gui.py')],
    pathex=[APPS],
    binaries=[],
    datas=[(os.path.join(APPS, 'ziskbit-config.ico'), '.')],
    hiddenimports=[],
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[],
    noarchive=False,
)
pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    a.binaries,
    a.datas,
    [],
    name='Ziskbit',
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    upx_exclude=[],
    runtime_tmpdir=None,
    console=False,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
    icon=os.path.join(APPS, 'ziskbit-config.ico'),
    version=os.path.join(SPECPATH, 'ziskbit-version.txt'),
)
