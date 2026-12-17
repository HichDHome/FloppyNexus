# Guide du volet MIDI — notice d'utilisation

Bienvenue ! Ce guide explique **tout** ce que le volet **MIDI** de Ziskbit sait faire, pas à pas, pour un débutant comme pour un utilisateur avancé. Ziskbit transforme tes pads, faders et knobs en **lanceurs physiques** : tu appuies sur un pad de ton contrôleur, et une action se déclenche (lancer OBS, ouvrir un site, envoyer un raccourci clavier…).

> Fiches techniques du matériel (dimensions, CC par défaut, manuels constructeur) : [`MIDI-MATERIEL.md`](materiel/MIDI-MATERIEL.md).

---

## 1. Ouvrir le volet

1. Ouvre le **Lanceur Ziskbit**.
2. Menu → **« MIDI (contrôleurs) »**.

La fenêtre **« Ziskbit · MIDI »** s'ouvre. Le service d'écoute démarre tout seul (bouton **Arrêter le service / Démarrer le service** permet de le mettre en pause).

---

## 2. Tour du propriétaire

Voici le volet complet avec le M-Audio Trigger Finger Pro affiché. Chaque zone numérotée est expliquée juste en dessous.

![Vue annotée du volet MIDI](midi-guide/captures/volet-annote.png)

| Zone | Nom | À quoi ça sert |
|---|---|---|
| 1 | **Entête** | État du service + bouton **Apprendre un contrôle (MIDI Learn)** |
| 2 | **Banques & sortie MIDI** | 4 banques A/B/C/D de mappings + choix du port loopMIDI pour la retransmission |
| 3 | **Onglets contrôleurs** | Bascule entre **M-Audio Trigger Finger Pro** et **Arturia KeyLab Essential 49** |
| 4 | **Réplique photo-réaliste** | Ton contrôleur dessiné sur sa photo officielle : **chaque contrôle est cliquable** |
| 6 | **Éditeur d'action** | Le mapping du contrôle sélectionné : type d'action, cible, couleur… |
| 7 | **Journal en direct** | Toutes les activités : déclenchements, profils activés, erreurs |

Le contrôleur affiché réagit en permanence : à chaque appui physique sur un pad, le pad **s'illumine en blanc** sur la photo ; les faders montrent leur niveau, les knobs dessinent un arc.

