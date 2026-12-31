"""Lire le chiffre romain que le jeu écrit en bas à droite d'une case : le niveau d'une Uncut Gem."""

from functools import cache

from .ocr import load

# Dessin des lettres, mesuré sur de vraies captures, en points d'une icône de 64 de côté.
WIDTHS = {"I": 4.5, "V": 11.1, "X": 9.3}
HEIGHT, STROKE, OUTLINE, GAP = 13.4, 2.2, 1, 1  # le trait est blanc, bordé de noir
RIGHT, TOP = 57, 42                             # bord droit et haut du nombre
ZOOM = 2     # les lettres se cherchent au demi-point
SURE = .6    # ressemblance minimale ; vu : .81 au moins pour une vraie lettre, .4 au plus après la dernière
DOUBT = .45  # au-delà, c'est peut-être une lettre mal vue : un niveau tronqué serait faux
LEVELS = {"X" * (level // 10) + ("", "I", "II", "III", "IV", "V", "VI", "VII", "VIII", "IX")[level % 10]: level for level in range(1, 21)}


@cache
def letters():
    """{lettre: (son trait, sa place avec le contour)}"""
    cv2, np, _ = load()
    fine, result = 8 * ZOOM, {}
    for letter, width in WIDTHS.items():
        left, right = OUTLINE + STROKE / 2, OUTLINE + width - STROKE / 2
        top, bottom, middle = left, OUTLINE + HEIGHT - STROKE / 2, (left + right) / 2
        lines = {"I": [(middle, middle)], "V": [(left, middle), (right, middle)], "X": [(left, right), (right, left)]}[letter]
        size = round((width + 2 * OUTLINE) * ZOOM), round((HEIGHT + 2 * OUTLINE) * ZOOM)
        layers = []
        for thickness in (STROKE, STROKE + 2 * OUTLINE):
            layer = np.zeros((size[1] * 8, size[0] * 8), np.uint8)
            for start, end in lines:
                cv2.line(layer, (round(start * fine), round(top * fine)), (round(end * fine), round(bottom * fine)),
                         255, round(thickness * fine))
            layers.append(cv2.resize(layer, size, interpolation=cv2.INTER_AREA).astype(np.float32) / 255)
        result[letter] = layers
    return result


def level(icon):
    """Niveau écrit sur cette icône, ou None. Les lettres se lisent de droite à gauche, chacune à la suite de l'autre."""
    cv2, np, _ = load()
    light = cv2.resize(icon.min(axis=2), None, fx=ZOOM, fy=ZOOM, interpolation=cv2.INTER_CUBIC).astype(np.float32)
    likeness = {letter: np.nan_to_num(cv2.matchTemplate(light, stroke, cv2.TM_CCOEFF_NORMED, mask=place), posinf=0, neginf=0)
                for letter, (stroke, place) in letters().items()}
    right, top, slack, text = RIGHT, (TOP - OUTLINE) * ZOOM, 5, ""
    while True:
        found = []
        for letter, scores in likeness.items():
            x, y = round((right - WIDTHS[letter] - OUTLINE) * ZOOM), max(0, top - slack)
            if x >= slack:
                near = scores[y:top + slack + 1, x - slack:x + slack + 1]
                row, column = np.unravel_index(near.argmax(), near.shape)
                found.append((near[row, column], letter, y + row, (x - slack + column) / ZOOM + OUTLINE))
        score, letter, row, left = max(found, default=(0, "", 0, 0))
        if score < SURE:
            return LEVELS.get(text) if score < DOUBT else None
        text, top, right, slack = letter + text, int(row), left - GAP, 2
