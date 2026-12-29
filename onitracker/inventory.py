"""Lire les piles de l'inventaire ouvert dans une image de la fenêtre du jeu."""

from collections import Counter
from typing import NamedTuple

from . import game
from .ocr import ReadError, engine, load

COLUMNS, ROWS = 12, 5
BLACK = 8          # au plus, dans une bande noire
SMALLEST = 900     # hauteur du jeu sous laquelle les quantités sont trop fines pour être sûres
# Place de la grille, en part de la hauteur du jeu. Le panneau est collé au bord droit.
RIGHT, TOP, CELL = 0.6014, 0.5465, 0.04883
LARGE = 280        # taille commune où chercher les chiffres, quelle que soit la définition
WHITES = .4, .5, .6, .7, .8
WHITEST = .9       # seulement pour détacher un « 1 » d'un reflet de l'icône
ONE = .09          # largeur maximale d'un « 1 », en part de la case : les autres chiffres sont plus larges
SIDE = 64          # taille d'une icône apprise
SHIFT = 2          # décalage toléré, en points d'icône
BLUE, RED = "blue", "red"  # fonds d'une case occupée
SAME = 21          # écart maximal entre deux vues d'une même icône


class Pile(NamedTuple):
    slot: int              # 0 en haut à gauche, puis ligne par ligne
    icon: object           # image SIDE x SIDE, quantité effacée ; en PNG dans un relevé
    count: int | None      # None : quantité vue mais illisible ; 0 : aucune quantité affichée
    name: str | None = None  # nom trouvé parmi les icônes du jeu
    item: int | None = None  # sans nom : objet déjà vu, ou numéro négatif commun aux piles d'un même objet nouveau


def panel(image):
    """Partie de la fenêtre où se trouve la grille."""
    height, width = image.shape[:2]
    left, top = round(width - RIGHT * height), round(TOP * height)
    return image[top:top + round(ROWS * CELL * height) + 1, left:]


def frame(image):
    """Place du jeu dans l'image, sans les bandes noires : au-delà du 21:9, il n'occupe que le milieu de sa fenêtre."""
    _, np, _ = load()
    places = []
    for view in (image[::8], image[:, ::8].swapaxes(0, 1)):
        # Un compteur d'images par seconde affiché dans une bande n'en fait pas un morceau du jeu.
        lit = np.flatnonzero((view.max(axis=2) > BLACK).mean(axis=0) > .03)
        size = view.shape[1]
        band = min(lit[0], size - 1 - lit[-1]) if len(lit) else 0
        places.append((int(band), int(size - 2 * band)) if band > .02 * size else (0, size))
    (x, width), (y, height) = places
    return x, y, width, height


def red(cell):
    """Vrai si la case montre un fond rouge : équipement que le personnage ne peut pas porter, ou objet non identifié.

    Un grand objet en cache le bas : ce fond se cherche dans toute la case. Il est uni, au contraire d'un décor rouge.
    """
    _, np, _ = load()
    b, g, r = np.moveaxis(cell.astype(np.int16), 2, 0)
    found = cell[(r > 60) & (r < 110) & (r > 2.5 * np.maximum(b, g)) & (abs(b - g) < 10)].astype(np.int16)
    return len(found) > 0 and (abs(found - np.median(found, axis=0)).max(axis=1) <= 4).sum() > .1 * r.size


def blue(cell):
    """Vrai si la case montre le fond bleu d'un objet. Une lueur peut en teinter le bas : le chercher dans toute la case."""
    _, np, _ = load()
    b, g, r = np.moveaxis(cell.astype(np.int16), 2, 0)
    return ((b > 40) & (b < 110) & (b > 1.45 * np.maximum(g, r))).mean() > .23  # vu : .28 au moins sous une pile, .18 au plus sous une manche d'armure


