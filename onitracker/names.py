"""Nommer les objets d'après les icônes du jeu, téléchargées une seule fois et gardées sur son PC."""

import re
import urllib.request
import zipfile
from functools import cache
from http.client import HTTPException
from multiprocessing.pool import ThreadPool
from pathlib import Path

from .inventory import SIDE
from .ocr import load

TONE = .7                    # la capture est plus claire que l'icône d'origine
LIKE, CLEAR = .65, .8        # ressemblance minimale ; écart maximal avec l'icône, rapporté à celui de la suivante
SINGLE = "Wombgift", "Inscribed Ultimatum"  # fins de noms d'objets comptés à l'unité : le jeu n'affiche pas de quantité
TIERS = {0: "", 2: "Greater ", 3: "Perfect "}  # « II » et « III » en bas à droite de la case


@cache
def catalog():
    """Objets connus de cette version d'OniTracker : (nom, adresse de l'icône)."""
    text = (Path(__file__).parent / "data" / "noms.txt").read_text(encoding="utf-8")
    return [tuple(line.split("\t")) for line in text.splitlines()]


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
    wanted = {url for _, url in catalog()}
    if path.exists():
        with zipfile.ZipFile(path) as archive:
            wanted -= set(archive.namelist())
    return sorted(wanted)


def download(path, urls):
    """Ajouter ces icônes à celles du PC. Renvoie le nombre d'icônes non reçues."""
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
    url = next((url for known, url in catalog() if name in (known, plain(known))), None)
    if url and path.exists():
        with zipfile.ZipFile(path) as archive:
            return archive.read(url) if url in archive.namelist() else None


def numeral(name):
    """Chiffre que le jeu ajoute sur l'icône quand plusieurs versions d'un objet la partagent, sinon rien."""
    urls = dict(catalog())
    for bars, prefix in TIERS.items():
        if prefix and name.startswith(prefix) and name in urls and urls[name] == urls.get(name.removeprefix(prefix)):
            return "I" * bars
    return ""


def plain(name):
    """Nom sans son niveau, que l'icône ne montre pas."""
    return re.sub(r" \(Level \d+\)$", "", name)


def identify(path, piles):
    """Donner aux objets de l'inventaire le nom de leur icône. Une pile douteuse reste sans nom.

    Sans quantité affichée, seuls les objets comptés à l'unité sont gardés : le reste est de l'équipement.
    """
    if not path.exists():
        return [pile for pile in piles if pile.count != 0]
    cv2, np, _ = load()
    shared = {}
    with zipfile.ZipFile(path) as archive:
        present = set(archive.namelist())
        for name, url in catalog():
            if url in present:
                shared.setdefault(url, set()).add(plain(name))
        library = [cv2.resize(cv2.imdecode(np.frombuffer(archive.read(url), np.uint8), cv2.IMREAD_UNCHANGED),
                              (SIDE, SIDE), interpolation=cv2.INTER_AREA) for url in shared]
    seen = np.ones((SIDE, SIDE), bool)
    seen[:26, :38] = seen[38:, 34:] = False  # quantité et niveau « II » ou « III »
    seen[43:60, 6:30] = False  # niveau d'objet d'un Wombgift
    seen[:3] = seen[-3:] = seen[:, :3] = seen[:, -3:] = False
    library = np.stack(library)[:, seen].astype(np.float32) / 255
    alpha = library[..., 3:]
    art, clear = library[..., :3] ** TONE * 255 * alpha, 1 - alpha
    result = []
    for pile in piles:
        icon, name = pile.icon, None
        back = np.median(icon[-7:-3, 4:-4].reshape(-1, 3), axis=0).astype(np.float32)
        models = level((art + clear * back).reshape(len(art), -1))
        views = [np.roll(icon, (dy, dx), (0, 1))[seen] for dy in (-1, 0, 1) for dx in (-1, 0, 1)]
        likeness = (models @ level(np.stack(views).reshape(9, -1).astype(np.float32)).T).max(axis=1)
        second, first = np.argsort(likeness)[-2:]
        if likeness[first] > LIKE and 1 - likeness[first] < CLEAR * (1 - likeness[second]):
            name = choose(list(shared.values())[first], tier(icon))
        if name and name.endswith(SINGLE):
            pile = pile._replace(count=1)
        if pile.count != 0:
            result.append(pile._replace(name=name))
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
    base = min(names, key=len)
    name = TIERS.get(bars, "?") + base
    return name if name in names and names == {prefix + base for prefix in TIERS.values()} else None
