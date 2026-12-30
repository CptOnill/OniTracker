"""Onglet Loot : les currency du joueur, et les tablettes trouvées en map."""

from .. import game, loot, names, stats
from .currency import SPANS, Currency
from .tab import Tab
from .widgets import DIM, LINE, TEXT


class Loot(Tab):
    part = "Currency"

    def __init__(self, app):
        super().__init__(app)
        self.parts = {"Currency": Currency(app), "Tablets": Tablets(app)}

    def draw(self):
        if "Tablets" not in game.played.COUNTED:
            return self.parts["Currency"].draw(98)
        self.page.choices(98, self.part, lambda part: self.change(part=part), **{part: part for part in self.parts})
        return self.parts[self.part].draw(140)


class Tablets(Tab):
    """Nombre de tablettes de chaque type, d'après l'inventaire relevé en sortie de map."""
    span = "session"

    def draw(self, y):
        page, who = self.page, self.app.character()["id"]
        page.choices(y, self.span, lambda span: self.change(span=span), **SPANS)
        hauls = loot.between(self.store, who, stats.span_start(self.store, who, self.span, self.app.now()), float("inf"))
        maps = len({haul.run for haul in hauls if haul.counted})
        # Les types ordinaires sont toujours montrés ; une tablette unique, une fois trouvée.
        counts = dict.fromkeys((name for name, _ in names.catalog() if name.endswith(" Tablet")), 0)
        counts |= {pile.name: pile.count for pile in loot.of("Tablets", loot.total(loot.gains(self.store, who, hauls))) if pile.count}
        total, rate = sum(counts.values()), lambda count: f"{count / maps:.2f}".replace(".", ",") if maps else "—"
        y = page.cards(y + 40, (("Tablets trouvées", str(total), TEXT), ("Tablets / map", rate(total), TEXT),
                                ("Maps relevées", str(maps), TEXT))) + 10
        page.text(20, y, "Par type", 11, TEXT, True)
        right = 20 + page.width
        page.text(right - 12, y + 2, "Par map", 9, DIM, anchor="ne")
        y += 28
        for name, count in sorted(counts.items(), key=lambda one: (-one[1], one[0])):
            page.box(20, y, page.width, 42, outline=LINE)
            page.picture(28, y + 5, self.app.icon(loot.Pile(name, name, b"", None)))
            page.text(70, y + 12, name, 10, TEXT if count else DIM)
            page.text(right - 84, y + 11, str(count), 11, TEXT if count else DIM, True, "ne")
            page.text(right - 12, y + 12, rate(count) if count else "—", 10, DIM, anchor="ne")
            y += 46
        item = page.text(20, y + 4, "Comptées dans ton inventaire, au relevé de sortie de map.", 9, DIM, width=page.width)
        return page.under(item) + 8
