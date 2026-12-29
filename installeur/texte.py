"""Page « Information » de l'installeur : le texte de Paramètres, avec des titres en gras et des puces."""

from pathlib import Path

from onitracker.ui.texts import NOTICE, PRIVACY


def rtf(text):
    return "".join(letter if letter.isascii() else f"\\u{ord(letter)}?" for letter in text)


def page():
    lines = []
    for title, points in PRIVACY.items():
        lines.append(rf"\pard\sb120\sa40\b {rtf(title)}\b0\par")
        lines += [rf"\pard\fi-200\li200\tx200\sa40\bullet\tab {rtf(point)}\par" for point in points]
    lines.append(rf"\pard\sb160 {rtf(NOTICE)}\par")
    return "\n".join([r"{\rtf1\ansi\deff0{\fonttbl{\f0 Segoe UI;}}\f0\fs18", *lines, "}"])


if __name__ == "__main__":
    Path(__file__).with_name("confidentialite.rtf").write_text(page(), encoding="ascii")
