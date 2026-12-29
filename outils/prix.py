"""Relever les prix de poe.ninja et refaire prix.txt : .github/workflows/prix.yml le lance toutes les heures.

    python outils/prix.py

Une partie par ligue, séparées par une ligne vide, la ligue softcore en cours d'abord. Première ligne : heure du relevé
(UTC, en secondes), ligue. Ensuite : nom de l'objet, prix en Chaos Orbs.
"""

import json
import time
import urllib.parse
import urllib.request
from pathlib import Path

FILE = Path("prix.txt")
API = "https://poe.ninja/poe2/api/economy/"
CONTACT = "OniTracker (contact: https://github.com/CptOnill/OniTracker)"
KINDS = ("Currency Fragments Abyss UncutGems LineageSupportGems Essences SoulCores Idols Runes Ritual "
         "Expedition Delirium Breach Verisium Forgemarks").split()


def fetch(url):
    with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": CONTACT}), timeout=60) as answer:
        return answer.read().decode("utf-8")


def leagues():
    return [league["id"] for league in json.loads(fetch(API + "leagues"))]


def overview(league, kind):
    """Échanges d'une catégorie d'objets, une demande par seconde au plus."""
    time.sleep(1)
    return json.loads(fetch(f"{API}exchange/current/overview?" + urllib.parse.urlencode({"league": league, "type": kind})))


def prices_in(league):
    """Prix de chaque objet en Chaos Orbs. Vide si personne n'échange dans cette ligue, ou pas contre des Chaos Orbs."""
    prices = {"Chaos Orb": 1}
    for kind in KINDS:
        data = overview(league, kind)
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
    return prices


def main():
    at, parts = int(time.time()), []
    before = {part.split("\n")[0].split("\t")[1]: part for part in FILE.read_text(encoding="utf-8").strip().split("\n\n")}
    for league in leagues():
        prices = prices_in(league)
        if "Divine Orb" in prices:
            parts.append("\n".join([f"{at}\t{league}", *(f"{name}\t{price:.6f}" for name, price in sorted(prices.items()))]))
        elif league in before:
            parts.append(before[league])  # sans elle, OniTracker prendrait les prix d'une autre ligue
    assert parts  # sans aucun prix, garder le fichier précédent
    FILE.write_text("\n\n".join(parts) + "\n", encoding="utf-8", newline="\n")


if __name__ == "__main__":
    main()
