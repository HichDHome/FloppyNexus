# Ziskbit — Idées d'évolutions (récapitulatif v2)

Document prospectif : **toutes les idées listées ici sont des pistes non démarrées** —
aucune n'est engagée, planifiée ou en cours ; chacune attend d'être arbitrée.
Elles couvrent : disquettes, téléphone/NFC, MIDI/FL Studio, caméra, climat, jeux,
familial, santé, lanceur, le skin Rainmeter (cartes, volets, outils, esthétique)
et les nouveaux volets graphiques.

---

## 1. Disquettes et `launch.cfg`

- **`type=script`** — exécuter un `.ps1`/`.py` présent sur la disquette elle-même, avec `args=` et garde-fou `confirm=yes`.
- **`type=chaine`** — plusieurs actions en séquence (mode « soir » : lampe + musique + écrans).
- **`on-insertion=` / `on-retrait=`** — généraliser au format les deux moments déjà exploités par la musique.
- **`type=disquette`** — kits : une clé « mode jeu » qui pointe vers plusieurs `launch.cfg`.
- **Disquettes virtuelles** — un `launch.cfg` posé sur le disque se comporte comme une clé (test sans manip physique).

## 2. Téléphone et NFC

- **Notifications PC → téléphone** — ntfy.sh (auto-hébergeable) : import terminé, détection caméra, disquette insérée.
- **QR code de secours** — imprimable : redémarrer le lanceur, éteindre les lampes, tout arrêter.
- **Volet batterie téléphone** — lecture WebDAV d'un fichier mis à jour par l'appli serveur du téléphone.
- **Webhook générique (`type=webhook`)** — le serveur NFC devient la petite API locale du PC (Home Assistant, scripts).

## 3. MIDI

- **Profils par fenêtre enfant** — dans FL Studio, le plugin ouvert au premier plan change de banque.
- **Enregistreur de macros MIDI** — mémoriser une séquence de pads, la rejouer en un appui.
- **Troisième layout** — contrôleur type Launchpad en grille, feedback couleur par action.

## 4. Caméra et surveillance

- **Plages horaires de détection** — nuit seulement, semaine / week-end.
- **Regroupement des alertes** — un ballon par jour et par type, mini-résumé dans le volet.
- **Export GIF / MP4 court** — clip détecté transformé en extrait partageable.

## 5. Climat, énergie et domotique Tuya

- **Assistant « quitter la maison » / « retour »** — coupe splits + lampes, vérifie qBittorrent ; restaure au retour.
- **Historique des consignes** — CSV local + courbe dans le panneau (quota 200 appels/jour déjà géré).
- **Prise connectée conso** — une prise Tuya mesure le PC : détection « PC éteint » → extinction lampes/écrans.
- **Scènes Tuya importées** — scènes du compte exposées comme actions NFC/disquettes (« tout éteindre », « soirée »).

## 6. Jeux

- **Disquette « sauvegarde »** — sauvegardes Steam/émulateurs copiées sur la clé (`robocopy`), comme une vraie disquette de save.
- **GameRoulette améliorée** — filtres par durée, exclusion des jeux en cours, bouton « re-tirer » dans le ballon.
- **Chronomètre de session** — `minutes=60` dans le `.cfg` : ballon d'avertissement puis extinction propre (idéal enfants).

## 7. Usage familial

- **Disquette « kiosque invités »** — liste blanche d'actions dans le `.cfg`, pour prêter le PC sans tout donner.
- **Disquette « focus »** — bloque les sites distracteurs via hosts réversible, restauré au retrait de la clé.

## 8. Santé du PC

- **Disquette « check-up »** — espace disque, températures, updates en attente, et analyse antivirus de la clé insérée (`MpCmdRun`).
- **Disquette « nettoyage »** — `%TEMP%`, corbeille, caches navigateur ; dry-run d'abord (`confirm=yes`).

## 9. Photos

- **« Ce jour il y a un an »** — ballon quotidien ou carte du panneau avec une photo datée du jour, années précédentes.
- **Doublons visuels** — comparaison de vignettes (Pillow) pour les quasi-doublons, au-delà du SHA-256 existant.

## 10. Lanceur et pilotage

