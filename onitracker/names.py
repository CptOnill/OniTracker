"""Nommer les objets d'après les icônes du jeu, téléchargées une seule fois et gardées sur son PC."""

import re
import urllib.request
import zipfile
from functools import cache, lru_cache
from http.client import HTTPException
from multiprocessing.pool import ThreadPool
from threading import Lock

from . import game, numerals
from .inventory import SIDE
from .ocr import load

TONE = .7                    # la capture est plus claire que l'icône d'origine
RAW = 105                    # côté d'une case dans les icônes de RePoE ; la suite est du vide, qui les décalerait
LIKE, ALONE = .65, .76       # ressemblance minimale avec une quantité affichée ; sans elle, l'équipement peut tromper
CLEAR = .8                   # écart maximal avec l'icône, rapporté à celui de la suivante
SHADE = .88                  # même écart, une fois la couleur comparée aussi
writing = Lock()             # changer deux fois de jeu pendant le téléchargement en lance un second, vers le même fichier


def entries():
    """Lignes de noms.txt, que refait outils/objets.py."""
    return table(game.file("noms.txt"))


def uniques():
    """Uniques reconnus : (nom, adresse de l'icône), sans nom si leur objet de base a la même. Voir items.py."""
    return [("" if doubt else name, url) for name, url, *doubt in table(game.file("uniques.txt"))]


@cache
def table(path):
    if not path.exists():  # ce jeu n'en a pas besoin
        return []
    return [line.split("\t") for line in path.read_text(encoding="utf-8").splitlines()]


def catalog():
    """Objets connus de cette version d'OniTracker : (nom, adresse de l'icône)."""
    return [(name, url) for name, url, *_ in entries()]


def single():
    """Objets comptés à l'unité, car le jeu n'affiche pas leur quantité : {adresse de l'icône: (colonnes, lignes)}."""
    return {url: tuple(map(int, size[0].split("x"))) for _, url, *size in entries() if size}


def fetch(url):
    """Contenu d'une icône, ou None si elle n'a pas pu être reçue."""
    request = urllib.request.Request(url, headers={"User-Agent": "OniTracker"})
    try:
        with urllib.request.urlopen(request, timeout=20) as answer:
            return answer.read()
    except (OSError, HTTPException):
        return None


def missing(path):
    """Icônes du catalogue absentes du PC : toutes au premier lancement, les nouvelles après une mise à jour."""
    wanted = {url for _, url in catalog() + uniques()}
    if path.exists():
        with zipfile.ZipFile(path) as archive:
            wanted -= set(archive.namelist())
    return sorted(wanted)


def download(path, urls):
    """Ajouter ces icônes à celles du PC. Renvoie le nombre d'icônes non reçues."""
    with writing:
        return add(path, urls)


def add(path, urls):
    icons = {}
    if path.exists():
        with zipfile.ZipFile(path) as archive:
            icons = {url: archive.read(url) for url in archive.namelist()}
    with ThreadPool(4) as pool:  # contrairement à ThreadPoolExecutor, ne retient pas OniTracker à la fermeture
        received = {url: image for url, image in zip(urls, pool.map(fetch, urls)) if image}
    if received:
        fresh = path.with_suffix(".tmp")
        with zipfile.ZipFile(fresh, "w") as archive:
            for url, image in (icons | received).items():
                archive.writestr(url, image)
        fresh.replace(path)
    return len(urls) - len(received)


def art(path, name):
    """Icône du jeu (PNG) de l'objet qui porte ce nom, ou None."""
    url = next((url for known, url in catalog() + uniques() if name in (known, plain(known))), None)
    if url and path.exists():
        with zipfile.ZipFile(path) as archive:
            return archive.read(url) if url in archive.namelist() else None


def numeral(name):
    """Chiffre que le jeu ajoute sur l'icône quand plusieurs versions ou niveaux d'un objet la partagent, sinon rien."""
    level = re.search(r" \(Level (\d+)\)$", name)
    if level:
        return next((text for text, value in numerals.LEVELS.items() if value == int(level[1])), "")
    urls = dict(catalog())
    for bars, prefix in game.played.TIERS.items():
        if prefix and name.startswith(prefix) and name in urls and urls[name] == urls.get(name.removeprefix(prefix)):
            return "I" * bars
    return ""


