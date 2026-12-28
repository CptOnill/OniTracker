"""Lire les piles de l'inventaire ouvert dans une image de la fenêtre du jeu."""

from typing import NamedTuple

from .ocr import engine, load

COLUMNS, ROWS = 12, 5
# Place de la grille, en part de la hauteur du jeu. Le panneau est collé au bord droit.
RIGHT, TOP, CELL = 0.6014, 0.5465, 0.04883
SIDE = 64          # taille d'une icône apprise
SHIFT = 2          # décalage toléré, en points d'icône
SAME = 21          # écart maximal entre deux vues d'une même icône


class Pile(NamedTuple):
    slot: int              # 0 en haut à gauche, puis ligne par ligne
    icon: object           # image SIDE x SIDE, quantité effacée
    count: int | None      # None : quantité vue mais illisible
    name: str | None = None  # nom trouvé parmi les icônes du jeu
    item: int | None = None  # sans nom : objet déjà vu, ou numéro négatif commun aux piles d'un même objet nouveau


def panel(image):
    """Partie de la fenêtre où se trouve la grille."""
    height, width = image.shape[:2]
    left, top = round(width - RIGHT * height), round(TOP * height)
    return image[top:top + round(ROWS * CELL * height) + 1, left:]


def cells(image):
    """Découper les 60 cases, ou None si l'inventaire n'est pas ouvert."""
    _, np, _ = load()
    height, width = image.shape[:2]
    size, result, familiar = CELL * height, [], 0
    for slot in range(COLUMNS * ROWS):
        row, column = divmod(slot, COLUMNS)
        x, y = round(width - RIGHT * height + column * size), round(TOP * height + row * size)
        cell = image[y:y + round(size), x:x + round(size)]
        # Bas de la case, presque jamais couvert par l'objet : bleu si occupée, gris foncé si vide.
        edge = np.median(cell[-round(size * .12):-round(size * .05), round(size * .06):-round(size * .06)]
                         .reshape(-1, 3), axis=0)
        blue = edge[0] > 1.8 * max(edge[1], edge[2], 1)
        familiar += blue or edge.max() < 60 and edge.max() - edge.min() < 20
        result.append((slot, cell, blue))
    return result if familiar >= 0.7 * len(result) else None


def digits(cell):
    """Chiffres de la quantité, en haut à gauche : blancs, entourés de noir. Renvoie leur masque ou None."""
    cv2, np, _ = load()
    size = len(cell)
    corner = cell[:round(size * .32), :round(size * .75)].min(axis=2)
    white = (corner > .8 * corner.max()).astype(np.uint8)
    _, labels, boxes, _ = cv2.connectedComponentsWithStats(white, connectivity=4)
    mask, right = np.zeros_like(white), 0
    for label in np.argsort(boxes[:, 0]):
        x, y, w, h, _ = boxes[label]
        if label and .16 <= h / size <= .26 and w <= .2 * size and .06 <= y / size <= .13 \
                and x - right <= (.05 if right else .2) * size:
            shape = (labels == label).astype(np.uint8)
            around = cv2.dilate(shape, np.ones((3, 3), np.uint8)) > shape
            if (corner[around] < .6 * corner.max()).mean() > .72:
                mask, right = mask | shape, x + w
            elif right:  # sans doute un chiffre mal détouré : ne pas lire une quantité tronquée
                return np.zeros_like(white)
    return mask if right else None


def read(image):
    """Piles visibles : tous les objets qui portent une quantité. None si l'inventaire est fermé."""
    grid = cells(image)
    if grid is None:
        return None
    piles = []
    with engine() as api:
        api.SetVariable("tessedit_char_whitelist", "0123456789")
        for slot, cell, occupied in grid:
            mask = digits(cell) if occupied else None
            if mask is not None:
                piles.append(Pile(slot, clean(cell, mask), number(api, cell, mask)))
    return piles


