"""Onglet Paramètres, en cinq sous-onglets."""

import os
import shutil
import tkinter as tk
from pathlib import Path
from tkinter import filedialog, ttk

from .. import __version__, capture, game, inventory, loot, prices, sound, stash, updates
from .alerts import REMINDER, REMINDERS, SHOT, SHUTTER
from .form import Form
from .summary import known, layout
from .tab import Tab
from .texts import NOTICE, PRIVACY
from .widgets import BG, CARD, DIM, EDGE, GOLD, GREEN, HOVER, LINE, RED, TEXT, Arranger, Box, Slider, chevron, rounded

PARTS = ("Relevé", "Mapping", "Overlay", "Loot", "Application")  # sous-onglets
REDUCED = {None: "La valeur totale seulement"} | {
    least: f"La valeur totale, et les piles valant au moins {least:g} chaos".replace(".", ",")
    for least in (.1, .5, 1, 5, 10, 20, 100)}
PRICING = {"pile": "La valeur de la pile, et le total de l'onglet", "unit": "Le prix d'un seul exemplaire"}
KEYS = {"hotkey": "le relevé", "price_key": "les prix"}
PICK_SOUND = "Choisir un fichier .wav…"
WORDS = 26  # longueur du rappel qui tient sur une ligne du bandeau
TOP = 96    # haut des réglages dans la page


class Settings(Tab):
    part, panel = PARTS[0], None

    def draw(self):
        if not self.panel:
            self.panel = Panel(self)
        width = min(self.page.width, 640)  # au-delà, les réglages s'éloignent de leur nom
        self.page.create_window(self.page.px(20), self.page.px(TOP), window=self.panel, anchor="nw", width=self.page.px(width))
        self.panel.fit(self.page.px(width))
        return self.bottom()

    def bottom(self):
        return TOP + self.panel.winfo_reqheight() / self.page.ratio

    def leave(self):
        if self.panel:
            self.panel.destroy()
            self.panel = None

    def show_part(self, part):
        self.leave()
        self.change(part=part)

    def show_answer(self):
        """Dire où en est la mise à jour, si le sous-onglet qui en parle est ouvert."""
        if self.panel and self.panel.about_update:
            self.panel.about_update.configure(text=self.app.news.answer)
            self.panel.settle()


