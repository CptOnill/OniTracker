# Fonctionnement d'OniTracker

## Path of Exile 1 et 2

- Au lancement, OniTracker ouvre le jeu qui tourne. Si aucun ne tourne, ou les deux, il propose les personnages des deux jeux, le dernier joué en tête ; s'il n'y a qu'un jeu installé ou qu'un personnage, il l'ouvre sans demander. Ensuite, dès qu'un des deux jeux se retrouve seul ouvert, il passe à celui-là. Tu peux aussi choisir un personnage de l'autre jeu en bas de l'onglet **Personnage**.
- Chaque jeu a ses personnages, ses relevés, ses icônes, ses prix et ses cases ignorées. Les touches, les sons, les rappels et la place de la fenêtre sont communs.
- Dans Path of Exile 1, **F2** relève l'XP, le loot et l'or. Le stash, le PnL et les prix affichés sur le stash n'y sont pas : ils viendront par l'API de GGG, fermée aux nouvelles applications au 28 décembre 2026.
- Compte comme une map tout ce qui s'ouvre avec l'appareil à cartes : maps, boss, Simulacrum, domaines des brèches et batailles hors du temps. Delve, Heist, le Labyrinthe et le Sanctum n'en sont pas. Rogue Harbour, la Menagerie et Kingsmarch comptent comme des villes.
- Dans l'inventaire de Path of Exile 1, toutes les cartes divinatoires ont la même icône, et presque tous les Tattoos n'en ont que trois. Les cartes sont donc comptées ensemble, sans prix, et ces Tattoos restent « À nommer ».
- Vérifié en jeu sur une map, en anglais et en 2560 × 1440. Les phrases du jeu en français et les autres définitions y sont supposées identiques à celles de Path of Exile 2.

## Affichage du bilan

- Dans **Paramètres**, **Mapping**, fais glisser un bloc (Chiffres, Répartition du temps, Loot, Maps) ou une case de chiffres pour les ranger, et clique dessus pour les masquer ou les afficher. **Remettre l'affichage de départ** annule tout.
- Cet affichage vaut aussi pour le bilan d'une journée dans **Historique**, et pour les deux jeux. Masquer ne change aucun calcul. Une case ajoutée par une mise à jour se place à la fin.

## Loot

