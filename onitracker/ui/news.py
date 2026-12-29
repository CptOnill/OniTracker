"""Annoncer une nouvelle version d'OniTracker et l'installer au clic du joueur."""

import threading
import time
import tkinter as tk

from .. import __version__, updates
from .tab import Part
from .widgets import BG, FONT, GREEN, LINE, TEXT


class News(Part):
    def __init__(self, app):
        super().__init__(app)
        px = app.px
        self.update = None  # nouvelle version à proposer
        self.answer = ""    # où en est la recherche ou l'installation
        self.updating = False  # une nouvelle version se télécharge ou s'installe
        self.setup = None      # installeur à lancer une fois la fenêtre fermée
        self.banner = tk.Frame(app.root, bg=GREEN)  # au-dessus de toutes les pages
        middle = tk.Frame(self.banner, bg=GREEN)
        middle.pack(pady=px(8))
        self.text = tk.Label(middle, bg=GREEN, fg=BG, font=(FONT, -px(14), "bold"))
        self.text.pack(side="left", padx=px(8), pady=px(4))
        self.accept = tk.Button(middle, text="Mettre à jour", command=self.upgrade, bg=BG, fg=TEXT, activebackground=LINE,
                                activeforeground=TEXT, relief="flat", bd=0, padx=px(14), pady=px(5),
                                cursor="hand2", font=(FONT, -px(13), "bold"))

    def watch(self):
        self.look()
        self.app.root.after(3_600_000, self.watch)

    def look(self):
        """Chercher une nouvelle version."""
        def run():
            try:
                update = updates.find()
                answer = (f"Mise à jour disponible : {update.version}" if update else
                          f"OniTracker est à jour · {__version__}")
            except updates.FAILURES:
                update, answer = None, f"Version {__version__} · GitHub ne répond pas"
            self.app.heard.put((self.offer, (update, answer)))
        if not self.updating:
            if not self.update:
                self.say("Recherche d'une mise à jour…")
            threading.Thread(target=run, daemon=True).start()

    def offer(self, update, answer):
        """Annoncer la nouvelle version. Rien ne se télécharge avant le clic."""
        if not self.updating and (update or not self.update):
            self.update = update
            self.say(answer)

    def say(self, answer):
        self.answer = answer
        self.show()

    def show(self):
        """En haut de la page de lancement, puis dans un bandeau s'il y a une nouvelle version, et dans Paramètres."""
        if self.app.loading:
            self.app.draw()
        elif self.update:
            self.text.configure(text=self.answer)
            if self.updating:
                self.accept.pack_forget()
            else:
                self.accept.pack(side="left", padx=self.app.px(8))
            self.banner.pack(fill="x", before=self.page)
            self.app.root.update_idletasks()  # placer le bandeau avant tout autre affichage
        self.app.tabs["settings"].show_answer()

    def upgrade(self):
        self.updating = True
        self.page.configure(cursor="")
        self.show_download(0)

        def run():
            path = updates.download(self.update, lambda share: self.app.heard.put((self.show_download, (share,))))
            self.app.heard.put((self.downloaded, (path,)))
        threading.Thread(target=run, daemon=True).start()

    def show_download(self, share):
        self.say(f"Téléchargement de la mise à jour… {share} %")

    def downloaded(self, path):
        """Fermer OniTracker pour laisser l'installeur le remplacer et le rouvrir."""
        if path:
            self.setup = path
            if not self.app.launch.waiting:
                self.app.save(updated=time.time())
            self.say("OniTracker se ferme et se rouvre à jour…")
            self.app.root.after(1500, self.app.close)
        else:
            self.updating = False
            self.say("Téléchargement raté : réessaie")
