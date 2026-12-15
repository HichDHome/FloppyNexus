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
    "sources": [r"C:\Users\Hichem\Pictures\PhoneSync"],
    "destination": r"C:\Users\Hichem\Pictures\Phototheque",
    "open_album": True,
}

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
    else:
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open("w", encoding="utf-8") as fh:
            json.dump(data, fh, indent=2, ensure_ascii=False)
        log(f"Configuration creee : {path}")

    data["sources"] = [str(s) for s in data.get("sources", [])]
    data["destination"] = str(data.get("destination", ""))
    return data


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


def run_import(config: dict, gui: bool = True) -> int:
    raw_sources = config.get("sources", [])
    raw_destination = config.get("destination", "")
    if not isinstance(raw_sources, list):
        raise RuntimeError("Le paramètre 'sources' doit être une liste de chemins.")
    if not isinstance(raw_destination, str) or not raw_destination.strip():
        raise RuntimeError("La destination est vide dans photos.json.")

    sources = [Path(s).expanduser() for s in raw_sources if isinstance(s, str) and s.strip()]
    destination = Path(raw_destination).expanduser()
    extensions = IMAGE_EXTS | VIDEO_EXTS
    open_album = bool(config.get("open_album", True))

    destination.mkdir(parents=True, exist_ok=True)
    index_path = destination / "photos-index.json"
    index = load_index(index_path)
    known_hashes: dict = index["hashes"]
    known_sources: dict = index["sources"]

    existing_sources = []
    for source in sources:
        if not source.exists():
            log(f"Source introuvable (ignoree) : {source}")
            continue
        try:
            source.resolve().relative_to(destination.resolve())
            log(f"Source ignoree car incluse dans la destination : {source}")
            continue
        except ValueError:
            pass
        existing_sources.append(source)

    if not existing_sources:
        message = (
            "Aucun dossier photo synchronise n'a ete trouve.\n\n"
            "Cree le dossier :\n"
            f"{sources[0] if sources else r'C:\\Users\\Hichem\\Pictures\\PhoneSync'}\n\n"
            "puis configure Syncthing (ou OneDrive) pour y envoyer les photos du telephone.\n"
            "Tu peux aussi modifier photos.json a cote du script."
        )
        log(message.replace("\n", " "))
        if gui:
            message_box(message, error=True)
        return 2

    log(f"Import depuis : {', '.join(str(s) for s in existing_sources)}")
    log(f"Destination : {destination}")

    imported: list[dict] = []
    scanned = 0
    skipped = 0

    for source in existing_sources:
        for root, dirs, files in os.walk(source):
            # Ne pas parcourir les dossiers de travail de la phototheque
            dirs[:] = [d for d in dirs if d not in {".thumbs", "Albums", "_albums"}]
            for name in sorted(files, key=source_sort_key):
                path = Path(root) / name
                if not is_media(path, extensions):
                    continue
                scanned += 1

                try:
                    stat = path.stat()
                    fingerprint = f"{stat.st_size}:{int(stat.st_mtime)}"
                    key = str(path.resolve())
                    cached = known_sources.get(key)
                    if cached and cached.get("fingerprint") == fingerprint:
                        cached_hash = cached.get("hash")
                        cached_rel = known_hashes.get(cached_hash) if cached_hash else None
                        cached_target = destination / cached_rel if cached_rel else None
                        # Le cache n'est valide que si la copie existe encore.
                        if cached_target is not None and cached_target.is_file():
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
                    folder = destination / f"{media_date:%Y}" / f"{media_date:%Y-%m}"
                    folder.mkdir(parents=True, exist_ok=True)
                    target = unique_target(folder, path.name)
                    shutil.copy2(path, target)

                    is_video = path.suffix.lower() in VIDEO_EXTS
                    thumb_path = None
                    if not is_video:
                        thumb_path = destination / ".thumbs" / f"{digest}.jpg"
                        if not thumb_path.exists():
                            make_thumbnail(target, thumb_path)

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
                except Exception as exc:
                    log(f"  ! erreur sur {path} : {exc}")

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
