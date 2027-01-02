<picture>
  <source media="(prefers-color-scheme: dark)" srcset="assets/OniTracker.svg">
  <img src="assets/OniTracker-fond-clair.svg" alt="OniTracker" width="420">
</picture>

Compagnon Windows pour Path of Exile 1 et 2, à garder sur le deuxième écran. Il suit tes maps tout seul ; une touche, **F2**, relève ton XP et ton loot.

[Installer](#installer) · [Premiers pas](#premiers-pas) · [Règles de gestion](#règles-de-gestion) · [Prix en jeu](#prix-en-jeu-f3) · [Règles de GGG](#respect-des-règles-de-ggg) · [Données](#données)

| | Ce que tu vois | PoE 1 | PoE 2 |
|---|---|:-:|:-:|
| **Maps** | Temps par map et en hideout, morts, sessions, historique jour par jour | ✓ | ✓ |
| **XP** | Gain par map, XP par heure, temps estimé avant le niveau suivant | ✓ | ✓ |
| **Loot** | Objets reconnus et nommés, valeur en chaos et en divines, par heure et par map | ✓ | ✓ |
| **Or** | Ton or à chaque relevé | ✓ | ✓ |
| **Tablets, waystones, Trials, Wombgifts** | Combien tu en trouves, et combien par map | | ✓ |
| **Currency** | Contenu de l'onglet currency et de l'inventaire, PnL, un graphe par currency | | ✓ |
| **Prix en jeu** | Valeur des objets par-dessus le jeu, avec **F3** : stash, inventaire, expedition, Ritual | | ✓ |

Dans Path of Exile 1, le stash attend que GGG rouvre l'accès à son API. OniTracker est en bêta, son interface est en français, et tes données restent sur ton PC.

## Installer

Il faut Windows 10 ou 11, en 64 bits. Télécharge `OniTracker-Installation.exe` dans [Releases](https://github.com/CptOnill/OniTracker/releases) et lance-le : tout est inclus, sans droits d'administrateur.

L'installeur n'est pas encore signé, donc Windows peut afficher « Windows a protégé votre ordinateur ». Vérifie que le fichier vient bien de cette page, puis clique sur **Informations complémentaires** et **Exécuter quand même**.

Quand une nouvelle version sort, OniTracker l'annonce en haut de sa fenêtre : clique sur **Mettre à jour**, il la télécharge, l'installe et se rouvre. Seule la beta.34 ne sait pas le faire : ferme-la et lance le nouvel installeur. Tes statistiques sont gardées, même après une désinstallation ; pour les effacer, supprime le dossier indiqué dans [Données](#données).

## Premiers pas

1. Dans **Personnage**, ajoute les tiens, avec leur nom **exact** en jeu. Si aucun n'est proposé, choisis `Client.txt` dans **Paramètres**, **Application** (dossier `logs` du jeu). Chaque jeu a ses personnages.
2. Au lancement, clique sur celui que tu joues. OniTracker suit le jeu ouvert et rattrape ce qui s'est passé quand il était fermé.
3. Avant ta première map, fais un premier relevé : ouvre ton inventaire, survole la barre d'XP et appuie sur **F2**. C'est le point de départ de ton XP.
4. Joue, puis refais ce relevé à chaque sortie de map.

Un signal te dit dès que l'image est prise : tu peux alors bouger. Les touches, les sons, les rappels, les blocs affichés et la ligue des prix se règlent dans **Paramètres**.

Le jeu peut être en anglais ou en français ; dans une autre langue, l'XP, les niveaux, les morts et l'AFK ne sont pas lus. La lecture s'adapte à la définition du jeu, mais le loot demande au moins 900 pixels de haut.

## Règles de gestion

**À retenir : à chaque sortie de map, F2 d'abord, puis range ou vends.** C'est vrai même si tu comptes retourner dans la map.

### Exemple : sac plein, tu vides et tu y retournes

1. Tu sors de la map, sac plein. **Avant de toucher à ton sac**, inventaire ouvert et souris sur la barre d'XP : **F2**.
2. Tu ranges, tu vends, tu identifies : rien de tout cela ne change ton loot.
3. Si tu as vidé ton sac, tu peux refaire **F2** avec le sac vide. C'est facultatif, mais le calcul suivant est alors sûr (voir plus bas).
4. Tu reprends ton portail vers **la même map** : OniTracker la reconnaît et continue son chrono. Elle compte toujours pour une seule map.
5. Tu ressors : **F2** à nouveau, avant de ranger. Le loot et l'XP des deux sorties s'additionnent sur cette map.

Tu peux recommencer autant de fois que tu as de portails.

### Que se passe-t-il si...

| Situation | Ce que fait OniTracker |
|---|---|
| Tu refais F2 au hideout après le premier | Seul le premier F2 après chaque sortie compte comme loot. Les suivants notent ce qui est dans le sac, complètent une quantité illisible et mettent à jour tes currency. |
| Tu retournes en map sans vider ton sac | Ce qui y était déjà n'est pas recompté : seul le nouveau l'est. |
| Tu vides ton sac sans refaire F2 | OniTracker compare les deux relevés. Si au moins un tiers des piles se retrouvent dans les mêmes cases, il croit que le sac n'a pas été vidé et compte trop peu. Un F2 avec le sac vide l'évite. |
| Tu ranges ou vends **avant** le F2 | Ce qui n'est plus dans le sac n'est pas compté, et ce que tu as reçu en échange l'est comme du loot. |
| Tu prends des objets dans le stash avant de repartir | Refais F2 avant d'entrer, sinon ils seront comptés comme du loot de la map suivante. Pour des piles que tu gardes toujours sur toi, ignore leurs cases dans **Paramètres**, **Relevé**. |
| Tu oublies F2 et tu entres dans une autre map | Un F2 pendant la première minute compte encore pour la map d'avant. Ensuite, le loot resté dans ton sac va à la nouvelle map, et l'XP de chacune s'affiche « — ». Si tu n'as pas vidé ton sac, les totaux restent justes. |
| Tu attends plus de 30 minutes après la map | Le relevé ne compte plus comme du loot. L'XP, elle, est lue. |
| Tu fais F2 pendant la map | C'est permis, et rien n'est compté en double. Refais-le quand même en sortant. |
| Tu fais une autre map, puis tu reviens dans la première | Chaque map garde son temps et son loot, mais l'XP de la première s'affiche « — » : elle n'est donnée que si ses sorties se suivent. |
| L'XP ou l'inventaire n'a pas été lu | OniTracker te dit ce qui manque. Refais F2 : ce qui a été lu est déjà noté. |
| Tu t'es trompé | **Annuler** supprime le dernier relevé ; le **×** à côté du loot d'une map le retire du bilan. |

### Ce qui est compté, et comment

| | Règle |
|---|---|
| **Map** | Une map ouverte, avec tous ses retours par portail et ses zones annexes, même si tu ne la finis pas. Une nouvelle map du même nom en est une autre. Dans PoE 2, les Grand Expeditions, et les batailles et châteaux de Conquerors of Wraeclast sur l'Atlas, comptent aussi. |
| **Mort** | Lue dans le journal du jeu. L'XP perdue est retirée de ton gain au relevé suivant. |
| **AFK et pause** | Retirés du temps de jeu et du temps de la map, mais pas de l'XP / heure ni du loot / heure, qui comptent tout le temps écoulé, hideout compris. L'AFK commence quand le jeu te déclare AFK. |
| **Session** | Elle se termine si tu fermes le jeu plus de 5 minutes. Après un plantage, un AFK ou une pause, elle continue si tu reviens en moins de 30 minutes. |
| **Loot** | Les piles, les uniques, et les objets à l'unité qui s'échangent sur poe.ninja. Les équipements rares ou magiques ne sont pas comptés. |
| **Valeur** | Estimée aux derniers prix de poe.ninja. Un unique prend le prix de sa version la plus vendue, sans ses jets : c'est un ordre de grandeur. Un objet sans prix ne vaut rien dans le total. |
| **Currency et PnL** (PoE 2) | Ouvre l'onglet currency du stash en plus de l'inventaire avant F2. Ranger une pile ne change pas le total ; ventes, achats et dépenses, si. Le stash est commun aux personnages d'une même ligue. |

À l'écran, « — » veut dire inconnu, « ? » une quantité illisible et « À nommer » un objet pas reconnu : clique sur ces deux derniers, dans le loot, pour les compléter.

Deux réflexes de plus : si tu changes de personnage, clique sur **Jouer** en face du bon dans **Personnage** ; et coupe le mode « Ne pas déranger » (`/dnd`), car le jeu n'écrit alors plus ni tes morts ni tes niveaux.

Tous les calculs sont détaillés dans [Fonctionnement](docs/FONCTIONNEMENT.md).

## Prix en jeu (F3)

Dans Path of Exile 2, **F3** affiche les prix par-dessus ce qui est ouvert :

- **Stash** : onglets currency, essences, runes, delirium, abyss, expedition, ritual, fragments, catalysts et gemmes.
- **Expedition** : la valeur de chaque ligne de « Runeshape Combinations » (jeu en anglais).
- **Ritual** : les objets empilables et les uniques de la fenêtre « Favours ».
- **Inventaire** : tes piles et tes uniques, si rien d'autre n'est ouvert.

Les prix s'effacent au premier clic, avec Échap, Ctrl ou une flèche, ou après 10 secondes. F3 n'enregistre rien : il ne remplace pas F2.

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
