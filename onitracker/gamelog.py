"""Client.txt : le trouver, le lire en lecture seule, en extraire les quelques lignes utiles."""

import re
from datetime import datetime
from functools import lru_cache
from pathlib import Path
from typing import NamedTuple

BLOCK = 256 * 1024  # assez court pour que la fenêtre reste fluide entre deux blocs
OPENING = b"***** LOG FILE OPENING *****"

LINE = re.compile(r"(\d{4}/\d\d/\d\d \d\d:\d\d:\d\d) (?:\d+ \w+ \[\w+ Client \d+\] )?(.*)")
EVENT = re.compile("|".join(f"(?P<{kind}>{pattern})" for kind, pattern in (  # un seul essai par ligne : le journal en a des milliers
    ("open", r"\*+ LOG FILE OPENING \*+"),
    ("close", r"Closing game \w+"),
    ("login", r"Async Connecting to \S*login\S*"),
    ("instance", r"Client-\S+ instance id = (\d+)"),
    ("zone", r'Generating level (\d+) area "(\w+)".*'),
    ("name", r"\[LOADING SCREEN\] \((.+)\) Duration = .*"),
    # Les messages de joueurs ont un nom avant « : » ; ceux du jeu commencent par « : ».
    # Ces quatre-là suivent la langue du jeu, anglais ou français ; les autres sont en anglais partout.
    ("afk_on", r": (?:AFK mode is now ON|Le mode Absent \(AFK\) est désormais activé)\..*"),
    ("afk_off", r": (?:AFK mode is now OFF|Le mode Absent \(AFK\) est désactivé)\..*"),
    ("dnd_on", r": DND mode is now ON\..*"),  # réécrit par le jeu à chaque zone ; phrase française inconnue
    ("dnd_off", r": DND mode is now OFF\..*"),
    ("level", r": (\S+) \(([^)]+)\) (?:is now level|a atteint le niveau) (\d+)\.?"),
    ("death", r": (\S+) (?:has been slain|vient de mourir)\."),
)), re.I)


class Event(NamedTuple):
    at: float
    kind: str | None  # None : ligne sans intérêt, seule son heure compte
    values: tuple = ()


@lru_cache(1)
def moment(text):
    """Heure d'une ligne, ou None. Les lignes d'une même seconde se suivent."""
    try:
        return datetime.strptime(text, "%Y/%m/%d %H:%M:%S").timestamp()
    except ValueError:
        return None


def parse(line):
    """Transformer une ligne en événement. Le texte des autres lignes n'est jamais conservé."""
    match = LINE.fullmatch(line)
    at = match and moment(match[1])
    if at is None:
        return None
    found = EVENT.fullmatch(match[2])
    if not found:
        return Event(at, None)
    _, *values = (value for value in found.groups() if value is not None)  # d'abord la ligne entière, puis ses valeurs
    return Event(at, found.lastgroup, tuple(values))


def read(path, offset, until=None):
    """Renvoyer les événements écrits depuis offset, au plus jusqu'à until, et le nouvel offset."""
    with open(path, "rb") as file:
        if offset > file.seek(0, 2):  # journal supprimé ou vidé par le joueur
            offset = 0
        file.seek(offset)
        data = file.read(BLOCK if until is None else min(BLOCK, until - offset))
    end = data.rfind(b"\n") + 1  # une ligne en cours d'écriture attend le prochain passage
    lines = data[:end].decode("utf-8", "replace").splitlines()
    return [event for line in lines if (event := parse(line))], offset + end


def head(path):
    """Première ligne, qui reconnaît un journal quel que soit son chemin. Rien si elle n'est pas finie."""
    with open(path, "rb") as file:
        line = file.readline(200)
    return line.decode("utf-8", "replace").strip() if line.endswith(b"\n") or len(line) == 200 else ""


def last_launch(path):
    """Position du dernier lancement du jeu, pour ne pas importer des années d'historique."""
    with open(path, "rb") as file:
        end = file.seek(0, 2)
        tail = b""
        while end:
            start = max(0, end - BLOCK)
            file.seek(start)
            data = file.read(end - start) + tail
            found = data.rfind(OPENING)
            if found >= 0:
                return start + data.rfind(b"\n", 0, found) + 1
            end, tail = start, data[:100]
    return 0


def steam_libraries():
    """Dossiers où Steam installe ses jeux, d'après sa propre liste."""
    import winreg
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"Software\Valve\Steam") as key:
            steam = Path(winreg.QueryValueEx(key, "SteamPath")[0])
        listed = (steam / "steamapps" / "libraryfolders.vdf").read_text(encoding="utf-8")
    except OSError:  # Steam n'est pas installé
        return []
    return [Path(folder.replace("\\\\", "\\")) / "steamapps" / "common" for folder in re.findall(r'"path"\s+"(.+)"', listed)]


def find(one):
    """Chercher le Client.txt de ce jeu dans les bibliothèques Steam, puis à l'emplacement habituel du client GGG."""
    folders = [*steam_libraries(), *(Path(f"{drive}:/{programs}/Grinding Gear Games") for drive in "CDEF"
                                     for programs in ("Program Files (x86)", "Program Files"))]
    paths = (folder / one.TITLE / "logs" / "Client.txt" for folder in folders)
    return next((str(path) for path in paths if path.is_file()), "")
