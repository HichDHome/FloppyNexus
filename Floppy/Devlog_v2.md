# Devlog v.2 - Système FloppyNexus

## Résumé des modifications
Ce document détaille les améliorations majeures apportées au système d'automatisation **FloppyNexus** (version 2). L'objectif était d'ajouter une couche de visibilité et d'interactivité sans modifier la logique métier de base.

### 1. Système de Monitoring et Tooltip Dynamique
*   **Calcul de la RAM en temps réel :** Intégration d'un calcul dynamique de la consommation mémoire du script par le processus (`WorkingSet64` converti en Mo).
*   **Le "Cœur" d'affichage (uiTimer) :** Ajout d'un minuteur haute fréquence (500ms) dédié exclusivement à la mise à jour du *Tooltip* de l'icône dans la zone de notification. Cela garantit une réactivité parfaite de l'interface.
*   **Statuts Dynamiques :** Le script communique désormais son état interne via une variable de statut :
    *   `En veille` : État par défaut.
    *   `En attente` : Pendant les phases de pause (ex: attente du lancement d'un jeu Steam/Xbox).
    *   `Traitement` : Pendant le lancement effectif d'un exécutable ou d'un lien.

### 2. Journalisation Enrichie (Heartbeat)
*   **Log de santé (logTimer) :** Un nouveau minuteur injecte une ligne d'état dans le fichier journal toutes les 60 secondes.
*   **Contenu :** Chaque ligne inclut l'horodatage, le statut actuel et la consommation de RAM, permettant un diagnostic à distance de la stabilité du système.

### 3. Ergonomie et Interactions Souris
*   **Clic Simple :** Déclenche désormais l'ouverture du menu contextuel (au lieu d'être passif).
*   **Double-clic :** Ouvre instantanément le journal de bord (`floppy-launcher.log`) dans le Bloc-notes pour un accès rapide au diagnostic.

### 4. Architecture et Rétrocompatibilité
*   **Préservation du Moteur :** Aucune modification n'a été apportée aux fonctions `Resolve-FloppyPath`, `Start-Exe`, ou à la logique de lecture des fichiers `launch.cfg`.
*   **Stabilité :** Le système de Mutex (instance unique) et la gestion de la mémoire des disquettes (`$seen`) sont restés intacts.
*   **Gestion des ressources :** Utilisation de `[System.Windows.Forms.Application]::DoEvents()` pour garantir que l'icône ne gèle jamais, même pendant les longues attentes de lancement.

---
*Dernière mise à jour : 13/12/2026*


## Jalons validÃ©s â€” 14/12/2026 (Europe/Paris)

Cette entrÃ©e consigne les validations confirmÃ©es par lâ€™utilisateur au cours de cette session. Pour les prochaines versions, ajouter un jalon datÃ© au moment oÃ¹ lâ€™utilisateur confirme le rÃ©sultat.

### 18:56 â€” CamÃ©ra IP
- Flux rÃ©el affichÃ© avec VLC depuis le menu clic droit Floppy.
- RÃ©ouverture aprÃ¨s un premier lancement confirmÃ©e fonctionnelle.

### 18:56 â€” Ã‰clairage Tuya
- Panneau accessible depuis le menu clic droit et fonctionnement gÃ©nÃ©ral confirmÃ© par lâ€™utilisateur.

### 18:56 â€” Climatisation ONECTA
- Autorisation OAuth terminÃ©e et trois splits synchronisÃ©s dans le panneau Climat.
- Les commandes de programmation cloud nâ€™ont pas encore Ã©tÃ© dÃ©clarÃ©es validÃ©es.

### En cours, non validÃ©
- Refonte de lâ€™affichage des programmes sous forme de calendrier hebdomadaire par jour.

