"""Le jeu suivi, et ce que les deux Path of Exile ont en commun.

Ce qui change de l'un à l'autre est dans le dossier du jeu. Ce fichier est le seul à les nommer : le reste du code
s'adresse à played, sans savoir lequel c'est.
"""

from bisect import bisect_right
from pathlib import Path

from .poe1 import game as poe1
from .poe2 import game as poe2

GAMES = {"poe1": poe1, "poe2": poe2}
played = None  # module du jeu suivi, choisi à l'ouverture de la fenêtre

# XP totale nécessaire pour chaque niveau, du 1 au 100. Source : poe2db.tw/us/Experience.
EXPERIENCE = [int(value) for value in """
0 525 1760 3781 7184 12186 19324 29377 43181 61693 85990 117506 157384 207736 269997 346462 439268 551295 685171 843709
1030734 1249629 1504995 1800847 2142652 2535122 2984677 3496798 4080655 4742836 5490247 6334393 7283446 8348398 9541110
10874351 12361842 14018289 15859432 17905634 20171471 22679999 25456123 28517857 31897771 35621447 39721017 44225461
49176560 54607467 60565335 67094245 74247659 82075627 90631041 99984974 110197515 121340161 133497202 146749362 161191120
176922628 194049893 212684946 232956711 255001620 278952403 304972236 333233648 363906163 397194041 433312945 472476370
514937180 560961898 610815862 664824416 723298169 786612664 855129128 929261318 1009443795 1096169525 1189918242
1291270350 1400795257 1519130326 1646943474 1784977296 1934009687 2094900291 2268549086 2455921256 2658074992 2876116901
3111280300 3364828162 3638186694 3932818530 4250334444
""".split()]


def choose(name):
    global played
    played = GAMES[name]


def other():
    """Nom, dans GAMES, du jeu qui n'est pas suivi."""
    return next(name for name, one in GAMES.items() if one is not played)


def file(name):
    """Fichier livré avec le jeu suivi."""
    return Path(played.__file__).with_name(name)


def own(name, one=None):
    """Nom d'un fichier de données du jeu suivi, ou de one : chaque jeu a les siens."""
    path = Path(name)
    return f"{path.stem}{(one or played).SUFFIX}{path.suffix}"


def level_of(total):
    return bisect_right(EXPERIENCE, total)


def next_level(total):
    """XP totale du niveau suivant, None au niveau 100."""
    level = level_of(total)
    return EXPERIENCE[level] if level < len(EXPERIENCE) else None


def base_class(title):
    """Classe de base d'un titre lu dans le journal d'un des deux jeux : Lich ou Liche donne Witch."""
    return next((base for one in GAMES.values() for base, titles in one.CLASSES.items() if title == base or title in titles), None)