class Panel(Form):
    """Un sous-onglet de Paramètres : une carte par sujet. Les longues explications se déplient."""

    def __init__(self, tab):
        super().__init__(tab.app, tab.page)
        self.tab, self.px = tab, tab.app.px
        self.paragraphs, self.boxes, self.width = [], [], 0
        self.about_update = None
        self.tabs = tk.Frame(self, bg=BG)
        self.tabs.pack(fill="x", pady=(0, self.px(12)))
        {"Relevé": self.reading, "Mapping": self.arranging, "Overlay": self.reminding, "Loot": self.valuing, "Application": self.about}[tab.part]()

    # Les cinq sous-onglets

    def reading(self):
        card = self.card("Touche de relevé")
        self.ask(card, "hotkey")
        steps = tk.Frame(card, bg=CARD)
        steps.pack(fill="x", pady=(self.px(12), self.px(6)))
        tab = ["Pour suivre tes currency, ouvre aussi leur onglet du stash."] if stash.layouts() else []
        for number, step in enumerate(("En jeu, ouvre ton inventaire.", "Survole la barre d'XP.", *tab, "Appuie sur la touche."), 1):
            row = tk.Frame(steps, bg=CARD)
            row.pack(anchor="w", pady=self.px(2))
            side = self.px(20)
            self.label(row, str(number), TEXT, 9, "bold", image=rounded(side, side, side / 2, LINE, CARD),
                       compound="center").pack(side="left")
            self.label(row, step, TEXT).pack(side="left", padx=self.px(8))
        self.note("Une fois avant la première map, puis au retour de chaque map, avant de ranger ton loot ou de vendre : seul "
                  "le premier relevé après la map compte comme loot.", card)
        self.fold(card, "Si l'XP ou le loot manque", ("OniTracker te le signale. Ce qui est lu est déjà noté : refais juste "
                                                     "l'appui pour le reste.",))

        card = self.card("Cases à ignorer")
        self.note("Clique sur les cases où tu gardes toujours les mêmes piles : elles ne compteront pas comme du loot.", card)
        self.slots(card)

    def arranging(self):
        card = self.card("Blocs")
        self.note("Fais glisser un bloc pour le déplacer. Clique dessus pour le masquer ou l'afficher : un point vert "
                  "indique ce qui est affiché.", card)
        self.arranger(card, "parts", 1)

        card = self.card("Cases du bloc Chiffres")
        self.arranger(card, "cards", 3)
        self.note("Les cases du loot apparaissent dès qu'un relevé en contient.", card)

        self.button(self, "Remettre l'affichage de départ", self.reset_layout).pack(anchor="w", pady=(0, self.px(8)))
        self.note("Le bilan d'une journée, dans Historique, suit le même affichage.", self)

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
        self.words = tk.StringVar(value=self.app.alerts.words())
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

        if not stash.layouts():
            return
        card = self.card("Prix du stash, des expeditions et des Rituals")
        self.ask(card, "price_key")
        self.note("En jeu, ouvre un onglet du stash et appuie sur la touche : le prix de chaque objet s'affiche dessus, "
                  "jusqu'à ton prochain clic ou 10 secondes. Dans une expedition, elle donne la valeur de chaque ligne de la "
                  "liste « Runeshape Combinations ». Dans un Ritual, elle donne celle des objets empilables et des uniques de la "
                  "fenêtre « Favours ». Si rien de tout cela n'est ouvert, elle donne ceux de ton inventaire. Dans le stash et l'inventaire, tu vois :", card)
        self.pricing = self.choice(card, [*PRICING.values()], self.change_pricing)
        self.pricing.set(PRICING[self.store.get("pricing", "pile")])
        self.fold(card, "Onglets sans prix", ("Tablets, Trials et Wombgifts : leur prix dépend de leurs mods, ou n'est pas "
                                              "publié sur poe.ninja. Les onglets normaux ne sont pas lus.",
                                              "Dans l'onglet des gemmes, seules les Uncut et les Lineage visibles ont un prix.",))

    def valuing(self):
        card = self.card("Affichage du loot")
        self.note("Dans le résumé, je veux voir :", card)
        self.reduced = self.choice(card, [*REDUCED.values()], self.change_reduced)
        self.reduced.set(REDUCED[self.store.get("reduced")])
        box = self.box(card, BG, 12, 6, 7)
        box.pack(fill="x", pady=(self.px(10), self.px(4)))
        self.picked = [loot.Pile(0, name, b"", count) for name, count in game.played.EXAMPLE]
        picked = ", ".join(f"{pile.count} {pile.name}" for pile in self.picked)
        self.note(f"Exemple : si tu ramasses {picked}, tu verras", box.inside, less=24)
        self.example = self.note("", box.inside, less=24)
        self.example.configure(fg=GOLD, text=self.app.summary.recap(self.picked))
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
            check = self.button(row, "Vérifier maintenant", self.app.news.look)
            check.pack(side="right", padx=(self.px(12), 0))
            self.about_update = self.note(self.app.news.answer, row, beside=check)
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
        self.button(row, "Tester", lambda: self.app.alerts.ring(use)).pack(side="right", padx=(self.px(8), 0))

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
                self.app.alerts.ring(use)
            show()

        def turn(value):
            volume.configure(text=value)
            self.app.save(**{use.volume: value})
        choice = self.choice(row, [], change)
        show()
        row = tk.Frame(card, bg=CARD)
        row.pack(fill="x")
        self.label(row, "Volume", DIM).pack(side="left")
        volume = self.label(row, self.app.alerts.volume(use), TEXT, 9.75, "bold")
        volume.pack(side="right")
        Slider(card, self.px, self.app.alerts.volume(use), turn).pack(fill="x", pady=(self.px(2), self.px(10)))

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

    def arranger(self, parent, kind, columns):
        """Blocs ou cases du bilan, à ranger et à masquer."""
        order, hidden = layout(self.store, kind)

        def save():
            """Les noms propres à l'autre jeu gardent leur place."""
            names = iter(cells.names)
            self.app.save(**{kind: {"order": [next(names) if name in known(kind) else name for name in order],
                                    "hidden": sorted(hidden)}})
        box = self.box(parent, BG, 6, 6, 7)
        box.pack(fill="x", pady=(self.px(4), self.px(4)))
        cells = Arranger(box.inside, self.app.scale, columns, [name for name in order if name in known(kind)], hidden, save)
        cells.pack(fill="x")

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
        if self.tab.panel is self and self.width:
            self.fit(self.width)
            self.app.reach(self.tab.bottom())

    def show_tabs(self):
        for tab in self.tabs.winfo_children():
            tab.destroy()
        gap = self.px(8)
        wide = (self.width - (len(PARTS) - 1) * gap) // len(PARTS)
        self.tabs.configure(height=self.px(32))
        for rank, part in enumerate(PARTS):
            here = part == self.tab.part
            tab = tk.Button(self.tabs, text=part, command=lambda part=part: self.tab.show_part(part), fg=TEXT if here else DIM,
                            activeforeground=TEXT, font=self.font(10, "bold" if here else "normal"))
            self.dress(tab, wide, CARD if here else BG, GREEN if here else LINE)
            tab.place(x=rank * (wide + gap), y=0, width=wide, relheight=1)  # Tk ajoute sinon une marge à chaque bouton

    # Changements

    def browse(self):
        path = filedialog.askopenfilename(parent=self, title=f"Client.txt de {game.played.TITLE}",
                                          filetypes=[("Journal du jeu", "Client.txt")])
        if path:
            self.app.save(log=path)
            self.path.configure(text=path)
            self.settle()

    def reset_layout(self):
        self.app.save(**{kind: {"order": [], "hidden": []} for kind in ("parts", "cards")})
        self.tab.show_part("Mapping")

    def show_example(self):
        self.example.configure(text=self.app.summary.recap(self.picked))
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
