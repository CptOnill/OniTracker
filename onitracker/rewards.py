"""Lire les récompenses d'une expedition, dans la liste « Runeshape Combinations » que le joueur a ouverte.

Une ligne par combinaison de runes : un bandeau clair, les runes à gauche, « 2x Chaos Orb » à droite. Les places sont en
points d'un jeu haut de 1440, comme dans stash.py.
"""

import re
from difflib import SequenceMatcher

from . import inventory, names, prices
from .ocr import ReadError, engine, load
from .stash import HEIGHT, Cell, Place, panel

LEFT, RIGHT = 250, 717     # partie d'un bandeau où se trouve le texte, collé à droite
BAND = 52                  # hauteur d'un bandeau
EDGE = 1.15                # lumière d'un bandeau, rapportée à celle du livre au-dessus et au-dessous
BRIGHT = 60                # lumière minimale d'un bandeau : l'interface du jeu peut être sombre
LIKE = .9                  # ressemblance minimale avec un nom connu, si une lettre est mal lue
TAG = 732, 110             # bord gauche et largeur de l'étiquette, à droite du bandeau
LINE = re.compile(r"(\d+) ?x (.+)", re.I)


def read(image):
    """(« rewards », lignes) de la liste ouverte, ou None.

    Une récompense inconnue garde le nom lu ; une quantité illisible est None.
    """
    _, _, tesserocr = load()
    rows = bands(panel(image))
    if not rows:
        return None
    if len(image) < inventory.SMALLEST:
        raise ReadError(f"définition trop petite pour lire les récompenses, il faut au moins {inventory.SMALLEST} pixels de haut")
    known, cells = {*prices.current().chaos, *(name for name, _ in names.catalog())}, []
    with engine() as api:
        api.SetPageSegMode(tesserocr.PSM.SINGLE_LINE)
        for top in rows:
            # Deux lectures à des tailles différentes : elles ne doivent pas se contredire.
            (name, count), (again, recount) = (parse(text(api, image, top, size), known) for size in (48, 64))
            if name == again:
                cells.append(Cell(Place(TAG[0], top, TAG[1], BAND - 8, name), count if count == recount else None))
    return "rewards", cells


def bands(view):
    """Haut de chaque bandeau entier."""
    _, np, _ = load()
    light = np.median(view[:, LEFT:RIGHT].min(axis=2), axis=1)
    tops = range(6, len(light) - BAND - 6)
    inside = np.array([light[top + 2:top + BAND - 4].min() for top in tops])
    outside = np.array([max(light[top - 4:top - 1].max(), light[top + BAND + 2:top + BAND + 5].max()) for top in tops])
    contrast = np.where(inside > BRIGHT, inside / np.maximum(outside, 1), 0)
    found = []
    for top in np.argsort(-contrast, kind="stable"):  # les plus nets d'abord : deux bandeaux ne se chevauchent pas
        if contrast[top] <= EDGE:
            break
        if all(abs(top + 6 - other) >= BAND for other in found):
            found.append(int(top) + 6)
    return sorted(found)


def text(api, image, top, size):
    """Texte d'un bandeau, agrandi à cette hauteur."""
    cv2, np, _ = load()
    scale = len(image) / HEIGHT
    row = image[round((top + 5) * scale):round((top + BAND - 6) * scale), round(LEFT * scale):round(RIGHT * scale)]
    row = cv2.resize(row, None, fx=size / len(row), fy=size / len(row), interpolation=cv2.INTER_CUBIC)
    # Le bord des runes est sombre sur toute sa hauteur, contrairement aux lettres : le texte commence après le dernier.
    edges = np.percentile(row.min(axis=2), 80, axis=0)
    runes = np.flatnonzero(edges < .7 * np.median(edges))
    row = row.max(axis=2)[:, runes[-1] + 1 + size // 8 if len(runes) else 0:]
    paper = np.median(row)
    dark = np.flatnonzero((row < .55 * paper).any(axis=0))
    if not len(dark):
        return ""
    row = row[:, max(0, dark[0] - 8):]
    row = np.interp(row, (.25 * paper, .9 * paper), (0, 255)).astype(np.uint8)
    row = cv2.copyMakeBorder(row, 12, 12, 12, 12, cv2.BORDER_CONSTANT, value=255)
    api.SetImageBytes(row.tobytes(), row.shape[1], row.shape[0], 1, row.shape[1])
    api.SetSourceResolution(150)
    return api.GetUTF8Text()


def parse(line, known):
    """(nom, quantité) d'une ligne comme « 2x Chaos Orb ». Sans quantité écrite, il y en a une."""
    line = line.strip()
    found = LINE.match(line)
    if found:
        return closest(found[2], known), int(found[1])
    name = closest(line, known)
    # Un début mal lu, comme « x Chaos Orb », cache peut-être une quantité.
    return name, 1 if bare(name) == bare(line) and line[:1].isalnum() and not re.match(r"\w? ?x ", line) else None


def bare(words):
    return re.sub(r"[^a-z0-9]", "", words.lower())


def closest(name, known):
    """Nom connu qui correspond à ce texte, ou le texte lui-même s'il n'y en a pas un seul."""
    wanted, near = bare(name), []
    for other in known:
        letters = bare(other)
        if letters == wanted:
            return other
        if re.sub(r"\D", "", letters) == re.sub(r"\D", "", wanted) and SequenceMatcher(None, wanted, letters).ratio() >= LIKE:
            near.append(other)
    return near[0] if len(near) == 1 else name


def tags(cells):
    """(titre, étiquettes) des récompenses d'une expedition : la valeur de chaque ligne, et la meilleure."""
    chaos = prices.current().chaos
    priced = [cell for cell in cells if cell.place.name in chaos]
    worth = {cell: chaos[cell.place.name] * cell.count for cell in priced if cell.count is not None}
    title = "Aucun prix connu pour ces récompenses"
    if worth:
        best = max(worth, key=worth.get)
        title = f"La plus chère : {best.count}x {best.place.name}, {prices.short(worth[best])}"
    return title, [(cell.place, prices.short(worth[cell]) if cell in worth else "?") for cell in priced]
