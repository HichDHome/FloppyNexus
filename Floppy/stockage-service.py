# -*- coding: utf-8 -*-
"""Service autonome « Gestion réseau » de FloppyNexus.

Petit serveur HTTP local (aucune dépendance, bibliothèque standard seule) qui
expose l'espace libre des disques réseau du PC serveur pour le panneau
Rainmeter. Il n'a aucun lien avec le service C411 : il tourne seul, sur son
propre port.

Points d'accès (127.0.0.1 uniquement) :
    GET  /stockage  → « jtxt=...;jcalc=...;ptxt=...;pcalc=... » (format Rainmeter)
    GET  /status    → JSON d'état
    POST /arret     → arrête le service

Configuration facultative : %LOCALAPPDATA%\\FloppyNexus\\stockage.json
    {"port": 8415, "disques": {"J": "\\\\SERVEUR\\\\j", "P": "\\\\SERVEUR\\\\p"}}
"""

import json
import os
import shutil
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlparse

PORT = 8415
DISQUES = {"J": "\\\\SERVEUR\\j", "P": "\\\\SERVEUR\\p"}
INTERVALLE_CACHE = 10.0

FICHIER_CONFIG = os.path.join(
    os.environ.get("LOCALAPPDATA", os.path.expanduser("~")), "FloppyNexus", "stockage.json"
)
FICHIER_LOG = os.path.join(os.environ.get("TEMP", os.path.expanduser("~")), "floppynexus-stockage-service.log")

_verrou = threading.Lock()
_derniere_lecture = 0.0
_derniere_valeurs = {}


def charger_config() -> dict:
    port, disques = PORT, dict(DISQUES)
    try:
        with open(FICHIER_CONFIG, "r", encoding="utf-8") as f:
            data = json.load(f)
        port = int(data.get("port", PORT))
        for lettre, chemin in (data.get("disques") or {}).items():
            disques[str(lettre).upper()] = str(chemin)
    except (OSError, ValueError):
        pass
    return {"port": port, "disques": disques}


def ecrire_log(message: str) -> None:
    ligne = f"{time.strftime('%Y-%m-%d %H:%M:%S')} {message}\n"
    try:
        with open(FICHIER_LOG, "a", encoding="utf-8") as f:
            f.write(ligne)
    except OSError:
        pass


def infos_disque(chemin: str) -> tuple[str, int]:
    """(texte, pourcentage utilisé) pour un chemin réseau, via shutil."""
    try:
        usage = shutil.disk_usage(chemin)
    except OSError:
        return "Non connecté", 0
    if not usage.total:
        return "Non connecté", 0
    total_go = usage.total / (1024 ** 3)
    libre_go = usage.free / (1024 ** 3)
    texte = f"{libre_go:.1f} Go libres / {total_go:.0f} Go".replace(".", ",")
    return texte, int(round(100 - 100 * usage.free / usage.total))


def mesures(disques: dict) -> dict:
    """Lecture (avec cache de INTERVALLE_CACHE secondes) de tous les disques."""
    global _derniere_lecture, _derniere_valeurs
    with _verrou:
        if time.monotonic() - _derniere_lecture < INTERVALLE_CACHE and _derniere_valeurs:
            return dict(_derniere_valeurs)
        valeurs = {}
        for lettre in sorted(disques):
            texte, calc = infos_disque(disques[lettre])
            valeurs[f"{lettre.lower()}txt"] = texte
            valeurs[f"{lettre.lower()}calc"] = calc
        _derniere_lecture = time.monotonic()
        _derniere_valeurs = dict(valeurs)
        return valeurs


def corps_stockage(disques: dict) -> bytes:
    valeurs = mesures(disques)
    lettres = sorted({clef[:-3] for clef in valeurs if clef.endswith("txt")})
    corps = ";".join(
        f"{lettre}txt={valeurs[f'{lettre}txt']};{lettre}calc={valeurs[f'{lettre}calc']}"
        for lettre in lettres
    )
    return corps.encode("utf-8")


class ServiceHandler(BaseHTTPRequestHandler):
    config = {"port": PORT, "disques": dict(DISQUES)}
    serveur = None

    def log_message(self, format, *args):
        pass

    def _local_only(self) -> bool:
        return self.client_address[0] in ("127.0.0.1", "::1")

    def _send(self, code: int, body: bytes, ctype: str) -> None:
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def _json(self, code: int, data: dict) -> None:
        self._send(code, json.dumps(data).encode("utf-8"), "application/json; charset=utf-8")

    def do_GET(self):
        if not self._local_only():
            self._json(403, {"ok": False, "error": "Accès local uniquement."})
            return
        path = urlparse(self.path).path
        if path == "/stockage":
            self._send(200, corps_stockage(self.config["disques"]), "text/plain; charset=utf-8")
        elif path == "/status":
            self._json(200, {"service": "stockage", "ok": True, "disques": self.config["disques"]})
        else:
            self._json(404, {"ok": False, "error": "Introuvable."})

    def do_POST(self):
        if not self._local_only():
            self._json(403, {"ok": False, "error": "Accès local uniquement."})
            return
        path = urlparse(self.path).path
        if path == "/arret":
            self._json(200, {"ok": True, "arret": True})
            ecrire_log("Arrêt demandé via /arret.")
            threading.Thread(target=self.serveur.shutdown, daemon=True).start()
        else:
            self._json(404, {"ok": False, "error": "Introuvable."})


def main() -> None:
    config = charger_config()
    ServiceHandler.config = config
    serveur = ThreadingHTTPServer(("127.0.0.1", config["port"]), ServiceHandler)
    ServiceHandler.serveur = serveur
    ecrire_log(f"Service stockage démarré sur le port {config['port']} : {config['disques']}")
    try:
        serveur.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        serveur.server_close()
        ecrire_log("Service stockage arrêté.")


if __name__ == "__main__":
    main()
