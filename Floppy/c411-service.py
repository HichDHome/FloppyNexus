#!/usr/bin/env python3
"""Service local FloppyNexus pour piloter le moteur c411-autodl 2.7.x.

Le dépôt c411-autodl reste installé séparément. Ce module importe son moteur
et expose uniquement une API HTTP sur 127.0.0.1, protégée par un jeton local.
Aucun identifiant c411/qBittorrent n'est copié dans FloppyNexus.
"""
from __future__ import annotations

import json
import logging
import os
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlparse


APPDATA = Path(os.environ.get("LOCALAPPDATA", Path.home() / "AppData/Local"))
CONFIG_PATH = APPDATA / "FloppyNexus" / "c411-service.json"
STATUS_PATH = APPDATA / "FloppyNexus" / "c411-status.json"
SERVICE_LOG = Path(os.environ.get("TEMP", str(Path.home()))) / "floppynexus-c411-service.log"

ENGINE = None
CFG_ERRORS: list[str] = []
SERVICE_STATE = "demarrage"
LAST_ERROR = ""
STOP_EVENT = threading.Event()
HTTP_SERVER = None
TOKEN = ""
PORT = 8412
C411_ROOT: Path | None = None
LOG = logging.getLogger("floppynexus.c411")


def write_service_log(message: str) -> None:
    line = time.strftime("%Y-%m-%d %H:%M:%S") + " " + message
    try:
        SERVICE_LOG.parent.mkdir(parents=True, exist_ok=True)
        with SERVICE_LOG.open("a", encoding="utf-8") as stream:
            stream.write(line + "\n")
    except OSError:
        pass


def read_config() -> dict:
    if not CONFIG_PATH.is_file():
        raise RuntimeError(
            "Configuration FloppyNexus C411 absente. Utilise le menu "
            "« Configurer C411 » pour sélectionner le dossier c411-autodl."
        )
    data = json.loads(CONFIG_PATH.read_text(encoding="utf-8-sig"))
    root = Path(str(data.get("install_dir", ""))).expanduser()
    if not root.is_dir() or not (root / "c411_autodl.py").is_file() or not (root / "autodl").is_dir():
        raise RuntimeError("Dossier c411-autodl invalide : vérifie le chemin dans « Configurer C411 ».")
    token = str(data.get("token", ""))
    if len(token) < 32:
        raise RuntimeError("Jeton local invalide. Relance « Configurer C411 ».")
    port = int(data.get("port", 8412))
    if not 1024 <= port <= 65535:
        raise RuntimeError("Port local invalide dans c411-service.json.")
    return {"root": root.resolve(), "token": token, "port": port}


def snapshot() -> dict:
    if ENGINE is None:
        return {
            "service": SERVICE_STATE,
            "state": SERVICE_STATE,
            "version": "—",
            "paused": False,
            "ratio": None,
            "last_pass_at": None,
            "last_added": 0,
            "total_added": 0,
            "errors": 0,
            "last_error": LAST_ERROR or (" ; ".join(CFG_ERRORS) if CFG_ERRORS else ""),
        }
    try:
        data = ENGINE.snapshot()
    except Exception as exc:
        data = {"state": "erreur", "last_error": str(exc)}
    data["service"] = SERVICE_STATE
    if LAST_ERROR and not data.get("last_error"):
        data["last_error"] = LAST_ERROR
    return data


def write_status() -> None:
    STATUS_PATH.parent.mkdir(parents=True, exist_ok=True)
    data = snapshot()
    data["updated_at"] = time.time()
    temp = STATUS_PATH.with_suffix(".tmp")
    temp.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    temp.replace(STATUS_PATH)


