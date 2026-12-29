"""Bilan d'une période : chiffres, répartition du temps, loot et maps. Commun aux onglets Mapping et Historique."""

import tkinter as tk
from datetime import datetime
from tkinter import messagebox, ttk

from .. import game, loot, names, prices, stats
from .form import Form
from .tab import Part
from .texts import amount, clock, duration, plural
from .widgets import BG, CARD, COLORS, DIM, GOLD, GREEN, LINE, RED, TEXT

LABELS = {"map": "Map", "hideout": "Hideout", "town": "Ville", "other": "Autre"}
# Ce que le joueur peut ranger et masquer, dans l'ordre de départ. Ces noms sont enregistrés dans ses réglages.
PARTS = "Chiffres", "Répartition du temps", "Loot", "Maps"
CARDS = ("Temps de jeu", "Maps", "Morts", "Temps en map", "Moyenne par map", "Niveau suivant", "XP gagnée", "XP / heure",
         "XP / map", "Loot", "Loot / heure", "Loot / map")


def known(kind):
    """Noms des blocs ("parts") ou des cases ("cards") du jeu suivi."""
    return PARTS if kind == "parts" else (*CARDS, *game.played.COUNTED)


def layout(store, kind):
    """Ordre choisi par le joueur, et noms masqués. Un nom ajouté depuis par une mise à jour se place à la fin."""
    saved = store.get(kind, {"order": [], "hidden": []})
    return list(dict.fromkeys([*saved["order"], *known(kind)])), set(saved["hidden"])


