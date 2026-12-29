"""Onglet Historique : les jours joués, et le bilan de l'un d'eux."""

from .. import prices, stats
from .tab import Tab
from .texts import amount, day_name, duration, plural
from .widgets import DIM, GOLD, GREEN, RED, TEXT

DAYS = 30  # jours affichés d'abord, puis à chaque demande


class History(Tab):
    day = None  # bornes du jour affiché
    days = DAYS

    def enter(self):
        self.day, self.days = None, DAYS

    def draw(self):
        page, now, viewed = self.page, self.app.now(), self.app.viewed
        character = viewed or self.app.character()["id"]
        if self.day:
            start, end = self.day
            page.text(20, 98, "‹ Tous les jours", 10, GREEN, click=lambda: self.change(day=None))
            page.text(20 + page.width, 98, day_name(start), 10, TEXT, True, "ne")
            return self.app.summary.draw(stats.summarize(self.store, character, start, end, now), 126)
        y = 98
        if viewed:
            page.text(20, y, "‹ " + self.app.character(viewed)["name"], 10, GREEN,
                      click=lambda: self.app.show("character", viewed))
            y += 28
        days = stats.days(self.store, character, now)
        for start, end, seconds, maps in days[:self.days]:
            click = lambda start=start, end=end: self.change(day=(start, end))
            data, reached = stats.summarize(self.store, character, start, end, now), stats.reached(self.store, character, start, end)
            page.box(20, y, page.width, 82, click=click)
            page.text(34, y + 10, day_name(start), 10, TEXT, True, click=click)
            page.text(20 + page.width - 14, y + 10, " · ".join(filter(None, (reached, duration(seconds)))), 10, DIM,
                      anchor="ne", click=click)
            divines = prices.divines(prices.worth(data.loot).chaos)
            hour, _ = stats.loot_rates(data, divines)
            for i, (label, value, color) in enumerate((
                    ("Maps", str(maps) if maps or not data.kinds["other"] else "Actes", GREEN if maps else TEXT),
                    ("Morts", str(data.deaths), TEXT),
                    ("XP gagnée", amount(data.xp, True), RED if (data.xp or 0) < 0 else TEXT),
                    ("XP / heure", amount(data.xp_hour), TEXT),
                    ("Loot", prices.amount(divines, "div") if data.loot else "—", GOLD if data.loot else TEXT),
                    ("Loot / heure", "—" if hour is None else prices.amount(hour, "div"), TEXT))):
                x = 34 + i * (page.width - 20) / 6
                page.text(x, y + 36, label, 8, DIM, click=click)
                page.text(x, y + 52, value, 10, color, click=click)
            y += 90
        if len(days) > self.days:
            def more():
                self.days += DAYS
                self.app.draw()
            page.button(20, y, page.width, f"Afficher {plural(min(DAYS, len(days) - self.days), 'jour')} de plus", more)
            y += 36
        if not days:
            page.text(20, y, "Tes journées de jeu apparaîtront ici.", 11, DIM)
        return y + 20
