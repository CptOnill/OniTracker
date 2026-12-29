"""Relevés de loot : enregistrer les piles de l'inventaire, les rattacher aux maps, nommer les objets.

Un relevé note ce qui est dans l'inventaire avant de le ranger. Un objet est reconnu par son icône, apprise
sur l'écran du joueur : il est compté dès la première fois, même si son nom n'est pas encore connu.
"""

from collections import Counter
from itertools import groupby
from typing import NamedTuple

from . import game
from .names import catalog


class Pile(NamedTuple):
    item: int
    name: str | None  # None : pas encore nommé
    icon: bytes
    count: int | None  # None : quantité illisible, à compléter par le joueur
    id: int | None = None  # pile à compléter


class Haul(NamedTuple):
    id: int
    at: float
    stay: int  # dernier passage en map avant le relevé
    entered: float
    run: int


RECENT = 30 * 60  # au-delà, l'inventaire n'est plus le loot de la dernière map


def record(store, character, at, piles):
    """Enregistrer (case, objet, quantité ou None). Renvoie l'identifiant, ou None si aucune map ne vient d'être jouée."""
    if not store.row("SELECT 1 FROM stays WHERE character=? AND run IS NOT NULL AND started<=? "
                     "AND coalesce(ended,?)>=? LIMIT 1", character, at, at, at - RECENT):
        return None
    haul = store.db.execute("INSERT INTO hauls(character,at) VALUES(?,?)", (character, at)).lastrowid
    store.db.executemany("INSERT INTO piles(haul,slot,item,count) VALUES(?,?,?,?)",
                         [(haul, *pile) for pile in piles])
    return haul


def delete(store, haul):
    store.db.execute("DELETE FROM piles WHERE haul=?", (haul,))
    store.db.execute("DELETE FROM hauls WHERE id=?", (haul,))


def add_item(store, icon):
    return store.db.execute("INSERT INTO items(icon) VALUES(?)", (icon,)).lastrowid


def unnamed(store):
    """{objet: icône vue à l'écran} de ceux que les icônes du jeu n'ont pas permis de nommer."""
    return {row["id"]: row["icon"] for row in store.rows("SELECT id,icon FROM items WHERE found IS NULL")}


def rename(store, item, name):
    """Deux icônes peuvent porter le même nom : leurs quantités sont alors réunies à l'affichage."""
    store.db.execute("UPDATE items SET name=? WHERE id=?", (name.strip() or None, item))


def complete(store, pile, count):
    store.db.execute("UPDATE piles SET count=? WHERE id=?", (count, pile))


def found_item(store, name, icon):
    """Objet que les icônes du jeu désignent par ce nom. Si le joueur l'a renommé, son choix reste."""
    row = store.row("SELECT id FROM items WHERE found=?", name)
    return row["id"] if row else store.db.execute("INSERT INTO items(name,found,icon) VALUES(?,?,?)",
                                                  (name, name, icon)).lastrowid


def names(store, text=""):
    """Noms proposés : ceux du jeu et ceux déjà donnés, contenant tous les mots tapés."""
    known = {name for name, _ in catalog()}
    known |= {row["name"] for row in store.rows("SELECT name FROM items WHERE name IS NOT NULL")}
    words = text.lower().split()
    return sorted(name for name in known if all(word in name.lower() for word in words))


HAULS = ("SELECT hauls.id, hauls.at, stays.id AS stay, started AS entered, stays.run FROM hauls JOIN stays ON stays.id=("
         "SELECT id FROM stays WHERE character=hauls.character AND run IS NOT NULL AND kind!='afk' AND started<=hauls.at "
         "ORDER BY started DESC, id DESC LIMIT 1) WHERE hauls.character=? AND ")
ENTRY = "(SELECT min(started) FROM stays WHERE character=? AND run IS NOT NULL AND kind!='afk' AND started>=?)"


def between(store, character, start, end):
    """Relevés des maps jouées dans la période, dans l'ordre."""
    return [Haul(**row) for row in store.rows(
        f"{HAULS} hauls.at>={ENTRY} AND hauls.at<coalesce({ENTRY},?) ORDER BY hauls.at",
        character, character, start, character, end, float("inf"))]


def read(store, haul):
    return store.rows("SELECT piles.id, item, coalesce(name, item) AS key, name, icon, count, slot FROM piles "
                      "JOIN items ON items.id=item WHERE haul=? ORDER BY piles.id", haul.id)


def count(rows):
    counts = Counter()
    for row in rows:
        counts[row["key"]] += row["count"] or 0
    return counts


def left(before, after):
    """Piles encore dans le sac au relevé suivant : même objet, même case.

    Dans un sac vidé puis rempli, un objet courant peut revenir dans la même case par hasard : en dessous d'un
    tiers de piles retrouvées, le sac est considéré comme vidé.
    """
    places = {(row["slot"], row["key"]) for row in after}
    same = [row for row in before if (row["slot"], row["key"]) in places]
    return same if 3 * len(same) >= min(len(before), len(after)) else []


def gains(store, character, hauls):
    """Loot nouveau de chaque passage en map : (map, lignes lues, quantités gagnées, lignes à compléter).

    Relever deux fois sans rejouer ne compte pas double : la plus grande quantité vue est gardée.
    """
    if not hauls:
        return []
    bag = [row for earlier in store.rows(HAULS + "hauls.at<? ORDER BY at DESC LIMIT 1", character, hauls[0].at)
           for row in read(store, Haul(**earlier))]
    result = []
    for _, group in groupby(hauls, key=lambda haul: haul.stay):
        group = list(group)
        contents = [read(store, haul) for haul in group]
        best = Counter()
        for rows in contents:
            best |= count(rows)
        best -= count(left(bag, contents[0]))
        bag = contents[-1]
        result.append((group[0].run, [row for rows in contents for row in rows], best,
                       [row for row in bag if row["count"] is None]))
    return result


def total(gains):
    """Réunir ces gains : piles à compléter, objets à nommer, puis les plus nombreux."""
    totals, seen, missing = Counter(), {}, []
    for _, rows, counts, unread in gains:
        for row in rows:
            seen.setdefault(row["key"], row)
        totals += counts
        missing += [Pile(row["item"], row["name"], row["icon"], None, row["id"]) for row in unread]
    known = [Pile(seen[key]["item"], seen[key]["name"], seen[key]["icon"], count) for key, count in totals.items()]
    return missing + sorted(known, key=lambda pile: (pile.name is not None, -pile.count, pile.name or ""))


def of(kind, piles):
    """Celles de ces piles qui sont de cette sorte, l'une de COUNTED."""
    return [pile for pile in piles if (pile.name or "").endswith(game.played.COUNTED[kind])]


def counted(piles):
    """{sorte: quantité} des objets dont le prix dépend des mods ou n'est pas publié."""
    return {kind: sum(pile.count or 0 for pile in of(kind, piles)) for kind in game.played.COUNTED}
