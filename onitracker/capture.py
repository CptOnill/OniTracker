"""Un appui du joueur sur une touche = une seule image du jeu, où lire ce qui est visible.

Aucune minuterie, aucune touche ni aucun clic envoyé au jeu, aucun accès à sa mémoire.
"""

import ctypes
import re
import time
import winsound
from ctypes import wintypes
from threading import Thread
from typing import NamedTuple

from . import game, inventory, items, ocr, rewards, ritual, screen, stash
from .reading import Reading

AWAY = "n'est pas au premier plan"
MODIFIERS = ((2, 0x11, "Ctrl"), (1, 0x12, "Alt"), (4, 0x10, "Maj"))  # valeur pour Windows, touche, nom
ALONE = {0x10, 0x11, 0x12, 0x14, 0x5B, 0x5C, *range(0xA0, 0xA6)}  # Maj, Ctrl, Alt, Verr. Maj et Windows
EXTENDED = {*range(0x21, 0x29), 0x2D, 0x2E, 0x5D, 0x6F, 0x90}  # flèches et voisines, à distinguer du pavé numérique
F1, F12, F24 = 0x70, 0x7B, 0x87
WM_HOTKEY, WM_QUIT, MOD_NOREPEAT = 0x312, 0x12, 0x4000
BELOW_NORMAL = -1
# De quoi quitter un onglet du stash : boutons de la souris, Ctrl (avec la molette), Échap et flèches.
LEAVING = 0x01, 0x02, 0x04, 0x11, 0x1B, 0x25, 0x26, 0x27, 0x28
EXSTYLE, TRANSPARENT, TOOLWINDOW, NOACTIVATE, EXCLUDE_FROM_CAPTURE = -20, 0x20, 0x80, 0x8000000, 0x11

user, kernel = ctypes.WinDLL("user32"), ctypes.WinDLL("kernel32")
H = wintypes.HANDLE
for function, result, *arguments in (
        (user.GetForegroundWindow, H), (user.FindWindowW, H, wintypes.LPCWSTR, wintypes.LPCWSTR),
        (user.GetWindowTextW, ctypes.c_int, H, wintypes.LPWSTR, ctypes.c_int),
        (user.GetClientRect, wintypes.BOOL, H, ctypes.c_void_p),
        (user.ClientToScreen, wintypes.BOOL, H, ctypes.c_void_p),
        (user.MonitorFromWindow, H, H, wintypes.DWORD), (user.MonitorFromRect, H, ctypes.c_void_p, wintypes.DWORD),
        (user.GetWindowLongPtrW, ctypes.c_ssize_t, H, ctypes.c_int),
        (user.SetWindowLongPtrW, ctypes.c_ssize_t, H, ctypes.c_int, ctypes.c_ssize_t),
        (user.GetKeyState, ctypes.c_short, ctypes.c_int), (user.GetAsyncKeyState, ctypes.c_short, ctypes.c_int),
        (user.SetWindowDisplayAffinity, wintypes.BOOL, H, wintypes.DWORD),
        (user.SetThreadDpiAwarenessContext, H, H), (kernel.GetCurrentThread, H),
        (kernel.SetThreadPriority, wintypes.BOOL, H, ctypes.c_int)):
    function.restype, function.argtypes = result, arguments


class Key(NamedTuple):
    code: int
    modifiers: int
    name: str


DEFAULTS = {"hotkey": Key(0x71, 0, "F2"), "price_key": Key(0x72, 0, "F3")}  # relevé, prix du stash


def pressed(code):
    """Touche qui vient d'être appuyée, avec Ctrl, Alt et Maj s'ils sont tenus. None pour l'un d'eux seul."""
    if code in ALONE:
        return None
    held = [(value, name) for value, key, name in MODIFIERS if user.GetKeyState(key) & 0x8000]
    name = ctypes.create_unicode_buffer(64)
    user.GetKeyNameTextW(user.MapVirtualKeyW(code, 0) << 16 | (code in EXTENDED) << 24, name, 64)
    return Key(code, sum(value for value, _ in held), "+".join([*(n for _, n in held), name.value or f"touche {code}"]))


