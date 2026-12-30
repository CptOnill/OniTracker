"""Se rappeler du relevé au retour d'une map. Le relevé lui-même reste un appui du joueur."""

from typing import NamedTuple

from .loot import RECENT

BRIEF = 30  # durée de l'alerte hors retour de map
GRACE = 60  # au début d'une map, le sac et l'XP sont encore ceux de la précédente


class Left(NamedTuple):
    """Map quittée, à relever."""
    ended: float
    since: float         # retour de map, ou entrée dans la suivante
    left: float | None   # dans une nouvelle map : secondes restantes pour relever la précédente


class Seen(NamedTuple):
    """Ce que les appuis ont lu pour une même map."""
    ended: float | None  # fin de cette map, None hors retour de map
    at: float
    what: set            # « xp », « loot »


def capped(store, character):
    return store.row("SELECT level FROM people WHERE id=?", character)["level"] == 100


def entry(store, character, run, at):
    """Début du passage en cours dans cette map : le premier depuis le dernier hideout ou la dernière ville."""
    return store.row("SELECT min(started) AS at FROM stays WHERE run=? AND started<=? AND started>coalesce((SELECT max(started) "
                     "FROM stays WHERE character=? AND kind IN ('hideout','town') AND started<=?),0)", run, at, character, at)["at"]


def moment(store, character, at):
    """Heure à donner à un relevé : juste avant l'entrée si le joueur vient d'entrer dans une map."""
    stay = store.row("SELECT run FROM stays WHERE character=? AND started<=? ORDER BY started DESC, id DESC LIMIT 1",
                     character, at)
    entered = entry(store, character, stay["run"], at) if stay and stay["run"] else None
    return entered - .5 if entered and at - entered < GRACE else at  # le journal ne compte qu'en secondes entières


def pending(store, state, now):
    """Dernière map quittée, tant qu'un appui peut encore lui être attribué."""
    zone, character, entered = state["zone"], state["character"], None
    if not zone or state["paused"] or zone["kind"] not in ("map", "hideout", "town"):
        return None
    if state["run"]:
        entered = entry(store, character, state["run"], now)
        if not entered or now - entered >= GRACE:
            return None
    done = store.row("SELECT run, ended FROM stays WHERE character=? AND run IS NOT NULL AND started<? "
                     "ORDER BY started DESC, id DESC LIMIT 1", character, entered or float("inf"))
    if not done or done["run"] == state["run"] or now - done["ended"] > RECENT:
        return None
    return Left(done["ended"], entered or done["ended"], entered and entered + GRACE - now)


def forgotten(store, character, left):
    """Aucun relevé d'XP depuis cette map. Au niveau 100 il n'y a plus d'XP à lire : c'est le loot qui compte."""
    table = "hauls" if capped(store, character) else "readings"
    return not store.row(f"SELECT 1 FROM {table} WHERE character=? AND at>=?", character, left.ended)


def add(seen, left, at, what):
    """Ajouter ce qu'un appui a lu à ce que les précédents avaient lu pour la même map."""
    ended = left.ended if left else None
    before = seen.what if seen and left and seen.ended == ended else set()
    return Seen(ended, at, before | what)


def missing(store, character, seen, left, now):
    """Ce que les derniers appuis n'ont pas lu : « xp », « loot » ou None. Le loot n'est attendu qu'après une map."""
    if not seen or (seen.ended != left.ended if left else now - seen.at > BRIEF):
        return None
    if "xp" not in seen.what and not capped(store, character):
        return "xp"
    return "loot" if left and "loot" not in seen.what else None
