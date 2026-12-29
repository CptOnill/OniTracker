"""Fenêtre : Mapping, Currency, Historique, Personnage et Paramètres."""

import base64
import os
import queue
import shutil
import threading
import time
import tkinter as tk
from datetime import datetime
from pathlib import Path
from tkinter import filedialog, font as tkfont, messagebox, ttk
from typing import NamedTuple

from . import __version__, capture, currency, game, gamelog, history, inventory, loot, names, ocr, prices, reminder, sound, stats, updates
from .overlay import DONE, Overlay, PriceTags
from .store import Store
from .tracker import Tracker
from .widgets import BG, CARD, DIM, EDGE, FONT, GOLD, GREEN, HOVER, LINE, RED, TEXT, Box, Slider, chevron, rounded

PAGES = (("mapping", "Mapping"), ("currency", "Currency"), ("history", "Historique"), ("character", "Personnage"),
         ("settings", "Paramètres"))
PARTS = ("Relevé", "Overlay", "Loot", "Application")  # sous-onglets de Paramètres
COLORS = {"map": GREEN, "hideout": GOLD, "town": "#5aa9e6", "other": "#7d8087", "afk": "#b18cff"}
LABELS = {"map": "Map", "hideout": "Hideout", "town": "Ville", "other": "Autre"}
STATUS = {"map": "EN MAP", "hideout": "HIDEOUT", "town": "EN VILLE", "other": "EN JEU"}
MONTHS = "janv. févr. mars avr. mai juin juil. août sept. oct. nov. déc.".split()
WEEKDAYS = "lundi mardi mercredi jeudi vendredi samedi dimanche".split()
ASSETS = Path(__file__).resolve().parents[1] / "assets"
REDUCED = {None: "La valeur totale seulement"} | {
    least: f"La valeur totale, et les piles valant au moins {least:g} chaos".replace(".", ",")
    for least in (.1, .5, 1, 5, 10, 20, 100)}
REMINDERS = {"sound": "Un son", "overlay": "Un texte par-dessus le jeu", "banner": "Un texte dans le bandeau d'OniTracker"}
PRICING = {"pile": "La valeur de la pile, et le total de l'onglet", "unit": "Le prix d'un seul exemplaire"}
KEYS = {"hotkey": "le relevé", "price_key": "les prix du stash"}
ROWS = 10   # mouvements affichés d'abord
LISTED = 8  # currency visibles sans faire défiler leur liste
SHOT = {"sound": "Un son", "overlay": "Un texte par-dessus le jeu"}  # pour dire que l'image est prise
PICK_SOUND = "Choisir un fichier .wav…"
DAYS = 30  # jours affichés d'abord dans l'historique, puis à chaque demande
WORDS = 26  # longueur du rappel qui tient sur une ligne du bandeau
EXAMPLE = [loot.Pile(0, name, b"", count) for name, count in (("Divine Orb", 1), ("Chaos Orb", 3), ("Exalted Orb", 25))]

# Montré dans Paramètres et par l'installeur (installeur/texte.py)
PRIVACY = {
    "Ce que lit OniTracker": (
        "Client.txt, le journal du jeu, pour connaître tes zones, morts, niveaux et moments AFK. Aucune conversation "
        "n'est gardée.",
        "L'écran où se trouve le jeu, une fois, quand tu appuies sur la touche de relevé. Seule la fenêtre du jeu est "
        "gardée, pour y lire l'infobulle d'XP, ton inventaire, ton or et l'onglet currency de ton stash. L'image est oubliée après "
        "lecture.",
        "La même chose quand tu appuies sur la touche des prix, pour lire l'onglet du stash ouvert. Tant que les prix sont "
        "affichés, il regarde aussi si tu cliques ou appuies sur Échap, Ctrl ou une flèche, pour les effacer. Rien n'en est "
        "gardé."),
    "Ce qu'il télécharge": (
        "Les icônes du jeu, une fois chacune, pour nommer ton loot. Elles viennent de web.poecdn.com, le serveur "
        "d'images de GGG, et de repoe-fork.github.io, un site de joueurs, pour celles qu'on n'y trouve pas.",
        "Les prix, sur GitHub, toutes les heures tant qu'il est ouvert.",
        "Ses nouvelles versions : une fois installé, il les cherche sur GitHub au même rythme, et les télécharge "
        "seulement si tu cliques sur « Mettre à jour »."),
    "Ce qu'il fait dans le jeu": (
        "Rien : aucune touche ni aucun clic n'est envoyé.",
        "Le rappel et les prix affichés par-dessus le jeu sont des fenêtres d'OniTracker, que tes clics traversent."),
    "Ce qu'il garde sur ton PC": (
        "Tes statistiques, les icônes et prix téléchargés, l'icône des objets relevés et la zone de la dernière "
        "lecture ratée.",
        "Rien de tes données n'est envoyé."),
}
NOTICE = "This product isn't affiliated with or endorsed by Grinding Gear Games in any way."


def clock(seconds):
    if seconds is None:
        return "—"
    hours, rest = divmod(int(seconds), 3600)
    return f"{hours}:{rest // 60:02}:{rest % 60:02}" if hours else f"{rest // 60:02}:{rest % 60:02}"