- Les objets qui affichent une quantité sont comptés (currency et autres piles). Ceux qui n'en affichent pas sont comptés à l'unité s'ils s'échangent sur poe.ninja (gemmes Lineage, Uncut Gems, Reliquary Keys, fragments...), comme les tablettes, les waystones, les Wombgifts, les Inscribed Ultimatum et les Djinn Barya. Les uniques (armes, armures, bijoux, joyaux, flacons, charmes) aussi, reconnus à leur image, même avec des runes. Les autres équipements, joyaux et gemmes ne le sont pas.
- Les Tablets (uniques comprises), Trials (Djinn Barya et Inscribed Ultimatum), Wombgifts et Waystones n'ont pas de prix fiable : **Mapping** et **Historique** montrent combien tu en as trouvé, et combien par map. La case **T15+** compte à part les waystones de tier 15 et 16. Leur tier vient de leur icône. Le compte vient de l'inventaire relevé en sortie de map : vendre ou utiliser ceux du stash ne le change pas.
- Un objet est reconnu et nommé seul, en comparant ton inventaire aux icônes du jeu, téléchargées une fois au premier lancement. En cas de doute, l'objet reste « À nommer » : clique dessus et choisis dans la liste. C'est parfois le cas d'essences dont les icônes ne diffèrent que par une nuance : elles peuvent même être réunies sur une seule ligne. Le niveau d'une Uncut Gem (Skill, Support ou Spirit) se lit dans le chiffre romain en bas à droite de sa case, et chaque niveau a son prix. S'il est illisible, elle est comptée sans prix.
- La liste des objets suit les versions d'OniTracker : après une mise à jour, seules les nouvelles icônes sont téléchargées. D'ici là, un objet ajouté par le jeu peut prendre le nom d'un objet très ressemblant. Toutes les heures, la tâche des prix compare la liste aux objets échangés sur poe.ninja et ouvre un signalement sur GitHub s'il en manque ; `python outils/objets.py`, suivi de `poe1` ou `poe2`, refait alors la liste.
- La partie Loot est réduite à sa valeur estimée. **Tout afficher** montre chaque objet. Dès que la page a défilé, le bouton **↑** en bas à droite ramène en haut. Dans **Paramètres**, le sous-onglet **Loot** permet d'y ajouter les piles qui valent au moins un certain prix, avec un exemple.
- La valeur est une estimation aux derniers prix de poe.ninja, dans la ligue choisie dans **Paramètres**, **Loot** (au départ, la ligue softcore en cours), avec leur date affichée. Un objet sans prix n'est pas compté, et leur nombre est indiqué.
- Fais ton relevé en sortant de la map, avant de vendre ou de vider ton sac, même si tu comptes y retourner. OniTracker ne peut pas distinguer une vente faite avant ce relevé, et ce que tu ranges avant n'est pas compté. Après une vente, refais un relevé si tu gardes ce que tu as reçu dans ton sac.
- Une quantité illisible s'affiche « ? » : clique dessus pour la saisir.
- Au retour d'une map sans relevé, ou si l'XP ou l'inventaire n'a pas été lu, OniTracker te le rappelle par un son, un texte par-dessus le jeu et un texte dans le bandeau. Chacun se coupe dans **Paramètres**, **Overlay**, où tu choisis aussi le son (un de ceux d'OniTracker ou ton fichier .wav, dont les 5 premières secondes sont jouées), son volume et ton propre texte. Le texte par-dessus le jeu demande le mode fenêtré plein écran (« Windowed Fullscreen »). Ces alertes s'effacent dès que tu entres dans une map. Un appui pendant la première minute de la map suivante compte encore pour celle d'avant.
- Dans **Paramètres**, **Relevé**, clique sur les cases où tu gardes toujours les mêmes piles pour les ignorer.
- Avec le HDR, l'image est ramenée à des couleurs normales. Si une icône redevient inconnue, redonne-lui le même nom : les quantités sont réunies.
- La lecture s'adapte à la hauteur du jeu et écarte les bandes noires des écrans plus larges que 21:9. Elle est vérifiée sur de vraies captures en 2560 × 1440 et en 1920 × 1080, y compris avec une interface du jeu plus sombre. Les autres définitions sont testées sur ces captures, agrandies ou réduites : en 1080p et au-delà, presque toutes les quantités sont lues, et celles qui ne le sont pas s'affichent « ? ». Vers 900 pixels de haut, il en reste plus à compléter ; en dessous, le loot n'est pas lu. Le 16:10 et le 21:9 supposent que l'inventaire garde sa place au bord droit.

## Relevé

F2 prend une seule image, puis un clic te dit que tu peux bouger : la lecture se fait sur cette image, même si le jeu change. Dans **Paramètres**, **Overlay**, tu peux choisir ce signal (un son, un texte par-dessus le jeu, les deux ou rien), le son et son volume. Les cases du stash qui n'ont pas changé depuis le relevé précédent ne sont pas relues.

## Onglet Loot

Il contient deux parties, **Currency** et **Tablets**, chacune pour la session, la journée ou depuis le début. **Tablets** montre le nombre de tablettes trouvées, par type et par map. Une tablette unique s'ajoute à la liste une fois trouvée. Le compte vient de l'inventaire relevé en sortie de map, pour le personnage joué.

## Currency

- La touche de relevé (**F2**) lit aussi l'onglet currency du stash s'il est ouvert avec l'inventaire. Si un autre onglet est ouvert, les currency gardent leur dernier relevé.
- Le total d'une currency est ce que montrent le stash et l'inventaire sur la même image : ranger une pile ne change rien, et une dépense se voit au relevé suivant. Les cases ignorées pour le loot comptent aussi. Les 14 cases libres du bas de l'onglet comptent aussi : leurs objets sont reconnus à leur icône. Ce qu'elles contiennent déjà au premier relevé n'est pas un gain ; ensuite, un objet qui y arrive en est un, et un objet qui en part est une dépense, même rangé dans un autre onglet. Tant que tu en possèdes, ceux de ton inventaire comptent aussi. Une icône non reconnue n'est pas comptée, et porte un « ? » avec **F3**.
- Le stash est commun aux personnages d'une même ligue : leurs relevés de currency aussi.
- L'or, affiché en bas à gauche de l'inventaire, est lu à chaque relevé, même sans le stash. Il est commun aux personnages d'une ligue. Il n'a pas de prix et ne compte pas dans le PnL.
- La liste montre l'or, puis toutes les currency de l'onglet, des plus chères aux moins chères. Le champ de recherche garde celles qui contiennent les mots tapés ; Échap le vide.
- Un clic sur une ligne, ou sur **Stash + inventaire**, ouvre son graphe. Au survol, il affiche la date sous la souris et la quantité à cet instant, celle du dernier relevé d'avant.
- Une quantité illisible ou cachée garde sa dernière valeur connue, avec un « ? ».
- Chaque case a une place fixe, donnée par `poe2/stash.txt` : l'onglet se reconnaît à la position de ses cases. Si le jeu déplace des cases, ce fichier est à refaire.

## Prix sur le stash

- **F3** (à changer dans **Paramètres**, **Overlay**) lit une fois l'onglet ouvert et pose le prix sur chaque objet : la valeur de la pile avec le total de l'onglet, ou le prix d'un seul exemplaire, au choix.
- Les prix s'effacent au premier clic, avec Échap, Ctrl ou une flèche, si tu quittes le jeu, ou après 10 secondes. OniTracker ne surveille pas l'écran : il ne peut pas voir autrement que tu changes d'onglet.
- Dans l'onglet des gemmes, F3 donne le prix des Uncut Gems, selon leur niveau, et des gemmes Lineage. Il ne lit que les rangées entières visibles : fais défiler la liste, puis appuie encore pour la suite. Les filtres du haut (Skill, Support...) ne gênent pas la lecture. Une gemme au niveau illisible, ou cachée par une infobulle, porte un « ? » ou rien.
- Dans une expedition, ouvre la liste « Runeshape Combinations » et appuie sur F3 : la valeur de chaque ligne, quantité comprise, s'affiche à sa droite, et la plus chère est nommée en bas. Une récompense sans prix publié (skills, supports, Uncut Gem dont le niveau n'est pas écrit) ne porte rien, une quantité illisible un « ? ». Le jeu doit être en anglais.
- Dans un Ritual, ouvre la fenêtre « Favours » et appuie sur F3 : chaque objet empilable et chaque unique porte sa valeur, même grisé ou mis de côté, et le plus cher est nommé en bas. Un unique se reconnaît à son image, et son prix est celui de sa version la plus vendue, sans ses jets ni sa corruption : c'est un ordre de grandeur. Une pile pas reconnue porte un « ? ». Les Titan Mitts ordinaires ont la même image que Caged Mammoth : elles en prennent le nom et le prix, très bas. Un objet rare ou magique n'a pas de prix et ne porte rien. Vérifié sur une seule vraie capture, en 1920 × 1080 : 22 objets sur 22, dont 7 uniques. La liste des uniques est dans `poe2/uniques.txt`, que refait `outils/objets.py`.
- Si rien de tout cela n'est ouvert, F3 pose les prix sur l'inventaire : piles et uniques, avec leur total.
- Le prix d'un unique est celui de sa version la plus vendue sur poe.ninja, sans tenir compte de ses jets : dans le loot aussi, c'est un ordre de grandeur.
- Onglets reconnus : currency, essences, runes et leurs sous-onglets, delirium, abyss, expedition, ritual, fragments, catalysts, gemmes. Tablets, Trials et Wombgifts n'ont pas de prix, car il dépend de leurs mods ou n'est pas publié.
- Vérifié sur de vraies captures en 2560 × 1440 : aucune quantité fausse ni illisible sur 269 cases occupées. Au-dessus de 1440, les essences se lisent aussi bien (images simulées). En 1080, environ 5 % de leurs quantités restent « ? », et plus rarement une peut être fausse ; en 900, ces erreurs sont plus fréquentes.

