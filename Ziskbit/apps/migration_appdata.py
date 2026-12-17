# -*- coding: utf-8 -*-
"""Migration unique des donnees : %LOCALAPPDATA%\\FloppyNexus -> %LOCALAPPDATA%\\Ziskbit.

Importe ce module au demarrage des applications qui lisent la configuration :
la premiere execution recopie l'ancien dossier de donnees, les suivantes ne
font rien. L'ancien dossier reste en place (preuve de migration), seul le
nouveau est utilise.
"""

import os
import shutil
from pathlib import Path


def migrer() -> Path:
    appdata = Path(os.environ.get("LOCALAPPDATA", str(Path.home())))
    ancien = appdata / "FloppyNexus"
    nouveau = appdata / "Ziskbit"
    if ancien.is_dir() and not nouveau.exists():
        try:
            shutil.copytree(ancien, nouveau)
        except OSError:
            pass
    return nouveau


migrer()