- **Statistiques d'usage** — le journal des lancements alimente un « top 5 des modes ce mois-ci » (et guide vos priorités).
- **Mode « ne pas déranger »** — coupe musique, ballons, surveillances ; pilotable MIDI ou NFC.

## 11. Skin Rainmeter — nouvelles cartes et volets

- **Carte « Musique en cours »** — titre/artiste/pochette + contrôles lecture via le plugin WebNowPlaying (WMP, Spotify, navigateur) ; option : la lampe Tuya se synchronise sur la dominante de la pochette.
- **Carte « Disquettes récentes »** — les 5 dernières clés insérées, horodatées, pastille colorée par type, cliquables pour relancer.
- **Volet « Journal unifié »** — tous les journaux (lanceur, NFC, caméra, imports) dans une seule fenêtre avec recherche et filtres.
- **Volet « Réveil et minuteurs »** — minuteurs nommés (5/10/25 min, personnalisé) ; à la fin : ballon + lampe colorée ; un réveil peut coupler musique + montée de lumière.
- **Volet « Statistiques »** — top des modes lancés, temps de jeu par titre, import photos par mois.
- **Volet « Sauvegardes »** — lancement de la disquette « sauvegarde », historique des copies, état de la dernière.
- **Carte « Réseau » étendue** — appareils vus sur le Wi-Fi (table ARP), détail qBittorrent (ratio, filtres).
- **Carte « Calendrier »** — lecture d'un `.ics` local ou URL, affichage des 3 prochains événements, lampe colorée 10 min avant un rendez-vous.
- **Carte « Conso / batterie »** — consommation de la prise Tuya, batterie du PC et du téléphone (volet batterie ci-dessus).

## 12. Skin Rainmeter — outils rapides

- **« Je quitte »** — un bouton : lampes off, splits off, qBittorrent en pause, PC verrouillé (voir top 3).
- **Disquette au hasard** — relance une des disquettes récentes, ou lance un jeu aléatoire.
- **Minuteur express** — clic → 5/10/25 min, affiché en anneau sur l'horloge.
- **Notes rapides** — petit bloc-notes épinglé (fichier txt local), lisible sur la carte.
- **Capture d'écran** — vers `Phototheque\Captures\`, avec ballon de confirmation.
- **QR de l'IP locale** — pour connecter un appareil (NFC, WebDAV) sans chercher l'adresse.
- **Bascule « ne pas déranger »** — état visible sur la barre d'état.

## 13. Skin Rainmeter — esthétique

**Appliqué par `habiller-panneau.py`** : coins arrondis (rayon 6), ombre douce derrière chaque carte (+3/+4 px, alpha 55),
survol des cartes (fond `#CardHover#`, contour `#Blue#`).

**Appliqué par `anneaux.inc`** : anneaux radiaux CPU/GPU/RAM en `Roundline` (fond `#Line#`, valeurs `#Blue#`/`#Teal#`).

**Pistes restantes** : dégradé d'arrière-plan ; titres en petites majuscules espacées ; sparklines réseau/qBittorrent ;
anneau « journée » autour de l'horloge + pastille Pomodoro ; températures colorées par seuil (`IfCondition`) ;
thème jour/nuit automatique ; sync du liseré avec la couleur d'éclairage Tuya/OpenRGB ; mode veille (estompage
`Alpha 60` sauf l'horloge) ; vignette météo ; pulse de l'icône disquette à l'insertion ; boutons qui « s'enfoncent » ;
point d'activité MIDI sur la carte MIDI.

## 14. Sécurité et robustesse

- **Vérificateur de `launch.cfg`** — dans le volet Lanceur : champs inconnus, chemins morts.
- **Extension DPAPI** — token NFC et identifiants WebDAV chiffrés comme la caméra et Daikin.

## 15. Nouveaux volets (interface graphique)

