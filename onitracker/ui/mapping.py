"""Onglet Mapping : ce qui se passe en jeu, et le bilan de la session ou du jour."""

import time

from .. import capture, stats
from .tab import Tab
from .texts import clock
from .widgets import BG, COLORS, DIM, GOLD, RED, TEXT

STATUS = {"map": "EN MAP", "hideout": "HIDEOUT", "town": "EN VILLE", "other": "EN JEU"}


class Mapping(Tab):
    period = "session"

    def draw(self):
        page, app, now, character = self.page, self.app, self.app.now(), self.app.character()["id"]
        self.draw_banner(now)
        y, error = 222, app.log_error
        text, color = (error, RED) if error else app.message
        if text:
            item = page.text(20, y, text, 10, color, width=page.width - 70)
            if app.last and not error:
                page.text(20 + page.width, y, "Annuler", 10, DIM, anchor="ne", click=app.undo)
            y = page.under(item) + 8

        page.choices(y, self.period, lambda period: self.change(period=period), session="Session", today="Aujourd'hui")
        if self.period == "today":
            start, end = stats.day_bounds(time.time())
        else:
            period = stats.last_session(self.store, character, now)
            start, end = period[0] if period else now, now + 1
            readings = self.store.row("SELECT min(at) AS at FROM readings WHERE character=? AND at>=?",
                                      character, start - 60)
            start = min(start, readings["at"] or start)
        return app.summary.draw(stats.summarize(self.store, character, start, end, now), y + 42)

    def draw_banner(self, now):
        page, state, zone = self.page, self.tracker.state, self.tracker.state["zone"]
        kind = zone["kind"] if zone else None
        running = capture.game_running()
        title = zone["name"] if zone else "Connecte-toi avec ton personnage" if running else "En attente du jeu"
        color, status = COLORS.get(kind, DIM), STATUS.get(kind, "JEU OUVERT" if running else "HORS JEU")
        if state["paused"]:
            status, color = "EN PAUSE", GOLD
        elif state["afk"]:
            status, color = "AFK · hors temps de jeu", COLORS["afk"]
        alert = self.app.alerts.due("banner")
        if alert:
            status, title, color = alert.detail or f"{status} · {title}", alert.title, RED
        page.box(20, 94, page.width, 116)
        page.picture(19 + page.width, 95, self.app.images["map" if kind == "map" else "hideout"], anchor="ne")
        page.disc(40, 115, 4, color)
        page.text(52, 107, status, 9, color, True)
        page.text(36, 126, title, 16, RED if alert else TEXT, True, width=page.width - 120)
        live = self.store.row("SELECT run,kind,started FROM stays WHERE id=?", state["stay"])
        seconds = None
        if live and live["run"] and live["kind"] != "afk":
            seconds = self.store.row("SELECT sum(coalesce(ended,?)-started) AS s FROM stays WHERE run=? "
                                     "AND kind!='afk'", now, live["run"])["s"]
        elif live:
            seconds = now - live["started"]
        if seconds is not None:
            page.text(36, 158, clock(max(0, seconds)), 24, color, True)
        if zone:
            page.button(20 + page.width - 92, 174, 80, "Reprendre" if state["paused"] else "Pause", self.pause, fill=BG, high=26)

    def pause(self):
        self.tracker.pause(time.time())
        self.app.draw()
