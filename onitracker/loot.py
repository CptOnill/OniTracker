"""Relevés de loot : enregistrer les piles de l'inventaire, les rattacher aux maps, nommer les objets.

Un relevé note ce qui est dans l'inventaire avant de le ranger. Un objet est reconnu par son icône, apprise
sur l'écran du joueur : il est compté dès la première fois, même si son nom n'est pas encore connu.
"""

from collections import Counter
from itertools import groupby
from typing import NamedTuple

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


ENOUGH = 5  # objets différents pour reconnaître un sac pas vidé d'une map à l'autre
RECENT = 30 * 60  # au-delà, l'inventaire n'est plus le loot de la dernière map


def record(store, character, at, piles):
    """Enregistrer (objet, quantité ou None). Renvoie l'identifiant, ou None si aucune map ne vient d'être jouée."""
    if not store.row("SELECT 1 FROM stays WHERE character=? AND run IS NOT NULL AND started<=? "
                     "AND coalesce(ended,?)>=? LIMIT 1", character, at, at, at - RECENT):
        return None
    haul = store.db.execute("INSERT INTO hauls(character,at) VALUES(?,?)", (character, at)).lastrowid
    store.db.executemany("INSERT INTO piles(haul,item,count) VALUES(?,?,?)",
                         [(haul, item, count) for item, count in piles])
    return haul


def delete(store, haul):
    store.db.execute("DELETE FROM piles WHERE haul=?", (haul,))
    store.db.execute("DELETE FROM hauls WHERE id=?", (haul,))


def add_item(store, icon):
    return store.db.execute("INSERT INTO items(icon) VALUES(?)", (icon,)).lastrowid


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
         "SELECT id FROM stays WHERE character=hauls.character AND run IS NOT NULL AND started<=hauls.at "
         "ORDER BY started DESC, id DESC LIMIT 1) WHERE hauls.character=? AND ")


def between(store, character, start, end):
    """Relevés des maps jouées dans la période, dans l'ordre."""
    return [Haul(**row) for row in store.rows(HAULS + "started>=? AND started<? ORDER BY at", character, start, end)]


def read(store, haul):
    """Contenu du sac à ce relevé : lignes, quantités par objet, et objets dont une quantité est illisible."""
    rows = store.rows("SELECT piles.id, item, name, icon, count FROM piles JOIN items ON items.id=item "
                      "WHERE haul=? ORDER BY piles.id", haul.id)
    counts, unread = Counter(), set()
    for row in rows:
        key = row["name"] or row["item"]
        counts[key] += row["count"] or 0
        if row["count"] is None:
            unread.add(key)
    return rows, counts, unread


def kept(before, after, unread, same_map):
    """Le sac n'a pas été vidé si tout ce qu'il contenait y est encore.

    D'une map à l'autre, quelques objets courants peuvent se retrouver par hasard : il en faut assez pour conclure.
    """
    return (same_map or len(before) >= ENOUGH) and all(
        key in after and (after[key] >= count or key in unread) for key, count in before.items())


def gains(store, character, hauls):
    """Loot nouveau de chaque passage en map : (map, lignes lues, quantités gagnées, lignes à compléter).

    Relever deux fois sans rejouer ne compte pas double : la plus grande quantité vue est gardée.
    """
    if not hauls:
        return []
    earlier = [Haul(**row) for row in store.rows(HAULS + "hauls.at<? ORDER BY at DESC LIMIT 1", character, hauls[0].at)]
    run, bag = (earlier[0].run, read(store, earlier[0])[1]) if earlier else (None, Counter())
    result = []
    for _, group in groupby(hauls, key=lambda haul: haul.stay):
        group = list(group)
        contents = [read(store, haul) for haul in group]
        rows, last, _ = contents[-1]
        best = Counter()
        for _, counts, _ in contents:
            best |= counts
        _, first, unread = contents[0]
        if bag and kept(bag, first, unread, group[0].run == run):
            best -= bag
        result.append((group[0].run, [row for content in contents for row in content[0]], best,
                       [row for row in rows if row["count"] is None]))
        run, bag = group[0].run, last
    return result


def total(gains):
    """Réunir ces gains : piles à compléter, objets à nommer, puis les plus nombreux."""
    totals, seen, missing = Counter(), {}, []
    for _, rows, counts, unread in gains:
        for row in rows:
            seen.setdefault(row["name"] or row["item"], row)
        totals += counts
        missing += [Pile(row["item"], row["name"], row["icon"], None, row["id"]) for row in unread]
    known = [Pile(seen[key]["item"], seen[key]["name"], seen[key]["icon"], count) for key, count in totals.items()]
    return missing + sorted(known, key=lambda pile: (pile.name is not None, -pile.count, pile.name or ""))
