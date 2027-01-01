"""Lire l'onglet du stash ouvert dans une image de la fenêtre du jeu.

Dans presque tous, chaque objet a toujours la même place : le fichier stash.txt du jeu les donne toutes, en points d'un jeu haut de 1440.
Les 14 cases libres du bas de l'onglet currency y sont sans nom : leurs objets se reconnaissent à leur icône.
L'onglet des gemmes est une liste : voir gems(). Les onglets sans prix ne sont pas lus.
"""

from functools import cache
from typing import NamedTuple

from . import game, inventory, names, numerals
from .ocr import ReadError, engine, load

HEIGHT = 1440
PANEL = 900, 1100  # largeur et hauteur où se trouvent toutes les cases, le stash étant collé au bord gauche
FRAME = 3          # écart de lumière entre le cadre d'une case et son bord intérieur
SEEN = .7          # part des cadres à retrouver pour reconnaître un onglet
SHIFT = 2          # décalage toléré, en points
GEM = 64                   # onglet des gemmes : d'une case à la suivante, au point près,
GEM_STEP = 63.95           # et en moyenne sur toute une rangée,
GEMS_LEFT = 39             # bord gauche de la première,
GEMS_LIST = 245, 1001      # haut et bas de la liste, qui coupe ses première et dernière rangées
BLUE = 1.16        # bleu du fond d'une case occupée, rapporté aux autres couleurs
counts = {}         # {coin de case déjà lu: quantité} : d'un relevé à l'autre, presque toutes les cases sont identiques
labels = {}         # {image d'une case libre: nom de son objet}, pour la même raison
VIEWS = (-1, 0), (-1, -2)  # places où lire une quantité : les deux lectures ne doivent pas se contredire


class Place(NamedTuple):
    x: int
    y: int
    width: int
    height: int
    name: str


class Cell(NamedTuple):
    place: Place
    count: int | None  # 0 : case vide ; None : quantité illisible, case cachée ou objet inconnu
    free: bool = False  # case libre ; son nom reste vide si elle l'est, ou si son objet n'a pas été reconnu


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


def read(image, library, wanted=None):
    """(onglet, cases) du stash ouvert, ou None. wanted limite la lecture à cet onglet. library : icônes gardées sur le PC."""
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
                cells.append(Cell(place, found.pop() if len(found) == 1 else None, not place.name))
            else:
                cells.append(Cell(place, 0 if frame else None, not place.name))
    return title, label(cells, view, dx, dy, library)


def label(cells, view, dx, dy, library):
    """Nommer les objets des cases libres d'après leur icône."""
    seen, piles = {}, []
    for rank, (place, count, free) in enumerate(cells):
        if free and count != 0:
            x, y = place.x + dx, place.y + dy
            cell = view[y:y + place.height, x:x + place.width]
            seen[rank] = cell.tobytes()
            if seen[rank] not in labels:
                # Une ligne sur deux : aucune case n'a de voisine, et chacune ne contient qu'un objet.
                piles.append(inventory.Pile(24 * rank, inventory.clean(cell, inventory.digits(cell)), count))
    if len(labels) > 300:  # quelques Mo
        labels.clear()
    for pile in names.identify(library, piles) if piles else []:
        if pile.name and not numbered(pile.name):
            labels[seen[pile.slot // 24]] = pile.name
    found = {rank: labels[image] for rank, image in seen.items() if image in labels}
    return [cell._replace(place=cell.place._replace(name=found[rank])) if rank in found else
            cell._replace(count=None) if rank in seen else cell for rank, cell in enumerate(cells)]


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


def gems(image, library):
    """(onglet, cases) des gemmes visibles dans l'onglet des gemmes, ou None s'il n'est pas ouvert.

    Cet onglet est une liste à faire défiler : ses rangées se trouvent par leurs cadres, et ses gemmes par leur icône.
    library : icônes du jeu gardées sur le PC.
    """
    view = panel(image)
    left, rows = shelves(view)
    if not rows:
        return None
    side, seen = GEM - 2, {}
    for top in rows:
        for x in edges(left)[:-1] + 2:
            cell = view[top + 1:top + 1 + side, x:x + side]
            # Le prix se pose en haut de la case, pour laisser voir le niveau.
            seen.setdefault(cell.tobytes(), (cell, []))[1].append(Place(int(x), top + 1, side, 24, ""))
    # Beaucoup de gemmes sont identiques au point près : une lecture suffit. Une ligne sur deux : aucune n'a de voisine.
    seen = {24 * rank: found for rank, found in enumerate(seen.values())}
    piles = [inventory.Pile(slot, inventory.clean(cell, []), 0) for slot, (cell, _) in seen.items()]
    cells = []
    for pile in names.identify(library, piles, level):
        if pile.name:
            count = None if numbered(pile.name) else 1
            cells += [Cell(place._replace(name=pile.name), count) for place in seen[pile.slot][1]]
    return "gems", cells


def level(icon):
    """Niveau d'une gemme : les cases y sont plus petites que dans l'inventaire, mais pas les chiffres."""
    cv2, np, _ = load()
    side = inventory.SIDE
    small, size = np.zeros_like(icon), round(side * (GEM - 2) / (inventory.CELL * HEIGHT))
    small[side - size:, side - size - 2:-2] = cv2.resize(icon, (size, size), interpolation=cv2.INTER_AREA)
    return numerals.level(small)


def numbered(name):
    """Vrai si le prix de cet objet dépend d'un niveau qui n'a pas pu être lu."""
    return any(known != name and names.plain(known) == name for known, _ in names.catalog())


def edges(left):
    """Bords des cases d'une rangée de gemmes."""
    _, np, _ = load()
    return np.round(left + GEM_STEP * np.arange(inventory.COLUMNS + 1)).astype(int)


def shelves(view):
    """Rangées de gemmes entières : (leur bord gauche, le haut de chacune). Un trait clair entoure chaque case."""
    _, np, _ = load()
    first, last = GEMS_LIST
    light = view[first:last, :, 1].astype(np.float32)
    found, best = (GEMS_LEFT, []), 0
    for left in range(GEMS_LEFT - SHIFT, GEMS_LEFT + SHIFT + 1):
        columns = edges(left)
        lines = columns[1:-1]
        upright = np.median(light[:, lines] - np.maximum(light[:, lines - 2], light[:, lines + 2]), axis=1)
        inside = np.concatenate([np.arange(x + 8, x + GEM - 8) for x in columns[:-1]])
        steps = np.median(light[2:, inside] - light[:-2, inside], axis=1)
        # Le bord du haut est plus clair que l'intérieur, dessous ; celui du bas, que l'intérieur, dessus.
        above, below = -steps[:-GEM + 2], steps[GEM - 2:]
        below = np.max([below[:-2], below[1:-1], below[2:]], axis=0)  # les rangées ne sont pas toutes au point près
        scores = [min(a, b, np.median(upright[top + 5:top + GEM - 4])) for top, (a, b) in enumerate(zip(above[1:], below))]
        rows = []
        for top in np.argsort(scores, kind="stable")[::-1]:  # à égalité, le plus bas : au-dessus du trait, le fond est clair aussi
            if scores[top] <= FRAME:
                break
            if all(abs(top - other) >= GEM - 2 for other in rows):
                rows.append(int(top))
        total = sum(scores[top] for top in rows)
        if total > best:
            best, found = total, (left, sorted(first + top + 1 for top in rows))
    return found
