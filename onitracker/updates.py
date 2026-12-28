"""Nouvelle version d'OniTracker : la trouver sur GitHub, la télécharger au clic du joueur et l'installer.

Seulement pour l'application installée : le code lancé depuis son dossier se met à jour avec git.
"""

import ctypes
import hashlib
import json
import os
import re
import subprocess
import sys
import urllib.request
from contextlib import suppress
from http.client import HTTPException
from math import inf
from pathlib import Path
from typing import NamedTuple

from . import REPOSITORY, __version__
from .ocr import DATA

SOURCE = f"https://api.github.com/repos/{REPOSITORY}/releases?per_page=30"
SETUP = "OniTracker-Installation.exe"


class Update(NamedTuple):
    version: str
    url: str
    sha256: str  # empreinte calculée par GitHub à la publication


def installed():
    return Path(sys.executable).with_name("unins000.exe").exists()


def order(version):
    """De quoi comparer deux versions : une bêta passe avant sa version finale. None si le nom est autre chose."""
    parts = re.fullmatch(r"(\d+)\.(\d+)\.(\d+)(?:-beta\.(\d+))?", version)
    return parts and tuple(inf if part is None else int(part) for part in parts.groups())


def newest(releases, current=__version__):
    """Version à proposer, ou None. Seule une bêta reçoit les bêtas suivantes."""
    found = []
    for release in releases:
        version = release["tag_name"].removeprefix("v")
        rank = order(version)
        if not rank or rank <= order(current) or "beta" in version and "beta" not in current:
            continue
        for file in release["assets"]:
            kind, _, digest = (file.get("digest") or "").partition(":")
            if file["name"] == SETUP and kind == "sha256":
                found.append((rank, Update(version, file["browser_download_url"], digest)))
    return max(found)[1] if found else None


def ask(url):
    return urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "OniTracker"}), timeout=20)


def find():
    """Chercher une nouvelle version, et effacer l'installeur de la précédente. None aussi sans Internet."""
    with suppress(OSError):
        (DATA / SETUP).unlink(missing_ok=True)
    try:
        with ask(SOURCE) as answer:
            return newest(json.load(answer))
    except (OSError, HTTPException, ValueError):
        return None


def download(update, progress):
    """Télécharger l'installeur. Renvoie son chemin, ou None s'il n'est pas exactement celui publié."""
    path, digest, done, shown = DATA / SETUP, hashlib.sha256(), 0, 0
    try:
        with ask(update.url) as answer, path.open("wb") as file:
            size = int(answer.headers["Content-Length"])
            while block := answer.read(1 << 18):
                file.write(block)
                digest.update(block)
                done += len(block)
                if done * 100 // size > shown:
                    shown = done * 100 // size
                    progress(shown)
    except (OSError, HTTPException):
        return None
    return path if digest.hexdigest() == update.sha256 else None


def install(path):
    """Lancer l'installeur, qui montre son avancement puis rouvre OniTracker. À appeler juste avant de quitter."""
    ctypes.windll.kernel32.SetDllDirectoryW(None)  # sinon l'installeur chercherait ses DLL dans le dossier à remplacer
    subprocess.Popen([path, "/SILENT", "/NORESTART", "/rouvrir=oui"], cwd=DATA,
                     env=os.environ | {"PYINSTALLER_RESET_ENVIRONMENT": "1"})
