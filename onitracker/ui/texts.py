"""Durées, nombres et dates en toutes lettres, et le texte sur la vie privée."""

from datetime import datetime

MONTHS = "janv. févr. mars avr. mai juin juil. août sept. oct. nov. déc.".split()
WEEKDAYS = "lundi mardi mercredi jeudi vendredi samedi dimanche".split()

# Montré dans Paramètres et par l'installeur (installeur/texte.py)
PRIVACY = {
    "Ce que lit OniTracker": (
        "Client.txt, le journal du jeu, pour connaître tes zones, morts, niveaux et moments AFK. Aucune conversation "
        "n'est gardée.",
        "L'écran où se trouve le jeu, une fois, quand tu appuies sur la touche de relevé. Seule la fenêtre du jeu est "
        "gardée, pour y lire l'infobulle d'XP, ton inventaire, ton or et l'onglet currency de ton stash. L'image est oubliée après "
        "lecture.",
        "La même chose quand tu appuies sur la touche des prix, pour lire l'onglet du stash ouvert, les récompenses d'une expedition ou d'un Ritual, ou ton inventaire. Tant que les prix sont "
        "affichés, il regarde aussi si tu cliques ou appuies sur Échap, Ctrl ou une flèche, pour les effacer. Rien n'en est "
        "gardé."),
    "Ce qu'il télécharge": (
        "Les icônes du jeu, une fois chacune, pour nommer ton loot et les uniques. Elles viennent de web.poecdn.com, le serveur "
        "d'images de GGG, et de repoe-fork.github.io, un site de joueurs, pour celles qu'on n'y trouve pas.",
        "Les prix, sur GitHub, toutes les heures tant qu'il est ouvert.",
        "Ses nouvelles versions : une fois installé, il les cherche sur GitHub au même rythme, et les télécharge "
        "seulement si tu cliques sur « Mettre à jour »."),
    "Ce qu'il fait dans le jeu": (
        "Rien : aucune touche ni aucun clic n'est envoyé.",
        "Le rappel et les prix affichés par-dessus le jeu sont des fenêtres d'OniTracker, que tes clics traversent."),
    "Ce qu'il garde sur ton PC": (
        "Tes statistiques, les icônes et prix téléchargés, l'icône des objets relevés et la zone de la dernière "
        "lecture ratée.",
        "Rien de tes données n'est envoyé."),
}
TEAMMATES = "Ajoute seulement tes personnages : un coéquipier régulier peut apparaître ici. × retire la ligne."
MUTED = ("Ton mode « Ne pas déranger » est activé : le jeu n'écrit plus tes niveaux ni tes morts dans son journal. "
         "Tape /dnd dans le jeu pour le couper.")
SCANNING = "Lecture de l'historique dans Client.txt…"
NOTICE = "This product isn't affiliated with or endorsed by Grinding Gear Games in any way."


def clock(seconds):
    if seconds is None:
        return "—"
    hours, rest = divmod(int(seconds), 3600)
    return f"{hours}:{rest // 60:02}:{rest % 60:02}" if hours else f"{rest // 60:02}:{rest % 60:02}"


def duration(seconds):
    if seconds is None:
        return "—"
    minutes = int(seconds // 60)
    if minutes < 60:
        return f"{minutes} min"
    hours = minutes // 60
    return f"{hours} h {minutes % 60:02}" if hours < 100 else f"{hours} h"


def amount(value, signed=False):
    """Nombre court à la française : 1,25 M."""
    if value is None:
        return "—"
    sign = "+" if signed and value > 0 else ""
    for size, unit in ((1e9, " Md"), (1e6, " M"), (1e3, " k")):
        if abs(value) >= size:
            return f"{sign}{value / size:.2f}".replace(".", ",") + unit
    return f"{sign}{value:.0f}"


def plural(count, word):
    return f"{count} {word}{'s' if count > 1 else ''}"


def day_name(at):
    day = datetime.fromtimestamp(at)
    return f"{WEEKDAYS[day.weekday()]} {day.day} {MONTHS[day.month - 1]} {day.year}"
