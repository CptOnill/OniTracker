"""Lancer OniTracker, une seule fois à la fois."""

import ctypes
import sys
import tkinter as tk
from tkinter import messagebox

from . import capture, updates
from .ocr import DATA
from .ui.app import App
from .ui.launch import first
from .ui.widgets import ASSETS


def main():
    ctypes.windll.shcore.SetProcessDpiAwareness(1)  # texte net sur un écran agrandi
    ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("OniTracker")  # son icône dans la barre des tâches, pas celle de Python
    kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    opened = kernel.CreateMutexW(None, False, "OniTracker")  # Windows le libère à la fermeture
    already_open = ctypes.get_last_error() == 183
    root = tk.Tk()
    root.iconbitmap(default=ASSETS / "OniTracker.ico")
    if already_open:
        root.withdraw()
        messagebox.showinfo("OniTracker", "OniTracker est déjà ouvert.")
        return
    root.report_callback_exception = lambda _, error, trace: show(root, error, trace)
    sys.setswitchinterval(.0005)  # la fenêtre reprend vite la main pendant la relecture du passé
    DATA.mkdir(parents=True, exist_ok=True)
    app = App(root, DATA, first(DATA, capture.open_games()))
    app.place()
    root.mainloop()
    while app.following:  # l'autre jeu : la même fenêtre, avec ses propres données
        app.leave()
        app = App(root, DATA, app.following)
        root.mainloop()
    if app.news.setup:
        kernel.CloseHandle(opened)  # l'installeur refuse de remplacer un OniTracker ouvert
        updates.install(app.news.setup)


def show(root, error, trace):
    """Un imprévu s'affiche avec son origine au lieu de passer inaperçu."""
    while trace.tb_next:
        trace = trace.tb_next
    place = f"{trace.tb_frame.f_code.co_filename}, ligne {trace.tb_lineno}"
    messagebox.showerror("OniTracker", f"{type(error).__name__} : {error}\n{place}\n\nRelance OniTracker si le suivi s'arrête.", parent=root)


if __name__ == "__main__":
    main()
