"""Ce qui prévient le joueur en jeu : relevé oublié ou incomplet, image prise. Un son, ou un texte par-dessus le jeu."""

import time
from typing import NamedTuple

from .. import capture, reminder, sound
from .overlay import DONE, Overlay
from .tab import Part
from .widgets import ASSETS

REMINDERS = {"sound": "Un son", "overlay": "Un texte par-dessus le jeu", "banner": "Un texte dans le bandeau d'OniTracker"}
SHOT = {"sound": "Un son", "overlay": "Un texte par-dessus le jeu"}  # pour dire que l'image est prise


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


class Alerts(Part):
    def __init__(self, app):
        super().__init__(app)
        self.overlay = Overlay(app.root)
        self.seen = None   # ce que les derniers appuis ont lu
        self.reminded = 0  # dernière alerte signalée par un son
        self.noticed = 0   # dernier « Image prise » affiché

    def due(self, way):
        """Relevé oublié ou incomplet, à signaler de cette façon si elle est choisie dans Paramètres."""
        if way not in self.store.get("reminders", [*REMINDERS]):
            return None
        character, key = self.tracker.state["character"], self.app.key("hotkey").name
        left = reminder.pending(self.store, self.tracker.state, self.app.now())
        lacking = reminder.missing(self.store, character, self.seen, left, time.time())
        if lacking:
            since = max(self.seen.at, left.since) if left else self.seen.at
            return Alert(*(("XP manquante", f"Survole la barre d'XP et refais {key}") if lacking == "xp" else
                           ("Loot manquant", f"Ouvre ton inventaire et refais {key}")), since)
        if left and reminder.forgotten(self.store, character, left):
            return Alert(self.words(), f"Encore {left.left:.0f} s pour la map d'avant" if left.left else "", left.since)

    def ring(self, use):
        title, path = self.store.get(use.title, use.default), self.app.folder / use.own
        if title in sound.SOUNDS or not path.exists():  # le joueur a pu supprimer sa copie : reprendre le son de départ
            path = ASSETS / sound.SOUNDS.get(title, sound.SOUNDS[use.default])
        capture.play(sound.at_volume(path, self.volume(use)))

    def volume(self, use):
        return self.store.get(use.volume, 10)

    def words(self):
        """Texte du rappel, au choix du joueur."""
        return self.store.get("words") or "Pense à screen !"

    def remind(self):
        """Un son au moment de l'oubli, pas pour un ancien au lancement ; un texte sur le jeu tant qu'il dure."""
        alert = self.due("sound")
        if alert and alert.since != self.reminded and time.time() - alert.since < 15:
            self.reminded = alert.since
            self.ring(REMINDER)
        alert = self.due("overlay")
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
            self.app.root.after(1100, self.remind)
