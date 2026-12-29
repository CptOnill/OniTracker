"""Briques communes aux petites fenêtres et aux Paramètres."""

import tkinter as tk

from .widgets import BG, CARD, FONT, LINE, TEXT


class Form(tk.Frame):
    """Briques communes aux formulaires."""

    def __init__(self, app, parent):
        super().__init__(parent, bg=BG)
        self.app, self.store = app, app.store

    def font(self, size, weight="normal"):
        return FONT, -self.app.px(size * 4 / 3), weight

    def button(self, parent, text, action):
        return tk.Button(parent, text=text, command=action, bg=CARD, fg=TEXT, activebackground=LINE,
                         activeforeground=TEXT, relief="flat", bd=0, highlightthickness=0, font=self.font(10),
                         cursor="hand2", padx=self.app.px(12), pady=self.app.px(4))
