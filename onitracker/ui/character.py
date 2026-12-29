"""Onglet Personnage : la fiche du personnage, les autres, et de quoi en ajouter ou en corriger un."""

import tkinter as tk
from datetime import datetime
from tkinter import messagebox, ttk

from .. import game, prices, stats
from .form import Form
from .tab import Tab
from .texts import clock, day_name, duration, plural
from .widgets import BG, CARD, COLORS, DIM, GOLD, GREEN, LINE, RED, TEXT


class Character(Tab):
    def draw(self):
        page, app = self.page, self.app
        played, shown, y = self.tracker.state["character"], app.character(app.viewed), 96
        if shown and played and shown["id"] != played:
            page.text(20, y + 2, f"‹ Retour à {app.character(played)['name']}, que tu joues", 10, GREEN,
                      click=lambda: app.show("character"))
            y += 30
        if shown:
            y = self.draw_hero(shown, shown["id"] == played, y)
        everyone = self.store.rows("SELECT * FROM people ORDER BY level DESC, name")
        others = [row for row in everyone if not shown or row["id"] != shown["id"]]
        names = {row["name"].lower() for row in everyone}
        names.update(self.store.get("dismissed", []))
        found = [seen for seen in self.store.get("found", []) if seen[0].lower() not in names]

        page.text(20, y, "Autres personnages" if shown else "Tes personnages", 11, TEXT, True)
        page.text(20 + page.width, y + 1, "+ Ajouter", 10, GREEN, anchor="ne", click=lambda: CharacterForm(app))
        y += 28
        for row in others:
            app.person(y, row["name"], row["title"], row["league"], row["level"], "Joué" if row["id"] == played else "",
                       lambda row=row: app.show("character", row["id"]))
            if row["id"] != played:
                page.button(20 + page.width - 78, y + 9, 68, "Jouer", lambda row=row: self.play(row["id"]), GREEN)
            y += 54
        for name, title, level in found:
            app.person(y, name, title, "vu dans ton journal", level, "Ajouter",
                       lambda name=name: CharacterForm(app, name=name), 18)
            page.text(20 + page.width - 12, y + 22, "×", 14, DIM, anchor="e", click=lambda name=name: self.dismiss(name))
            y += 54
        if app.scanning:
            note = "Lecture de l'historique dans Client.txt…"
        elif found:
            note = "Ajoute seulement tes personnages : un coéquipier régulier peut apparaître ici. × retire la ligne."
        else:
            note = "" if others else "Ajoute ici tes autres personnages."
        if self.store.get("unknown", 0) >= 60:
            note += (f"\n{duration(self.store.get('unknown'))} de jeu sans personnage connu : le journal ne permet "
                     "pas de savoir qui jouait.")
        item = page.text(20, y + 2, note.strip(), 9, DIM, width=page.width)
        y = page.under(item) + 8 if note else y
        return y if app.launch.others is None else app.launch.draw_other(y + 12)

    def draw_hero(self, character, played, y):
        page, app = self.page, self.app
        now, who, right = app.now(), character["id"], 20 + page.width
        page.box(20, y, page.width, 116)
        page.picture(right - 1, y + 1, app.emblem(character["title"], "card"), anchor="ne")
        page.picture(34, y + 16, app.emblem(character["title"], "medal"))
        page.text(134, y + 12, character["name"], 16, TEXT, True)
        page.text(134, y + 40, f"{character['title'] or 'Classe lue au prochain niveau'} · {character['league']}", 10)
        level = character["level"]
        page.text(134, y + 62, f"Niveau {level}" if level else "Niveau inconnu", 12, GOLD, True)
        last = self.store.row("SELECT total FROM readings WHERE character=? ORDER BY at DESC LIMIT 1", who)
        if last and level == game.level_of(last["total"]) and level < 100:
            floor, target = game.EXPERIENCE[level - 1], game.EXPERIENCE[level]
            share, room = (last["total"] - floor) / (target - floor), page.width - 130
            page.text(right - 16, y + 65, f"{int(share * 1000) / 10:.1f} %".replace(".", ","), 10, anchor="ne")
            page.bar(134, y + 92, room, 6, BG)
            page.bar(134, y + 92, room * share, 6, GOLD)
        y += 126

        x = 20
        for label, w, click, color in (
                ("Personnage joué", 116, None, GREEN) if played else ("Jouer", 116, lambda: self.play(who), GREEN),
                ("Historique", 84, lambda: app.show("history", who), TEXT),
                ("Modifier", 76, lambda: CharacterForm(app, character), TEXT),
                ("Supprimer", 84, lambda: self.delete(character), RED)):
            page.button(x, y, w, label, click, color)
            x += w + 8
        y += 40

        data = stats.summarize(self.store, who, 0, now + 1, now, looted=False)
        y = page.cards(y, (("Temps de jeu", duration(data.seconds), TEXT), ("Maps", str(len(data.runs)), TEXT),
                           ("Morts", str(data.deaths), TEXT), ("Temps en map", duration(data.kinds["map"]), GREEN),
                           ("Moyenne par map", clock(data.average), TEXT),
                           ("Temps AFK", duration(data.afk), COLORS["afk"]))) + 10
        levels = stats.levels(self.store, who, now)[:5]
        if levels:
            page.text(20, y, "Derniers niveaux", 11, TEXT, True)
            page.text(right, y + 3, "Temps de jeu", 9, DIM, anchor="ne")
            y += 26
        for level, at, seconds in levels:
            page.rule(y)
            page.text(20, y + 7, f"Niveau {level}", 10)
            page.text(120, y + 7, f"{day_name(at)}, {datetime.fromtimestamp(at):%H:%M}", 10, DIM)
            page.text(right, y + 7, duration(seconds), 10, anchor="ne")
            y += 32
        return y + 14 if levels else y

    def play(self, character):
        self.tracker.play(character)
        self.app.show("character")

    def dismiss(self, name):
        """Ne plus proposer ce nom vu dans le journal. « + Ajouter » permet toujours de le créer."""
        self.app.save(dismissed=sorted({*self.store.get("dismissed", []), name.lower()}))
        self.app.top()

    def delete(self, character):
        who, now = character["id"], self.app.now()
        data = stats.summarize(self.store, who, 0, now + 1, now, looted=False)
        readings = self.store.row("SELECT count(*) AS n FROM readings WHERE character=?", who)["n"]
        if messagebox.askyesno(
                "Supprimer ce personnage ?",
                f"Supprimer {character['name']} d'OniTracker ?\n\nTu perds {duration(data.seconds)} de suivi, "
                f"{plural(len(data.runs), 'map')} et {plural(readings, 'relevé')} d'XP.\n\nEn le recréant, tu "
                "retrouveras ce qui est encore dans Client.txt, mais pas les relevés d'XP et de loot.\n\n"
                "Ton personnage dans le jeu n'est pas concerné.",
                icon="warning", default="no", parent=self.app.root):
            self.tracker.forget(who)
            self.app.viewed = None
            self.dismiss(character["name"])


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
            self.app.show(self.app.tab, who)