def refused(key):
    """Pourquoi cette touche ne peut pas servir, ou None. À demander quand aucune touche n'est écoutée."""
    if key.code == F12 and not key.modifiers:
        return "Windows réserve F12"
    if not user.RegisterHotKey(None, 1, key.modifiers, key.code):
        return f"{key.name} est déjà prise par Windows ou un autre logiciel"
    user.UnregisterHotKey(None, 1)


def bothers(key):
    """Vrai si cette touche sert à écrire ou à jouer : Windows la réserve à OniTracker tant qu'il est ouvert."""
    return not F1 <= key.code <= F24 and not key.modifiers & 3


def left():
    """Vrai si le joueur a cliqué, ou pressé une touche de LEAVING, depuis la dernière demande."""
    return any([user.GetAsyncKeyState(key) & 1 for key in LEAVING])


def play(sound):
    """Jouer ce contenu de fichier .wav dans un fil à part."""
    def run():
        try:
            winsound.PlaySound(sound, winsound.SND_MEMORY)
        except RuntimeError:  # aucune sortie audio : le suivi continue sans son
            pass
    Thread(target=run, daemon=True).start()


def on_screen(place):
    """Vrai si le haut d'une fenêtre à cette place, « largeur x hauteur + x + y », est sur un écran branché."""
    width, _, x, y = map(int, re.findall(r"-?\d+", place))
    return bool(user.MonitorFromRect(ctypes.byref(wintypes.RECT(x, y, x + width, y + 30)), 0))


def open_games():
    """Noms, dans GAMES, des jeux dont la fenêtre est ouverte."""
    return [name for name, one in game.GAMES.items() if user.FindWindowW(None, one.TITLE)]


def game_running():
    return bool(user.FindWindowW(None, game.played.TITLE))


