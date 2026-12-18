# Matériel MIDI — documentation technique

Fiches de référence des contrôleurs utilisés par le volet **MIDI** de Ziskbit, avec les manuels constructeur officiels. Ces informations ont servi à dessiner les contrôleurs dans le volet (`midi_gui.py`) et à définir les layouts (`Ziskbit/apps/layouts/`).

## Rendu photo-réaliste dans le volet

Le volet MIDI affiche chaque contrôleur **sur sa photo officielle** (rendu constructeur, vues de face) : `Ziskbit/apps/materiel/trigger-finger-pro.png` et `keylab-essential-49.png`. Les zones cliquables (pads, faders, knobs, transport, pas-à-pas, touches) sont calibrées **au bouton près** sur la photo via les rects des layouts ; chaque appui s'illumine par-dessus la photo. Les boutons absents du panneau avant (ex : REW/FF du Trigger Finger Pro, qui n'existe pas physiquement) ne sont pas représentés. Nécessite Pillow (installé avec le volet MIDI) ; sans Pillow, le volet retombe sur un dessin vectoriel stylisé.

Les deux contrôleurs sont présentés **en onglets** (barre « Contrôleur affiché : ») : un seul volet photo est montré à la fois — « Trigger Finger Pro » ou « KeyLab Essential 49 » — ce qui donne à chaque machine tout l'espace disponible. Le MIDI Learn bascule automatiquement sur l'onglet du contrôleur capté.

## M-Audio Trigger Finger Pro

- Manuel complet : [trigger-finger-pro-manuel.pdf](trigger-finger-pro-manuel.pdf)
- Photo : [trigger-finger-pro.png](trigger-finger-pro.png)

### Forme et dimensions

Format « boîte à rythmes » posé à plat : moitié gauche = contrôles (knobs, faders, boutons), moitié droite = grille de pads 4×4, rangée de 16 pas-à-pas sur toute la largeur en bas.

| | |
|---|---|
| Dimensions (L × P × H) | 33,7 × 30,8 × 7,0 cm (13,25″ × 12,13″ × 2,75″) |
| Poids | 1,95 kg |
| Alimentation | USB (adaptateur 6 V DC optionnel) |

### Matériel

| Élément | Détail |
|---|---|
| Pads | 16 pads 4×4, sensibles à la vélocité et à la pression, rétro-éclairés **RVB**, 4 banques (A–D) |
| Knobs | 4 encodeurs 360°, 4 banques |
| Faders | 4 faders 60 mm, 4 banques |
| Boutons assignables | 4, rétro-éclairés RVB, 4 banques |
| Step sequencer | 16 boutons pas-à-pas rétro-éclairés + 16 DEL |
| Transport | Play, Stop, Rec, Loop |
| Écran | LCD monochrome 68×4 |
| Sorties | USB + MIDI Out 5 broches |

### Carte MIDI réelle (mesurée sur le matériel le 18/12/2026, capture live banque A)

C'est **cette carte** que le layout `m-audio-trigger-finger-pro.json` utilise par défaut :

| Contrôles | Messages réels |
|---|---|
| Pads 1–4 (rangée du bas) | Note On canal 1, notes 48–51 |
| Pads 5–8 (2e rangée) | Note On canal 1, notes 52–55 |
| Pads 9–12 (3e rangée) | Note On canal 1, notes 60–63 |
| Pads 13–16 (rangée du haut) | Note On canal 1, notes 64–67 |

> Les notes 56–59 ne sont **pas utilisées** par les pads en banque A : l'ancienne table (36–51) décalait les trois rangées du haut — c'est corrigé. Si tu changes de banque de pads sur le matériel, recapture les notes (**clic droit → Mapper ce contrôle…** ou MIDI Learn).

Carte constructeur (documentation M-Audio, pour mémoire — non vérifiée sur notre unité) :

| Contrôles | Messages |
|---|---|
| Faders 1–4 | CC 20–23 (canal 1) |
| Knobs 1–4 | CC 30–33 (canal 1) |
| Step switches 1–16 | CC 60–75 |
| Transport (Stop/Play/Rec/Loop) | à capturer au cas par cas (clic droit → Mapper) |

Le numéro de note et la vélocité min/max de chaque pad se règlent **sur le matériel** en mode **Pad** (par banque). Le pressure sensor envoie du CC ou de l'aftertouch au choix (mode Pad, par banque) — Ziskbit filtre l'aftertouch et les notes dupliquées.

### Changer les couleurs des pads (sur le matériel)

Les couleurs RVB des pads **ne se règlent pas via MIDI** : elles se règlent dans l'éditeur du contrôleur lui-même, et Ziskbit les reflète côté interface :

