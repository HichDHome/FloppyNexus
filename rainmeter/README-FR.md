# FloppyNexus Panel — Rainmeter

Tableau de bord clair aux accents translucides, avec raccourcis vers les fonctions FloppyNexus.

## Mise à jour (recommandé)

1. Double-clique sur **`Mettre-a-jour-le-skin.vbs`** (dans ce dossier).
2. C'est tout : les fichiers du skin sont recopiés dans `Documents\Rainmeter\Skins\FloppyNexusPanel` et Rainmeter est actualisé automatiquement. À refaire après chaque mise à jour du dépôt.

## Installation manuelle

1. Décompresse `FloppyNexusPanel.zip`.
2. Copie le contenu du dossier dans `Documents\Rainmeter\Skins\FloppyNexusPanel` (`FloppyNexusPanel.ini`, `Lanceur.ini`, `Launch.vbs`, `Camera.ps1`).
3. Dans Rainmeter, choisis **Actualiser tout**, puis charge `FloppyNexusPanel\FloppyNexusPanel.ini`.

Le panneau ouvre les interfaces complètes déjà présentes : éclairage (pièces, lampes, couleurs et scènes), climat (splits et horaires ONECTA), caméra IP (identifiants du coffre Windows) et **Lanceur**. La carte **Lanceur** ouvre un panneau dédié qui regroupe les options de lancement : **Générateur de lancements** (disquette + tag NFC + QR code pour un jeu Steam, Xbox, un programme ou un lien), **Serveur NFC et page des tags** (démarre le serveur s'il ne tourne pas puis ouvre la page dans le navigateur), **Icône de lancement** (zone de notification, menu complet) et **Journal du lanceur**. Le bouton **Préparer les appareils** ouvre l'assistant local; **Ouvrir le journal** affiche le journal du lanceur. La carte **Surveillance C411** ouvre le tableau de bord C411 (état, ratio, filtres et favoris) — elle démarre le service au besoin et affiche son état en direct sur le panneau. Les jauges **Stockage réseau** suivent les disques J et P (SERVEUR).

Le skin ne contient aucun secret. Il retrouve le dossier d’installation à partir du raccourci FloppyNexus du menu Démarrer, y compris si un autre emplacement a été choisi. La caméra lit la configuration locale et les identifiants protégés de l’utilisateur Windows.

Le Rainmeter Skin Packager officiel peut produire un fichier `.rmskin` depuis ce dossier. Le ZIP fourni est destiné à une installation manuelle; il ne faut pas simplement le renommer en `.rmskin`, car Rainmeter vérifie son format de paquet.
