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
WHITES = .4, .5, .6, .7, .8, .9
ONE = .09          # largeur maximale d'un « 1 », en part de la case : les autres chiffres sont plus larges
HOLE = 100         # surface minimale du vide d'un « 9 », en points de cette taille commune
SIDE = 64          # taille d'une icône apprise
SHIFT = 2          # décalage toléré, en points d'icône
BLUE, RED = "blue", "red"  # fonds d'une case occupée
STEP, MARGIN = 70, 12  # grille ramenée à cette taille de case, et ce qui l'entoure, pour y chercher les traits
LINE, RULED = 4, .2    # contraste d'un trait, et part des traits à voir : .78 au moins sur un vrai sac plein, .36 si des objets de 2 x 4 le remplissent, .10 au plus sans sac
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


# Les fonds se reconnaissent à l'écart entre leurs couleurs : il reste le même quand l'interface du jeu est plus sombre.
def red(cell):
    """Vrai si la case montre un fond rouge : équipement que le personnage ne peut pas porter, ou objet non identifié.

    Un grand objet en cache le bas : ce fond se cherche dans toute la case. Il est uni, au contraire d'un décor rouge.
    """
    _, np, _ = load()
    b, g, r = np.moveaxis(cell.astype(np.int16), 2, 0)
    other = np.maximum(b, g)
    found = cell[(r - other > 30) & (r < 110) & (r > 2.5 * other) & (abs(b - g) < 10)].astype(np.int16)
    return len(found) > 0 and (abs(found - np.median(found, axis=0)).max(axis=1) <= 4).sum() > .1 * r.size


def blue(cell):
    """Vrai si la case montre le fond bleu d'un objet. Une lueur peut en teinter le bas : le chercher dans toute la case."""
    _, np, _ = load()
    b, g, r = np.moveaxis(cell.astype(np.int16), 2, 0)
    other = np.maximum(g, r)
    return ((b - other > 12) & (b < 110) & (b > 1.45 * other)).mean() > .23  # vu : .28 au moins sous une pile, .18 au plus sous une manche d'armure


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
    return result if familiar >= 0.7 * len(result) and ruled(image) else None


def ruled(image):
    """Vrai si les traits entre les cases se voient : un décor sombre ressemble à des cases vides."""
    cv2, np, _ = load()
    height, width = image.shape[:2]
    size = CELL * height
    left, top, edge = width - RIGHT * height, TOP * height, MARGIN * size / STEP
    grid = image[round(top - edge):round(top + ROWS * size + edge), round(left - edge):round(left + COLUMNS * size + edge)].max(axis=2)
    grid = cv2.resize(grid, (COLUMNS * STEP + 2 * MARGIN, ROWS * STEP + 2 * MARGIN),
                      interpolation=cv2.INTER_AREA if size > STEP else cv2.INTER_CUBIC).astype(np.int16)
    seen = []
    for view, lines, across in ((grid, COLUMNS, ROWS), (grid.T, ROWS, COLUMNS)):
        contrast = view[MARGIN:-MARGIN, 4:-4] - np.maximum(view[MARGIN:-MARGIN, :-8], view[MARGIN:-MARGIN, 8:])
        sharp = np.median(contrast.reshape(across, STEP, -1)[:, 8:-8], axis=1)  # un trait par case : un objet en cache certains
        for line in range(1, lines):
            x = MARGIN + line * STEP - 4
            seen.append(sharp[:, x - 4:x + 5].max(axis=1) > LINE)  # la grille n'est pas au point près
    return np.concatenate(seen).mean() > RULED


class Shape(NamedTuple):
    """Forme claire vue dans le coin d'une case. Places et tailles en part de la case."""
    left: float
    right: float
    top: float
    height: float
    tone: float     # lumière typique : un chiffre est blanc partout, un reflet se dégrade
    bright: float   # lumière de ses points les plus clairs
    outlined: bool  # entourée de noir de tous côtés
    mask: object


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
    dark, shapes = cv2.erode(light, np.ones((9, 9), np.uint8)), []
    for white in WHITES:
        _, labels, boxes, _ = cv2.connectedComponentsWithStats((light > white * light.max()).astype(np.uint8),
                                                               connectivity=4)
        for label, (x, y, w, h, _) in enumerate(boxes / LARGE):
            if label and .15 <= h <= .26 and .02 <= w <= .5 and .05 <= y <= .18:
                shape = (labels == label).astype(np.uint8)
                around = cv2.dilate(shape, np.ones((3, 3), np.uint8)) > shape
                typical, tone = np.percentile(light[shape > 0], (50, 80))
                outlined = (dark[around] < .45 * tone).mean()
                if tone > .72 * light.max() and outlined > .7:
                    shape = detached(shape, x, y, h)
                    w = np.flatnonzero(shape.any(axis=0))[-1] / LARGE + 1 / LARGE - x
                    shapes.append(Shape(x, x + w, y, h, typical, tone, outlined > .88 and w <= .2, light * shape))
    chain = best(alike([shape for shape in shapes if shape.outlined]))
    if not chain:
        return [[]] if any(.2 < shape.left < .32 and shape.outlined for shape in shapes) else []
    # Une autre forme claire dépasse à droite du dernier chiffre : il en manque peut-être un, pâle ou collé.
    end = middle(chain[-1], "right")
    after = [shape for shape in shapes if middle(chain[-1], "left") - .03 < shape.left <= end + .06 < shape.right
             and digit(chain[0], [shape]) and shape.bright > .9 * middle(chain[0], "bright")]
    return [[shape.mask for shape in group] for group in chain] + [[]] * bool(after)