def region(width, height, cursor_x):
    """Bas de la fenêtre du jeu, autour du curseur : c'est là que l'infobulle d'XP s'affiche."""
    w, h = min(width, round(height * 1.4)), round(height * 0.27)
    return min(max(cursor_x - w // 2, 0), width - w), height - h, w, h


def front():
    """Fenêtre du jeu et sa place à l'écran (x, y, largeur, hauteur), ou None s'il n'est pas au premier plan."""
    window = user.GetForegroundWindow()
    title = ctypes.create_unicode_buffer(64)
    user.GetWindowTextW(window, title, 64)
    if title.value != game.played.TITLE:
        return None
    client, origin = wintypes.RECT(), wintypes.POINT()
    user.GetClientRect(window, ctypes.byref(client))
    user.ClientToScreen(window, ctypes.byref(origin))
    return window, (origin.x, origin.y, client.right, client.bottom)


def make_ghost(window):
    """Fenêtre d'OniTracker que les clics traversent, qui ne prend jamais la main et n'apparaît pas sur les captures."""
    style = user.GetWindowLongPtrW(window, EXSTYLE)
    user.SetWindowLongPtrW(window, EXSTYLE, style | TRANSPARENT | TOOLWINDOW | NOACTIVATE)
    user.SetWindowDisplayAffinity(window, EXCLUDE_FROM_CAPTURE)


def grab():
    """Copier une fois la fenêtre du jeu. Renvoie l'image, la zone de l'infobulle et la place de l'image à l'écran."""
    place = front()
    if not place:
        raise ocr.ReadError(f"{game.played.TITLE} {AWAY}")
    window, (left, top, w, h) = place
    cursor = wintypes.POINT()
    user.GetCursorPos(ctypes.byref(cursor))
    ocr.load()
    try:
        desktop, (screen_left, screen_top, _, _) = screen.grab(user.MonitorFromWindow(window, 2))
    except screen.ScreenError as error:
        raise ocr.ReadError(f"Windows n'a pas fourni l'image : {error}") from None
    row, column = top - screen_top, left - screen_left
    image = desktop[row:row + h, column:column + w]
    x, y, w, h = inventory.frame(image)
    image, place = image[y:y + h, x:x + w], (left + x, top + y, w, h)
    x, y, wide, high = region(w, h, cursor.x - left - x)
    return image, image[y:y + high, x:x + wide], place


def attempt(read, *arguments):
    """Résultat d'une lecture, ou l'erreur à montrer : le fil doit survivre pour l'appui suivant."""
    try:
        return read(*arguments)
    except ocr.ReadError as error:
        return error
    except Exception as error:
        return ocr.ReadError(f"Lecture impossible ({type(error).__name__})")


def low(work, *arguments):
    """Travailler dans ce fil en laissant passer le jeu d'abord."""
    kernel.SetThreadPriority(kernel.GetCurrentThread(), BELOW_NORMAL)
    return work(*arguments)


class Hotkeys(Thread):
    """Attendre les touches dans un fil à part, et lire une image à chaque appui.

    Relevé : taken(place du jeu) dès que l'image est prise, puis receive(Reading).
    Prix : appraise(onglet et cases, None ou erreur, place du jeu à l'écran ou None).
    """

    def __init__(self, keys, library, known, taken, receive, appraise):
        super().__init__(daemon=True)
        self.keys, self.library, self.known = keys, library, known
        self.taken, self.receive, self.appraise = taken, receive, appraise
        self.start()

    def run(self):
        user.SetThreadDpiAwarenessContext(H(-4))  # coordonnées réelles, quel que soit le zoom de Windows
        for number, key in enumerate(self.keys, 1):
            if not user.RegisterHotKey(None, number, key.modifiers | MOD_NOREPEAT, key.code):
                self.receive(Reading(time.time(), ocr.ReadError(
                    f"{key.name} est déjà prise par un autre logiciel : choisis une autre touche dans Paramètres")))
        message = wintypes.MSG()
        while user.GetMessageW(ctypes.byref(message), None, 0, 0) > 0:
            if message.message == WM_HOTKEY:
                low((self.take, self.price)[message.wParam - 1])
        for number in range(1, len(self.keys) + 1):
            user.UnregisterHotKey(None, number)

    def take(self):
        at = time.time()
        images = attempt(grab)
        if isinstance(images, Exception):
            self.receive(Reading(at, images))
            return
        window, tooltip, place = images
        self.taken(place)
        read = {}
        aside = Thread(target=lambda: read.update(total=low(attempt, ocr.read, tooltip)), daemon=True)  # le plus long
        aside.start()
        piles = attempt(inventory.read, window)
        if isinstance(piles, list):
            piles = attempt(self.recognize, piles)
        opened = isinstance(piles, list)
        found = attempt(stash.read, window, self.library, "currency") if opened else None
        gold = attempt(inventory.gold, window) if opened else None
        aside.join()
        total = read["total"]
        if isinstance(total, Exception) and (piles is None or not isinstance(total, ocr.NoTooltip)):
            ocr.keep_failure(tooltip)
        elif opened and any(pile.count is None for pile in piles):
            ocr.keep_failure(inventory.panel(window))
        free = None
        if isinstance(found, tuple):
            if self.library.exists():  # sans icônes, les objets des cases libres n'ont pas de nom
                free = [(cell.place.name, cell.count) for cell in found[1] if cell.free and cell.count != 0]
            found = {cell.place.name: cell.count for cell in found[1] if not cell.free}
        self.receive(Reading(at, total, piles, found, free, gold))

    def price(self):
        left()
        images = attempt(grab)
        if isinstance(images, Exception):
            self.appraise(images, None)
            return
        window, _, place = images
        found = attempt(self.appraised, window)
        if not left():  # sinon ces prix risquent de se poser sur un autre onglet
            self.appraise(found, place)

    def appraised(self, window):
        """Objets de l'onglet ouvert, à leur place fixe ou dans la liste des gemmes, récompenses d'une expedition ou d'un Ritual, ou inventaire."""
        return (stash.read(window, self.library) or rewards.read(window) or ritual.read(window, self.library)
                or stash.gems(window, self.library) or items.read(window, self.library))

    def recognize(self, piles):
        # Un unique sans nom n'en est peut-être pas un : il n'est pas compté.
        piles = [pile for pile, _ in items.identify(self.library, piles) if pile.name != ""]
        piles = inventory.recognize(piles, dict(self.known))
        return [pile._replace(icon=inventory.encode(pile.icon)) for pile in piles]

    def stop(self):
        user.PostThreadMessageW(self.native_id, WM_QUIT, 0, 0)
        self.join(3)
