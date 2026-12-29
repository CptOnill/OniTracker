"""Lire l'XP dans une image de l'infobulle du jeu. Tout se passe en mémoire, sur ce PC."""

import os
import re
import sys
from pathlib import Path

from .game import EXPERIENCE

DATA = Path(os.environ.get("LOCALAPPDATA", Path.home())) / "OniTracker"
# Moteur livré dans l'application installée ; sinon voir « Développer » dans le README.
PACKAGES = Path(getattr(sys, "_MEIPASS", DATA / "ocr" / "m009"))
for limit in ("OMP_THREAD_LIMIT", "OPENBLAS_NUM_THREADS"):  # tesserocr et numpy : laisser le processeur au jeu
    os.environ.setdefault(limit, "1")

NUMBER = r"([0-9](?:[0-9 .,]*[0-9])?)"
TOTAL = re.compile(r"(?:current\s*exp|actuelle)\s*[:;.]?\s*" + NUMBER + r"\s*(?:[/|]|next|prochain)", re.I)


class ReadError(Exception):
    """Message à montrer tel quel au joueur."""


class NoTooltip(ReadError):
    """L'infobulle n'est pas affichée : rien d'anormal si le joueur relève seulement son loot."""


def load():
    """Importer le moteur à la première lecture seulement."""
    if PACKAGES.is_dir() and str(PACKAGES) not in sys.path:
        sys.path.append(str(PACKAGES))
    try:
        import cv2
        import numpy
        import tesserocr
    except ImportError:
        raise ReadError("Moteur de lecture absent : voir « Développer » dans le README") from None
    cv2.setNumThreads(1)
    return cv2, numpy, tesserocr


def engine():
    return load()[2].PyTessBaseAPI(path=os.environ.get("ONITRACKER_TESSDATA", str(PACKAGES / "tessdata")), lang="eng")


def parse(text):
    """XP totale trouvée dans un texte reconnu, None si elle manque ou s'il y en a plusieurs."""
    totals = {int(re.sub(r"\D", "", found)) for found in TOTAL.findall(text)}
    return totals.pop() if len(totals) == 1 else None


def keep_failure(image):
    """Garder l'image de la dernière lecture ratée, une seule, pour comprendre le problème."""
    try:
        cv2, _, _ = load()
        (DATA / "derniere-lecture-ratee.png").write_bytes(cv2.imencode(".png", image)[1].tobytes())
    except (ReadError, OSError):
        pass


def read(image):
    """Renvoyer l'XP totale. Le niveau et le seuil suivant s'en déduisent."""
    cv2, np, tesserocr = load()
    # Le texte est blanc : le plus faible des trois canaux efface les décors colorés.
    gray = image.min(axis=2)
    scale = 480 / len(image)  # taille où chercher l'infobulle : plus grande, la recherche est bien plus lente sans être plus sûre

    with engine() as api:
        def text(image, mode):
            api.SetPageSegMode(mode)
            api.SetImageBytes(image.tobytes(), image.shape[1], image.shape[0], 1, image.shape[1])
            api.SetSourceResolution(150)
            api.Recognize()
            return api.GetUTF8Text()

        def label_boxes(image):
            """Position des mots « Current » ou « actuelle » dans l'image entière."""
            text(image, tesserocr.PSM.SPARSE_TEXT)
            words = api.GetIterator()
            level = tesserocr.RIL.WORD
            for word in tesserocr.iterate_level(words, level) if words else ():
                left, top, right, bottom = word.BoundingBox(level)
                # Le moteur se trompe parfois de cadre : trop étroit, il couperait le début de la ligne.
                if re.fullmatch(r"\W*(?:current|actuelle)\W*", word.GetUTF8Text(level) or "", re.I) \
                        and right - left > 3 * (bottom - top):
                    yield left, top, right, bottom

        # 1. Trouver la ligne « Current Exp: … / Next Level: … », ou « Exp. actuelle : … / Prochain niveau dans : … ».
        large = cv2.resize(gray, None, fx=scale, fy=scale, interpolation=cv2.INTER_CUBIC)
        em = max(15, round(large.shape[0] / 20)) | 1
        contrast = cv2.morphologyEx(large, cv2.MORPH_TOPHAT, np.ones((em, em), np.uint8))
        boxes = []
        for image in (contrast, cv2.threshold(large, 150, 255, cv2.THRESH_BINARY)[1]):
            boxes = list(label_boxes(255 - image))
            if boxes:
                break
        if not boxes:
            raise NoTooltip("Rien à lire : survole la barre d'XP ou ouvre ton inventaire")
        if len(boxes) > 1:
            raise ReadError("Plusieurs infobulles visibles : réessaie avec une seule")

        # 2. Mesurer ce mot : couleur du texte et hauteur des lettres.
        left, top, right, bottom = boxes[0]
        word = large[top:bottom, left:right]
        white = np.percentile(word, 90)
        ink = np.flatnonzero((word > 0.8 * white).mean(axis=1) >= 0.08)
        rows = max(np.split(ink, np.flatnonzero(np.diff(ink) > 1) + 1), key=len)
        if len(rows):
            top, bottom = top + rows[0], top + rows[-1] + 1
        size = bottom - top
        zoom = 26 / size

        # 3. Relire cette ligne de près. Le décor vu à travers l'infobulle est plus sombre que le texte :
        #    l'effacer, une fois nettement et une fois en gardant les contours. Les deux doivent concorder.
        y, x = max(0, round(top - 0.45 * size)), max(0, left - size // 4)
        line = large[y:round(bottom + 0.6 * size), x:left + 42 * size]
        line = cv2.resize(line, None, fx=zoom, fy=zoom, interpolation=cv2.INTER_AREA if zoom < 1 else cv2.INTER_CUBIC)
        totals = set()
        for low, high in ((0.74, 0.76), (0.6, 0.95)):
            image = np.interp(line, (low * white, high * white), (255, 0)).astype(np.uint8)
            image = cv2.copyMakeBorder(image, 12, 12, 12, 12, cv2.BORDER_CONSTANT, value=255)
            totals.add(parse(text(image, tesserocr.PSM.SINGLE_LINE)))
        total = totals.pop()
        if totals or total is None or total > EXPERIENCE[-1]:
            raise ReadError("XP illisible : survole la barre d'XP puis réessaie")
        return total