def plain(name):
    """Nom sans son niveau, que l'icône téléchargée ne montre pas."""
    return re.sub(r" \(Level \d+\)$", "", name)


@lru_cache(maxsize=1)
def library(path, _):
    """Icônes du PC, prêtes à comparer : ({adresse: ses noms}, [(taille, fonction qui trouve)]).

    Gardées d'un relevé à l'autre tant que le fichier, daté par le second paramètre, ne change pas.
    """
    cv2, np, _ = load()
    shared, alone, sizes = {}, single(), {}
    with zipfile.ZipFile(path) as archive:
        present = set(archive.namelist())
        for name, url in catalog():
            if url in present:
                shared.setdefault(url, set()).add(plain(name))
        for url in shared:
            columns, rows = size = alone.get(url, (1, 1))
            icon = cv2.imdecode(np.frombuffer(archive.read(url), np.uint8), cv2.IMREAD_UNCHANGED)[:rows * RAW, :columns * RAW]
            icon = cv2.resize(icon, (columns * SIDE, rows * SIDE), interpolation=cv2.INTER_AREA)
            sizes.setdefault(size, {})[url] = icon
    # Un grand objet se cherche en entier, avant ses cases une par une.
    return shared, [(size, matcher(sizes[size], alone)) for size in sorted(sizes, reverse=True)]


def identify(path, piles, level=numerals.level):
    """Donner aux objets de l'inventaire le nom de leur icône. Une pile douteuse reste sans nom.

    level : fonction qui lit le niveau écrit sur une icône.

    Sans quantité affichée, ou avec une quantité illisible sur une image qui ne ressemble à aucune icône, seuls les objets
    comptés à l'unité sont gardés : le reste est de l'équipement.
    """
    if not path.exists():
        return [pile for pile in piles if pile.count != 0]
    _, np, _ = load()
    alone, known = single(), {name for name, _ in catalog()}
    shared, finders = library(path, path.stat().st_mtime_ns)
    left, named = {pile.slot: pile for pile in piles}, []
    for size, find in finders:
        for slot in sorted(left):
            slots = [slot + 12 * row + column for row in range(size[1]) for column in range(size[0])]
            if slot % 12 + size[0] > 12 or any(s not in left or size != (1, 1) and left[s].count for s in slots):
                continue
            pile = left[slot]
            icon = np.vstack([np.hstack([left[s].icon for s in slots[start:start + size[0]]])
                              for start in range(0, len(slots), size[0])])
            url, likeness, clear = find(icon)
            name = choose(shared[url], tier(icon)) if clear else None
            numbered = f"{name} (Level {level(icon)})" if name and name not in known else ""
            if numbered in known:
                name = numbered
            # Un long niveau cache une bonne part de la gemme, mais le lire suffit : l'équipement n'en a pas.
            if likeness > ALONE or name == numbered if url in alone else clear and pile.count != 0:
                named.append(pile._replace(name=name, count=pile.count or 1 if url in alone else pile.count))
                for s in slots:
                    del left[s]
            elif size == (1, 1) and pile.count is None and likeness <= LIKE:
                del left[slot]  # un reflet pris pour un chiffre, sur un morceau d'équipement
    return sorted((pile for pile in [*named, *left.values()] if pile.count != 0), key=lambda pile: pile.slot)