class Summary(Part):
    open = False  # loot affiché en entier

    def shown(self, kind, available):
        """Parmi ces éléments {nom: contenu}, ceux à afficher, dans l'ordre du joueur."""
        order, hidden = layout(self.store, kind)
        return [available[name] for name in order if name in available and name not in hidden]

    def draw(self, data, y):
        for part in self.shown("parts", {"Chiffres": self.draw_cards, "Répartition du temps": self.draw_time,
                                         "Loot": self.draw_loot, "Maps": self.draw_maps}):
            y = part(data, y)
        return y

    def draw_cards(self, data, y):
        mapping = data.kinds["map"]
        cards = (("Temps de jeu", duration(data.seconds), TEXT), ("Maps", str(len(data.runs)), TEXT),
                 ("Morts", str(data.deaths), TEXT),
                 ("Temps en map", duration(mapping), GREEN), ("Moyenne par map", clock(data.average), TEXT),
                 ("Niveau suivant", duration(data.remaining), TEXT),
                 ("XP gagnée", amount(data.xp, True), RED if (data.xp or 0) < 0 else GREEN),
                 ("XP / heure", amount(data.xp_hour), TEXT),
                 ("XP / map", amount(self.xp_per_map(data), True), TEXT))
        if data.loot:
            divines = prices.divines(prices.worth(data.loot).chaos)
            hour, each = ("—" if rate is None else prices.amount(rate, "div") for rate in stats.loot_rates(data, divines))
            cards += (("Loot", prices.amount(divines, "div"), GOLD),
                      ("Loot / heure", hour, TEXT),
                      ("Loot / map", each, TEXT))
        cards = {card[0]: card for card in cards}
        counts = loot.counted(data.loot)
        if any(counts.values()):
            for kind, count in counts.items():
                _, each = stats.loot_rates(data, count)
                cards[kind] = kind if each is None else f"{kind} {each:.1f}/map".replace(".", ","), str(count), TEXT
        cards = self.shown("cards", cards)
        return self.page.cards(y, cards) + 10 if cards else y

    def draw_time(self, data, y):
        page = self.page
        page.text(20, y, "Répartition du temps", 11, TEXT, True)
        if data.afk:
            page.text(20 + page.width, y + 2, f"AFK {clock(data.afk)}, retiré du temps de jeu", 9, COLORS["afk"], anchor="ne")
        y += 28
        page.bar(20, y, page.width, 6, LINE)
        x, legend = 20, 20
        for kind, seconds in data.kinds.items():
            if data.seconds and seconds:
                share = seconds / data.seconds
                page.bar(x, y, share * page.width, 6, COLORS[kind])
                item = page.text(legend, y + 13, f"{LABELS[kind]} {share:.0%}".replace("%", " %"), 9, COLORS[kind])
                x, legend = x + share * page.width, page.beside(item) + 16
        return y + 44

    def draw_maps(self, data, y):
        page = self.page
        page.text(20, y, "Maps", 11, TEXT, True)
        right = 20 + page.width
        for title, offset in (("XP", 120), ("Morts", 70), ("Durée", 0)):
            page.text(right - offset, y + 3, title, 9, DIM, anchor="ne")
        y += 26
        for run in data.runs:
            page.rule(y)
            page.text(20, y + 7, f"{datetime.fromtimestamp(run.started):%H:%M}", 10, DIM)
            page.text(64, y + 7, run.name, 10)
            page.text(right - 120, y + 7, amount(run.xp, True), 10, RED if (run.xp or 0) < 0 else DIM, anchor="ne")
            page.text(right - 70, y + 7, run.deaths or "", 10, RED, anchor="ne")
            page.text(right, y + 7, clock(run.seconds), 10, anchor="ne")
            y += 32
            if run.loot:
                item = page.text(64, y - 5, self.recap(run.loot, self.open), 9, DIM, width=page.width - 74)
                hauls = [haul for haul in data.hauls if haul.run == run.id]
                page.text(right, y - 7, "×", 12, DIM, anchor="ne",
                          click=lambda hauls=hauls, name=run.name: self.clear_loot(hauls, f"dans {name}"))
                y = page.under(item) + 7
        if not data.runs:
            page.text(20, y, "Aucune map sur cette période.", 10, DIM)
            y += 24
        return y + 12

    def draw_loot(self, data, y):
        """Valeur du loot, puis une case par objet : tous si la partie est ouverte, sinon selon le réglage."""
        if not data.loot:
            return y

        def toggle():
            self.open = not self.open
            self.app.draw()
        page, right, total = self.page, 20 + self.page.width, prices.worth(data.loot)
        page.text(20, y, "Loot", 11, TEXT, True)
        page.text(right, y + 2, "Réduire" if self.open else "Tout afficher", 9, GREEN, anchor="ne", click=toggle)
        if self.open:
            page.text(right - 70, y + 2, "Tout supprimer", 9, DIM, anchor="ne",
                      click=lambda: self.clear_loot(data.hauls, "sur cette période"))
        y += 28
        page.box(20, y, page.width, 58, click=toggle)
        page.text(32, y + 8, f"Valeur estimée · {plural(len(data.loot), 'objet')}", 9, DIM, click=toggle)
        page.text(32, y + 25, prices.show(total.chaos), 15, GOLD, True, click=toggle)
        incomplete = sum(pile.count is None or not pile.name for pile in data.loot)
        page.text(right - 12, y + 8, f"Prix du {datetime.fromtimestamp(prices.current().at):%d/%m à %H:%M}", 9, DIM, anchor="ne", click=toggle)
        page.text(right - 12, y + 31, f"{plural(incomplete, 'objet')} à compléter" if incomplete else
                  f"{total.unknown} sans prix" if total.unknown else "", 9, GOLD if incomplete else DIM,
                  anchor="ne", click=toggle)
        y += 66
        if self.open:
            piles = sorted(data.loot, key=lambda pile: (bool(pile.count and pile.name), -(prices.value(pile) or 0)))
        else:
            piles = self.precious(data.loot)
        w = (page.width - 8) / 2
        for i, pile in enumerate(piles):
            x, top, click = 20 + i % 2 * (w + 8), y + i // 2 * 52, lambda pile=pile: ItemForm(self.app, pile)
            page.box(x, top, w, 44, click=click)
            page.picture(x + 8, top + 6, self.app.icon(pile), click)
            mark = names.numeral(pile.name or "")
            for dx, dy, color in ((-1, 0, BG), (1, 0, BG), (0, -1, BG), (0, 1, BG), (0, 0, "white")):
                page.text(x + 41 + dx, top + 40 + dy, mark, 8, color, True, "se", click)
            page.text(x + 48, top + 5, pile.count or "?", 12, TEXT if pile.count else GOLD, True, click=click)
            page.text(x + 48, top + 25, pile.name or "À nommer", 9, DIM if pile.name else GOLD, click=click)
            if prices.value(pile) is not None:
                page.text(x + w - 10, top + 8, prices.show(prices.value(pile)), 9, GOLD, anchor="ne", click=click)
        return y + (len(piles) + 1) // 2 * 52 + 12

    def precious(self, piles):
        """Objets montrés quand le loot est réduit, selon le réglage."""
        least = self.store.get("reduced")
        return [] if least is None else prices.precious(piles, least)

    def recap(self, piles, everything=False):
        """Loot sur une ligne : sa valeur, puis tous ses objets ou seulement ceux de la vue réduite."""
        total = prices.worth(piles)
        chosen = piles if everything else self.precious(piles)
        result = [prices.show(total.chaos)] + [f"{pile.count or '?'} {pile.name}" for pile in chosen if pile.name]
        if total.unknown:
            result.append(f"{total.unknown} sans prix")
        return " · ".join(result)

    def clear_loot(self, hauls, where):
        if messagebox.askyesno("Supprimer ce loot ?", f"Supprimer tout le loot relevé {where} ?\n\nL'XP, les maps et les "
                               "noms des objets sont gardés.", icon="warning", default="no", parent=self.app.root):
            with self.store.db:
                for haul in hauls:
                    loot.delete(self.store, haul.id)
            self.app.draw()

    @staticmethod
    def xp_per_map(data):
        known = [run.xp for run in data.runs if run.xp is not None]
        return sum(known) / len(known) if known else None


