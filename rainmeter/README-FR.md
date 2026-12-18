# Ziskbit Panel — Rainmeter

Tableau de bord clair aux accents translucides, avec raccourcis vers les fonctions Ziskbit.

## Installation / mise à jour (recommandé : paquet .rmskin)

1. Télécharge **`Ziskbit-Panel.rmskin`** (dans ce dossier du dépôt).
2. Double-clique dessus : l'installateur de skins Rainmeter s'ouvre, clique **Installer**.
3. C'est tout : le skin est copié dans `Documents\Rainmeter\Skins\ZiskbitPanel` et chargé.

Pour mettre à jour après une évolution du dépôt : retélécharge le `.rmskin` (ou relance `python construire-rmskin.py` pour le reconstruire) puis réinstalle — Rainmeter demande alors de remplacer l'ancien.

## Installation alternative (script)

1. Télécharge **`Mettre-a-jour-les-applications.cmd`** et **`mettre-a-jour-apps.ps1`** (à la racine du dépôt, à garder ensemble).
2. Double-clique sur le `.cmd` : le skin **et** les applications de `C:\Ziskbit` sont mis à jour, et Rainmeter est actualisé automatiquement.

## Ce que fait le panneau

Le panneau ouvre les interfaces complètes déjà présentes : éclairage (pièces, lampes, couleurs, scènes et ambilight), climat (splits et horaires ONECTA), caméra IP (identifiants du coffre Windows) et **Lanceur**. La carte **Lanceur** ouvre un panneau dédié : **Générateur de lancements**, **Serveur NFC et volet des tags**, **Icône de lancement** et **Journal du lanceur**. Le bouton **Préparer les appareils** ouvre l'assistant local ; **Ouvrir le journal** affiche le journal du lanceur.

La carte **Surveillance C411** ouvre la **fenêtre de bureau C411** (état du moteur, ratio, dernier passage, et gestion des surveillances) ; si le service ne tourne pas, un bouton **Démarrer le service** le relance. Sous le bouton, la **vitesse qBittorrent en direct** (↓ téléchargement / ↑ envoi) s'affiche en continu. La carte **Gestion réseau** affiche l'espace libre des disques surveillés — partages réseau du PC serveur (`\\SERVEUR\j`, `\\SERVEUR\p`) ou disques locaux (`C:`). Elle est servie par le **service de stockage autonome** (`Ziskbit/apps/stockage-service.py`, port 8415, sans aucun lien avec C411), à lancer au démarrage avec `apps\lance-silencieux.exe + stockage-service.py`. Un **clic sur la carte** ouvre l'application **Gestion réseau** (`stockage_gui.py`) : ajouter, renommer, réordonner ou supprimer des disques, avec l'usage en direct ; les **4 premiers** disques de la liste apparaissent sur le skin. Si un disque n'est pas encore connecté, la jauge affiche « Non connecté » au lieu de 0. Un disque **WebDAV** (téléphone mappé en `T:`) affiche l'espace réel du téléphone quand son serveur communique son quota, sinon « Connecté (quota inconnu) » sans jauge.

## Météo locale (v1.8.0)

