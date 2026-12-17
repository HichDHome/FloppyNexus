# -*- coding: utf-8 -*-
"""Surveillance de la caméra IP : enregistrement par détection d'objets.

Lit le flux RTSP de la caméra, détecte avec un petit modèle YOLO
(cv2.dnn, CPU) et enregistre des clips MP4 selon des règles simples :

- une **personne** devant le portail → clip immédiat (dossier principal) ;
- un **animal** (chien, chat, oiseau…) → clip immédiat, dossier séparé
  ``animaux`` ;
- un **véhicule** n'est enregistré que s'il **s'arrête** (présent en
  continu au moins ``seuil_arret_vehicule`` secondes) — celui qui passe
  ne déclenche rien.

Une différence d'images sert de pré-filtre : le modèle ne tourne que
quand la scène bouge — sauf pendant un enregistrement, pour ne pas
perdre une personne restée immobile. Chaque clip démarre avec quelques
secondes d'avance (mémoire d'attente) et se termine quelques secondes
après la dernière détection. Les clips anciens sont purgés (âge et
taille maximum).

Réglages dans %LOCALAPPDATA%\\Ziskbit\\camera-surveillance.json,
partagé avec l'outil « Configuration ». Journal : %TEMP%.
"""

import ctypes
import json
import os
import sys
import time
from collections import deque
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
import erreurs  # noqa: E402

DOSSIER_CONFIG = Path(os.environ.get("LOCALAPPDATA", str(Path.home()))) / "Ziskbit"
FICHIER_CONFIG = DOSSIER_CONFIG / "camera-surveillance.json"
FICHIER_VERROU = DOSSIER_CONFIG / "camera-surveillance.lock"
FICHIER_ARRET = DOSSIER_CONFIG / "camera-surveillance.stop"
FICHIER_LOG = Path(os.environ.get("TEMP", str(DOSSIER_CONFIG))) / "ziskbit-camera-surveillance.log"

try:
    ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("Ziskbit.CameraSurveillance")
except Exception:
    pass

CONFIG_DEFAUT = {
    "actif": True,
    "stream_url": "rtsp://192.168.1.XXX:554/11",
    "dossier": "",           # vide = %LOCALAPPDATA%\Ziskbit\camera
    "sensibilite": 6,        # 1 (très sensible) … 20 (peu sensible)
    "avance_secondes": 3,
    "apres_secondes": 6,
    "seuil_arret_vehicule": 6,
    "jours_conservation": 7,
    "taille_max_mo": 2048,
    "confiance_detection": 0.45,
    # Taille minimale des boîtes détectées (en % de la hauteur de l'image) :
    # élimine les fausses détections minuscules au loin (rue, artefacts).
    "taille_personne_min": 8,
    "taille_animal_min": 5,
    "taille_vehicule_min": 15,
}

# Groupes d'objets COCO qui déclenchent l'enregistrement.
PERSONNE = {0}
ANIMAUX = {14, 15, 16, 17, 18, 19, 20, 21, 22, 23}          # oiseau … girafe
VEHICULES = {1, 2, 3, 5, 7}                                  # vélo, voiture, moto, bus, camion

CHEMIN_MODELE = Path(__file__).with_name("modeles") / "yolov8n.onnx"

# Noms français des animaux COCO (classes 14 à 23).
NOMS_ANIMAUX = {
    14: "oiseau", 15: "chat", 16: "chien", 17: "cheval", 18: "mouton",
    19: "vache", 20: "elephant", 21: "ours", 22: "zebre", 23: "girafe",
}


