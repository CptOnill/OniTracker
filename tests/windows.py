"""Essai complet sur Windows, sans le jeu : installer, mettre à jour, suivre une map, relever l'XP et le stash avec F2,
afficher les prix avec F3, désinstaller.

Usage : python tests/windows.py OniTracker-Installation.exe ancien.exe
« ancien.exe » installe la même application, en 1.0.0-beta.1 et qui cherche ses mises à jour sur ce PC (port 8765).
Prévu pour un Windows jetable : il remplace les données d'OniTracker et l'emplacement de Steam de ce compte.
"""

import ctypes
import hashlib
import json
import os
import subprocess
import sys
import time
import tkinter as tk
import winreg
import zipfile
from ctypes import wintypes
from datetime import datetime
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from threading import Thread

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from onitracker import __version__, game, inventory, names, ocr, stash, updates
from onitracker.store import Store

game.choose("poe2")
DATA = ocr.DATA
APP = Path(os.environ["LOCALAPPDATA"]) / "Programs" / "OniTracker"
SHOTS = Path("essai")
TOTAL = 911_858_306


def wait(what, check, seconds=60):
    end = time.time() + seconds
    while time.time() < end:
        found = check()
        if found:
            print("ok :", what, flush=True)
            return found
        time.sleep(.5)
    shot("echec")
    raise SystemExit(f"échec : {what}")


def shot(name):
    script = ("Add-Type -A System.Windows.Forms,System.Drawing; $s=[Windows.Forms.SystemInformation]::VirtualScreen; "
              "$b=New-Object Drawing.Bitmap $s.Width,$s.Height; "
              "[Drawing.Graphics]::FromImage($b).CopyFromScreen(0,0,0,0,$b.Size); "
              f"$b.Save('{SHOTS.resolve() / name}.png')")
    subprocess.run(["powershell", "-NoProfile", "-Command", script])


def prepare():
    """Un joueur, un faux journal dans une fausse bibliothèque Steam, et des icônes unies.

    Rien n'est demandé au serveur de GGG.
    """
    cv2, np, _ = ocr.load()
    DATA.mkdir(parents=True, exist_ok=True)
    blank = cv2.imencode(".png", np.zeros((64, 64, 4), np.uint8))[1].tobytes()
    with zipfile.ZipFile(DATA / "icones.zip", "w") as archive:
        for url in {url for _, url in names.catalog()}:
            archive.writestr(url, blank)
    steam, library = SHOTS.resolve() / "steam", SHOTS.resolve() / "Jeux à moi"
    log = library / "steamapps" / "common" / game.played.TITLE / "logs" / "Client.txt"
    log.parent.mkdir(parents=True)
    log.write_text("", encoding="utf-8")
    (steam / "steamapps").mkdir(parents=True)
    folders = "".join(f'\t"{i}"\n\t{{\n\t\t"path"\t\t"{path}"\n\t}}\n'.replace("\\", "\\\\")
                      for i, path in enumerate((steam, library)))
    (steam / "steamapps" / "libraryfolders.vdf").write_text(f'"libraryfolders"\n{{\n{folders}}}\n', encoding="utf-8")
    with winreg.CreateKey(winreg.HKEY_CURRENT_USER, r"Software\Valve\Steam") as key:
        winreg.SetValueEx(key, "SteamPath", 0, winreg.REG_SZ, steam.as_posix())
    store = Store(DATA / "onitracker.db")
    with store.db:
        store.db.execute("INSERT INTO characters(name,league) VALUES('Essai','Test')")
        store.set("tracker", {"character": 1})
    return log, store


def write(log, *lines):
    with log.open("a", encoding="utf-8") as file:
        for line in lines:
            file.write(f"{datetime.now():%Y/%m/%d %H:%M:%S} {line}\n")


