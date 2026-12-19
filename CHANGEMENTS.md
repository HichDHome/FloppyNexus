# Ziskbit — Journal des changements

## Intégration Tuya cloud : gateway multi-mode, ampoules Zigbee et interrupteurs sans fil

- **Volet Éclairage enrichi** : les ampoules Zigbee rattachées à une gateway
  Tuya multi-mode (catégorie `dj`) sont ajoutables via **« ＋ Lumière » →
  Ampoule Tuya (cloud)**. Nouvelle classe `CloudBulbDevice` dans `lampe.py`
  (interface calquée sur `BulbDevice`) adossée à `tinytuya.Cloud`
  (`sendcommand` / `getstatus`) : `switch_led` (on/off), `work_mode`,
  `bright_value_v2`, `temp_value_v2`. Clés API lues dans
  `%USERPROFILE%\tuya\tinytuya.json` (hors dépôt, jamais affichées).
- **Nouveau module `tuya_buttons.py`** : surveillance des interrupteurs sans
  fil Zigbee (catégorie `wxkg`) par polling de `Cloud.getdevicelog` avec
  dédoublonnage par `(event_id, event_time)`. Activables depuis le bouton
  **« ⌨ Interrupteurs »** du volet. Mapping : **clic simple** = bascule
  l'ampoule de la même pièce (noms assortis), **double-clic** = extinction
  générale.
- `README.md` et `Ziskbit/docs/TUTORIELS.md` mis à jour.

## 18 décembre 2026 — Nettoyage : skin Rainmeter, installeur et updater supprimés

- **Skin Rainmeter supprimé du projet** (dossier `rainmeter/`) : le panneau
  tkinter `apps/ziskbit-panel.py` est l'unique widget de bureau.
- **Installeur NSIS supprimé** (dossier `installateur/`) et **chaîne de
  mise à jour supprimée** (`Mettre-a-jour-les-applications.cmd` et
  `mettre-a-jour-apps.ps1`) : installation désormais par copie du dossier
  dans `C:\Ziskbit`.
- **Logique préservée et déplacée dans `apps/`** : `launch.py` (dispatcher
  des 21 actions du panneau), `midi-appareil.ps1` (bascule appareil MIDI),
  `Camera.ps1` (lecteur caméra), `meteo/` (icônes) et `qr-apps/` (QR codes
  Android). La version affichée est lue dans la nouvelle
  `apps/version.txt` (panneau et Paramètres).
