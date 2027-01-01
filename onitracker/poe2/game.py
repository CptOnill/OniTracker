"""Tout ce qui est propre à Path of Exile 2 : zones, classes, places à l'écran. Voir ../game.py."""

import re

TITLE = "Path of Exile 2"  # titre de la fenêtre du jeu, et nom de son dossier
SUFFIX = ""  # ajouté au nom de ses fichiers dans le dossier des données et sur la branche « prix »
GOLD = 0.574, 0.808, 0.0675, 0.017  # quantité d'or, en part de la hauteur du jeu : distance au bord droit, haut, largeur et hauteur
HARDCORE = "HC "  # début du nom des ligues hardcore chez GGG
TIERS = {0: "", 2: "Greater ", 3: "Perfect "}  # « II » et « III » en bas à droite de la case d'un objet
EXAMPLE = ("Divine Orb", 1), ("Chaos Orb", 3), ("Exalted Orb", 25)  # loot montré en exemple dans Paramètres
# Loot sans prix, suivi en quantité : {sorte: fins des noms de ses objets}. Les tablettes uniques ont chacune leur nom.
COUNTED = {
    "Tablets": (" Tablet", "Clear Skies", "Cruel Hegemony", "Forgotten By Time", "Freedom of Faith", "Season of the Hunt",
                "The Grand Project", "Unforeseen Consequences", "Visions of Paradise", "Wraeclast Besieged"),
    "Trials": ("Djinn Barya", "Inscribed Ultimatum"),
    "Wombgifts": (" Wombgift",),
    "Waystones": tuple(f"Waystone (Tier {tier})" for tier in range(1, 17)),
    "T15+": ("Waystone (Tier 15)", "Waystone (Tier 16)"),
}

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

# Les batailles et les châteaux de Conquerors of Wraeclast, sur l'Atlas, comptent comme une map. Celles des actes n'ont pas « Endgame »
# dans leur nom ; « Conquerors_Endgame_Recruit » est un avant-poste, sans bataille, et l'arène d'un château en fait partie.
# Une Grand Expedition aussi est une map ; ses grottes (ExpeditionSubArea) sont des zones annexes.
MAPS = re.compile(r"Map[A-Z]|ExpeditionLogBook_|Conquerors_(\w+_Endgame|Castle_(?!\w+_Arena))")


def kind_of(area):
    """Catégorie d'une zone d'après son identifiant technique."""
    if area.startswith("Hideout"):
        return "hideout"
    if MAPS.match(area):
        return "map"
    return "town" if area.lower().endswith("_town") else "other"


def title_of(area):
    """Nom provisoire, en attendant celui de l'écran de chargement."""
    return re.sub(r"(?<=[a-z])(?=[A-Z])|_", " ", re.sub(r"^(Map|Hideout)(?=[A-Z])", "", area)).strip()
