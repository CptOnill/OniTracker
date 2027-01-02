"""Currency du stash et du sac, d'un relevé à l'autre.

Le stash et le sac sont lus sur la même image : un objet rangé passe de l'un à l'autre sans changer le total.
"""

from collections import Counter
from itertools import accumulate
from typing import NamedTuple

from . import prices


class Stock(NamedTuple):
    id: int
    at: float
    value: float        # de tout ce qui est connu, en divines, aux prix de ce moment
    gain: float | None  # depuis le relevé précédent, en divines ; None pour le premier
    prices: str | None  # ligue de ces prix ; None avant la beta.45
    free: int | None    # 1 : objets des cases libres tous reconnus ; 0 : pas tous ; None : cases pas lues
    changes: dict       # {nom: (dans le stash, dans le sac)}, ou None si la quantité n'a pas pu être lue


def history(store, league):
    """Relevés de cette ligue, dans l'ordre."""
    stocks = {row["id"]: Stock(*row, {}) for row in store.rows(
        "SELECT id, at, value, gain, prices, free FROM stocks WHERE league=? ORDER BY at, id", league)}
    for row in store.rows("SELECT holdings.* FROM holdings JOIN stocks ON stocks.id=stock WHERE league=?", league):
        stocks[row["stock"]].changes[row["name"]] = None if row["stash"] is None else (row["stash"], row["bag"])
    return [*stocks.values()]


def after(held, stock):
    """Dernières quantités connues après ce relevé, {nom: (stash, sac)}. Une quantité illisible garde la précédente."""
    return held | {name: counts for name, counts in stock.changes.items() if counts}


def states(stocks):
    """Quantités connues après chaque relevé."""
    return [*accumulate(stocks, after, initial={})][1:]


def worth(held):
    """Valeur en chaos. Un objet sans prix n'est pas compté."""
    chaos = prices.current().chaos
    return sum(chaos.get(name, 0) * sum(counts) for name, counts in held.items())


def record(store, league, at, stash, bag, free=None):
    """Enregistrer un relevé. stash : {nom: quantité ou None} des cases fixes.

    bag : (nom, quantité ou None) des piles du sac. free : de même pour les cases libres du stash, avec un nom vide pour un
    objet inconnu ; None si elles n'ont pas été lues.
    """
    carried, loose, unread = Counter(), Counter(), {name for name, count in [*bag, *(free or [])] if count is None}
    for counts, piles in ((carried, bag), (loose, free or [])):
        for name, count in piles:
            counts[name] += count or 0
    sure = None if free is None else int(all(name for name, _ in free))
    stocks = history(store, league)
    # Un objet des cases libres est suivi, sac compris, tant que le joueur en a : il peut le reprendre pour le vendre.
    left = {name for name, counts in (states(stocks)[-1] if stocks else {}).items() if any(counts)} - {*stash, *loose}
    read = {name: None if stash.get(name, 0) is None or name in unread else (stash.get(name, 0) + loose[name], carried[name])
            for name in [*stash, *(name for name in loose if name and name not in stash)]}
    # Disparu des cases libres, sauf si c'est lui qui n'y a pas été reconnu.
    read |= {name: (0, carried[name]) if sure and name not in unread else None for name in left}
    return keep(store, league, at, read, sure, loose)


def keep(store, league, at, read, free, loose, stock=None):
    """Enregistrer ce qui a changé. read : {nom: (stash, sac), ou None si illisible}. stock : numéro à reprendre.

    free : voir Stock. loose : quantités de read qui viennent des cases libres.
    """
    stocks, source = history(store, league), prices.current().league
    if stocks and stocks[-1].free:  # tout y était connu : un objet dont aucun relevé ne parle n'y était pas
        told = {name for earlier in stocks for name in earlier.changes}
        absent = {name: (0, 0) for name, counts in read.items() if counts and name not in told}
        write(store, stocks[-1].id, absent)
        stocks[-1].changes.update(absent)
    known = states(stocks)[-1] if stocks else {}
    changes = {name: counts for name, counts in read.items() if counts is None or counts != known.get(name)}
    held, gain = known | {name: counts for name, counts in changes.items() if counts}, None
    if stocks:
        # Les prix de deux ligues ne se comparent pas : si elle a changé, compter les quantités aux mêmes prix.
        before = stocks[-1].value if stocks[-1].prices in (source, None) else prices.divines(worth(known))
        # Un objet lu pour la première fois n'est pas un gain : il était peut-être là, illisible, au relevé précédent.
        counted = {name: held[name] for name in known}
        if stocks[-1].free is None:  # premières cases libres lues : leurs piles étaient peut-être déjà là
            counted |= {name: (counts[0] - loose[name], counts[1]) for name, counts in counted.items() if changes.get(name)}
        gain = prices.divines(worth(counted)) - before
    stock = store.db.execute("INSERT INTO stocks(id,league,at,value,gain,prices,free) VALUES(?,?,?,?,?,?,?)",
                             (stock, league, at, prices.divines(worth(held)), gain, source, free)).lastrowid
    write(store, stock, changes)
    return stock


