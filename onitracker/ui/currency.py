"""Partie Currency de l'onglet Loot : ce que possède le joueur, son PnL, un graphe par currency et les mouvements."""

import tkinter as tk
from bisect import bisect_right
from datetime import datetime
from tkinter import ttk

from .. import currency, game, loot, prices, stash, stats
from .tab import Tab
from .texts import amount
from .widgets import BG, CARD, DIM, EDGE, FONT, GOLD, GREEN, LINE, RED, TEXT, Page

ROWS = 10   # mouvements affichés d'abord
SPANS = {"session": "Session", "today": "Aujourd'hui", "all": "Depuis le début"}
LISTED = 8  # currency visibles sans faire défiler leur liste


class Currency(Tab):
    span = "session"
    chart = None  # graphe ouvert : un nom, ou "" pour la valeur
    shown = None  # place du graphe dans la liste
    wide = False  # tous les mouvements affichés, en entier

    def __init__(self, app):
        """La liste et le champ de recherche sont gardés d'un affichage à l'autre, pour ne pas couper la frappe."""
        super().__init__(app)
        px = app.px
        self.listed = Page(self.page, self.page.ratio, 23)
        style = ttk.Style(app.root)
        style.configure("List.Vertical.TScrollbar", background=EDGE, troughcolor=BG, bordercolor=BG, lightcolor=EDGE,
                        darkcolor=EDGE, arrowsize=px(10), relief="flat")
        style.layout("List.Vertical.TScrollbar", [("Vertical.Scrollbar.trough", {"sticky": "ns", "children": [
            ("Vertical.Scrollbar.thumb", {"expand": "1", "sticky": "nswe"})]})])
        style.map("List.Vertical.TScrollbar", background=[("disabled", BG), ("active", DIM)],
                  lightcolor=[("disabled", BG)], darkcolor=[("disabled", BG)])
        self.slide = ttk.Scrollbar(self.page, command=self.listed.yview, style="List.Vertical.TScrollbar")
        self.listed.configure(yscrollcommand=self.slide.set)
        self.sought = tk.StringVar()
        self.search = tk.Entry(self.page, textvariable=self.sought, bg=CARD, fg=TEXT, insertbackground=TEXT, relief="flat",
                               bd=0, highlightthickness=0, font=(FONT, -px(13)))
        hint = tk.Label(self.search, text="Rechercher", bg=CARD, fg=DIM, bd=0, padx=0, pady=0, font=(FONT, -px(13)),
                        cursor="xterm")
        hint.place(x=0, rely=.5, anchor="w")
        hint.bind("<Button-1>", lambda _: self.search.focus_set())
        self.search.bind("<Escape>", lambda _: self.sought.set(""))

        def seek(*_):
            if self.sought.get():
                hint.place_forget()
            else:
                hint.place(x=0, rely=.5, anchor="w")
            self.listed.yview_moveto(0)
            self.draw_list()
        self.sought.trace_add("write", seek)
        self.windows = [self.page.create_window(0, 0, window=widget, anchor="nw", state="hidden", tags="kept")
                        for widget in (self.listed, self.slide, self.search)]

    def draw(self, y):
        page, character, now, right = self.page, self.app.character(), self.app.now(), 20 + self.page.width
        stocks, gold = currency.history(self.store, character["league"]), currency.gold(self.store, character["league"])
        if not stocks:
            y = self.draw_gold(page, gold, y) if gold else y
            key = self.app.key("hotkey").name
            item = page.text(20, y + 2, f"Ouvre l'onglet currency de ton stash avec ton inventaire, puis appuie sur {key} : tes "
                             "currency s'afficheront ici. En survolant la barre d'XP, le même appui relève aussi l'XP."
                             if stash.layouts() else
                             f"Ouvre ton inventaire puis appuie sur {key} pour relever ton or. Le stash et le PnL de "
                             f"{game.played.TITLE} viendront quand GGG rouvrira l'accès à son API.", 11, DIM, width=page.width)
            return page.under(item)
        page.choices(y, self.span, lambda span: self.change(span=span), **SPANS)
        start = stats.span_start(self.store, character["id"], self.span, now)
        rows, profit = currency.rows(stocks, start), currency.profit(stocks, start)
        y, half = y + 40, (page.width - 8) / 2
        page.box(20, y, half, 74, outline=GREEN if self.chart == "" else LINE, click=lambda: self.open_chart(""))
        for x, label, chaos, color, signed in (
                (32, "Stash + inventaire", sum(row[5] or 0 for row in rows), GOLD, False),
                (40 + half, "PnL", None if profit is None else profit * prices.current().chaos["Divine Orb"],
                 TEXT if not profit else GREEN if profit > 0 else RED, True)):
            click = None if signed else lambda: self.open_chart("")
            if signed:
                page.box(28 + half, y, half, 74)
            form = prices.signed if signed else prices.amount
            page.text(x, y + 8, label, 9, DIM, click=click)
            page.text(x, y + 24, "—" if chaos is None else form(prices.divines(chaos), "div"), 16, color, True, click=click)
            page.text(x, y + 52, "" if chaos is None else form(chaos, "chaos") + ("" if signed else
                      f" · lu le {datetime.fromtimestamp(stocks[-1].at):%d/%m à %H:%M}"), 9, DIM, click=click)
        y += 82
        if self.chart == "":
            y = self.draw_chart(page, currency.course(stocks, "", start), y, lambda value: prices.amount(value, "div"))

        title = page.text(20, y + 7, "Mes currency", 11, TEXT, True)
        left = page.beside(title) + 16
        wide = min(right - left, 260)
        page.box(left, y + 2, wide, 30)
        self.held = rows, stocks, currency.since(gold, start), start
        self.draw_list()
        high = LISTED * 46
        for item, (x, top, w, h) in zip(self.windows, ((0, y + 40, right + 2, high), (right + 6, y + 40, 8, high - 4),
                                                       (left + 10, y + 7, wide - 20, 20))):
            page.coords(item, page.px(x), page.px(top))
            page.itemconfigure(item, width=page.px(w), height=page.px(h))
        page.keeping = True
        y += 40 + high
        moves = currency.moves(stocks, start)
        if not all(row[4] for row in rows):
            item = page.text(20, y, "« ? » : quantité illisible au dernier relevé, la précédente est gardée.", 9, DIM, width=page.width)
            y = page.under(item) + 6

        y += 8
        page.text(20, y, "Mouvements", 11, TEXT, True)
        page.text(right, y + 2, "Entre parenthèses : aux derniers prix", 9, DIM, anchor="ne")
        y, chaos = y + 26, prices.current().chaos
        for stock, gaps in moves if self.wide else moves[:ROWS]:
            page.rule(y)
            when = datetime.fromtimestamp(stock.at)
            page.text(20, y + 7, f"{when:%H:%M}" if self.span != "all" else f"{when:%d/%m}", 10, DIM)
            if stock.gain is None:  # deux ligues réunies avant la beta.59
                page.text(right, y + 7, "—", 10, DIM, anchor="ne")
            else:
                page.text(right, y + 7, prices.gap(stock.gain * chaos["Divine Orb"]), 10, GREEN if stock.gain > 0 else RED, anchor="ne")
            named = [f"{gap:+}\u00a0{name}".replace("-", "−", 1) + (
                f" ({prices.gap(gap * chaos[name])})".replace(" ", "\u00a0") if name in chaos else "")
                     for name, gap in gaps.items()]
            if len(named) > 4 and not self.wide:
                named[3:] = [f"{len(named) - 3}\u00a0autres"]
            item = page.text(64, y + 7, ", ".join(named), 10, width=page.width - 130)
            y = page.under(item) + 8
        if not moves:
            page.text(20, y, "Aucun sur cette période. Il faut deux relevés pour les voir.", 10, DIM)
            y += 24
        if len(moves) > ROWS or any(len(gaps) > 4 for _, gaps in moves):
            def toggle():
                self.wide = not self.wide
                self.app.draw()
            page.button(20, y + 8, page.width, "Réduire" if self.wide else "Tous les mouvements", toggle)
            y += 44
        return y

    def draw_list(self):
        """L'or puis chaque currency, de la plus chère à la moins chère, ou seulement celles recherchées."""
        rows, stocks, gold, start = self.held
        page, words, y, self.shown = self.listed, self.sought.get().lower().split(), 0, None
        page.width = self.page.width
        right, found = 20 + page.width, lambda name: all(word in name.lower() for word in words)
        page.clear()
        if gold and found("Or"):
            y = self.draw_gold(page, gold, y)
        for name, inside, bag, gap, sure, value in rows:
            if not found(name):
                continue
            click = lambda name=name: self.open_chart(name)
            here, top = name == self.chart, y
            page.box(20, y, page.width, 42, outline=GREEN if here else LINE, click=click)
            page.picture(28, y + 5, self.app.icon(loot.Pile(name, name, b"", None)), click)
            page.text(70, y + 5 if bag else y + 12, name, 10, click=click)
            if bag:
                page.text(70, y + 23, f"{inside} dans le stash + {bag} sur toi", 8, DIM, click=click)
            page.text(right - 128, y + 11, f"{inside + bag}" + ("" if sure else " ?"), 11, TEXT if sure else GOLD, True, "ne", click)
            page.text(right - 84, y + 12, f"{gap:+}".replace("-", "−") if gap else "", 10, GREEN if gap > 0 else RED, anchor="ne",
                      click=click)
            page.text(right - 12, y + 12, "—" if value is None else prices.short(value), 10, GOLD, anchor="ne", click=click)
            y += 46
            if here:
                y = self.draw_chart(page, currency.course(stocks, name, start), y, lambda value: f"{value:g}")
                self.shown = top, y
        if not y:
            page.text(20, 8, "Aucune currency à ce nom.", 10, DIM)
        page.configure(scrollregion=(0, 0, 1, page.px(max(y, 46))))

    def draw_gold(self, page, points, y):
        """L'or du joueur et son évolution. Renvoie le bas de la ligne, ou de son graphe s'il est ouvert."""
        click, right, count = lambda: self.open_chart("Or"), 20 + page.width, points[-1][1]
        whole = lambda value: f"{value:,}".replace(",", " ").replace("-", "−")
        page.box(20, y, page.width, 42, outline=GREEN if self.chart == "Or" else LINE, click=click)
        for radius, color in ((11, "#8a6a1f"), (9, GOLD), (5, "#d9a92f")):
            page.disc(44, y + 21, radius, color, click)
        page.text(70, y + 12, "Or", 10, click=click)
        gap = count - points[0][1]
        page.text(right - 128, y + 11, whole(count), 11, TEXT, True, "ne", click)
        if gap:
            page.text(right - 12, y + 12, ("+" if gap > 0 else "") + whole(gap), 10, GREEN if gap > 0 else RED, anchor="ne", click=click)
        y += 46
        return self.draw_chart(page, points, y, amount, whole) if self.chart == "Or" else y

    def open_chart(self, name):
        """Un deuxième clic referme le graphe."""
        self.chart = None if name == self.chart else name
        self.app.draw()
        if self.chart and self.shown:  # faire défiler la liste juste assez pour voir le graphe
            top, bottom = map(self.page.px, self.shown)
            whole, high, seen = self.listed.bbox("all")[3], self.page.px(LISTED * 46), self.listed.canvasy(0)
            if bottom > seen + high:
                self.listed.yview_moveto(min(bottom - high + self.page.px(23), top) / whole)

    def draw_chart(self, page, points, y, form, exact=None):
        """Petit graphe en marches : une quantité ne change que d'un relevé à l'autre.

        Au survol, la quantité et la date à cet instant. exact l'écrit en entier si form l'abrège.
        """
        right, high = 20 + page.width, 96
        page.box(20, y, page.width, high)
        if len(points) < 2:
            page.text(20 + page.width / 2, y + high / 2, "Le graphe apparaîtra au prochain relevé.", 9, DIM, anchor="center")
            return y + high + 8
        times, values = zip(*points)
        low, top = min(values), max(values)
        across = lambda at: 90 + (at - times[0]) / (times[-1] - times[0]) * (page.width - 86)
        down = lambda value: y + (38 if low == top else 66 - (value - low) / (top - low) * 50)
        for value in {low, top}:
            page.rule(down(value), 90, right - 16)
            page.text(82, down(value), form(value), 8, DIM, anchor="e")
        line = [across(times[0]), down(values[0])]
        for at, value in points[1:]:
            line += [across(at), line[-1], across(at), down(value)]
        page.create_line(*map(page.px, line), fill=GREEN, width=page.px(2))
        x, end = line[-2:]
        page.disc(x, end, 3, GREEN)
        shape = "%H:%M" if stats.day_bounds(times[0]) == stats.day_bounds(times[-1]) else "%d/%m %H:%M"
        for at, x, anchor in ((times[0], 90, "nw"), (times[-1], right - 16, "ne")):
            page.text(x, y + 76, f"{datetime.fromtimestamp(at):{shape}}", 8, DIM, anchor=anchor)

        drawn = [page.px(across(at)) for at in times]

        def point(x):
            x = min(max(x, 90), right - 16)
            at = times[0] + (x - 90) / (page.width - 86) * (times[-1] - times[0])
            value = values[bisect_right(drawn, page.px(x)) - 1]
            before = set(page.find_all())
            page.create_line(*map(page.px, (x, y + 10, x, y + 72)), fill=EDGE)
            page.disc(x, down(value), 4, TEXT)
            number = page.text(0, 0, (exact or form)(value), 10, TEXT, True)
            date = page.text(0, 0, f"{datetime.fromtimestamp(at):%d/%m à %H:%M}", 8, DIM)
            wide = max(page.beside(number), page.beside(date)) + 20
            left = x + 10 if x + 10 + wide <= right - 4 else x - 10 - wide
            page.box(left, y + 18, wide, 44, BG, EDGE)
            for item, top in ((number, y + 23), (date, y + 42)):
                page.coords(item, page.px(left + 10), page.px(top))
                page.tag_raise(item)
            for item in set(page.find_all()) - before:
                page.addtag_withtag("hover", item)
        page.hover(20, y, right, y + high, point)
        return y + high + 8
