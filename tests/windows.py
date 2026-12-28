"""Essai complet sur Windows, sans le jeu : installer, suivre une map, relever l'XP avec F2, désinstaller.

Usage : python tests/windows.py OniTracker-Installation.exe
Prévu pour un Windows jetable : il remplace les données d'OniTracker et l'emplacement de Steam de ce compte.
"""

import ctypes
import os
import subprocess
import sys
import time
import tkinter as tk
import winreg
import zipfile
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from onitracker import __version__, names, ocr
from onitracker.store import Store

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
    log = library / "steamapps" / "common" / "Path of Exile 2" / "logs" / "Client.txt"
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
    """Fenêtre au nom du jeu, avec l'infobulle d'XP en bas."""
    root = tk.Tk()
    root.title("Path of Exile 2")
    root.attributes("-fullscreen", True, "-topmost", True)
    root.configure(bg="#2a2420")
    high = root.winfo_screenheight()
    tk.Label(root, text=f"Current Exp: {TOTAL:,} / Next Level: 929,261,318", bg="#0a0a0a", fg="white",
             font=("Segoe UI", -round(high * .017)), padx=20, pady=12).place(relx=.5, rely=.9, anchor="center")
    root.update()
    root.focus_force()
    print(f"faux jeu en {root.winfo_width()} x {high}")
    return root


def app_window():
    """Fenêtre visible d'OniTracker : Tk en garde parfois une autre, cachée, au même titre."""
    user, window = ctypes.windll.user32, 0
    while window := user.FindWindowExW(None, window, None, f"OniTracker - Version {__version__}"):
        if user.IsWindowVisible(window):
            return window


def main(installer):
    ctypes.windll.shcore.SetProcessDpiAwareness(1)
    SHOTS.mkdir(exist_ok=True)
    subprocess.run([installer, "/VERYSILENT", "/SUPPRESSMSGBOXES", "/NORESTART"], check=True, timeout=300)
    wait("installé", (APP / "OniTracker.exe").exists)
    log, store = prepare()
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
    user.keybd_event(0x71, 0, 0, 0)
    user.keybd_event(0x71, 0, 2, 0)

    def reading():
        game.update()
        return store.row("SELECT total FROM readings")
    try:
        total = wait("relevé d'XP enregistré", reading, 20)["total"]
    finally:
        shot("jeu")
        game.destroy()
        time.sleep(2)
        shot("apres")
        failed = DATA / "derniere-lecture-ratee.png"
        if failed.exists():
            (SHOTS / failed.name).write_bytes(failed.read_bytes())
    assert total == TOTAL, total
    assert app.poll() is None, "OniTracker s'est arrêté"
    user.SendMessageW(app_window(), 0x112, 0xF060, 0)  # comme un clic sur la croix
    wait("fermé", lambda: app.poll() is not None, 15)
    subprocess.run([APP / "unins000.exe", "/VERYSILENT", "/SUPPRESSMSGBOXES"], check=True)
    wait("désinstallé", lambda: not (APP / "OniTracker.exe").exists())
    assert (DATA / "onitracker.db").exists(), "les données doivent rester"


if __name__ == "__main__":
    main(sys.argv[1])