## Lancement

Si tu as plusieurs personnages, OniTracker demande d'abord qui tu joues : le dernier joué est en tête, et un clic suffit. Pendant ce temps, il lit ce que `Client.txt` a reçu depuis la dernière fois, avec une barre d'avancement si c'est long. Tu peux choisir sans attendre la fin. Les personnages vus dans le journal et pas encore ajoutés y sont proposés, comme dans l'onglet **Personnage**.

La connexion en cours et la suite vont au personnage choisi. Les connexions déjà terminées restent au dernier personnage joué, sauf si une mort ou un niveau y nomme un autre des tiens. Si tu as joué un autre personnage pendant qu'OniTracker était fermé, ces parties peuvent donc être mal attribuées.

Les icônes et les prix se téléchargent en arrière-plan : le lancement ne les attend pas, et fermer OniTracker abandonne ceux en cours.

## Mise à jour

L'application installée cherche une nouvelle version dans les Releases GitHub, au lancement, toutes les heures et quand tu cliques sur **Vérifier maintenant** dans **Paramètres**, **Application**, et l'annonce en haut de la fenêtre, dès la page « Qui joues-tu ? ». Au clic sur **Mettre à jour**, elle télécharge l'installeur et vérifie que son empreinte SHA-256 est celle donnée par GitHub, puis se ferme ; l'installeur la remplace sans se montrer et la rouvre avec le même personnage. Ce qui se passe en jeu pendant ce temps est rattrapé depuis `Client.txt`, mais aucun relevé n'est possible.

