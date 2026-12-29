"""Couleurs d'OniTracker, et ce que Tkinter n'a pas : formes arrondies et page cliquable."""

import tkinter as tk
from functools import lru_cache
from math import ceil, hypot

BG, CARD, LINE = "#17181a", "#202124", "#303236"
TEXT, DIM, GREEN, GOLD, RED = "#f2f3f5", "#9a9da3", "#22e06b", "#ffc53d", "#e0605e"
HOVER, EDGE = "#2a2c30", "#44474d"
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
    même effacé : tous partagent donc les mêmes."""

    def __init__(self, parent, step):
        super().__init__(parent, bg=BG, highlightthickness=0, yscrollincrement=step)
        self.clicks = {}  # action de chaque élément cliquable
        self.tag_bind("click", "<Button-1>", lambda _: self.clicks[self.find_withtag("current")[0]]())
        self.tag_bind("click", "<Enter>", lambda _: self.configure(cursor="hand2"))
        self.tag_bind("click", "<Leave>", lambda _: self.configure(cursor=""))

    def clear(self):
        """Tout effacer, sauf ce qui porte l'étiquette kept."""
        self.delete("!kept")
        self.clicks.clear()

    def clickable(self, item, action):
        if action:
            self.clicks[item] = action
            self.addtag_withtag("click", item)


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
