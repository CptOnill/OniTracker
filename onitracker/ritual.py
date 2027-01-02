"""Lire les objets proposés par un Ritual, dans la fenêtre « Favours » que le joueur a ouverte.

C'est une grille de 12 cases sur 10, de la même taille que celles de l'inventaire. Les objets empilables s'y nomment comme
dans l'inventaire, les uniques par leur image entière. Les places sont en points d'un jeu haut de 1440, comme dans stash.py.
"""

from . import inventory, items, rewards
from .items import COLUMNS, STEP
from .ocr import ReadError, engine, load
from .stash import HEIGHT

ROWS = 10
TOP, DRIFT = 355, 6     # haut de la grille, et décalage toléré
CORNER = 1253, 1228     # fin du titre posé avec les prix, sous la fenêtre
LEFT = 200              # la grille commence après : celle d'un onglet normal du stash est collée au bord gauche
LINE, SEEN = 8, .5      # contraste d'un trait de la grille, et part des traits à retrouver
TINT, FILLED = 12, .1   # couleur d'un fond de case occupée, et part de la case où la voir
FRAME, GOLD = 7, 50     # cadre doré d'un objet mis de côté : son épaisseur, en points d'icône, et sa couleur


def read(image, library):
    """(« favours », objets) de la fenêtre ouverte, ou None. Une pile qui n'est pas reconnue n'a pas de nom."""
    corner = grid(image)
    if not corner:
        return None
    if len(image) < inventory.SMALLEST:
        raise ReadError(f"définition trop petite pour lire le Ritual, il faut au moins {inventory.SMALLEST} pixels de haut")

    return "favours", items.placed(items.identify(library, pick(image, *corner)), *corner)


def grid(image):
    """Coin en haut à gauche de la grille, trouvée par les traits entre ses cases, ou None."""
    cv2, np, _ = load()
    scale = HEIGHT / len(image)
    # Le vert : un trait est brun, les fonds de case sont noirs, bleus ou rouges.
    green = image[:round((TOP + ROWS * STEP + 30) / scale), :, 1]
    green = cv2.resize(green, None, fx=scale, fy=scale, interpolation=cv2.INTER_AREA if scale < 1 else cv2.INTER_CUBIC)
    green = green.astype(np.int16)

    def lines(light, starts, count, across):
        """Pour chaque départ possible, part des bords de case où se voit un trait. across : les cases, de l'autre côté."""
        contrast = np.full(light.shape, -255, np.int16)
        contrast[:, 4:-4] = light[:, 4:-4] - np.maximum(light[:, :-8], light[:, 8:])
        sharp = np.stack([np.median(contrast[round(a) + 8:round(a + STEP) - 8], axis=0) for a in across])
        # Un trait fait un ou deux points de large, et la grille n'est pas au point près. À égalité, les traits les plus nets.
        near = np.maximum(sharp, np.maximum(np.roll(sharp, 1, axis=1), np.roll(sharp, -1, axis=1)))
        seen = (near > LINE).mean(axis=0) + np.clip(sharp, 0, 50).mean(axis=0) / 1000
        places = np.round(starts[:, None] + STEP * np.arange(-1, count + 2)).astype(int)
        shown = np.where((places >= 0) & (places < len(seen)), seen[np.clip(places, 0, len(seen) - 1)], 0)
        return shown[:, 1:-1].mean(axis=1) - shown[:, [0, -1]].mean(axis=1)  # ni avant ni après : la grille serait décalée

    lefts = np.arange(LEFT, green.shape[1] - COLUMNS * STEP - 5)
    if not len(lefts):
        return None
    shares = lines(green, lefts, COLUMNS, TOP + STEP * np.arange(ROWS))
    if shares.max() < SEEN:
        return None
    tops, found = np.arange(TOP - DRIFT, TOP + DRIFT + 1), []
    # Le trait de gauche se voit mal : les traits horizontaux disent si la grille commence une case plus tôt ou plus tard.
    for left in lefts[shares.argmax()] + np.round(STEP * np.arange(-1, 2)):
        if 0 <= left < green.shape[1] - COLUMNS * STEP:
            heights = lines(green.T, tops, ROWS, left + STEP * np.arange(COLUMNS))
            found.append((heights.max(), int(left), int(tops[heights.argmax()])))
    share, left, top = max(found)
    return (left, top) if share >= SEEN else None


def pick(image, left, top):
    """Cases occupées, avec leur quantité."""
    _, np, _ = load()
    scale, piles = len(image) / HEIGHT, []
    size = round(STEP * scale)
    with engine() as api:
        api.SetVariable("tessedit_char_whitelist", "0123456789")
        for slot in range(COLUMNS * ROWS):
            row, column = divmod(slot, COLUMNS)
            x, y = round((left + column * STEP) * scale), round((top + row * STEP) * scale)
            cell = image[y:y + size, x:x + size]
            inner = cell[size // 12:-size // 12, size // 12:-size // 12].astype(np.int16)
            if (inner.max(axis=2) - inner.min(axis=2) > TINT).mean() > FILLED:  # une case vide est grise
                count = inventory.digits(cell)
                piles.append(inventory.Pile(slot, bare(inventory.clean(cell, count)), inventory.number(api, count) if count else 0))
    return piles


def bare(icon):
    """Icône sans le cadre doré qui entoure un objet mis de côté."""
    _, np, _ = load()
    sides = [side[:FRAME, FRAME:-FRAME].astype(np.int16) for side in (icon, icon[::-1], icon.swapaxes(0, 1), icon[:, ::-1].swapaxes(0, 1))]
    if min(np.median(side[..., 2] - side[..., 0], axis=1).max() for side in sides) < GOLD:
        return icon
    plain = np.empty_like(icon)
    plain[:] = np.median(icon[FRAME:FRAME + 3, FRAME:-FRAME], axis=(0, 1))
    plain[FRAME:-FRAME, FRAME:-FRAME] = icon[FRAME:-FRAME, FRAME:-FRAME]
    return plain


def tags(cells):
    """(titre, étiquettes) d'un Ritual : la valeur de chaque objet, « ? » sur une pile pas reconnue, et la plus chère."""
    title, shown = rewards.tags(cells)
    return title, shown + [(cell.place, "?") for cell in cells if not cell.place.name]
