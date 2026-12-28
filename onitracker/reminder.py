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
    return store.row("SELECT level FROM characters WHERE id=?", character)["level"] == 100


def entry(store, run):
    return store.row("SELECT min(started) AS at FROM stays WHERE run=?", run)["at"]


def moment(store, character, at):
    """Heure à donner à un relevé : juste avant l'entrée si une nouvelle map vient de commencer."""
    stay = store.row("SELECT run FROM stays WHERE character=? AND started<=? ORDER BY started DESC, id DESC LIMIT 1",
                     character, at)
    if stay and stay["run"] and at - entry(store, stay["run"]) < GRACE:
        return entry(store, stay["run"]) - .5  # le journal ne compte qu'en secondes entières
    return at


def pending(store, state, now):
    """Dernière map quittée, tant qu'un appui peut encore lui être attribué."""
    zone, left = state["zone"], None
    if not zone or state["paused"] or zone["kind"] not in ("map", "hideout", "town"):
        return None
    if state["run"]:
        left = entry(store, state["run"]) + GRACE - now
        if left <= 0:
            return None
    done = store.row("SELECT ended FROM stays WHERE character=? AND run IS NOT NULL AND run IS NOT ? "
                     "ORDER BY started DESC, id DESC LIMIT 1", state["character"], state["run"])
    if not done or now - done["ended"] > RECENT:
        return None
    return Left(done["ended"], entry(store, state["run"]) if state["run"] else done["ended"], left)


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