def fake_game():
    """Fenêtre au nom du jeu, avec l'infobulle d'XP en bas, un inventaire vide et l'onglet currency du stash, une case sur deux occupée."""
    root = tk.Tk()
    root.title(game.played.TITLE)
    root.attributes("-fullscreen", True, "-topmost", True)
    root.configure(bg="#2a2420")
    high = root.winfo_screenheight()
    canvas, unit = tk.Canvas(root, bg="#2a2420", highlightthickness=0), high / stash.HEIGHT
    canvas.pack(fill="both", expand=True)
    for rank, (x, y, w, h, _) in enumerate(stash.layouts()["currency"]):
        for edge, color in ((5, "#7a6a50"), (0, "#14145a" if rank % 2 else "#141414")):
            canvas.create_rectangle(*(round(v * unit) for v in (x - edge, y - edge, x + w + edge, y + h + edge)), fill=color, width=0)
    left, top, size = root.winfo_screenwidth() - inventory.RIGHT * high, inventory.TOP * high, inventory.CELL * high
    for column in range(inventory.COLUMNS + 1):
        canvas.create_line(left + column * size, top, left + column * size, top + inventory.ROWS * size, fill="#6a5c48")
    for row in range(inventory.ROWS + 1):
        canvas.create_line(left, top + row * size, left + inventory.COLUMNS * size, top + row * size, fill="#6a5c48")
    tk.Label(root, text=f"Current Exp: {TOTAL:,} / Next Level: 929,261,318", bg="#0a0a0a", fg="white",
             font=("Segoe UI", -round(high * .017)), padx=20, pady=12).place(relx=.5, rely=.9, anchor="center")
    root.update()
    root.focus_force()
    print(f"faux jeu en {root.winfo_width()} x {high}")
    return root


def press(key):
    ctypes.windll.user32.keybd_event(key, 0, 0, 0)
    ctypes.windll.user32.keybd_event(key, 0, 2, 0)


def price_tags(game):
    """Vrai si la fenêtre des prix est affichée sur le stash, à la bonne taille."""
    game.update()
    user, found = ctypes.windll.user32, []
    size = tuple(round(side * game.winfo_screenheight() / stash.HEIGHT) for side in stash.PANEL)

    @ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
    def look(window, _):
        area = wintypes.RECT()
        user.GetWindowRect(window, ctypes.byref(area))
        if user.IsWindowVisible(window) and (area.left, area.top, area.right, area.bottom) == (0, 0, *size):
            found.append(window)
        return True
    user.EnumWindows(look, 0)
    return bool(found)


def app_window(version=__version__):
    """Fenêtre visible d'OniTracker : Tk en garde parfois une autre, cachée, au même titre."""
    user, window = ctypes.windll.user32, 0
    while window := user.FindWindowExW(None, window, None, f"OniTracker - Version {version}"):
        if user.IsWindowVisible(window):
            return window


def close(window):
    ctypes.windll.user32.SendMessageW(window, 0x112, 0xF060, 0)  # comme un clic sur la croix


def publish(installer):
    """Un faux GitHub, qui propose cet installeur. Renvoie la liste des pages demandées, tenue à jour."""
    asked = []
    content, link = Path(installer).read_bytes(), "http://127.0.0.1:8765/installeur"
    releases = json.dumps([{"tag_name": f"v{__version__}", "assets": [{
        "name": updates.SETUP, "digest": f"sha256:{hashlib.sha256(content).hexdigest()}",
        "browser_download_url": link}]}]).encode()

    class Page(BaseHTTPRequestHandler):
        def do_GET(self):
            asked.append(self.path)
            body = content if self.path == "/installeur" else releases
            self.send_response(200)
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
    Thread(target=ThreadingHTTPServer(("127.0.0.1", 8765), Page).serve_forever, daemon=True).start()
    return asked


def update(installer):
    """L'ancienne version annonce la nouvelle, la cherche aussi à la demande ; un clic la remplace et la rouvre."""
    asked = publish(installer)
    subprocess.Popen([APP / "OniTracker.exe"])
    window = wait("ancienne version ouverte", lambda: app_window("1.0.0-beta.1"))
    time.sleep(8)
    shot("mise-a-jour")
    tab = wintypes.POINT(400, 115)  # onglet Paramètres, sous le bandeau
    ctypes.windll.user32.ClientToScreen(window, ctypes.byref(tab))
    click(window, tab.x, tab.y)
    time.sleep(1)
    click(window, *buttons(window)[5])  # sous-onglet « Application », après le bandeau et quatre autres
    time.sleep(1)
    before = len(asked)
    click(window, *buttons(window)[7])  # « Vérifier maintenant », sous « Choisir Client.txt… »
    wait("recherche à la demande", lambda: len(asked) > before, 15)
    time.sleep(3)
    shot("recherche")
    click(window, *buttons(window)[0])  # « Mettre à jour », dans le bandeau
    begun = time.time()
    window = wait("mise à jour installée et rouverte", app_window, 120)
    print(f"mise à jour en {time.time() - begun:.1f} s")
    time.sleep(3)
    shot("mise-a-jour-faite")
    close(window)
    wait("nouvelle version fermée", lambda: not app_window(), 15)
    time.sleep(3)