def detached(shape, x, y, h):
    """Ce « 1 » sans le bout clair de l'objet qui le touche à droite, bien moins haut qu'un chiffre. Sinon, la forme telle quelle."""
    _, np, _ = load()
    left, top, height = (round(side * LARGE) for side in (x, y, h))
    body = shape[top:top + height]
    stem = np.flatnonzero(body[:, left:left + round(ONE * LARGE)].sum(axis=0) > .9 * height)  # aucun autre chiffre n'a de trait si haut à gauche
    if not len(stem):
        return shape
    end = left + stem[-1] + 1
    rows = np.flatnonzero(body[:, end + 2:].any(axis=1))
    if np.flatnonzero(body.any(axis=0))[-1] < end + .04 * LARGE or rows[-1] - rows[0] >= .7 * height:
        return shape
    alone = shape.copy()
    alone[:, end:] = 0
    return alone


def alike(shapes):
    """Réunir les vues d'une même forme : ses bords bougent peu d'un seuil de blanc au suivant."""
    # Un reflet collé à gauche d'un « 1 » le fait ressembler à un « 4 », et s'amincit d'un seuil à l'autre jusqu'à
    # disparaître : ne garder que les vues sans lui. Le bord droit d'un « 3 », lui, s'en détache d'un coup, et un « 9 » a une boucle.
    hidden = []
    for one in (shape for shape in shapes if shape.right - shape.left <= ONE):
        wide = [shape for shape in shapes if shape.right - shape.left > ONE and abs(shape.right - one.right) <= .02]
        if wide and one.right - one.left > .57 * min(shape.right - shape.left for shape in wide) and not any(map(looped, wide)):
            hidden += wide
    groups = []
    for shape in shapes:
        if any(shape is other for other in hidden):
            continue
        near = [group for group in groups if abs(group[-1].left - shape.left) <= .02 and abs(group[-1].right - shape.right) <= .02]
        if near:
            near[0].append(shape)
        else:
            groups.append([shape])
    return groups


def looped(shape):
    """Vrai si cette forme entoure un vide, comme un « 9 »."""
    cv2, np, _ = load()
    _, _, boxes, _ = cv2.connectedComponentsWithStats((cv2.copyMakeBorder(shape.mask, *[1] * 4, cv2.BORDER_CONSTANT, value=0) == 0).astype(np.uint8), connectivity=4)
    return boxes[2:, cv2.CC_STAT_AREA].max(initial=0) > HOLE  # 0 est la forme, 1 le fond


def middle(group, value):
    return float(load()[1].median([getattr(shape, value) for shape in group]))


def follows(group, other):
    """Vrai si other est à la place du chiffre qui suit group."""
    return -.02 <= middle(other, "left") - middle(group, "right") <= .06


def digit(first, group):
    """Vrai si group peut suivre le chiffre first dans une quantité : aussi blanc, et à la même hauteur."""
    narrow = first[0].right - first[0].left <= ONE  # un « 1 » : aucun chiffre ne commence plus bas
    return (middle(group, "tone") > .83 * middle(first, "tone")
            and middle(group, "top") - middle(first, "top") < (.015 if narrow else .035))


def best(groups):
    """Suite de chiffres vue aux seuils les plus nombreux.

    Un « 0 » coupé en deux par un seuil trop haut, ou deux chiffres collés par un seuil trop bas, se voient moins souvent.
    """
    groups = sorted(groups, key=lambda group: middle(group, "left"))

    def extend(chain):
        longer = [extend(chain + [group]) for group in groups if follows(chain[-1], group) and digit(chain[0], group)
                  and middle(group, "left") > middle(chain[-1], "left")]
        return max([chain, *longer], key=weight)

    def weight(chain):
        return sum(map(len, chain)) - len(chain), len(chain)  # à égalité, le nombre le plus long
    return max((extend([group]) for group in groups if .08 <= middle(group, "left") <= .2), key=weight, default=[])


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
