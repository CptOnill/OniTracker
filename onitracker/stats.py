"""Tous les calculs affichés, à partir des moments de jeu et des relevés d'XP."""

import time
from bisect import bisect_left, bisect_right
from collections import Counter
from datetime import datetime, timedelta
from typing import NamedTuple

from . import loot
from .game import next_level

SESSION_GAP = 30 * 60  # une coupure plus longue commence une nouvelle session, même après un plantage
CLOSED_GAP = 5 * 60    # il suffit de celle-ci si le joueur a fermé le jeu
LOOT_TIME = 5 * 60     # sur moins de temps, un loot / heure ne veut rien dire
KINDS = ("map", "hideout", "town", "other")
# Dernier moment commencé avant une heure : ceux d'avant sont finis, inutile de relire des mois de jeu.
LAST = "coalesce((SELECT max(started) FROM stays WHERE character=? AND started<=?),0)"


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
    hauls: list         # tous ses relevés, même ceux qui ne comptent pas
    loot_seconds: float  # temps qu'il a demandé


def day_bounds(at):
    day = datetime.fromtimestamp(at).replace(hour=0, minute=0, second=0, microsecond=0)
    # Repasser par le calendrier : un jour de changement d'heure ne dure pas 24 h.
    return day.timestamp(), (day + timedelta(days=1)).timestamp()


def sessions(store, character, now, since=0, until=float("inf")):
    """Bornes des périodes de jeu sans coupure longue, dans l'ordre. until évite de lire tout ce qui suit."""
    result = []
    closes = [row["at"] for row in store.rows("SELECT at FROM closes WHERE at>=? ORDER BY at", since)]
    for started, ended in store.db.execute(
            f"SELECT started, coalesce(ended,?) FROM stays WHERE character=? AND started>={LAST} AND kind!='afk' "
            "AND coalesce(ended,?)>=? AND started<=? ORDER BY started", (now, character, character, since, now, since, until)):
        before = result[-1][1] if result else 0
        close = bisect_left(closes, before)
        closed = min(closes[close], started) if close < len(closes) else started
        if started - before <= SESSION_GAP and started - closed <= CLOSED_GAP:
            result[-1][1] = max(before, ended)
        else:
            result.append([started, ended])
    return result


def last_session(store, character, now):
    """Bornes de la dernière session, ou None."""
    last = store.row("SELECT max(started) AS at FROM stays WHERE character=? AND kind!='afk'", character)["at"]
    return last and sessions(store, character, now, last - 2 * 86400)[-1]


def span_start(store, character, span, now):
    """Début de la période choisie : la session en cours ou la dernière, aujourd'hui, ou tout."""
    if span == "session":
        period = last_session(store, character, now)
        return period[0] if period else now
    return day_bounds(time.time())[0] if span == "today" else 0


def session(periods, at):
    """La session la plus proche, car un relevé peut suivre une pause ou une mise en AFK."""
    away = lambda period: max(period[0] - at, at - period[1], 0)
    after = bisect_right(periods, at, key=lambda period: period[0])
    return min((period for period in periods[max(after - 1, 0):after + 1] if away(period) <= SESSION_GAP), key=away,
               default=None)


def gains(store, character, start, end, periods):
    """Écarts entre relevés voisins : (début, fin, gain).

    D'une session à l'autre, l'écart compte depuis le début de la nouvelle si rien n'a été joué après le premier relevé.
    """
    readings = store.rows("SELECT at,total FROM readings WHERE character=? AND at<? AND at>=coalesce("
                          "(SELECT max(at) FROM readings WHERE character=? AND at<?),0) ORDER BY at",
                          character, end, character, start)
    result = []
    for a, b in zip(readings, readings[1:]):
        period, since = session(periods, b["at"]), a["at"]
        if period and period != session(periods, since) and not store.row(
                f"SELECT 1 FROM stays WHERE character=? AND started>={LAST} AND kind IN ('map','other') AND started<? "
                "AND ended>?", character, character, since, period[0], since):
            since = period[0]
        if since >= start and period and period == session(periods, since):
            result.append((since, b["at"], b["total"] - a["total"]))
    return result


