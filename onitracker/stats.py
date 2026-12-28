"""Tous les calculs affichés, à partir des moments de jeu et des relevés d'XP."""

from datetime import datetime, timedelta
from typing import NamedTuple

from . import loot
from .game import next_level

SESSION_GAP = 30 * 60  # une coupure plus longue commence une nouvelle session
KINDS = ("map", "hideout", "town", "other")


class Run(NamedTuple):
    id: int
    name: str
    level: int
    deaths: int
    started: float
    ended: float
    seconds: float
    xp: int | None
    loot: list          # vide sans relevé


class Summary(NamedTuple):
    seconds: float      # sans l'AFK
    afk: float
    kinds: dict
    runs: list          # de la plus récente à la plus ancienne
    average: float | None
    deaths: int
    xp: int | None
    xp_hour: float | None
    remaining: float | None  # secondes estimées avant le niveau suivant
    loot: list
    hauls: list         # relevés d'où vient ce loot
    loot_seconds: float  # temps qu'il a demandé


def day_bounds(at):
    day = datetime.fromtimestamp(at).replace(hour=0, minute=0, second=0, microsecond=0)
    # Repasser par le calendrier : un jour de changement d'heure ne dure pas 24 h.
    return day.timestamp(), (day + timedelta(days=1)).timestamp()


def sessions(store, character, now, since=0):
    """Bornes des périodes de jeu sans coupure longue, dans l'ordre."""
    result = []
    for started, ended in store.db.execute(
            "SELECT started, coalesce(ended,?) FROM stays WHERE character=? AND kind!='afk' AND coalesce(ended,?)>=? "
            "ORDER BY started", (now, character, now, since)):
        if result and started - result[-1][1] <= SESSION_GAP:
            result[-1][1] = max(result[-1][1], ended)
        else:
            result.append([started, ended])
    return result


def session(periods, at):
    return next((period for period in periods if period[0] - SESSION_GAP <= at <= period[1] + SESSION_GAP), None)


def gains(store, character, start, end, periods):
    """Écarts entre relevés voisins d'une même session : (début, fin, gain)."""
    readings = store.rows("SELECT at,total FROM readings WHERE character=? AND at>=? AND at<? ORDER BY at",
                          character, start, end)
    return [(a["at"], b["at"], b["total"] - a["total"]) for a, b in zip(readings, readings[1:])
            if session(periods, a["at"]) and session(periods, a["at"]) == session(periods, b["at"])]


def looting(store, character, hauls, periods):
    """Temps entre relevés de loot, hideout et pauses compris, comme pour l'XP.

    Après une map sans relevé, ou au début d'une session, il part de l'entrée dans la map relevée.
    """
    seconds, before = 0, None
    for haul in hauls:
        period = session(periods, haul.entered)
        follows = before and session(periods, before.entered) == period
        entered = store.rows("SELECT run, started FROM stays WHERE character=? AND run IS NOT NULL AND started>=? "
                             "AND started<=? ORDER BY started", character, before.at if follows else period[0], haul.at)
        if follows and all(stay["run"] == haul.run for stay in entered):
            seconds += haul.at - before.at
        else:
            seconds += haul.at - next(stay["started"] for stay in entered if stay["run"] == haul.run)
        before = haul
    return seconds


