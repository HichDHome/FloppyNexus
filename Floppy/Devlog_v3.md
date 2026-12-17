# Devlog v.3 — Système FloppyNexus

## Résumé des modifications
Ce document couvre l'ensemble des évolutions depuis le devlog v.2 (14/12/2026). Trois grands chantiers : l'**ambilight** (les lampes suivent l'écran), la **surveillance C411** de bout en bout (service local, fenêtre bureau, skin) et la **fiabilisation du skin Rainmeter et de l'installeur**, auxquels s'ajoute l'intégration du **RVB du PC via OpenRGB**.

### 1. Ambilight — les lampes suivent l'écran
*   **Moteur maison** (`ambilight.py`) : capture d'écran avec `mss`, moyenne des couleurs par zones (gauche / droite), lissage configurable, envoi vers les lampes Tuya. Chaque lampe tourne dans son propre fil de diffusion.
*   **Placement par lampe** : chaque lampe peut être assignée à `gauche`, `droite` ou `tout l'écran`. La configuration est persistée dans `ambilight.json`, partagée entre la CLI (`--fps`, `--lissage`, `--luminosite`, `--ecran`) et le panneau.
*   **Choix de l'écran analysé** : sélecteur dans le panneau lumière, persisté et appliqué à chaud — indispensable en configuration multi-écrans (l'ambilight suivait l'écran 1 au lieu du 2). Mode `--test` pour isoler un problème (lampe vs analyse d'écran).
*   **Panneau AMBILIGHT** dans la fenêtre Éclairage : bouton bascule « ▶ Ambilight / ■ Arrêter », un sélecteur de placement par lampe, statut rafraîchi automatiquement.

### 2. Éclairage — RVB du PC via OpenRGB
*   **Lampe virtuelle « PC RVB »** : le RGB de la carte mère et du ventilateur est piloté par le serveur SDK d'OpenRGB (127.0.0.1:6742), sans devices.json Tuya. L'interface est calquée sur les lampes Tuya (`set_colour`, `set_white_percentage`…) pour que le panneau et l'ambilight fonctionnent sans distinction.
*   **Mode Direct forcé** : à la connexion, le périphérique passe en mode Direct — en Color Cycle ou autre effet, les couleurs envoyées par le SDK sont ignorées.
*   **Pilote complet** : extinction (LED noires), luminosité avec fondu progressif (couleur modulée), température, minuteur et mode musique (no-ops assumés). Le pilote suit l'état local (allumée/éteinte, niveau).
*   **Diagnostics lisibles** : les cartes du panneau affichent désormais la cause réelle d'une panne (ex. « module 'openrgb' absent : lance pip install openrgb-python ») au lieu d'un générique « Hors ligne / erreur ».
*   **Robustesse** : plus de crash quand une lampe n'a pas d'IP (clé de protocole dérivée du nom pour OpenRGB).

### 3. Surveillance C411 — service local complet
*   **Service HTTP local** (`c411-service.py`, port 8412, accès limité au poste) : moteur c411-autodl embarqué, snapshot d'état, contrôles démarrage/arrêt, assistant de configuration locale, endpoint `/rainmeter` pour le skin.
*   **Catégories en arborescence** : menus et sous-catégories conformes à C411 (Films & Vidéos, Ebook, Musique, Logiciel, Jeu Vidéo, Émulation, GPS…), dérivation automatique des catégories Torznab. L'arborescence a toujours une valeur de secours (jamais vide).
*   **Fenêtre de bureau** (`c411_gui.py`) : état du moteur, ratio, CRUD des surveillances (titre + catégorie qBittorrent), et section **Téléchargements qBittorrent en direct** (liste triée, états traduits, rafraîchissement 5 s, marqueur « surveille »).
*   **Téléchargement restreint** : le moteur ne télécharge que ce qui correspond aux surveillances choisies — plus de « tout ce qui passe ».
*   **Intégration tray** : contrôles du service (état, démarrage, arrêt, redémarrage avec attente d'arrêt effectif) ajoutés au menu de la zone de notification.

### 4. Skin Rainmeter — panneau maison
*   **Carte Lanceur** avec panneau d'options dédié : remplace l'ancienne « Disquettes » et contourne les défauts de détection du curseur de la zone de notification.
*   **Carte Surveillance C411** : état du service affiché via l'option native `ErrorString` de WebParser (service arrêté → « service non lancé »).
*   **Carte Stockage réseau** : jauges J/P calculées **par le service local** (`shutil.disk_usage` sur les lecteurs mappés, servi par `/rainmeter`) et lues en WebParser — PowerShell/RunCommand a été éliminé car muet depuis Rainmeter. Lecteur absent → « Non connecté ».
*   **Paquet .rmskin valide** : découvert et reproduit le format exigé par SkinInstaller (footer binaire de 16 octets en fin de fichier : taille + drapeaux + clé `RMSKIN`). `construire-rmskin.py` le génère, versionné (v1.4.1).
*   **Leçons retenues** : bannir `Substitute` (syntaxe rejetée par le parseur actuel) et les `IfCondition` sur WebParser ; un seul mécanisme fiable (WebParser + service). Ligne « Ratio » retirée de la carte C411 tant que le moteur n'en produit pas.

### 5. Lanceur & installeur
*   **Zone de notification** refondue : réactive, tooltip dynamique, générateur de lancements réparé et accessible.
*   **Installeur construit en local** : `Construire l'installeur.vbs` produit `installateur\FloppyNexus-Setup.exe` sans CI ni outils distants (les caprices de makensis sur GitHub Actions ont eu raison de la CI).
*   **CI** : `build-installer.yml` conservé en déclenchement manuel uniquement.

### 6. Hygiène du dépôt
*   **Anonymisation complète** : plus aucune trace du nom d'utilisateur ni de la machine dans le dépôt public (chemins génériques, IP retirées des guides).
*   **Harnais de tests** C411 : surveillances (23 tests), nouvelles catégories (14), torrents (16 avec faux qBittorrent).

## Restant à date
*   **Release v1.0.0** : publier `FloppyNexus-Setup.exe` et `FloppyNexus-Panel.rmskin` en pièces jointes GitHub.
*   **Runtime embarqué** `C:\Floppy\runtime\Python` : `pythonw.exe.bak` à réparer ou à abandonner au profit du Python 3.12 local.
*   **Battletron** : sortie de `python ambilight.py --diagnostic` toujours attendue pour adapter ses commandes si besoin.

---
*Dernière mise à jour : 16/12/2026*
