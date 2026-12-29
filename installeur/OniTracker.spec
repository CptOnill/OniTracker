# Dossier dist/OniTracker : l'application, Python et le moteur de lecture. Voir .github/workflows/installeur.yml.
from pathlib import Path

from PyInstaller.utils.hooks import copy_metadata

root = Path(SPECPATH).parent
analysis = Analysis(
    [str(root / "installeur" / "lancer.py")], pathex=[str(root)],
    datas=[(str(root / "assets"), "assets"),
           *((str(file), f"onitracker/{file.parent.name}") for file in (root / "onitracker").glob("poe*/*.txt")),
           (str(root / "tessdata"), "tessdata"), (str(root / "LICENSE"), "."), (str(root / "LICENCES-TIERCES.md"), "."),
           # Licences de ces logiciels et des bibliothèques qu'ils contiennent.
           *(file for name in ("numpy", "opencv-python-headless", "tesserocr") for file in copy_metadata(name))])
# OpenCV apporte de quoi lire des vidéos (41 Mo, licence LGPL) : OniTracker ne s'en sert pas.
analysis.binaries = [file for file in analysis.binaries if "videoio_ffmpeg" not in file[0]]
exe = EXE(PYZ(analysis.pure), analysis.scripts, exclude_binaries=True, name="OniTracker", console=False, upx=False,
          icon=str(root / "assets" / "OniTracker.ico"))
COLLECT(exe, analysis.binaries, analysis.datas, name="OniTracker", upx=False)
