"""Rappel et prix posés sur le jeu : des fenêtres d'OniTracker à part, au premier plan, sans aucun lien avec celle du jeu."""

import time
import tkinter as tk

from .. import capture, stash

BACK, ACCENT, DONE, TEXT, DIM, GOLD = "#17181a", "#e0605e", "#22e06a", "#f2f3f5", "#c3c6cc", "#ffcb45"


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

    def show(self, text, detail, place, color=ACCENT):
        """En haut au centre du jeu, loin de la barre d'XP et de l'inventaire."""
        self.window.configure(bg=color)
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


class PriceTags:
    """Prix posés sur l'onglet du stash, les récompenses ou le Ritual, jusqu'à ce que le joueur le quitte ou clique."""

    CLEAR = "#010203"  # couleur que Windows rend transparente
    CORNER = stash.PANEL[0] - 40, 1030  # fin du titre, en bas du stash
    LASTS = 10  # secondes, si rien d'autre ne les efface

    def __init__(self, root):
        self.window = tk.Toplevel(root, bg=self.CLEAR)
        self.window.withdraw()
        self.window.overrideredirect(True)
        self.window.attributes("-topmost", True, "-transparentcolor", self.CLEAR)
        self.canvas = tk.Canvas(self.window, bg=self.CLEAR, highlightthickness=0)
        self.canvas.pack(fill="both", expand=True)
        self.ghost, self.until = False, 0

    def show(self, place, title, tags, size=15, corner=CORNER):
        """title : en bas du panneau, jusqu'à corner. tags : (case, texte), écrits à cette taille."""
        x, y, _, height = place
        unit = height / stash.HEIGHT
        width, high = (round(max(side, end + 40) * unit) for side, end in zip(stash.PANEL, corner))
        self.canvas.delete("all")
        for cell, text in tags:
            self.tag((cell.x + cell.width / 2) * unit, (cell.y + cell.height - 3) * unit, text, size * unit, "s")
        self.tag(corner[0] * unit, corner[1] * unit, title, 21 * unit, "e")
        self.window.geometry(f"{width}x{high}+{x}+{y}")
        self.window.deiconify()
        if not self.ghost:  # Windows ne crée la vraie fenêtre qu'au premier affichage
            self.window.update_idletasks()
            capture.make_ghost(int(self.window.frame(), 16))
            self.ghost = True
        if not self.until:
            self.window.after(100, self.watch)
        self.until = time.time() + self.LASTS

    def tag(self, x, y, text, size, anchor):
        item = self.canvas.create_text(x, y, text=text, fill=GOLD, anchor=anchor, font=("Segoe UI", -round(size), "bold"))
        left, top, right, bottom = self.canvas.bbox(item)
        self.canvas.tag_lower(self.canvas.create_rectangle(left - size / 3, top, right + size / 3, bottom, fill=BACK, width=0), item)

    def watch(self):
        if time.time() > self.until or capture.left() or not capture.front():
            self.window.withdraw()
            self.until = 0
        else:
            self.window.after(100, self.watch)