- **Nettoyage** : commentaires et libellés réécrits (« panneau de bureau »),
  `__pycache__` et artefacts supprimés, `ambilight.json` de dev ignoré par
  Git. Les endpoints HTTP `/rainmeter` (format d'échange interne) sont
  conservés.


## 18 décembre 2026 — LibreHardwareMonitor abandonné : Core Temp + nvidia-smi + WMI natif

- **Plus aucune dépendance à LibreHardwareMonitor** dans le code Python :
  `stockage-service.py` et `lcd-soeyi.py` lisent le CPU via **Core Temp**
  (température max des cœurs, fréquence, puissance — lecture `coretemp_lib.py`),
  le GPU via **nvidia-smi**, et l'usage CPU, la RAM et le réseau via le
  **WMI Windows natif** (compteurs PerfOS, GlobalMemoryStatusEx). Le repli
  zones thermiques ACPI pour le CPU est conservé.
- L'application LHM est arrêtée (**48,7 Mo libérés**) ; la tâche planifiée
  « Ziskbit - LibreHardwareMonitor » reste à supprimer (nécessite élévation).
- Le skin Rainmeter, officiellement abandonné, n'a plus de dépendance LHM
  à porter dans le code Python.


## 18 décembre 2026 — Température CPU enfin lisible : Core Temp en source

- **Nouvelle librairie `apps/coretemp_lib.py`** : lit la mémoire partagée
  `CoreTempMappingObjectEx` de Core Temp (ctypes, sans élévation) —
  température max des cœurs en °C, fréquence CPU, nom du processeur.
- **CPU** : Core Temp fait foi pour la température et la fréquence quand
  l'application tourne (`stockage-service.py` pour le panneau,
  `lcd-soeyi.py` pour l'écran du boîtier), avec repli WMI LibreHardwareMonitor.
  LHM 0.9.4 ne lisait pas le Ryzen 7 9700X (Tctl à 0) et le provider WMI a
  été retiré en amont à partir de 0.9.5.
- **Correctif** : `lcd-soeyi.py` plantait sur les valeurs NaN des capteurs
  AMD en WMI (`int(round(NaN))`) — les lignes non finies sont ignorées.


## 18 décembre 2026 — Fin de journée : icône tray animée, pictos photoréalistes, sécurité durcie

- **Icône tray animée par état** : la disquette est désormais dessinée
  (corps dégradé, volet métallique, étiquette lisible en 16 px) et son
  bandeau change de couleur selon l'état — vert (veille), ambre pulsant
  (en attente), comète cyan (traitement), rouge (erreur). Icônes mises
  en cache, minuteur 350 ms inactif en veille.
- **Pictos de cartes photoréalistes et animés** (`PictosVifs`) : tuiles
  dégradé + bevel + gloss, objets ombrés animés (ampoule qui respire,
  flamme qui vacille, reflex…) — 48 frames à 20 i/s, générées en tâche
  de fond. Version 2/3 : éclairage, climat, caméra refondus, foyer,
  badges TFP/Arturia en **vraies photos du matériel** (`materiel/`),
  tout calibré pour rester lisible à 40 px (fix `_grad_radial`).
- **Sécurité** : nouvelle carte « Ports autorisés sur le réseau » —
  liste blanche `securite.json` des ports LAN voulus, comptés comme
  voulus par l'audit ; les vérifications PowerShell ne font plus
  clignoter de console (`CREATE_NO_WINDOW`).
- **Paramètres** : cartes dédiées pour le compresseur vidéos Discord,
  l'import photos et l'ambilight ; **À propos** avec lien cliquable vers
  le dépôt GitHub.
- **C411** : filtre de recherche en cascade (domaine puis
  sous-catégorie), affiche de secours pour toute la fiche.
- README rattrapé sur toute cette vague.

## 18 décembre 2026 — README rattrapé : lanceur Python, 5 services, RAM poste par poste

Le README intègre les 42 derniers commits, avec un accent sur la
réduction de la mémoire :

- **Lanceur** : `ziskbit-launcher.py` (Python pur, ~42 Mo au lieu de
  80–170 Mo) partout dans la doc (schéma, installation, dépannage,
  structure) ; `Ziskbit-Lanceur.exe` et ps2exe disparaissent de la
  documentation, `Ziskbit.exe` marqué non commité.
- **Nouvelle sous-section « L'empreinte mémoire, poste par poste »** :
  tableau avant/après — lanceur, services fusionnés (5 depuis la
  surveillance du téléphone), vidéosurveillance (OpenCV déchargé à
  l'arrêt, ~195 → ~92 Mo).
- **Superviseur** érigé en sous-section : `/sante` (8420), pastilles
  vert/rouge de l'en-tête du panneau, outils rapides redessinés,
  étiquette de version.
- **Volet MIDI** : éditeur d'actions nouvelles (actions complètes en
  clair, scènes/sources OBS remplies en direct), boucle 5 ms, retour
  visuel 40 ms.
- **Vidéosurveillance** : démarrage au boot piloté par la seule case
  « Activer la surveillance » ; caméra à la demande documentée.

## 18 décembre 2026 — Vidéos Discord : simple compresseur

L'app « Vidéos Discord » devient un **compresseur vidéo**, tout
simplement : Discord limite un envoi en compte gratuit (25 Mo ici)
et aucun bot ne peut dépasser cette limite. On choisit une vidéo,
elle est réencodée en 720p H.264 jusqu'à passer sous la taille
visée (25 Mo par défaut, réglable), et le résultat `nom_discord.mp4`
est posé à côté de l'original : il ne reste qu'à le glisser dans
le salon. Plus de webhook, plus d'envoi automatique, plus de
réglage à faire côté Discord. Panneau Rainmeter v1.16.37.
## 18 décembre 2026 — Adieu VBScript : les derniers rebondissements partis

Nettoyage de fin de refonte RAM, sans changement de comportement :

- **Volet Configuration** (`configuration_gui.py`) : la case « Démarrer
  automatiquement avec Windows » de la caméra est retirée — elle copiait
  un `camera-demarrer.vbs` (fichier disparu) dans shell:startup et ne
  faisait donc plus rien. Le démarrage au boot reste piloté par la case
  « Activer la surveillance » : le superviseur des services démarre la
  caméra quand la config `actif` est vraie, et la caméra se décharge
  elle-même quand elle est fausse.
- **Installeur** : `construire-exe.ps1` ne compile plus
  `Ziskbit-Lanceur.exe` (ps2exe) — le lanceur Python l'a remplacé.
  `Ziskbit.nsi` rebranché dessus partout (page de fin, raccourci
  Startup, menu Démarrer) : tous les points d'entrée utilisent désormais
  `lance-silencieux.exe` + `ziskbit-launcher.py`.
- **README** : la référence à `Desinstaller Ziskbit.vbs` (méthode 2,
  fichier disparu depuis le passage au désinstalleur NSIS) pointe vers
  `Desinstaller.exe` / menu Démarrer.
- **Ziskbit.nsi** : triples BOM en tête de fichier réduits à un (makensis
  refusait de lire), et les chemins relatifs des directives `File /r`
  passent en backslashes — le compilateur NSIS 3.13 ne trouve aucun
  fichier avec des slashes. Script validé par une compilation complète
  (avec placeholders de build).

## 18 décembre 2026 — Pastilles services : déplacées en bas, Lanceur compilé détecté

Suite au retour : les 5 pastilles d'état quittaient l'en-tête (trop
collées aux jauges CPU/GPU) pour une **rangée dédiée en bas du panneau**,
dans la zone Outils rapides — une pilule large sous « Vidéos Discord »
avec les 5 pastilles vert/rouge et leur nom (Lanceur, Réseau, MIDI,
NFC, C411).

- La détection du Lanceur couvre désormais le **lanceur compilé**
  (Ziskbit-Lanceur.exe, mis en place par l'updater) en plus du
  powershell.exe + ziskbit-launcher.ps1 d'origine — sans ça, la
  pastille restait rouge alors que tout tournait.
- Version 1.16.37.

## 18 décembre 2026 — État des 5 services dans l'en-tête du panneau

Le panneau Rainmeter affiche désormais **5 pastilles vert/rouge** dans
la zone libre de son en-tête (entre les jauges système et la météo) :
Lanceur, Réseau, MIDI, NFC, C411.

- Le superviseur des services expose un nouveau endpoint
  `GET http://127.0.0.1:8420/sante` qui renvoie un texte plat
  `lanceur=1;reseau=1;midi=1;nfc=1;c411=1` — pensé pour le panneau :
  une seule requête, un RegExp simple.
- `lanceur` est détecté par processus (psutil, résultat en cache 10 s),
  `reseau` = le service des disques (port 8415), `c411` = réponse du
  port 8412 ; MIDI et NFC par leur port habituel.
- Côté panneau : une mesure WebParser (rafraîchie toutes les 15
  mises à jour, ~4 s) et cinq paires de pastilles vertes/rouges
  commutées par `IfMatch` (pas de `IfCondition`, rejeté par ce build).
- Si le superviseur lui-même est arrêté, toutes les pastilles passent
  au rouge : c'est le signal attendu.
## 18 décembre 2026 — Le lanceur passe en Python (fin de la refonte RAM)

`ziskbit-launcher.ps1` (1414 lignes, PowerShell + WinForms, 80-170 Mo de
RAM en permanence) devient `ziskbit-launcher.py` (2437 lignes, Python,
bibliothèque standard uniquement, **~42 Mo**) : même icône de tray
dessinée en GDI, même menu (C411, Climat, MIDI, Mode cours, Écrans,
Gestion réseau, NFC/QR, Configuration, Journal, Lights…), même détection
des disquettes à la seconde (scan, signature, auto-correction des
vieilles disquettes C:\Floppy / .vbs, dialogue de nommage, modes
steam/xbox/url/ipcamera/exe), même journal, même mutex
`Local\ZiskbitLauncher` (les deux versions ne cohabitent jamais), mêmes
4 minutiers, mêmes alertes disques, heartbeat et détection de mise à
jour. Icône de tray et boîtes de dialogue en ctypes pur ; tkinter
uniquement pour les dialogues ponctuels.

- `ziskbit-launcher.ps1` reste dans le dépôt en secours, mais tous les
  points d'entrée passent au Python : raccourci Startup `Ziskbit.lnk`
  → `lance-silencieux.exe ziskbit-launcher.py`, bouton du panneau
  Rainmeter, relance par `mettre-a-jour-apps.ps1` (qui arrête aussi le
  lanceur Python pendant la copie).
- Correctifs de portage : prototypes ctypes complets (handles 64 bits
  tronqués en silence sans eux), `WNDPROC`/`LRESULT` déclarés à la main
  (absents de `ctypes.wintypes`), GDI (`CreateDIBSection`,
  `CreateBitmap`, `DeleteObject`) correctement appelé via `gdi32`,
  boucle de messages qui journalise sa fin (0 = WM_QUIT, -1 = erreur).

Bilan de la refonte RAM complète : lanceur + services + surveillance
téléphone tiennent en ~235 Mo tout compris (dont ~150 Mo de caméra
OpenCV, déchargeable à la demande), contre ~520-620 Mo avant — la
consommation a été divisée par plus de 2,5, et par 5-6 pour le noyau
non-caméra (42 + ~92 Mo).

## 18 décembre 2026 — Caméra à la demande : OpenCV libéré à l'arrêt

La surveillance caméra pesait OpenCV + modèles (~100-120 Mo) en
permanence, même « arrêtée » dans le processus fusionné : les modules
restaient chargés jusqu'au redémarrage complet. Désormais :

- `/arreter/camera` (port 8420) restitue réellement la mémoire : le
  superviseur décharge le module et OpenCV (numpy reste résident — son
  extension C refuse de se charger deux fois par processus) ;
  `/demarrer/camera` recharge tout frais. Vérifié sur deux cycles :
  ~195 Mo → ~92 Mo → ~196 Mo.
- Le superviseur efface le fichier d'arrêt résiduel avant de relancer la
  caméra (un arrêt pouvait le laisser derrière lui et faire ressortir le
  service aussitôt) — la GUI du volet Configuration faisait déjà pareil.
- `camera-surveillance.py` attend la fin réelle de son fil de
  surveillance avant de rendre la main : sinon cv2 était déchargé
  pendant que le fil lisait encore le flux RTSP, et le redémarrage
  échouait en silence (thread daemon).
- La case « Activer la surveillance » du volet Configuration applique
  tout de suite : démarrage, arrêt, ou redémarrage (pour appliquer les
  nouveaux réglages sans attendre), via le port 8420, avec replis si le
  superviseur ne répond pas. La séquence tourne dans un thread : pas
  d'interface gelée.

Au repos sans surveillance caméra, l'ensemble des services (écran
boîtier, NFC, MIDI, téléphone) tient désormais sous les 100 Mo.

## 18 décembre 2026 — Vidéos Discord : webhook, plus de serveur

L'app « Vidéos Discord » ne dépend plus d'un serveur de fichiers ni
d'un tunnel : elle surveille le dossier des vidéos du téléphone et
**envoie toute seule chaque nouvelle vidéo dans un salon Discord**
via un **webhook** (2 minutes de réglage, guidé dans la fenêtre).

- La vidéo est **hébergée par Discord** : elle reste lisible pour
  toujours, le PC peut s'éteindre après l'envoi.
- Vidéos trop lourdes (~10 Mo en compte gratuit) **compressées
  automatiquement** avec ffmpeg (720p H.264) — `winget install
  Gyan.FFmpeg` ; mémoire des envois par SHA-256, rien ne part deux
  fois ; « Envoyer maintenant » réessaie les vidéos ignorées.
- Clé du webhook secrète : config déplacée dans
  `%LOCALAPPDATA%\Ziskbit\videosdiscord.json`.
- `videosdiscord-serveur.py` supprimé (obsolète), service de bulle
  « Vidéos Discord » ajouté au volet Configuration, panneau
  Rainmeter v1.16.36 (info-bulle à jour).

## 18 décembre 2026 — Vidéos du téléphone dans Discord

Nouvelle app « Ziskbit · Vidéos Discord » : une petite fenêtre partage le
dossier des vidéos du téléphone (exporté par l'import `photos.py`, champ
`videos_export`) via un tunnel HTTPS Cloudflare. Le lien d'une vidéo collé
dans Discord s'y lit avec un lecteur intégré — sans la limite des 25 Mo.

- `videosdiscord_gui.py` + `videosdiscord-serveur.py` : fenêtre unique
  (Démarrer/Arrêter, adresse publique, « Copier le lien » par vidéo,
  téléchargement de cloudflared au premier lancement, guide
  « Comment ça marche ? »). Config locale `videosdiscord.json`
  (hors dépôt, créée au premier lancement).
- Panneau Rainmeter v1.16.34 : bouton « Vidéos Discord » dans les
  outils rapides, avec info-bulle résumant le principe ; action
  `videosdiscord` dans `Launch.py`, disquette dédiée.
- Le dossier servi est un chemin générique (`\\SERVEUR\P\...`) :
  adapte-le dans `videosdiscord.json` après le premier lancement.

## 18 décembre 2026 — Surveillance du téléphone en Python (RAM)

La surveillance d'auto-montage et d'import automatique du téléphone
(`telephone-disque.ps1 -Action surveiller`) tournait en PowerShell
permanent, avec WinForms chargé : 80-120 Mo de RAM pour une boucle de
60 secondes. Elle devient `Ziskbit/apps/telephone-surveillance.py`,
cinquième service du processus fusionné `ziskbit-services.py`
(bibliothèque standard uniquement, quelques Mo).

- Comportements préservés à l'identique : mutex `Local\ZiskbitTelWatcher`
  (une seule surveillance, l'ancien watcher et le nouveau ne cohabitent
  pas), sortie propre si `surveillance` passe à false, IP détectée jamais
  enregistrée à la place d'une IP existante et seulement après un
  PROPFIND WebDAV concluant, montage orphelin libéré avant essai,
  import auto à partir de 3 nouveaux fichiers, mêmes journaux
  (`%TEMP%\ziskbit-telephone.log`) et même marqueur d'import.
- Les ballons de notification passent par un PowerShell one-shot (rare,
  pic transitoire) au lieu d'une icône de notification résidente : c'est
  elle qui coûtait la RAM.
- Les actions interactives du menu (connecter, déconnecter, statut,
  partager) restent dans `telephone-disque.ps1` : ponctuelles, avec
  popups, aucun coût permanent — le script n'est pas supprimé.
- Le lanceur démarre la surveillance via `lance-silencieux.exe
  ziskbit-services.py telephone` ; l'updater tue aussi l'ancien watcher
  PowerShell lors de la mise à jour.

Au total, sur la journée : services fusionnés + surveillance téléphone
en Python, soit environ 190-215 Mo pour tout le superviseur (caméra
comprise, qui pèse ~150 Mo à elle seule) contre ~380-450 Mo avant la
refonte — l'équivalent du coût des cinq interpréteurs en moins.

## 18 décembre 2026 — Documentation : vidéosurveillance, écran du boîtier, services

Le README décrivait mal trois pans entiers du projet ; ils ont désormais
leur place :

- **Vidéosurveillance** (nouvelle section) : `camera-surveillance.py` —
  détection YOLOv8n sur CPU (personne / animal / véhicule arrêté),
  pré-filtre par différence d'images, mémoire d'attente des clips,
  purge automatique, réglages du volet Configuration, identifiants
  RTSP chiffrés (DPAPI).
- **Écran du boîtier** (section étendue) : remplacement de l'application
  MARS GAMING par `lcd-soeyi.py` (USB HID, LibreHardwareMonitor +
  nvidia-smi), zones de l'écran, outil de réglage `ecran-boitier_gui.py`,
  tâche constructeur à laisser désactivée.
- **Services** : `ziskbit-services.py` (le superviseur qui fusionne
  stockage + NFC + MIDI + caméra dans un processus), `notifications.py`
  et `surcouche.py` apparaissent dans la structure du dépôt, ainsi que
  `migration_appdata.py` et `nfc-playnite-export.ps1` côté développement.

## 18 décembre 2026 — Un seul processus pour quatre services (RAM)

`ziskbit-services.py` fusionne les quatre services Python (Gestion réseau,
NFC, MIDI, caméra) dans un interpréteur unique supervisé : même RAM au
repos divisée par deux pour l'ensemble (l'essentiel de chaque processus
était l'interpréteur lui-même), sans changer un seul port ni endpoint.

- Un thread et un superviseur par service : un service qui crashe est
  relancé (5 essais), un arrêt propre (`/arret`, port occupé, option
  désactivée) ne l'est jamais.
- Port de contrôle interne 8420 : `/etat`, `/demarrer/<service>`,
  `/arreter/<service>`. Tout point de démarrage (boutons des volets,
  lanceur, panneau, updater) passe par `ziskbit-services.py [service]` :
  si le superviseur tourne déjà, la demande lui est transmise.
- Le service **C411 reste volontairement autonome** : il exige le Python
  embarqué de son installation (c411_autodl).
- Journal commun : `%TEMP%\ziskbit-services.log` ; les journaux
  individuels de chaque service sont inchangés.

## 18 décembre 2026 — Adieu VBScript : lance-silencieux.exe

Microsoft a déprécié VBScript : il sera désactivé par défaut dans une future
version de Windows, et tous les lanceurs `.vbs` de Ziskbit auraient cessé de
fonctionner après une simple mise à jour du système, sans message d'erreur.
Ils sont remplacés par un unique exécutable natif.

### Un seul exécutable pour tout lancer sans fenêtre

- **`lanceur/lance-silencieux.cs`** (source C#) : compilé avec le compilateur
  inclus dans Windows (aucune dépendance), il lance sans fenêtre un `.py`
  (pythonw détecté comme les anciens wrappers), un `.ps1` (PowerShell caché)
  ou un `.vbs` restant (compatibilité). Journal dans `%TEMP%\lance-silencieux.log`.
- Les **launch.cfg** des disquettes écrans, photos et playlist visent
  désormais `lance-silencieux.exe` + le script direct. **Les anciennes
  disquettes se réparent toutes seules** : le correcteur déjà présent à
  l'insertion réécrit maintenant aussi les cfg qui visent encore `wscript.exe`
  ou un `.vbs`.
- Le **panneau Rainmeter** appelle `Launch.py` (portage intégral de
  `Launch.vbs` : mêmes actions, mêmes messages, détection d'installation et
  python identiques).
- **Démarrage automatique** : les raccourcis de `shell:startup` visent
  `lance-silencieux.exe` + le service ou le script direct ;
  `stockage-service.py` refuse désormais lui-même un second démarrage
  (l'anti-double était dans le `.vbs` supprimé).
- **`Mettre-a-jour-les-applications.cmd`** remplace le `.vbs` du même nom
  (double-clic identique, console visible).
- Les `.vbs` sont supprimés du dépôt et de l'installation ; l'updater retire
  les fichiers restés sur le PC et rebranche les raccourcis tout seul.

## 18 décembre 2026 — Sécurité, fiabilité et réactivité

### Vie privée

Ce dépôt ne contient aucune donnée personnelle : les captures publiées sont
anonymisées, et les fichiers de configuration locaux (`nfc.json`,
`telephone.json`, `camera.json`) ainsi que les exécutables reconstruits par
l'installeur sont ignorés par Git.

### Correction : le serveur NFC ne répondait plus (critique)

Depuis le 17/12 14:22, toute requête HTTP vers le serveur NFC (tags NFC et QR
codes) recevait une connexion vide : le commit qui a transformé la page des
tags en volet tkinter avait supprimé les fonctions `page()`, `qr_svg()` et
`page_ecriture()` sans supprimer leurs appels. Les fonctions sont restaurées ;
les tags refonctionnent.

### Correction : instances fantômes du serveur NFC

Le serveur acceptait plusieurs processus sur le même port (SO_REUSEADDR sous
Windows) : 4 instances s'étaient empilées au fil des redémarrages, sans erreur
et avec un routage imprévisible des requêtes. Désormais le port est réservé
exclusivement (`SO_EXCLUSIVEADDRUSE`) : une deuxième instance refuse de
démarrer avec un message clair dans `%TEMP%\nfc.log`.

### Correction : disquette reconnue à chaque insertion

La signature d'une disquette incluait le chemin complet de `pythonw.exe` : un
chemin de Python différent entre la clé et la copie enregistrée faisait
reconsidérer la disquette comme inconnue (boîte de nommage à chaque insertion,
lancement bloqué). Le chemin est désormais normalisé dans la signature.

### Réactivité : insertion de disquette → action

- Le scan périodique compare d'abord une empreinte légère (disques physiques +
  lecteurs logiques) et ne refait les requêtes WMI d'association, lourdes, que
  lorsqu'un périphérique apparaît ou disparaît.
- Période du scan : 2 s → 1 s.
- Résultat : l'action suit l'insertion en 1 à 3 s environ, avec moins de
  travail WMI en veille et une consommation RAM inchangée.

### Ressources

- Skin Rainmeter : ventilateurs et GPU rafraîchis toutes les 2 s au lieu d'1 s
  (aucune différence visible, environ moitié moins de CPU sur ces anneaux).
- Surveillance du téléphone : boucle de 20 s → 60 s.
- `c411_gui.py` reste lancé à la demande depuis le menu (aucun démarrage
  automatique).

### Volet MIDI : pastille de contrôle mappé

Chaque fois qu'un signal MIDI mappé contrôle un paramètre (pad déclenché,
fader ou knob déplacé), une pastille flottante s'affiche en bas de l'écran :
pictogramme de l'action, titre et arc animé avec le pourcentage, puis effacement
automatique (~1,4 s). Elle fonctionne même quand les volets sont fermés et rend
visible, d'un coup d'œil, quel mapping vient de s'appliquer.

### Pistes pour aller plus loin (non appliquées)

Réduire la consommation RAM de l'ensemble (~570 Mo) d'un facteur 5 en
supprimant les runtimes dupliqués : lanceur réécrit hors PowerShell (~100 Mo
gagnés), services Python fusionnés en un processus supervisé (~90 Mo),
surveillance du téléphone intégrée au même processus (~90 Mo), modules
réservés à la demande (MIDI, OpenRGB).