def journaliser(message):
    ligne = "{0:%d/%m/%Y %H:%M:%S}  {1}".format(datetime.now(), message)
    try:
        print(ligne, flush=True)
    except OSError:
        pass
    try:
        if FICHIER_LOG.exists() and FICHIER_LOG.stat().st_size > 1_000_000:
            texte = FICHIER_LOG.read_text(encoding="utf-8", errors="replace")
            FICHIER_LOG.write_text(texte[len(texte) // 2:], encoding="utf-8")
        with FICHIER_LOG.open("a", encoding="utf-8") as log:
            log.write(ligne + "\n")
    except OSError:
        pass


def lire_config():
    config = dict(CONFIG_DEFAUT)
    try:
        config.update(json.loads(FICHIER_CONFIG.read_text(encoding="utf-8")))
    except (OSError, ValueError):
        pass
    return config


def ecrire_config_defaut():
    if not FICHIER_CONFIG.exists():
        try:
            DOSSIER_CONFIG.mkdir(parents=True, exist_ok=True)
            FICHIER_CONFIG.write_text(
                json.dumps(CONFIG_DEFAUT, ensure_ascii=False, indent=2), encoding="utf-8")
        except OSError:
            pass


def dossier_clips(config):
    if config.get("dossier"):
        return Path(config["dossier"])
    return DOSSIER_CONFIG / "camera"


def pid_vivant(pid):
    if pid <= 0:
        return False
    try:
        kernel32 = ctypes.windll.kernel32
        handle = kernel32.OpenProcess(0x1000, False, pid)  # QUERY_LIMITED_INFORMATION
        if handle:
            kernel32.CloseHandle(handle)
            return True
        return False
    except Exception:
        return False


def verifier_instance_unique():
    """Vrai si on peut démarrer ; pose le verrou au passage."""
    try:
        DOSSIER_CONFIG.mkdir(parents=True, exist_ok=True)
        if FICHIER_VERROU.exists():
            try:
                ancien = int(FICHIER_VERROU.read_text(encoding="ascii").strip())
            except (OSError, ValueError):
                ancien = 0
            if ancien != os.getpid() and pid_vivant(ancien):
                return False
        FICHIER_VERROU.write_text(str(os.getpid()), encoding="ascii")
        return True
    except OSError:
        return True  # verrou indisponible : on tente quand même


def retirer_verrou():
    try:
        if FICHIER_VERROU.exists():
            if FICHIER_VERROU.read_text(encoding="ascii").strip() == str(os.getpid()):
                FICHIER_VERROU.unlink()
    except OSError:
        pass


def demander_arret():
    try:
        FICHIER_ARRET.write_text("", encoding="ascii")
        return True
    except OSError:
        return False


def arret_demande():
    try:
        if FICHIER_ARRET.exists():
            FICHIER_ARRET.unlink()
            return True
    except OSError:
        pass
    return False


class EcrivainClip:
    """Un clip en cours : tampon d'avance, écriture, finalisation."""

    def __init__(self, chemin, tampon_jpeg, fps, taille, espece=None, proba=None):
        import cv2
        self.debut = time.time()
        self.espece = espece          # nom français (clips d'animaux)
        self.proba = proba            # meilleure confiance vue (0-1)
        self.chemin_temporaire = chemin.with_name(chemin.stem + ".part.mp4")
        self.chemin_final = chemin
        self.ecrivain = cv2.VideoWriter(str(self.chemin_temporaire),
                                        cv2.VideoWriter_fourcc(*"mp4v"),
                                        fps, taille)
        self.actif = self.ecrivain.isOpened()
        if self.actif:
            for jpeg in tampon_jpeg:
                image = cv2.imdecode(jpeg, cv2.IMREAD_COLOR)
                if image is not None:
                    self.ecrivain.write(image)

    def ecrire(self, image):
        if self.actif:
            self.ecrivain.write(image)

    def cloturer(self):
        if self.actif:
            self.ecrivain.release()
            self.actif = False
            try:
                self.chemin_temporaire.replace(self.chemin_final)
            except OSError as exc:
                journaliser("  -> finalisation impossible : " + erreurs.court(exc))
                return None
            if self.espece and self.proba:
                # Nom demandé : « chat - 87%.mp4 » (espèce - probabilité).
                pourcent = int(round(self.proba * 100))
                base = "{0} - {1}%".format(self.espece, pourcent)
                cible = self.chemin_final.with_name(base + ".mp4")
                numero = 2
                try:
                    while cible.exists():
                        cible = self.chemin_final.with_name(
                            "{0} - {1}% - {2}.mp4".format(self.espece, pourcent, numero))
                        numero += 1
                    self.chemin_final.replace(cible)
                    self.chemin_final = cible
                except OSError as exc:
                    journaliser("  -> renommage impossible : " + erreurs.court(exc))
            return self.chemin_final
        return None


def purger_clips(dossier, jours, taille_max_mo):
    """Supprime les clips trop vieux, puis les plus anciens si dépassement."""
    if not dossier.is_dir():
        return
    limite = time.time() - max(1, jours) * 86400
    restants = []
    try:
        for chemin in dossier.rglob("*.mp4"):
            etat = chemin.stat()
            if etat.st_mtime < limite:
                chemin.unlink()
            else:
                restants.append((etat.st_mtime, etat.st_size, chemin))
    except OSError:
        pass
    total = sum(taille for _, taille, _ in restants)
    taille_max = max(64, taille_max_mo) * 1024 * 1024
    for _, taille, chemin in sorted(restants):
        if total <= taille_max:
            break
        try:
            chemin.unlink()
            total -= taille
            journaliser("  -> purge (taille) : " + chemin.name)
        except OSError:
            pass


class Surveillant:
    def __init__(self, config):
        self.config = config
        self.arreter = False

    def demander_arret(self):
        self.arreter = True

    def charger_modele(self):
        import cv2
        if not CHEMIN_MODELE.is_file():
            raise FileNotFoundError(f"Modèle de détection introuvable : {CHEMIN_MODELE}")
        return cv2.dnn.readNetFromONNX(str(CHEMIN_MODELE))

    def analyser(self, reseau, image, confiance_min):
        """Renvoie [(identifiant COCO, confiance, hauteur % de l'image)] après NMS."""
        import cv2
        import numpy as np
        blob = cv2.dnn.blobFromImage(image, 1 / 255.0, (416, 416),
                                     swapRB=True, crop=False)
        reseau.setInput(blob)
        prediction = reseau.forward(reseau.getUnconnectedOutLayersNames())[0][0]
        transposition = prediction.T                       # (n_boites, 84)
        xywh = transposition[:, :4]
        scores = transposition[:, 4:]
        identifiants = scores.argmax(axis=1)
        confiances = scores.max(axis=1)
        retenus = np.flatnonzero(confiances >= confiance_min)
        if retenus.size == 0:
            return []
        boites = [[float(cx - l / 2), float(cy - h / 2), float(l), float(h)]
                  for cx, cy, l, h in xywh[retenus]]
        indices = cv2.dnn.NMSBoxes(boites, confiances[retenus].tolist(),
                                   confiance_min, 0.45)
        if len(indices) == 0:
            return []
        hauteur_image = image.shape[0]
        return [(int(identifiants[i]), float(confiances[i]),
                 float(xywh[i][3]) / hauteur_image * 100)
                for i in np.array(indices).flatten()]

    def boucle(self):
        import cv2
        import numpy as np

        config = self.config
        url = config.get("stream_url", "")
        if not url:
            journaliser("Aucune stream_url configurée : service en veille.")
            return
        os.environ["OPENCV_FFMPEG_CAPTURE_OPTIONS"] = "rtsp_transport;tcp"

        reseau = self.charger_modele()
        confiance_min = float(config.get("confiance_detection", 0.45))
        sensibilite = max(1, min(20, int(config.get("sensibilite", 6))))
        ratio_mouvement = 0.002 + (sensibilite - 1) * 0.004
        avance = max(0, int(config.get("avance_secondes", 3)))
        apres = max(1, int(config.get("apres_secondes", 6)))
        seuil_vehicule = max(2, int(config.get("seuil_arret_vehicule", 6)))
        dossier = dossier_clips(config)
        dossier_animaux = dossier / "animaux"
        for dossier_cree in (dossier, dossier_animaux):
            dossier_cree.mkdir(parents=True, exist_ok=True)

        journaliser(f"Surveillance démarrée : {url} (sensibilité {sensibilite}, "
                    f"clips dans {dossier})")

        cadence = 12.0            # images par seconde écrites dans les clips
        pas_ecriture = 2          # 1 image écrite sur 2 reçues (25 → 12,5)
        tampon = deque(maxlen=max(4, int(avance * cadence)))
        compteur_image = 0

        capture = None
        gris_precedent = None
        horloge_analyse = 0.0
        derniere_vue = {"presence": 0.0, "animaux": 0.0, "vehicule": 0.0}
        vehicule_depuis = 0.0
        clips = {}
        derniere_purge = time.time()

        try:
            while not self.arreter:
                if capture is None or not capture.isOpened():
                    capture = cv2.VideoCapture(url)
                    if not capture.isOpened():
                        journaliser("  -> flux RTSP injoignable, nouvel essai dans 10 s")
                        for _ in range(100):
                            if self.arreter:
                                break
                            time.sleep(0.1)
                        continue
                    gris_precedent = None
                    journaliser("  -> flux RTSP ouvert")

                ok, image = capture.read()
                if not ok:
                    journaliser("  -> flux interrompu, reconnexion")
                    capture.release()
                    capture = None
                    continue

                maintenant = time.time()
                compteur_image += 1

                # pré-roll : moitié des images, compressées en mémoire
                if compteur_image % pas_ecriture == 0:
                    ok_jpeg, jpeg = cv2.imencode(".jpg", image, [cv2.IMWRITE_JPEG_QUALITY, 80])
                    if ok_jpeg:
                        tampon.append(jpeg)

                en_cours = bool(clips)
                tick = maintenant - horloge_analyse >= 0.4
                if not tick:
                    self.ecrire_clips_actifs(clips, image, compteur_image,
                                             pas_ecriture, maintenant, derniere_vue, apres)
                    continue
                horloge_analyse = maintenant

                gris = cv2.cvtColor(
                    cv2.resize(image, (320, max(1, int(320 * image.shape[0] / max(1, image.shape[1]))))),
                    cv2.COLOR_BGR2GRAY)
                gris = cv2.GaussianBlur(gris, (5, 5), 0)
                mouvement = 0.0
                if gris_precedent is not None:
                    difference = cv2.absdiff(gris, gris_precedent)
                    _, seuillee = cv2.threshold(difference, 25, 255, cv2.THRESH_BINARY)
                    mouvement = float(np.count_nonzero(seuillee)) / seuillee.size
                gris_precedent = gris

                groupes = set()
                # YOLO : si la scène bouge, ou si un clip est en cours
                # (une personne immobile ne fait presque pas de différence).
                if mouvement >= ratio_mouvement or en_cours:
                    tailles_min = {
                        "presence": max(1, float(config.get("taille_personne_min", 8))),
                        "animaux": max(1, float(config.get("taille_animal_min", 5))),
                        "vehicule": max(1, float(config.get("taille_vehicule_min", 15))),
                    }
                    detections = self.analyser(reseau, image, confiance_min)
                    for identifiant, confiance, hauteur_pct in detections:
                        if identifiant in PERSONNE and hauteur_pct >= tailles_min["presence"]:
                            groupes.add("presence")
                        elif identifiant in ANIMAUX and hauteur_pct >= tailles_min["animaux"]:
                            groupes.add("animaux")
                        elif identifiant in VEHICULES and hauteur_pct >= tailles_min["vehicule"]:
                            groupes.add("vehicule")

                    # Meilleure détection d'animal : sert au nom du clip
                    # (« chat - 87%.mp4 »), mise à jour tant que le clip dure.
                    best_conf = best_gid = None
                    if "animaux" in groupes:
                        best_conf, best_gid = max(
                            (conf, gid) for gid, conf, _h in detections if gid in ANIMAUX)
                        clip_animal = clips.get("animaux")
                        if clip_animal is not None and (clip_animal.proba or 0) < best_conf:
                            clip_animal.proba = best_conf
                            clip_animal.espece = NOMS_ANIMAUX.get(best_gid, "animal")

                    if "vehicule" in groupes:
                        if vehicule_depuis == 0.0:
                            vehicule_depuis = maintenant
                        elif maintenant - vehicule_depuis >= seuil_vehicule:
                            derniere_vue["vehicule"] = maintenant
                    else:
                        vehicule_depuis = 0.0
                    if "presence" in groupes:
                        derniere_vue["presence"] = maintenant
                    if "animaux" in groupes:
                        derniere_vue["animaux"] = maintenant

                if "presence" in groupes and "presence" not in clips:
                    clips["presence"] = self.ouvrir_clip(dossier, "presence", tampon)
                    journaliser("  -> personne détectée : enregistrement")
                if "animaux" in groupes and "animaux" not in clips:
                    clips["animaux"] = self.ouvrir_clip(
                        dossier_animaux, "animal", tampon,
                        NOMS_ANIMAUX.get(best_gid, "animal") if best_gid is not None else None,
                        best_conf)
                    journaliser("  -> animal détecté : enregistrement"
                                + (f" ({NOMS_ANIMAUX.get(best_gid, '?')})" if best_gid is not None else ""))
                if ("vehicule" in groupes and "vehicule" not in clips
                        and vehicule_depuis > 0
                        and maintenant - vehicule_depuis >= seuil_vehicule):
                    clips["vehicule"] = self.ouvrir_clip(dossier, "vehicule-arrete", tampon)
                    journaliser(f"  -> véhicule arrêté depuis "
                                f"{int(maintenant - vehicule_depuis)} s : enregistrement")

                self.ecrire_clips_actifs(clips, image, compteur_image,
                                         pas_ecriture, maintenant, derniere_vue, apres)

                if maintenant - derniere_purge > 300:
                    purger_clips(dossier, int(config.get("jours_conservation", 7)),
                                 int(config.get("taille_max_mo", 2048)))
                    derniere_purge = maintenant
        finally:
            for groupe, clip in list(clips.items()):
                chemin = clip.cloturer()
                if chemin:
                    journaliser(f"  -> clip {groupe} finalisé : {chemin.name}")
            if capture is not None:
                capture.release()
            journaliser("Surveillance arrêtée.")

    def ouvrir_clip(self, dossier, prefixe, tampon, espece=None, proba=None):
        import cv2
        nom = "{0}-{1}.mp4".format(prefixe, datetime.now().strftime("%Y%m%d-%H%M%S"))
        forme = None
        premier = None
        for jpeg in tampon:
            image = cv2.imdecode(jpeg, cv2.IMREAD_COLOR)
            if image is not None:
                forme = (image.shape[1], image.shape[0])
                premier = image
                break
        clip = EcrivainClip(dossier / nom, list(tampon), cadence_globale,
                            forme if forme else (1280, 720),
                            espece=espece, proba=proba)
        if not clip.actif:
            journaliser("  -> impossible d'ouvrir l'écriture du clip " + nom)
        else:
            clip.debut = time.time()
        return clip

    def ecrire_clips_actifs(self, clips, image, compteur_image, pas_ecriture,
                            maintenant, derniere_vue, apres):
        for groupe, clip in list(clips.items()):
            if not clip.actif:
                del clips[groupe]
                continue
            if compteur_image % pas_ecriture:
                continue
            depuis_vue = maintenant - derniere_vue.get(groupe, 0.0)
            duree = maintenant - clip.debut
            if depuis_vue <= apres or duree < 3.0:
                clip.ecrire(image)
            else:
                chemin = clip.cloturer()
                del clips[groupe]
                if chemin:
                    try:
                        taille = chemin.stat().st_size // 1024
                    except OSError:
                        taille = 0
                    journaliser(f"  -> clip {groupe} terminé : {chemin.name} ({taille} Ko)")


cadence_globale = 12.0  # images/s des clips (pré-roll et live au même rythme)


def test_enregistrement(config):
    """Enregistre 5 secondes du flux pour valider la chaîne d'écriture."""
    import cv2
    os.environ["OPENCV_FFMPEG_CAPTURE_OPTIONS"] = "rtsp_transport;tcp"
    capture = cv2.VideoCapture(config.get("stream_url", ""))
    if not capture.isOpened():
        raise ConnectionError("flux RTSP injoignable pour le test")
    ok, image = capture.read()
    if not ok:
        capture.release()
        raise ConnectionError("le flux s'ouvre mais n'envoie pas d'image")
    dossier = dossier_clips(config)
    dossier.mkdir(parents=True, exist_ok=True)
    clip = EcrivainClip(dossier / ("test-" + datetime.now().strftime("%Y%m%d-%H%M%S") + ".mp4"),
                        [], cadence_globale, (image.shape[1], image.shape[0]))
    if not clip.actif:
        capture.release()
        raise OSError("OpenCV refuse de créer le fichier vidéo (codec mp4v)")
    ecrites = 0
    debut = time.time()
    while time.time() - debut < 5:
        ok, image = capture.read()
        if not ok:
            break
        clip.ecrire(image)
        ecrites += 1
    capture.release()
    chemin = clip.cloturer()
    if not chemin or not chemin.exists() or chemin.stat().st_size < 10_000:
        raise OSError("le clip de test est vide ou trop petit")
    journaliser(f"Clip de test écrit : {chemin} ({ecrites} images)")
    return chemin


def main():
    ecrire_config_defaut()
    if "--auto-test" in sys.argv:
        chemin = test_enregistrement(lire_config())
        print("TEST-OK " + str(chemin))
        return
    if "--statut" in sys.argv:
        try:
            pid = int(FICHIER_VERROU.read_text(encoding="ascii").strip())
        except (OSError, ValueError):
            pid = 0
        print("ACTIF" if pid_vivant(pid) else "INACTIF")
        return
    if not verifier_instance_unique():
        journaliser("Déjà en cours : instance doublon fermée.")
        return
    config = lire_config()
    if not config.get("actif", True):
        journaliser("Surveillance désactivée dans la configuration : sortie.")
        retirer_verrou()
        return
    surveillant = Surveillant(config)
    thread_surveillance = threading.Thread(target=surveillant.boucle, daemon=True)
    thread_surveillance.start()
    try:
        while thread_surveillance.is_alive():
            if arret_demande():
                surveillant.demander_arret()
                journaliser("Arrêt demandé par le fichier d'arrêt.")
            time.sleep(1.0)
    except KeyboardInterrupt:
        surveillant.demander_arret()
    finally:
        retirer_verrou()


import threading  # noqa: E402  (en fin de module pour rester lisible ici)

if __name__ == "__main__":
    main()