À côté de la date, le panneau affiche la **température et un picto** (☀ éclaircies ☁ 🌫 🌧 ❄ ⛈) du moment, servis par le service de stockage (`/meteo`, Open-Meteo — sans clé API, rafraîchi toutes les 10 minutes). Réglage : bouton **⚙ Configuration** du panneau (ou menu de l'icône du Lanceur) → section **Météo** → code postal → choisir sa commune. Rien ne s'affiche tant qu'aucune commune n'est choisie.

## Nouveautés v1.16.36

- **Bouton « Vidéos Discord » transformé en compresseur** : passe une vidéo dans la fenêtre, elle est réencodée en 720p H.264 sous la taille visée (25 Mo par défaut) et le résultat `nom_discord.mp4` se glisse directement dans le salon. Plus de webhook ni d'envoi automatique : rien ne part sans toi.


- **Bouton « Vidéos Discord » simplifié** : l'app n'utilise plus de serveur ni de tunnel. Elle surveille le dossier des vidéos du téléphone et **envoie toute seule chaque nouvelle vidéo dans ton salon Discord** via un webhook (créé en 2 minutes, guide dans la fenêtre) — la vidéo reste hébergée par Discord, le PC peut s'éteindre après. Vidéos trop lourdes compressées automatiquement (ffmpeg).

## Nouveautés v1.16.35

- **Outils rapides redessinés** : les 10 boutons deviennent des pilules arrondies à fond légèrement teinté (au lieu de rectangles blancs), avec des icônes uniformes (police Segoe MDL2 Assets) et une info-bulle + un léger éclaircissement au survol. Même grille 3 colonnes, même hauteur de panneau, actions inchangées.

## Nouveautés v1.16.34

- **Bouton « Vidéos Discord »** dans les outils rapides (nouvelle rangée) : ouvre la fenêtre qui partage les vidéos du téléphone via une adresse HTTPS — le lien d'une vidéo collé dans Discord s'y lit avec un lecteur intégré, sans la limite des 25 Mo. L'info-bulle du bouton résume le principe ; un bouton **« Comment ça marche ? »** dans la fenêtre explique le chemin complet (Syncthing → import photos → dossier du serveur → tunnel → lien Discord).

## Nouveautés v1.16.33

- **Panneau plus réactif** : le rythme du skin passe de 1 à 4 mises à jour par seconde (Update=250). Les faders MIDI réagissent en ~0,25 s au lieu d'une seconde, la carte C411 et le stockage rafraîchissent toutes les ~4 s au lieu de 15 s, CPU/GPU/RAM toutes les 0,75 s. Coût CPU mesuré : négligeable (< 0,1 %).

## Nouveautés v1.16.32

- **Bascule Ko/s → Mo/s réparée** : la v1.16.31 n'activait jamais la bascule — les conditions modernes `IfCondition` ne s'exécutent pas avec ce build Rainmeter (4.5.28). Remplacement par les conditions historiques `IfAboveValue`/`IfBelowValue` (même seuil : 5000 Ko/s), testé et fonctionnel.

## Nouveautés v1.16.31

- **Débit réseau en Mo/s dès 5000 Ko/s** : l'indicateur ↓/↑ de la carte Gestion réseau bascule automatiquement en Mo/s lorsque le débit total atteint 5000 Ko/s (le seuil précédent, 1 Go/s, n'était jamais atteint).

## Nouveautés v1.16.30

- **Carte Gestion réseau aérée** : la barre « Téléphone » ne touche plus la bordure basse (carte 236 → 252 px), les 4 rangées de disques sont espacées et regularisées (labels Y 490 / 530 / 580 / 620).

## Nouveautés v1.16.29

- **Outils rapides recentrés** : les 9 boutons passent à une largeur unique de 220 px répartis en 3 colonnes égales (X 28 / 270 / 512) — le bloc occupe désormais exactement la largeur des cartes, au lieu de laisser un grand vide à droite.

## Nouveautés v1.16.28

- **Carte Surveillance C411 aérée** : bouton remonté, texte d'état (« Au repos… ») descendu et dégagé du bouton, carte 132 → 148 px ; tout ce qui suit descend de 16 px.
- **Sous-titre Psychodata raccourci** (« Wikipédia — psychologie ») : il passait sous les icônes Fiches / Glossaire de l'en-tête.

## Nouveautés v1.16.27

- **Icônes Fiches / Glossaire de la carte Psychodata réparées** : déplacées en haut à droite de la carte (alignées sur l'icône Ψ, comme les icônes d'en-tête de la carte MIDI) — elles chevauchaient le bouton « Ouvrir Psychodata », plus large que prévu.
- **Couleurs accordées à la carte** : pastilles et pictos passent du bleu au teal (accent de la carte Psychodata).

## Nouveautés v1.16.26

