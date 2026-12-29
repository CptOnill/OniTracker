"""Refaire onitracker/poe2/noms.txt, à chaque ligue ou quand la branche « prix » signale des objets manquants.

    python outils/objets.py

Une ligne par objet : nom, adresse de l'icône, puis sa taille en cases s'il se compte à l'unité (le jeu n'affiche
alors pas de quantité). Un objet est retenu s'il s'échange sur poe.ninja ou s'il était déjà dans la liste : les données
du jeu contiennent aussi des objets de Path of Exile 1 et d'anciennes ligues.
"""

import json
import sys
import urllib.parse
from pathlib import Path

from prix import KINDS, fetch, leagues, overview

NAMES = Path(__file__).parents[1] / "onitracker" / "poe2" / "noms.txt"
GAME = "https://repoe-fork.github.io/poe2/"  # données et images extraites du jeu
ICONS = "https://raw.githubusercontent.com/Kvan7/Exiled-Exchange-2/master/dataParser/output/en/items.ndjson"
EXTRA = {"Djinn Barya",   # s'obtient en map, mais ne s'échange pas
         "Greatwood II"}  # gemme ordinaire à l'image de Cirel's Cultivation : évite de les confondre


def traded():
    """Noms des objets échangés dans la ligue en cours, la première de poe.ninja."""
    league = leagues()[0]
    return {item["name"] for kind in KINDS for item in overview(league, kind)["items"]}


def main():
    known = dict(line.split("\t")[:2] for line in NAMES.read_text(encoding="utf-8").splitlines())
    official = {item["refName"]: item["icon"] for item in map(json.loads, fetch(ICONS).splitlines())
                if "web.poecdn.com" in item.get("icon", "")}
    game = {}
    for item in json.loads(fetch(GAME + "base_items.min.json")).values():
        # Un même nom peut désigner aussi un objet de quête : garder celui qui s'empile ou s'échange.
        if item["name"] not in game or game[item["name"]]["item_class"] == "QuestItem":
            game[item["name"]] = item
    lines, icons = [], {}
    for name in sorted(known.keys() | traded() | EXTRA):
        item = game.get(name)
        art = item and GAME + urllib.parse.quote(item["visual_identity"]["dds_file"].replace(".dds", ".png"))
        # Même image dans le jeu, même adresse : OniTracker sait alors qu'il ne peut pas les distinguer.
        icon = icons.setdefault(art, known.get(name) or official.get(name) or art) if art else known.get(name)
        if not icon:
            print("Sans icône :", name, file=sys.stderr)
            continue
        alone = item and item["properties"].get("stack_size", 1) == 1
        size = [f"{item['inventory_width']}x{item['inventory_height']}"] if alone else []
        lines.append("\t".join([name, icon, *size]) + "\n")
    NAMES.write_text("".join(lines), encoding="utf-8", newline="\n")
    print(len(lines), "objets,", len(lines) - len(known), "de plus")


if __name__ == "__main__":
    main()
