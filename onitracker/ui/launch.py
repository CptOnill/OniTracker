"""Page de lancement : trouver à quel jeu joue le joueur, rattraper son journal, et demander qui joue."""

import os
import time
from typing import NamedTuple

from .. import game, gamelog
from ..store import SHARED, Store
from .character import CharacterForm
from .tab import Part
from .widgets import BG, DIM, GREEN, LINE, TEXT


class Opening(NamedTuple):
    """Sur quoi ouvrir la fenêtre."""
    game: str
    character: int | None = None  # s'il est déjà choisi
    sure: bool = True             # False : proposer aussi l'autre jeu
    adding: bool = False          # ajouter un personnage


def first(folder, opened):
    """Au lancement d'OniTracker : le jeu ouvert, sinon le seul auquel le joueur joue, sinon lui demander."""
    store = Store(folder / SHARED)
    last, same = store.get("game", [*game.GAMES][-1]), resumed(store)
    store.db.close()
    if same:
        return Opening(last)
    known = {name: rows for name in game.GAMES if (rows := people(folder, name)) is not None}
    alone = [name for name, rows in known.items() for _ in rows]  # un seul personnage, un seul jeu possible
    for names in (opened, [*known], alone):
        if len(names) == 1:
            return Opening(*names)
    return Opening(last, sure=False)


def resumed(store):
    """Vrai si une mise à jour vient de rouvrir OniTracker : reprendre le même jeu et le même personnage."""
    return time.time() - (store.get("updated") or 0) < 300


def people(folder, name):
    """Personnages créés dans ce jeu, ou None si rien ne montre que le joueur y joue."""
    one, rows = game.GAMES[name], []
    path = folder / game.own(SHARED, one)
    if path.exists():
        store = Store(path)
        rows = ranked(store)
        store.db.close()
    return rows if rows or gamelog.find(one) else None


def ranked(store):
    """Les personnages, le dernier joué d'abord."""
    return store.rows("SELECT * FROM people ORDER BY id IS NOT ?, level DESC, name", store.get("tracker", {}).get("character"))


class Launch(Part):
    def __init__(self, app, picked, waiting):
        super().__init__(app)
        self.picked = picked    # personnage à suivre
        self.waiting = waiting  # il reste à dire qui joue
        self.left = 0    # retard à rattraper dans le journal, en octets
        self.behind = 0  # ce retard, au départ
        self.other = game.other()
        self.others = people(app.folder, self.other)  # personnages de l'autre jeu

    def catch_up(self):
        """Rattraper le journal, puis attendre le choix du personnage.

        Ce qui précède le lancement reste au dernier personnage joué, sauf la connexion en cours, que play() donne à
        celui qui est choisi. Ce qui s'écrit ensuite n'est lu qu'après le choix.
        """
        path, self.left = self.store.get("log"), 0
        try:
            if path and self.tracker.poll(path):
                self.left = max(1, os.path.getsize(path) - self.tracker.state["offset"])
        except OSError:  # tick() le signalera
            pass
        self.behind = max(self.behind, self.left)
        if self.left:
            if time.time() - self.app.drawn > .1:
                self.app.draw()
            self.app.root.after(1, self.catch_up)
        elif self.waiting:
            self.app.draw()
        else:
            self.app.begin(self.picked)

    def pick(self, character):
        self.picked, self.waiting = character, False
        if self.left:
            self.app.draw()
        else:
            self.app.begin(character)

    def draw(self):
        """Une ligne par personnage, le dernier joué d'abord, et l'avancement du journal s'il est en retard."""
        page, news, y, last, asking = self.page, self.app.news, 72, self.tracker.state["character"], not self.app.opening.sure
        x = max(20 + page.width / 2, 330)  # au milieu, sans toucher le logo si la fenêtre est étroite
        if news.update and not news.updating:
            page.text(x, 18, news.answer, 10, GREEN, True, "center")
            page.box(x - 60, 31, 120, 28, GREEN, GREEN, click=news.upgrade)
            page.text(x, 45, "Mettre à jour", 10, BG, True, "center", news.upgrade)
        else:
            page.text(x, 30, news.answer, 10, DIM, anchor="center")
        if self.waiting:
            page.text(20, y, "Qui joues-tu ?", 16, TEXT, True)
            if asking:
                page.text(20, y + 40, game.played.TITLE, 11, TEXT, True)
            page.text(20 + page.width, y + (41 if asking else 6), "+ Ajouter", 10, GREEN, anchor="ne", click=lambda: CharacterForm(self.app))
            y += 68 if asking else 40
            for row in ranked(self.store):
                self.app.person(y, row["name"], row["title"], row["league"], row["level"],
                                "Continuer" if row["id"] == last else "Jouer", lambda row=row: self.pick(row["id"]),
                                outline=GREEN if row["id"] == last else LINE)
                y += 54
            y += 8
            if asking:
                y = self.draw_other(y) + 8
        if self.left:
            share = 1 - self.left / self.behind
            page.text(20, y, f"Lecture du journal du jeu… {share:.0%}".replace("%", " %"), 10, DIM)
            page.bar(20, y + 24, page.width, 6, LINE)
            page.bar(20, y + 24, page.width * share, 6, GREEN)
            y += 40
        return y

    def draw_other(self, y):
        """Les personnages de l'autre jeu : en choisir un rouvre la fenêtre sur ce jeu."""
        page, app = self.page, self.app
        page.text(20, y, game.GAMES[self.other].TITLE, 11, TEXT, True)
        page.text(20 + page.width, y + 1, "+ Ajouter", 10, GREEN, anchor="ne", click=lambda: app.follow(Opening(self.other, adding=True)))
        y += 28
        for row in self.others or []:
            app.person(y, row["name"], row["title"], row["league"], row["level"], "Jouer",
                       lambda row=row: app.follow(Opening(self.other, row["id"])))
            y += 54
        return y