def dashboard_html() -> bytes:
    page = r"""<!doctype html>
<html lang="fr"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>FloppyNexus · C411</title>
<style>
:root{color-scheme:light;--ink:#182742;--muted:#697791;--blue:#4960ee;--teal:#219991;--paper:#f8faff;--line:#dde4f0}
*{box-sizing:border-box}body{margin:0;padding:28px;background:#edf1fa;color:var(--ink);font:15px "Segoe UI",sans-serif}
main{max-width:760px;margin:auto;background:var(--paper);border:1px solid white;border-radius:22px;padding:26px;box-shadow:0 12px 35px #11224820}
h1{margin:0 0 6px;font-size:25px}p{color:var(--muted);margin:0 0 22px}.grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(180px,1fr));gap:12px}
article{background:white;border:1px solid var(--line);border-radius:15px;padding:16px;min-height:90px}
small{display:block;color:var(--muted);margin-bottom:8px}.value{font-size:20px;font-weight:650;overflow-wrap:anywhere}
#state{color:var(--teal)}#error{white-space:pre-wrap;color:#a33;margin-top:16px}
footer{margin-top:22px;color:var(--muted);font-size:12px}
</style></head><body><main><h1>FloppyNexus / C411</h1>
<p>Surveillance automatique · qBittorrent local · état actualisé toutes les 3 secondes</p>
<div class="grid">
<article><small>État du moteur</small><div class="value" id="state">Connexion…</div></article>
<article><small>Ratio c411</small><div class="value" id="ratio">—</div></article>
<article><small>Dernier passage</small><div class="value" id="last">—</div></article>
<article><small>Ajouts au dernier passage</small><div class="value" id="added">—</div></article>
<article><small>Total ajouté depuis démarrage</small><div class="value" id="total">—</div></article>
<article><small>Erreurs consécutives</small><div class="value" id="errors">—</div></article>
</div><div id="error"></div><footer>Interface locale uniquement · aucune commande n'est accessible depuis le réseau.</footer></main>
<script>
const el=id=>document.getElementById(id);
function date(v){if(!v)return "—";try{return new Date(v*1000).toLocaleString("fr-FR")}catch{return "—"}}
async function refresh(){try{const r=await fetch("/status",{cache:"no-store"});if(!r.ok)throw Error("Service indisponible");const s=await r.json();
const names={actif:"Actif",demarrage:"Démarrage",pause:"Suspendu",pause_ratio:"Pause ratio",passage:"Passage en cours",tache:"Tâche en cours",panne:"En panne",configuration_incomplete:"Configuration incomplète",arrete:"Arrêté"};
el("state").textContent=names[s.state]||s.state||"—";el("ratio").textContent=s.ratio==null?"—":Number(s.ratio).toFixed(2);
el("last").textContent=date(s.last_pass_at);el("added").textContent=s.last_added??"—";el("total").textContent=s.total_added??"—";el("errors").textContent=s.errors??"—";
el("error").textContent=s.last_error||"";}catch(e){el("state").textContent="Hors ligne";el("error").textContent=e.message}}
refresh();setInterval(refresh,3000);
</script></body></html>"""
    return page.encode("utf-8")


class Handler(BaseHTTPRequestHandler):
    server_version = "FloppyNexusC411/1.0"

    def log_message(self, fmt, *args):
        write_service_log("HTTP " + (fmt % args))

    def _send(self, code: int, body: bytes, content_type: str = "application/json; charset=utf-8"):
        self.send_response(code)
        self.send_header("Content-Type", content_type)
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _json(self, code: int, data: dict):
        self._send(code, json.dumps(data, ensure_ascii=False).encode("utf-8"))

    def _local_only(self) -> bool:
        return self.client_address[0] in ("127.0.0.1", "::1")

    def do_GET(self):
        if not self._local_only():
            self._json(403, {"ok": False, "error": "Accès local uniquement."})
            return
        path = urlparse(self.path).path
        if path == "/":
            self._send(200, dashboard_html(), "text/html; charset=utf-8")
        elif path == "/status":
            self._json(200, snapshot())
        elif path == "/rainmeter":
            s = snapshot()
            state = str(s.get("state", "hors_ligne")).replace(";", " ")
            ratio = "—" if s.get("ratio") is None else f"{float(s['ratio']):.2f}"
            last = "—" if not s.get("last_pass_at") else time.strftime("%d/%m %H:%M", time.localtime(s["last_pass_at"]))
            body = f"state={state};ratio={ratio};last={last}".encode("utf-8")
            self._send(200, body, "text/plain; charset=utf-8")
        else:
            self._json(404, {"ok": False, "error": "Introuvable."})

    def do_POST(self):
        if not self._local_only():
            self._json(403, {"ok": False, "error": "Accès local uniquement."})
            return
        supplied = self.headers.get("X-Floppy-Token", "")
        if not supplied or not __import__("hmac").compare_digest(supplied, TOKEN):
            self._json(403, {"ok": False, "error": "Jeton invalide."})
            return
        path = urlparse(self.path).path
        if path == "/action/arret":
            self._json(202, {"ok": True, "action": "arret"})
            threading.Thread(target=stop_service, name="arret-c411", daemon=True).start()
            return
        if ENGINE is None:
            self._json(409, {"ok": False, "error": LAST_ERROR or "Moteur non initialisé."})
            return
        actions = {"/action/pause": "pause", "/action/reprise": "reprise", "/action/passage": "passage"}
        if path in actions:
            ENGINE.submit(actions[path])
            self._json(202, {"ok": True, "action": actions[path]})
            return
        self._json(404, {"ok": False, "error": "Action inconnue."})


