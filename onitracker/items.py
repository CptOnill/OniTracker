"""Reconnaître les objets d'une grille de cases comme celle de l'inventaire : les piles par leur icône, les uniques aussi.

Un unique occupe souvent plusieurs cases : il se cherche par son image entière, avant les piles.
"""

import zipfile
from functools import lru_cache

from . import inventory, names
from .ocr import load
from .stash import HEIGHT, Cell, Place

COLUMNS = inventory.COLUMNS
STEP = inventory.CELL * HEIGHT  # d'une case à la suivante, en points d'un jeu haut de 1440
SIDE, RAW = 32, 47      # côté d'une case pour comparer les uniques, et dans leurs images
LIKE, CLEAR = .5, .65   # ressemblance minimale avec un unique, et écart maximal rapporté à celui du suivant
TITLE = 40, 1174        # fin du titre posé avec les prix de l'inventaire, à côté de l'or : distance au bord droit, hauteur


def identify(library, piles):
    """[(objet, (colonnes, lignes))] de ces cases, nommés d'après leur icône : les uniques, puis ceux de names.identify().

    Un unique a le nom vide si son objet de base a la même image : ce n'est peut-être pas lui.
    """
    at, found, taken = {pile.slot: pile for pile in piles}, [], set()
    for slot, size, name in uniques(library, piles):  # même avec une quantité : un reflet en a parfois l'air
        found.append((at[slot]._replace(name=name, count=1), size))
        taken |= {slot + row * COLUMNS + column for row in range(size[1]) for column in range(size[0])}
    alone = names.single()
    sizes = {name: alone.get(url, (1, 1)) for name, url in names.catalog()}
    return found + [(pile, sizes.get(pile.name, (1, 1)))
                    for pile in names.identify(library, [pile for pile in piles if pile.slot not in taken]) if pile.count != 0]


def placed(found, left, top):
    """Cases de ces objets. left, top : coin de la grille, en points d'un jeu haut de 1440."""
    cells = []
    for pile, (columns, rows) in found:
        row, column = divmod(pile.slot, COLUMNS)
        cells.append(Cell(Place(round(left + column * STEP), round(top + row * STEP), round(columns * STEP), round(rows * STEP),
                                pile.name or ""), pile.count))
    return cells


def read(image, library):
    """(« inventory », objets) de l'inventaire ouvert, ou None."""
    piles = inventory.read(image)
    return ("inventory", placed(identify(library, piles), (image.shape[1] / len(image) - inventory.RIGHT) * HEIGHT,
                                inventory.TOP * HEIGHT)) if piles else None


def uniques(library, piles):
    """Uniques trouvés dans ces cases : [(case en haut à gauche, (colonnes, lignes), nom)]."""
    cv2, np, _ = load()
    known, icons, found = drawings(library, library.stat().st_mtime_ns) if library.exists() else {}, {}, []
    for pile in piles:
        icon = cv2.resize(pile.icon, (SIDE, SIDE), interpolation=cv2.INTER_AREA)
        icons[pile.slot] = icon.mean(axis=2, keepdims=True).repeat(3, axis=2)
    for (columns, rows), (titles, compare) in known.items():
        for slot in icons:
            slots = [[slot + row * COLUMNS + column for column in range(columns)] for row in range(rows)]
            if slot % COLUMNS + columns > COLUMNS or any(one not in icons for line in slots for one in line):
                continue
            likeness = compare(np.vstack([np.hstack([icons[one] for one in line]) for line in slots]))
            first = likeness.argmax()
            other = likeness[titles != titles[first]].max(initial=0)  # un unique peut avoir plusieurs images
            if likeness[first] > LIKE and 1 - likeness[first] < CLEAR * (1 - other):
                found.append((likeness[first], slot, (columns, rows), str(titles[first]), {one for line in slots for one in line}))
    kept, taken = [], set()
    for _, slot, size, name, slots in sorted(found, key=lambda one: -one[0]):
        if not slots & taken:
            taken |= slots
            kept.append((slot, size, name))
    return kept


@lru_cache(maxsize=1)
def drawings(path, _):
    """{taille: (noms, fonction qui compare)} des uniques dont l'image est sur le PC, daté par le second paramètre.

    En gris : le jeu montre ainsi un objet trop cher pour le tribut qui reste.
    """
    cv2, np, _ = load()
    sizes = {}
    with zipfile.ZipFile(path) as archive:
        present = set(archive.namelist())
        for name, url in names.uniques():
            if url in present:
                icon = cv2.imdecode(np.frombuffer(archive.read(url), np.uint8), cv2.IMREAD_UNCHANGED)
                columns, rows = size = max(1, round(icon.shape[1] / RAW)), max(1, round(icon.shape[0] / RAW))
                icon = cv2.resize(icon, (columns * SIDE, rows * SIDE), interpolation=cv2.INTER_AREA)
                icon[..., :3] = icon[..., :3].mean(axis=2, keepdims=True)
                titles, icons = sizes.setdefault(size, ([], []))
                titles.append(name)
                icons.append(icon)
    seen = np.ones((SIDE, SIDE), bool)
    seen[:2] = seen[-2:] = seen[:, :2] = seen[:, -2:] = False
    return {(columns, rows): (np.array(titles), names.comparer(np.stack(icons), np.tile(seen, (rows, columns))))
            for (columns, rows), (titles, icons) in sizes.items()}
