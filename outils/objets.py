"""Refaire la liste d'objets d'un des deux jeux, à chaque ligue ou quand la branche « prix » signale des objets manquants.

    python outils/objets.py poe1

Une ligne par objet dans onitracker/poe1/noms.txt : nom, adresse de l'icône, puis sa taille en cases s'il se compte à
l'unité (le jeu n'affiche alors pas de quantité). Un objet est retenu s'il s'échange sur poe.ninja ou s'il était déjà
dans la liste : les données des jeux contiennent aussi des objets d'anciennes ligues.

Pour Path of Exile 2, uniques.txt reçoit aussi les uniques de poe.ninja : nom, adresse de l'icône. Si RePoE donne une
autre image, c'est la sienne : celle de poe.ninja est parfois ancienne, ou celle de l'objet de base.

Ajoutés à la main, car poe.ninja n'en donne pas de prix : Djinn Barya, les tablettes et les waystones, qui s'obtiennent en map ; Greatwood II, gemme ordinaire à
l'image de Cirel's Cultivation, pour ne pas les confondre ; Divination Card, l'icône commune à toutes les cartes.
"""

import base64
import json
import re
import sys
import urllib.parse
from pathlib import Path

from prix import GAMES, fetch, leagues, overviews, uniques

DATA = {"poe1": "https://repoe-fork.github.io/", "poe2": "https://repoe-fork.github.io/poe2/"}  # données et images extraites des jeux
POECDN = "https://web.poecdn.com"
ICONS = "https://raw.githubusercontent.com/Kvan7/Exiled-Exchange-2/master/dataParser/output/en/items.ndjson"  # poe2 : poe.ninja n'y donne pas l'adresse de GGG


def drawn(url):
    """Image du jeu que montre cette adresse."""
    code = re.search(r"/image/([^/]+)/", url)
    if not code:  # elle vient déjà des données du jeu
        return urllib.parse.unquote(url.partition("/Art/")[2].removesuffix(".png"))
    return json.loads(base64.urlsafe_b64decode(code[1] + "=" * (-len(code[1]) % 4)))[2]["f"]


def image(item):
    return item["visual_identity"]["dds_file"].removeprefix("Art/").removesuffix(".dds")


def main(name):
    names, data = Path(__file__).parents[1] / "onitracker" / name / "noms.txt", DATA[name]
    source = GAMES[name]
    lines = [line.split("\t") for line in names.read_text(encoding="utf-8").splitlines()]
    known, sizes = {line[0]: line[1] for line in lines}, {line[0]: line[2:] for line in lines}
    # Objets échangés dans la ligue en cours, la première de poe.ninja.
    traded = {item["name"]: POECDN + item["image"] for _, found in overviews(GAMES[name], leagues(GAMES[name])[0])
              for item in found["items"]}
    official = traded if name == "poe1" else {item["refName"]: item["icon"] for item in map(json.loads, fetch(ICONS).splitlines())
                                              if POECDN in item.get("icon", "")}
    game = {}
    for item in json.loads(fetch(data + "base_items.min.json")).values():
        # Un même nom peut désigner aussi un objet de quête : garder celui qui s'empile ou s'échange.
        if item["name"] not in game or game[item["name"]]["item_class"] == "QuestItem":
            game[item["name"]] = item
    lines, icons = [], {}
    for name in sorted(known.keys() | traded.keys()):
        item = game.get(name)
        art = item and data + urllib.parse.quote(item["visual_identity"]["dds_file"].replace(".dds", ".png"))
        # Même image dans le jeu, même adresse : OniTracker sait alors qu'il ne peut pas les distinguer.
        icon = icons.setdefault(art, known.get(name) or official.get(name) or art) if art else known.get(name)
        if not icon:
            print("Sans icône :", name, file=sys.stderr)
            continue
        if item:
            alone = item["properties"].get("stack_size", 1) == 1
            size = [f"{item['inventory_width']}x{item['inventory_height']}"] if alone else []
        else:  # une tablette unique n'est pas dans ces données
            size = sizes.get(name, [])
        lines.append("\t".join([name, icon, *size]) + "\n")
    names.write_text("".join(lines), encoding="utf-8", newline="\n")
    print(len(lines), "objets,", len(lines) - len(known), "de plus")
    if source.uniques:
        own = {}
        for item in json.loads(fetch(data + "uniques.min.json")).values():
            own.setdefault(item["name"], []).append(image(item))  # un unique peut avoir plusieurs images
        path = names.with_name("uniques.txt")
        known = [line.split("\t") for line in path.read_text(encoding="utf-8").splitlines()] if path.exists() else []
        known += [(line["name"], line["icon"]) for league in leagues(source)[:2] for line, _ in uniques(source, league)]  # softcore et hardcore
        found = set()
        for name, icon in known:
            art = drawn(icon)
            if art not in own.get(name, [art]):
                art = own[name][0]
                icon = f"{data}Art/{urllib.parse.quote(art)}.png"
            found.add((name, icon))
        path.write_text("".join("\t".join(line) + "\n" for line in sorted(found)), encoding="utf-8", newline="\n")
        print(len(found), "uniques")


if __name__ == "__main__":
    main(sys.argv[1])
