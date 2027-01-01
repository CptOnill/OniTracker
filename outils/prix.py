"""Relever les prix de poe.ninja pour un des deux jeux : .github/workflows/prix.yml le lance toutes les heures.

    python outils/prix.py poe1

Une partie par ligue, séparées par une ligne vide, la ligue softcore en cours d'abord. Première ligne : heure du relevé
(UTC, en secondes), ligue. Ensuite : nom de l'objet, prix en Chaos Orbs.
"""

import json
import sys
import time
import urllib.parse
import urllib.request
from pathlib import Path
from typing import NamedTuple

CONTACT = "OniTracker (contact: https://github.com/CptOnill/OniTracker)"


class Game(NamedTuple):
    api: str    # échanges du jeu sur poe.ninja
    file: Path  # prix publiés sur la branche « prix »
    kinds: str  # catégories de poe.ninja
    uniques: str = ""  # ses catégories d'uniques


GAMES = {
    # Sans DivinationCard : dans l'inventaire toutes les cartes ont la même icône, OniTracker ne peut pas les distinguer.
    "poe1": Game("https://poe.ninja/poe1/api/economy/", Path("prix-poe1.txt"),
                 "Currency Fragment Runegraft AllflameEmber Tattoo Omen DjinnCoin Ducat EnshroudingCrystal Artifact Oil "
                 "DeliriumOrb Scarab Astrolabe Thread Fossil Resonator Essence"),
    "poe2": Game("https://poe.ninja/poe2/api/economy/", Path("prix.txt"),
                 "Currency Fragments Abyss UncutGems LineageSupportGems Essences SoulCores Idols Runes Ritual "
                 "Expedition Delirium Breach Verisium Forgemarks",
                 "UniqueArmours UniqueWeapons UniqueAccessories UniqueJewels UniqueFlasks UniqueCharms"),
}


def fetch(url):
    with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": CONTACT}), timeout=60) as answer:
        return answer.read().decode("utf-8")


def leagues(game):
    return [league["id"] for league in json.loads(fetch(game.api + "leagues"))]


def overviews(game, league):
    """(catégorie, ses échanges), une demande par seconde au plus."""
    for kind in game.kinds.split():
        time.sleep(1)
        yield kind, json.loads(fetch(f"{game.api}exchange/current/overview?" + urllib.parse.urlencode({"league": league, "type": kind})))


def uniques(game, league):
    """Annonces d'uniques sur poe.ninja : (annonce, prix d'une unité de compte en Chaos Orbs), une demande par seconde au plus."""
    for kind in game.uniques.split():
        time.sleep(1)
        data = json.loads(fetch(f"{game.api}stash/current/item/overview?" + urllib.parse.urlencode({"league": league, "type": kind})))
        if not data["lines"]:  # dans une ligue permanente, sans même de taux
            continue
        core = data["core"]
        chaos = 1 if core["primary"] == "chaos" else core["rates"].get("chaos")
        for line in data["lines"]:
            yield line, chaos


def prices_in(game, league):
    """Prix de chaque objet en Chaos Orbs. Vide si personne n'échange dans cette ligue, ou pas contre des Chaos Orbs."""
    prices = {"Chaos Orb": 1}
    for kind, data in overviews(game, league):
        core = data["core"]
        chaos = 1 if core["primary"] == "chaos" else core["rates"].get("chaos")
        if not chaos or kind == "Currency" and not data["lines"]:
            return {}
        names = {item["id"]: item["name"] for item in data["items"]}
        for line in data["lines"]:
            if line["id"] in names and line.get("primaryValue"):
                prices.setdefault(names[line["id"]], line["primaryValue"] * chaos)
        if kind == "Currency" and core["primary"] == "divine":
            prices["Divine Orb"] = chaos
    # Un unique se vend aussi corrompu, ou amélioré par des runes : garder sa version la plus courante, celle qui se trouve en jeu.
    lines = [(line, chaos) for line, chaos in uniques(game, league) if chaos and line.get("primaryValue") and not line.get("corrupted")]
    for line, chaos in sorted(lines, key=lambda one: -(one[0].get("listingCount") or 0)):
        prices.setdefault(line["name"], line["primaryValue"] * chaos)
    return prices


def main(game):
    at, parts = int(time.time()), []
    text = game.file.read_text(encoding="utf-8") if game.file.exists() else ""
    before = {part.split("\n")[0].split("\t")[1]: part for part in text.strip().split("\n\n") if part}
    for league in leagues(game):
        prices = prices_in(game, league)
        if "Divine Orb" in prices:
            parts.append("\n".join([f"{at}\t{league}", *(f"{name}\t{price:.6f}" for name, price in sorted(prices.items()))]))
        elif league in before:
            parts.append(before[league])  # sans elle, OniTracker prendrait les prix d'une autre ligue
    assert parts  # sans aucun prix, garder le fichier précédent
    game.file.write_text("\n\n".join(parts) + "\n", encoding="utf-8", newline="\n")


if __name__ == "__main__":
    main(GAMES[sys.argv[1]])
