#!/usr/bin/env python3
# =====================================================================
#  photos.py : importe les photos d'un dossier synchronise (telephone)
#
#  Principe :
#    - le telephone (Android) synchronise ses photos dans un dossier du PC
#      (Syncthing, OneDrive, etc.) ;
#    - ce script copie les nouveaux fichiers dans une phototheque rangee
#      par annee / mois, sans doublons ;
#    - il genere un album HTML et l'ouvre dans le navigateur.
#
#  Aucun cable n'est necessaire au moment de l'insertion de la disquette :
#  le telephone a deja synchronise ses photos en arriere-plan.
#
#  Configuration : photos.json (a cote de ce script)
#  Journal       : %TEMP%\photos.log
# =====================================================================

from __future__ import annotations

import argparse
import ctypes
import hashlib
import html
import json
import os
import re
import shutil
import sys
import time
from datetime import datetime
from pathlib import Path

try:
    from PIL import Image, ImageOps
except Exception as exc:  # Pillow absent
    Image = None
    ImageOps = None
    PIL_ERROR = exc
else:
    PIL_ERROR = None

# Support HEIC/HEIF si la dependance est installee
try:
    from pillow_heif import register_heif_opener
    register_heif_opener()
except Exception:
    pass

APP_NAME = "Photos"
DEFAULT_CONFIG = Path(__file__).with_name("photos.json")
LOG_PATH = Path(os.environ.get("TEMP", ".")) / "photos.log"

DEFAULT_CONFIG_DATA = {
    "sources": [
        r"%USERPROFILE%\Pictures\PhoneSync",
        {"path": r"%USERPROFILE%\Pictures\PhoneSync-Captures", "subfolder": "Captures"},
        {"path": r"T:\Pictures\Screenshots", "subfolder": "Captures"},
    ],
    "destination": r"%USERPROFILE%\Pictures\Phototheque",
    # Export des videos vers un dossier du serveur ("" pour desactiver).
    # Chaque video importee est aussi copiee a plat dans ce dossier.
    "videos_export": "",
    "open_album": True,
}

# Source WebDAV par defaut : les captures d'ecran lues DIRECTEMENT sur le
# telephone via le lecteur T:, sans aucune configuration cote telephone.
SOURCE_WEBDAV_DEFAUT = {"path": r"T:\Pictures\Screenshots", "subfolder": "Captures"}

IMAGE_EXTS = {".jpg", ".jpeg", ".png", ".heic", ".heif", ".webp", ".gif", ".bmp", ".tif", ".tiff"}
VIDEO_EXTS = {".mp4", ".mov", ".3gp", ".mkv", ".avi", ".m4v", ".webm"}


# ---------------------------------------------------------------------
#  Journal / interface
# ---------------------------------------------------------------------
def log(message: str) -> None:
    line = f"{datetime.now():%H:%M:%S}  {message}"
    try:
        LOG_PATH.parent.mkdir(parents=True, exist_ok=True)
        with LOG_PATH.open("a", encoding="utf-8") as fh:
            fh.write(line + "\n")
    except Exception:
        pass
    try:
        print(line)
    except Exception:
        pass


def message_box(message: str, error: bool = False) -> None:
    flags = 0x10 if error else 0x40  # MB_ICONERROR / MB_ICONINFORMATION
    try:
        ctypes.windll.user32.MessageBoxW(0, message, APP_NAME, flags)
    except Exception:
        pass


def toast(message: str, duration_ms: int = 3500) -> None:
    """Petite notification non modale en bas a droite (tkinter)."""
    try:
        import tkinter as tk

        root = tk.Tk()
        root.overrideredirect(True)
        root.attributes("-topmost", True)
        root.configure(bg="#1f1f1f")

        label = tk.Label(
            root,
            text=message,
            bg="#1f1f1f",
            fg="white",
            font=("Segoe UI", 10),
            padx=18,
            pady=12,
            justify="left",
        )
        label.pack()

        root.update_idletasks()
        width = root.winfo_width()
        height = root.winfo_height()
        screen_w = root.winfo_screenwidth()
        screen_h = root.winfo_screenheight()
        x = screen_w - width - 24
        y = screen_h - height - 60
        root.geometry(f"+{x}+{y}")

        root.after(duration_ms, root.destroy)
        root.mainloop()
    except Exception:
        pass


