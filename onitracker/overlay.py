"""Rappel posé sur le jeu : une fenêtre d'OniTracker à part, au premier plan, sans aucun lien avec celle du jeu."""

import tkinter as tk

from . import capture

BACK, ACCENT, TEXT, DIM = "#17181a", "#e0605e", "#f2f3f5", "#c3c6cc"


class Overlay:
    def __init__(self, root):
        self.window = tk.Toplevel(root, bg=ACCENT)
        self.window.withdraw()
        self.window.overrideredirect(True)
        self.window.attributes("-topmost", True, "-alpha", 0)
        frame = tk.Frame(self.window, bg=BACK)
        self.title, self.detail = (tk.Label(frame, bg=BACK, fg=color) for color in (TEXT, DIM))
        self.title.pack()
        self.frame, self.ghost, self.shown = frame, False, False

    def show(self, text, detail, place):
        """En haut au centre du jeu, loin de la barre d'XP et de l'inventaire."""
        x, y, width, height = place
        unit = height / 1440
        self.title.configure(text=text, font=("Segoe UI", -round(40 * unit), "bold"))
        self.detail.configure(text=detail, font=("Segoe UI", -round(22 * unit)))
        self.detail.pack() if detail else self.detail.pack_forget()
        self.frame.configure(padx=round(26 * unit), pady=round(12 * unit))
        self.frame.pack(padx=(round(8 * unit), 0))
        self.window.update_idletasks()
        self.window.geometry(f"+{x + (width - self.window.winfo_reqwidth()) // 2}+{y + round(height * .14)}")
        if not self.shown:
            self.window.deiconify()
            self.shown = True
        if not self.ghost:  # Windows ne crée la vraie fenêtre qu'au premier affichage
            self.window.update_idletasks()
            capture.make_ghost(int(self.window.frame(), 16))
            self.window.attributes("-alpha", .9)
            self.ghost = True

    def hide(self):
        if self.shown:
            self.window.withdraw()
            self.shown = False
