"""Un relevé : l'XP, l'inventaire, le stash et l'or du joueur à un moment, et leur enregistrement.

F2 les lit à l'écran (capture.py), mais rien ici n'en dépend : une autre source, comme l'API de GGG, n'a qu'à remplir un
Reading avec des noms d'objets et des quantités.
"""

from typing import NamedTuple

from . import currency, loot
from .ocr import NoTooltip, ReadError
from .reminder import moment
from .ui.texts import plural


class Reading(NamedTuple):
    """None : pas regardé, par exemple un inventaire fermé."""
    at: float
    total: int | ReadError | None = None   # XP totale
    piles: list | ReadError | None = None  # inventory.Pile de l'inventaire ; un objet qui a un nom peut se passer d'icône
    stash: dict | ReadError | None = None  # {nom: quantité, None si elle est illisible} des currency
    free: list | None = None               # (nom, vide s'il est inconnu, quantité) des piles de ses cases libres
    gold: int | None = None


class Noted(NamedTuple):
    read: list      # ce qui est enregistré, en toutes lettres
    problems: list  # ce qui manque
    undo: list      # fonctions qui suppriment ce qui vient d'être enregistré


def seen(reading):
    """Ce qu'un relevé doit contenir au retour d'une map, et qui s'y trouve."""
    return {name for name, value, kind in (("xp", reading.total, int), ("loot", reading.piles, list)) if isinstance(value, kind)}


def record(store, character, reading):
    """Enregistrer un relevé de ce personnage."""
    at, total, piles, stash, free, gold = reading
    read, problems, undo = [], [], []
    league, when = store.row("SELECT league FROM characters WHERE id=?", character)["league"], moment(store, character, at)
    ignored, bag = store.get("ignored", []), piles if isinstance(piles, list) else []
    kept = [pile for pile in bag if pile.slot not in ignored]
    with store.db:
        if isinstance(total, int):
            undo.append(insert(store, "readings(character,at,total)", character, when, total))
            read.append(f"XP {total:,}".replace(",", " "))
        if isinstance(piles, list):  # un sac vide compte aussi : ce qui y arrive ensuite n'est plus du loot
            haul = loot.record(store, character, when, stored(store, kept))
            undo.append(lambda: loot.delete(store, haul))
            if not kept:
                read.append("inventaire vide")
            elif loot.counts(store, character, haul):
                read.append(f"loot : {plural(len(kept), 'pile')}")
            else:
                kept = []
                read.append("inventaire noté, sans compter de loot")
        if isinstance(stash, dict):
            # Les cases ignorées pour le loot comptent aussi : ce sont des currency que le joueur possède.
            names = {row["id"]: row["name"] for row in store.rows("SELECT id,name FROM items")}
            stock = currency.record(store, league, at, stash, [(pile.name or names.get(pile.item), pile.count) for pile in bag], free)
            undo.append(lambda: currency.delete(store, stock))
            read.append("currency")
        if isinstance(gold, int):
            undo.append(insert(store, "golds(league,at,count)", league, at, gold))
    if isinstance(stash, Exception):
        problems.append(f"Currency : {stash}")
    missing = sum(pile.count is None for pile in kept)
    if missing:
        problems.append(f"{plural(missing, 'quantité')} à compléter")
    if isinstance(piles, Exception):
        problems.append(f"Loot : {piles}")
    if isinstance(total, Exception) and not (read and isinstance(total, NoTooltip)):
        problems.append(str(total))
    return Noted(read, problems, undo)


def insert(store, table, *values):
    """Ajouter une ligne. Renvoie de quoi la supprimer."""
    row = store.db.execute(f"INSERT INTO {table} VALUES({','.join('?' * len(values))})", values).lastrowid
    return lambda: store.db.execute(f"DELETE FROM {table.partition('(')[0]} WHERE id=?", (row,))


def stored(store, piles):
    """(case, objet, quantité) de ces piles. Les objets jamais vus sont ajoutés, une fois chacun."""
    new, result = {}, []
    for pile in piles:
        item = new.get(pile.item, pile.item)
        if pile.name:
            item = loot.found_item(store, pile.name, pile.icon)
        elif item < 0:
            new[item] = item = loot.add_item(store, pile.icon)
        result.append((pile.slot, item, pile.count))
    return result