def summarize(store, character, start, end, now):
    periods = sessions(store, character, now, start - SESSION_GAP)
    pairs = gains(store, character, start, end, periods)
    kinds = dict.fromkeys((*KINDS, "afk"), 0.0)
    for stay in store.rows("SELECT run, kind, started, coalesce(ended,?) AS ended FROM stays "
                           "WHERE character=? AND started<? AND coalesce(ended,?)>?", now, character, end, now, start):
        kind = "map" if stay["run"] and stay["kind"] != "afk" else stay["kind"]
        kinds[kind] += max(0, min(stay["ended"], end) - max(stay["started"], start))

    rows = store.rows(
        "SELECT runs.*, min(started) AS first, max(coalesce(ended,?)) AS last, "
        "sum(CASE WHEN kind='afk' THEN 0 ELSE coalesce(ended,?)-started END) AS seconds, max(ended IS NULL) AS live, "
        "(SELECT count(*) FROM marks WHERE run=runs.id AND marks.level IS NULL) AS deaths "
        "FROM runs JOIN stays ON run=runs.id WHERE runs.character=? GROUP BY runs.id "
        "HAVING first>=? AND first<? ORDER BY first DESC", now, now, character, start, end)
    hauls = loot.between(store, character, start, end)
    gained = loot.gains(store, character, hauls)
    runs = []
    for row in rows:
        # Attribuer un gain à une map seulement si elle est seule entre les deux relevés.
        xp = next((gain for a, b, gain in pairs if a <= row["first"] and row["last"] <= b
                   and not any(o["id"] != row["id"] and o["first"] < b and o["last"] > a for o in rows)), None)
        runs.append(Run(row["id"], row["name"], row["level"], row["deaths"], row["first"], row["last"],
                        row["seconds"], xp, loot.total([gain for gain in gained if gain[0] == row["id"]])))
    finished = [row["seconds"] for row in rows if not row["live"]]

    xp = sum(gain for _, _, gain in pairs) if pairs else None
    covered = sum(b - a for a, b, _ in pairs)
    rate = xp * 3600 / covered if covered else None
    last = store.row("SELECT total FROM readings WHERE character=? AND at>=? AND at<? ORDER BY at DESC LIMIT 1",
                     character, start, end)
    target = next_level(last["total"]) if last else None
    remaining = (target - last["total"]) * 3600 / rate if target and rate and rate > 0 else None
    deaths = store.row("SELECT count(*) AS n FROM marks WHERE character=? AND level IS NULL AND at>=? AND at<?",
                       character, start, end)["n"]
    afk = kinds.pop("afk")
    return Summary(sum(kinds.values()), afk, kinds, runs, sum(finished) / len(finished) if finished else None,
                   deaths, xp, rate, remaining, loot.total(gained), hauls,
                   looting(store, character, hauls, periods))


def levels(store, character, now):
    """Niveaux atteints, du plus récent au plus ancien : (niveau, heure, temps de jeu depuis le précédent ou None)."""
    marks = store.rows("SELECT level, at FROM marks WHERE character=? AND level IS NOT NULL ORDER BY at", character)
    result = []
    for before, mark in zip([None, *marks], marks):
        seconds = None
        if before and before["level"] == mark["level"] - 1:
            seconds = store.row("SELECT sum(min(coalesce(ended,?),?)-max(started,?)) AS s FROM stays WHERE character=? "
                                "AND kind!='afk' AND started<? AND coalesce(ended,?)>?", now, mark["at"], before["at"],
                                character, mark["at"], now, before["at"])["s"]
        result.append((mark["level"], mark["at"], seconds))
    return result[::-1]


def reached(store, character, start, end):
    """Niveaux atteints dans la période, en toutes lettres, ou None."""
    low, high = store.row("SELECT min(level) AS low, max(level) AS high FROM marks WHERE character=? AND level IS NOT NULL "
                          "AND at>=? AND at<?", character, start, end)
    return high and (f"niveau {high}" if low == high else f"niveaux {low} à {high}")


def days(store, character, now):
    """Jours joués, du plus récent au plus ancien : (début, fin, temps joué, maps)."""
    result = {}
    for row in store.rows("SELECT run, started, coalesce(ended,?) AS ended FROM stays WHERE character=? "
                          "AND kind!='afk' ORDER BY started", now, character):
        at = row["started"]
        while True:  # partager à minuit un moment à cheval sur deux jours
            start, end = day_bounds(at)
            day = result.setdefault(start, [start, end, 0.0, set()])
            day[2] += min(row["ended"], end) - at
            if at == row["started"] and row["run"]:
                day[3].add(row["run"])
            if row["ended"] <= end:
                break
            at = end
    seen = set()
    for day in result.values():  # une map commencée la veille reste comptée la veille
        day[3] -= seen
        seen |= day[3]
    return [(a, b, seconds, len(runs)) for a, b, seconds, runs in reversed(result.values())]