1. Appuie sur **Pad** (mode Pad, l'écran affiche « Trigger Pads »).
2. Navigue avec les touches de fonction jusqu'à la page des **couleurs**.
3. Pour la banque affichée (A–D, touche **Pad Bank** pour changer), règle la couleur **« on »** (pad actif/frappé) et **« off »** (pad au repos) de chaque pad.
4. Même principe pour les 4 boutons assignables en mode **Ctrl** (page Buttons).

Côté Ziskbit : clic sur un pad dans le volet MIDI → **« Couleur du contrôle »** pour reproduire la couleur du matériel dans l'interface (palette compatible RVB des pads + couleur personnalisée).

## Arturia KeyLab Essential 49 MK4

- Manuel complet (FR) : [keylab-essential-49-manuel-FR.pdf](keylab-essential-49-manuel-FR.pdf)
- Photo : [keylab-essential-49.png](keylab-essential-49.png)

### Forme et dimensions

Format clavier maître : panneau de contrôles (pads 2×4, écran + molette, knobs, faders) au-dessus des 49 touches ; roues pitch/mod à gauche.

| | |
|---|---|
| Dimensions (L × P × H) | 79,0 × 24,0 × 7,0 cm |
| Poids | 2,76 kg |
| Alimentation | USB |

### Matériel

| Élément | Détail |
|---|---|
| Clavier | 49 touches sensibles (aftertouch canal par canal) |
| Pads | 8 pads de performance (2×4), sensibles à la vélocité |
| Knobs / faders | 9 knobs + 9 faders (centre de commande DAW + contrôles génériques) |
| Roues | Pitch bend + Modulation |
| Écran | Écran central + molette de navigation (presets Analog Lab / DAW) |

### Carte MIDI réelle (mesurée sur le matériel le 18/12/2026, capture live, mode User)

C'est **cette carte** que le layout `arturia-keylab-essential-49-mk4.json` utilise par défaut (port `MIDI 3`) :

| Contrôles | Messages réels |
|---|---|
| Knobs 1–9 | CC 74, 71, 76, 77, 93, 18, 19, 16, 17 (canal 1) |
| Faders 1–9 | CC 73, 75, 79, 72, 80, 81, 82, 83, 85 (canal 1) |
| Gros encoder (sous l'écran) | CC 114 (canal 1) |
| Transport | Play CC 21 · Stop CC 20 · Rec CC 22 · Loop CC 24 (canal 1) |
| Pads 1–8 | Note On **canal 10** : pads 1–4 = notes 40–43, pads 5–8 = notes 36–39 (+ aftertouch polyphonique) |
| Pitch | Pitch bend |
| Molette Mod | **NRPN** : CC 99 + CC 98 + CC 6 + CC 38 (non assignable simplement dans Ziskbit) |
| Clavier 49 touches | Note On canal 1, notes 36–84 |

> Attention : cette carte n'a **rien à voir** avec les CC Mackie du port MCU/HUI (réservé au DAW). Les anciennes tables (knobs 70–78, faders 80–88, pads 36–43) étaient fausses — d'où des contrôles « mal mappés » dans le volet avant recalage. Si le matériel est reprogrammé via MIDI Control Center, recapture (**clic droit → Mapper ce contrôle…** ou MIDI Learn).

## Utilisation simultanée avec FL Studio (ou tout autre DAW)

Le service `midi-nexus.py` fait de la **double écoute** :

1. Ziskbit écoute les ports physiques des contrôleurs et exécute ses mappings (programmes, disquettes, raccourcis…).
2. **Chaque message MIDI reçu est retransmis tel quel** vers le port de sortie choisi dans le volet (ex : un port virtuel **loopMIDI**), donc FL Studio continue de tout recevoir pendant que Ziskbit exécute ses mappings.

Installation type FL Studio :

1. Installe [loopMIDI](https://www.tobias-erichsen.de/software/loopmidi.html) et crée un port (ex : `loopMIDI Port`).
2. Dans le volet MIDI, choisis ce port dans **« Sortie MIDI »** : la retransmission est active.
3. Dans FL Studio : Options → Réglages MIDI → active l'entrée `loopMIDI Port` comme entrée (et **désactive** les entrées directes des contrôleurs pour éviter les doublons).
4. Pour des mappings propres à FL Studio, crée le profil `fl64` (menu « Modifier ») : ses mappings prennent le dessus quand FL Studio est au premier plan.

## Schéma du volet

Schéma de principe du volet (v2, époque « FloppyNexus », renommé Ziskbit depuis) : [schema-volet-midi.webp](schema-volet-midi.webp)