- **Carte MIDI aérée** : hauteur 300 → 320 px, la ligne des knobs n'écrase plus la bordure basse (marge de 16 px).
- **Faders espacés** : écart entre les 4 rangées porté de 30 à 34 px.
- **Noms de knobs allongés** : limite 10 → 13 caractères (ex. « Température » complet au lieu de « Températu… »).

## Nouveautés v1.16.25

- **Icônes Fiches / Glossaire ajustées** : pictos réduits et centrés dans leurs pastilles, alignement vertical sur le bouton Ouvrir Psychodata.

## Nouveautés v1.16.24

- **Icônes Fiches et Glossaire sur la carte Psychodata** : deux icônes à droite du bouton, dans la même charte que les autres icônes du panneau — l'une lance la création de fiches de révision, l'autre ouvre le glossaire par lettre.

## Nouveautés v1.16.23

- **Pourcentage sur les knobs MIDI** : comme les faders, chaque knob affiche sa valeur en pourcentage au centre de l'arc, masqué avec le knob si l'emplacement est vide.

## Nouveautés v1.16.22

- **Knobs MIDI en vrais arcs** : la piste grise et l'arc violet sont désormais tracés en secteurs annulaires 270° (Solid=1) au lieu de simples segments radiaux.

## Nouveautés v1.16.21