![Pad frappé : il s'illumine en blanc](midi-guide/captures/flash-pad.png)

---

## 3. Choisir son contrôleur (les onglets)

Un seul contrôleur est affiché à la fois, pour lui laisser tout l'espace :

![Barre d'onglets avec le KeyLab affiché](midi-guide/captures/volet-keylab.png)

- Clique sur **« M-Audio Trigger Finger Pro »** ou **« Arturia KeyLab Essential 49 MK4 »** dans la barre *Contrôleur affiché*.
- L'onglet actif est en **bleu**.
- Si tu utilises le **MIDI Learn** pendant que le mauvais onglet est affiché, Ziskbit **bascule tout seul** sur le contrôleur qui a parlé.

La réplique est **au bouton près** : pads numérotés 13-16 en haut comme sur le matériel, 4 knobs + 4 faders, transport, 16 pas-à-pas, clavier 49 touches du KeyLab… Clique n'importe où : la zone cliquable est calibrée sur la photo.

---

## 4. Assigner une action à un contrôle (le cœur du système)

### Pas à pas

1. **Clique sur le contrôle** à assigner dans la réplique (un pad, un fader, un knob, un bouton de transport…). Il est entouré de turquoise et l'**Éditeur d'action** s'ouvre en bas.
2. Renseigne :
   - **Nom affiché** : le nom qui apparaîtra dans le journal et les notifications (ex : « Lancer OBS »).
   - **Type d'action** (voir le tableau ci-dessous).
   - **Cible** : le chemin, l'adresse ou les touches, selon le type. Le bouton **Parcourir…** aide pour les fichiers.
   - **Arguments / touches** : arguments du programme (ex : `--minimized`).
   - **Badge Rainmeter** : le texte court affiché sur le panneau Rainmeter quand l'action se déclenche (ex : « OBS »).
3. Coche **Action active (mappée)**.
4. Clique **Enregistrer** (vert). Utilise **Tester** (bleu) pour essayer sans enregistrer, **Effacer le mapping** (rouge) pour retirer l'action.

![Éditeur d'action rempli pour un raccourci clavier](midi-guide/captures/editeur-keylab.png)

### Les types d'action

| Type | Cible | Exemple |
|---|---|---|
| **Aucune (contrôle libre)** | — | Le contrôle ne fait rien (il reste utilisable en MIDI) |
| **Lancer un programme (.exe)** | Chemin du .exe | `C:\Program Files\obs-studio\bin\64bit\obs64.exe` + argument `--minimized` |
| **Lancer une disquette (.cfg)** | Fichier `launch.cfg` du Lanceur | Lance un jeu/exe/site configuré en disquette Ziskbit (formats `exe`, `url`, `steam`) |
| **Ouvrir un site web** | Adresse | `https://www.youtube.com` |
| **Raccourci clavier (ex : OBS, DAW)** | Combinaison de touches | `ctrl+shift+r` (Enregistrer dans OBS), `ctrl+alt+1` (scène 1) — touches séparées par des espaces : `ctrl shift f1` |
| **Commande Windows / script** | Commande | `notepad.exe`, `shutdown /s /t 0`, un `.bat`… |
| **Voicemeter (paramètre)** | Paramètre Voicemeeter | Volume d'une bande via VoicemeeterRemote (si Voicemeeter est installé) |

> **Astuce OBS / DAW** : le raccourci clavier est envoyé à la fenêtre **active**. Mets OBS au premier plan, frappe le pad → c'est OBS qui reçoit le raccourci.

### Ce qui se passe à l'appui

1. Le pad **s'illumine en blanc** sur la réplique.
2. L'action se déclenche (programme lancé, touches envoyées…).
3. Une **notification Windows** confirme le lancement.
4. Le **journal en direct** trace la ligne, et le panneau Rainmeter affiche le badge.

---

## 5. MIDI Learn : sans toucher à la souris

Plutôt que de cliquer sur la réplique, appuie **physiquement** sur le contrôle :

1. Clique **Apprendre un contrôle (MIDI Learn)** (le bouton passe en bleu).
2. **Frappe le pad** (ou bouge le fader) sur ton contrôleur : le message MIDI est capté au vol et le contrôle correspondant est identifié.
3. L'éditeur s'ouvre sur ce contrôle : choisis l'action, enregistre.

![MIDI Learn en attente d'un appui](midi-guide/captures/midi-learn.png)

Le Learn fonctionne même si le contrôle est sur l'**autre** contrôleur : l'onglet bascule automatiquement.

---

## 6. Les banques A / B / C / D

Chaque contrôle peut avoir **4 actions différentes**, une par banque :

1. Clique **Banque A**, **B**, **C** ou **D** en haut du volet.
2. Assigne les actions de cette banque (même procédure que la section 4).
3. Change de banque quand tu veux depuis le volet : les mappings actifs deviennent ceux de la banque choisie instantanément (le service suit en continu), et le panneau Rainmeter affiche la banque active.

Exemple classique : banque A = lanceurs de programmes, banque B = raccourcis OBS, banque C = raccourcis FL Studio, banque D = libre.

Dans l'éditeur, la liste **Modifier :** montre la banque en cours (et les profils, voir ci-dessous) — tu peux aussi y basculer.

---

## 7. Profils automatiques par application

Encore plus fort : les mappings peuvent dépendre de **l'application au premier plan**.

1. Dans l'éditeur, liste **Modifier :** → choisis **Profil · nom-app** (ex : `Profil · obs.exe`).
2. Assigne les actions de ce profil.
3. Dès que cette application passe au premier plan, ses mappings **passent devant la banque** automatiquement ; quand tu quittes l'application, retour à la banque active.

Exemple : pad 13 = « Démarrer l'enregistrement » **seulement quand OBS est au premier plan**, et « lancer un jeu » le reste du temps.

---

## 8. Personnaliser les couleurs des pads

Pour que la réplique ressemble à ton matériel (pads RVB du Trigger Finger Pro) :

1. Sélectionne le contrôle (clic ou MIDI Learn).
2. Dans l'éditeur, ligne **Couleur du contrôle** → **Choisir…** :

![Fenêtre de choix de couleur](midi-guide/captures/fenetre-couleurs.png)

3. Choisis une couleur de la **palette façon pads RVB** (rouge, ambre, vert, cyan, bleu…) ou **Personnalisée…** pour n'importe quelle teinte Windows.
4. **Retirer** ramène le rendu par défaut.

La couleur est dessinée en voile translucide sur le pad et sert aussi de couleur de flash. Elle est mémorisée dans le deck et revient au prochain lancement.

> **Important** : la couleur ne change **rien côté matériel** — les pads RVB du Trigger Finger Pro se règlent uniquement sur le contrôleur lui-même (MIDI Edit → page couleurs), et le KeyLab Essential n'a pas de pads RVB. Ziskbit ne fait que **refléter** tes réglages matériels dans l'interface.

---

## 9. Jouer en même temps dans FL Studio (retransmission MIDI)

Par défaut, les contrôleurs ne parlent qu'à Ziskbit. Pour que ton DAW continue de tout recevoir :

1. Installe [loopMIDI](https://www.tobias-erichsen.de/software/loopmidi.html) et crée **un port virtuel** (bouton **+** de l'appli loopMIDI, dans la zone de notification) — une seule fois.
2. **C'est tout côté Ziskbit** : dès qu'un port loopMIDI existe, il est **choisi automatiquement** et la retransmission démarre (tu peux toujours en choisir un autre dans **Sortie MIDI (FL Studio, DAW…)**, ou « aucune » pour désactiver).
3. Dans FL Studio : Options → MIDI settings → active le port loopMIDI comme **entrée** (et désactive les entrées directes des contrôleurs pour éviter les doublons).

Résultat : **chaque message joué sur tes pads/faders est retransmis tel quel au DAW** pendant que Ziskbit exécute ses mappings — les deux en même temps.

---

## 10. Le journal en direct

Le panneau du bas trace tout :

- `pad_13 → Lancer OBS` : un mapping s'est déclenché ;
- `profil « obs.exe » activé` : un profil d'application a pris la main ;
- `sortie MIDI connectée : loopMIDI Port` : la retransmission est active ;
- les erreurs (fichier introuvable…) apparaissent en clair.

Si une action ne marche pas, **regarde d'abord le journal** : il dit ce qui a été tenté et pourquoi ça a échoué.

---

## 11. Dépannage (FAQ)

| Problème | Solution |
|---|---|
| « Vérification du service... » qui reste | Le service écoute sur le port 8416 ; vérifie qu'il n'est pas bloqué, ou clique **Arrêter/Démarrer le service** |
| Mon contrôleur n'apparaît pas / ne s'illumine pas | Branche-le (USB), vérifie qu'il est reconnu dans Windows ; le service détecte les ports contenant « trigger », « m-audio », « keylab » ou « arturia » |
| Le MIDI Learn ne capte rien | Vérifie que le service est actif (entête) et que le contrôleur est allumé ; réessaie après un appui franc |
| Mon action ne se déclenche pas | Journal : « fichier introuvable » → corrige la cible ; raccourci → l'application cible doit être au premier plan |
| Le DAW reçoit deux fois les notes | Dans FL Studio, désactive les entrées directes du contrôleur, garde uniquement loopMIDI |
| Je veux tout remettre à zéro | Efface le mapping contrôle par contrôle (**Effacer le mapping**) ; le deck complet est dans `%LOCALAPPDATA%\Ziskbit\midi-deck.json` |
| L'ancien `C:\Ziskbit\midi-deck.json` | Il est **importé automatiquement** au premier lancement |

---

## 12. Mémo ultra-court

1. Ouvrir le volet **MIDI** depuis le Lanceur.
2. Choisir l'onglet du contrôleur.
3. Cliquer un pad (ou **MIDI Learn** + appui physique).
4. Choisir le **type d'action**, la **cible**, **Enregistrer**.
5. Frapper le pad → ça se lance, le pad s'illumine, le journal trace.
6. Envie de 4 usages différents ? **Banques A-D**. Par application ? **Profils**.
7. Pour FL Studio en parallèle : **loopMIDI** (port créé = retransmission automatique).

Bons lancements ! 🎛️
