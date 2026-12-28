"""Ce qu'il faut savoir de Path of Exile 2 : zones, classes et expérience."""

import re
from bisect import bisect_right

# Classe de base : titres possibles dans le journal, en anglais puis en français. Source : repoe-fork.github.io/poe2.
CLASSES = {
    "Witch": ("Infernalist", "Blood Mage", "Lich", "Abyssal Lich",
              "Sorcière", "Infernaliste", "Mage de sang", "Liche", "Liche abyssale"),
    "Sorceress": ("Stormweaver", "Chronomancer", "Disciple of Varashta",
                  "Magicienne", "Tisseuse d'orages", "Chronomancienne", "Disciple de Varashta"),
    "Warrior": ("Titan", "Warbringer", "Smith of Kitava", "Guerrier", "Héraut de la guerre", "Forgeron de Kitava"),
    "Duelist": ("Master at Arms", "Knight", "Duelliste", "Maître d'armes", "Chevalier"),
    "Shadow": ("Assassin", "Infiltrator", "Ombre", "Infiltrateur"),
    "Ranger": ("Deadeye", "Pathfinder", "Rôdeuse", "Sagittaire", "Exploratrice"),
    "Huntress": ("Amazon", "Ritualist", "Spirit Walker",
                 "Chasseresse", "Amazone", "Ritualiste", "Marcheuse spirituelle"),
    "Monk": ("Invoker", "Acolyte of Chayula", "Martial Artist",
             "Moine", "Évocateur", "Acolyte de Chayula", "Artiste martial"),
    "Mercenary": ("Witchhunter", "Gemling Legionnaire", "Tactician",
                  "Mercenaire", "Chasseur de sorcières", "Légionnaire Serti", "Tacticien"),
    "Druid": ("Shaman", "Oracle", "Druide", "Chaman"),
}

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


def level_of(total):
    return bisect_right(EXPERIENCE, total)


def next_level(total):
    """XP totale du niveau suivant, None au niveau 100."""
    level = level_of(total)
    return EXPERIENCE[level] if level < len(EXPERIENCE) else None


def base_class(title):
    """Classe de base d'un titre lu dans le journal : Lich ou Liche donne Witch."""
    return next((base for base, ascendancies in CLASSES.items() if title == base or title in ascendancies), None)


def kind_of(area):
    """Catégorie d'une zone d'après son identifiant technique."""
    if area.startswith("Hideout"):
        return "hideout"
    if re.match("Map[A-Z]", area):
        return "map"
    return "town" if area.lower().endswith("_town") else "other"


def title_of(area):
    """Nom provisoire, en attendant celui de l'écran de chargement."""
    return re.sub(r"(?<=[a-z])(?=[A-Z])|_", " ", re.sub(r"^(Map|Hideout)(?=[A-Z])", "", area)).strip()
