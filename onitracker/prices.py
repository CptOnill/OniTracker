"""Valeur du loot, d'après les prix de poe.ninja que le dépôt d'OniTracker relève toutes les heures."""

import urllib.request
from functools import cache
from http.client import HTTPException
from typing import NamedTuple

from . import REPOSITORY, game
from .ocr import DATA

SOURCE = f"https://raw.githubusercontent.com/{REPOSITORY}/prix/"
chosen = ""


class Prices(NamedTuple):
    at: int        # heure du relevé
    league: str
    chaos: dict    # nom : prix d'un exemplaire en Chaos Orbs


class Worth(NamedTuple):
    chaos: float
    unknown: int  # objets non comptés : sans prix, sans nom ou à la quantité illisible


def parse(text):
    """Une partie par ligue : une ligne « heure, ligue », puis une ligne « nom, prix » par objet."""
    leagues = []
    for part in text.strip().split("\n\n"):
        first, *lines = part.splitlines()
        at, league = first.split("\t")
        chaos = {name: float(price) for name, price in (line.split("\t") for line in lines)}
        chaos["Divine Orb"]
        leagues.append(Prices(int(at), league, chaos))
    return leagues


def leagues():
    """Prix les plus récents présents sur le PC, la ligue softcore en cours d'abord."""
    return latest(game.file("prix.txt"), DATA / game.own("prix.txt"))  # ceux livrés, puis ceux téléchargés


@cache
def latest(*paths):
    return max((parse(path.read_text(encoding="utf-8")) for path in paths if path.exists()), key=lambda found: found[0].at)


def hardcore(league):
    return league.startswith(game.played.HARDCORE) or league == "Hardcore"


def running():
    """Ligues en cours, chacune en softcore puis en hardcore, même si personne n'y échange."""
    return [name for league in (prices.league for prices in leagues()) if not hardcore(league)
            for name in (league, "Hardcore" if league == "Standard" else game.played.HARDCORE + league)]


def label(league):
    """Un nom de ligue chez GGG, « HC Nom » par exemple, devient « Nom, hardcore »."""
    if hardcore(league):
        return f"{'Standard' if league == 'Hardcore' else league.removeprefix(game.played.HARDCORE)}, hardcore"
    return f"{league}, softcore"


def choose(league):
    """Ligue dont les prix servent. None : la ligue softcore en cours."""
    global chosen
    chosen = league or ""


def current():
    """Prix de la ligue choisie ; si elle est finie, ceux de la ligue en cours du même type."""
    return min(leagues(), key=lambda prices: (prices.league != chosen, hardcore(prices.league) != hardcore(chosen)))


def refresh():
    """Télécharger les derniers prix. En cas d'échec les précédents restent, avec leur date affichée."""
    name = game.own("prix.txt")
    request = urllib.request.Request(SOURCE + name, headers={"User-Agent": "OniTracker"})
    try:
        with urllib.request.urlopen(request, timeout=20) as answer:
            text = answer.read().decode("utf-8")
        parse(text)
    except (OSError, HTTPException, ValueError, KeyError):
        return
    fresh = (DATA / name).with_suffix(".tmp")
    fresh.write_text(text, encoding="utf-8")
    fresh.replace(DATA / name)
    latest.cache_clear()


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


def short(chaos):
    """Prix sur quelques lettres : en divines à partir d'une, sinon en chaos."""
    return amount(divines(chaos), "div") if divines(chaos) >= 1 else amount(chaos, "c")


def signed(number, unit):
    return "0 " + unit if abs(number) < .01 else ("+" if number > 0 else "−") + amount(abs(number), unit)


def gap(chaos):
    """Écart sur quelques lettres, dans la même monnaie que short()."""
    return signed(divines(chaos), "div") if abs(divines(chaos)) >= 1 else signed(chaos, "c")


def divines(chaos):
    return chaos / current().chaos["Divine Orb"]


def show(chaos):
    return f"{amount(chaos, 'chaos')} / {amount(divines(chaos), 'div')}"
