"""Reprendre le passé depuis Client.txt.

Le journal ne dit pas quel personnage se connecte. Il nomme seulement ceux qui montent de niveau ou meurent.
Une connexion sans nom va au seul personnage de niveau suffisant pour les zones visitées. S'ils sont plusieurs,
elle est attribuée si les connexions voisines désignent le même. Sinon elle reste de côté plutôt que devinée.
"""

from collections import Counter
from typing import NamedTuple

from . import game, gamelog
from .tracker import Tracker

REACH = 20  # écart maximal entre une zone et le personnage ; 15 au plus dans les journaux observés


class Found(NamedTuple):
    name: str
    title: str
    level: int


class Login(NamedTuple):
    events: list
    names: Counter

    @property
    def start(self):
        return self.events[0].at

    @property
    def entry(self):
        """Entrée en jeu : avant, c'est l'écran de connexion ou le choix du personnage."""
        return next(event.at for event in self.events if event.kind == "zone")

    @property
    def difficulty(self):
        """Niveau de la zone la plus haute, 0 si aucune ne renseigne sur le personnage."""
        return max((int(event.values[0]) for event in self.events
                    if event.kind == "zone" and game.played.kind_of(event.values[1]) not in ("hideout", "town")), default=0)

    @property
    def end(self):
        return self.events[-1].at


def scan(path):
    """Découper en connexions tout ce qui précède le lancement en cours. Ne touche pas à la base."""
    logins, offset, last = [Login([], Counter())], 0, None
    until = gamelog.last_launch(path)
    while offset < until:
        events, following = gamelog.read(path, offset, until)
        if following == offset:
            break
        offset = following
        for event in events:
            if event.kind in ("open", "login"):
                if last:  # garder l'heure de la dernière ligne avant un plantage
                    logins[-1].events.append(last)
                logins.append(Login([], Counter()))
            last = None if event.kind else event
            if event.kind:
                logins[-1].events.append(event)
            if event.kind in ("level", "death"):
                logins[-1].names[event.values[0].lower()] += 1
    return [login for login in logins if any(event.kind == "zone" for event in login.events)]


def found(logins):
    """Personnages montés au moins trois fois de niveau dans le journal, le plus récent d'abord.

    Un coéquipier régulier peut y figurer : c'est au joueur de choisir les siens.
    """
    result, times = {}, Counter()
    for login in logins:
        for event in login.events:
            if event.kind == "level":
                name, title, level = event.values
                times[name] += 1
                result.pop(name, None)
                result[name] = Found(name, title, int(level))
    return [seen for seen in reversed(result.values()) if times[seen.name] >= 3]


def proposed(store):
    """Ceux de found() que le joueur n'a ni ajoutés ni écartés."""
    known = {row["name"].lower() for row in store.rows("SELECT name FROM characters")} | {*store.get("dismissed", [])}
    return [seen for seen in store.get("found") or [] if seen[0].lower() not in known]


def dismiss(store, name):
    """Ne plus proposer ce nom. « + Ajouter » permet toujours de le créer."""
    with store.db:
        store.set("dismissed", sorted({*store.get("dismissed", []), name.lower()}))


def owners(logins, created, current):
    """Nom en minuscules du personnage de chaque connexion, ou None. current est celui joué ensuite."""
    known = created | {seen.name.lower() for seen in found(logins)}
    levels = {}  # avant sa première montée connue, un personnage avait le niveau d'en dessous
    for login in logins:
        for event in login.events:
            if event.kind == "level":
                levels.setdefault(event.values[0].lower(), int(event.values[2]) - 1)

    result, able = [], []
    for login in logins:
        names = [name for name, _ in login.names.most_common()]
        fits = {name for name in known if levels.get(name, 100) + REACH >= login.difficulty}
        sure = [name for name in fits if name in levels]
        result.append(next((name for name in names if name in created), None) or (names or [None])[0]
                      or (sure[0] if len(sure) == 1 else None))
        able.append(fits)
        for event in login.events:
            if event.kind == "level":
                levels[event.values[0].lower()] = int(event.values[2])

    before = None
    for i, name in enumerate(result):
        if name is None:
            after = next((other for other in result[i:] if other), current)
            result[i] = before if before == after and before in able[i] else None
        before = name or before
    return result


def add(store, logins, current):
    """Ajouter les connexions des personnages créés. Renvoie les secondes laissées sans personnage."""
    created = {row["name"].lower(): row["id"] for row in store.rows("SELECT id,name FROM characters")}
    unknown = 0
    with store.db:
        store.db.executemany("INSERT OR IGNORE INTO closes VALUES(?)", [
            (event.at,) for login in logins for event in login.events if event.kind == "close"])
        for login, name in zip(logins, owners(logins, created.keys(), current.lower())):
            if name is None:
                unknown += login.end - login.entry
            elif name in created and not store.row(
                    "SELECT 1 FROM stays WHERE started<? AND coalesce(ended,started)>?", login.end, login.start):
                tracker = Tracker(store, dict(character=created[name]))
                for event in login.events:
                    tracker.handle(event)
                tracker.leave(login.end)
    return unknown
