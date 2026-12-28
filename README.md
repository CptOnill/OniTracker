<picture>
  <source media="(prefers-color-scheme: dark)" srcset="assets/OniTracker.svg">
  <img src="assets/OniTracker-fond-clair.svg" alt="OniTracker" width="420">
</picture>

Compagnon Windows pour Path of Exile 2, à garder sur le deuxième écran.

- **Maps** : temps par map, temps en hideout, morts, sessions et historique jour par jour.
- **XP** : gain par map, XP par heure et estimation du niveau suivant.
- **Loot** : piles de l'inventaire reconnues et nommées, avec leur valeur estimée en chaos et en divines, par heure et par map.

Tes données restent sur ton PC. OniTracker est en bêta et son interface est en français.

## Installer

Il faut Windows, Python 3.12 et le moteur de lecture Tesseract. Dans PowerShell :

```powershell
winget install Python.Python.3.12
$ocr = "$env:LOCALAPPDATA\OniTracker\ocr\m009"
py -3.12 -m pip install --target $ocr tesserocr==2.13.0 opencv-python-headless==5.1.0.95 numpy==2.3.5
mkdir "$ocr\tessdata" -Force
curl.exe -L -o "$ocr\tessdata\eng.traineddata" https://github.com/tesseract-ocr/tessdata_fast/raw/4.1.0/eng.traineddata
```

Télécharge ensuite ce dépôt et double-clique sur `OniTracker.cmd`.

## Utiliser

1. Dans **Personnage**, ajoute les tiens, avec leur nom **exact** en jeu. Si aucun n'est proposé, choisis `Client.txt` dans **Paramètres** (dossier `logs` du jeu).
2. Au lancement, clique sur celui que tu joues. Joue : les maps sont suivies seules, et l'application rattrape ce qui s'est passé quand elle était fermée.
3. Pour l'XP et le loot, ouvre ton inventaire, survole la barre d'XP et appuie sur **F2** (à changer dans Paramètres si tu veux). Fais-le une fois avant la première map, puis au retour de chaque map, avant de ranger. **Annuler** supprime le dernier relevé.

L'infobulle d'XP doit être en anglais (`Current Exp: … / Next Level: …`). La lecture s'adapte à la définition du jeu. Le loot demande au moins 900 pixels de haut.

Le détail des calculs et du code est dans [Fonctionnement](docs/FONCTIONNEMENT.md).

## Respect des règles de GGG

Règles relues le 28 décembre 2026 : [politique sur les applications tierces](https://www.pathofexile.com/developer/docs).

- **Écran** : une seule image par appui sur la touche, dont seule la fenêtre du jeu est gardée, jamais automatique, et seulement si le jeu est au premier plan.
- **Journal** : lecture seule de `Client.txt`. La fenêtre Paramètres explique ce qui est lu et pourquoi.
- **Jeu** : aucune touche ni clic envoyé, aucune lecture de la mémoire, aucun fichier du jeu modifié, aucune interception réseau. Le rappel affiché par-dessus le jeu est une fenêtre d'OniTracker à part, que les clics traversent.
- **Réseau** : deux lectures seulement. Les icônes du jeu (`web.poecdn.com`), au premier lancement puis quand une mise à jour d'OniTracker en ajoute. Les prix (GitHub), au lancement puis toutes les heures. Rien de tes données n'est envoyé. GGG n'autorise pas explicitement cet usage de ses images : elles restent sur ton PC et ne doivent pas être distribuées avec OniTracker.

This product isn't affiliated with or endorsed by Grinding Gear Games in any way. GGG n'a pas examiné OniTracker.

## Données

Tout est dans `%LOCALAPPDATA%\OniTracker` : `onitracker.db` (tes statistiques), `icones.zip` (les icônes du jeu), `prix.txt` (les derniers prix) et `derniere-lecture-ratee.png` (la zone de la dernière lecture ratée, s'il y en a une). Pour sauvegarder, ferme l'application et copie `onitracker.db`.

## Développer

Lis d'abord [AGENTS.md](AGENTS.md). Tests, sans le jeu : `py -3.12 -m unittest`.

## Licence

Copyright © 2026 CptOnill. OniTracker est un logiciel libre, sous [licence GPL 3](LICENSE) : tu peux l'utiliser, le modifier et le partager, à condition de publier ta version sous la même licence. Il est fourni sans garantie.

## Crédits

Prix de [poe.ninja](https://poe.ninja), noms des objets d'[Exiled Exchange 2](https://github.com/Kvan7/Exiled-Exchange-2), emblèmes de classe de [game-icons.net](https://game-icons.net). Décors générés avec ChatGPT. Les licences sont dans [LICENCES-TIERCES.md](LICENCES-TIERCES.md).