def buttons(window):
    """Milieu des boutons visibles à l'écran, de haut en bas."""
    user, found = ctypes.windll.user32, []

    @ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
    def look(child, _):
        kind, area = ctypes.create_unicode_buffer(32), wintypes.RECT()
        user.GetClassNameW(child, kind, 32)
        if kind.value == "Button" and user.IsWindowVisible(child):
            user.GetWindowRect(child, ctypes.byref(area))
            found.append(((area.top + area.bottom) // 2, (area.left + area.right) // 2))
        return True
    user.EnumChildWindows(window, look, 0)
    return [(x, y) for y, x in sorted(found)]


def click(window, x, y):
    user = ctypes.windll.user32
    user.SetForegroundWindow(window)
    user.SetCursorPos(x, y)
    user.mouse_event(2, 0, 0, 0, 0)
    user.mouse_event(4, 0, 0, 0, 0)


def main(installer, old):
    ctypes.windll.shcore.SetProcessDpiAwareness(1)
    SHOTS.mkdir(exist_ok=True)
    subprocess.run([old, "/VERYSILENT", "/SUPPRESSMSGBOXES", "/NORESTART"], check=True, timeout=300)
    wait("installé", (APP / "OniTracker.exe").exists)
    log, store = prepare()
    update(installer)
    write(log, "***** LOG FILE OPENING *****", "1 a [INFO Client 1] Async Connecting to x.login.pathofexile2.com:1",
          "1 a [DEBUG Client 1] Client-Safe Instance ID = 7",
          '1 a [DEBUG Client 1] Generating level 80 area "MapBluff" with seed 1',
          "1 a [INFO Client 1] [LOADING SCREEN] (Bluff) Duration = 2.5 seconds")
    begun = time.time()
    app = subprocess.Popen([APP / "OniTracker.exe"])
    user = ctypes.windll.user32
    wait("fenêtre ouverte", app_window)
    print(f"ouverte en {time.time() - begun:.1f} s")
    wait("map suivie", lambda: store.row("SELECT 1 FROM runs WHERE name='Bluff'"))
    time.sleep(2)
    shot("mapping")
    game = fake_game()
    for _ in range(20):
        game.update()
        time.sleep(.1)
    press(0x71)

    def reading():
        game.update()
        return store.row("SELECT total FROM readings")
    try:
        total = wait("relevé d'XP enregistré", reading, 20)["total"]
        empty = store.row("SELECT count(*) AS n FROM holdings WHERE stash=0")["n"]
        press(0x72)
        wait("prix affichés sur le stash", lambda: price_tags(game), 9)
        click(game.winfo_id(), 1200, 300)
        wait("prix effacés au clic", lambda: not price_tags(game), 3)
    finally:
        shot("jeu")
        game.destroy()
        time.sleep(2)
        shot("apres")
        failed = DATA / "derniere-lecture-ratee.png"
        if failed.exists():
            (SHOTS / failed.name).write_bytes(failed.read_bytes())
    assert total == TOTAL, total
    assert empty == (sum(bool(place.name) for place in stash.layouts()["currency"]) + 1) // 2, f"{empty} cases vides lues"
    assert app.poll() is None, "OniTracker s'est arrêté"
    close(app_window())
    wait("fermé", lambda: app.poll() is not None, 15)
    subprocess.run([APP / "unins000.exe", "/VERYSILENT", "/SUPPRESSMSGBOXES"], check=True)
    wait("désinstallé", lambda: not (APP / "OniTracker.exe").exists())
    assert (DATA / "onitracker.db").exists(), "les données doivent rester"


if __name__ == "__main__":
    main(*sys.argv[1:])