class ItemForm(Form):
    """Petite fenêtre pour nommer un objet du loot, et compléter une quantité illisible."""

    def __init__(self, app, pile):
        window = tk.Toplevel(app.root, bg=BG)
        super().__init__(app, window)
        self.window, self.pile = window, pile
        window.title("Nommer l'objet")
        window.transient(app.root)
        window.resizable(False, False)
        window.geometry(f"+{app.root.winfo_rootx() + app.px(40)}+{app.root.winfo_rooty() + app.px(200)}")
        window.bind("<Escape>", lambda _: window.destroy())
        window.bind("<Return>", lambda _: self.confirm())
        self.pack(padx=app.px(20), pady=app.px(16))
        tk.Label(self, image=app.icon(pile), bg=BG).pack(anchor="w")
        tk.Label(self, text="Nom : tape quelques lettres, puis ouvre la liste", bg=BG, fg=DIM, font=self.font(9)).pack(anchor="w")
        self.name = ttk.Combobox(self, font=self.font(11), width=30)
        self.name.configure(postcommand=lambda: self.name.configure(values=loot.names(self.store, self.name.get())))
        self.name.set(pile.name or "")
        self.name.pack(fill="x", pady=app.px(8))
        self.count = None
        if pile.count is None:
            tk.Label(self, text="Quantité vue en jeu", bg=BG, fg=DIM, font=self.font(9)).pack(anchor="w")
            self.count = tk.Entry(self, bg=CARD, fg=TEXT, insertbackground=TEXT, relief="flat", font=self.font(11))
            self.count.pack(fill="x", pady=app.px(8), ipady=app.px(4))
        self.button(self, "Enregistrer", self.confirm).pack(anchor="e")
        self.name.focus_set()
        window.grab_set()

    def confirm(self):
        with self.store.db:
            loot.rename(self.store, self.pile.item, self.name.get())
            if self.count and self.count.get().strip().isdigit():
                loot.complete(self.store, self.pile.id, int(self.count.get()))
        self.window.destroy()
        self.app.draw()