- **Knobs MIDI visibles** : les 4 knobs sont répartis sur la largeur de la carte (au lieu d'être entassés à droite), arcs plus grands et plus épais, noms recentrés sous chaque knob.

## Nouveautés v1.16.20

- Correction de l'affichage du pourcentage des faders (un seul « % » au lieu de deux).

## Nouveautés v1.16.19

- **Pourcentage sur les faders MIDI** : la valeur de chaque fader est affichée en pourcentage (0-100 %), alignée à droite sur la ligne du nom, mise à jour en temps réel. Les emplacements vides restent masqués.

## Nouveautés v1.16.18

- **La carte Psychodata ouvre son skin Rainmeter** : le bouton **Ouvrir Psychodata** active directement le skin `Psychodata` (recherche Wikipédia intégrée avec champ de saisie, résultats cliquables, découverte aléatoire) au lieu d'ouvrir un terminal PowerShell. L'action terminal a été retirée du Launch.vbs.

- **Faders MIDI mieux espacés** : les rangées de faders ne touchent plus le bouton *Ouvrir le volet* (décalage de 10 px vers le bas).

## Nouveautés v1.16.17

- **Faders MIDI horizontaux** sur la carte : barres fines (12 px, un peu plus épaisses que les jauges de la Gestion réseau) avec le **nom complet de l'automatisation** sous chaque fader. Les knobs restent des molettes rondes (arc 270°), rangées sous les faders. La carte s'adapte (300 px de haut).
- **Nouvelle carte Psychodata** (colonne droite, sous la Gestion réseau) : bouton **Ouvrir le terminal** qui lance `PsychoData.ps1` — recherche psychologique Wikipédia avec recherche libre, découverte aléatoire, favoris et historique.

## Nouveautés v1.16.16

- **Faders et knobs en direct sur la carte MIDI** : la carte affiche jusqu'à 4 faders verticaux et 4 knobs (arc 270°) correspondant aux contrôles **assignés dans le volet MIDI** (banque ou profil actif), avec leur position mise à jour en temps réel (rafraîchi chaque seconde depuis le service MIDI Nexus). Slots vides masqués ; un message discret remplace la zone quand rien n'est assigné. La carte s'agrandit (210 px) et la section OUTILS RAPIDES descend d'autant.

## Nouveautés v1.16.15

- **Deux icônes sur la carte Caméra IP**, dans la même charte que les puces téléphone/appareil photo de la Gestion réseau (pastille 40×40, picto bleu dessiné) : un **dossier** qui ouvre les captures (clips enregistrés, dossier respectant la config) et des **réglages** qui ouvrent le volet Configuration section vidéosurveillance. (Les boutons texte restent aussi disponibles dans les outils rapides.)

## Nouveautés v1.16.14

- **Deux nouveaux boutons dans les OUTILS RAPIDES** : **⚙ Vidéosurveillance** (ouvre les réglages de la surveillance caméra : détection, clips, dossiers, conservation) et **▤ Dossier des captures** (ouvre le dossier des clips enregistrés — celui des réglages, ou `%LOCALAPPDATA%\Ziskbit\camera` par défaut). L'ouverture du dossier passe par `Launch.vbs` (nouvelle action `captures`), qui lit le dossier configuré dans `%LOCALAPPDATA%\Ziskbit\camera-surveillance.json`.

## Nouveautés v1.16.13

- **Débits réseau lisibles avec leur unité** : l'affichage montrait des octets bruts (`↓ 49610 ↑ 15858`) car les options `AutoScale`/`NumeralFormat` ne sont pas supportées sur les mesures Calc. Nouveau fonctionnement : mesures numériques en Ko et en Mo, et **deux textes superposés** (« ↓ 48,4 Ko/s ↑ 15,5 Ko/s » ou « Mo/s ») basculés automatiquement dès que le débit total dépasse 1 Mo/s (`IfCondition`).

## Nouveautés v1.16.12

- **Le bouton « Écran du boîtier » ne déborde plus du panneau** : les cartes des outils rapides mesurent en réalité 66 px de haut (le `Padding` vertical de Rainmeter s'ajoute au `H=42`) ; la 3ᵉ rangée descendait à y=876 pour un panneau de 874. Le panneau passe à 884 px.

## Nouveautés v1.16.11

- **Vitesse qBittorrent réparée sous la carte C411** : la mesure du texte de vitesse lisait le groupe n°8 d'une expression qui n'en compte que 5 (« Not enough substrings ») ; elle lit désormais le bon (n°5, `vitetxt`).

## Nouveautés v1.16.10

- **Nouveau bouton « Écran du boîtier »** dans les outils rapides : ouvre l'outil de réglage de l'écran segmenté du boîtier (contenu de chaque zone, test « 88 », marche/arrêt, état en direct). Le panneau s'agrandit d'une rangée (874 px) et l'action `ecran-boitier` a été ajoutée à `Launch.vbs`.

## Nouveautés v1.16.9

- **Réparation des débits réseau** (↓ ↑ sous la carte Gestion réseau) : les formules Calc contenaient des chaînes de texte, ce que Rainmeter refuse (`Calc: """ is unknown` — une mesure Calc est uniquement numérique). Les mesures passent en valeur numérique pure avec `AutoScale` (Ko/s, Mo/s, Go/s automatiques).
- **Réparation de la logique météo** : la mesure `StrLen` (inexistante dans Rainmeter) qui décide d'afficher la température ou « Météo non configurée » est remplacée par un `IfMatch` directement sur le texte renvoyé par le service.
- **Réparation de la jauge RAM** : l'alias `Memory` d'UsageMonitor n'est pas reconnu (`Alias=Memory was not a recognized Alias`) ; remplacé par des mesures natives `PhysicalMemory` (utilisée / totale / ratio / %).
- Le pied de page affiche enfin la vraie version (1.16.9) au lieu de 1.16.0.

## Nouveautés v1.16.8

- **Picto Éclairage redessiné** : l'ovale bleu qui tenant lieu d'icône (une `Ellipse` Rainmeter de 20×32 px) devient une vraie **ampoule** (verre + culot) dans la charte bleue de la carte, centrée dans sa pastille.

## Nouveautés v1.16.7

- **Pictos MIDI redessinés en boutons** : mêmes chips arrondies 40×40 que les boutons téléphone/appareil photo de la carte Gestion réseau, en violet. Pads 2×2 pour le M-Audio Trigger Finger Pro, clavier pour l'Arturia KeyLab — violet = actif, gris = désactivé, un clic bascule l'appareil.

## Nouveautés v1.16.6

- **Carte MIDI : pictos d'appareils cliquables** : la ligne « Banque A · prêt » laisse place à deux pictos dessinés — **pads pour le M-Audio Trigger Finger Pro**, **clavier pour l'Arturia KeyLab Essential 49 MK4**. Violets = appareil actif, gris = désactivé ; **un clic active ou désactive l'appareil** (le service ferme/ignore ses ports, réglage mémorisé dans le deck). La banque et le profil restent visibles dans le volet MIDI.

## Nouveautés v1.16.5

- **Fenêtre Lanceur supprimée** : le panneau séparé « FLOPPYNEXUS / Lanceur » (qui s'ouvrait sur le mauvais écran) n'existe plus. Ses quatre options sont maintenant des **icônes directement sur la carte Lanceur** du panneau, comme sur Gestion réseau : ▶ Générateur de lancements, ◉ Serveur NFC et volet des tags, ▣ Icône de lancement, ▤ Journal du lanceur. L'icône en zone de notification et la surveillance des disquettes ne changent pas. L'installeur retire le panneau Lanceur des installations existantes.

## Nouveautés v1.16.4

- **Carte MIDI : bouton dessous** : « Ouvrir le volet » se place maintenant sous le titre, comme sur les autres cartes (la carte passe à la même hauteur, 132 px). Le bas du panneau (Outils rapides, boutons, version) est décalé en conséquence.
- **Jauge Téléphone dégagée du bord** : dans la carte Gestion réseau, la 4ᵉ jauge collait au bord bas du cadre (4 px). L'espacement des rangées passe de 42 à 38 px : il reste désormais 16 px sous la dernière jauge, comme sur les côtés.

## Nouveautés v1.16.3

- **Ligne parasite supprimée** : un trait horizontal hérité de l'ancienne mise en page (704 px, `MeterDivider`) traversait la zone du haut — la ligne des températures « CPU · GPU » et la météo. Il est retiré : les cartes ont déjà leur propre contour, la séparation est nette.

## Nouveautés v1.16.2

- **Carte NFC : le volet ouvre, plus la page web** : le bouton **Serveur NFC et volet des tags** du panneau Lanceur démarre le serveur s'il ne tourne pas puis ouvre le **volet tkinter « Tags NFC et QR codes »** (fenêtre comme les autres volets : URL, QR codes, Renommer / Copier l'URL / Tester / Supprimer). Il ouvrait l'ancienne page web des tags, supprimée du serveur NFC (PR #72) : la page restée affichée ne répondait plus.

## Nouveautés v1.16.1

- **Carte caméra réparée** : le clic sur « Voir la caméra » affichait « Impossible de lier l'argument au paramètre « Path » » — `Camera.ps1` partait avec un **double BOM** qui collait au `param()` et empêchait la liaison de `-InstallRoot` (reste `$null` → `Join-Path` en erreur). BOM unique, et le script est durci : lecture de `launch.cfg` tolérante (commentaires en fin de ligne), variables d'environnement vérifiées avant `Join-Path`, identifiants illisibles ignorés au lieu de bloquer, journal technique dans `%TEMP%\ziskbit-camera.log` et message d'écran clair pointant vers ce journal. Exécution réelle validée : VLC démarre sur le flux RTSP.
- **Même double BOM corrigé** dans `telephone-disque.ps1` (bug actif : `param()` cassé à l'invocation), `ziskbit-launcher.ps1` et `appliquer-correctif-climat.ps1` (inoffensif là, mais non conforme à la règle « UTF-8 avec BOM » unique).

## Nouveautés v1.16.0

- **Picto appareil photo enfin reconnaissable** : en syntaxe Rainmeter, `Ellipse` prend un **centre et des rayons** — l'ancien objectif était un cercle de 22 px, plus gros que le boîtier, d'où la « tache ». Redessiné : boîtier 26×20, viseur et objectif en anneau concentrique (rendu validé au pixel près avant déploiement). Picto téléphone : bouton home recentré.
- **Bouton MIDI qui débordait du cadre** : `Padding` s'ajoute à `W` (114 + 24 = 138 px) ; le passage à X=234 en 1.15.0 faisait sortir le bouton de la carte. Repassé à X=224 / W=100 → fin à 348, marge de 20 px.
- **Températures : affichage par défaut** — la ligne « CPU … · GPU … » est désormais visible en permanence avec les valeurs du service (GPU toujours fourni par nvidia-smi) ; le repli « service absent » bascule via `IfMatch` sur la réponse de `/systeme`, le même mécanisme éprouvé que la météo (une mesure Calc dont la valeur ne change pas n'était jamais réévaluée — cause du blocage « CPU — · GPU — »).
- **Météo encore plus grande** : picto animé 48 px, température 14 pt, et **virgule française** (« 9,4 °C » au lieu de « 9.4 °C »).
- construire-rmskin : VERSION 1.16.0.

## Nouveautés v1.15.0

- **Températures CPU/GPU enfin visibles** : la condition d'affichage était posée sur la mesure CPU, dont la valeur ne change jamais quand le CPU est absent — Rainmeter ne réévaluait donc jamais, même quand le service donnait la température GPU. La bascule « / » passe par une mesure dédiée qui change réellement.
- **Rond du bouton photo réparé** : `Ellipse 0,0,40,40` dessinait un cercle de **80 px** (centre + rayons, pas coin + taille) qui débordait sur la carte Surveillance C411 ; il fait 40 px, centré dans son rond.
- **Carte MIDI** : le sous-titre (« Banque A · prêt » / « Contrôleurs physiques ») ne passe plus sous le bouton.
- **Météo agrandie** : picto animé porté de 26 à 38 px et température en 12 pt (gras), à côté de l'horloge.

## Nouveautés v1.14.0

- **Utilisation GPU réparée** : `nvidia-smi` renvoie des décimales sur certains pilotes (« 42.20 ») et le service rejetait la valeur — le skin restait à 0 %. Conversion corrigée côté service, et le skin retombe sur le compteur Windows natif quand le service ne donne rien.
- **Températures affichées correctement** : la substitution du skin remplaçait le chiffre « 0 » dans n'importe quelle valeur (40 °C → « 4—°C ») ; elle ne masque plus que la valeur absente (-1 → « — »). Le relevé se fait en arrière-plan : l'endpoint `/systeme` répond instantanément (il plantait même dans la 1.13.0 du dépôt).
- **Débit réseau sur sa propre ligne** dans la carte Gestion réseau : « ↓ … ↑ … » a désormais l'espace réservé entre le sous-titre et la première jauge, il ne flotte plus au-dessus des pictos.
- **Carte MIDI et picto photo peaufinés** : titre, sous-titre et bouton recentrés verticalement, pictogramme appareil photo aligné dans son rond.
- **`construire-rmskin.py`** : `VERSION` recalée sur le skin (le bump avait été oublié depuis la 1.13.0) → 1.14.0.

## Nouveautés v1.8.5

- **« Préparer les appareils » réparé** : le bouton appelait un module qui n'existait pas (`setup_gui.py`) ; il lance maintenant `enregistrer-identifiants-camera.ps1` (identifiants caméra IP, chiffrés pour ce compte Windows).
- **`Mettre-a-jour-les-applications.cmd` met aussi à jour le skin** dans `Documents\Rainmeter\Skins\ZiskbitPanel` et rafraîchit Rainmeter : un seul outil pour tout remettre à niveau, plus besoin du rmskin ; l'ancien `Mettre-a-jour-le-skin.vbs`, qui recopiait de vieilles versions, a été supprimé.

## Nouveautés v1.8.4

- **Bouton Photos intégré à la carte Gestion réseau** : le rond bleu-gris qui flottait devient un carré arrondi pastel (même style que les icônes de cartes), aligné sur la ligne du titre, avec un pictogramme appareil photo dessiné dans la couleur des icônes.
- **Débit réseau en unités françaises** : « ↓ 8,0 Ko/s ↑ 1,2 Mo/s » au lieu de « ↓ 8.0 k ↑ 1.1 k /s » (échelle automatique o/s → Ko/s → Mo/s → Go/s).
- **Police du débit et du badge de version plus discrètes** (réduites d'un cran).

## Nouveautés v1.8.3

- **Jauges Gestion réseau réparées** : la réparation v1.8.2 avait laissé des réglages `Y=...W=...` collés (clés d'une seule lettre) — les barres de jauge et leurs libellés ne s'affichaient plus. Toutes les lignes sont maintenant propres.
- **Mise à jour des applications sans réinstallation** : `Mettre-a-jour-les-applications.cmd` (à la racine du dépôt) télécharge la branche choisie du dépôt GitHub et recopie `apps`, `lanceur` et `docs` dans l'installation (`HKLM\Software\Ziskbit`, sinon `C:\Ziskbit`). Idéal quand le skin est à jour mais que `C:\Ziskbit\apps` est ancien (bouton Configuration ou Préparer les appareils « module non présent », erreur photos.py, erreur 67 du téléphone…).

## Nouveautés v1.8.2

- **Bouton ⚙ Configuration** dans la rangée « Outils rapides » : ouvre le nouveau volet Configuration (météo, réveil serveur).
- **Badge de version** « Ziskbit - [version] - [date de mise à jour] » en bas à droite du panneau.
- **Panneau réparé** : des fins de ligne avaient fusionné des réglages `X=`/`Y=`/`W=` — c'est ce qui faisait « se balader » des pictos et disparaître des jauges Gestion réseau. Tout est recollé.
- **Libellé « CONTRÔLE DE LA MAISON »** supprimé.
- **Bouton Photos** : picto appareil photo dessiné (Shape) au lieu de l'emoji 📷, rendu identique sur tous les PC.

## Nouveautés v1.8.0

- **Bouton Photos** : rond, picto 📷, action réparée (elle était vide).
- **Vitesses qBittorrent** affichées en Ko/s, Mo/s, Go/s.
- **Panneau épuré** : en-tête décoratif et pied de page retirés, horloge/date/débit en haut, hauteur réduite à 720 px.

## Gestion réseau : nouveautés v1.7.0

- **Voyant de disponibilité** : un point vert/rouge devant chaque disque (serveur joignable ou non).
- **Jauge rouge d'alerte** : quand un disque dépasse le **seuil de 95 %** (configurable via `seuil_alerte` dans `stockage.json`), la jauge passe en rouge, la GUI le signale et l'icône du Lanceur affiche un ballon de notification.
- **Double-clic sur une jauge** : ouvre le disque dans l'Explorateur (info-bulle = chemin exact).
- **Débit réseau en direct** sous la date (↓ / ↑ par seconde).
- Côté application **Gestion réseau** : bouton **⚡ Réveil serveur** (Wake-on-LAN, MAC mémorisée), **⏏** déconnecter le partage, **🔗** monter une lettre de lecteur persistante, **🔍** plus gros dossiers/fichiers (top 20), double-clic pour ouvrir, et panneau **SANTÉ DU RÉSEAU** (serveur + service stockage).

## Catégories C411 (menus et sous-catégories)

Dans la fenêtre C411 comme dans le tableau de bord web, la catégorie se choisit avec les **menus et sous-catégories de C411** (Films & Vidéos · Série TV, · Animation Série, · Documentaire…, Ebook · BDs…, Musique, Logiciel, Jeu Vidéo, Émulation, GPS). Les catégories c411 surveillées (Torznab) suivent **automatiquement** les choix : ajouter une surveillance « Animation Série » ajoute les animés à la surveillance, rien d'autre n'est jamais téléchargé.

## Divers

Le skin ne contient aucun secret. Il retrouve le dossier d'installation à partir du raccourci Ziskbit du menu Démarrer, y compris si un autre emplacement a été choisi. La caméra lit la configuration locale et les identifiants protégés de l'utilisateur Windows.

`construire-rmskin.py` reconstruit le paquet `.rmskin` (Python 3) à partir des fichiers du dossier.