# ---------------------------------------------------------------------
#  Configuration
# ---------------------------------------------------------------------
def load_config(path: Path) -> dict:
    data = dict(DEFAULT_CONFIG_DATA)
    if path.exists():
        # utf-8-sig : tolere le BOM que Notepad peut ajouter
        with path.open("r", encoding="utf-8-sig") as fh:
            user = json.load(fh)
        if isinstance(user, dict):
            data.update(user)
        # Migration : ajoute la source WebDAV par defaut (captures via T:)
        # une seule fois, sans jamais ecraser les sources de l'utilisateur.
        if data.get("webdav_ajoute") is not True and data.get("webdav_defaut") is not False:
            if not _meme_chemin_present(data.get("sources", []), SOURCE_WEBDAV_DEFAUT["path"]):
                data["sources"] = list(data.get("sources", [])) + [dict(SOURCE_WEBDAV_DEFAUT)]
                log(f"Source captures du telephone ajoutee : {SOURCE_WEBDAV_DEFAUT['path']}")
            data["webdav_ajoute"] = True
            try:
                sauver_config(path, data)
            except OSError:
                pass
    else:
        path.parent.mkdir(parents=True, exist_ok=True)
        sauver_config(path, data)
        log(f"Configuration creee : {path}")

    sources = []
    for source in data.get("sources", []):
        if isinstance(source, dict):
            source = dict(source)
            source["path"] = chemin_etendu(source.get("path", ""))
            sources.append(source)
        else:
            sources.append(chemin_etendu(source))
    data["sources"] = sources
    data["destination"] = chemin_etendu(data.get("destination", ""))
    data["videos_export"] = chemin_etendu(data.get("videos_export", "") or "")
    return data


def chemin_etendu(texte) -> str:
    """Remplace %USERPROFILE%, %LOCALAPPDATA%... par leur valeur (comme cours.py)."""
    texte = os.path.expanduser(str(texte))
    return re.sub(r"%([A-Za-z_][A-Za-z0-9_]*)%",
                  lambda m: os.environ.get(m.group(1), m.group(0)), texte)


