<picture>
  <source media="(prefers-color-scheme: dark)" srcset="assets/OniTracker.svg">
  <img src="assets/OniTracker-fond-clair.svg" alt="OniTracker" width="420">
</picture>

Compagnon Windows pour Path of Exile 1 et 2, à garder sur le deuxième écran.

- **Maps** : temps par map, temps en hideout, morts, sessions et historique jour par jour.
- **XP** : gain par map, XP par heure et estimation du niveau suivant.
- **Loot** : piles de l'inventaire reconnues et nommées, avec leur valeur estimée en chaos et en divines, par heure et par map.
- **Tablettes et waystones** : combien tu en trouves, et combien par map ; le détail des tablettes par type est dans l'onglet **Loot** (Path of Exile 2).
- **Currency** : ce que contiennent l'onglet currency du stash et ton inventaire, ton PnL et un graphe par currency (Path of Exile 2).
- **Prix du stash** : sur les onglets spéciaux (essences, runes, fragments...), le prix de chaque objet s'affiche par-dessus le jeu avec **F3** (Path of Exile 2).
- **Récompenses d'expedition** : la même touche affiche la valeur de chaque ligne de la liste « Runeshape Combinations » (Path of Exile 2).
- **Objets d'un Ritual** : elle affiche aussi la valeur des omens, des autres objets empilables et des uniques de la fenêtre « Favours », et celle de ton inventaire si rien d'autre n'est ouvert (Path of Exile 2).

OniTracker suit le jeu que tu lances. Si aucun n'est ouvert, il te demande qui tu joues. Dans Path of Exile 1, seul ton or est suivi dans l'onglet **Loot** : le stash attend que GGG rouvre l'accès à son API.

Tes données restent sur ton PC. OniTracker est en bêta et son interface est en français.

## Installer

Il faut Windows 10 ou 11, en 64 bits. Télécharge `OniTracker-Installation.exe` dans [Releases](https://github.com/CptOnill/OniTracker/releases) et lance-le : tout est inclus, sans droits d'administrateur.

L'installeur n'est pas encore signé, donc Windows peut afficher « Windows a protégé votre ordinateur ». Vérifie que le fichier vient bien de cette page, puis clique sur **Informations complémentaires** et **Exécuter quand même**.

Quand une nouvelle version sort, OniTracker l'annonce en haut de sa fenêtre (tu peux aussi vérifier toi-même dans **Paramètres**, **Application**) : clique sur **Mettre à jour**, il la télécharge, l'installe et se rouvre. La beta.34 ne sait pas encore le faire : ferme-la et lance le nouvel installeur. Dans les deux cas, tes statistiques sont gardées. Elles restent aussi après une désinstallation ; pour les effacer, supprime le dossier indiqué dans [Données](#données).

## Utiliser

1. Dans **Personnage**, ajoute les tiens, avec leur nom **exact** en jeu. Si aucun n'est proposé, choisis `Client.txt` dans **Paramètres**, **Application** (dossier `logs` du jeu). Chaque jeu a ses personnages.
2. Au lancement, clique sur celui que tu joues. Joue : les maps sont suivies seules, et l'application rattrape ce qui s'est passé quand elle était fermée.
3. Pour l'XP et le loot, ouvre ton inventaire, survole la barre d'XP et appuie sur **F2** (à changer dans Paramètres si tu veux). Fais-le une fois avant la première map, puis au retour de chaque map, avant de ranger. **Annuler** supprime le dernier relevé.
4. Dans Path of Exile 2, pour suivre tes currency, ouvre aussi leur onglet du stash avant ce même appui. Pour voir les prix d'un onglet spécial, ouvre-le et appuie sur **F3**.

Le jeu peut être en anglais ou en français ; dans une autre langue, l'XP, les niveaux, les morts et l'AFK ne sont pas lus. La lecture s'adapte à la définition du jeu. Le loot demande au moins 900 pixels de haut.

Le détail des calculs et du code est dans [Fonctionnement](docs/FONCTIONNEMENT.md).

## Respect des règles de GGG

Règles relues le 28 décembre 2026 : [politique sur les applications tierces](https://www.pathofexile.com/developer/docs).

- **Écran** : une seule image par appui sur la touche, dont seule la fenêtre du jeu est gardée, jamais automatique, et seulement si le jeu est au premier plan.
- **Journal** : lecture seule de `Client.txt`. La fenêtre Paramètres explique ce qui est lu et pourquoi.
- **Jeu** : aucune touche ni clic envoyé, aucune lecture de la mémoire, aucun fichier du jeu modifié, aucune interception réseau. Le rappel et les prix affichés par-dessus le jeu sont des fenêtres d'OniTracker à part, que les clics traversent. Tant que les prix sont affichés, OniTracker regarde si le joueur clique ou appuie sur Échap, Ctrl ou une flèche, seulement pour les effacer.
- **Réseau** : trois lectures seulement. Les icônes du jeu (`web.poecdn.com` et, pour celles qu'on n'y trouve pas, `repoe-fork.github.io`, un site de joueurs), au premier lancement puis quand une mise à jour d'OniTracker en ajoute. Les prix (GitHub), au lancement puis toutes les heures. Les nouvelles versions d'OniTracker (GitHub), au même rythme, téléchargées seulement si tu cliques. Rien de tes données n'est envoyé. GGG n'autorise pas explicitement cet usage de ses images : elles restent sur ton PC et ne doivent pas être distribuées avec OniTracker.

This product isn't affiliated with or endorsed by Grinding Gear Games in any way. GGG n'a pas examiné OniTracker.

## Données

Tout est dans `%LOCALAPPDATA%\OniTracker` : `onitracker.db` (tes statistiques), `icones.zip` (les icônes du jeu), `prix.txt` (les derniers prix) et `derniere-lecture-ratee.png` (la zone de la dernière lecture ratée, s'il y en a une). Ceux de Path of Exile 1 ont le même nom suivi de `-poe1` ; les réglages communs aux deux jeux sont dans `onitracker.db`. L'installeur d'une mise à jour y passe aussi, puis est effacé. Pour sauvegarder, ferme l'application et copie `onitracker.db` et `onitracker-poe1.db`.

## Développer

Lis d'abord [AGENTS.md](AGENTS.md). Pour lancer OniTracker depuis le code, dans PowerShell, à la racine du dépôt :

```powershell
winget install Python.Python.3.12
$ocr = "$env:LOCALAPPDATA\OniTracker\ocr\m009"
py -3.12 -m pip install --target $ocr -r requirements.txt
mkdir "$ocr\tessdata" -Force
curl.exe -L -o "$ocr\tessdata\eng.traineddata" https://github.com/tesseract-ocr/tessdata_fast/raw/4.1.0/eng.traineddata
```

Double-clique ensuite sur `OniTracker.exe`, qui lance le code du dossier (sa source est dans `lanceur/`). Tests, sans le jeu : `py -3.12 -m unittest`. L'installeur est construit par `.github/workflows/installeur.yml`.

## Licence

Copyright © 2026 CptOnill. OniTracker est un logiciel libre, sous [licence GPL 3](LICENSE) : tu peux l'utiliser, le modifier et le partager, à condition de publier ta version sous la même licence. Il est fourni sans garantie.

## Crédits

Prix de [poe.ninja](https://poe.ninja), objets et zones d'[Exiled Exchange 2](https://github.com/Kvan7/Exiled-Exchange-2) et de [RePoE](https://repoe-fork.github.io), emblèmes de classe de [game-icons.net](https://game-icons.net). Décors générés avec ChatGPT. Les licences sont dans [LICENCES-TIERCES.md](LICENCES-TIERCES.md).
