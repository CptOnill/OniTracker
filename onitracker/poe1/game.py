"""Tout ce qui est propre à Path of Exile 1 : zones, classes, places à l'écran. Voir ../game.py."""

import re

TITLE = "Path of Exile"  # titre de la fenêtre du jeu, et nom de son dossier
SUFFIX = "-poe1"  # ajouté au nom de ses fichiers dans le dossier des données et sur la branche « prix »
GOLD = 0.5587, 0.5108, 0.066, 0.0181  # quantité d'or, en part de la hauteur du jeu : distance au bord droit, haut, largeur et hauteur
HARDCORE = "Hardcore "  # début du nom des ligues hardcore chez GGG
TIERS = {0: ""}  # aucun objet n'y a de version « II » ou « III »
EXAMPLE = ("Divine Orb", 1), ("Chaos Orb", 3), ("Orb of Fusing", 25)  # loot montré en exemple dans Paramètres
COUNTED = {}  # aucun loot sans prix suivi en quantité

# Classe de base : titres possibles dans le journal, en anglais puis en français. Sources : pathofexile.com/ascendancy/classes
# et poedb.tw. Raider est l'ancien nom de Warden.
CLASSES = {
    "Marauder": ("Juggernaut", "Berserker", "Chieftain", "Maraudeur", "Colosse", "Chef tribal"),
    "Ranger": ("Deadeye", "Warden", "Pathfinder", "Raider",
               "Rôdeuse", "Archère d'élite", "Sentinelle", "Protecteur", "Exploratrice"),
    "Witch": ("Necromancer", "Occultist", "Elementalist", "Sorcière", "Nécromancienne", "Occultiste", "Élémentaliste"),
    "Duelist": ("Slayer", "Gladiator", "Champion", "Duelliste", "Sanguinaire", "Gladiateur"),
    "Templar": ("Inquisitor", "Hierophant", "Guardian", "Templier", "Inquisiteur", "Hiérophante", "Gardien"),
    "Shadow": ("Assassin", "Saboteur", "Trickster", "Ombre", "Roublard"),
    "Scion": ("Ascendant", "Reliquarian", "Luminary", "Héritière", "Ascendante", "Antiquaire", "Éminence"),
}

# Ce qui s'ouvre depuis l'appareil à cartes compte comme une map : les maps, puis les boss, les domaines des brèches, les
# batailles hors du temps et les Simulacrum, dont les zones ont un autre nom. Les zones corrompues (MapSideArea) font partie
# de la map où elles s'ouvrent, et l'Endless Ledge est une course.
MAPS = re.compile("Map(?!SideArea|EndlessLedge)|AtlasExilesBoss|Maven(Boss|Hub)|BreachBoss|LegionLeague|AfflictionTown")
TOWNS = re.compile(r".*_town$|HeistHub|Menagerie_Hub|KalguuranSettlersLeague", re.I)  # Rogue Harbour, Menagerie, Kingsmarch


def kind_of(area):
    """Catégorie d'une zone d'après son identifiant technique."""
    if area.startswith("Hideout"):
        return "hideout"
    if MAPS.match(area):
        return "map"
    return "town" if TOWNS.match(area) else "other"


def title_of(area):
    """Nom provisoire, en attendant celui de l'écran de chargement."""
    return re.sub(r"(?<=[a-z])(?=[A-Z])|_", " ", re.sub(r"^(MapWorlds|Map|Hideout)(?=[A-Z])", "", area)).strip()
