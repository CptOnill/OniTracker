"""Page de lancement : trouver à quel jeu joue le joueur, rattraper son journal, et demander qui joue."""

import os
import threading
import time
from typing import NamedTuple

from .. import game, gamelog, history
from ..store import SHARED, Store
from .character import CharacterForm
from .tab import Part
from .texts import SCANNING, TEAMMATES
from .widgets import BG, DIM, GREEN, LINE, TEXT


class Opening(NamedTuple):
    """Sur quoi ouvrir la fenêtre."""
    game: str
    character: int | None = None  # s'il est déjà choisi
    sure: bool = True             # False : proposer aussi l'autre jeu
    adding: str | None = None     # ajouter un personnage : son nom, "" s'il reste à écrire


def first(folder, opened):
    """Au lancement d'OniTracker : le jeu ouvert, sinon le seul auquel le joueur joue, sinon lui demander."""
    store = Store(folder / SHARED)
    last, same = store.get("game", [*game.GAMES][-1]), resumed(store)
    store.db.close()
    if same:
        return Opening(last)
    known, characters = [], []  # jeux où le joueur joue, une fois chacun, puis une fois par personnage
    for name in game.GAMES:
        store = visit(folder, name)
        if store:
            known.append(name)
            characters += [name for _ in ranked(store)]
            store.db.close()
    for names in (opened, known, characters):  # un seul personnage : un seul jeu possible
        if len(names) == 1:
            return Opening(*names)
    return Opening(last, sure=False)


def resumed(store):
    """Vrai si une mise à jour vient de rouvrir OniTracker : reprendre le même jeu et le même personnage."""
    return time.time() - (store.get("updated") or 0) < 300


def visit(folder, name):
    """Base de ce jeu, ou None si rien ne montre que le joueur y joue."""
    one = game.GAMES[name]
    path, log = folder / game.own(SHARED, one), gamelog.find(one)
    if not log and not path.exists():
        return None
    store = Store(path, folder / SHARED)
    if log or ranked(store):
        return store
    store.db.close()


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
        self.far = visit(app.folder, self.other)  # base de l'autre jeu
        self.seeking = 0  # journaux où des noms sont cherchés
        if waiting:
            self.seek(self.store, game.played)
        if self.far:
            self.seek(self.far, game.GAMES[self.other])

    def seek(self, store, one):
        """Relever les noms écrits dans le journal de ce jeu, la première fois, sans bloquer la fenêtre."""
        path = store.get("log") or gamelog.find(one)

        def run():
            try:
                found = history.found(history.scan(path))
            except OSError:
                found = None
            self.app.heard.put((self.sought, (store, found)))
        if path and store.get("found") is None:
            self.seeking += 1
            threading.Thread(target=run, daemon=True).start()

    def sought(self, store, found):
        self.seeking -= 1
        with store.db:
            store.set("found", found)
        self.app.stale = True
        if self.app.loading:
            self.app.draw()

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
        page, app, news, y = self.page, self.app, self.app.news, 72
        last, asking = self.tracker.state["character"], not app.opening.sure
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
            page.text(20 + page.width, y + (41 if asking else 6), "+ Ajouter", 10, GREEN, anchor="ne", click=lambda: CharacterForm(app))
            y += 68 if asking else 40
            for row in ranked(self.store):
                app.person(y, row["name"], row["title"], row["league"], row["level"],
                           "Continuer" if row["id"] == last else "Jouer", lambda row=row: self.pick(row["id"]),
                           outline=GREEN if row["id"] == last else LINE)
                y += 54
            y = app.propose(y, self.store, lambda name: CharacterForm(app, name=name)) + 8
            if asking:
                y = self.draw_other(y) + 8
            shown = [self.store, self.far] if asking and self.far else [self.store]
            note = SCANNING if self.seeking else TEAMMATES if any(map(history.proposed, shown)) else ""
            if note:
                y = page.under(page.text(20, y, note, 9, DIM, width=page.width)) + 12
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
        page.text(20 + page.width, y + 1, "+ Ajouter", 10, GREEN, anchor="ne", click=lambda: app.follow(Opening(self.other, adding="")))
        y += 28
        for row in ranked(self.far) if self.far else []:
            app.person(y, row["name"], row["title"], row["league"], row["level"], "Jouer",
                       lambda row=row: app.follow(Opening(self.other, row["id"])))
            y += 54
        return app.propose(y, self.far, lambda name: app.follow(Opening(self.other, adding=name))) if self.far else y
