# Travailler sur OniTracker

- Une fonction par besoin, un seul chemin par fonction. Remplacer plutôt qu'ajouter une variante, un mode ou un repli.
- Pas de contrôle « au cas où » : un contrôle existe parce qu'il évite un chiffre faux ou une règle GGG enfreinte.
- Un chiffre inconnu s'affiche « — ». Ne jamais l'inventer.
- Règles GGG non négociables : une lecture d'écran par appui du joueur, aucune action envoyée au jeu, ni mémoire, ni fichiers du jeu, ni trafic réseau. Seuls téléchargements permis : les prix publiés dans la branche `prix` du dépôt (jamais poe.ninja directement), les nouvelles versions publiées sur GitHub (installées seulement si le joueur clique), et les icônes de `noms.txt` et `uniques.txt`, une fois chacune ; ces listes se refont avec `outils/objets.py` et changent seulement avec une version d'OniTracker. Ne jamais livrer d'images de GGG. Le joueur sait ce qui est lu.
- Ce qui est propre à un jeu va dans son dossier, `onitracker/poe1/` ou `onitracker/poe2/`. Le code commun s'adresse à `game.played` et ne nomme jamais un jeu ; seul `game.py` les connaît. Un relevé passe par `reading.py`, d'où qu'il vienne.
- Python 3.12, Tkinter et SQLite. Code en anglais, interface et documentation en français.
- Tests sur journaux inventés uniquement. Aucun journal réel, capture ou base personnelle dans le dossier.
