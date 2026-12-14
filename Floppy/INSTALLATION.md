# Module Climatisation FloppyNexus

Ce paquet contient une copie complète de `floppy-launcher.ps1` avec « Climatisation… » inséré dans le menu clic droit, ainsi que l’interface et les modules Daikin. Le nouveau bloc utilise un objet `ToolStripMenuItem` avant son insertion; il ne dépend pas d'un ajout manuel dans le code.

**État de validation :** le lanceur passe l’analyse de syntaxe PowerShell. L’interface et les opérations cloud n’ont pas été validées contre tes splits. La fonction de programmation modifie les plannings ONECTA après confirmation. Ne l’utilise pas pour écrire un horaire avant une première validation en lecture seule.

## Installation dans C:\FloppyAlpha

La session Codex n’a pas reçu l’accès d’écriture à `C:\Floppy`; le fichier original n’a pas été modifié. Pour remplacer le lanceur sans éditer son code, garde d’abord une copie de sauvegarde puis enregistre le fichier `floppy-launcher.ps1` de ce paquet sous `C:\Floppy\floppy-launcher.ps1`.

Pour installer les modules, copie-les en conservant cette arborescence :

| Dans ce paquet | Dans le projet |
| --- | --- |
| `lib/integration.py` | `C:\FloppyAlpha\lib\integration.py` |
| `lib/automation.py` | `C:\FloppyAlpha\lib\automation.py` |
| `scripts/program_manager.py` | `C:\FloppyAlpha\scripts\program_manager.py` |
| `scripts/dashboard/daikin_controller.py` | `C:\FloppyAlpha\scripts\dashboard\daikin_controller.py` |
| `scripts/dashboard/__init__.py` | `C:\FloppyAlpha\scripts\dashboard\__init__.py` |

Le bloc autonome `floppy-launcher-daikin-snippet.ps1` reste disponible si tu veux intégrer uniquement l’entrée de menu dans une autre version du lanceur.

L’application utilise Python 3.12 et `aiohttp` (`requirements-daikin.txt`). Aucun changement n’est nécessaire dans le fichier de configuration existant : le nouveau lecteur s’arrête au premier objet JSON valide et ignore le texte parasite situé après celui-ci. Il ne réécrit pas ce fichier. Le paquet `daikin-onecta` présent dans l’environnement (0.1.0) n’ajoute pas le Reference ID comme clé d’API; le nouveau client utilise `aiohttp` avec l’en-tête nécessaire.

## Première connexion ONECTA

Le fichier `C:\Users\l'auteur\Documents\Secret DAIKIN.txt` doit contenir les champs `Client ID`, `Client Secret` et `Reference ID` (ou `Ref Id`). Le Reference ID est envoyé à l’API dans l’en-tête `x-api-key`; il ne remplace pas le refresh token OAuth.

Dans l’interface :

1. Clique **Connecter Onecta** et saisis l’URL de redirection enregistrée dans l’application Daikin Developer.
2. Ouvre la page Daikin, accorde l’accès avec le compte ONECTA qui contient les trois unités.
3. Copie l’URL complète affichée après le retour du navigateur et colle-la dans l’interface.

Le refresh token et le jeton d’accès sont conservés chiffrés avec Windows DPAPI dans le profil de cet utilisateur. Les identifiants du fichier Secret ne sont jamais affichés ni écrits dans le journal.

## Programmes cloud

L’éditeur crée une action de démarrage (mode + consigne) et une action d’extinction pour chaque jour choisi. Il sélectionne un créneau disponible commun aux splits; juste avant l’écriture il relit les plannings, conserve les autres créneaux, puis confirme l’enregistrement et l’activation du créneau choisi. Si un appareil ne publie pas de planning modifiable, l’application s’arrête et affiche l’erreur.

Le nom et le résumé du programme restent dans les réglages locaux de FloppyNexus; les événements d’heure et de température sont enregistrés dans ONECTA. Une mise à jour cloud peut être partielle si Daikin accepte certains splits et refuse le suivant; l’interface indique ce cas et demande de vérifier ONECTA avant de recommencer.

ONECTA remplace les plannings d’un mode par lot. Le paquet n’écrit pas de planning lors de son installation. Au clic **Enregistrer dans ONECTA**, une boîte de confirmation rappelle que le créneau choisi sera remplacé. La construction du corps de requête suit le modèle de remplacement de plannings documenté par la bibliothèque Daikin et conserve les autres créneaux. [Documentation `daikin-onecta`](https://pypi.org/project/daikin-onecta/)

## Limite d’API

Le portail Daikin annonce par défaut 200 appels par jour. L’actualisation automatique de l’interface est réglée à dix minutes (144 lectures par jour), avant les actions manuelles et les commandes; évite de cliquer plusieurs fois sur Actualiser. [Portail développeur Daikin](https://www.daikin.fr/fr_fr/famille-produits/systemes-commande-intelligents/daikin-developer-portal.html)
