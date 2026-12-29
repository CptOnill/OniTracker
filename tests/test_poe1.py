"""Ce qui est propre à Path of Exile 1, sur un journal inventé. Fonctionne sans le jeu."""

import re
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

from onitracker import game, gamelog, history, names, prices, stash
from onitracker.store import SHARED, Store
from onitracker.ui.launch import Opening, first
from tests.test_core import Case, reader

CODE = Path(game.__file__).parent


class Poe1(Case):
    def setUp(self):
        game.choose("poe1")
        self.addCleanup(game.choose, "poe2")
        super().setUp()


class Areas(Poe1):
    def test_what_the_map_device_opens_is_a_map(self):
        kinds = {
            "map": ("MapWorldsDunes", "MapAtlasShaper", "AtlasExilesBoss5", "MavenHub", "BreachBossFire4", "LegionLeague2",
                    "AfflictionTown6"),
            "town": ("1_1_town", "2_11_endgame_town", "HeistHubEndless", "Menagerie_Hub", "KalguuranSettlersLeague"),
            "hideout": ("HideoutAzuriteCave",),
            "other": ("1_1_2", "MapSideArea_2_7", "MapEndlessLedge12", "Delve_Main", "HeistDungeon1", "Labyrinth_Airlock")}
        for kind, areas in kinds.items():
            self.assertEqual({area: game.played.kind_of(area) for area in areas}, dict.fromkeys(areas, kind))

    def test_a_session_of_maps(self):
        log = self.log
        log.open(0)
        log.zone(0, 1, "2_11_endgame_town", "Karui Shores")
        log.zone(60, 2, "MapWorldsUndergroundSea")
        log.zone(100, 3, "MapSideArea_1_1", "Suffocating Fissure")
        log.zone(130, 2, "MapWorldsUndergroundSea")
        log.line(150, ": Oni (Berserker) is now level 88")
        log.line(160, ": Oni has been slain.")
        log.zone(170, 4, "HideoutAzuriteCave", "Azurite Cave Hideout")
        self.poll()
        data = self.summary(200)
        self.assertEqual([(run.name, run.seconds, run.deaths) for run in data.runs], [("Underground Sea", 110, 1)])
        self.assertEqual(data.kinds, {"map": 110, "hideout": 30, "town": 60, "other": 0})
        row = self.store.row("SELECT title,level FROM people WHERE id=1")
        self.assertEqual((row["title"], row["level"], game.base_class(row["title"])), ("Berserker", 88, "Marauder"))

    def test_the_past_is_read_too(self):
        self.log.open(0)
        self.log.login(1)
        self.log.zone(10, 2, "MapWorldsDunes", "Dunes")
        for level in (68, 69, 70):
            self.log.line(level, f": Oni (Ombre) a atteint le niveau {level}.")
        self.log.open(100)
        logins = history.scan(self.log.path)
        self.assertEqual(history.found(logins), [history.Found("Oni", "Ombre", 70)])


class Files(Poe1):
    def test_hardcore_leagues_have_their_own_names(self):
        with mock.patch.object(prices, "leagues", lambda: [prices.Prices(0, league, {}) for league in ("Covens", "Standard", "Hardcore")]):
            self.assertEqual(prices.running(), ["Covens", "Hardcore Covens", "Standard", "Hardcore"])
        self.assertEqual(prices.label("Hardcore Covens"), "Covens, hardcore")

    def test_every_priced_object_has_an_icon(self):
        known = {name for name, _ in names.catalog()}
        self.assertLessEqual({name for one in prices.leagues()[:1] for name in one.chaos}, known)

    def test_the_stash_is_not_read_on_the_screen(self):
        cv2, np = reader()
        self.assertEqual(stash.layouts(), {})
        self.assertIsNone(stash.read(np.zeros((1440, 2560, 3), np.uint8), "currency"))


class Choosing(unittest.TestCase):
    """Quel jeu ouvrir au lancement, et ce que les deux partagent."""

    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder, self.installed = Path(folder.name), {"poe1", "poe2"}
        patch = mock.patch.object(gamelog, "find", lambda one: "Client.txt" if one.__name__.split(".")[1] in self.installed else "")
        patch.start()
        self.addCleanup(patch.stop)

    def store(self, name):
        store = Store(self.folder / game.own(SHARED, game.GAMES[name]), self.folder / SHARED)
        self.addCleanup(store.db.close)
        return store

    def add(self, name, *characters):
        store = self.store(name)
        with store.db:
            store.db.executemany("INSERT INTO characters(name,league) VALUES(?,'Test')", [(who,) for who in characters])
        store.db.close()

    def first(self, *opened):
        return first(self.folder, [*opened])

    def test_the_open_game_wins(self):
        self.add("poe2", "Oni", "Alt")
        self.assertEqual(self.first("poe1"), Opening("poe1"))

    def test_without_an_open_game_the_only_possible_one_is_chosen(self):
        self.installed = {"poe2"}
        self.assertEqual(self.first(), Opening("poe2"))
        self.installed = {"poe1"}
        self.assertEqual(self.first(), Opening("poe1"))
        self.installed = {"poe1", "poe2"}
        self.add("poe1", "Oni")
        self.assertEqual(self.first(), Opening("poe1"))

    def test_otherwise_the_player_chooses_starting_from_the_last_game(self):
        self.assertFalse(self.first().sure)
        self.add("poe1", "Oni")
        self.add("poe2", "Alt")
        self.assertEqual(self.first("poe1", "poe2"), Opening("poe2", sure=False))
        store = self.store("poe2")
        with store.db:
            store.set("game", "poe1")
        self.assertEqual(self.first(), Opening("poe1", sure=False))

    def test_an_update_reopens_the_same_game(self):
        store = self.store("poe1")
        with store.db:
            store.set("game", "poe1")
            store.set("updated", time.time())
        self.assertEqual(self.first("poe2"), Opening("poe1"))

    def test_each_game_has_its_data_and_both_share_the_settings(self):
        one, two = self.store("poe1"), self.store("poe2")
        for store, league in ((one, "Covens"), (two, "HC Ligue")):
            with store.db:
                store.set("league", league)
                store.set("volume", 40 if store is one else 60)
        self.assertEqual([(store.get("league"), store.get("volume")) for store in (one, two)], [("Covens", 60), ("HC Ligue", 60)])


class Separation(unittest.TestCase):
    """Ajouter un objet, une zone ou une classe à un jeu ne doit jamais toucher l'autre."""

    def test_a_class_title_belongs_to_one_class(self):
        owners = {}
        for one in game.GAMES.values():
            for base, titles in one.CLASSES.items():
                for title in (base, *titles):
                    owners.setdefault(title, set()).add(base)
        self.assertEqual({title: bases for title, bases in owners.items() if len(bases) > 1}, {})

    def test_only_game_py_names_the_games(self):
        """Et chaque dossier de jeu ignore l'autre."""
        named = [path.relative_to(CODE).as_posix() for path in CODE.rglob("*.py")
                 if {*re.findall(r"\bpoe[12]\b", path.read_text(encoding="utf-8"))} - {path.parent.name}]
        self.assertEqual(named, ["game.py"])

    def test_both_games_answer_the_same_questions(self):
        first, second = ({name for name in vars(one) if not name.startswith("_") and name != "re"} for one in game.GAMES.values())
        self.assertEqual(first ^ second, {"MAPS", "TOWNS"})


if __name__ == "__main__":
    unittest.main()
