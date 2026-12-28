"""Un appui du joueur sur la touche = une seule image du jeu, où lire l'XP et le loot visibles.

Aucune minuterie, aucune touche ni aucun clic envoyé au jeu, aucun accès à sa mémoire.
"""

import ctypes
import time
import winsound
from ctypes import wintypes
from threading import Thread

from . import inventory, names, ocr, screen

GAME = "Path of Exile 2"
KEYS = [f"F{i}" for i in range(1, 13) if i != 12]  # Windows réserve F12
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
        (user.SetWindowDisplayAffinity, wintypes.BOOL, H, wintypes.DWORD),
        (user.SetThreadDpiAwarenessContext, H, H)):
    function.restype, function.argtypes = result, arguments


def play(sound):
    try:
        winsound.PlaySound(str(sound), winsound.SND_FILENAME | winsound.SND_ASYNC)
    except RuntimeError:  # aucune sortie audio : le suivi continue sans son
        pass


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
        self.code, self.library, self.known, self.deliver = 0x6F + int(key[1:]), library, known, deliver
        self.start()

    def run(self):
        user.SetThreadDpiAwarenessContext(H(-4))  # coordonnées réelles, quel que soit le zoom de Windows
        if not user.RegisterHotKey(None, 1, MOD_NOREPEAT, self.code):
            self.deliver(time.time(), ocr.ReadError("Touche déjà utilisée par un autre logiciel : choisis-en une autre"), None)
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