def write(store, stock, changes):
    store.db.executemany("INSERT INTO holdings(stock,name,stash,bag) VALUES(?,?,?,?)",
                         [(stock, name, *(counts or (None, None))) for name, counts in changes.items()])


def move(store, league, target, start):
    """Rendre à leur vraie ligue les relevés de currency et d'or faits depuis cette heure."""
    stocks = history(store, league)
    for stock, held in zip(stocks, states(stocks)):
        if stock.at >= start:
            delete(store, stock.id)
            keep(store, target, stock.at, held | {name: None for name, counts in stock.changes.items() if not counts},
                 stock.free, Counter(), stock.id)
    store.db.execute("UPDATE golds SET league=? WHERE league=? AND at>=?", (target, league, start))


def follow(store, league, target):
    """La ligue d'un personnage vient d'être corrigée : si plus personne n'est dans l'ancienne, ses relevés suivent.

    Sauf si la nouvelle a déjà les siens : ce sont deux stashs, dont les quantités ne se suivent pas.
    """
    if not store.row("SELECT 1 FROM characters WHERE league=?", league):
        for table in ("stocks", "golds"):
            if not store.row(f"SELECT 1 FROM {table} WHERE league=?", target):
                store.db.execute(f"UPDATE {table} SET league=? WHERE league=?", (target, league))


def delete(store, stock):
    store.db.execute("DELETE FROM holdings WHERE stock=?", (stock,))
    store.db.execute("DELETE FROM stocks WHERE id=?", (stock,))


def profit(stocks, start):
    """PnL depuis cette heure, en divines : loot, échanges, dépenses et prix confondus. None sans deux relevés."""
    gains = [stock.gain for stock in stocks if stock.at >= start and stock.gain is not None]
    return sum(gains) if gains else None


def course(stocks, name, start):
    """[(heure, quantité)] de cette currency, ou valeur en divines sans nom, depuis le dernier relevé d'avant start."""
    points = [(stock.at, sum(held[name]) if name else stock.value) for stock, held in zip(stocks, states(stocks))
              if not name or name in held]
    return since(points, start)


def since(points, start):
    """Points de la période, précédés du dernier d'avant, qui en est le départ."""
    before = sum(at < start for at, _ in points)
    return points[max(before - 1, 0):]


def gold(store, league):
    """[(heure, or)] de chaque relevé. L'or ne s'échange pas : il n'a ni prix ni part dans le PnL."""
    return [(row["at"], row["count"]) for row in store.rows("SELECT at, count FROM golds WHERE league=? ORDER BY at, id", league)]


def moves(stocks, start):
    """[(relevé, {nom: écart})] depuis cette heure, du plus récent au plus ancien, sans ceux où rien n'a bougé.

    Les plus gros écarts en valeur viennent d'abord.
    """
    result, chaos = [], prices.current().chaos
    for held, stock in zip([{}, *states(stocks)], stocks):
        gaps = {name: sum(counts) - sum(held[name]) for name, counts in stock.changes.items() if counts and name in held}
        gaps = {name: gaps[name] for name in sorted(gaps, key=lambda name: -abs(gaps[name] * chaos.get(name, 0))) if gaps[name]}
        if stock.at >= start and gaps:
            result.append((stock, gaps))
    return result[::-1]


def rows(stocks, start):
    """[(nom, stash, sac, écart depuis start, lu au dernier relevé, valeur en chaos ou None)], les plus chers d'abord."""
    chaos, result = prices.current().chaos, []
    held = states(stocks)[-1]
    for name, (inside, bag) in held.items():
        first = course(stocks, name, start)[0][1]
        value = chaos[name] * (inside + bag) if name in chaos else None
        result.append((name, inside, bag, inside + bag - first, stocks[-1].changes.get(name, held[name]) is not None, value))
    return sorted(result, key=lambda row: (-(row[5] or 0), -row[1] - row[2]))
