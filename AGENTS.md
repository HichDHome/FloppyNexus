# Règles du projet FloppyNexus

Règles permanentes demandées par l'auteur. Tout contributeur (humain ou agent) les applique à chaque évolution.

## Règle d'or : une fonctionnalité = documentation + installeur à jour

Chaque **nouvelle fonctionnalité** (ou changement visible) impose, dans la même PR :

1. **`README.md`** — section/tableau concerné mis à jour (cartes du panneau, services, structure du dépôt si des fichiers bougent).
2. **`rainmeter/README-FR.md`** — si le skin change : description + section « Nouveautés vX.Y.Z ».
3. **`rainmeter/construire-rmskin.py`** — incrémenter `VERSION` dès que le skin change, puis **reconstruire** : `python rainmeter/construire-rmskin.py`.
4. **`installateur/FloppyNexus.nsi`** — nouveau composant → nouvelle `Section` + description ; nouvelle release → `APPVERSION`. Les fichiers de `Floppy/` sont copiés automatiquement (`File /r build/programme`), mais vérifier raccourcis, icônes et règles de pare-feu.
5. **`Floppy/docs/TUTORIELS.md`** — si la fonctionnalité demande une configuration utilisateur (Android, OpenRGB, réseau…).
6. **Tests et vérifications** — `python -m py_compile` sur chaque `.py` touché, greps croisés des chemins (voir ci-dessous), `git status` propre avant commit (jamais de `git add -A`).
7. **Toute nouvelle fenêtre/panneau GUI** — lui donner systématiquement : un titre complet (`FloppyNexus · <Nom>`), une **icône dédiée** (`Floppy/apps/*.ico`) et un identifiant Windows (`SetCurrentProcessExplicitAppUserModelID("FloppyNexus.<Nom>")`) via le helper `_iconer` — sinon la barre des tâches affiche l'icône Python générique.

## Arborescence (depuis le grand rangement)

- `Floppy/apps/` : tous les modules ; **chaque script garde sa config JSON à côté de lui**.
- `Floppy/lanceur/` : `floppy-launcher.ps1`, `lanceur-disquettes.vbs`, `mettre-a-jour-cles-usb.ps1`.
- `Floppy/docs/` : guides embarqués dans l'installation (`TUTORIELS.md`, `NFC-SETUP.txt`, `photos-SETUP.txt`, `TELEPHONE-SETUP.txt`).
- `docs/` (racine) : devlogs et documents du dépôt.
- `installateur/` : NSIS + `preparer-build.ps1` + `qr-apps/`.

## Règles de chemins (vérifier à chaque déplacement de fichier)

- Lanceur : `$script:Dossier` = racine `Floppy\`, `$script:Apps` = `Floppy\apps` — toujours passer par ces variables.
- `rainmeter/Launch.vbs` : essayer d'abord le chemin `apps\` / `lanceur\`, puis l'ancien chemin racine (compatibilité installations existantes).
- `.vbs` wrappers (`photos.vbs`, `stockage-demarrer.vbs`…) : tout est relatif à leur propre dossier — ne jamais casser cette règle en les déplaçant seuls.
- `launch.cfg` des disquettes : chemins absolus `C:\Floppy\apps\...` ; après réinstallation, faire tourner `mettre-a-jour-cles-usb.ps1` sur les clés USB.

## Fichiers obsolètes

- **Tout fichier devenu obsolète est supprimé du dépôt** dès son remplacement (jamais gardé « au cas où » : l'historique git suffit). Mettre à jour dans la même PR toutes les références (README, TUTORIELS, scripts) qui pointaient vers lui. Côté utilisateur, un ancien fichier resté sur le PC doit être signalé comme à supprimer.

## Divers

- Commits et PR en français, un lot cohérent par PR.
- Aucune donnée personnelle ni secret dans le dépôt (configs utilisateur en `%LOCALAPPDATA%\FloppyNexus`, `~\tuya\devices.json`, logs ignorés).
- Encodages : `.ps1`/`.nsi` en UTF-8 avec BOM et CRLF ; `.vbs`/`.ini` Rainmeter en UTF-16LE avec BOM et CRLF. Toujours préserver BOM et fins de ligne à l'édition.

## Messages d'erreur

Aucun message brut d'exception ne doit arriver à l'écran (`[WinError 67]…`, `HTTP 500`, trace Python…).
Pour tout message visible de l'utilisateur, passer par `Floppy/apps/erreurs.py` :
`erreurs.court(exc)` (une ligne, labels de statut) ou `erreurs.afficher(parent, titre, exc, contexte)` (fenêtre constat / cause / détail technique).
Les nouveaux codes (Windows, HTTP, services) s'ajoutent aux tables `_CODES` / `_HTTP` du module. Le détail technique reste bienvenu dans les fichiers de log, pas dans l'interface.
