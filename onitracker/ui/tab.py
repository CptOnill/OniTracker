"""Ce que les onglets et les autres parties de la fenêtre ont en commun."""


class Part:
    """Une partie de la fenêtre, qui se redessine en entier sur page à chaque affichage."""

    def __init__(self, app):
        self.app, self.page, self.store, self.tracker = app, app.page, app.store, app.tracker


class Tab(Part):
    """Un onglet. draw() le dessine sous les titres et renvoie le bas de ce qu'il a dessiné."""

    def enter(self):
        """Le joueur vient de cliquer sur son titre."""

    def leave(self):
        """Un autre onglet le remplace."""

    def change(self, **choices):
        """Montrer autre chose dans cet onglet, depuis le haut."""
        self.__dict__.update(choices)
        self.app.top()