- **Volet « Disquettes »** — liste des disquettes connues (nom, type, dernier lancement) ; éditeur de `launch.cfg` par type (recherche Steam installée, sélecteur de fichier) ; vérificateur avec pastilles vertes/rouges et bouton « Réparer » ; bouton « Tester » par ligne.
- **Volet « Surveillance »** — galerie des clips par jour avec vignettes et filtre par type (personne/animal/véhicule) ; lecteur intégré, export GIF ; curseur de sensibilité et plages horaires modifiables ; aperçu live RTSP en vignette.
- **Volet « Sauvegardes »** — carte par source (photothèque, saves de jeux, cours) vers destination (clé USB, `T:`) ; progression, historique daté ; proposition automatique à l'insertion d'une clé.
- **Volet « Statistiques »** — top des modes lancés, temps de jeu par titre, imports photos par mois, « ce jour il y a un an » avec navigation par date (données issues du journal du lanceur).
- **Volet « Minuteurs et réveil »** — minuteurs nommés avec anneau de progression (volet + panneau) ; fin : ballon + lampe clignotante ; réveil avec montée de lumière Tuya puis musique en fondu, sans tâche planifiée Windows.
- **Volet « Journal unifié »** — tous les journaux (lanceur, NFC, caméra, imports) horodatés, recherche + filtres, pastille d'erreur par service, bouton « Copier le diagnostic » pour les issues GitHub.
- **Volet « Réseau » (extension Gestion réseau)** — appareils vus sur le Wi-Fi (table ARP) avec icônes, bouton « Monter T: » par téléphone, QR de l'IP du PC, détail qBittorrent (ratio, pause/reprise).
- **Volet « Apparence »** — thème jour/nuit/auto, palette d'accent, masquage des cartes inutilisées (climat, caméra), aperçu en direct via `!Refresh`.

À construire en premier : **Surveillance** (les clips existent, il manque l'œil), **Disquettes** (l'éditeur de config devient une expérience), **Journal unifié** (simple lecture de fichiers, rentable pour débugger tout le reste).

## 16. MIDI et FL Studio

- **Pont FL Studio** — script de contrôleur Python (FL 20.7+) « Ziskbit Bridge » : FL envoie son état (lecture, record, pattern, BPM, mode pattern/song) via un port loopMIDI dédié, décodé par `midi-nexus.py` → pads illuminés selon l'état réel de FL, carte FL sur le panneau Rainmeter, et pilotage natif (patterns, transport) depuis le volet.
- **Profils par projet** — la barre de titre de FL donne le nom du `.flp` ouvert : profil et banques nommées par projet (A = Batterie, B = Mixage, C = OBS, D = Navigation).
- **Modèles de mapping FL** — préréglages en un clic dans l'éditeur d'action : transport (Play/Stop/Record/métronome), patterns 1-16 avec feedback, mixeur 1-8 (assistant de liens CC, fader 9 = master), plugin picker, mode Performance (pads = clips de live).
- **XY pad virtuel** — zone tactile 2 axes dans le volet (filtre × résonance, volume × pan) envoyant deux CC via loopMIDI.
- **Pad accords** — un pad = un accord (majeur/mineur/7e, gamme choisie) : le DAW reçoit les notes enrichies.
- **Éditeur tabulaire** — vue « tableur » des contrôles × 4 banques, import/export JSON des profils.
- **Snapshots mixage** — sauver/restaurer l'état Voicemeeter + faders par projet.
- **Anti-conflit retransmission** — option « ne pas retransmettre les CC consommés par Ziskbit » (le pad qui lance OBS ne joue pas une note parasite).
- **Détection matérielle** — ballon « Trigger Finger détecté → profil OBS chargé » au branchement.
- **Enregistreur de gestes** — mémoriser une séquence de mouvements de fader, rejouée dans FL comme automatisation CC.

Ordre conseillé : **modèles de mapping FL** (rapide, valeur immédiate), puis **pont FL Studio** (le vrai bond : feedback lumineux réel + carte Rainmeter FL).

---

## ⭐ Top 3 recommandé

1. **« Je quitte »** — une action unique (bouton skin + disquette + NFC) : lampes off, splits Daikin off,
   qBittorrent en pause, PC verrouillé. Zéro matériel nouveau, fédère tout l'existant, valeur quotidienne maximale.
2. **Barre d'état + carte « Disquettes récentes »** — transforme le panneau en vrai tableau de bord :
   l'état des services d'un coup d'œil (lanceur, NFC, MIDI, téléphone) et la relance d'une disquette en un clic.
3. **Carte « Musique en cours »** (WebNowPlaying) — titre, artiste, pochette et contrôles sur le skin,
   avec la lampe synchronisée sur la pochette : l'effet le plus spectaculaire pour l'usage le plus fréquent.
