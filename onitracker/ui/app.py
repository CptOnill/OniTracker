"""La fenêtre d'OniTracker : lancement, suivi seconde par seconde, relevés et affichage de l'onglet ouvert."""

import base64
import queue
import threading
import time
import tkinter as tk
from datetime import datetime
from tkinter import font as tkfont, ttk

from .. import __version__, capture, currency, game, gamelog, history, inventory, loot, names, ocr, prices, reminder, stash, updates
from ..store import SHARED, Store
from ..tracker import Tracker
from .alerts import Alerts
from .character import Character, CharacterForm
from .currency import Currency
from .history import History
from .launch import Launch, Opening, resumed
from .mapping import Mapping
from .news import News
from .overlay import PriceTags
from .settings import KEYS, Settings
from .summary import Summary
from .texts import plural
from .widgets import ASSETS, BG, CARD, DIM, FONT, GOLD, GREEN, LINE, RED, TEXT, Page

TABS = {"mapping": ("Mapping", Mapping), "currency": ("Currency", Currency), "history": ("Historique", History),
        "character": ("Personnage", Character), "settings": ("Paramètres", Settings)}
# Lignes de la planche assets/classes-*.png, de haut en bas. None : classe inconnue.
EMBLEMS = ("Witch", "Sorceress", "Warrior", "Duelist", "Shadow", "Ranger", "Huntress", "Monk", "Mercenary", "Druid", None,
           "Marauder", "Templar", "Scion")


