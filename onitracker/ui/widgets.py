"""Couleurs d'OniTracker, et ce que Tkinter n'a pas : formes arrondies et page cliquable."""

import tkinter as tk
from functools import lru_cache
from math import ceil, hypot
from pathlib import Path

ASSETS = Path(__file__).resolve().parents[2] / "assets"
BG, CARD, LINE = "#17181a", "#202124", "#303236"
TEXT, DIM, GREEN, GOLD, RED = "#f2f3f5", "#9a9da3", "#22e06b", "#ffc53d", "#e0605e"
HOVER, EDGE = "#2a2c30", "#44474d"
COLORS = {"map": GREEN, "hideout": GOLD, "town": "#5aa9e6", "other": "#7d8087", "afk": "#b18cff"}  # moments de jeu
FONT = "Segoe UI"


@lru_cache(256)
def rounded(w, h, radius, fill, back, line=None, border=1, lift=0):
    """Rectangle aux bords lissés, posé sur la couleur back. lift épaissit le bas, comme une touche de clavier."""
    fill, back, line = (tuple(bytes.fromhex(color[1:])) for color in (fill, back, line or fill))
    side = min(ceil(radius) + 1, w // 2)

    def cover(x, y, left, top, right, bottom, r):
        """Part du pixel couverte par ce rectangle arrondi."""
        across = abs(x + .5 - (left + right) / 2) - (right - left) / 2 + r
        down = abs(y + .5 - (top + bottom) / 2) - (bottom - top) / 2 + r
        gap = hypot(max(across, 0), max(down, 0)) + min(max(across, down), 0) - r
        return min(1, max(0, .5 - gap))

    def pixel(x, y):
        outer = cover(x, y, 0, 0, w, h, radius)
        inner = cover(x, y, border, border, w - border, h - border - lift, max(0, radius - border))
        return bytes(round((b * (1 - outer) + l * outer) * (1 - inner) + f * inner) for b, l, f in zip(back, line, fill))

    def row(y):
        edge = [pixel(x, y) for x in range(side)]
        return b"".join(edge) + pixel(w // 2, y) * (w - 2 * side) + b"".join(reversed(edge))
    middle = row(h // 2)
    rows = (middle if side + border <= y < h - side - border - lift else row(y) for y in range(h))
    return tk.PhotoImage(data=b"P6 %d %d 255\n" % (w, h) + b"".join(rows))


@lru_cache(32)
def chevron(size, color, back, down=False):
    """Flèche d'une partie à déplier : vers la droite, ou vers le bas une fois ouverte."""
    color, back = (bytes.fromhex(c[1:]) for c in (color, back))

    def ink(x, y):
        x, y = (y, x) if down else (x, y)
        along, off = (x + .5) / size - .5, abs((y + .5) / size - .5)
        gap = abs(along + off - .17) / 2 ** .5 if off < .32 else 1
        return min(1, max(0, .5 + (.055 - gap) * size))
    return tk.PhotoImage(data=b"P6 %d %d 255\n" % (size, size) + b"".join(
        bytes(round(b + (c - b) * ink(x, y)) for b, c in zip(back, color)) for y in range(size) for x in range(size)))


class Page(tk.Canvas):
    """Page redessinée souvent, dont des éléments se cliquent. Tk garde pour toujours chaque lien posé sur un élément,
    même effacé : tous partagent donc les mêmes.

    Les places et les tailles se donnent pour un écran à 100 %, agrandies de ratio.
    """

    def __init__(self, parent, ratio, step):
        super().__init__(parent, bg=BG, highlightthickness=0, yscrollincrement=round(step * ratio))
        self.ratio = ratio
        self.width = 0    # largeur utile, entre deux marges de 20
        self.clicks = {}  # action de chaque élément cliquable
        self.zone = None  # graphe à lire au survol : bords gauche, haut, droit et bas, puis action
        self.mouse = None  # place de la souris dans la fenêtre
        self.tag_bind("click", "<Button-1>", lambda _: self.clicks[self.find_withtag("current")[0]]())
        self.tag_bind("click", "<Enter>", lambda _: self.configure(cursor="hand2"))
        self.tag_bind("click", "<Leave>", lambda _: self.configure(cursor=""))
        self.bind("<Motion>", lambda event: self.point((event.x, event.y)))
        self.bind("<Leave>", lambda _: self.point(None))

    def clear(self):
        """Tout effacer, sauf ce qui porte l'étiquette kept, à montrer ou à cacher ensuite selon keeping."""
        self.delete("!kept")
        self.clicks.clear()
        self.zone = None
        self.keeping = False

    def hover(self, left, top, right, bottom, action):
        """Appeler action(x) quand la souris passe dans cette zone. Ce qu'elle dessine avec l'étiquette hover s'efface ensuite."""
        self.zone = left, top, right, bottom, action
        self.point(self.mouse)  # la page vient peut-être d'être redessinée sous une souris immobile

    def point(self, mouse):
        self.mouse = mouse
        self.delete("hover")
        if mouse and self.zone:
            left, top, right, bottom, action = self.zone
            x, y = self.canvasx(mouse[0]) / self.ratio, self.canvasy(mouse[1]) / self.ratio
            if left <= x <= right and top <= y <= bottom:
                action(x)

    def clickable(self, item, action):
        if action:
            self.clicks[item] = action
            self.addtag_withtag("click", item)

    def px(self, value):
        return round(value * self.ratio)

    def under(self, item):
        """Bas de cet élément."""
        return self.bbox(item)[3] / self.ratio

    def beside(self, item):
        """Bord droit de cet élément."""
        return self.bbox(item)[2] / self.ratio

    def text(self, x, y, text, size=10, color=TEXT, bold=False, anchor="nw", click=None, width=0):
        item = self.create_text(self.px(x), self.px(y), text=text, fill=color, anchor=anchor, width=self.px(width),
                                font=(FONT, -self.px(size * 4 / 3), "bold" if bold else "normal"))
        self.clickable(item, click)
        return item

    def box(self, x, y, w, h, fill=CARD, outline=LINE, radius=7, click=None):
        x, y, w, h, r = map(self.px, (x, y, w, h, radius))
        a, b = x + w, y + h
        points = (x + r, y, a - r, y, a, y, a, y + r, a, b - r, a, b, a - r, b, x + r, b, x, b, x, b - r, x, y + r, x, y)
        doubled = [v for i in range(0, 24, 2) for v in points[i:i + 2] * (1 if (i // 2) % 3 == 2 else 2)]
        self.clickable(self.create_polygon(doubled, smooth=True, fill=fill, outline=outline), click)

    def picture(self, x, y, image, click=None, anchor="nw"):
        self.clickable(self.create_image(self.px(x), self.px(y), image=image, anchor=anchor), click)

    def bar(self, x, y, w, h, color):
        self.create_rectangle(*map(self.px, (x, y, x + w, y + h)), fill=color, width=0)

    def disc(self, x, y, radius, color, click=None):
        """Disque de ce centre."""
        self.clickable(self.create_oval(*map(self.px, (x - radius, y - radius, x + radius, y + radius)), fill=color, width=0),
                       click)

    def rule(self, y, left=20, right=None):
        """Trait fin, sur toute la largeur si rien n'est précisé."""
        self.create_line(*map(self.px, (left, y, right or 20 + self.width, y)), fill=LINE)

    def button(self, x, y, w, label, click, color=TEXT, fill=CARD, high=28):
        self.box(x, y, w, high, fill, LINE, click=click)
        self.text(x + w / 2, y + high / 2, label, 9, color, anchor="center", click=click)

    def cards(self, y, cards):
        """Grille de trois colonnes. Renvoie le bas de la grille."""
        w = (self.width - 16) / 3
        for i, (label, value, color) in enumerate(cards):
            x, top = 20 + i % 3 * (w + 8), y + i // 3 * 66
            self.box(x, top, w, 58)
            self.text(x + 12, top + 8, label, 9, DIM)
            self.text(x + 12, top + 25, value, 15, color, True)
        return y + (len(cards) + 2) // 3 * 66

    def choices(self, y, chosen, choose, **titles):
        """Boutons côte à côte, pour choisir ce que montre la page."""
        wide = (self.width - 8 * (len(titles) - 1)) / len(titles)
        for i, (value, title) in enumerate(titles.items()):
            here, click = value == chosen, lambda value=value: choose(value)
            x = 20 + i * (wide + 8)
            self.box(x, y, wide, 30, CARD if here else BG, GREEN if here else LINE, click=click)
            self.text(x + wide / 2, y + 15, title, 10, TEXT if here else DIM, here, "center", click)


class Arranger(Page):
    """Cases à faire glisser pour les ranger, à cliquer pour les masquer ou les montrer."""
    HIGH, GAP = 34, 6

    def __init__(self, parent, ratio, columns, names, hidden, action):
        super().__init__(parent, ratio, 20)
        self.columns, self.names, self.hidden, self.action = columns, names, hidden, action
        self.held, self.moved = None, False  # case tenue, et si elle a bougé
        self.configure(width=1, height=self.px(ceil(len(names) / columns) * (self.HIGH + self.GAP) - self.GAP) + 1, cursor="hand2")
        self.bind("<Configure>", lambda _: self.paint())
        self.bind("<Button-1>", self.press)
        self.bind("<B1-Motion>", self.drag)
        self.bind("<ButtonRelease-1>", self.release)

    def corner(self, rank):
        """Largeur d'une case, puis place de celle de ce rang."""
        wide = ((self.winfo_width() - 1) / self.ratio - (self.columns - 1) * self.GAP) / self.columns
        return wide, rank % self.columns * (wide + self.GAP), rank // self.columns * (self.HIGH + self.GAP)

    def rank(self, event):
        """Rang de la case sous la souris, ou de la plus proche si la souris est sortie. Peut dépasser la dernière case."""
        column = int(event.x / self.ratio / (self.corner(0)[0] + self.GAP))
        row = int(event.y / self.ratio / (self.HIGH + self.GAP))
        last = (len(self.names) - 1) // self.columns
        return min(max(row, 0), last) * self.columns + min(max(column, 0), self.columns - 1)

    def press(self, event):
        rank = self.rank(event)
        if rank < len(self.names):
            self.held, self.moved, self.start = self.names[rank], False, (event.x, event.y)
            _, x, y = self.corner(rank)
            self.grip = event.x / self.ratio - x, event.y / self.ratio - y

    def drag(self, event):
        if self.held and (self.moved or hypot(event.x - self.start[0], event.y - self.start[1]) > self.px(5)):
            self.moved = True
            rank = self.rank(event)
            self.names.remove(self.held)
            self.names.insert(rank, self.held)
            self.paint()
            self.cell(self.held, self.corner(0)[0], event.x / self.ratio - self.grip[0], event.y / self.ratio - self.grip[1])

    def release(self, _):
        if self.held:
            if not self.moved:
                self.hidden.symmetric_difference_update({self.held})
            self.held = None
            self.paint()
            self.action()

    def paint(self):
        self.clear()
        for rank, name in enumerate(self.names):
            wide, x, y = self.corner(rank)
            if name == self.held and self.moved:
                self.box(x, y, wide, self.HIGH, BG, GREEN)  # là où elle se posera
            else:
                self.cell(name, wide, x, y)

    def cell(self, name, wide, x, y):
        shown = name not in self.hidden
        self.box(x, y, wide, self.HIGH, CARD if shown else BG, EDGE if shown else LINE)
        self.disc(x + 12, y + self.HIGH / 2, 3, GREEN if shown else EDGE)
        self.text(x + 21, y + self.HIGH / 2, name, 9, TEXT if shown else DIM, anchor="w", width=wide - 22)


class Box(tk.Canvas):
    """Cadre arrondi, large comme son parent. fit() l'ajuste à la hauteur de son contenu, posé dans inside."""

    def __init__(self, parent, fill, across, down, radius, line=None):
        super().__init__(parent, bg=parent["bg"], highlightthickness=0, width=1, height=1)
        self.look, self.across, self.down = (radius, fill, parent["bg"]), across, down
        self.line = line
        self.back = self.create_image(0, 0, anchor="nw")
        self.inside = tk.Frame(self, bg=fill)
        self.held = self.create_window(across, down, window=self.inside, anchor="nw")
        self.bind("<Configure>", lambda _: self.paint())

    def fit(self):
        self.inside.update_idletasks()
        self.configure(height=self.inside.winfo_reqheight() + 2 * self.down)

    def paint(self, line=None):
        self.line = line or self.line
        w, h = self.winfo_width(), self.winfo_height()
        if w > 2 * self.across:
            self.image = rounded(w, h, *self.look, self.line)
            self.itemconfigure(self.back, image=self.image)
            self.itemconfigure(self.held, width=w - 2 * self.across)


class Slider(tk.Canvas):
    """Réglage de 0 à 100, par pas de 5 : à la souris, ou avec les flèches du clavier."""

    def __init__(self, parent, px, value, action):
        super().__init__(parent, bg=parent["bg"], highlightthickness=0, width=1, height=px(22), cursor="hand2", takefocus=True)
        self.px, self.value, self.action = px, value, action
        self.bind("<Configure>", lambda _: self.paint())
        self.bind("<Button-1>", self.slide)
        self.bind("<B1-Motion>", self.slide)
        for key, step in (("Left", -5), ("Right", 5)):
            self.bind(f"<{key}>", lambda _, step=step: self.set(self.value + step))
        for event in ("<FocusIn>", "<FocusOut>"):
            self.bind(event, lambda _: self.paint())

    def slide(self, event):
        self.focus_set()
        knob = self.px(16)
        self.set(5 * round((event.x - knob / 2) / (self.winfo_width() - knob) * 20))

    def set(self, value):
        value = min(100, max(0, value))
        if value != self.value:
            self.value = value
            self.paint()
            self.action(value)

    def paint(self):
        w, h, back = self.winfo_width(), self.winfo_height(), self["bg"]
        knob, thick = self.px(16), self.px(4)
        if w <= knob:
            return
        x = round((w - knob) * self.value / 100)
        self.delete("all")
        self.images = (rounded(w, thick, thick / 2, EDGE, back),
                       rounded(x + knob // 2, thick, thick / 2, GREEN, back),
                       rounded(knob, knob, knob / 2, GREEN, back, TEXT if self.focus_get() is self else GREEN))
        for image, left in zip(self.images, (0, 0, x)):
            self.create_image(left, h // 2, image=image, anchor="w")
