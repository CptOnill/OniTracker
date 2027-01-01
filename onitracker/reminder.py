"""Se rappeler du relevé au retour d'une map. Le relevé lui-même reste un appui du joueur."""

from typing import NamedTuple

from .loot import RECENT

BRIEF = 30  # durée de l'alerte hors retour de map
GRACE = 60  # au début d'une map, le sac et l'XP sont encore ceux de la précédente


class Seen(NamedTuple):
    """Ce que les appuis ont lu pour une même map."""
    ended: float | None  # fin de cette map, None hors retour de map
    run: int | None      # map où le joueur se trouvait, None ailleurs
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
    """Fin de la dernière map, tant qu'elle reste à relever : plus rien n'est demandé une fois dans une map."""
    zone, character = state["zone"], state["character"]
    if not zone or state["paused"] or zone["kind"] not in ("hideout", "town"):
        return None
    done = store.row("SELECT ended FROM stays WHERE character=? AND run IS NOT NULL ORDER BY started DESC, id DESC LIMIT 1", character)
    return done["ended"] if done and now - done["ended"] <= RECENT else None


def forgotten(store, character, ended):
    """Aucun relevé d'XP depuis cette map. Au niveau 100 il n'y a plus d'XP à lire : c'est le loot qui compte."""
    table = "hauls" if capped(store, character) else "readings"
    return not store.row(f"SELECT 1 FROM {table} WHERE character=? AND at>=?", character, ended)


def add(seen, ended, run, at, what):
    """Ajouter ce qu'un appui a lu à ce que les précédents avaient lu pour la même map."""
    before = seen.what if seen and ended and seen.ended == ended else set()
    return Seen(ended, run, at, before | what)


def missing(store, character, seen, ended, run, now):
    """Ce que les derniers appuis n'ont pas lu : « xp », « loot » ou None. Le loot n'est attendu qu'après une map.
    Entrer dans une map efface ce qui manquait avant."""
    if not seen or (seen.ended, seen.run) != (ended, run) or not ended and now - seen.at > BRIEF:
        return None
    if "xp" not in seen.what and not capped(store, character):
        return "xp"
    return "loot" if ended and "loot" not in seen.what else None
