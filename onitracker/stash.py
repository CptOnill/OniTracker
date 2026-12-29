"""Lire l'onglet du stash ouvert dans une image de la fenêtre du jeu.

Dans ces onglets, chaque objet a toujours la même place : le fichier stash.txt du jeu les donne toutes, en points d'un jeu haut de 1440.
Les 14 cases libres du bas de l'onglet currency n'y sont pas, ni les onglets sans prix.
"""

from functools import cache
from typing import NamedTuple

from . import game, inventory
from .ocr import ReadError, engine, load

HEIGHT = 1440
PANEL = 900, 1100  # largeur et hauteur où se trouvent toutes les cases, le stash étant collé au bord gauche
FRAME = 3          # écart de lumière entre le cadre d'une case et son bord intérieur
SEEN = .7          # part des cadres à retrouver pour reconnaître un onglet
SHIFT = 2          # décalage toléré, en points
BLUE = 1.16        # bleu du fond d'une case occupée, rapporté aux autres couleurs
counts = {}         # {coin de case déjà lu: quantité} : d'un relevé à l'autre, presque toutes les cases sont identiques
VIEWS = (-1, 0), (-1, -2)  # places où lire une quantité : les deux lectures ne doivent pas se contredire


class Place(NamedTuple):
    x: int
    y: int
    width: int
    height: int
    name: str


class Cell(NamedTuple):
    place: Place
    count: int | None  # 0 : case vide ; None : quantité illisible, ou case cachée


def layouts():
    """{onglet: ses places} du jeu suivi."""
    return plan(game.file("stash.txt"))


@cache
def plan(path):
    result = {}
    if not path.exists():  # le stash de ce jeu ne se lit pas à l'écran
        return result
    for part in path.read_text(encoding="utf-8").strip().split("\n\n"):
        title, *lines = part.splitlines()
        result[title] = [Place(*map(int, numbers), name) for *numbers, name in (line.split("\t") for line in lines)]
    return result


def panel(image):
    """Partie de la fenêtre où se trouve le stash, ramenée à la hauteur de référence."""
    cv2, _, _ = load()
    scale = len(image) / HEIGHT
    part = image[:round(PANEL[1] * scale), :round(PANEL[0] * scale)]
    return cv2.resize(part, PANEL, interpolation=cv2.INTER_AREA if scale > 1 else cv2.INTER_CUBIC) if scale != 1 else part


def framed(sums, places, dx, dy):
    """Pour chaque place, dire si son cadre se voit : plus clair que l'intérieur de la case, des quatre côtés."""
    _, np, _ = load()
    x, y, w, h = np.array([place[:4] for place in places]).T
    x, y = x + dx, y + dy

    def mean(left, top, right, bottom):
        total = sums[bottom, right] - sums[top, right] - sums[bottom, left] + sums[top, left]
        return total / ((right - left) * (bottom - top))
    return np.min((mean(x - 5, y + 12, x - 1, y + h - 12) - mean(x + 1, y + 12, x + 4, y + h - 12),
                   mean(x + w + 1, y + 12, x + w + 5, y + h - 12) - mean(x + w - 4, y + 12, x + w - 1, y + h - 12),
                   mean(x + 12, y - 5, x + w - 12, y - 1) - mean(x + 12, y + 1, x + w - 12, y + 4),
                   mean(x + 12, y + h + 1, x + w - 12, y + h + 5) - mean(x + 12, y + h - 4, x + w - 12, y + h - 1)),
                  axis=0) > FRAME


def find(view):
    """Onglet ouvert : (son titre, les cadres vus, son décalage), ou None s'il n'est pas dans la liste."""
    cv2, _, _ = load()
    sums = cv2.integral(cv2.cvtColor(view, cv2.COLOR_BGR2GRAY)).astype(float)
    steps = range(-SHIFT, SHIFT + 1)
    found = max(((title, framed(sums, places, dx, dy), dx, dy) for title, places in layouts().items()
                 for dx in steps for dy in steps), key=lambda one: (one[1].mean(), len(one[1]), -abs(one[2]) - abs(one[3])),
                default=None)
    return found if found and found[1].mean() >= SEEN else None


def read(image, wanted=None):
    """(onglet, cases) du stash ouvert, ou None. wanted limite la lecture à cet onglet."""
    _, np, _ = load()
    view = panel(image)
    found = find(view)
    if not found or wanted and found[0] != wanted:
        return None
    if len(image) < inventory.SMALLEST:
        raise ReadError(f"définition trop petite pour lire le stash, il faut au moins {inventory.SMALLEST} pixels de haut")
    title, frames, dx, dy = found
    cells, scale = [], len(image) / HEIGHT
    with engine() as api:
        api.SetVariable("tessedit_char_whitelist", "0123456789")
        for place, frame in zip(layouts()[title], frames):
            x, y, w, h = place.x + dx, place.y + dy, place.width, place.height
            # Bord droit de la case, presque jamais couvert par l'objet ni par sa quantité.
            edge = np.median(view[y + 3:y + h - 3, x + w - 7:x + w - 3].reshape(-1, 3), axis=0)
            if frame and edge[0] > BLUE * max(edge[1], edge[2], 1):
                side = min(w, h)  # sur une grande case, la quantité garde la taille des autres
                found = {number(api, image, x + a, y + b, side, scale) for a, b in VIEWS} - {None}
                cells.append(Cell(place, found.pop() if len(found) == 1 else None))
            else:
                cells.append(Cell(place, 0 if frame else None))
    return title, cells


def number(api, image, x, y, side, scale):
    left, top, size = round(x * scale), round(y * scale), round(side * scale)
    cell = image[top:top + size, left:left + size]
    key = size, cell[:round(size * .4), :round(size * .8)].tobytes()  # tout ce que regarde inventory.digits()
    if key not in counts:
        count = inventory.digits(cell)
        if len(counts) > 2000:  # quelques Mo
            counts.clear()
        counts[key] = inventory.number(api, count) if count else None
    return counts[key]