def matcher(icons, alone):
    """Fonction qui trouve, parmi ces icônes de même taille, la plus proche d'une image.

    Elle renvoie l'adresse de l'icône, sa ressemblance, et si aucune autre icône ne peut convenir. Entre des objets
    comptés à l'unité, le doute ne porte que sur le nom.
    """
    _, np, _ = load()
    library = np.stack(list(icons.values()))
    height, width = library.shape[1:3]
    seen = np.ones((SIDE, SIDE), bool)
    seen[:3] = seen[-3:] = seen[:, :3] = seen[:, -3:] = False  # bords des cases
    symbol = seen.copy()  # en bas à droite : seule différence entre les Reliquary Keys
    symbol[:38] = symbol[:, :34] = False
    if (height, width) == (SIDE, SIDE):
        seen[:26, :38] = seen[38:, 34:] = False  # quantité et niveau « II » ou « III »
        seen[43:60, 6:30] = False  # niveau d'objet d'un Wombgift
    whole, corner = (comparer(library, np.tile(part, (height // SIDE, width // SIDE))) for part in (seen, symbol))

    def find(icon):
        likeness = whole(icon)
        first = likeness.argmax()
        best = likeness[first]
        close = 1 - best >= CLEAR * (1 - likeness)
        if close.sum() > 1:
            counted = {url not in alone for url, near in zip(icons, close) if near}
            if len(counted) > 1:
                return None, best, False
            if counted.pop():  # des essences ou des liquides de même forme
                detail, limit = 1 - (1 - likeness) * (1 - shades(library, close, icon, seen)), SHADE
            else:
                detail, limit = corner(icon), CLEAR
            detail = np.where(close, detail, -1)
            first = detail.argmax()
            close = 1 - detail[first] >= limit * (1 - detail)
        return list(icons)[first], best, best > LIKE and close.sum() == 1
    return find


def comparer(library, seen):
    """Fonction qui donne la ressemblance d'une image avec chaque icône, sur cette partie de la case.

    Un modèle est l'icône posée sur le fond de la case : art + clear * fond. Tout ce qui ne dépend pas de l'image est
    calculé une fois, sans refaire les modèles à chaque case.
    """
    _, np, _ = load()
    library = library[:, seen].astype(np.float32) / 255
    alpha = library[..., 3:]
    art, clear = library[..., :3] ** TONE * 255 * alpha, 1 - alpha[..., 0]
    size = art[0].size
    whole = art.reshape(len(art), -1)
    sums, squares = whole.sum(axis=1, dtype=float), (whole ** 2).sum(axis=1, dtype=float)
    shown, shown_squares = clear.sum(axis=1, dtype=float), (clear ** 2).sum(axis=1, dtype=float)
    crossed = np.einsum("ipc,ip->ic", art, clear, dtype=float)

    def compare(icon):
        back = np.median(icon[-7:-3, 4:-4].reshape(-1, 3), axis=0).astype(np.float32)
        views = [np.roll(icon, (dy, dx), (0, 1))[seen] for dy in (-1, 0, 1) for dx in (-1, 0, 1)]
        views = level(np.stack(views).reshape(9, -1).astype(np.float32))
        products = whole @ views.T + clear @ (views.reshape(9, -1, 3) @ back).T
        spread = (squares + 2 * crossed @ back + shown_squares * (back @ back)
                  - (sums + shown * back.sum()) ** 2 / size)
        return (products / (np.sqrt(np.maximum(spread, 0)) + 1e-6)[:, None]).max(axis=1)
    return compare


def shades(library, rows, icon, seen):
    """Ressemblance des seules couleurs, sans la lumière, avec les icônes de ces lignes ; -1 pour les autres."""
    _, np, _ = load()

    def tint(pixels):
        vector = (pixels - pixels.mean(axis=1, keepdims=True)).ravel()
        return vector / (np.linalg.norm(vector) + 1e-6)

    result = np.full(len(library), -1.0)
    for row in np.flatnonzero(rows):
        solid = seen & (library[row, ..., 3] > 200)  # là où le fond de la case ne se voit pas
        art = tint((library[row][solid][:, :3].astype(np.float32) / 255) ** TONE)
        result[row] = max(art @ tint(np.roll(icon, (dy, dx), (0, 1))[solid].astype(np.float32))
                          for dy in (-1, 0, 1) for dx in (-1, 0, 1))
    return result


def level(vectors):
    """Ramener à la même luminosité et au même contraste, pour comparer par un simple produit."""
    vectors = vectors - vectors.mean(axis=1, keepdims=True)
    return vectors / (load()[1].linalg.norm(vectors, axis=1, keepdims=True) + 1e-6)


def tier(icon):
    """Nombre de barres du chiffre romain en bas à droite."""
    # Une barre est blanche sur toute sa hauteur et bordée de noir, contrairement à un reflet de l'objet.
    profile = load()[1].median(icon[44:55, 44:62].min(axis=2), axis=0)
    white = profile > 125
    if not white[10:].any():
        return 0
    return sum(bool(b and not a) for a, b in zip([False, *white], white))


def choose(names, bars):
    """Départager les versions d'un même objet, qui partagent leur icône. None si le doute subsiste."""
    if len(names) == 1:
        return next(iter(names))
    base, tiers = min(names, key=len), game.played.TIERS
    name = tiers.get(bars, "?") + base
    return name if name in names and names == {prefix + base for prefix in tiers.values()} else None