def number(api, cell, mask):
    """Lire chaque chiffre à plusieurs tailles. Une lecture vide est permise, un désaccord ne l'est pas."""
    cv2, np, tesserocr = load()
    light = cell[:mask.shape[0], :mask.shape[1]].min(axis=2)
    _, labels, boxes, _ = cv2.connectedComponentsWithStats(mask, connectivity=4)
    api.SetPageSegMode(tesserocr.PSM.SINGLE_CHAR)
    count = ""
    for label in np.argsort(boxes[1:, 0]) + 1:
        x, y, w, h, _ = boxes[label]
        ink = 255 - (light * (labels == label))[y:y + h, x:x + w].astype(np.uint8)
        found = []
        for zoom, margin in ((120, 10), (120, 24), (140, 24), (160, 10), (160, 24)):
            large = cv2.resize(ink, None, fx=zoom / len(cell), fy=zoom / len(cell), interpolation=cv2.INTER_CUBIC)
            large = cv2.copyMakeBorder(large, *[margin] * 4, cv2.BORDER_CONSTANT, value=255)
            api.SetImageBytes(large.tobytes(), large.shape[1], large.shape[0], 1, large.shape[1])
            api.SetSourceResolution(150)
            found.append(api.GetUTF8Text().strip())
        found = [text for text in found if text]
        if len(found) < 2 or len(set(found)) > 1:
            return None
        count += found[0]
    return int(count or 0) or None


def clean(cell, mask):
    """Icône sans sa quantité, à une taille commune."""
    cv2, np, _ = load()
    hole = np.zeros(cell.shape[:2], np.uint8)
    hole[:mask.shape[0], :mask.shape[1]] = cv2.dilate(mask, np.ones((5, 5), np.uint8))
    return cv2.resize(cv2.inpaint(cell, hole, 3, cv2.INPAINT_TELEA), (SIDE, SIDE), interpolation=cv2.INTER_AREA)


def difference(one, other):
    """Écart entre deux icônes dans leur zone la moins ressemblante : un « II » ne vaut pas un « III »."""
    cv2, np, _ = load()
    one, other = (cv2.blur(icon, (3, 3)).astype(np.int16) for icon in (one, other))
    inner, best = slice(SHIFT, SIDE - SHIFT), 255.0
    for dy in range(-SHIFT, SHIFT + 1):
        for dx in range(-SHIFT, SHIFT + 1):
            moved = other[SHIFT + dy:SIDE - SHIFT + dy, SHIFT + dx:SIDE - SHIFT + dx]
            gap = np.abs(one[inner, inner] - moved).mean(axis=2).astype(np.float32)
            gap[:26, :38] = 0  # la quantité change, et ce qu'elle cachait est inventé
            best = min(best, float(cv2.blur(gap, (9, 9))[4:-4, 4:-4].max()))
    return best


def recognize(piles, known):
    """Retrouver chaque pile sans nom parmi les icônes déjà vues {objet: PNG} ; numéroter les nouvelles en négatif."""
    known, result = {item: decode(data) for item, data in known.items()}, []
    for pile in piles:
        if pile.name:
            result.append(pile)
            continue
        close = sorted(known, key=lambda item: overview(pile.icon, known[item]))[:4]
        gap, item = min(((difference(pile.icon, known[item]), item) for item in close), default=(SAME, None))
        if gap >= SAME:
            item = -1 - len(result)
            known[item] = pile.icon
        result.append(pile._replace(item=item))
    return result


def overview(one, other):
    """Écart rapide, sur des vignettes de 8 x 8, pour ne comparer de près que les plus proches."""
    cv2, np, _ = load()
    one, other = (cv2.resize(icon, (8, 8), interpolation=cv2.INTER_AREA).astype(np.int16) for icon in (one, other))
    gap = np.abs(one - other).mean(axis=2)
    gap[:3, :5] = 0
    return gap.mean()


def encode(icon):
    return load()[0].imencode(".png", icon)[1].tobytes()


def decode(data):
    cv2, np, _ = load()
    return cv2.imdecode(np.frombuffer(data, np.uint8), cv2.IMREAD_COLOR)