def cells(image):
    """Découper les 60 cases : (numéro, image, fond si elle est occupée). None si l'inventaire n'est pas ouvert."""
    _, np, _ = load()
    height, width = image.shape[:2]
    size, result, familiar = CELL * height, [], 0
    for slot in range(COLUMNS * ROWS):
        row, column = divmod(slot, COLUMNS)
        x, y = round(width - RIGHT * height + column * size), round(TOP * height + row * size)
        cell = image[y:y + round(size), x:x + round(size)]
        # Bas de la case : gris foncé si elle est vide.
        edge = np.median(cell[-round(size * .12):-round(size * .05), round(size * .06):-round(size * .06)]
                         .reshape(-1, 3), axis=0)
        back = BLUE if blue(cell) else RED if red(cell) else None
        familiar += back is not None or edge.max() < 60 and edge.max() - edge.min() < 20
        result.append((slot, cell, back))
    return result if familiar >= 0.7 * len(result) else None


def digits(cell):
    """Chiffres de la quantité, en haut à gauche : blancs, entourés de noir.

    Renvoie une liste par chiffre, avec ses masques selon le seuil de blanc, dans un coin agrandi à une taille commune.
    Un seul seuil ne suffit pas : plus l'image est petite, plus les traits fins sont gris. Un chiffre deviné mais mal
    détouré, ou collé au suivant, donne une liste vide, pour ne pas lire une quantité tronquée.
    """
    cv2, np, _ = load()
    corner = cell[:round(len(cell) * .4), :round(len(cell) * .8)]
    light = cv2.resize(corner, None, fx=LARGE / len(cell), fy=LARGE / len(cell),
                       interpolation=cv2.INTER_CUBIC).min(axis=2)
    dark, found, stuck = cv2.erode(light, np.ones((9, 9), np.uint8)), [], []
    for white in (*WHITES, WHITEST):
        _, labels, boxes, _ = cv2.connectedComponentsWithStats((light > white * light.max()).astype(np.uint8),
                                                               connectivity=4)
        for label, (x, y, w, h, _) in enumerate(boxes / LARGE):
            if label and .15 <= h <= .26 and .02 <= w <= .5 and .05 <= y <= .14:
                shape = (labels == label).astype(np.uint8)
                around = cv2.dilate(shape, np.ones((3, 3), np.uint8)) > shape
                tone = np.percentile(light[shape > 0], 80)
                outlined = (dark[around] < .45 * tone).mean()
                if tone > .72 * light.max() and outlined > .7 and (white < WHITEST or w <= ONE):
                    if w > .22:
                        stuck.append((x, y, h))
                    else:
                        found.append((x, w, light * shape, outlined > .88 and w <= .2, y, h))
    result, right = [], 0
    while True:
        # Aucun chiffre ne commence plus bas qu'un « 1 » : ce qui le suit plus bas est un reflet de l'icône.
        near = [digit for digit in found if (-.02 <= digit[0] - right <= .06 and digit[4] < lowest if right
                                             else .08 <= digit[0] <= .2)]
        sure = [digit for digit in near if digit[3]]
        if not sure:
            # Un premier chiffre manqué laisse le second seul à sa place habituelle.
            alone = not result and any(.2 < digit[0] < .32 and digit[3] for digit in found)
            joined = result and sum(-.02 <= x - right <= .06 and abs(y - top) <= .02 and abs(h - high) <= .03
                                    for x, y, h in stuck) > 1
            return result + [[]] if result and near or alone or joined else result
        # Un « 0 » coupé en deux par un seuil trop haut ressemble à deux « 1 » : ne garder que les formes entières.
        whole = [digit for digit in sure if digit[1] > .5 * max(other[1] for other in sure)]
        # Un reflet collé à gauche d'un « 1 » le fait ressembler à un « 4 » : ne garder que les formes sans lui.
        end = max(digit[0] + digit[1] for digit in whole)
        whole = [digit for digit in whole if digit[1] <= ONE and digit[0] + digit[1] > end - .02] or whole
        result.append([digit[2] for digit in whole])
        right, top, high = (float(np.median(sizes)) for sizes in zip(*((d[0] + d[1], d[4], d[5]) for d in whole)))
        lowest = top + .015 if whole[0][1] <= ONE else 1


