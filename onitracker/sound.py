"""Sons du rappel et de l'image prise : ceux d'OniTracker, ou un fichier .wav du joueur."""

import io
import wave
from array import array

SOUNDS = {"Carillon": "rappel.wav", "Goutte": "son-goutte.wav", "Cloche": "son-cloche.wav", "Harpe": "son-harpe.wav",
          "Gong": "son-gong.wav", "Alerte": "son-alerte.wav", "Clic": "son-clic.wav"}  # créés pour OniTracker, dans assets
SECONDS = 5  # au-delà, le son est coupé


def at_volume(path, volume):
    """Contenu d'un .wav 16 bits, ramené au volume choisi, de 0 à 100. ValueError si le fichier ne convient pas."""
    try:
        with wave.open(str(path)) as file:
            rate, channels, width = file.getframerate(), file.getnchannels(), file.getsampwidth()
            frames = file.readframes(rate * SECONDS)
    except (wave.Error, EOFError) as error:
        raise ValueError(path) from error
    if width == 1 or not frames:
        raise ValueError(path)
    pairs = bytearray(len(frames) // width * 2)  # 24 et 32 bits : les 16 bits de poids fort suffisent
    pairs[::2], pairs[1::2] = frames[width - 2::width], frames[width - 1::width]
    result = io.BytesIO()
    with wave.open(result, "wb") as file:
        file.setparams((channels, 2, rate, 0, "NONE", None))
        file.writeframes(array("h", (round(sample * volume / 100) for sample in array("h", pairs))).tobytes())
    return result.getvalue()