# ---------------------------------------------------------------------
#  Gestion des sources (utilisee par l'assistant telephone)
# ---------------------------------------------------------------------
def sauver_config(path: Path, data: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8") as fh:
        json.dump(data, fh, indent=2, ensure_ascii=False)
        fh.write("\n")


def _chemin_source(source) -> str:
    return str(source.get("path", "")) if isinstance(source, dict) else str(source)


def _meme_chemin(a: str, b: str) -> bool:
    normalise = lambda t: os.path.normcase(os.path.normpath(os.path.expandvars(str(t).strip().strip('"'))))
    return normalise(a) == normalise(b)


def _meme_chemin_present(sources: list, chemin: str) -> bool:
    return any(_meme_chemin(_chemin_source(s), chemin) for s in sources or [])


def lire_config_brute(path: Path | None = None) -> dict:
    """photos.json tel quel (sans developper les %VAR%), pour l'interface."""
    fichier = Path(path or DEFAULT_CONFIG)
    data = json.loads(json.dumps(DEFAULT_CONFIG_DATA))
    if fichier.exists():
        try:
            with fichier.open("r", encoding="utf-8-sig") as fh:
                user = json.load(fh)
            if isinstance(user, dict):
                data.update(user)
        except (OSError, ValueError):
            pass
    return data


def ajouter_source(chemin: str, sous_dossier: str = "", path: Path | None = None) -> str:
    """Ajoute un dossier d'import (ex : T:\\Pictures\\Screenshots) dans photos.json.

    Le dossier est lu directement sur le lecteur du telephone (T:) ou sur le
    PC (Syncthing) : aucune configuration n'est necessaire cote telephone.
    """
    fichier = Path(path or DEFAULT_CONFIG)
    chemin = str(chemin).strip().strip('"')
    if not chemin:
        raise ValueError("Le chemin du dossier est vide.")
    sous_dossier = str(sous_dossier or "").strip().strip("\\/").strip()
    data = lire_config_brute(fichier)
    if _meme_chemin_present(data.get("sources", []), chemin):
        return "Ce dossier est déjà dans la liste."
    data["sources"] = list(data.get("sources", [])) + (
        [{"path": chemin, "subfolder": sous_dossier}] if sous_dossier else [chemin]
    )
    sauver_config(fichier, data)
    return f"Dossier ajouté : {chemin}"


def retirer_source(chemin: str, path: Path | None = None) -> str:
    """Retire un dossier d'import de photos.json."""
    fichier = Path(path or DEFAULT_CONFIG)
    chemin = str(chemin).strip().strip('"')
    data = lire_config_brute(fichier)
    reste = [s for s in data.get("sources", []) if not _meme_chemin(_chemin_source(s), chemin)]
    if len(reste) == len(data.get("sources", [])):
        return "Ce dossier n'est pas dans la liste."
    data["sources"] = reste
    sauver_config(fichier, data)
    return f"Dossier retiré : {chemin}"


# ---------------------------------------------------------------------
#  Outils fichiers
# ---------------------------------------------------------------------
def sha256(path: Path, chunk_size: int = 1024 * 1024) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as fh:
        while True:
            chunk = fh.read(chunk_size)
            if not chunk:
                break
            digest.update(chunk)
    return digest.hexdigest()


def parse_date_text(value) -> datetime | None:
    if value is None:
        return None
    if isinstance(value, bytes):
        value = value.decode("utf-8", errors="ignore")
    text = str(value).strip().strip("\x00")
    match = re.match(r"(\d{4})[:\-](\d{2})[:\-](\d{2})[ T](\d{2}):(\d{2}):(\d{2})", text)
    if not match:
        return None
    try:
        return datetime(*[int(x) for x in match.groups()])
    except ValueError:
        return None


def date_from_filename(name: str) -> datetime | None:
    # IMG_20261130_123456.jpg, VID_20261130_123456.mp4, PXL_20261130_...
    match = re.search(r"(20\d{2})(\d{2})(\d{2})", name)
    if not match:
        return None
    try:
        return datetime(int(match.group(1)), int(match.group(2)), int(match.group(3)))
    except ValueError:
        return None


def get_media_date(path: Path) -> datetime:
    ext = path.suffix.lower()

    if ext in IMAGE_EXTS and Image is not None:
        try:
            with Image.open(path) as img:
                exif = img.getexif()
                value = exif.get(36867) or exif.get(306)  # DateTimeOriginal / DateTime
                if not value:
                    try:
                        value = exif.get_ifd(0x8769).get(36867)
                    except Exception:
                        value = None
                parsed = parse_date_text(value)
                if parsed:
                    return parsed
        except Exception:
            pass

    parsed = date_from_filename(path.name)
    if parsed:
        return parsed

    try:
        return datetime.fromtimestamp(path.stat().st_mtime)
    except Exception:
        return datetime.now()


def is_media(path: Path, extensions: set[str]) -> bool:
    return path.is_file() and path.suffix.lower() in extensions


def source_sort_key(name: str) -> tuple:
    """Priorite aux noms de camera (IMG_, VID_, PXL_...) avant les copies."""
    camera = bool(re.match(r"^(IMG|VID|PXL|MVIMG|Screenshot|DCIM)[_\-]", name, re.IGNORECASE))
    return (0 if camera else 1, name.lower())


def unique_target(folder: Path, name: str) -> Path:
    target = folder / name
    if not target.exists():
        return target
    stem = Path(name).stem
    suffix = Path(name).suffix
    index = 1
    while True:
        candidate = folder / f"{stem}_{index}{suffix}"
        if not candidate.exists():
            return candidate
        index += 1


def make_thumbnail(source: Path, thumb_path: Path, max_size: int = 520) -> bool:
    if Image is None or source.suffix.lower() not in IMAGE_EXTS:
        return False
    try:
        thumb_path.parent.mkdir(parents=True, exist_ok=True)
        with Image.open(source) as img:
            img = ImageOps.exif_transpose(img)
            if img.mode not in ("RGB", "L"):
                if img.mode in ("RGBA", "LA"):
                    background = Image.new("RGB", img.size, (255, 255, 255))
                    background.paste(img, mask=img.split()[-1])
                    img = background
                else:
                    img = img.convert("RGB")
            img.thumbnail((max_size, max_size))
            img.save(thumb_path, "JPEG", quality=82, optimize=True)
        return True
    except Exception as exc:
        log(f"  miniature impossible pour {source.name} : {exc}")
        return False


# ---------------------------------------------------------------------
#  Album HTML
# ---------------------------------------------------------------------
def build_album(items: list[dict], album_path: Path, destination: Path) -> Path:
    album_path.parent.mkdir(parents=True, exist_ok=True)
    now = datetime.now()
    total = len(items)
    photos = sum(1 for item in items if not item["video"])

    cards = []
    for item in sorted(items, key=lambda x: x["date"]):
        original = Path(item["dest"])
        rel_original = os.path.relpath(original, album_path.parent).replace("\\", "/")
        thumb_rel = None
        if item.get("thumb"):
            thumb_rel = os.path.relpath(Path(item["thumb"]), album_path.parent).replace("\\", "/")

        if thumb_rel:
            media = (
                f'<a href="{html.escape(rel_original)}" target="_blank">'
                f'<img src="{html.escape(thumb_rel)}" loading="lazy" alt=""></a>'
            )
        elif item["video"]:
            media = (
                f'<a class="placeholder video" href="{html.escape(rel_original)}" target="_blank">'
                f'<span>&#9654;</span><small>Vidéo</small></a>'
            )
        else:
            ext = original.suffix.upper().lstrip(".")
            media = (
                f'<a class="placeholder" href="{html.escape(rel_original)}" target="_blank">'
                f'<span>{html.escape(ext)}</span></a>'
            )

        cards.append(
            f'<figure>{media}<figcaption>{html.escape(original.name)}<br>'
            f'<small>{item["date"]:%d/%m/%Y}</small></figcaption></figure>'
        )

    document = f"""<!DOCTYPE html>
<html lang="fr">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Photos importées - {now:%d/%m/%Y %H:%M}</title>
<style>
  :root {{ color-scheme: dark; }}
  * {{ box-sizing: border-box; }}
  body {{ margin: 0; padding: 32px; background: #111; color: #eee;
         font-family: "Segoe UI", system-ui, sans-serif; }}
  header {{ max-width: 1400px; margin: 0 auto 28px; }}
  h1 {{ margin: 0 0 6px; font-size: 26px; font-weight: 600; }}
  p {{ margin: 0; color: #aaa; }}
  main {{ max-width: 1400px; margin: 0 auto; display: grid;
          grid-template-columns: repeat(auto-fill, minmax(220px, 1fr)); gap: 18px; }}
  figure {{ margin: 0; background: #1b1b1b; border-radius: 12px; overflow: hidden;
            border: 1px solid #2a2a2a; }}
  figure img {{ display: block; width: 100%; height: 220px; object-fit: cover;
                background: #000; transition: transform .2s; }}
  figure:hover img {{ transform: scale(1.03); }}
  figcaption {{ padding: 10px 12px 12px; font-size: 13px; color: #ddd;
                white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }}
  figcaption small {{ color: #888; }}
  .placeholder {{ display: flex; flex-direction: column; align-items: center;
                  justify-content: center; gap: 6px; height: 220px;
                  background: #181818; color: #888; text-decoration: none;
                  font-size: 28px; }}
  .placeholder small {{ font-size: 12px; color: #777; }}
  .placeholder.video span {{ color: #ff6b6b; }}
</style>
</head>
<body>
<header>
  <h1>Photos importées</h1>
  <p>{now:%d/%m/%Y %H:%M} — {total} fichier(s), dont {photos} photo(s).</p>
</header>
<main>
{''.join(cards)}
</main>
</body>
</html>
"""
    album_path.write_text(document, encoding="utf-8")
    return album_path


# ---------------------------------------------------------------------
#  Import
# ---------------------------------------------------------------------
def load_index(index_path: Path) -> dict:
    if not index_path.exists():
        return {"hashes": {}, "sources": {}}
    try:
        with index_path.open("r", encoding="utf-8-sig") as fh:
            data = json.load(fh)
        if not isinstance(data, dict):
            raise ValueError("format inattendu")
        data.setdefault("hashes", {})
        data.setdefault("sources", {})
        return data
    except Exception as exc:
        log(f"Index illisible, reinitialisation : {exc}")
        return {"hashes": {}, "sources": {}}


def save_index(index_path: Path, index: dict) -> None:
    index_path.parent.mkdir(parents=True, exist_ok=True)
    with index_path.open("w", encoding="utf-8") as fh:
        json.dump(index, fh, indent=2, ensure_ascii=False)
        fh.write("\n")


def info_source(source) -> tuple[Path, str]:
    """Une source peut etre un chemin simple ou un dict {"path": ..., "subfolder": ...}.

    Renvoie (chemin, sous-dossier de destination). Le sous-dossier, s'il est
    declare, separe les fichiers de cette source dans la phototheque
    (ex. "Captures" -> Phototheque\\Captures\\2026\\2026-01).
    """
    if isinstance(source, dict):
        sub = str(source.get("subfolder", "")).strip().strip("\\/").strip()
        if not sub or ".." in sub.split("\\") + sub.split("/") or Path(sub).is_absolute():
            sub = ""
        return Path(source.get("path", "")), sub
    return Path(source), ""


def run_import(config: dict, gui: bool = True) -> int:
    destination = Path(config.get("destination", ""))
    videos_export = str(config.get("videos_export", "") or "")
    extensions = IMAGE_EXTS | VIDEO_EXTS
    open_album = bool(config.get("open_album", True))

    if not destination:
        raise RuntimeError("La destination est vide dans photos.json.")

    destination.mkdir(parents=True, exist_ok=True)
    index_path = destination / "photos-index.json"
    index = load_index(index_path)
    known_hashes: dict = index["hashes"]
    known_sources: dict = index["sources"]

    existing_sources = []
    for source in config.get("sources", []):
        chemin, sub = info_source(source)
        if not chemin.exists():
            m_lettre = re.match(r"^([A-Za-z]):", str(chemin))
            if m_lettre and not os.path.exists(f"{m_lettre.group(1).upper()}:\\"):
                log(f"Lecteur {m_lettre.group(1).upper()}: non connecté (téléphone hors ligne ?) "
                    f"— source ignorée : {chemin}")
            else:
                log(f"Source introuvable (ignoree) : {chemin}")
            continue
        try:
            chemin.resolve().relative_to(destination.resolve())
            log(f"Source ignoree car incluse dans la destination : {chemin}")
            continue
        except ValueError:
            pass
        existing_sources.append((chemin, sub))

    if not existing_sources:
        premier = info_source(config.get("sources", [])[0])[0] if config.get("sources") else Path(r"%USERPROFILE%\Pictures\PhoneSync")
        message = (
            "Aucun dossier photo accessible.\n\n"
            f"- Dossier Syncthing : {premier}\n"
            "  (Syncthing le remplit quand le téléphone partage ses photos)\n"
            "- Dossiers du téléphone (T:) : connecte le téléphone d'abord\n"
            "  (assistant téléphone → « Connecter T: maintenant »).\n\n"
            "Tu peux aussi modifier photos.json a cote du script."
        )
        log(message.replace("\n", " "))
        if gui:
            message_box(message, error=True)
        return 2

    log(f"Import depuis : {', '.join(str(s) for s, _ in existing_sources)}")
    log(f"Destination : {destination}")

    imported: list[dict] = []
    scanned = 0
    skipped = 0

    for source, sub in existing_sources:
        scans_source = 0
        if not source.exists():
            log(f"  ? source absente ou non synchronisee : {source}")
        for root, dirs, files in os.walk(source):
            # Ne pas parcourir les dossiers de travail de la phototheque
            dirs[:] = [d for d in dirs if d not in {".thumbs", "Albums", "_albums"}]
            for name in sorted(files, key=source_sort_key):
                path = Path(root) / name
                if not is_media(path, extensions):
                    continue
                scanned += 1
                scans_source += 1

                try:
                    stat = path.stat()
                    fingerprint = f"{stat.st_size}:{int(stat.st_mtime)}"
                    key = str(path.resolve())
                    cached = known_sources.get(key)
                    if cached and cached.get("fingerprint") == fingerprint and cached.get("hash") in known_hashes:
                        skipped += 1
                        continue

                    digest = sha256(path)
                    if digest in known_hashes:
                        dest_rel = known_hashes[digest]
                        dest_path = destination / dest_rel
                        if dest_path.exists():
                            known_sources[key] = {"fingerprint": fingerprint, "hash": digest}
                            skipped += 1
                            continue

                    media_date = get_media_date(path)
                    folder = destination
                    if sub:
                        folder = folder / sub
                    folder = folder / f"{media_date:%Y}" / f"{media_date:%Y-%m}"
                    folder.mkdir(parents=True, exist_ok=True)
                    target = unique_target(folder, path.name)
                    shutil.copy2(path, target)

                    is_video = path.suffix.lower() in VIDEO_EXTS
                    thumb_path = None
                    if not is_video:
                        thumb_path = destination / ".thumbs" / f"{digest}.jpg"
                        if not thumb_path.exists():
                            make_thumbnail(target, thumb_path)
                    elif videos_export:
                        # Export video vers le dossier du serveur (a plat).
                        # En cas d'echec (serveur eteint, partage absent),
                        # l'import continue : la video reste dans la phototheque.
                        try:
                            export_dir = Path(videos_export)
                            export_dir.mkdir(parents=True, exist_ok=True)
                            export_target = unique_target(export_dir, path.name)
                            shutil.copy2(path, export_target)
                            log(f"    video exportee vers {export_target}")
                        except OSError as exc:
                            log(f"  ! export video impossible vers {videos_export} : {exc}")

                    dest_rel = str(target.relative_to(destination))
                    known_hashes[digest] = dest_rel
                    known_sources[key] = {"fingerprint": fingerprint, "hash": digest}
                    imported.append(
                        {
                            "source": str(path),
                            "dest": str(target),
                            "date": media_date,
                            "video": is_video,
                            "thumb": str(thumb_path) if thumb_path and thumb_path.exists() else None,
                        }
                    )
                    log(f"  + {path.name} -> {dest_rel}")
                    save_index(index_path, index)
                except Exception as exc:
                    log(f"  ! erreur sur {path} : {exc}")

        log(f"  Source {source.name}{(' -> ' + sub) if sub else ''} : {scans_source} fichier(s) media")

    save_index(index_path, index)
    log(f"Termine : {scanned} fichier(s) examine(s), {len(imported)} importe(s), {skipped} deja connu(s).")

    if imported:
        album_path = destination / "Albums" / f"{datetime.now():%Y-%m-%d_%H%M%S}.html"
        build_album(imported, album_path, destination)
        log(f"Album : {album_path}")
        if open_album:
            try:
                os.startfile(str(album_path))
            except Exception as exc:
                log(f"Ouverture de l'album impossible : {exc}")
        if gui and not open_album:
            toast(f"{len(imported)} nouvelle(s) photo(s) importee(s).")
        try:
            import notifications
            notifications.notifier(
                "Ziskbit - Photos",
                f"Import terminé : {len(imported)} nouveau(x) fichier(s) "
                f"dans {destination.name}.", service="photos")
        except Exception:
            pass
        return 0

    if gui:
        toast("Aucune nouvelle photo a importer.")
    return 0


# ---------------------------------------------------------------------
#  Programme principal
# ---------------------------------------------------------------------
def main() -> int:
    parser = argparse.ArgumentParser(description="Importe les photos du telephone synchronisees sur le PC.")
    parser.add_argument("--config", default=str(DEFAULT_CONFIG), help="Chemin du fichier photos.json")
    parser.add_argument("--no-gui", action="store_true", help="Aucune fenetre (tests / tache planifiee)")
    args = parser.parse_args()

    if Image is None:
        message = (
            "Pillow n'est pas installe.\n\n"
            "Ouvre PowerShell et lance :\n"
            "python -m pip install pillow pillow-heif"
        )
        log(f"Pillow manquant : {PIL_ERROR}")
        if not args.no_gui:
            message_box(message, error=True)
        return 3

    try:
        config = load_config(Path(args.config))
        log("=== Import photos ===")
        return run_import(config, gui=not args.no_gui)
    except Exception as exc:
        log(f"ERREUR FATALE : {exc}")
        if not args.no_gui:
            message_box(f"Erreur pendant l'import des photos :\n\n{exc}", error=True)
        return 1


if __name__ == "__main__":
    sys.exit(main())