def stop_service() -> None:
    global SERVICE_STATE
    SERVICE_STATE = "arret"
    try:
        if ENGINE is not None:
            ENGINE.stop(timeout=60)
    except Exception as exc:
        write_service_log("Erreur à l'arrêt du moteur : " + str(exc))
    try:
        write_status()
    except Exception:
        pass
    STOP_EVENT.set()
    if HTTP_SERVER is not None:
        threading.Thread(target=HTTP_SERVER.shutdown, daemon=True).start()


def main() -> int:
    global ENGINE, CFG_ERRORS, SERVICE_STATE, LAST_ERROR, HTTP_SERVER, TOKEN, PORT, C411_ROOT
    try:
        cfg_file = read_config()
        C411_ROOT, TOKEN, PORT = cfg_file["root"], cfg_file["token"], cfg_file["port"]
        sys.path.insert(0, str(C411_ROOT))
        from autodl.cli import setup_logging
        from autodl.config import build_cfg
        from autodl.contexte import build_context
        from autodl.engine import Engine
        from autodl.reglages import ConfigStore

        os.chdir(C411_ROOT)
        # setup_logging crée son fichier dans donnees/ : garantir le dossier avant l'ouverture.
        (C411_ROOT / "donnees").mkdir(parents=True, exist_ok=True)
        setup_logging(False)
        store = ConfigStore()
        cfg, CFG_ERRORS = build_cfg(store.values())
        if CFG_ERRORS:
            SERVICE_STATE = "configuration_incomplete"
            LAST_ERROR = " ; ".join(CFG_ERRORS)
            write_service_log("Configuration incomplète : " + LAST_ERROR)
        else:
            interval = max(int(cfg.get("boucle") or 300), 1)
            context = build_context(cfg)
            ENGINE = Engine(cfg, interval=interval, ctx=context)
            ENGINE.start()
            SERVICE_STATE = "actif"
            write_service_log(f"Moteur c411-autodl démarré depuis {C411_ROOT} (intervalle {interval}s).")
    except Exception as exc:
        SERVICE_STATE = "erreur"
        LAST_ERROR = str(exc)
        write_service_log("Démarrage impossible : " + LAST_ERROR)

    try:
        write_status()
        HTTP_SERVER = ThreadingHTTPServer(("127.0.0.1", PORT), Handler)
        HTTP_SERVER.daemon_threads = True
        http_thread = threading.Thread(target=HTTP_SERVER.serve_forever, name="api-c411", daemon=True)
        http_thread.start()
        write_service_log(f"API locale disponible sur http://127.0.0.1:{PORT}/")
        while not STOP_EVENT.is_set():
            write_status()
            time.sleep(1)
        return 0
    except OSError as exc:
        LAST_ERROR = str(exc)
        SERVICE_STATE = "erreur"
        write_service_log("Serveur local indisponible : " + LAST_ERROR)
        try:
            write_status()
        except Exception:
            pass
        return 1
    finally:
        if ENGINE is not None and SERVICE_STATE != "arret":
            try:
                ENGINE.stop(timeout=60)
            except Exception:
                pass
        if HTTP_SERVER is not None:
            HTTP_SERVER.server_close()
        try:
            write_status()
        except Exception:
            pass


if __name__ == "__main__":
    raise SystemExit(main())
