"""Se rappeler du relevé au retour d'une map. Le relevé lui-même reste un appui du joueur."""

from typing import NamedTuple

from .loot import RECENT

GRACE = 60  # au début d'une map, le sac et l'XP sont encore ceux de la précédente


class Forgotten(NamedTuple):
    since: float         # retour de map, ou entrée dans la suivante
    left: float | None   # dans une nouvelle map : secondes restantes pour relever la précédente


def capped(store, character):
    return store.row("SELECT level FROM characters WHERE id=?", character)["level"] == 100


def entry(store, run):
    return store.row("SELECT min(started) AS at FROM stays WHERE run=?", run)["at"]


def moment(store, character, at):
    """Heure à donner à un relevé : juste avant l'entrée si une nouvelle map vient de commencer."""
    stay = store.row("SELECT run FROM stays WHERE character=? AND started<=? ORDER BY started DESC, id DESC LIMIT 1",
                     character, at)
    if stay and stay["run"] and at - entry(store, stay["run"]) < GRACE:
        return entry(store, stay["run"]) - 1
    return at


def forgotten(store, state, now):
    """Dernière map quittée sans relevé d'XP depuis, tant qu'un appui peut encore lui être attribué.

    Au niveau 100 il n'y a plus d'XP à lire : le loot suffit.
    """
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
    table = "hauls" if capped(store, state["character"]) else "readings"
    if store.row(f"SELECT 1 FROM {table} WHERE character=? AND at>=?", state["character"], done["ended"]):
        return None
    return Forgotten(entry(store, state["run"]) if state["run"] else done["ended"], left)
