"""Valeur du loot, d'après les prix de poe.ninja que le dépôt d'OniTracker relève toutes les heures."""

import urllib.request
from functools import cache
from http.client import HTTPException
from pathlib import Path
from typing import NamedTuple

from . import REPOSITORY
from .ocr import DATA

SOURCE = f"https://raw.githubusercontent.com/{REPOSITORY}/prix/prix.txt"
LATEST = DATA / "prix.txt"
SHIPPED = Path(__file__).parent / "data" / "prix.txt"  # en attendant le premier téléchargement


class Prices(NamedTuple):
    at: int        # heure du relevé
    league: str
    chaos: dict    # nom : prix d'un exemplaire en Chaos Orbs


class Worth(NamedTuple):
    chaos: float
    unknown: int  # objets non comptés : sans prix, sans nom ou à la quantité illisible


def parse(text):
    """Une ligne « heure, ligue », puis une ligne « nom, prix » par objet."""
    first, *lines = text.splitlines()
    at, league = first.split("\t")
    chaos = {name: float(price) for name, price in (line.split("\t") for line in lines)}
    chaos["Divine Orb"]
    return Prices(int(at), league, chaos)


@cache
def current():
    """Prix les plus récents présents sur le PC."""
    return max((parse(path.read_text(encoding="utf-8")) for path in (SHIPPED, LATEST) if path.exists()),
               key=lambda prices: prices.at)


def refresh():
    """Télécharger les derniers prix. En cas d'échec les précédents restent, avec leur date affichée."""
    request = urllib.request.Request(SOURCE, headers={"User-Agent": "OniTracker"})
    try:
        with urllib.request.urlopen(request, timeout=20) as answer:
            text = answer.read().decode("utf-8")
        parse(text)
    except (OSError, HTTPException, ValueError, KeyError):
        return
    fresh = LATEST.with_suffix(".tmp")
    fresh.write_text(text, encoding="utf-8")
    fresh.replace(LATEST)
    current.cache_clear()


def value(pile):
    """Prix de la pile en chaos, ou None s'il est inconnu."""
    price = current().chaos.get(pile.name)
    return None if price is None or pile.count is None else price * pile.count


def worth(piles):
    values = [value(pile) for pile in piles]
    return Worth(sum(v for v in values if v is not None), values.count(None))


def precious(piles, least):
    """Piles qui valent au moins ce prix, de la plus chère à la moins chère."""
    return sorted((pile for pile in piles if (value(pile) or 0) >= least), key=lambda pile: -value(pile))


def amount(number, unit):
    if 0 < number < .01:
        return f"< 0,01 {unit}"
    digits = 0 if number >= 100 else 1 if number >= 1 or not number else 2
    return f"{number:,.{digits}f} {unit}".replace(",", " ").replace(".", ",").replace(",0 ", " ")


def divines(chaos):
    return chaos / current().chaos["Divine Orb"]


def show(chaos):
    """En divines dès que la somme en vaut une, sinon en chaos."""
    return amount(divines(chaos), "div") if divines(chaos) >= 1 else amount(chaos, "chaos")


def both(chaos):
    return f"{amount(chaos, 'chaos')} / {amount(divines(chaos), 'div')}"