def read(image):
    """Objets visibles, avec ou sans quantité affichée. None si l'inventaire est fermé."""
    grid = cells(image)
    if grid is None:
        return None
    if len(image) < SMALLEST:
        raise ReadError(f"définition trop petite pour lire les quantités, il faut au moins {SMALLEST} pixels de haut")
    piles = []
    with engine() as api:
        api.SetVariable("tessedit_char_whitelist", "0123456789")
        for slot, cell, back in grid:
            if back:
                count = digits(cell) if back == BLUE else []  # sur fond rouge, aucun objet n'affiche de quantité
                piles.append(Pile(slot, clean(cell, count), number(api, count) if count else 0))
    return piles


def gold(image):
    """Or affiché sous l'inventaire ouvert, ou None s'il n'est pas lisible."""
    cv2, np, tesserocr = load()
    height, width = image.shape[:2]
    right, top, wide, high = (round(share * height) for share in game.played.GOLD)
    light = image[top:top + high, width - right:width - right + wide].max(axis=2)
    light = cv2.resize(light, None, fx=36 / high, fy=36 / high, interpolation=cv2.INTER_CUBIC)
    white, found = np.percentile(light, 98), set()
    if light[:, :8].max() > .5 * white:  # un nombre plus long que la place prévue serait tronqué
        return None
    with engine() as api:
        api.SetVariable("tessedit_char_whitelist", "0123456789")
        api.SetPageSegMode(tesserocr.PSM.SINGLE_LINE)
        for low, high in ((.5, .8), (.6, .7)):  # comme pour l'XP, les deux lectures doivent concorder
            ink = np.interp(light, (low * white, high * white), (255, 0)).astype(np.uint8)
            ink = cv2.copyMakeBorder(ink, 12, 12, 12, 12, cv2.BORDER_CONSTANT, value=255)
            api.SetImageBytes(ink.tobytes(), ink.shape[1], ink.shape[0], 1, ink.shape[1])
            api.SetSourceResolution(150)
            found.add("".join(api.GetUTF8Text().split()))
    return int(found.pop()) if len(found) == 1 and "" not in found else None


def number(api, count):
    """Lire chaque chiffre sous toutes ses formes. Il est retenu si elles s'accordent nettement."""
    cv2, _, tesserocr = load()
    api.SetPageSegMode(tesserocr.PSM.SINGLE_CHAR)
    result = ""
    for shapes in count:
        votes = Counter()
        inks = [255 - shape[y:y + h, x:x + w] for shape in shapes for x, y, w, h in [cv2.boundingRect(shape)]]
        for zoom, margin in ((120, 24), (160, 10), (120, 10), (140, 24), (160, 24)):
            for ink in inks:
                large = cv2.resize(ink, None, fx=zoom / LARGE, fy=zoom / LARGE, interpolation=cv2.INTER_AREA)
                large = cv2.copyMakeBorder(large, *[margin] * 4, cv2.BORDER_CONSTANT, value=255)
                api.SetImageBytes(large.tobytes(), large.shape[1], large.shape[0], 1, large.shape[1])
                api.SetSourceResolution(150)
                votes[api.GetUTF8Text().strip()] += 1
            if len(votes) == 1 and "" not in votes and votes.total() >= 4:
                break  # déjà unanime
        del votes[""]
        if not votes or votes.most_common(1)[0][1] < max(2, .75 * votes.total()):
            return None
        result += votes.most_common(1)[0][0]
    return int(result) or None


def clean(cell, count):
    """Icône sans sa quantité, à une taille commune."""
    cv2, np, _ = load()
    size, hole = len(cell), np.zeros(cell.shape[:2], np.uint8)
    corner = hole[:round(size * .4), :round(size * .8)]
    for shape in (shape for shapes in count for shape in shapes):
        mask = cv2.dilate((shape > 0).astype(np.uint8), np.ones((17, 17), np.uint8)).astype(np.float32)
        corner |= (cv2.resize(mask, corner.shape[::-1], interpolation=cv2.INTER_AREA) > .2).astype(np.uint8)
    return cv2.resize(cv2.inpaint(cell, hole, 3, cv2.INPAINT_TELEA), (SIDE, SIDE),
                      interpolation=cv2.INTER_AREA if size > SIDE else cv2.INTER_CUBIC)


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