def looting(store, character, hauls, periods):
    """Temps entre relevés de loot, hideout et pauses compris, comme pour l'XP.

    Après une map sans relevé, ou au début d'une session, il part de l'entrée dans la map relevée.
    """
    seconds, before = 0, None
    for haul in hauls:
        if not haul.counted:
            continue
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


def loot_rates(data, value):
    """Valeur du loot par heure et par map, None quand elle ne se calcule pas.

    Repasser dans une map d'avant la période peut donner du loot sans aucune map relevée, en quelques secondes.
    """
    maps = {haul.run for haul in data.hauls if haul.counted}
    if maps.isdisjoint(run.id for run in data.runs):
        return None, None
    return value * 3600 / data.loot_seconds if data.loot_seconds >= LOOT_TIME else None, value / len(maps)


def alone(rows, pairs):
    """XP de chaque map seule entre ses relevés, qui peuvent être plusieurs si le joueur y est retourné.

    Les autres gains ne sont à personne, ni ceux d'une map dont une partie s'est jouée sans relevé.
    """
    starts, ends = [a for a, _, _ in pairs], [b for _, b, _ in pairs]
    crossed = {row["id"]: range(bisect_right(ends, row["first"]), bisect_left(starts, row["last"])) for row in rows}
    maps = Counter(i for span in crossed.values() for i in span)
    return {row["id"]: sum(pairs[i][2] for i in span) for row in rows if (span := crossed[row["id"]])
            and all(maps[i] == 1 for i in span) and all(ends[i] == starts[i + 1] for i in span[:-1])
            and starts[span[0]] <= row["first"] and row["last"] <= ends[span[-1]]}


def summarize(store, character, start, end, now, looted=True):
    """Bilan d'une période. looted=False évite de relire tout le loot quand il n'est pas affiché."""
    periods = sessions(store, character, now, start - SESSION_GAP, end + SESSION_GAP)
    pairs = gains(store, character, start, end, periods)
    kinds = dict.fromkeys((*KINDS, "afk"), 0.0)
    for stay in store.rows("SELECT run, kind, started, coalesce(ended,?) AS ended FROM stays WHERE character=? "
                           f"AND started>={LAST} AND started<? AND coalesce(ended,?)>?",
                           now, character, character, start, end, now, start):
        kind = "map" if stay["run"] and stay["kind"] != "afk" else stay["kind"]
        kinds[kind] += max(0, min(stay["ended"], end) - max(stay["started"], start))

    rows = store.rows(
        "SELECT runs.*, min(started) AS first, max(coalesce(ended,?)) AS last, "
        "sum(CASE WHEN kind='afk' THEN 0 ELSE coalesce(ended,?)-started END) AS seconds, max(ended IS NULL) AS live, "
        "(SELECT count(*) FROM marks WHERE run=runs.id AND marks.level IS NULL) AS deaths "
        "FROM runs JOIN stays ON run=runs.id WHERE runs.character=? AND runs.id IN "
        "(SELECT run FROM stays WHERE character=? AND started>=? AND started<?) GROUP BY runs.id "
        "HAVING first>=? AND first<? ORDER BY first DESC", now, now, character, character, start, end, start, end)
    hauls = loot.between(store, character, start, end) if looted else []
    gained = loot.gains(store, character, hauls)
    runs, earned, found = [], alone(rows, pairs), {}
    for gain in gained:
        found.setdefault(gain[0], []).append(gain)
    for row in rows:
        runs.append(Run(row["id"], row["name"], row["level"], row["deaths"], row["first"], row["last"],
                        row["seconds"], earned.get(row["id"]), loot.total(found.get(row["id"], []))))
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
