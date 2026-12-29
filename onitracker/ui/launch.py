"""Page de lancement : rattraper le journal du jeu, et demander qui joue."""

import os
import time

from .character import CharacterForm
from .tab import Part
from .widgets import BG, DIM, GREEN, LINE, TEXT


class Launch(Part):
    def __init__(self, app, picked, waiting):
        super().__init__(app)
        self.picked = picked    # personnage à suivre
        self.waiting = waiting  # il reste à dire qui joue
        self.left = 0    # retard à rattraper dans le journal, en octets
        self.behind = 0  # ce retard, au départ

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
        page, news, y, last = self.page, self.app.news, 72, self.tracker.state["character"]
        x = max(20 + page.width / 2, 330)  # au milieu, sans toucher le logo si la fenêtre est étroite
        if news.update and not news.updating:
            page.text(x, 18, news.answer, 10, GREEN, True, "center")
            page.box(x - 60, 31, 120, 28, GREEN, GREEN, click=news.upgrade)
            page.text(x, 45, "Mettre à jour", 10, BG, True, "center", news.upgrade)
        else:
            page.text(x, 30, news.answer, 10, DIM, anchor="center")
        if self.waiting:
            page.text(20, y, "Qui joues-tu ?", 16, TEXT, True)
            page.text(20 + page.width, y + 6, "+ Ajouter", 10, GREEN, anchor="ne", click=lambda: CharacterForm(self.app))
            y += 40
            for row in self.store.rows("SELECT * FROM people ORDER BY id IS NOT ?, level DESC, name", last):
                self.app.person(y, row["name"], row["title"], row["league"], row["level"],
                                "Continuer" if row["id"] == last else "Jouer", lambda row=row: self.pick(row["id"]),
                                outline=GREEN if row["id"] == last else LINE)
                y += 54
            y += 8
        if self.left:
            share = 1 - self.left / self.behind
            page.text(20, y, f"Lecture du journal du jeu… {share:.0%}".replace("%", " %"), 10, DIM)
            page.bar(20, y + 24, page.width, 6, LINE)
            page.bar(20, y + 24, page.width * share, 6, GREEN)
            y += 40
        return y
