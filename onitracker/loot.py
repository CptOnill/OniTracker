"""Relevés de loot : enregistrer les piles de l'inventaire, les rattacher aux maps, nommer les objets.

Un relevé note ce qui est dans l'inventaire avant de le ranger. Un objet est reconnu par son icône, apprise
sur l'écran du joueur : il est compté dès la première fois, même si son nom n'est pas encore connu.
"""

from collections import Counter
from itertools import groupby
from typing import NamedTuple

from . import game
from .names import catalog, uniques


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
    back: bool    # la map est quittée : le sac peut aussi recevoir des ventes
    recent: bool  # la map vient d'être jouée
    dropped: int | None    # 1 : loot supprimé par le joueur
    counted: bool = False  # sinon il dit seulement ce qui était déjà dans le sac


RECENT = 30 * 60  # au-delà, l'inventaire n'est plus le loot de la dernière map


def record(store, character, at, piles):
    """Enregistrer (case, objet, quantité ou None), même pour un sac vide. Renvoie l'identifiant."""
    haul = store.db.execute("INSERT INTO hauls(character,at) VALUES(?,?)", (character, at)).lastrowid
    store.db.executemany("INSERT INTO piles(haul,slot,item,count) VALUES(?,?,?,?)",
                         [(haul, *pile) for pile in piles])
    return haul


def delete(store, haul):
    store.db.execute("DELETE FROM piles WHERE haul=?", (haul,))
    store.db.execute("DELETE FROM hauls WHERE id=?", (haul,))


def drop(store, haul):
    """Ne plus compter ce loot. Le relevé reste : il dit ce qui était déjà dans le sac avant la map suivante."""
    store.db.execute("UPDATE hauls SET dropped=1 WHERE id=?", (haul,))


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
    known = {name for name, _ in catalog() + uniques()}
    known |= {row["name"] for row in store.rows("SELECT name FROM items WHERE name IS NOT NULL")}
    words = text.lower().split()
    return sorted(name for name in known if all(word in name.lower() for word in words))


HAULS = (
    "SELECT hauls.id, hauls.at, hauls.dropped, stays.id AS stay, stays.started AS entered, stays.run, "
    "EXISTS(SELECT 1 FROM stays AS later WHERE character=hauls.character AND kind IN ('hideout','town') "
    "AND started>stays.started AND started<=hauls.at) AS back, "
    "EXISTS(SELECT 1 FROM stays AS later WHERE character=hauls.character AND run IS NOT NULL "
    f"AND started BETWEEN stays.started AND hauls.at AND coalesce(ended,hauls.at)>=hauls.at-{RECENT}) AS recent "
    "FROM hauls JOIN stays ON stays.id=("
    "SELECT id FROM stays WHERE character=hauls.character AND run IS NOT NULL AND kind!='afk' AND started<=hauls.at "
    "ORDER BY started DESC, id DESC LIMIT 1) WHERE hauls.character=? AND ")
ENTRY = "(SELECT min(started) FROM stays WHERE character=? AND run IS NOT NULL AND kind!='afk' AND started>=?)"


def marked(rows):
    """Dire quels relevés comptent : ceux faits dans la map, puis le premier après chaque sortie.

    Ce qui arrive ensuite dans le sac, avant la map suivante, vient d'une vente, d'un achat ou du stash.
    """
    result, done = [], None  # done : sortie déjà relevée
    for row in rows:
        haul = Haul(**row)
        counted = bool(haul.recent and not haul.dropped and not (haul.back and haul.stay == done))
        if counted and haul.back:
            done = haul.stay
        result.append(haul._replace(counted=counted))
    return result


def between(store, character, start, end):
    """Relevés de la période, dans l'ordre, chacun avec la dernière map jouée avant lui."""
    return marked(store.rows(
        f"{HAULS} hauls.at>={ENTRY} AND hauls.at<coalesce({ENTRY},?) ORDER BY hauls.at, hauls.id",
        character, character, start, character, end, float("inf")))


def counts(store, character, haul):
    """Ce relevé, le dernier enregistré, compte-t-il comme loot ?"""
    last = marked(store.rows(
        f"{HAULS} hauls.at>=(SELECT max(started) FROM stays WHERE character=? AND run IS NOT NULL AND kind!='afk' "
        "AND started<=(SELECT at FROM hauls WHERE id=?)) ORDER BY hauls.at, hauls.id", character, character, haul))
    return any(one.counted for one in last if one.id == haul)


def read(store, haul):
    return store.rows("SELECT piles.id, item, coalesce(name, item) AS key, name, icon, count, slot FROM piles "
                      "JOIN items ON items.id=item WHERE haul=? ORDER BY piles.id", haul)


def count(rows):
    total = Counter()
    for row in rows:
        total[row["key"]] += row["count"] or 0
    return total


def completed(rows, later):
    """Donner aux quantités illisibles celle qu'un appui suivant a lue pour le même objet dans la même case."""
    known = {(row["slot"], row["key"]): row["count"] for row in reversed(later) if row["count"] is not None}
    return [dict(row) | {"count": known.get((row["slot"], row["key"]))} if row["count"] is None else row for row in rows]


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

    Relever plusieurs fois dans la map ne compte pas double : la plus grande quantité vue est gardée. Un relevé qui ne
    compte pas dit ce qui était déjà dans le sac avant la map suivante.
    """
    if not hauls:
        return []
    last = store.row("SELECT id FROM hauls WHERE character=? AND at<? ORDER BY at DESC, id DESC LIMIT 1", character, hauls[0].at)
    bag, result = read(store, last["id"]) if last else [], []
    for _, group in groupby(hauls, key=lambda haul: haul.stay):
        group = list(group)
        contents = [read(store, haul.id) for haul in group]
        looted = [completed(rows, [row for later in contents[i + 1:] for row in later])
                  for i, (haul, rows) in enumerate(zip(group, contents)) if haul.counted]
        if looted:
            best = Counter()
            for rows in looted:
                best |= count(rows)
            best -= count(left(bag, contents[0]))
            result.append((group[0].run, [row for rows in looted for row in rows], best,
                           [row for row in looted[-1] if row["count"] is None]))
        bag = contents[-1]
    return result


def total(gains):
    """Réunir ces gains : piles à compléter, objets à nommer, puis les plus nombreux."""
    totals, seen, missing = Counter(), {}, []
    for _, rows, gained, unread in gains:
        for row in rows:
            seen.setdefault(row["key"], row)
        totals += gained
        missing += [Pile(row["item"], row["name"], row["icon"], None, row["id"]) for row in unread]
    known = [Pile(seen[key]["item"], seen[key]["name"], seen[key]["icon"], count) for key, count in totals.items()]
    return missing + sorted(known, key=lambda pile: (pile.name is not None, -pile.count, pile.name or ""))


def of(kind, piles):
    """Celles de ces piles qui sont de cette sorte, l'une de COUNTED."""
    return [pile for pile in piles if (pile.name or "").endswith(game.played.COUNTED[kind])]


def counted(piles):
    """{sorte: quantité} des objets dont le prix dépend des mods ou n'est pas publié."""
    return {kind: sum(pile.count or 0 for pile in of(kind, piles)) for kind in game.played.COUNTED}
