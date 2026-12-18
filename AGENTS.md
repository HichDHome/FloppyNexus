# Règles du projet Ziskbit

Règles permanentes demandées par l'auteur. Tout contributeur (humain ou agent) les applique à chaque évolution.

## Règle « appli responsive » (demandée par l'auteur)

Toute évolution GUI doit garder — ou rendre — les fenêtres **responsives** :

- les volets restent redimensionnables et leur contenu **s'adapte** à la taille de la fenêtre (largeurs flexibles, reflow, pas de zone morte ni d'élément tronqué quand on réduit/agrandit) ;
- les dimensions au démarrage s'adaptent à **l'écran actuel** (résolution, multiples volets côte à côte) plutôt que des tailles fixes ;
- toute **nouvelle** fenêtre est pensée responsive dès sa création (pas de largeurs figées) ;
- le contenu doit rester utilisable sur petits écrans (ascenseurs, replis) sans casser la mise en page sur grands écrans.

## Règle d'or : une fonctionnalité = documentation + installeur à jour

Chaque **nouvelle fonctionnalité** (ou changement visible) impose, dans la même PR :

1. **`README.md`** — section/tableau concerné mis à jour (cartes du panneau, services, structure du dépôt si des fichiers bougent).
2. **`rainmeter/README-FR.md`** — si le skin change : description + section « Nouveautés vX.Y.Z ».
3. **`rainmeter/construire-rmskin.py`** — incrémenter `VERSION` dès que le skin change, puis **reconstruire** : `python rainmeter/construire-rmskin.py`.
4. **`installateur/Ziskbit.nsi`** — nouveau composant → nouvelle `Section` + description ; nouvelle release → `APPVERSION`. Les fichiers de `Ziskbit/` sont copiés automatiquement (`File /r build/programme`), mais vérifier raccourcis, icônes et règles de pare-feu.
5. **`Ziskbit/docs/TUTORIELS.md`** — si la fonctionnalité demande une configuration utilisateur (Android, OpenRGB, réseau…).
6. **Tests et vérifications** — `python -m py_compile` sur chaque `.py` touché, greps croisés des chemins (voir ci-dessous), `git status` propre avant commit (jamais de `git add -A`).
7. **Toute nouvelle fenêtre/panneau GUI** — lui donner systématiquement : un titre complet (`Ziskbit · <Nom>`), une **icône dédiée** (`Ziskbit/apps/*.ico`) et un identifiant Windows (`SetCurrentProcessExplicitAppUserModelID("Ziskbit.<Nom>")`) via le helper `_iconer` — sinon la barre des tâches affiche l'icône Python générique.

## Arborescence (depuis le grand rangement)

- `Ziskbit/apps/` : tous les modules ; **chaque script garde sa config JSON à côté de lui**.
- `Ziskbit/lanceur/ziskbit-launcher.py` : le lanceur (icône de tray, disquettes, menu) est en Python 3.12, bibliothèque standard (tray en ctypes, dialogues tkinter) ; `ziskbit-launcher.ps1` reste en secours mais n'est plus branché. Mutex `Local\ZiskbitLauncher` commun aux deux : une seule instance, PS ou Python. Points d'entrée (Startup `Ziskbit.lnk`, skin, updater) lancent `lance-silencieux.exe ziskbit-launcher.py`.
- `Ziskbit/apps/ziskbit-services.py` : processus fusionné (stockage + NFC + MIDI + caméra + téléphone), port de contrôle 8420, `%TEMP%\ziskbit-services.log` ; redémarre un service qui crashe, jamais un arrêt propre ; C411 reste autonome (Python embarqué de son installation). Les points de démarrage (GUI, lanceur, skin, updater) passent par lui : `ziskbit-services.py [service]` transmet au superviseur s'il tourne déjà. La caméra est à la demande : `/arreter/camera` décharge OpenCV (pas numpy, non rechargeable), `/demarrer/camera` la recharge ; le superviseur efface `camera-surveillance.stop` avant de relancer.
- `Ziskbit/lanceur/` : `ziskbit-launcher.ps1`, `lance-silencieux.cs` (+ exe compilé par l'updater avec csc.exe), `mettre-a-jour-cles-usb.ps1`.
- `Ziskbit/docs/` : guides embarqués dans l'installation (`TUTORIELS.md`, `NFC-SETUP.txt`, `photos-SETUP.txt`, `TELEPHONE-SETUP.txt`).
- `docs/` (racine) : devlogs et documents du dépôt.
- `installateur/` : NSIS + `preparer-build.ps1` + `qr-apps/`.

## Règles de chemins (vérifier à chaque déplacement de fichier)

- Lanceur : `$script:Dossier` = racine `Ziskbit\`, `$script:Apps` = `Ziskbit\apps` — toujours passer par ces variables.
- `rainmeter/Launch.py` : dispatcher du panneau ; trouver la racine d'installation, préférer `apps\` puis l'ancien chemin racine (compatibilité installations existantes). Appelé par le panneau via `lance-silencieux.exe`.
- **Lancements sans fenêtre** : passer par `lance-silencieux.exe` (`Ziskbit/lanceur/`) — un seul exécutable natif remplace les anciens wrappers `.vbs` (VBScript déprécié par Microsoft) : il détecte pythonw, lance les `.ps1` cachés via PowerShell, et journalise dans `%TEMP%\lance-silencieux.log` (`ZISKBIT_SHOW=1` pour voir les fenêtres en dépannage).
- `launch.cfg` des disquettes : chemins absolus `C:\Ziskbit\apps\...` ; après réinstallation, faire tourner `mettre-a-jour-cles-usb.ps1` sur les clés USB.

## Fichiers obsolètes

- **Tout fichier devenu obsolète est supprimé du dépôt** dès son remplacement (jamais gardé « au cas où » : l'historique git suffit). Mettre à jour dans la même PR toutes les références (README, TUTORIELS, scripts) qui pointaient vers lui. Côté utilisateur, un ancien fichier resté sur le PC doit être signalé comme à supprimer.

## Divers

- Commits et PR en français, un lot cohérent par PR.
- Aucune donnée personnelle ni secret dans le dépôt (configs utilisateur en `%LOCALAPPDATA%\Ziskbit`, `~\tuya\devices.json`, logs ignorés).
- Encodages : `.ps1`/`.nsi` en UTF-8 avec BOM et CRLF ; `.ini` Rainmeter en UTF-16LE avec BOM et CRLF. Toujours préserver BOM et fins de ligne à l'édition.

## Messages d'erreur

Aucun message brut d'exception ne doit arriver à l'écran (`[WinError 67]…`, `HTTP 500`, trace Python…).
Pour tout message visible de l'utilisateur, passer par `Ziskbit/apps/erreurs.py` :
`erreurs.court(exc)` (une ligne, labels de statut) ou `erreurs.afficher(parent, titre, exc, contexte)` (fenêtre constat / cause / détail technique).
Les nouveaux codes (Windows, HTTP, services) s'ajoutent aux tables `_CODES` / `_HTTP` du module. Le détail technique reste bienvenu dans les fichiers de log, pas dans l'interface.
