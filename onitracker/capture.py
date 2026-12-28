"""Un appui du joueur sur la touche = une seule image du jeu, où lire l'XP et le loot visibles.

Aucune minuterie, aucune touche ni aucun clic envoyé au jeu, aucun accès à sa mémoire.
"""

import ctypes
import io
import time
import wave
import winsound
from array import array
from ctypes import wintypes
from threading import Thread
from typing import NamedTuple

from . import inventory, names, ocr, screen

GAME = "Path of Exile 2"
MODIFIERS = ((2, 0x11, "Ctrl"), (1, 0x12, "Alt"), (4, 0x10, "Maj"))  # valeur pour Windows, touche, nom
ALONE = {0x10, 0x11, 0x12, 0x14, 0x5B, 0x5C, *range(0xA0, 0xA6)}  # Maj, Ctrl, Alt, Verr. Maj et Windows
EXTENDED = {*range(0x21, 0x29), 0x2D, 0x2E, 0x5D, 0x6F, 0x90}  # flèches et voisines, à distinguer du pavé numérique
F1, F12, F24 = 0x70, 0x7B, 0x87
WM_HOTKEY, WM_QUIT, MOD_NOREPEAT = 0x312, 0x12, 0x4000
EXSTYLE, TRANSPARENT, TOOLWINDOW, NOACTIVATE, EXCLUDE_FROM_CAPTURE = -20, 0x20, 0x80, 0x8000000, 0x11

user = ctypes.WinDLL("user32")
H = wintypes.HANDLE
for function, result, *arguments in (
        (user.GetForegroundWindow, H), (user.FindWindowW, H, wintypes.LPCWSTR, wintypes.LPCWSTR),
        (user.GetWindowTextW, ctypes.c_int, H, wintypes.LPWSTR, ctypes.c_int),
        (user.GetClientRect, wintypes.BOOL, H, ctypes.c_void_p),
        (user.ClientToScreen, wintypes.BOOL, H, ctypes.c_void_p),
        (user.MonitorFromWindow, H, H, wintypes.DWORD),
        (user.GetWindowLongPtrW, ctypes.c_ssize_t, H, ctypes.c_int),
        (user.SetWindowLongPtrW, ctypes.c_ssize_t, H, ctypes.c_int, ctypes.c_ssize_t),
        (user.GetKeyState, ctypes.c_short, ctypes.c_int),
        (user.SetWindowDisplayAffinity, wintypes.BOOL, H, wintypes.DWORD),
        (user.SetThreadDpiAwarenessContext, H, H)):
    function.restype, function.argtypes = result, arguments


class Key(NamedTuple):
    code: int
    modifiers: int
    name: str


DEFAULT = Key(0x71, 0, "F2")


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


def play(sound, volume):
    """Jouer ce son au volume choisi, de 0 à 100, dans un fil à part."""
    with wave.open(str(sound)) as file:
        settings, samples = file.getparams(), array("h", file.readframes(file.getnframes()))
    quiet = io.BytesIO()
    with wave.open(quiet, "wb") as file:
        file.setparams(settings)
        file.writeframes(array("h", (round(sample * volume / 100) for sample in samples)).tobytes())

    def run():
        try:
            winsound.PlaySound(quiet.getvalue(), winsound.SND_MEMORY)
        except RuntimeError:  # aucune sortie audio : le suivi continue sans son
            pass
    Thread(target=run, daemon=True).start()


def game_running():
    return bool(user.FindWindowW(None, GAME))


def region(width, height, cursor_x):
    """Bas de la fenêtre du jeu, autour du curseur : c'est là que l'infobulle d'XP s'affiche."""
    w, h = min(width, round(height * 1.4)), round(height * 0.27)
    return min(max(cursor_x - w // 2, 0), width - w), height - h, w, h


def front():
    """Fenêtre du jeu et sa place à l'écran (x, y, largeur, hauteur), ou None s'il n'est pas au premier plan."""
    window = user.GetForegroundWindow()
    title = ctypes.create_unicode_buffer(64)
    user.GetWindowTextW(window, title, 64)
    if title.value != GAME:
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
    """Copier une fois la fenêtre du jeu. Renvoie l'image et la zone de l'infobulle."""
    place = front()
    if not place:
        raise ocr.ReadError("Path of Exile 2 n'est pas au premier plan")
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
    x, y, wide, high = region(w, h, cursor.x - left)
    return image, image[y:y + high, x:x + wide]


def attempt(read, *arguments):
    """Résultat d'une lecture, ou l'erreur à montrer : le fil doit survivre pour l'appui suivant."""
    try:
        return read(*arguments)
    except ocr.ReadError as error:
        return error
    except Exception as error:
        return ocr.ReadError(f"Lecture impossible ({type(error).__name__})")


class Hotkey(Thread):
    """Attendre la touche dans un fil à part, lire, puis appeler deliver(heure, XP ou erreur, piles ou None)."""

    def __init__(self, key, library, known, deliver):
        super().__init__(daemon=True)
        self.key, self.library, self.known, self.deliver = key, library, known, deliver
        self.start()

    def run(self):
        user.SetThreadDpiAwarenessContext(H(-4))  # coordonnées réelles, quel que soit le zoom de Windows
        if not user.RegisterHotKey(None, 1, self.key.modifiers | MOD_NOREPEAT, self.key.code):
            self.deliver(time.time(), ocr.ReadError(
                f"{self.key.name} est déjà prise par un autre logiciel : choisis une autre touche dans Paramètres"), None)
            return
        message = wintypes.MSG()
        while user.GetMessageW(ctypes.byref(message), None, 0, 0) > 0:
            if message.message == WM_HOTKEY:
                at = time.time()
                images = attempt(grab)
                if isinstance(images, Exception):
                    self.deliver(at, images, None)
                    continue
                window, tooltip = images
                total, piles = attempt(ocr.read, tooltip), attempt(inventory.read, window)
                if isinstance(piles, list):
                    piles = attempt(self.recognize, piles)
                if isinstance(total, Exception) and (piles is None or not isinstance(total, ocr.NoTooltip)):
                    ocr.keep_failure(tooltip)
                elif isinstance(piles, list) and any(pile.count is None for pile in piles):
                    ocr.keep_failure(inventory.panel(window))
                self.deliver(at, total, piles)
        user.UnregisterHotKey(None, 1)

    def recognize(self, piles):
        return inventory.recognize(names.identify(self.library, piles), dict(self.known))

    def stop(self):
        user.PostThreadMessageW(self.native_id, WM_QUIT, 0, 0)
        self.join(3)