class App:
    def __init__(self, root, folder, opening):
        game.choose(opening.game)
        self.root, self.folder, self.opening = root, folder, opening
        self.following = None  # autre jeu sur lequel rouvrir la fenêtre
        self.opened = capture.open_games()
        self.store = Store(folder / game.own(SHARED), folder / SHARED)
        self.tracker = Tracker(self.store)
        prices.choose(self.store.get("league"))
        self.results = queue.SimpleQueue()  # à traiter par tick() : relevés, historique, icônes
        self.heard = queue.SimpleQueue()    # à traiter sans attendre tick() : prix du stash, nouvelles des mises à jour
        self.known = {row["id"]: row["icon"] for row in self.store.rows("SELECT id,icon FROM items WHERE found IS NULL")}
        self.last = []     # comment annuler le dernier relevé
        self.message = ("", DIM)
        self.log_error = ""
        self.scanning = False
        self.hotkey = None
        self.priced = 0    # dernière demande de prix
        self.next = None   # prochain tick()
        self.tab, self.viewed = "mapping", None  # onglet ouvert, et personnage regardé si ce n'est pas celui qui joue
        self.stale = True  # du nouveau à afficher
        self.drawn = 0     # dernier affichage
        self.loading = True  # avant le suivi : choix du personnage et rattrapage du journal

        self.scale = root.winfo_fpixels("1i") / 96
        self.images = {name: self.image(name) for name in ("map", "hideout", "logo", "classes")}
        root.title(f"OniTracker - Version {__version__}")
        root.configure(bg=BG)
        root.minsize(self.px(420), self.px(480))
        root.protocol("WM_DELETE_WINDOW", self.close)
        self.page = Page(root, self.scale, 20)
        self.page.pack(fill="both", expand=True)
        self.dress()

        if not self.store.get("log"):
            self.save(log=gamelog.find(game.played))
        several = len(self.store.rows("SELECT id FROM characters")) > 1 and not resumed(self.store)
        waiting = not opening.character and (several or not opening.sure)
        self.launch = Launch(self, None if waiting else opening.character or self.tracker.state["character"], waiting)
        self.news, self.alerts, self.summary, self.tags = News(self), Alerts(self), Summary(self), PriceTags(root)
        self.tabs = {name: part(self) for name, (_, part) in TABS.items()}
        self.page.bind("<Configure>", lambda _: self.draw())
        root.bind("<MouseWheel>", self.scroll)
        self.listen()
        self.complete_library()
        self.launch.catch_up()
        if updates.installed():
            self.news.watch()
        self.hear()
        self.watch()
        if opening.adding:
            CharacterForm(self)

    def dress(self):
        """Couleurs des listes déroulantes."""
        style = ttk.Style(self.root)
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
            self.root.option_add(f"*TCombobox*Listbox.{option}", color)

    def place(self):
        """Remettre la fenêtre où elle était."""
        place = self.store.get("geometry")
        self.root.geometry(place if place and capture.on_screen(place) else self.usual_size())
        if self.store.get("zoomed"):
            self.root.state("zoomed")  # sur l'écran où se trouve la fenêtre

    def usual_size(self):
        return f"{self.px(480)}x{self.px(800)}"

    def px(self, value):
        return round(value * self.scale)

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
        self.leave()
        self.root.destroy()

    def leave(self):
        """Tout arrêter et vider la fenêtre."""
        self.tabs[self.tab].leave()
        self.mute()
        self.store.db.close()
        for part in self.root.winfo_children():
            part.destroy()
        for job in self.root.tk.splitlist(self.root.tk.call("after", "info")):
            self.root.after_cancel(job)

    def follow(self, opening):
        """Rouvrir la fenêtre sur l'autre jeu : voir __main__.py."""
        self.following = opening
        self.root.quit()

    def watch(self):
        """Suivre le jeu que le joueur vient de lancer. Avec les deux ouverts, ou celui qu'il a choisi ici, ne rien changer."""
        if not self.news.updating:
            before, self.opened = self.opened, capture.open_games()
            asking = self.loading and not self.opening.sure
            if len(self.opened) == 1 and self.opened != before and (asking or self.opened != [self.opening.game]):
                return self.follow(Opening(*self.opened))
        self.root.after(1000, self.watch)

    # -- Suivi ----------------------------------------------------------------

    def begin(self, character):
        """Commencer le suivi avec le personnage choisi."""
        self.loading = False
        self.save(game=self.opening.game)
        if character:
            self.tracker.play(character)
        self.tab, self.viewed = "mapping" if character else "character", None
        self.page.configure(cursor="")
        self.news.show()
        self.tick()

    def tick(self):
        """Une fois par seconde : suite du journal, relevés, affichage.

        Seul l'onglet Mapping a un chrono. Les autres attendent du nouveau, ou la minute suivante.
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
            self.alerts.remind()
        if time.time() - self.priced > 3600:
            self.priced = time.time()
            threading.Thread(target=prices.refresh, daemon=True).start()
        due = self.tab == "mapping" or self.stale or time.time() - self.drawn >= 60
        if due and not more and self.tab != "settings" and self.root.state() != "iconic":
            self.draw()
        self.next = self.root.after(20 if more else 1000, self.tick)

    def hear(self):
        while not self.heard.empty():
            action, values = self.heard.get()
            action(*values)
        if self.next and not self.results.empty():  # montrer un relevé dès qu'il est lu
            self.root.after_cancel(self.next)
            self.tick()
        self.root.after(100, self.hear)

    def now(self):
        """Heure courante, ou dernière activité connue si le jeu s'est arrêté sans le dire."""
        return time.time() if capture.game_running() else self.tracker.state["seen"]

    def character(self, character=None):
        """Le personnage demandé, sinon celui qui est joué."""
        return self.store.row("SELECT * FROM people WHERE id=?", character or self.tracker.state["character"])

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

    # -- Relevés --------------------------------------------------------------

    def key(self, setting):
        return capture.Key(*self.store.get(setting, capture.DEFAULTS[setting]))

    def mute(self):
        """Ne plus écouter les touches, le temps d'en choisir une autre."""
        if self.hotkey:
            self.hotkey.stop()
            self.hotkey = None

    def listen(self):
        self.mute()
        keys = [*KEYS] if stash.layouts() else ["hotkey"]
        self.hotkey = capture.Hotkeys([self.key(setting) for setting in keys], self.library, self.known,
                                      lambda *result: self.heard.put((self.alerts.shutter, result)),
                                      lambda *result: self.results.put((self.receive, result)),
                                      lambda *result: self.heard.put((self.appraise, result)))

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
                self.alerts.seen = reminder.add(self.alerts.seen, reminder.pending(self.store, self.tracker.state, at), at, what)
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
        reading = self.store.db.execute("INSERT INTO readings(character,at,total) VALUES(?,?,?)",
                                        (character, at, total)).lastrowid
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

    def undo(self):
        """Supprimer ce que le dernier appui a enregistré."""
        with self.store.db:
            for action in self.last:
                action()
        self.last, self.alerts.seen, self.message = [], None, ("Dernier relevé supprimé", DIM)
        self.draw()

    # -- Icônes ---------------------------------------------------------------

    @property
    def library(self):
        return self.folder / game.own("icones.zip")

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

    def image(self, name):
        self.art = min((100, 125, 150, 175, 200), key=lambda s: abs(s / 100 - self.scale))
        return tk.PhotoImage(file=ASSETS / f"{name}-{self.art}.png")

    def emblem(self, title, part):
        """Découper dans la planche des classes : médaillon (84), pastille (24) ou fond de carte (270 x 114)."""
        row = EMBLEMS.index(game.base_class(title))
        if (row, part) not in self.images:
            large, small, wide, high = (round(v * self.art / 100) for v in (84, 24, 270, 114))
            x, w, h = {"medal": (0, large, large), "chip": (large, small, small),
                       "card": (large + small, wide, high)}[part]
            image = self.images[row, part] = tk.PhotoImage(width=w, height=h)
            image.tk.call(image, "copy", self.images["classes"], "-from", x, row * high, x + w, row * high + h)
        return self.images[row, part]

    # -- Affichage ------------------------------------------------------------

    def show(self, tab, viewed=None):
        """Ouvrir un onglet, sur le personnage joué si aucun autre n'est demandé."""
        if tab != self.tab:
            self.tabs[self.tab].leave()
        self.tab, self.viewed = tab, viewed
        self.tabs[tab].enter()
        self.top()

    def top(self):
        """Afficher l'onglet depuis le haut."""
        self.page.configure(cursor="")
        self.page.yview_moveto(0)
        self.draw()

    def draw(self):
        page, self.stale, self.drawn = self.page, False, time.time()
        page.clear()
        page.width = max(400, page.winfo_width() / self.scale) - 40
        page.picture(18, 11, self.images["logo"])
        bottom = self.launch.draw() if self.loading else self.draw_tab()
        page.itemconfigure("kept", state="normal" if page.keeping else "hidden")
        self.reach(bottom)

    def reach(self, bottom):
        """Laisser défiler la page jusqu'ici."""
        self.page.configure(scrollregion=(0, 0, 1, max(self.px(bottom + 16), self.page.winfo_height())))

    def scroll(self, event):
        way, inner = -1 if event.delta > 0 else 1, event.widget
        if isinstance(inner, Page) and inner is not self.page and inner.yview()[way > 0] != (way > 0):  # peut encore défiler
            inner.yview_scroll(way, "units")
        elif self.page.bbox("all") and self.page.bbox("all")[3] > self.page.winfo_height():
            self.page.yview_scroll(way, "units")

    def draw_tab(self):
        """Personnage joué, titres des onglets, puis l'onglet ouvert. Renvoie son bas."""
        page, character = self.page, self.character()
        if character:
            show = lambda: self.show("character")
            level = f" · {character['level']}" if character["level"] else ""
            page.picture(20 + page.width - 24, 18, self.emblem(character["title"], "chip"), show)
            page.text(20 + page.width - 32, 30, character["name"] + level, 10, anchor="e", click=show)
        fonts = [tkfont.Font(family=FONT, size=-self.px(11 * 4 / 3), weight="bold" if tab == self.tab else "normal")
                 for tab in TABS]
        used = sum(font.measure(title) for font, (title, _) in zip(fonts, TABS.values())) / self.scale
        x, gap = 20, min(22, (page.width - used) / (len(TABS) - 1))  # les onglets se rapprochent si la fenêtre est étroite
        for tab, (title, _) in TABS.items():
            here = tab == self.tab
            item = page.text(x, 56, title, 11, TEXT if here else DIM, here, click=lambda tab=tab: self.show(tab))
            right = page.bbox(item)[2]
            if here:
                page.create_rectangle(self.px(x), self.px(80), right, self.px(82), fill=GREEN, width=0)
            x = right / self.scale + gap
        if character or self.tab in ("character", "settings") or self.tab == "history" and self.viewed:
            return self.tabs[self.tab].draw()
        page.text(20, 110, "Choisis le personnage que tu joues dans l'onglet Personnage.", 11, DIM, width=page.width)
        return 140

    def person(self, y, name, title, detail, level, mark, click, shift=0, outline=LINE):
        """Un personnage sur une ligne."""
        page = self.page
        page.box(20, y, page.width, 46, outline=outline, click=click)
        page.picture(32, y + 11, self.emblem(title, "chip"), click)
        page.text(66, y + 6, name, 10, TEXT, True, click=click)
        page.text(66, y + 25, f"{title} · {detail}" if title else detail, 9, DIM, click=click)
        right = 20 + page.width - 14
        page.text(right - shift, y + 23, mark, 10, GREEN, anchor="e", click=click)
        page.text(right - 80, y + 23, f"Niv. {level}" if level else "", 10, DIM, anchor="e", click=click)