Une bêta reçoit les bêtas suivantes puis la version finale ; une version finale ne reçoit que des versions finales. Une version est proposée à tous dès qu'elle est publiée, pas tant qu'elle est en brouillon. Le code lancé depuis son dossier n'est pas concerné.

## Personnages et historique

À l'ajout d'un personnage, son passé est repris depuis `Client.txt` : temps, maps, morts et niveaux. Le journal ne dit pas qui se connecte ; il nomme seulement les personnages qui montent de niveau ou meurent. Une connexion sans nom va au seul personnage d'un niveau suffisant pour les zones visitées, ou à celui des connexions voisines si elles s'accordent. Sinon elle reste à part, et l'onglet Personnage indique la durée concernée, sans l'écran de connexion ni le choix du personnage.

Dans l'onglet Personnage, **Jouer** change le personnage suivi ; cliquer ailleurs sur sa ligne ouvre seulement sa fiche. Si tu es en jeu, tout ce qui suit ta dernière connexion passe au personnage choisi, currency et or compris s'il est dans une autre ligue.

Si tu corriges la ligue d'un personnage avec **Modifier**, les relevés de currency et d'or de l'ancienne ligue suivent dès que plus aucun de tes personnages n'y est, sauf si la nouvelle ligue a déjà les siens : ils gardent alors leur ancienne ligue, car deux stashs ne se mélangent pas.

L'XP passée n'est pas dans le journal : elle commence à ton premier relevé. Supprimer un personnage efface son suivi et ses relevés dans OniTracker, jamais dans le jeu. Un personnage supprimé, ou retiré par **×** des noms vus dans ton journal, n'est plus proposé ; **+ Ajouter** permet de le recréer.

Choisir de nouveau le même `Client.txt`, même déplacé, ne compte rien deux fois : il est reconnu à sa première ligne.

`LatestClient.txt` n'est pas lu : il répète le lancement en cours, déjà présent dans `Client.txt`.

## Comment les chiffres sont calculés