def duration(seconds):
    if seconds is None:
        return "—"
    minutes = int(seconds // 60)
    if minutes < 60:
        return f"{minutes} min"
    hours = minutes // 60
    return f"{hours} h {minutes % 60:02}" if hours < 100 else f"{hours} h"


def amount(value, signed=False):
    """Nombre court à la française : 1,25 M."""
    if value is None:
        return "—"
    sign = "+" if signed and value > 0 else ""
    for size, unit in ((1e9, " Md"), (1e6, " M"), (1e3, " k")):
        if abs(value) >= size:
            return f"{sign}{value / size:.2f}".replace(".", ",") + unit
    return f"{sign}{value:.0f}"


def plural(count, word):
    return f"{count} {word}{'s' if count > 1 else ''}"


def day_name(at):
    day = datetime.fromtimestamp(at)
    return f"{WEEKDAYS[day.weekday()]} {day.day} {MONTHS[day.month - 1]} {day.year}"


class Sound(NamedTuple):
    """Un son réglable : où ses choix sont enregistrés, celui de départ, et la copie du fichier du joueur, s'il en choisit un."""
    title: str
    volume: str
    default: str
    own: str


REMINDER = Sound("sound", "volume", "Carillon", "son-perso.wav")
SHUTTER = Sound("shot_sound", "shot_volume", "Clic", "son-image-perso.wav")


class Alert(NamedTuple):
    title: str
    detail: str
    since: float  # pour ne sonner qu'une fois


class App:
    def __init__(self, root, folder):
        self.root, self.folder = root, folder
        self.store = Store(folder / "onitracker.db")
        self.tracker = Tracker(self.store)
        prices.choose(self.store.get("league"))
        self.results = queue.SimpleQueue()
        self.known = {row["id"]: row["icon"] for row in self.store.rows("SELECT id,icon FROM items WHERE found IS NULL")}
        self.last = []     # comment annuler le dernier relevé
        self.hotkey = None
        self.scale = root.winfo_fpixels("1i") / 96
        self.page, self.period, self.day, self.viewed = "mapping", "session", None, None
        self.span, self.chart = "session", None  # onglet Currency : période, et graphe ouvert (nom, ou "" pour la valeur)
        self.wide = False  # tous les mouvements affichés, en entier
        self.part = PARTS[0]  # sous-onglet de Paramètres
        self.days = DAYS   # jours affichés dans l'historique
        self.message = ("", DIM)
        self.open = False  # loot affiché en entier
        self.priced = 0    # dernière demande de prix
        self.heard = queue.SimpleQueue()  # à traiter sans attendre tick() : prix du stash, nouvelles des mises à jour
        self.update = None  # nouvelle version à proposer
        self.answer = ""    # où en est la mise à jour
        self.updating = False  # une nouvelle version se télécharge ou s'installe
        self.setup = None      # installeur à lancer une fois la fenêtre fermée
        self.reminded = 0  # dernière alerte signalée par un son
        self.noticed = 0   # dernier « Image prise » affiché
        self.next = None   # prochain tick()
        self.seen = None   # ce que les derniers appuis ont lu
        self.log_error = ""
        self.scanning = False
        self.stale = True  # du nouveau à afficher
        self.drawn = 0     # dernier affichage
        self.loading = True  # avant le suivi : choix du personnage et rattrapage du journal
        self.behind = 0      # retard à rattraper dans le journal, en octets
        self.images = {name: self.image(name) for name in ("map", "hideout", "logo", "classes")}

        root.title(f"OniTracker - Version {__version__}")
        root.configure(bg=BG)
        root.geometry(self.store.get("geometry") or self.usual_size())
        root.minsize(self.px(420), self.px(480))
        if self.store.get("zoomed"):
            root.state("zoomed")  # sur l'écran où se trouve la fenêtre
        root.protocol("WM_DELETE_WINDOW", self.close)
        self.canvas = tk.Canvas(root, bg=BG, highlightthickness=0, yscrollincrement=self.px(20))
        self.canvas.pack(fill="both", expand=True)
        self.notice = tk.Frame(root, bg=GREEN)  # nouvelle version, au-dessus de toutes les pages
        middle = tk.Frame(self.notice, bg=GREEN)
        middle.pack(pady=self.px(8))
        self.news = tk.Label(middle, bg=GREEN, fg=BG, font=(FONT, -self.px(14), "bold"))
        self.news.pack(side="left", padx=self.px(8), pady=self.px(4))
        self.accept = tk.Button(middle, text="Mettre à jour", command=self.upgrade, bg=BG, fg=TEXT, activebackground=LINE,
                                activeforeground=TEXT, relief="flat", bd=0, padx=self.px(14), pady=self.px(5),
                                cursor="hand2", font=(FONT, -self.px(13), "bold"))
        self.canvas.bind("<Configure>", lambda _: self.draw())
        root.bind("<MouseWheel>", self.scroll)
        self.form = None
        self.overlay, self.tags = Overlay(root), PriceTags(root)

        style = ttk.Style(root)
        style.theme_use("clam")
        style.configure("TCombobox", fieldbackground=CARD, background=CARD, foreground=TEXT, arrowcolor=TEXT,
                        bordercolor=LINE, lightcolor=CARD, darkcolor=CARD)
        style.map("TCombobox", fieldbackground=[("readonly", CARD)], foreground=[("readonly", TEXT)],
                  selectbackground=[("readonly", CARD)], selectforeground=[("readonly", TEXT)])
        style.configure("Field.TCombobox", fieldbackground=BG, background=BG, arrowcolor=DIM, bordercolor=BG, lightcolor=BG,
                        darkcolor=BG, borderwidth=0, padding=0)
        style.map("Field.TCombobox", fieldbackground=[("readonly", BG)], selectbackground=[("readonly", BG)],
                  background=[("active", BG)], bordercolor=[("focus", BG)])
        for option, color in (("background", CARD), ("foreground", TEXT), ("selectBackground", LINE),
                              ("selectForeground", TEXT)):
            root.option_add(f"*TCombobox*Listbox.{option}", color)
        self.make_list()

        if not self.store.get("log"):
            self.save(log=gamelog.find())
        resumed = time.time() - (self.store.get("updated") or 0) < 300  # rouvert par une mise à jour : même personnage
        several = len(self.store.rows("SELECT id FROM characters")) > 1 and not resumed
        self.picked = None if several else self.tracker.state["character"]
        self.waiting = several  # il reste à dire qui joue
        self.listen()
        self.complete_library()
        self.catch_up()
        if updates.installed():
            self.watch_updates()
        self.hear()

    def usual_size(self):
        return f"{self.px(480)}x{self.px(800)}"

    def px(self, value):
        return round(value * self.scale)

    def image(self, name):
        self.art = min((100, 125, 150, 175, 200), key=lambda s: abs(s / 100 - self.scale))
        return tk.PhotoImage(file=ASSETS / f"{name}-{self.art}.png")

    def emblem(self, title, part):
        """Découper dans la planche des classes : médaillon (84), pastille (24) ou fond de carte (270 x 114)."""
        order = list(game.CLASSES)
        base = game.base_class(title)
        row = order.index(base) if base else len(order)
        if (row, part) not in self.images:
            large, small, wide, high = (round(v * self.art / 100) for v in (84, 24, 270, 114))
            x, w, h = {"medal": (0, large, large), "chip": (large, small, small),
                       "card": (large + small, wide, high)}[part]
            image = self.images[row, part] = tk.PhotoImage(width=w, height=h)
            image.tk.call(image, "copy", self.images["classes"], "-from", x, row * high, x + w, row * high + h)
        return self.images[row, part]

    def save(self, **values):
        with self.store.db:
            for key, value in values.items():
                self.store.set(key, value)

    def close(self):
        zoomed = self.root.state() == "zoomed"
        # Agrandie, sa taille est celle de l'écran : n'en garder que la place, pour retrouver le même écran.
        place = f"{self.usual_size()}+{self.root.winfo_rootx() + self.px(40)}+{self.root.winfo_rooty() + self.px(40)}"
        self.save(geometry=place if zoomed else self.root.geometry(), zoomed=zoomed)
        self.root.withdraw()  # une lecture en cours peut retarder la suite
        if self.form:
            self.form.destroy()
        self.mute()
        self.store.db.close()
        self.root.destroy()

    # -- Lancement ------------------------------------------------------------

    def catch_up(self):
        """Rattraper le journal, puis attendre le choix du personnage.

        Ce qui précède le lancement reste au dernier personnage joué, sauf la connexion en cours, que play() donne à
        celui qui est choisi. Ce qui s'écrit ensuite n'est lu qu'après le choix.
        """
        path, self.left = self.store.get("log"), 0
        try:
            if path and self.tracker.poll(path):
                self.left = max(1, os.path.getsize(path) - self.tracker.state["offset"])
        except OSError:  # tick() le signalera
            pass
        self.behind = max(self.behind, self.left)
        if self.left:
            if time.time() - self.drawn > .1:
                self.draw()
            self.root.after(1, self.catch_up)
        elif self.waiting:
            self.draw()
        else:
            self.begin()

    def pick(self, character):
        self.picked, self.waiting = character, False
        if self.left:
            self.draw()
        else:
            self.begin()

    def begin(self):
        """Commencer le suivi avec le personnage choisi."""
        self.loading = False
        if self.picked:
            self.tracker.play(self.picked)
        self.__dict__.update(page="mapping" if self.picked else "character", viewed=None)
        self.canvas.configure(cursor="")
        self.show_update()
        self.tick()

    def draw_loading(self):
        """Une ligne par personnage, le dernier joué d'abord, et l'avancement du journal s'il est en retard."""
        y, last = 72, self.tracker.state["character"]
        x = max(20 + self.width / 2, 330)  # au milieu, sans toucher le logo si la fenêtre est étroite
        if self.update and not self.updating:
            self.text(x, 18, self.answer, 10, GREEN, True, "center")
            self.box(x - 60, 31, 120, 28, GREEN, GREEN, click=self.upgrade)
            self.text(x, 45, "Mettre à jour", 10, BG, True, "center", self.upgrade)
        else:
            self.text(x, 30, self.answer, 10, DIM, anchor="center")
        if self.waiting:
            self.text(20, y, "Qui joues-tu ?", 16, TEXT, True)
            self.text(20 + self.width, y + 6, "+ Ajouter", 10, GREEN, anchor="ne", click=lambda: CharacterForm(self))
            y += 40
            for row in self.store.rows("SELECT * FROM characters ORDER BY id IS NOT ?, level DESC, name", last):
                self.person(y, row["name"], row["title"], row["league"], row["level"],
                            "Continuer" if row["id"] == last else "Jouer", lambda row=row: self.pick(row["id"]),
                            outline=GREEN if row["id"] == last else LINE)
                y += 54
            y += 8
        if self.left:
            share = 1 - self.left / self.behind
            self.text(20, y, f"Lecture du journal du jeu… {share:.0%}".replace("%", " %"), 10, DIM)
            self.bar(20, y + 24, self.width, 6, LINE)
            self.bar(20, y + 24, self.width * share, 6, GREEN)
            y += 40
        return y

    # -- Suivi ----------------------------------------------------------------

    def tick(self):
        """Une fois par seconde : suite du journal, relevés, affichage.

        Seule la page Mapping a un chrono. Les autres attendent du nouveau, ou la minute suivante.
        """
        more = False
        try:
            path = self.store.get("log")
            more = bool(path) and self.tracker.poll(path)
            if path and not more and not self.scanning and self.store.get("history") != path:
                self.scanning = self.stale = True
                threading.Thread(target=self.scan, args=(path,), daemon=True).start()
            self.log_error = "" if path else "Indique l'emplacement de Client.txt dans Paramètres"
        except OSError:
            self.log_error = "Client.txt est introuvable : vérifie son emplacement dans Paramètres"
        while not more and not self.results.empty():  # un relevé va à la map jouée à ce moment : lire d'abord le journal
            action, values = self.results.get()
            action(*values)
            self.stale = True
        self.stale |= more
        if self.message[0].endswith(capture.AWAY) and capture.front():  # il est revenu : le message n'a plus lieu d'être
            self.message = ("", DIM)
        if not more:
            self.remind()
        if time.time() - self.priced > 3600:
            self.priced = time.time()
            threading.Thread(target=prices.refresh, daemon=True).start()
        due = self.page == "mapping" or self.stale or time.time() - self.drawn >= 60
        if due and not more and self.page != "settings" and self.root.state() != "iconic":
            self.draw()
        self.next = self.root.after(20 if more else 1000, self.tick)

    def watch_updates(self):
        self.look_for_update()
        self.root.after(3_600_000, self.watch_updates)

    def hear(self):
        while not self.heard.empty():
            action, values = self.heard.get()
            action(*values)
        if self.next and not self.results.empty():  # montrer un relevé dès qu'il est lu
            self.root.after_cancel(self.next)
            self.tick()
        self.root.after(100, self.hear)

    def look_for_update(self):
        def run():
            try:
                update = updates.find()
                answer = (f"Mise à jour disponible : {update.version}" if update else
                          f"OniTracker est à jour · {__version__}")
            except updates.FAILURES:
                update, answer = None, f"Version {__version__} · GitHub ne répond pas"
            self.heard.put((self.offer, (update, answer)))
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
        self.show_update()

    def show_update(self):
        """En haut de la page de lancement, puis dans un bandeau s'il y a une nouvelle version, et dans Paramètres."""
        if self.loading:
            self.draw()
        elif self.update:
            self.news.configure(text=self.answer)
            if self.updating:
                self.accept.pack_forget()
            else:
                self.accept.pack(side="left", padx=self.px(8))
            self.notice.pack(fill="x", before=self.canvas)
            self.root.update_idletasks()  # placer le bandeau avant tout autre affichage
        if self.page == "settings" and self.form:
            self.form.show_answer()

    def upgrade(self):
        self.updating = True
        self.canvas.configure(cursor="")
        self.show_download(0)

        def run():
            path = updates.download(self.update, lambda share: self.heard.put((self.show_download, (share,))))
            self.heard.put((self.downloaded, (path,)))
        threading.Thread(target=run, daemon=True).start()

    def show_download(self, share):
        self.say(f"Téléchargement de la mise à jour… {share} %")

    def downloaded(self, path):
        """Fermer OniTracker pour laisser l'installeur le remplacer et le rouvrir."""
        if path:
            self.setup = path
            if not self.waiting:
                self.save(updated=time.time())
            self.say("OniTracker se ferme et se rouvre à jour…")
            self.root.after(1500, self.close)
        else:
            self.updating = False
            self.say("Téléchargement raté : réessaie")

    def alert(self, way):
        """Relevé oublié ou incomplet, à signaler de cette façon si elle est choisie dans Paramètres."""
        if way not in self.store.get("reminders", [*REMINDERS]):
            return None
        character, key = self.tracker.state["character"], self.key("hotkey").name
        left = reminder.pending(self.store, self.tracker.state, self.now())
        lacking = reminder.missing(self.store, character, self.seen, left, time.time())
        if lacking:
            since = max(self.seen.at, left.since) if left else self.seen.at
            return Alert(*(("XP manquante", f"Survole la barre d'XP et refais {key}") if lacking == "xp" else
                           ("Loot manquant", f"Ouvre ton inventaire et refais {key}")), since)
        if left and reminder.forgotten(self.store, character, left):
            return Alert(self.words(), f"Encore {left.left:.0f} s pour la map d'avant" if left.left else "", left.since)

    def ring(self, use):
        title = self.store.get(use.title, use.default)
        path = ASSETS / sound.SOUNDS[title] if title in sound.SOUNDS else self.folder / use.own
        capture.play(sound.at_volume(path, self.volume(use)))

    def volume(self, use):
        return self.store.get(use.volume, 10)

    def words(self):
        """Texte du rappel, au choix du joueur."""
        return self.store.get("words") or "Pense à screen !"

    def remind(self):
        """Un son au moment de l'oubli, pas pour un ancien au lancement ; un texte sur le jeu tant qu'il dure."""
        alert = self.alert("sound")
        if alert and alert.since != self.reminded and time.time() - alert.since < 15:
            self.reminded = alert.since
            self.ring(REMINDER)
        alert = self.alert("overlay")
        place = alert and capture.front()
        if time.time() - self.noticed < 1:
            pass  # laisser lire « Image prise »
        elif place:
            self.overlay.show(alert.title, alert.detail, place[1])
        else:
            self.overlay.hide()

    def shutter(self, place):
        """Dire que l'image est prise : le joueur peut bouger pendant la lecture."""
        chosen = self.store.get("shot", ["sound"])
        if "sound" in chosen:
            self.ring(SHUTTER)
        if "overlay" in chosen:
            self.noticed = time.time()
            self.overlay.show("Image prise, tu peux bouger", "", place, DONE)
            self.root.after(1100, self.remind)

    def now(self):
        """Heure courante, ou dernière activité connue si le jeu s'est arrêté sans le dire."""
        return time.time() if capture.game_running() else self.tracker.state["seen"]

    def key(self, setting):
        return capture.Key(*self.store.get(setting, capture.DEFAULTS[setting]))

    def mute(self):
        """Ne plus écouter les touches, le temps d'en choisir une autre."""
        if self.hotkey:
            self.hotkey.stop()
            self.hotkey = None

    def listen(self):
        self.mute()
        self.hotkey = capture.Hotkeys([self.key(setting) for setting in KEYS], self.library, self.known,
                                      lambda *result: self.heard.put((self.shutter, result)),
                                      lambda *result: self.results.put((self.receive, result)),
                                      lambda *result: self.heard.put((self.appraise, result)))

    def scan(self, path):
        """Relire le passé de Client.txt sans bloquer la fenêtre."""
        try:
            result = history.scan(path)
        except OSError:
            result = None
        self.results.put((self.add_history, (path, result)))

    def add_history(self, path, logins):
        self.scanning = False
        if logins is not None:
            character = self.character()
            unknown = history.add(self.store, logins, character["name"] if character else "")
            self.save(history=path, found=history.found(logins), unknown=unknown)

    def appraise(self, found, place):
        """Poser les prix sur l'onglet du stash qui vient d'être lu."""
        if not place:
            self.message, self.stale = (str(found), RED), True
        elif isinstance(found, Exception):
            self.tags.show(place, str(found), [])
        elif not found:
            self.tags.show(place, "Aucun prix connu pour cet onglet", [])
        else:
            chaos, unit = prices.current().chaos, self.store.get("pricing", "pile") == "unit"
            cells = [cell for cell in found[1] if cell.count != 0 and cell.place.name in chaos]
            tags = [(cell.place, "?" if not unit and cell.count is None else
                     prices.short(chaos[cell.place.name] * (1 if unit else cell.count))) for cell in cells]
            total = prices.show(sum(chaos[cell.place.name] * (cell.count or 0) for cell in cells))
            unread = sum(cell.count is None for cell in cells)
            self.tags.show(place, "Prix à l'unité" if unit else f"Onglet : {total}" + (
                f" · {plural(unread, 'pile')} non lue{'s' if unread > 1 else ''}" if unread else ""), tags)

    def receive(self, at, total, piles, cells, gold):
        """Enregistrer ce qu'un appui a permis de lire : XP, loot, currency, or."""
        character = self.tracker.state["character"]
        read, problems, self.last = [], [], []
        if not character:
            problems.append("Ajoute d'abord ton personnage")
        else:
            ignored = self.store.get("ignored", [])
            kept = [pile for pile in piles if pile.slot not in ignored] if isinstance(piles, list) else []
            when = reminder.moment(self.store, character, at)
            what = {name for name, value, kind in (("xp", total, int), ("loot", piles, list)) if isinstance(value, kind)}
            if what:
                self.seen = reminder.add(self.seen, reminder.pending(self.store, self.tracker.state, at), at, what)
            with self.store.db:
                if isinstance(total, int):
                    self.record_xp(character, when, total)
                    read.append(f"XP {total:,}".replace(",", " "))
                if kept:
                    if self.record_loot(character, when, kept):
                        read.append(f"loot : {plural(len(kept), 'pile')}")
                    else:
                        kept = []
                        read.append("inventaire ignoré, aucune map jouée juste avant")
                elif isinstance(piles, list):
                    read.append("inventaire vide")
                if isinstance(cells, list):
                    self.record_currency(character, at, cells, piles)
                    read.append("currency")
                if isinstance(gold, int):
                    row = self.store.db.execute("INSERT INTO golds(league,at,count) VALUES(?,?,?)",
                                                (self.character(character)["league"], at, gold)).lastrowid
                    self.last.append(lambda: self.store.db.execute("DELETE FROM golds WHERE id=?", (row,)))
            if isinstance(cells, Exception):
                problems.append(f"Currency : {cells}")
            missing = sum(pile.count is None for pile in kept)
            if missing:
                problems.append(f"{plural(missing, 'quantité')} à compléter")
            if isinstance(piles, Exception):
                problems.append(f"Loot : {piles}")
            if isinstance(total, Exception) and not (read and isinstance(total, ocr.NoTooltip)):
                problems.append(str(total))
        self.message = (f"{datetime.fromtimestamp(at):%H:%M} · " + " · ".join(read + problems),
                        GOLD if read and problems else GREEN if read else RED)

    def record_xp(self, character, at, total):
        level = game.level_of(total)
        reading = self.store.db.execute("INSERT INTO readings(character,at,total) VALUES(?,?,?)",
                                        (character, at, total)).lastrowid
        self.store.db.execute("UPDATE characters SET level=? WHERE id=? AND coalesce(level,0)<?",
                              (level, character, level))
        self.last.append(lambda: self.store.db.execute("DELETE FROM readings WHERE id=?", (reading,)))

    def record_loot(self, character, at, piles):
        """Renvoie False si ces piles ne viennent pas d'une map."""
        new, found = {}, []
        for pile in piles:
            item = new.get(pile.item, pile.item)
            if pile.name:
                item = loot.found_item(self.store, pile.name, inventory.encode(pile.icon))
            elif item < 0:
                icon = inventory.encode(pile.icon)
                item = new[item] = loot.add_item(self.store, icon)
                self.known[item] = icon
            found.append((pile.slot, item, pile.count))
        haul = loot.record(self.store, character, at, found)
        if haul:
            self.last.append(lambda: loot.delete(self.store, haul))
        return bool(haul)

    def record_currency(self, character, at, cells, piles):
        """Les cases ignorées pour le loot comptent aussi : ce sont des currency que le joueur possède."""
        names = {row["id"]: row["name"] for row in self.store.rows("SELECT id,name FROM items")}
        bag = [(pile.name or names.get(pile.item), pile.count) for pile in piles]
        stock = currency.record(self.store, self.character(character)["league"], at, cells, bag)
        self.last.append(lambda: currency.delete(self.store, stock))

    @property
    def library(self):
        return self.folder / "icones.zip"

    def complete_library(self):
        """Télécharger les icônes que cette version d'OniTracker connaît et qui ne sont pas encore sur le PC."""
        urls = names.missing(self.library)
        if urls:
            self.message = ("Téléchargement des icônes du jeu…", DIM)
            threading.Thread(target=lambda: self.results.put((self.add_library, (names.download(self.library, urls),))),
                             daemon=True).start()

    def add_library(self, missed):
        self.message = ((f"{plural(missed, 'icône')} du jeu à télécharger au prochain lancement", GOLD) if missed else
                        ("Icônes du jeu prêtes", GREEN))
        self.images = {key: image for key, image in self.images.items() if key[0] != "item"}

    def clear_loot(self, hauls, where):
        if messagebox.askyesno("Supprimer ce loot ?", f"Supprimer tout le loot relevé {where} ?\n\nL'XP, les maps et les "
                               "noms des objets sont gardés.", icon="warning", default="no", parent=self.root):
            with self.store.db:
                for haul in hauls:
                    loot.delete(self.store, haul.id)
            self.draw()

    def undo(self):
        """Supprimer ce que le dernier appui a enregistré."""
        with self.store.db:
            for action in self.last:
                action()
        self.last, self.seen, self.message = [], None, ("Dernier relevé supprimé", DIM)
        self.draw()

    # -- Dessin ---------------------------------------------------------------

    def scroll(self, event):
        way = -1 if event.delta > 0 else 1
        if event.widget is self.listed and self.listed.yview()[way > 0] != (way > 0):  # elle peut encore défiler
            self.listed.yview_scroll(way, "units")
        elif self.canvas.bbox("all") and self.canvas.bbox("all")[3] > self.canvas.winfo_height():
            self.canvas.yview_scroll(way, "units")

    def text(self, x, y, text, size=10, color=TEXT, bold=False, anchor="nw", click=None, width=0):
        item = self.canvas.create_text(self.px(x), self.px(y), text=text, fill=color, anchor=anchor,
                                       width=self.px(width),
                                       font=(FONT, -self.px(size * 4 / 3), "bold" if bold else "normal"))
        self.clickable(item, click)
        return item

    def box(self, x, y, w, h, fill=CARD, outline=LINE, radius=7, click=None):
        x, y, w, h, r = map(self.px, (x, y, w, h, radius))
        a, b = x + w, y + h
        points = (x + r, y, a - r, y, a, y, a, y + r, a, b - r, a, b, a - r, b, x + r, b, x, b, x, b - r, x, y + r, x, y)
        doubled = [v for i in range(0, 24, 2) for v in points[i:i + 2] * (1 if (i // 2) % 3 == 2 else 2)]
        self.clickable(self.canvas.create_polygon(doubled, smooth=True, fill=fill, outline=outline), click)

    def picture(self, x, y, image, click=None):
        self.clickable(self.canvas.create_image(self.px(x), self.px(y), image=image, anchor="nw"), click)

    def bar(self, x, y, w, h, color):
        self.canvas.create_rectangle(*map(self.px, (x, y, x + w, y + h)), fill=color, width=0)

    def button(self, x, y, w, label, click, color=TEXT):
        self.box(x, y, w, 28, CARD, LINE, click=click)
        self.text(x + w / 2, y + 14, label, 9, color, anchor="center", click=click)

    def cards(self, y, cards):
        """Grille de trois colonnes. Renvoie le bas de la grille."""
        w = (self.width - 16) / 3
        for i, (label, value, color) in enumerate(cards):
            x, top = 20 + i % 3 * (w + 8), y + i // 3 * 66
            self.box(x, top, w, 58)
            self.text(x + 12, top + 8, label, 9, DIM)
            self.text(x + 12, top + 25, value, 15, color, True)
        return y + (len(cards) + 2) // 3 * 66

    def clickable(self, item, action):
        if action:
            self.canvas.tag_bind(item, "<Button-1>", lambda _: action())
            self.canvas.tag_bind(item, "<Enter>", lambda _: self.canvas.configure(cursor="hand2"))
            self.canvas.tag_bind(item, "<Leave>", lambda _: self.canvas.configure(cursor=""))

    def go(self, **where):
        """Changer de page, de période ou de jour affiché."""
        self.__dict__.update(where)
        self.canvas.configure(cursor="")
        self.canvas.yview_moveto(0)
        self.draw()

    def draw(self):
        self.stale, self.drawn = False, time.time()
        self.canvas.delete("!kept")
        self.listing = False
        self.width = max(400, self.canvas.winfo_width() / self.scale) - 40  # largeur utile, marges de 20
        self.canvas.create_image(self.px(18), self.px(11), image=self.images["logo"], anchor="nw")
        bottom = self.draw_loading() if self.loading else self.draw_page()
        self.canvas.itemconfigure("kept", state="normal" if self.listing else "hidden")
        self.reach(bottom)

    def reach(self, bottom):
        """Laisser défiler la page jusqu'ici."""
        self.canvas.configure(scrollregion=(0, 0, 1, max(self.px(bottom + 16), self.canvas.winfo_height())))

    def draw_page(self):
        """Personnage joué, onglets et page affichée. Renvoie le bas de la page."""
        character = self.character()
        if character:
            show = lambda: self.go(page="character", viewed=None)
            level = f" · {character['level']}" if character["level"] else ""
            self.picture(20 + self.width - 24, 18, self.emblem(character["title"], "chip"), show)
            self.text(20 + self.width - 32, 30, character["name"] + level, 10, anchor="e", click=show)
        fonts = [tkfont.Font(family=FONT, size=-self.px(11 * 4 / 3), weight="bold" if page == self.page else "normal")
                 for page, _ in PAGES]
        used = sum(font.measure(title) for font, (_, title) in zip(fonts, PAGES)) / self.scale
        x, gap = 20, min(22, (self.width - used) / (len(PAGES) - 1))  # les onglets se rapprochent si la fenêtre est étroite
        for page, title in PAGES:
            here = page == self.page
            item = self.text(x, 56, title, 11, TEXT if here else DIM, here,
                             click=lambda page=page: self.go(page=page, day=None, viewed=None, days=DAYS))
            right = self.canvas.bbox(item)[2]
            if here:
                self.canvas.create_rectangle(self.px(x), self.px(80), right, self.px(82), fill=GREEN, width=0)
            x = right / self.scale + gap

        if self.page != "settings" and self.form:
            self.form.destroy()
            self.form = None
        if self.page == "settings":
            bottom = self.draw_settings()
        elif self.page == "character":
            bottom = self.draw_character()
        elif self.page == "history" and (self.viewed or character):
            bottom = self.draw_history(self.viewed or character["id"])
        elif not character:
            self.text(20, 110, "Choisis le personnage que tu joues dans l'onglet Personnage.", 11, DIM,
                      width=self.width)
            bottom = 140
        elif self.page == "currency":
            bottom = self.draw_currency(character)
        else:
            bottom = self.draw_mapping(character["id"])
        return bottom

    def character(self, character=None):
        """Le personnage demandé, sinon celui qui est joué."""
        return self.store.row("SELECT * FROM characters WHERE id=?", character or self.tracker.state["character"])

    def draw_mapping(self, character):
        now = self.now()
        self.draw_banner(now)
        y = 222
        error = self.log_error
        text, color = (error, RED) if error else self.message
        if text:
            item = self.text(20, y, text, 10, color, width=self.width - 70)
            if self.last and not error:
                self.text(20 + self.width, y, "Annuler", 10, DIM, anchor="ne", click=self.undo)
            y = self.canvas.bbox(item)[3] / self.scale + 8

        self.tabs(y, "period", ("session", "Session"), ("today", "Aujourd'hui"))
        if self.period == "today":
            start, end = stats.day_bounds(time.time())
        else:
            period = stats.last_session(self.store, character, now)
            start, end = period[0] if period else now, now + 1
            readings = self.store.row("SELECT min(at) AS at FROM readings WHERE character=? AND at>=?",
                                      character, start - 60)
            start = min(start, readings["at"] or start)
        return self.draw_summary(stats.summarize(self.store, character, start, end, now), y + 42)

    def tabs(self, y, name, *choices):
        """Boutons côte à côte, pour choisir ce que montre la page."""
        wide = (self.width - 8 * (len(choices) - 1)) / len(choices)
        for i, (value, title) in enumerate(choices):
            here, click = value == getattr(self, name), lambda value=value: self.go(**{name: value})
            x = 20 + i * (wide + 8)
            self.box(x, y, wide, 30, CARD if here else BG, GREEN if here else LINE, click=click)
            self.text(x + wide / 2, y + 15, title, 10, TEXT if here else DIM, here, "center", click)

    def draw_banner(self, now):
        state, zone = self.tracker.state, self.tracker.state["zone"]
        kind = zone["kind"] if zone else None
        running = capture.game_running()
        title = zone["name"] if zone else "Connecte-toi avec ton personnage" if running else "En attente du jeu"
        color, status = COLORS.get(kind, DIM), STATUS.get(kind, "JEU OUVERT" if running else "HORS JEU")
        if state["paused"]:
            status, color = "EN PAUSE", GOLD
        elif state["afk"]:
            status, color = "AFK · hors temps de jeu", COLORS["afk"]
        alert = self.alert("banner")
        if alert:
            status, title, color = alert.detail or f"{status} · {title}", alert.title, RED
        self.box(20, 94, self.width, 116)
        picture = self.images["map" if kind == "map" else "hideout"]
        self.canvas.create_image(self.px(19 + self.width), self.px(95), image=picture, anchor="ne")
        self.canvas.create_oval(*map(self.px, (36, 111, 44, 119)), fill=color, width=0)
        self.text(52, 107, status, 9, color, True)
        self.text(36, 126, title, 16, RED if alert else TEXT, True, width=self.width - 120)
        live = self.store.row("SELECT run,kind,started FROM stays WHERE id=?", state["stay"])
        seconds = None
        if live and live["run"] and live["kind"] != "afk":
            seconds = self.store.row("SELECT sum(coalesce(ended,?)-started) AS s FROM stays WHERE run=? "
                                     "AND kind!='afk'", now, live["run"])["s"]
        elif live:
            seconds = now - live["started"]
        if seconds is not None:
            self.text(36, 158, clock(max(0, seconds)), 24, color, True)
        if zone:
            def toggle():
                self.tracker.pause(time.time())
                self.draw()
            label = "Reprendre" if state["paused"] else "Pause"
            self.box(20 + self.width - 92, 174, 80, 26, BG, LINE, click=toggle)
            self.text(20 + self.width - 52, 187, label, 9, TEXT, anchor="center", click=toggle)

    def draw_summary(self, data, y):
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
        y = self.cards(y, cards) + 10

        self.text(20, y, "Répartition du temps", 11, TEXT, True)
        if data.afk:
            self.text(20 + self.width, y + 2, f"AFK {clock(data.afk)}, retiré du temps de jeu", 9, COLORS["afk"], anchor="ne")
        y += 28
        self.bar(20, y, self.width, 6, LINE)
        x, legend = 20, 20
        for kind, seconds in data.kinds.items():
            if data.seconds and seconds:
                share = seconds / data.seconds
                self.bar(x, y, share * self.width, 6, COLORS[kind])
                item = self.text(legend, y + 13, f"{LABELS[kind]} {share:.0%}".replace("%", " %"), 9, COLORS[kind])
                x, legend = x + share * self.width, self.canvas.bbox(item)[2] / self.scale + 16
        y += 44

        if data.loot:
            y = self.draw_loot(data, y)
        self.text(20, y, "Maps", 11, TEXT, True)
        right = 20 + self.width
        for title, offset in (("XP", 120), ("Morts", 70), ("Durée", 0)):
            self.text(right - offset, y + 3, title, 9, DIM, anchor="ne")
        y += 26
        for run in data.runs:
            self.canvas.create_line(*map(self.px, (20, y, right, y)), fill=LINE)
            self.text(20, y + 7, f"{datetime.fromtimestamp(run.started):%H:%M}", 10, DIM)
            self.text(64, y + 7, run.name, 10)
            self.text(right - 120, y + 7, amount(run.xp, True), 10, RED if (run.xp or 0) < 0 else DIM, anchor="ne")
            self.text(right - 70, y + 7, run.deaths or "", 10, RED, anchor="ne")
            self.text(right, y + 7, clock(run.seconds), 10, anchor="ne")
            y += 32
            if run.loot:
                item = self.text(64, y - 5, self.recap(run.loot, self.open), 9, DIM, width=self.width - 74)
                hauls = [haul for haul in data.hauls if haul.run == run.id]
                self.text(right, y - 7, "×", 12, DIM, anchor="ne",
                          click=lambda hauls=hauls, name=run.name: self.clear_loot(hauls, f"dans {name}"))
                y = self.canvas.bbox(item)[3] / self.scale + 7
        if not data.runs:
            self.text(20, y, "Aucune map sur cette période.", 10, DIM)
            y += 24
        return y

    def draw_loot(self, data, y):
        """Valeur du loot, puis une case par objet : tous si la partie est ouverte, sinon selon le réglage."""
        def toggle():
            self.open = not self.open
            self.draw()
        right, total = 20 + self.width, prices.worth(data.loot)
        self.text(20, y, "Loot", 11, TEXT, True)
        self.text(right, y + 2, "Réduire" if self.open else "Tout afficher", 9, GREEN, anchor="ne", click=toggle)
        if self.open:
            self.text(right - 70, y + 2, "Tout supprimer", 9, DIM, anchor="ne",
                      click=lambda: self.clear_loot(data.hauls, "sur cette période"))
        y += 28
        self.box(20, y, self.width, 58, click=toggle)
        self.text(32, y + 8, f"Valeur estimée · {plural(len(data.loot), 'objet')}", 9, DIM, click=toggle)
        self.text(32, y + 25, prices.show(total.chaos), 15, GOLD, True, click=toggle)
        incomplete = sum(pile.count is None or not pile.name for pile in data.loot)
        self.text(right - 12, y + 8, f"Prix du {datetime.fromtimestamp(prices.current().at):%d/%m à %H:%M}", 9, DIM, anchor="ne", click=toggle)
        self.text(right - 12, y + 31, f"{plural(incomplete, 'objet')} à compléter" if incomplete else
                  f"{total.unknown} sans prix" if total.unknown else "", 9, GOLD if incomplete else DIM,
                  anchor="ne", click=toggle)
        y += 66
        if self.open:
            piles = sorted(data.loot, key=lambda pile: (bool(pile.count and pile.name), -(prices.value(pile) or 0)))
        else:
            piles = self.precious(data.loot)
        w = (self.width - 8) / 2
        for i, pile in enumerate(piles):
            x, top, click = 20 + i % 2 * (w + 8), y + i // 2 * 52, lambda pile=pile: ItemForm(self, pile)
            self.box(x, top, w, 44, click=click)
            self.picture(x + 8, top + 6, self.icon(pile), click)
            mark = names.numeral(pile.name or "")
            for dx, dy, color in ((-1, 0, BG), (1, 0, BG), (0, -1, BG), (0, 1, BG), (0, 0, "white")):
                self.text(x + 41 + dx, top + 40 + dy, mark, 8, color, True, "se", click)
            self.text(x + 48, top + 5, pile.count or "?", 12, TEXT if pile.count else GOLD, True, click=click)
            self.text(x + 48, top + 25, pile.name or "À nommer", 9, DIM if pile.name else GOLD, click=click)
            if prices.value(pile) is not None:
                self.text(x + w - 10, top + 8, prices.show(prices.value(pile)), 9, GOLD, anchor="ne", click=click)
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

    def icon(self, pile):
        """Icône du jeu si l'objet a un nom connu, sinon celle vue dans l'inventaire, ramenée à 32 points."""
        key = "item", pile.item, pile.name
        if key not in self.images:
            seen = names.art(self.library, pile.name) or pile.icon
            image = tk.PhotoImage(data=base64.b64encode(seen)) if seen else tk.PhotoImage(width=1, height=1)
            wanted = self.px(32)
            image = image.zoom(max(1, round(4 * wanted / image.width()))).subsample(4)
            self.images[key] = image
        return self.images[key]

    @staticmethod
    def xp_per_map(data):
        known = [run.xp for run in data.runs if run.xp is not None]
        return sum(known) / len(known) if known else None

    # -- Currency -------------------------------------------------------------

    def make_list(self):
        """Liste des currency et champ de recherche, gardés d'un affichage à l'autre pour ne pas couper la frappe."""
        self.listing = False  # affichés en ce moment
        self.listed = tk.Canvas(self.canvas, bg=BG, highlightthickness=0, yscrollincrement=self.px(23))
        style = ttk.Style(self.root)
        style.configure("List.Vertical.TScrollbar", background=EDGE, troughcolor=BG, bordercolor=BG, lightcolor=EDGE,
                        darkcolor=EDGE, arrowsize=self.px(10), relief="flat")
        style.layout("List.Vertical.TScrollbar", [("Vertical.Scrollbar.trough", {"sticky": "ns", "children": [
            ("Vertical.Scrollbar.thumb", {"expand": "1", "sticky": "nswe"})]})])
        style.map("List.Vertical.TScrollbar", background=[("disabled", BG), ("active", DIM)],
                  lightcolor=[("disabled", BG)], darkcolor=[("disabled", BG)])
        self.slide = ttk.Scrollbar(self.canvas, command=self.listed.yview, style="List.Vertical.TScrollbar")
        self.listed.configure(yscrollcommand=self.slide.set)
        self.sought = tk.StringVar()
        self.search = tk.Entry(self.canvas, textvariable=self.sought, bg=CARD, fg=TEXT, insertbackground=TEXT, relief="flat",
                               bd=0, highlightthickness=0, font=(FONT, -self.px(13)))
        hint = tk.Label(self.search, text="Rechercher", bg=CARD, fg=DIM, bd=0, padx=0, pady=0, font=(FONT, -self.px(13)),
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
        self.windows = [self.canvas.create_window(0, 0, window=widget, anchor="nw", state="hidden", tags="kept")
                        for widget in (self.listed, self.slide, self.search)]

    def draw_currency(self, character):
        stocks, now, right = currency.history(self.store, character["league"]), self.now(), 20 + self.width
        gold = currency.gold(self.store, character["league"])
        if not stocks:
            y = self.draw_gold(gold, 98) if gold else 98
            item = self.text(20, y + 2, f"Ouvre l'onglet currency de ton stash avec ton inventaire, puis appuie sur "
                             f"{self.key('hotkey').name} : tes currency s'afficheront ici. En survolant la barre d'XP, "
                             "le même appui relève aussi l'XP.", 11, DIM, width=self.width)
            return self.canvas.bbox(item)[3] / self.scale
        self.tabs(98, "span", ("session", "Session"), ("today", "Aujourd'hui"), ("all", "Depuis le début"))
        period = stats.last_session(self.store, character["id"], now)
        start = {"session": period[0] if period else now, "today": stats.day_bounds(time.time())[0], "all": 0}[self.span]
        rows, profit = currency.rows(stocks, start), currency.profit(stocks, start)
        y, half = 138, (self.width - 8) / 2
        self.box(20, y, half, 74, outline=GREEN if self.chart == "" else LINE, click=lambda: self.open_chart(""))
        for x, label, chaos, color, signed in (
                (32, "Stash + inventaire", sum(row[5] or 0 for row in rows), GOLD, False),
                (40 + half, "PnL", None if profit is None else profit * prices.current().chaos["Divine Orb"],
                 TEXT if not profit else GREEN if profit > 0 else RED, True)):
            click = None if signed else lambda: self.open_chart("")
            if signed:
                self.box(28 + half, y, half, 74)
            form = prices.signed if signed else prices.amount
            self.text(x, y + 8, label, 9, DIM, click=click)
            self.text(x, y + 24, "—" if chaos is None else form(prices.divines(chaos), "div"), 16, color, True, click=click)
            self.text(x, y + 52, "" if chaos is None else form(chaos, "chaos") + ("" if signed else
                      f" · lu le {datetime.fromtimestamp(stocks[-1].at):%d/%m à %H:%M}"), 9, DIM, click=click)
        y += 82
        if self.chart == "":
            y = self.draw_chart(currency.course(stocks, "", start), y, lambda value: prices.amount(value, "div"))

        title = self.text(20, y + 7, "Mes currency", 11, TEXT, True)
        left = self.canvas.bbox(title)[2] / self.scale + 16
        wide = min(right - left, 260)
        self.box(left, y + 2, wide, 30)
        self.held = rows, stocks, currency.since(gold, start), start
        self.draw_list()
        high = LISTED * 46
        for item, (x, top, w, h) in zip(self.windows, ((0, y + 40, right + 2, high), (right + 6, y + 40, 8, high - 4),
                                                       (left + 10, y + 7, wide - 20, 20))):
            self.canvas.coords(item, self.px(x), self.px(top))
            self.canvas.itemconfigure(item, width=self.px(w), height=self.px(h))
        self.listing = True
        y += 40 + high
        moves = currency.moves(stocks, start)
        if not all(row[4] for row in rows):
            item = self.text(20, y, "« ? » : quantité illisible au dernier relevé, la précédente est gardée.", 9, DIM, width=self.width)
            y = self.canvas.bbox(item)[3] / self.scale + 6

        y += 8
        self.text(20, y, "Mouvements", 11, TEXT, True)
        self.text(right, y + 2, "Entre parenthèses : aux derniers prix", 9, DIM, anchor="ne")
        y, chaos = y + 26, prices.current().chaos
        for stock, gaps in moves if self.wide else moves[:ROWS]:
            self.canvas.create_line(*map(self.px, (20, y, right, y)), fill=LINE)
            when = datetime.fromtimestamp(stock.at)
            self.text(20, y + 7, f"{when:%H:%M}" if self.span != "all" else f"{when:%d/%m}", 10, DIM)
            self.text(right, y + 7, prices.gap(stock.gain * chaos["Divine Orb"]), 10, GREEN if stock.gain > 0 else RED, anchor="ne")
            named = [f"{gap:+}\u00a0{name}".replace("-", "−", 1) + (
                f" ({prices.gap(gap * chaos[name])})".replace(" ", "\u00a0") if name in chaos else "")
                     for name, gap in gaps.items()]
            if len(named) > 4 and not self.wide:
                named[3:] = [f"{len(named) - 3}\u00a0autres"]
            item = self.text(64, y + 7, ", ".join(named), 10, width=self.width - 130)
            y = self.canvas.bbox(item)[3] / self.scale + 8
        if not moves:
            self.text(20, y, "Aucun sur cette période. Il faut deux relevés pour les voir.", 10, DIM)
            y += 24
        if len(moves) > ROWS or any(len(gaps) > 4 for _, gaps in moves):
            def toggle():
                self.wide = not self.wide
                self.draw()
            self.button(20, y + 8, self.width, "Réduire" if self.wide else "Tous les mouvements", toggle)
            y += 44
        return y

    def draw_list(self):
        """L'or puis chaque currency, de la plus chère à la moins chère, ou seulement celles recherchées."""
        rows, stocks, gold, start = self.held
        words, right = self.sought.get().lower().split(), 20 + self.width
        found = lambda name: all(word in name.lower() for word in words)
        page, self.canvas, y, self.shown = self.canvas, self.listed, 0, None
        self.canvas.delete("all")
        if gold and found("Or"):
            y = self.draw_gold(gold, y)
        for name, inside, bag, gap, sure, value in rows:
            if not found(name):
                continue
            click = lambda name=name: self.open_chart(name)
            here, top = name == self.chart, y
            self.box(20, y, self.width, 42, outline=GREEN if here else LINE, click=click)
            self.picture(28, y + 5, self.icon(loot.Pile(name, name, b"", None)), click)
            self.text(70, y + 5 if bag else y + 12, name, 10, click=click)
            if bag:
                self.text(70, y + 23, f"{inside} dans le stash + {bag} sur toi", 8, DIM, click=click)
            self.text(right - 128, y + 11, f"{inside + bag}" + ("" if sure else " ?"), 11, TEXT if sure else GOLD, True, "ne", click)
            self.text(right - 84, y + 12, f"{gap:+}".replace("-", "−") if gap else "", 10, GREEN if gap > 0 else RED, anchor="ne",
                      click=click)
            self.text(right - 12, y + 12, "—" if value is None else prices.short(value), 10, GOLD, anchor="ne", click=click)
            y += 46
            if here:
                y = self.draw_chart(currency.course(stocks, name, start), y, lambda value: f"{value:g}")
                self.shown = top, y
        if not y:
            self.text(20, 8, "Aucune currency à ce nom.", 10, DIM)
        self.canvas.configure(scrollregion=(0, 0, 1, self.px(max(y, 46))))
        self.canvas = page

    def draw_gold(self, points, y):
        """L'or du joueur et son évolution. Renvoie le bas de la ligne, ou de son graphe s'il est ouvert."""
        click, right, count = lambda: self.open_chart("Or"), 20 + self.width, points[-1][1]
        whole = lambda value: f"{value:,}".replace(",", " ").replace("-", "−")
        self.box(20, y, self.width, 42, outline=GREEN if self.chart == "Or" else LINE, click=click)
        for radius, color in ((11, "#8a6a1f"), (9, GOLD), (5, "#d9a92f")):
            self.clickable(self.canvas.create_oval(*map(self.px, (44 - radius, y + 21 - radius, 44 + radius, y + 21 + radius)),
                                                   fill=color, width=0), click)
        self.text(70, y + 12, "Or", 10, click=click)
        gap = count - points[0][1]
        self.text(right - 128, y + 11, whole(count), 11, TEXT, True, "ne", click)
        if gap:
            self.text(right - 12, y + 12, ("+" if gap > 0 else "") + whole(gap), 10, GREEN if gap > 0 else RED, anchor="ne", click=click)
        y += 46
        return self.draw_chart(points, y, amount) if self.chart == "Or" else y

    def open_chart(self, name):
        """Un deuxième clic referme le graphe."""
        self.chart = None if name == self.chart else name
        self.draw()
        if self.chart and self.shown:  # faire défiler la liste juste assez pour voir le graphe
            top, bottom = map(self.px, self.shown)
            whole, high, seen = self.listed.bbox("all")[3], self.px(LISTED * 46), self.listed.canvasy(0)
            if bottom > seen + high:
                self.listed.yview_moveto(min(bottom - high + self.px(23), top) / whole)

    def draw_chart(self, points, y, form):
        """Petit graphe en marches : une quantité ne change que d'un relevé à l'autre."""
        right, high = 20 + self.width, 96
        self.box(20, y, self.width, high)
        if len(points) < 2:
            self.text(20 + self.width / 2, y + high / 2, "Le graphe apparaîtra au prochain relevé.", 9, DIM, anchor="center")
            return y + high + 8
        times, values = zip(*points)
        low, top = min(values), max(values)
        across = lambda at: 90 + (at - times[0]) / (times[-1] - times[0]) * (self.width - 86)
        down = lambda value: y + (38 if low == top else 66 - (value - low) / (top - low) * 50)
        for value in {low, top}:
            self.canvas.create_line(*map(self.px, (90, down(value), right - 16, down(value))), fill=LINE)
            self.text(82, down(value), form(value), 8, DIM, anchor="e")
        line = [across(times[0]), down(values[0])]
        for at, value in points[1:]:
            line += [across(at), line[-1], across(at), down(value)]
        self.canvas.create_line(*map(self.px, line), fill=GREEN, width=self.px(2))
        x, end = line[-2:]
        self.canvas.create_oval(*map(self.px, (x - 3, end - 3, x + 3, end + 3)), fill=GREEN, width=0)
        shape = "%H:%M" if stats.day_bounds(times[0]) == stats.day_bounds(times[-1]) else "%d/%m %H:%M"
        for at, x, anchor in ((times[0], 90, "nw"), (times[-1], right - 16, "ne")):
            self.text(x, y + 76, f"{datetime.fromtimestamp(at):{shape}}", 8, DIM, anchor=anchor)
        return y + high + 8

    def draw_history(self, character):
        now = self.now()
        if self.day:
            start, end = self.day
            self.text(20, 98, "‹ Tous les jours", 10, GREEN, click=lambda: self.go(day=None))
            self.text(20 + self.width, 98, day_name(start), 10, TEXT, True, "ne")
            return self.draw_summary(stats.summarize(self.store, character, start, end, now), 126)
        y = 98
        if self.viewed:
            self.text(20, y, "‹ " + self.character(self.viewed)["name"], 10, GREEN,
                      click=lambda: self.go(page="character"))
            y += 28
        days = stats.days(self.store, character, now)
        for start, end, seconds, maps in days[:self.days]:
            click = lambda start=start, end=end: self.go(day=(start, end))
            data, reached = stats.summarize(self.store, character, start, end, now), stats.reached(self.store, character, start, end)
            self.box(20, y, self.width, 82, click=click)
            self.text(34, y + 10, day_name(start), 10, TEXT, True, click=click)
            self.text(20 + self.width - 14, y + 10, " · ".join(filter(None, (reached, duration(seconds)))), 10, DIM,
                      anchor="ne", click=click)
            divines = prices.divines(prices.worth(data.loot).chaos)
            hour, _ = stats.loot_rates(data, divines)
            for i, (label, value, color) in enumerate((
                    ("Maps", str(maps) if maps or not data.kinds["other"] else "Actes", GREEN if maps else TEXT),
                    ("Morts", str(data.deaths), TEXT),
                    ("XP gagnée", amount(data.xp, True), RED if (data.xp or 0) < 0 else TEXT),
                    ("XP / heure", amount(data.xp_hour), TEXT),
                    ("Loot", prices.amount(divines, "div") if data.loot else "—", GOLD if data.loot else TEXT),
                    ("Loot / heure", "—" if hour is None else prices.amount(hour, "div"), TEXT))):
                x = 34 + i * (self.width - 20) / 6
                self.text(x, y + 36, label, 8, DIM, click=click)
                self.text(x, y + 52, value, 10, color, click=click)
            y += 90
        if len(days) > self.days:
            def more():
                self.days += DAYS
                self.draw()
            self.button(20, y, self.width, f"Afficher {plural(min(DAYS, len(days) - self.days), 'jour')} de plus", more)
            y += 36
        if not days:
            self.text(20, y, "Tes journées de jeu apparaîtront ici.", 11, DIM)
        return y + 20

    # -- Personnage -----------------------------------------------------------

    def draw_character(self):
        played, shown, y = self.tracker.state["character"], self.character(self.viewed), 96
        if shown and played and shown["id"] != played:
            self.text(20, y + 2, f"‹ Retour à {self.character(played)['name']}, que tu joues", 10, GREEN,
                      click=lambda: self.go(viewed=None))
            y += 30
        if shown:
            y = self.draw_hero(shown, shown["id"] == played, y)
        everyone = self.store.rows("SELECT * FROM characters ORDER BY level DESC, name")
        others = [row for row in everyone if not shown or row["id"] != shown["id"]]
        names = {row["name"].lower() for row in everyone}
        names.update(self.store.get("dismissed", []))
        found = [seen for seen in self.store.get("found", []) if seen[0].lower() not in names]

        self.text(20, y, "Autres personnages" if shown else "Tes personnages", 11, TEXT, True)
        self.text(20 + self.width, y + 1, "+ Ajouter", 10, GREEN, anchor="ne", click=lambda: CharacterForm(self))
        y += 28
        for row in others:
            self.person(y, row["name"], row["title"], row["league"], row["level"], "Joué" if row["id"] == played else "",
                        lambda row=row: self.go(viewed=row["id"]))
            if row["id"] != played:
                self.button(20 + self.width - 78, y + 9, 68, "Jouer", lambda row=row: self.play(row["id"]), GREEN)
            y += 54
        for name, title, level in found:
            self.person(y, name, title, "vu dans ton journal", level, "Ajouter",
                        lambda name=name: CharacterForm(self, name=name), 18)
            self.text(20 + self.width - 12, y + 22, "×", 14, DIM, anchor="e", click=lambda name=name: self.dismiss(name))
            y += 54
        if self.scanning:
            note = "Lecture de l'historique dans Client.txt…"
        elif found:
            note = "Ajoute seulement tes personnages : un coéquipier régulier peut apparaître ici. × retire la ligne."
        else:
            note = "" if others else "Ajoute ici tes autres personnages."
        if self.store.get("unknown", 0) >= 60:
            note += (f"\n{duration(self.store.get('unknown'))} de jeu sans personnage connu : le journal ne permet "
                     "pas de savoir qui jouait.")
        item = self.text(20, y + 2, note.strip(), 9, DIM, width=self.width)
        return self.canvas.bbox(item)[3] / self.scale + 8 if note else y

    def person(self, y, name, title, detail, level, mark, click, shift=0, outline=LINE):
        self.box(20, y, self.width, 46, outline=outline, click=click)
        self.picture(32, y + 11, self.emblem(title, "chip"), click)
        self.text(66, y + 6, name, 10, TEXT, True, click=click)
        self.text(66, y + 25, f"{title} · {detail}" if title else detail, 9, DIM, click=click)
        right = 20 + self.width - 14
        self.text(right - shift, y + 23, mark, 10, GREEN, anchor="e", click=click)
        self.text(right - 80, y + 23, f"Niv. {level}" if level else "", 10, DIM, anchor="e", click=click)

    def draw_hero(self, character, played, y):
        now, who, right = self.now(), character["id"], 20 + self.width
        self.box(20, y, self.width, 116)
        self.canvas.create_image(self.px(right - 1), self.px(y + 1), image=self.emblem(character["title"], "card"),
                                 anchor="ne")
        self.picture(34, y + 16, self.emblem(character["title"], "medal"))
        self.text(134, y + 12, character["name"], 16, TEXT, True)
        self.text(134, y + 40, f"{character['title'] or 'Classe lue au prochain niveau'} · {character['league']}", 10)
        level = character["level"]
        self.text(134, y + 62, f"Niveau {level}" if level else "Niveau inconnu", 12, GOLD, True)
        last = self.store.row("SELECT total FROM readings WHERE character=? ORDER BY at DESC LIMIT 1", who)
        if last and level == game.level_of(last["total"]) and level < 100:
            floor, target = game.EXPERIENCE[level - 1], game.EXPERIENCE[level]
            share, room = (last["total"] - floor) / (target - floor), self.width - 130
            self.text(right - 16, y + 65, f"{int(share * 1000) / 10:.1f} %".replace(".", ","), 10, anchor="ne")
            self.bar(134, y + 92, room, 6, BG)
            self.bar(134, y + 92, room * share, 6, GOLD)
        y += 126

        x = 20
        for label, w, click, color in (
                ("Personnage joué", 116, None, GREEN) if played else ("Jouer", 116, lambda: self.play(who), GREEN),
                ("Historique", 84, lambda: self.go(page="history", viewed=who), TEXT),
                ("Modifier", 76, lambda: CharacterForm(self, character), TEXT),
                ("Supprimer", 84, lambda: self.delete(character), RED)):
            self.button(x, y, w, label, click, color)
            x += w + 8
        y += 40

        data = stats.summarize(self.store, who, 0, now + 1, now, looted=False)
        y = self.cards(y, (("Temps de jeu", duration(data.seconds), TEXT), ("Maps", str(len(data.runs)), TEXT),
                           ("Morts", str(data.deaths), TEXT), ("Temps en map", duration(data.kinds["map"]), GREEN),
                           ("Moyenne par map", clock(data.average), TEXT),
                           ("Temps AFK", duration(data.afk), COLORS["afk"]))) + 10
        levels = stats.levels(self.store, who, now)[:5]
        if levels:
            self.text(20, y, "Derniers niveaux", 11, TEXT, True)
            self.text(right, y + 3, "Temps de jeu", 9, DIM, anchor="ne")
            y += 26
        for level, at, seconds in levels:
            self.canvas.create_line(*map(self.px, (20, y, right, y)), fill=LINE)
            self.text(20, y + 7, f"Niveau {level}", 10)
            self.text(120, y + 7, f"{day_name(at)}, {datetime.fromtimestamp(at):%H:%M}", 10, DIM)
            self.text(right, y + 7, duration(seconds), 10, anchor="ne")
            y += 32
        return y + 14 if levels else y

    def play(self, character):
        self.tracker.play(character)
        self.go(viewed=None)

    def dismiss(self, name):
        """Ne plus proposer ce nom vu dans le journal. « + Ajouter » permet toujours de le créer."""
        self.save(dismissed=sorted({*self.store.get("dismissed", []), name.lower()}))
        self.go()

    def delete(self, character):
        who, now = character["id"], self.now()
        data = stats.summarize(self.store, who, 0, now + 1, now, looted=False)
        readings = self.store.row("SELECT count(*) AS n FROM readings WHERE character=?", who)["n"]
        if messagebox.askyesno(
                "Supprimer ce personnage ?",
                f"Supprimer {character['name']} d'OniTracker ?\n\nTu perds {duration(data.seconds)} de suivi, "
                f"{plural(len(data.runs), 'map')} et {plural(readings, 'relevé')} d'XP.\n\nEn le recréant, tu "
                "retrouveras ce qui est encore dans Client.txt, mais pas les relevés d'XP et de loot.\n\n"
                "Ton personnage dans le jeu n'est pas concerné.",
                icon="warning", default="no", parent=self.root):
            self.tracker.forget(who)
            self.viewed = None
            self.dismiss(character["name"])

    # -- Paramètres -----------------------------------------------------------

    def draw_settings(self):
        if not self.form:
            self.form = Settings(self)
        width = min(self.width, 640)  # au-delà, les réglages s'éloignent de leur nom
        self.canvas.create_window(self.px(20), self.px(96), window=self.form, anchor="nw", width=self.px(width))
        self.form.fit(self.px(width))
        return 96 + self.form.winfo_reqheight() / self.scale

    def show_part(self, part):
        """Changer de sous-onglet dans Paramètres."""
        self.form.destroy()
        self.form = None
        self.go(part=part)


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


class CharacterForm(Form):
    """Petite fenêtre pour ajouter un personnage ou corriger son nom et sa ligue."""

    def __init__(self, app, character=None, name=""):
        window = tk.Toplevel(app.root, bg=BG)
        super().__init__(app, window)
        self.window, self.character = window, character
        window.title("Modifier le personnage" if character else "Ajouter un personnage")
        window.transient(app.root)
        window.resizable(False, False)
        window.geometry(f"+{app.root.winfo_rootx() + app.px(40)}+{app.root.winfo_rooty() + app.px(120)}")
        window.bind("<Escape>", lambda _: window.destroy())
        self.pack(padx=app.px(20), pady=app.px(16))
        self.name = self.entry("Nom exact du personnage", character["name"] if character else name)
        tk.Label(self, text="Ligue", bg=BG, fg=DIM, font=self.font(9)).pack(anchor="w")
        self.league = ttk.Combobox(self, state="readonly", font=self.font(11))
        running, latest = prices.running(), self.store.row("SELECT league FROM characters ORDER BY id DESC LIMIT 1")
        if character:
            self.league.configure(values=list(dict.fromkeys([*running, character["league"]])))  # sa ligue peut être finie
            self.league.set(character["league"])
        else:
            self.league.configure(values=running)
            self.league.set(latest["league"] if latest and latest["league"] in running else prices.current().league)
        self.league.pack(fill="x", pady=(app.px(3), app.px(10)), ipady=app.px(4))
        self.league.bind("<Return>", lambda _: self.confirm())
        self.error = tk.Label(self, bg=BG, fg=RED, font=self.font(9), anchor="w")
        self.error.pack(fill="x")
        row = tk.Frame(self, bg=BG)
        row.pack(anchor="e", pady=(app.px(8), 0))
        self.button(row, "Annuler", window.destroy).pack(side="left", padx=app.px(8))
        self.button(row, "Enregistrer" if character else "Ajouter", self.confirm).pack(side="left")
        (self.league if name else self.name).focus_set()
        window.grab_set()

    def entry(self, label, value):
        tk.Label(self, text=label, bg=BG, fg=DIM, font=self.font(9)).pack(anchor="w")
        entry = tk.Entry(self, bg=CARD, fg=TEXT, insertbackground=TEXT, relief="flat", font=self.font(11), width=30,
                         highlightthickness=1, highlightbackground=LINE, highlightcolor=GREEN)
        entry.insert(0, value)
        entry.pack(fill="x", pady=(self.app.px(3), self.app.px(10)), ipady=self.app.px(4))
        entry.bind("<Return>", lambda _: self.confirm())
        return entry

    def confirm(self):
        name, league = self.name.get().strip(), self.league.get()
        who = self.character["id"] if self.character else None
        if not name:
            self.error.configure(text="Indique le nom.")
        elif self.store.row("SELECT 1 FROM characters WHERE name=? COLLATE NOCASE AND id IS NOT ?", name, who):
            self.error.configure(text="Ce personnage existe déjà.")
        else:
            with self.store.db:
                if who:
                    self.store.db.execute("UPDATE characters SET name=?, league=? WHERE id=?", (name, league, who))
                else:
                    who = self.store.db.execute("INSERT INTO characters(name,league) VALUES(?,?)",
                                                (name, league)).lastrowid
                if not self.character or self.character["name"] != name:
                    self.store.set("history", None)  # reprendre l'historique pour ce nom
            if not self.app.tracker.state["character"]:
                self.app.tracker.play(who)
            self.window.destroy()
            self.app.go(viewed=who)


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


class Settings(Form):
    """Un sous-onglet de Paramètres : une carte par sujet. Les longues explications se déplient."""

    def __init__(self, app):
        super().__init__(app, app.canvas)
        self.px = app.px
        self.paragraphs, self.boxes, self.width = [], [], 0
        self.about_update = None
        self.tabs = tk.Frame(self, bg=BG)
        self.tabs.pack(fill="x", pady=(0, self.px(12)))
        {"Relevé": self.reading, "Overlay": self.reminding, "Loot": self.valuing, "Application": self.about}[app.part]()

    # Les quatre sous-onglets

    def reading(self):
        card = self.card("Touche de relevé")
        self.ask(card, "hotkey")
        steps = tk.Frame(card, bg=CARD)
        steps.pack(fill="x", pady=(self.px(12), self.px(6)))
        for number, step in enumerate(("En jeu, ouvre ton inventaire.", "Survole la barre d'XP.",
                                       "Pour suivre tes currency, ouvre aussi leur onglet du stash.", "Appuie sur la touche."), 1):
            row = tk.Frame(steps, bg=CARD)
            row.pack(anchor="w", pady=self.px(2))
            side = self.px(20)
            self.label(row, str(number), TEXT, 9, "bold", image=rounded(side, side, side / 2, LINE, CARD),
                       compound="center").pack(side="left")
            self.label(row, step, TEXT).pack(side="left", padx=self.px(8))
        self.note("Une fois avant la première map, puis au retour de chaque map, avant de ranger ton loot.", card)
        self.fold(card, "Si l'XP ou le loot manque", ("OniTracker te le signale. Ce qui est lu est déjà noté : refais juste "
                                                     "l'appui pour le reste.",))

        card = self.card("Cases à ignorer")
        self.note("Clique sur les cases où tu gardes toujours les mêmes piles : elles ne compteront pas comme du loot.", card)
        self.slots(card)

    def reminding(self):
        card = self.card("Rappel en sortie de map")
        self.note("Quand tu quittes une map sans faire de relevé, ou que l'XP ou le loot manque, OniTracker te prévient avec :", card)
        chosen = self.store.get("reminders", [*REMINDERS])
        self.reminders = {way: self.switch(card, label, way in chosen, self.change_reminders) for way, label in REMINDERS.items()}

        card = self.card("Son et texte du rappel")
        self.sounds(card, REMINDER)
        row = tk.Frame(card, bg=CARD)
        row.pack(fill="x", pady=(0, self.px(5)))
        self.label(row, "Texte du rappel, à écrire comme tu veux", DIM).pack(side="left")
        self.label(row, f"{WORDS} caractères au plus", DIM, 9).pack(side="right")
        self.words = tk.StringVar(value=self.app.words())
        self.words.trace_add("write", lambda *_: self.change_words())
        self.field(card, lambda inside: tk.Entry(inside, textvariable=self.words, bg=BG, fg=TEXT, insertbackground=TEXT,
                                                 relief="flat", bd=0, highlightthickness=0, font=self.font(10.5)))
        self.note("Si tu es déjà dans la map suivante, il te prévient encore : un appui pendant la première minute compte "
                  "pour la map d'avant.", card)

        card = self.card("Image prise")
        self.note(f"Dès que l'image est prise avec {self.app.key('hotkey').name}, tu peux bouger. OniTracker te le dit avec :", card)
        chosen = self.store.get("shot", ["sound"])
        self.shot = {way: self.switch(card, label, way in chosen, self.change_shot) for way, label in SHOT.items()}
        self.sounds(card, SHUTTER)

        card = self.card("Prix des objets du stash")
        self.ask(card, "price_key")
        self.note("En jeu, ouvre un onglet du stash et appuie sur la touche : le prix de chaque objet s'affiche dessus, "
                  "jusqu'à ton prochain clic ou 10 secondes. Tu vois :", card)
        self.pricing = self.choice(card, [*PRICING.values()], self.change_pricing)
        self.pricing.set(PRICING[self.store.get("pricing", "pile")])
        self.fold(card, "Onglets sans prix", ("Tablets, Trials et Wombgifts : leur prix dépend de leurs mods, ou n'est pas "
                                              "publié sur poe.ninja. Les onglets normaux ne sont pas lus.",))

    def valuing(self):
        card = self.card("Affichage du loot")
        self.note("Dans le résumé, je veux voir :", card)
        self.reduced = self.choice(card, [*REDUCED.values()], self.change_reduced)
        self.reduced.set(REDUCED[self.store.get("reduced")])
        box = self.box(card, BG, 12, 6, 7)
        box.pack(fill="x", pady=(self.px(10), self.px(4)))
        picked = ", ".join(f"{pile.count} {pile.name}" for pile in EXAMPLE)
        self.note(f"Exemple : si tu ramasses {picked}, tu verras", box.inside, less=24)
        self.example = self.note("", box.inside, less=24)
        self.example.configure(fg=GOLD, text=self.app.recap(EXAMPLE))
        self.note("« Tout afficher » montre toujours chaque objet.", card)

        card = self.card("Ligue des prix")
        self.league = self.choice(card, [prices.label(known.league) for known in prices.leagues()], self.change_league)
        self.league.set(prices.label(prices.current().league))
        self.note("Prix de poe.ninja, mis à jour toutes les heures.", card)
        self.fold(card, "Comment le loot est estimé", (
            "Tout le loot est estimé aux derniers prix connus de cette ligue, même celui des jours passés. Une ligue où "
            "personne n'échange n'a pas de prix et n'est pas proposée. À la fin d'une ligue, OniTracker passe à la suivante "
            "du même type.",))

    def about(self):
        card = self.card("Journal du jeu")
        row = tk.Frame(card, bg=CARD)
        row.pack(fill="x")
        choose = self.button(row, "Choisir Client.txt…", self.browse)
        choose.pack(side="right", padx=(self.px(12), 0))
        self.path = self.note(self.store.get("log") or "Client.txt n'a pas été trouvé.", row, beside=choose)

        if updates.installed():
            card = self.card("Mises à jour")
            row = tk.Frame(card, bg=CARD)
            row.pack(fill="x")
            check = self.button(row, "Vérifier maintenant", self.app.look_for_update)
            check.pack(side="right", padx=(self.px(12), 0))
            self.about_update = self.note(self.app.answer, row, beside=check)
            self.about_update.configure(fg=TEXT)
            self.note("OniTracker cherche aussi seul, au lancement puis toutes les heures.", card)

        card = self.card("Tes données")
        for rank, (title, points) in enumerate(PRIVACY.items()):
            if rank:
                tk.Frame(card, bg=LINE, height=1).pack(fill="x")
            self.fold(card, title, points, row=True)
        self.button(card, "Ouvrir le dossier des données", lambda: os.startfile(self.app.folder)).pack(
            anchor="w", pady=(self.px(8), 0))
        self.note("Emblèmes de classe : icônes de Lorc, Delapouite et Carl Olsen (game-icons.net), licence CC BY 3.0, "
                  f"recolorées.\nOniTracker {__version__} · {NOTICE}", self, 9)

    # Leurs briques

    def ask(self, card, setting):
        """Touche à changer en cliquant dessus. Une seule par sous-onglet."""
        row = tk.Frame(card, bg=CARD)
        row.pack(fill="x")
        self.setting, self.choosing = setting, False
        self.key = tk.Button(row, command=self.ask_key, bg=CARD, activebackground=CARD, relief="flat", bd=0, padx=0, pady=0,
                             highlightthickness=0, compound="center", cursor="hand2", font=self.font(13.5, "bold"))
        self.key.pack(side="left")
        self.key.bind("<FocusOut>", lambda _: self.stop_asking())
        self.key.bind("<Destroy>", lambda _: self.stop_asking())
        self.about_key = self.note("", row, beside=self.key)
        self.show_key(self.app.key(setting).name, TEXT)
        self.describe_key()

    def sounds(self, card, use):
        """Choix d'un son, à tester, et de son volume."""
        about = self.note("Son", card)
        row = tk.Frame(card, bg=CARD)
        row.pack(fill="x", pady=(0, self.px(10)))
        self.button(row, "Tester", lambda: self.app.ring(use)).pack(side="right", padx=(self.px(8), 0))

        def show():
            """La liste propose les sons d'OniTracker, puis celui du joueur s'il en a choisi un."""
            chosen = self.store.get(use.title, use.default)
            choice.configure(values=list(dict.fromkeys([*sound.SOUNDS, chosen, PICK_SOUND])))
            choice.set(chosen)

        def change():
            title, problem = choice.get(), ""
            if title == PICK_SOUND:
                path = filedialog.askopenfilename(parent=self, title="Choisir un son", filetypes=[("Son", "*.wav")])
                title = Path(path).name if path else None
                if path:
                    problem = self.own_sound(Path(path), self.app.folder / use.own)
            if title:
                about.configure(text=problem or "Son", fg=RED if problem else DIM)
                self.settle()
            if title and not problem:
                self.app.save(**{use.title: title})
                self.app.ring(use)
            show()

        def turn(value):
            volume.configure(text=value)
            self.app.save(**{use.volume: value})
        choice = self.choice(row, [], change)
        show()
        row = tk.Frame(card, bg=CARD)
        row.pack(fill="x")
        self.label(row, "Volume", DIM).pack(side="left")
        volume = self.label(row, self.app.volume(use), TEXT, 9.75, "bold")
        volume.pack(side="right")
        Slider(card, self.px, self.app.volume(use), turn).pack(fill="x", pady=(self.px(2), self.px(10)))

    @staticmethod
    def own_sound(path, copy):
        """Garder une copie de ce fichier, qui servira même si l'original est déplacé. Renvoie le problème éventuel."""
        try:
            sound.at_volume(path, 0)
        except ValueError:
            return f"{path.name} n'est pas un .wav que je sais lire (16, 24 ou 32 bits). Le son ne change pas."
        if path != copy:
            shutil.copyfile(path, copy)
        return ""

    def label(self, parent, text, color, size=9.75, weight="normal", **more):
        return tk.Label(parent, text=text, bg=parent["bg"], fg=color, font=self.font(size, weight), justify="left", bd=0,
                        padx=0, pady=0, **more)

    def note(self, text, parent, size=9.75, less=0, beside=None):
        """Texte qui va à la ligne, éventuellement à côté d'un bouton."""
        label = self.label(parent, text, DIM, size, anchor="w")
        if beside:
            label.pack(side="left", padx=(self.px(12), 0) if beside.pack_info()["side"] == "left" else 0)
        else:
            label.pack(fill="x", pady=self.px(4))
        self.paragraphs.append((label, self.px(less + (0 if parent is self else 32)), beside))
        return label

    def box(self, parent, fill, across, down, radius, line=None):
        box = Box(parent, fill, self.px(across), self.px(down), self.px(radius), line)
        self.boxes.append(box)
        return box

    def card(self, title):
        box = self.box(self, CARD, 16, 13, 9, LINE)
        box.pack(fill="x", pady=(0, self.px(10)))
        self.label(box.inside, title, TEXT, 11.25, "bold").pack(anchor="w", pady=(0, self.px(7)))
        return box.inside

    def button(self, parent, text, action):
        button = tk.Button(parent, text=text, command=action, fg=TEXT, activeforeground=TEXT, font=self.font(9.75))
        self.dress(button, button.winfo_reqwidth() + self.px(18), BG, LINE)
        return button

    def dress(self, button, width, fill, line):
        """Donner à un bouton de Windows une forme arrondie, plus claire sous la souris."""
        back = button.master["bg"]
        plain, lit = (rounded(width, self.px(32), self.px(7), color, back, line) for color in (fill, HOVER))
        button.configure(image=plain, compound="center", bg=back, activebackground=back, relief="flat", bd=0, padx=0, pady=0,
                         highlightthickness=0, cursor="hand2")
        button.bind("<Enter>", lambda _: button.configure(image=lit))
        button.bind("<Leave>", lambda _: button.configure(image=plain))

    def switch(self, parent, text, value, action):
        row, chosen = tk.Frame(parent, bg=CARD), tk.BooleanVar(value=value)
        row.pack(fill="x", pady=self.px(5))
        off, on = (self.pill(color, knob, right) for color, knob, right in ((EDGE, TEXT, False), (GREEN, BG, True)))
        button = tk.Checkbutton(row, image=off, selectimage=on, variable=chosen, command=action,
                                indicatoron=False, bg=CARD, activebackground=CARD, selectcolor=CARD, relief="flat",
                                offrelief="flat", overrelief="flat", bd=0, padx=0, pady=0, highlightthickness=0, cursor="hand2")
        button.pack(side="right")
        name = self.label(row, text, TEXT, 10.5, cursor="hand2")
        name.pack(side="left")
        name.bind("<Button-1>", lambda _: button.invoke())
        return chosen

    def pill(self, color, knob, right):
        """Interrupteur : une pastille à gauche ou à droite de sa piste."""
        w, h, side = self.px(40), self.px(22), self.px(16)
        edge, key = (h - side) // 2, ("pill", color)
        if key not in self.app.images:
            image = self.app.images[key] = tk.PhotoImage(width=w, height=h)
            x = w - side - edge if right else edge
            for part, left, top in ((rounded(w, h, h / 2, color, CARD), 0, 0), (rounded(side, side, side / 2, knob, color), x, edge)):
                image.tk.call(image, "copy", part, "-to", left, top)
        return self.app.images[key]

    def fold(self, parent, title, points, row=False):
        """Explication fermée au départ : une ligne entière avec sa flèche au bout, ou un lien vert."""
        color, size = (DIM, 10.5) if row else (GREEN, 9.75)
        closed, opened = (chevron(self.px(13), color, CARD, down) for down in (False, True))
        head = tk.Frame(parent, bg=CARD, cursor="hand2")
        head.pack(fill="x")
        inside = tk.Frame(parent, bg=CARD)
        for point in points:
            self.note(point, inside)
        arrow = tk.Label(head, image=closed, bg=CARD, bd=0)

        def toggle():
            if inside.winfo_manager():
                inside.pack_forget()
            else:
                inside.pack(fill="x", after=head, pady=(0, self.px(6)))
            arrow.configure(image=opened if inside.winfo_manager() else closed)
            self.settle()
        name = tk.Button(head, text=title, command=toggle, bg=CARD, fg=TEXT if row else GREEN, activebackground=CARD,
                         activeforeground=TEXT if row else GREEN, relief="flat", bd=0, padx=0, pady=self.px(6 if row else 3),
                         highlightthickness=0, anchor="w", font=self.font(size), cursor="hand2")
        arrow.pack(side="right" if row else "left", padx=0 if row else (0, self.px(4)))
        name.pack(side="left", fill="x", expand=True)
        arrow.bind("<Button-1>", lambda _: toggle())

    def field(self, parent, make, **where):
        """Cadre arrondi d'un champ, vert quand on y écrit."""
        box = self.box(parent, BG, 10, 7, 7, LINE)
        widget = make(box.inside)
        widget.pack(fill="x")
        widget.bind("<FocusIn>", lambda _: box.paint(GREEN))
        widget.bind("<FocusOut>", lambda _: box.paint(LINE))
        box.pack(fill="x", **where)
        return widget

    def choice(self, parent, values, action):
        box = self.field(parent, lambda inside: ttk.Combobox(inside, values=values, state="readonly", style="Field.TCombobox",
                                                             font=self.font(10)), expand=True)
        box.bind("<<ComboboxSelected>>", lambda _: action())
        box.bind("<MouseWheel>", lambda _: "break")  # la molette fait défiler la page, pas la valeur
        return box

    def slots(self, parent):
        """Grille de l'inventaire, à cliquer pour ignorer des cases."""
        box = self.box(parent, BG, 6, 6, 7)
        box.pack(fill="x", pady=(self.px(6), 0))
        side, gap = self.px(30), self.px(3)
        grid = tk.Canvas(box.inside, bg=BG, highlightthickness=0, width=inventory.COLUMNS * (side + gap),
                         height=inventory.ROWS * (side + gap) - gap + 1, cursor="hand2")
        grid.pack()
        ignored = set(self.store.get("ignored", []))

        def paint(slot):
            color = RED if slot in ignored else CARD
            grid.itemconfigure(items[slot], fill=color, outline=color if slot in ignored else LINE)

        def toggle(slot):
            ignored.symmetric_difference_update({slot})
            paint(slot)
            self.app.save(ignored=sorted(ignored))
        items = []
        for slot in range(inventory.COLUMNS * inventory.ROWS):
            row, column = divmod(slot, inventory.COLUMNS)
            x, y = column * (side + gap), row * (side + gap)
            items.append(grid.create_rectangle(x, y, x + side, y + side))
            grid.tag_bind(items[slot], "<Button-1>", lambda _, slot=slot: toggle(slot))
            paint(slot)

    # Mise en place

    def fit(self, width):
        """Ajuster les textes, puis les cadres, de l'intérieur vers l'extérieur."""
        if width != self.width:
            self.width = width
            self.show_tabs()
        for label, less, beside in self.paragraphs:
            label.configure(wraplength=width - less - (beside.winfo_reqwidth() + self.px(14) if beside else 0))
        for box in reversed(self.boxes):
            box.fit()
        self.update_idletasks()

    def settle(self):
        """Remettre en place après un texte changé ou déplié."""
        if self.app.form is self and self.width:
            self.fit(self.width)
            self.app.reach(96 + self.winfo_reqheight() / self.app.scale)

    def show_tabs(self):
        for tab in self.tabs.winfo_children():
            tab.destroy()
        gap = self.px(8)
        wide = (self.width - 3 * gap) // 4
        self.tabs.configure(height=self.px(32))
        for rank, part in enumerate(PARTS):
            here = part == self.app.part
            tab = tk.Button(self.tabs, text=part, command=lambda part=part: self.app.show_part(part), fg=TEXT if here else DIM,
                            activeforeground=TEXT, font=self.font(10, "bold" if here else "normal"))
            self.dress(tab, wide, CARD if here else BG, GREEN if here else LINE)
            tab.place(x=rank * (wide + gap), y=0, width=wide, relheight=1)  # Tk ajoute sinon une marge à chaque bouton

    def show_answer(self):
        if self.about_update:
            self.about_update.configure(text=self.app.answer)
            self.settle()

    # Changements

    def browse(self):
        path = filedialog.askopenfilename(parent=self, title="Client.txt de Path of Exile 2",
                                          filetypes=[("Journal du jeu", "Client.txt")])
        if path:
            self.app.save(log=path)
            self.path.configure(text=path)
            self.settle()

    def show_example(self):
        self.example.configure(text=self.app.recap(EXAMPLE))
        self.settle()

    def change_reduced(self):
        self.app.save(reduced=next(least for least, label in REDUCED.items() if label == self.reduced.get()))
        self.show_example()

    def change_pricing(self):
        self.app.save(pricing=next(way for way, label in PRICING.items() if label == self.pricing.get()))

    def change_league(self):
        league = next(known.league for known in prices.leagues() if prices.label(known.league) == self.league.get())
        self.app.save(league=league)
        prices.choose(league)
        self.show_example()

    def change_words(self):
        """Un champ vidé reprend le texte de départ."""
        if len(self.words.get()) > WORDS:
            self.words.set(self.words.get()[:WORDS])
        self.app.save(words=self.words.get().strip())

    def change_reminders(self):
        self.app.save(reminders=[key for key, chosen in self.reminders.items() if chosen.get()])

    def change_shot(self):
        self.app.save(shot=[key for key, chosen in self.shot.items() if chosen.get()])

    def ask_key(self):
        """Attendre un appui au clavier : la prochaine touche, ou combinaison, sera la bonne."""
        self.app.mute()
        self.choosing = True
        self.show_key("Appuie…", GREEN)
        self.about_key.configure(text="Seule, ou avec Ctrl, Alt ou Maj. Échap annule. Si rien ne se passe, un autre "
                                      "logiciel utilise déjà cette touche.", fg=DIM)
        self.settle()
        self.key.bind("<KeyPress>", self.choose_key)
        self.key.focus_set()

    def choose_key(self, event):
        key = capture.pressed(event.keycode)
        if key:
            other = next(name for name in KEYS if name != self.setting)
            problem = (None if event.keysym == "Escape" else f"{key.name} sert déjà pour {KEYS[other]}"
                       if key[:2] == self.app.key(other)[:2] else capture.refused(key))
            if not problem and event.keysym != "Escape":
                self.app.save(**{self.setting: key})
            self.stop_asking()
            if problem:
                self.about_key.configure(text=f"{problem}. Ta touche reste {self.app.key(self.setting).name}.", fg=RED)
                self.settle()
        return "break"

    def stop_asking(self):
        if self.choosing:
            self.choosing = False
            self.app.listen()
            if self.key.winfo_exists():
                self.key.unbind("<KeyPress>")
                self.show_key(self.app.key(self.setting).name, TEXT)
                self.describe_key()

    def show_key(self, name, color):
        """La touche, en relief comme sur un clavier, large selon son nom."""
        self.key.configure(text=name, image="", fg=color, activeforeground=color)
        width = max(self.px(64), self.key.winfo_reqwidth() + self.px(28))
        self.key.configure(image=rounded(width, self.px(44), self.px(9), HOVER, CARD, EDGE, lift=self.px(3)))

    def describe_key(self):
        key = self.app.key(self.setting)
        self.about_key.configure(fg=GOLD if capture.bothers(key) else DIM, text=(
            f"Attention : tant qu'OniTracker est ouvert, {key.name} ne marche plus ailleurs, ni dans le jeu ni pour "
            "écrire. Une touche F1 à F11, ou une combinaison avec Ctrl ou Alt, évite ce problème.") if
            capture.bothers(key) else "Clique, puis appuie sur la touche de ton choix.")
        self.settle()