| Chiffre | Règle |
|---|---|
| Map | Une instance de map. Les retours par portail et les zones annexes visitées depuis la map en font partie. Dans Path of Exile 2, une bataille ou un château de Conquerors of Wraeclast sur l'Atlas en est une aussi, mais pas les batailles des actes. Une Grand Expedition compte aussi, grottes comprises. |
| Temps de jeu | Temps passé dans les zones, sans les moments AFK ni les pauses. |
| Temps AFK | Entre les messages « AFK mode is now ON » et « OFF » du journal, ou leur équivalent français. Il commence quand le jeu te déclare AFK, pas dès que tu lâches la souris. |
| Morts et niveaux | Lus dans `Client.txt`. En mode « Ne pas déranger » (`/dnd`), le jeu ne les y écrit pas : ils sont perdus, et l'onglet Personnage le signale (jeu en anglais). Le niveau affiché se corrige au prochain relevé d'XP. |
| Session | Elle se termine si tu fermes le jeu plus de 5 minutes. Après un plantage, un AFK ou une pause, elle continue si tu reviens en moins de 30 minutes. |
| Moyenne par map | Maps quittées uniquement. |
| XP gagnée | Différence entre les relevés d'une même session, pertes à la mort comprises. Si tu n'as rien joué depuis ton dernier relevé, il sert aussi de départ à la session suivante. |
| XP / heure | XP gagnée divisée par tout le temps écoulé entre ces relevés, hideout et pauses compris. |
| XP d'une map | Seulement si elle est seule entre deux relevés. Si tu y retournes, l'XP de ses sorties s'additionne. Sinon « — », mais le total reste juste. |
| Loot d'une map | Piles vues au premier relevé après chaque sortie de la map, et à ceux faits dedans : si tu y retournes, ses sorties s'additionnent. Les relevés suivants, avant de rejouer, ne changent pas le loot : ventes et achats ne comptent que dans les currency et le PnL. Ils retiennent ce qui est déjà dans le sac, pour ne pas le compter à la map d'après, et complètent les quantités restées illisibles. Si l'inventaire n'a pas pu être lu, c'est le relevé suivant qui compte. Une pile restée dans la même case depuis le relevé précédent n'est pas recomptée : seule sa hausse l'est. Si moins d'un tiers des piles sont restées, le sac est considéré comme vidé. Un relevé sans map dans les 30 minutes d'avant n'est pas compté. Supprimer le loot d'une map ne change pas celui de la suivante : OniTracker retient ce qui était dans le sac. |
| Loot / heure | Valeur du loot divisée par tout le temps écoulé entre ses relevés, hideout et pauses compris, comme pour l'XP. Une map sans relevé de loot n'est pas comptée : le temps repart de l'entrée dans la map relevée, comme au début d'une session. « — » tant qu'aucune map commencée dans la période n'est relevée, ou sous 5 minutes comptées. |
| Loot / map | Valeur du loot divisée par le nombre de maps relevées. « — » tant qu'aucune map commencée dans la période n'est relevée. |
| PnL | Écart de valeur entre les relevés de currency de la période, en divines, chacun aux prix de son moment : loot, échanges, dépenses et variations de prix confondus. L'écart avec le dernier relevé d'avant la période compte dans son premier relevé. Si tu changes la ligue des prix entre deux relevés, leur écart ne compte que les quantités, aux nouveaux prix. « — » tant qu'il n'y a pas deux relevés. |
| Niveau suivant | Estimation au rythme actuel. Le niveau et son seuil viennent de l'XP totale ([table d'XP](https://poe2db.tw/us/Experience)). |

Une map comptée n'est pas forcément une map réussie : le journal du jeu ne le dit pas.

## Prix

Les prix viennent de l'API publique de [poe.ninja](https://poe.ninja). Ses règles interdisent à une application de bureau de l'appeler depuis le PC des joueurs. Une tâche GitHub (`.github/workflows/prix.yml`, avec `outils/prix.py`) la lit donc toutes les heures et publie dans la branche `prix` un fichier par jeu, `prix.txt` et `prix-poe1.txt`, avec une partie par ligue où des échanges ont lieu. Une ligue sans aucun taux à ce moment garde ses derniers prix, avec leur date. OniTracker ne lit que le fichier du jeu suivi.

## Code

| Fichier de `onitracker/` | Rôle |
|---|---|
| `gamelog.py` | Trouver et lire `Client.txt`, reconnaître les lignes utiles |
| `history.py` | Reprendre le passé et l'attribuer aux personnages |
| `game.py` | Le jeu suivi, et ce que les deux ont en commun, comme la table d'XP. Seul fichier à les nommer |
| `poe1/`, `poe2/` | Tout ce qui est propre à un jeu, sous les mêmes noms : zones, classes, places à l'écran, objets et prix livrés, et cases du stash pour Path of Exile 2 |
| `tracker.py` | Transformer ces lignes en moments de jeu et en maps |
| `stats.py` | Tous les calculs |
| `capture.py` | Touches globales et copie de l'image |
| `ocr.py` | Lecture de l'infobulle |
| `sound.py` | Son du rappel et son volume |
| `reminder.py` | Rappel du relevé oublié, et map à laquelle un relevé appartient |
| `reading.py` | Enregistrement d'un relevé : des noms et des quantités, lus à l'écran ou, plus tard, reçus de l'API de GGG |
| `stash.py` | Lecture de l'onglet du stash ouvert |
| `currency.py` | Relevés de currency et PnL |
| `inventory.py` | Lecture des piles de l'inventaire et reconnaissance des icônes |
| `names.py` | Icônes du jeu et noms des objets |
| `numerals.py` | Niveau des Uncut Gems, en chiffres romains |
| `loot.py` | Relevés de loot |
| `prices.py` | Valeur du loot |
| `updates.py` | Mise à jour de l'application installée |
| `store.py` | Base SQLite |
| `ui/app.py` | La fenêtre : lancement, suivi, relevés et affichage de l'onglet ouvert |
| `ui/mapping.py`, `loot.py`, `history.py`, `character.py`, `settings.py` | Un fichier par onglet |
| `ui/currency.py` | Partie Currency de l'onglet Loot |
| `ui/summary.py` | Bilan d'une période, commun à Mapping et Historique |
| `ui/launch.py` | Choix du jeu, page « Qui joues-tu ? » et rattrapage du journal |
| `ui/alerts.py` | Sons et textes qui préviennent en jeu |
| `ui/overlay.py` | Rappel et prix affichés par-dessus le jeu |
| `ui/news.py` | Annonce et installation d'une nouvelle version |
| `ui/widgets.py`, `form.py`, `tab.py`, `texts.py` | Couleurs, dessins, briques et textes communs |
