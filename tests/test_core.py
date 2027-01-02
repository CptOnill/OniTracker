"""Suivi, calculs et lecture du texte, sur un journal inventé. Fonctionne sans le jeu."""

import hashlib
import io
import json
import sys
import tempfile
import tkinter as tk
import unittest
import wave
import zipfile
from datetime import datetime
from pathlib import Path
from unittest import mock

from onitracker import (currency, game, gamelog, history, inventory, items, loot, names, numerals, ocr, prices, reading, reminder, rewards, ritual, sound,
                        stash, stats, updates)
from onitracker.store import Store
from onitracker.tracker import Tracker
from onitracker.ui.summary import CARDS, known, layout
from onitracker.ui.widgets import Arranger, Page
from outils import prix

START = datetime(2026, 12, 20, 14, 0).timestamp()
game.choose("poe2")


class Journal:
    """Écrire un faux Client.txt ; les heures sont en secondes depuis START."""

    def __init__(self, path):
        self.path = path
        path.write_bytes(b"")

    def raw(self, at, text):
        stamp = datetime.fromtimestamp(START + at).strftime("%Y/%m/%d %H:%M:%S")
        with self.path.open("ab") as file:
            file.write(f"{stamp} {text}\r\n".encode())

    def line(self, at, text, channel="INFO"):
        self.raw(at, f"123 ab [{channel} Client 7] {text}")

    def open(self, at):
        self.raw(at, "***** LOG FILE OPENING *****")

    def login(self, at):
        self.line(at, "Async Connecting to fra.login.pathofexile2.com:20481")

    def zone(self, at, instance, area, name=None, level=80):
        self.line(at, f"Client-Safe Instance ID = {instance}", "DEBUG")
        self.line(at, f'Generating level {level} area "{area}" with seed 111', "DEBUG")
        if name:
            self.line(at, f"[LOADING SCREEN] ({name}) Duration = 2.5 seconds")

    def home(self, at):
        self.zone(at, 5, "HideoutFelled", "Felled Hideout")


class Case(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = Path(folder.name)
        self.log = Journal(self.folder / "Client.txt")
        self.store = Store(self.folder / "test.db")
        self.addCleanup(lambda: self.store.db.close())
        with self.store.db:
            for name in ("Oni", "Alt"):
                self.store.db.execute("INSERT INTO characters(name,league) VALUES(?,'Test')", (name,))
        self.tracker = Tracker(self.store)
        self.tracker.play(1)

    def poll(self):
        while self.tracker.poll(str(self.log.path)):
            pass

    def summary(self, now, character=1, start=0, end=86400):
        return stats.summarize(self.store, character, START + start, START + end, START + now)

    def read_xp(self, at, total):
        with self.store.db:
            self.store.db.execute("INSERT INTO readings(character,at,total) VALUES(1,?,?)", (START + at, total))

    def level(self, character):
        return self.store.row("SELECT level FROM people WHERE id=?", character)["level"]

    def import_history(self):
        logins = history.scan(self.log.path)
        return history.add(self.store, logins, "Oni")


class Tracking(Case):
    def test_portal_return_is_the_same_map(self):
        self.log.open(0)
        self.log.home(10)
        self.log.zone(70, 100, "MapWoodland", "Woodland")
        self.log.home(170)
        self.log.zone(200, 100, "MapWoodland", "Woodland")
        self.log.home(250)
        self.log.zone(280, 101, "MapWoodland", "Woodland")
        self.log.home(300)
        self.poll()
        data = self.summary(300)
        self.assertEqual([run.seconds for run in data.runs], [20, 150])
        self.assertEqual(data.average, 85)
        self.assertEqual(data.kinds, {"map": 170, "hideout": 120, "town": 0, "other": 0})
        self.assertEqual(data.runs[0].name, "Woodland")

    def test_side_zone_counts_only_when_returning_to_the_map(self):
        self.log.open(0)
        self.log.zone(0, 100, "MapA")
        self.log.zone(60, 200, "Abyss_Depths", "Abyssal Depths")
        self.log.zone(90, 100, "MapA")
        self.log.zone(100, 201, "Abyss_Depths", "Abyssal Depths")
        self.log.home(140)
        self.poll()
        data = self.summary(140)
        self.assertEqual((data.runs[0].seconds, data.kinds["other"]), (100, 40))

    def test_a_battle_from_the_atlas_is_a_map(self):
        self.log.open(0)
        self.log.home(0)
        self.log.zone(60, 100, "Conquerors_Karui_Defence_Endgame", "Coastal Warcamp")
        self.log.home(160)
        self.log.zone(200, 101, "Conquerors_Village_Offense_Endgame_Story", "Besieged Village")
        self.log.home(230)
        self.log.zone(260, 102, "Conquerors_Endgame_Recruit", "Recruitment Outpost")
        self.log.zone(270, 103, "Conquerors_Karui_Defence", "Embattled Tribe")
        self.log.home(280)
        self.log.zone(300, 104, "Conquerors_Castle_Vampire", "Frozen Lake")
        self.log.zone(340, 105, "Conquerors_Castle_Vampire_Arena", "The Sanguar Sanctuary")
        self.log.zone(390, 104, "Conquerors_Castle_Vampire", "Frozen Lake")
        self.log.home(400)
        self.poll()
        data = self.summary(400)
        self.assertEqual([(run.name, run.seconds) for run in data.runs], [
            ("Frozen Lake", 100), ("Besieged Village", 30), ("Coastal Warcamp", 100)])

    def test_a_grand_expedition_is_a_map_with_its_caves(self):
        self.log.open(0)
        self.log.home(0)
        self.log.zone(60, 100, "ExpeditionLogBook_Wastes", "Scorched Cay")
        self.log.zone(100, 101, "ExpeditionSubArea_Volcano", "Sulphur Mines")
        self.log.zone(130, 100, "ExpeditionLogBook_Wastes", "Scorched Cay")
        self.log.line(150, ": Oni has been slain.")
        self.log.home(160)
        self.poll()
        data = self.summary(160)
        self.assertEqual([(run.name, run.seconds) for run in data.runs], [("Scorched Cay", 100)])
        self.assertEqual(self.store.row("SELECT run FROM marks")["run"], data.runs[0].id)

    def test_afk_and_pause_are_not_play_time(self):
        self.log.open(0)
        self.log.home(0)
        self.log.line(100, ": AFK mode is now ON. Autoreply \"This player is AFK.\"")
        self.log.line(400, ": AFK mode is now OFF.")
        self.poll()
        self.tracker.pause(START + 450)
        self.tracker.pause(START + 500)
        data = self.summary(520)
        self.assertEqual((data.seconds, data.afk), (100 + 50 + 20, 300))

    def test_afk_in_a_map_does_not_split_or_lengthen_it(self):
        self.log.open(0)
        self.log.zone(0, 100, "MapA")
        self.log.line(60, ': AFK mode is now ON. Autoreply "x"')
        self.log.line(200, ": AFK mode is now OFF.")
        self.log.home(230)
        self.poll()
        data = self.summary(230)
        self.assertEqual(([run.seconds for run in data.runs], data.kinds["map"], data.afk), ([90], 90, 140))

    def test_crash_stops_at_the_last_known_line(self):
        self.log.open(0)
        self.log.zone(0, 100, "MapA")
        self.log.line(50, "anything")
        self.poll()
        self.log.open(9000)
        self.poll()
        self.assertEqual(self.summary(9000).seconds, 50)

    def test_restart_and_partial_line_lose_and_repeat_nothing(self):
        self.log.open(0)
        self.log.zone(0, 100, "MapA")
        self.poll()
        self.tracker = Tracker(self.store)
        with self.log.path.open("ab") as file:
            file.write(b"2026/12/20 14:01:00 1 ab [INFO Client 7] Closing ga")
        self.poll()
        self.assertIsNotNone(self.tracker.state["zone"])
        with self.log.path.open("ab") as file:
            file.write(b"me gracefully\r\n")
        self.poll()
        data = self.summary(500)
        self.assertEqual((len(data.runs), data.seconds), (1, 60))

    def test_the_same_journal_under_another_path_is_not_counted_twice(self):
        self.log.open(0)
        self.log.zone(10, 1, "MapA")
        self.log.line(20, ": Oni has been slain.")
        self.log.home(110)
        self.poll()
        before = self.summary(130)
        other = f"{self.log.path.parent}/./{self.log.path.name}"
        while self.tracker.poll(other):
            pass
        self.assertEqual(self.summary(130), before)
        self.tracker = Tracker(self.store)  # fermé sans qu'une ligne de plus soit lue, puis rouvert
        self.poll()
        self.log.line(120, ": Oni has been slain.")
        self.poll()
        self.assertEqual((self.summary(130).deaths, len(self.summary(130).runs)), (2, 1))

    def test_a_state_from_before_the_first_line_was_kept_goes_on(self):
        self.log.open(0)
        self.log.zone(10, 1, "MapA")
        self.log.home(110)
        self.poll()
        before, old = self.summary(130), {key: value for key, value in self.tracker.state.items() if key != "head"}
        self.tracker = Tracker(self.store, old)
        self.poll()
        self.assertEqual((self.summary(130), self.tracker.state["head"] != ""), (before, True))

    def test_a_journal_deleted_then_longer_is_read_from_its_start(self):
        self.log.open(0)
        self.log.zone(10, 1, "MapA")
        self.log.line(60, "Closing game gracefully")
        self.poll()
        size = self.log.path.stat().st_size
        self.log.path.write_bytes(b"")
        self.log.open(500)
        self.log.zone(510, 2, "MapB")
        self.log.line(520, ": Oni has been slain.")
        self.log.line(530, "Information " + "x" * size)
        self.log.line(540, "Closing game gracefully")
        self.poll()
        data = self.summary(550)
        self.assertEqual((len(data.runs), data.deaths, data.seconds), (2, 1, 80))

    def test_a_shortened_journal_is_not_counted_twice(self):
        self.log.open(0)
        self.log.zone(10, 1, "MapA")
        self.log.line(20, ": Oni has been slain.")
        self.log.home(110)
        self.poll()
        before = self.summary(130)
        self.log.path.write_bytes(self.log.path.read_bytes().split(b"\n", 1)[1])
        self.poll()
        self.assertEqual(self.summary(130), before)
        self.log.line(120, ": Oni has been slain.")
        self.poll()
        self.assertEqual(self.summary(130).deaths, 2)

    def test_first_use_starts_at_the_last_launch(self):
        self.log.open(-5000)
        self.log.zone(-4000, 1, "MapOld")
        self.log.open(0)
        self.log.home(10)
        self.poll()
        self.assertEqual(len(self.store.rows("SELECT * FROM stays")), 1)

    def test_deaths_levels_and_party_members(self):
        self.log.open(0)
        self.log.zone(0, 100, "MapA")
        self.log.line(5, ": Friend has been slain.")
        self.log.line(6, ": Oni has been slain.")
        self.log.line(7, "@From Troll: Oni has been slain.")
        self.log.line(8, ": Oni (Titan) is now level 92")
        self.poll()
        self.assertEqual(self.summary(10).deaths, 1)
        self.assertEqual(self.level(1), 92)

    def test_do_not_disturb_is_noticed(self):
        muted, on = [], ': DND mode is now ON. Autoreply "This player has DND mode enabled."'
        for at, line in ((5, on), (15, None), (16, on), (20, ": DND mode is now OFF.")):
            self.log.line(at, line) if line else self.log.zone(at, 100, "MapA")
            self.poll()
            muted.append(self.tracker.state["dnd"])
        self.assertEqual(muted, [True, False, True, False])

    def test_game_in_french(self):
        self.log.open(0)
        self.log.zone(0, 100, "MapA")
        self.log.line(5, ": Ami vient de mourir.")
        self.log.line(6, ": Oni vient de mourir.")
        self.log.line(7, ": Oni (Maître d'armes) a atteint le niveau 92.")
        self.log.line(10, ": Le mode Absent (AFK) est désormais activé. Réponse automatique : «\u00a0Ce joueur est absent.\u00a0»")
        self.log.line(40, ": Le mode Absent (AFK) est désactivé.")
        self.poll()
        data = self.summary(50)
        self.assertEqual((data.deaths, data.seconds, data.afk), (1, 20, 30))
        character = self.store.row("SELECT level,title FROM people WHERE id=1")
        self.assertEqual((character["level"], game.base_class(character["title"])), (92, "Duelist"))

    def test_other_character_takes_what_follows_the_login(self):
        self.log.open(0)
        self.log.zone(0, 100, "MapA")
        self.log.login(50)
        self.log.zone(60, 101, "MapB")
        self.log.line(70, ": Alt (Witch) is now level 12")
        self.log.home(80)
        self.poll()
        self.assertEqual(self.tracker.state["character"], 2)
        self.assertEqual([len(self.summary(80, who).runs) for who in (1, 2)], [1, 1])

    def test_a_reading_taken_back_takes_its_level_with_it(self):
        self.log.open(0)
        self.log.line(5, ": Oni (Titan) is now level 40")
        self.log.login(50)
        self.log.zone(60, 100, "MapA")
        self.poll()
        self.read_xp(100, game.EXPERIENCE[93])  # le joueur jouait Alt
        self.assertEqual((self.level(1), self.level(2)), (94, None))
        self.tracker.play(2)
        self.assertEqual((self.level(1), self.level(2)), (40, 94))
        self.store.db.execute("DELETE FROM readings")
        self.assertIsNone(self.level(2))
        self.log.line(200, ": Oni (Titan) is now level 41")
        self.poll()
        self.assertEqual(self.level(1), 41)

    def test_a_map_entered_during_a_pause_follows_the_character(self):
        self.log.open(0)
        self.log.home(10)
        self.poll()
        self.tracker.pause(START + 20)
        self.log.zone(30, 100, "MapA")
        self.log.line(35, ": AFK mode is now ON. x")
        self.poll()
        self.tracker.play(2)
        self.tracker.pause(START + 40)
        self.log.home(70)
        self.poll()
        self.assertEqual([[run.seconds for run in self.summary(80, who).runs] for who in (1, 2)], [[], [30]])

    def test_choosing_a_character_out_of_game_moves_nothing(self):
        self.log.open(0)
        self.log.zone(0, 100, "MapA")
        self.log.line(50, "Closing game gracefully")
        self.poll()
        self.tracker.play(2)
        self.assertEqual([len(self.summary(80, who).runs) for who in (1, 2)], [1, 0])

    def test_chat_is_never_an_event(self):
        for text in ("Oni: Closing game now", "#Bob: AFK mode is now ON.", '$X: Generating level 1 area "MapZ" with'):
            event = gamelog.parse(f"2026/12/20 14:00:00 1 ab [INFO Client 7] {text}")
            self.assertEqual((event.kind, event.values), (None, ()))


class Calculations(Case):
    def five_maps(self):
        self.log.open(0)
        self.log.home(0)
        self.read_xp(30, 1_000_000)
        for i in range(5):
            self.log.zone(60 + i * 360, 100 + i, "MapA")
            self.log.home(360 + i * 360)
            self.read_xp(390 + i * 360, 1_000_000 + (i + 1) * 10_000)
        self.poll()

    def test_five_maps_with_xp(self):
        self.five_maps()
        data = self.summary(1830)
        self.assertEqual([run.xp for run in data.runs], [10_000] * 5)
        self.assertEqual((data.xp, data.xp_hour), (50_000, 100_000))
        # Niveau 22 à 1 249 629
        self.assertAlmostEqual(data.remaining, 199_629 / 100_000 * 3600)

    def test_missed_reading_keeps_the_total_but_not_the_split(self):
        self.five_maps()
        with self.store.db:
            self.store.db.execute("DELETE FROM readings WHERE total=1020000")
        data = self.summary(1830)
        self.assertEqual(data.xp, 50_000)
        self.assertEqual([run.xp for run in data.runs], [10_000, 10_000, None, None, 10_000])

    def test_death_penalty_is_a_loss(self):
        self.log.open(0)
        self.log.home(0)
        self.poll()
        self.read_xp(10, 500)
        self.read_xp(110, 400)
        data = self.summary(200)
        self.assertEqual((data.xp, data.remaining), (-100, None))

    def sessions_after(self, away, *left):
        """Nombre de sessions si le joueur revient après cette absence."""
        self.log.open(0)
        self.log.home(0)
        for line in left:
            self.log.line(600, line)
        self.poll()
        self.log.open(600 + away - 20)
        self.log.home(600 + away)
        self.poll()
        return len(stats.sessions(self.store, 1, START + 700 + away))

    def test_closing_the_game_ends_the_session_after_five_minutes(self):
        self.assertEqual(self.sessions_after(301, "Closing game gracefully"), 2)

    def test_a_short_closing_keeps_the_session(self):
        self.assertEqual(self.sessions_after(300, "Closing game gracefully"), 1)

    def test_a_crash_keeps_the_session_for_thirty_minutes(self):
        self.assertEqual(self.sessions_after(1700, "derniere ligne"), 1)

    def test_a_long_crash_ends_the_session(self):
        self.assertEqual(self.sessions_after(1900, "derniere ligne"), 2)

    def test_last_session_is_the_last_of_all(self):
        self.assertIsNone(stats.last_session(self.store, 2, START))
        for at in (0, 10000, 90000, 300000):
            self.log.zone(at, 200 + at, "MapA", "Map 1")
            self.log.home(at + 300)
            self.log.line(at + 400, "Closing game cleanly")
        self.poll()
        now = START + 300500
        self.assertEqual(stats.last_session(self.store, 1, now), stats.sessions(self.store, 1, now)[-1])

    def test_afk_before_a_short_closing_keeps_the_session(self):
        self.log.open(0)
        self.log.home(0)
        self.log.line(100, ': AFK mode is now ON. Autoreply "x"')
        self.log.line(900, "Closing game gracefully")
        self.poll()
        self.log.open(1000)
        self.log.home(1020)
        self.poll()
        self.assertEqual(len(stats.sessions(self.store, 1, START + 1100)), 1)

    def test_past_closings_are_found_again(self):
        self.log.open(0)
        self.log.login(1)
        self.log.home(0)
        self.log.line(600, "Closing game gracefully")
        self.log.open(1200)
        self.log.login(1201)
        self.log.home(1210)
        self.poll()
        with self.store.db:
            self.store.db.execute("DELETE FROM closes")
        self.import_history()
        self.assertEqual(len(self.store.rows("SELECT * FROM closes")), 1)

    def back_and_forth(self, other=None):
        """Une map quittée puis reprise, avec une autre entre les deux si elle est donnée."""
        self.log.open(0)
        self.log.home(0)
        self.log.zone(100, 100, "MapA")
        self.log.home(200)
        if other:
            self.log.zone(220, 101, other)
            self.log.home(280)
        self.log.zone(300, 100, "MapA")
        self.log.home(400)
        self.poll()

    def test_xp_of_each_return_from_the_same_map_adds_up(self):
        self.back_and_forth()
        for at, total in ((10, 500), (210, 700), (230, 700), (410, 1000)):
            self.read_xp(at, total)
        self.assertEqual([run.xp for run in self.summary(500).runs], [500])

    def test_xp_of_a_map_begun_before_the_first_reading_is_unknown(self):
        self.back_and_forth()
        for at, total in ((210, 700), (410, 1000)):
            self.read_xp(at, total)
        self.assertEqual([run.xp for run in self.summary(500).runs], [None])

    def test_xp_of_a_map_interrupted_by_another_is_unknown(self):
        self.back_and_forth("MapB")
        for at, total in ((10, 500), (210, 700), (410, 1000)):
            self.read_xp(at, total)
        self.assertEqual([run.xp for run in self.summary(500).runs], [None, None])

    def test_xp_read_before_closing_starts_the_next_session(self):
        self.log.open(0)
        self.log.zone(0, 100, "MapA")
        self.log.home(100)
        self.log.line(200, "Closing game gracefully")
        self.poll()
        self.log.open(800)
        self.log.home(810)
        self.log.zone(900, 101, "MapB")
        self.log.home(1000)
        self.poll()
        self.read_xp(110, 500)
        self.read_xp(1010, 900)
        before, after = stats.sessions(self.store, 1, START + 1100)
        self.assertEqual(self.summary(1100, start=before[0] - START, end=before[1] - START).xp, None)
        data = self.summary(1100, start=after[0] - START, end=1100)
        self.assertEqual((data.xp, data.xp_hour, data.runs[0].xp), (400, 400 * 3600 / 200, 400))

    def test_no_xp_rate_across_a_long_break(self):
        self.log.open(0)
        self.log.home(0)
        self.log.zone(60, 100, "MapA")
        self.log.line(100, "Closing game gracefully")
        self.poll()
        self.log.open(20000)
        self.log.home(20000)
        self.poll()
        self.read_xp(50, 500)
        self.read_xp(20050, 900)
        self.assertIsNone(self.summary(20100).xp)
        self.assertEqual(len(stats.sessions(self.store, 1, START + 20100)), 2)

    def test_sound_at_the_chosen_volume(self):
        def heard(width, frames, volume):
            with tempfile.TemporaryDirectory() as folder:
                path = Path(folder) / "son.wav"
                with wave.open(str(path), "wb") as file:
                    file.setparams((1, width, 8000, 0, "NONE", None))
                    file.writeframes(frames)
                with wave.open(io.BytesIO(sound.at_volume(path, volume))) as file:
                    return file.readframes(file.getnframes())
        two = lambda *values: b"".join(value.to_bytes(2, "little", signed=True) for value in values)
        self.assertEqual(heard(2, two(1000, -20000), 10), two(100, -2000))
        self.assertEqual(heard(3, b"\x07" + two(1000) + b"\x09" + two(-20000), 50), two(500, -10000))
        self.assertEqual(len(heard(2, bytes(2 * 8000 * 9), 100)), 2 * 8000 * sound.SECONDS)
        with self.assertRaises(ValueError):
            heard(1, b"abc", 50)

    def test_levels_reached_in_a_period(self):
        with self.store.db:
            for at, level in ((10, 8), (20, 9), (30, None), (500, 10)):
                self.store.db.execute("INSERT INTO marks(character,at,level) VALUES(1,?,?)", (START + at, level))
        found = [stats.reached(self.store, 1, START + a, START + b) for a, b in ((0, 100), (400, 600), (25, 100))]
        self.assertEqual(found, ["niveaux 8 à 9", "niveau 10", None])

    def test_map_across_midnight(self):
        self.log.open(0)
        self.log.zone(10 * 3600 - 60, 100, "MapA")
        self.log.home(10 * 3600 + 60)
        self.log.line(10 * 3600 + 90, "Closing game gracefully")
        self.poll()
        days = stats.days(self.store, 1, START + 11 * 3600)
        self.assertEqual([(seconds, maps) for _, _, seconds, maps in days], [(90, 0), (60, 1)])


class Loot(Case):
    def setUp(self):
        super().setUp()
        with self.store.db:
            self.exalted, self.chaos = (loot.add_item(self.store, icon) for icon in (b"a", b"b"))
        self.log.open(0)
        for i in range(2):
            self.log.zone(i * 200, 100 + i, "MapA", f"Map {i}")
            self.log.home(i * 200 + 100)
        self.poll()

    def haul(self, at, *piles, first=None):
        """Relevé de (objet, quantité). Sans case indiquée, chaque relevé montre un sac vidé puis rempli ailleurs."""
        first = at if first is None else first
        with self.store.db:
            return loot.record(self.store, 1, START + at, [(first + i, *pile) for i, pile in enumerate(piles)])

    def bag(self, at, *counts):
        """Relevé d'objets différents, rangés dans l'ordre des cases. 0 : la case est vide."""
        with self.store.db:
            piles = [(i, loot.found_item(self.store, f"Objet {i}", b"o"), n) for i, n in enumerate(counts) if n != 0]
            return loot.record(self.store, 1, START + at, piles)

    def back_to_the_map(self):
        self.log.zone(400, 101, "MapA", "Map 1")
        self.log.home(450)
        self.poll()

    @staticmethod
    def counts(piles):
        return {pile.item: pile.count for pile in piles}

    def test_each_reading_goes_to_the_map_just_played(self):
        self.haul(110, (self.exalted, 3), (self.exalted, 2))
        self.haul(310, (self.exalted, 1), (self.chaos, 4))
        data = self.summary(400)
        self.assertEqual(self.counts(data.loot), {self.exalted: 6, self.chaos: 4})
        self.assertEqual([self.counts(run.loot) for run in data.runs],
                         [{self.exalted: 1, self.chaos: 4}, {self.exalted: 5}])

    def test_only_the_first_reading_after_a_map_is_loot(self):
        self.haul(110, (self.exalted, 3), (self.chaos, 2))
        self.haul(120, (self.exalted, 40))  # vente
        data = self.summary(400)
        self.assertEqual(self.counts(data.loot), {self.exalted: 3, self.chaos: 2})
        self.assertEqual(data.loot_seconds, 110)

    def test_what_was_sold_is_not_loot_of_the_next_map(self):
        self.bag(110, 3)
        self.bag(120, 0, 40)
        self.bag(310, 0, 40, 2)
        self.assertEqual([[pile.count for pile in run.loot] for run in self.summary(400).runs], [[2], [3]])

    def test_what_was_sold_long_after_the_map_is_not_loot_of_the_next_one(self):
        self.bag(310, 3)
        self.bag(300 + 3600, 0, 40)
        self.log.zone(4000, 110, "MapB", "Map 2")
        self.log.home(4100)
        self.poll()
        self.bag(4110, 0, 40, 2)
        self.assertEqual([[pile.count for pile in run.loot] for run in self.summary(4200).runs], [[2], [3], []])

    def test_each_return_from_the_same_map_adds_up(self):
        self.bag(310, 3)
        self.bag(320, 0, 40)  # sac vidé, puis vente
        self.back_to_the_map()
        self.bag(460, 0, 40, 5)
        self.bag(470, 0, 90, 5)
        after, before = self.summary(500).runs
        self.assertEqual(([pile.count for pile in after.loot], before.loot), ([5, 3], []))

    def test_a_sale_after_an_empty_bag_is_not_loot(self):
        self.bag(110)
        self.bag(120, 40)
        data = self.summary(400)
        self.assertEqual((data.loot, data.loot_seconds), ([], 110))

    def test_a_reading_in_the_map_does_not_replace_the_one_after_it(self):
        self.bag(50, 3)
        self.bag(110, 3, 2)
        self.bag(120, 3, 2, 40)
        self.assertEqual([pile.count for pile in self.summary(400).loot], [3, 2])

    def test_a_reading_just_after_going_back_belongs_to_the_last_exit(self):
        self.log.zone(400, 101, "MapA", "Map 1")
        self.log.home(500)
        self.poll()
        at = reminder.moment(self.store, 1, START + 420) - START
        self.assertEqual(at, 399.5)
        self.bag(at, 3)
        self.bag(510, 3, 2)
        self.assertEqual([pile.count for pile in self.summary(600).loot], [3, 2])

    def test_a_second_reading_completes_only_what_was_unreadable(self):
        self.bag(110, None, 2)
        self.bag(120, 7, 2, 40)
        self.assertEqual([pile.count for pile in self.summary(400).loot], [7, 2])

    def test_loot_time_runs_between_readings(self):
        self.haul(110, (self.exalted, 3))
        self.haul(310, (self.exalted, 1))
        self.assertEqual(self.summary(400).loot_seconds, 310)  # entrée dans la première map à 0

    def test_a_map_without_reading_takes_no_loot_time(self):
        self.haul(310, (self.exalted, 1))
        self.assertEqual(self.summary(400).loot_seconds, 110)
        self.log.zone(400, 110, "MapB", "Map 2")
        self.log.home(500)
        self.log.zone(600, 111, "MapC", "Map 3")
        self.log.home(700)
        self.poll()
        self.haul(720, (self.exalted, 1))
        self.assertEqual(self.summary(800).loot_seconds, 110 + 120)

    def test_a_break_takes_no_loot_time(self):
        self.haul(110, (self.exalted, 3))
        self.haul(310, (self.exalted, 3))
        self.log.line(350, "Closing game gracefully")
        self.log.open(20000)
        self.log.zone(20050, 120, "MapB", "Map 2")
        self.log.home(20150)
        self.poll()
        self.haul(20160, (self.exalted, 1))
        self.assertEqual(self.summary(20200).loot_seconds, 310 + 110)

    def test_loot_read_after_a_long_afk_in_the_map(self):
        self.log.zone(400, 110, "MapB", "Map 2")
        self.log.line(450, ": AFK mode is now ON. Autoreply")
        self.poll()
        self.haul(4000, (self.exalted, 1))
        self.assertEqual(self.summary(4100).loot_seconds, 3600)

    def test_loot_read_after_the_game_repeats_a_long_afk(self):
        self.log.zone(400, 110, "MapB", "Map 2")
        self.log.line(450, ": AFK mode is now ON. Autoreply")
        self.log.line(4000, ": AFK mode is now ON. Autoreply")
        self.poll()
        self.haul(4100, (self.exalted, 1))
        self.assertEqual(self.summary(4200).loot_seconds, 3700)

    def test_loot_of_a_map_left_at_once(self):
        self.log.zone(400, 110, "MapB", "Map 2")
        self.log.zone(401, 111, "MapC", "Map 3")
        self.poll()
        self.haul(reminder.moment(self.store, 1, START + 410) - START, (self.exalted, 1))
        self.assertGreater(self.summary(500).loot_seconds, 0)

    def test_returning_to_the_same_map_keeps_the_time(self):
        self.haul(110, (self.exalted, 3))
        self.log.zone(400, 101, "MapA", "Map 1")
        self.log.home(450)
        self.poll()
        self.haul(460, (self.exalted, 1))
        self.assertEqual(self.summary(500).loot_seconds, 460)

    def test_a_bag_not_emptied_counts_once(self):
        self.bag(310, 3)
        self.back_to_the_map()
        self.bag(460, 3, 2)
        data = self.summary(500)
        self.assertEqual([pile.count for pile in data.loot], [3, 2])
        self.assertEqual([len(run.loot) for run in data.runs], [2, 0])

    def test_putting_away_a_part_of_the_bag_counts_nothing_twice(self):
        divine, vaal = self.exalted, self.chaos
        self.haul(110, (divine, 10), (vaal, 7), first=0)
        self.haul(310, (divine, 10), (vaal, 7), (divine, 10), first=0)
        self.back_to_the_map()
        self.haul(460, (divine, 10), (vaal, 7), (divine, 5), first=0)
        self.assertEqual(self.counts(self.summary(500).loot), {divine: 20, vaal: 7})

    def test_a_pile_put_away_then_found_again_is_new(self):
        self.bag(310, 3, 2, 7)
        self.back_to_the_map()
        with self.store.db:
            first, second, third = (loot.found_item(self.store, f"Objet {i}", b"o") for i in range(3))
        self.haul(460, (first, 3), (third, 4), first=0)
        self.assertEqual(self.counts(self.summary(500).loot), {first: 3, second: 2, third: 11})

    def test_an_emptied_bag_adds_up(self):
        self.haul(310, (self.exalted, 3), (self.chaos, 2))
        self.back_to_the_map()
        self.haul(460, (self.exalted, 4))
        self.assertEqual(self.counts(self.summary(500).loot), {self.exalted: 7, self.chaos: 2})

    def test_one_common_pile_in_the_same_place_does_not_prove_the_bag_was_kept(self):
        self.bag(110, 5, 1, 1, 1, 0, 0, 0)
        self.bag(310, 4, 0, 0, 0, 2, 2, 2)
        self.assertEqual([pile.count for pile in self.summary(400).loot], [9, 2, 2, 2, 1, 1, 1])

    def test_a_bag_kept_for_the_next_map_leaves_only_what_is_new(self):
        self.bag(110, 1, 2, 3, 4, 5)
        self.bag(310, 1, 2, 3, 4, 9, 7)
        after, before = self.summary(400).runs
        self.assertEqual([pile.count for pile in before.loot], [5, 4, 3, 2, 1])
        self.assertEqual([pile.count for pile in after.loot], [7, 4])
        # Même résultat pour une période qui commence après le premier relevé
        self.assertEqual([pile.count for pile in self.summary(400, start=150).loot], [7, 4])

    def test_an_unread_quantity_does_not_hide_a_kept_bag(self):
        self.bag(110, 1, 2, 3, 4, 5)
        self.bag(310, 1, 2, 3, None, 5)
        data = self.summary(400)
        self.assertEqual([pile.count for pile in data.loot], [None, 5, 4, 3, 2, 1])
        with self.store.db:
            loot.complete(self.store, data.loot[0].id, 6)
        self.assertEqual([pile.count for pile in self.summary(400).loot], [6, 5, 3, 2, 1])

    def due(self, at):
        self.poll()
        ended = reminder.pending(self.store, self.tracker.state, START + at)
        return ended if ended and reminder.forgotten(self.store, 1, ended) else None

    def press(self, at, *what):
        """Appui qui lit ceci. Renvoie ce qui manque encore."""
        state = self.tracker.state
        ended = reminder.pending(self.store, state, START + at)
        self.seen = reminder.add(getattr(self, "seen", None), ended, state["run"], START + at, set(what))
        return self.missing(at)

    def missing(self, at):
        self.poll()
        state = self.tracker.state
        return reminder.missing(self.store, 1, self.seen, reminder.pending(self.store, state, START + at), state["run"], START + at)

    def test_two_presses_complete_each_other(self):
        self.assertEqual(self.press(310, "loot"), "xp")
        self.assertIsNone(self.press(320, "xp"))
        self.assertIsNone(self.press(330, "loot"))
        self.back_to_the_map()  # nouvelle sortie : tout est à relire
        self.assertEqual(self.press(460, "xp"), "loot")
        self.assertIsNone(self.press(470, "loot"))

    def test_loot_is_not_expected_without_a_map_just_played(self):
        self.assertIsNone(self.press(5000, "xp"))
        self.assertEqual(self.press(5010, "loot"), "xp")
        self.assertIsNone(self.missing(5050))

    def test_entering_a_map_clears_what_was_missing(self):
        for start, instance, area in (400, 101, "MapA"), (600, 110, "MapB"):  # la même map, puis une nouvelle
            self.poll()
            self.assertEqual(self.press(start - 20, "xp"), "loot")
            self.assertEqual(self.press(start - 10), "loot")
            self.log.zone(start, instance, area)
            self.assertIsNone(self.missing(start + 1))
            self.assertEqual(self.press(start + 5, "loot"), "xp")  # un appui fait dans la map dit encore ce qu'il a raté
            self.log.home(start + 100)
            self.assertIsNone(self.missing(start + 101))

    def test_entering_a_map_clears_a_press_made_before_any_map(self):
        self.poll()
        self.assertEqual(self.press(5000, "loot"), "xp")
        self.log.zone(5005, 110, "MapB")
        self.assertIsNone(self.missing(5006))

    def test_leaving_a_map_without_reading_is_reminded(self):
        self.assertEqual(self.due(310), START + 300)
        self.assertIsNone(self.due(300 + 1801))
        self.haul(320, (self.exalted, 1))  # l'XP manque encore
        self.assertIsNotNone(self.due(330))

    def test_loot_is_enough_at_level_100(self):
        with self.store.db:
            self.store.db.execute("INSERT INTO marks(character,at,level) VALUES(1,?,100)", (START + 290,))
        self.haul(320, (self.exalted, 1))
        self.assertIsNone(self.due(330))

    def test_xp_ends_the_reminder(self):
        self.read_xp(320, 500)
        self.assertIsNone(self.due(330))

    def test_going_back_to_the_same_map_ends_the_reminder(self):
        self.log.zone(400, 101, "MapA", "Map 1")
        self.assertIsNone(self.due(410))
        self.log.home(450)
        self.assertEqual(self.due(460), START + 450)

    def test_a_new_map_ends_the_reminder_but_leaves_one_minute(self):
        self.log.zone(400, 110, "MapB", "Map 2")
        self.assertIsNone(self.due(401))
        self.assertEqual(reminder.moment(self.store, 1, START + 420), START + 399.5)
        self.assertEqual(reminder.moment(self.store, 1, START + 461), START + 461)
        self.haul(399, (self.exalted, 2))
        self.read_xp(399, 500)
        self.assertEqual([len(run.loot) for run in self.summary(500).runs], [0, 1, 0])

    def test_no_reminder_out_of_game_or_paused(self):
        self.poll()
        self.tracker.pause(START + 310)
        self.assertIsNone(self.due(320))
        self.tracker.pause(START + 330)
        self.assertIsNotNone(self.due(340))
        self.log.line(350, "Closing game gracefully")
        self.assertIsNone(self.due(360))

    def test_unread_quantity_waits_for_the_player(self):
        self.haul(110, (self.exalted, 3), (self.chaos, None))
        data = self.summary(400)
        self.assertEqual(data.loot[0][::3], (self.chaos, None))
        with self.store.db:
            loot.complete(self.store, data.loot[0].id, 7)
        self.assertEqual(self.counts(self.summary(400).loot), {self.exalted: 3, self.chaos: 7})

    def test_inventory_before_the_first_map_is_not_loot(self):
        with self.store.db:
            self.store.db.execute("DELETE FROM stays")
        self.haul(310, (self.exalted, 3))
        self.assertEqual(self.summary(400).loot, [])

    def test_two_icons_with_one_name_are_one_item(self):
        self.haul(110, (self.exalted, 3), (self.chaos, 2))
        self.assertEqual([pile.name for pile in self.summary(400).loot], [None, None])
        with self.store.db:
            for item in (self.exalted, self.chaos):
                loot.rename(self.store, item, "Exalted Orb")
        self.assertEqual([(pile.name, pile.count) for pile in self.summary(400).loot], [("Exalted Orb", 5)])

    def test_names_are_found_from_a_few_letters(self):
        self.assertIn("Greater Exalted Orb", loot.names(self.store, "great exal"))

    def test_a_name_corrected_by_the_player_stays(self):
        with self.store.db:
            item = loot.found_item(self.store, "Exalted Orb", b"c")
            loot.rename(self.store, item, "Mon nom")
            self.assertEqual(loot.found_item(self.store, "Exalted Orb", b"d"), item)
            self.assertNotEqual(loot.found_item(self.store, "Chaos Orb", b"d"), item)
        self.assertEqual(self.store.row("SELECT name FROM items WHERE id=?", item)["name"], "Mon nom")

    def test_versions_sharing_an_icon_need_their_numeral(self):
        chaos = {"Chaos Orb", "Greater Chaos Orb", "Perfect Chaos Orb"}
        self.assertEqual([names.choose(chaos, bars) for bars in range(4)],
                         ["Chaos Orb", None, "Greater Chaos Orb", "Perfect Chaos Orb"])
        self.assertIsNone(names.choose({"Rune A", "Rune BB"}, 0))

    def test_numeral_is_only_for_versions_sharing_an_icon(self):
        self.assertEqual([names.numeral(name) for name in
                          ("Chaos Orb", "Greater Chaos Orb", "Perfect Chaos Orb", "Greater Jeweller's Orb")],
                         ["", "II", "III", ""])

    def test_worth_leaves_out_what_has_no_price(self):
        chaos, other, unread = (loot.Pile(1, name, b"", count) for name, count in
                                (("Chaos Orb", 3), ("Objet sans prix", 2), ("Chaos Orb", None)))
        self.assertEqual(prices.worth([chaos, other, unread]), (3, 2))

    def test_loot_is_shown_in_both_currencies(self):
        divine = prices.current().chaos["Divine Orb"]
        self.assertEqual(prices.show(divine * 10), f"{prices.amount(divine * 10, 'chaos')} / 10 div")
        self.assertEqual(prices.show(divine / 1000), "0,02 chaos / < 0,01 div")
        self.assertEqual(prices.show(0), "0 chaos / 0 div")

    def test_a_gap_is_shown_in_chaos_below_one_divine(self):
        divine = prices.current().chaos["Divine Orb"]
        self.assertEqual([prices.gap(chaos) for chaos in (7, -1.4, 0, -2 * divine)], ["+7 c", "−1,4 c", "0 c", "−2 div"])

    def test_the_whole_pile_decides_whether_it_is_precious(self):
        few, many, unread, other = (loot.Pile(1, name, b"", count) for name, count in
                                    (("Chaos Orb", 3), ("Chaos Orb", 12), ("Divine Orb", None), ("Objet sans prix", 50)))
        self.assertEqual(prices.precious([few, unread, many, other], 10), [many])
        self.assertEqual(prices.precious([few, many], 1), [many, few])

    def test_prices_without_a_divine_are_refused(self):
        self.assertEqual(prices.parse("5\tLigue\nDivine Orb\t20\n"), [(5, "Ligue", {"Divine Orb": 20})])
        with self.assertRaises(KeyError):
            prices.parse("5\tLigue\nChaos Orb\t1\n")

    def test_prices_follow_the_chosen_league(self):
        text = "\n".join(f"5\t{league}\nDivine Orb\t20\n" for league in ("Neuve", "HC Neuve", "Standard"))
        self.addCleanup(prices.choose, None)
        with mock.patch.object(prices, "leagues", lambda: prices.parse(text)):
            for chosen, used in ((None, "Neuve"), ("Standard", "Standard"), ("HC Neuve", "HC Neuve"),
                                 ("Finie", "Neuve"), ("HC Finie", "HC Neuve"), ("Hardcore", "HC Neuve")):
                prices.choose(chosen)
                self.assertEqual(prices.current().league, used)
            self.assertEqual(prices.running(), ["Neuve", "HC Neuve", "Standard", "Hardcore"])
        self.assertEqual([prices.label(league) for league in ("Neuve", "HC Neuve", "Standard", "Hardcore")],
                         ["Neuve, softcore", "Neuve, hardcore", "Standard, softcore", "Standard, hardcore"])

    def test_loot_rates_wait_for_five_minutes(self):
        self.haul(110, (self.exalted, 3))
        self.assertEqual(stats.loot_rates(self.summary(120), 2), (None, 2))
        self.haul(310, (self.exalted, 1))
        self.assertEqual(stats.loot_rates(self.summary(400), 2), (2 * 3600 / 310, 1))

    def test_loot_without_a_price_is_counted_by_kind(self):
        piles = [loot.Pile(1, name, b"", count) for name, count in
                 (("Breach Tablet", 2), ("Temple Tablet", 1), ("Djinn Barya", 3), ("Chaos Orb", 9), (None, 4), ("Abyss Tablet", None),
                  ("Waystone (Tier 14)", 2), ("Waystone (Tier 15)", 5))]
        self.assertEqual(loot.counted(piles), {"Tablets": 3, "Trials": 3, "Wombgifts": 0, "Waystones": 7, "T15+": 5})
        listed = [loot.Pile(1, name, b"", 1) for name, _ in names.catalog()]
        self.assertEqual(loot.counted(listed), {"Tablets": 17, "Trials": 2, "Wombgifts": 5, "Waystones": 16, "T15+": 2})

    def test_loot_of_a_map_begun_before_the_period_has_no_rate(self):
        self.log.line(350, "Closing game gracefully")
        self.log.open(1000)
        self.log.zone(1010, 101, "MapA", "Map 1")
        self.log.home(1015)
        self.poll()
        for at, seconds in ((1040, 30), (1400, 390)):
            haul = self.haul(at, (self.exalted, 1))
            data = self.summary(at, start=1000)
            self.assertEqual((data.runs, self.counts(data.loot), data.loot_seconds), ([], {self.exalted: 1}, seconds))
            self.assertEqual(stats.loot_rates(data, 2), (None, None))
            with self.store.db:
                loot.delete(self.store, haul)

    def test_deleted_loot_leaves_the_map(self):
        self.haul(110, (self.exalted, 3))
        with self.store.db:
            for haul in self.summary(400).hauls:
                loot.delete(self.store, haul.id)
        data = self.summary(400)
        self.assertEqual((data.loot, data.hauls), ([], []))
        self.assertTrue(data.runs)

    def test_dropped_loot_does_not_go_to_the_next_map(self):
        self.bag(110, 10)
        self.bag(310, 17)
        late, early = self.summary(400).runs
        self.assertEqual((self.counts(late.loot), self.counts(early.loot)), ({1 + self.chaos: 7}, {1 + self.chaos: 10}))
        with self.store.db:
            for haul in self.summary(400).hauls:
                if haul.run == early.id:
                    loot.drop(self.store, haul.id)
        late, early = self.summary(400).runs
        self.assertEqual((self.counts(late.loot), early.loot), ({1 + self.chaos: 7}, []))

    def test_a_base_from_before_dropped_loot_keeps_its_loot(self):
        self.bag(110, 10)
        self.store.db.execute("ALTER TABLE hauls DROP COLUMN dropped")
        self.store.db.close()
        self.store = Store(self.folder / "test.db")
        self.assertEqual([pile.count for pile in self.summary(190).loot], [10])

    def test_after_dropped_loot_a_new_reading_counts(self):
        haul = self.bag(110, 10)
        with self.store.db:
            loot.drop(self.store, haul)
        self.bag(120, 12)
        self.assertEqual([pile.count for pile in self.summary(190).loot], [12])

    def test_loot_follows_and_leaves_with_its_character(self):
        self.haul(110, (self.exalted, 3))
        self.tracker.play(2)
        self.assertEqual(self.counts(self.summary(400, 2).loot), {self.exalted: 3})
        self.tracker.forget(2)
        self.assertEqual(len(self.store.rows("SELECT * FROM piles") + self.store.rows("SELECT * FROM hauls")), 0)


class Currency(unittest.TestCase):
    """Relevés inventés de deux currency, à 1 et 20 chaos."""

    def setUp(self):
        self.store = Store(":memory:")
        self.addCleanup(self.store.db.close)
        self.value, self.league, self.worth = 1, "Ligue", {}  # valeur du Chaos Orb, ligue des prix, autres valeurs
        source = lambda: [prices.Prices(0, self.league, {"Divine Orb": 20, "Chaos Orb": self.value} | self.worth)]
        patch = mock.patch.object(prices, "leagues", source)
        patch.start()
        self.addCleanup(patch.stop)

    def take(self, at, divine, chaos, *bag, league="Ligue"):
        return currency.record(self.store, league, at, {"Divine Orb": divine, "Chaos Orb": chaos}, bag)

    def profit(self, start=0):
        return currency.profit(currency.history(self.store, "Ligue"), start)

    def test_moving_a_pile_to_the_stash_changes_nothing(self):
        self.take(1, 5, 40, ("Chaos Orb", 20), ("Chaos Orb", 10), (None, 7), ("Autre", 3))
        self.take(2, 5, 70)
        stocks = currency.history(self.store, "Ligue")
        self.assertEqual((self.profit(), currency.moves(stocks, 0)), (0, []))
        self.assertEqual(currency.rows(stocks, 0), [("Divine Orb", 5, 0, 0, True, 100), ("Chaos Orb", 70, 0, 0, True, 70)])

    def test_profit_joins_loot_spending_and_prices_and_adds_up_between_periods(self):
        self.take(1, 5, 40)
        self.assertIsNone(self.profit())
        self.take(2, 2, 60)
        self.assertEqual(self.profit(), -2)
        self.value = 2
        self.take(3, 2, 60)
        self.assertEqual((self.profit(3), self.profit()), (3, 1))
        self.assertIsNone(self.profit(4))
        (stock, gaps), = currency.moves(currency.history(self.store, "Ligue"), 0)
        self.assertEqual((stock.at, gaps), (2, {"Divine Orb": -3, "Chaos Orb": 20}))

    def test_prices_of_another_league_are_not_a_profit(self):
        self.take(1, 5, 40)
        self.value, self.league = 2, "Standard"
        self.take(2, 5, 50)
        self.assertEqual(self.profit(), 1)  # 10 Chaos Orbs, aux prix de Standard
        self.value = 4
        self.take(3, 5, 50)
        self.assertEqual(self.profit(), 6)

    def test_readings_follow_the_last_character_whose_league_is_corrected(self):
        for name in ("Oni", "Alt"):
            self.store.db.execute("INSERT INTO characters(name,league) VALUES(?,'1.0')", (name,))
        self.take(1, 5, 40, league="1.0")
        self.store.db.execute("INSERT INTO golds(league,at,count) VALUES('1.0',1,700)")
        for name, seen in (("Oni", 0), ("Alt", 1)):
            self.store.db.execute("UPDATE characters SET league='Ligue' WHERE name=?", (name,))
            currency.follow(self.store, "1.0", "Ligue")
            self.assertEqual((len(currency.history(self.store, "Ligue")), len(currency.gold(self.store, "Ligue"))), (seen, seen))
        self.take(2, 6, 40)
        self.assertEqual(self.profit(), 1)

    def test_readings_do_not_mix_with_those_of_another_league(self):
        self.take(1, 5, 40, league="1.0")
        self.take(2, 9, 40)
        self.store.db.execute("INSERT INTO golds(league,at,count) VALUES('1.0',1,700)")
        currency.follow(self.store, "1.0", "Ligue")
        self.assertEqual([len(currency.history(self.store, league)) for league in ("1.0", "Ligue")], [1, 1])
        self.assertEqual(len(currency.gold(self.store, "Ligue")), 1)  # aucun relevé d'or n'y était : il suit

    def test_readings_follow_the_character_to_their_league(self):
        with self.store.db:
            for name, league in (("Oni", "Ligue"), ("Alt", "HC Ligue")):
                self.store.db.execute("INSERT INTO characters(name,league) VALUES(?,?)", (name, league))
        self.take(1, 5, 40)
        self.take(2, 9, 0, league="HC Ligue")
        self.take(11, 9, None)
        last = self.take(12, 9, 60)
        self.store.db.execute("INSERT INTO golds(league,at,count) VALUES('Ligue',12,700)")
        Tracker(self.store, dict(character=1, login=10, zone=dict(kind="hideout", name="H", level=1))).play(2)
        (mine,), theirs = (currency.history(self.store, league) for league in ("Ligue", "HC Ligue"))
        self.assertEqual((mine.at, theirs[-1].id), (1, last))
        self.assertEqual([(stock.at, stock.gain) for stock in theirs], [(2, None), (11, 0), (12, 3)])
        self.assertEqual(currency.states(theirs)[-1], {"Divine Orb": (9, 0), "Chaos Orb": (60, 0)})
        self.assertEqual((currency.gold(self.store, "Ligue"), currency.gold(self.store, "HC Ligue")), ([], [(12, 700)]))

    def test_an_unread_quantity_keeps_the_last_one(self):
        self.take(1, 5, 40)
        self.take(2, None, 40, ("Chaos Orb", None))
        stocks = currency.history(self.store, "Ligue")
        self.assertEqual((self.profit(), currency.rows(stocks, 0)),
                         (0, [("Divine Orb", 5, 0, 0, False, 100), ("Chaos Orb", 40, 0, 0, False, 40)]))
        self.take(3, 5, 40)
        self.assertTrue(all(row[4] for row in currency.rows(currency.history(self.store, "Ligue"), 0)))

    def test_a_quantity_read_for_the_first_time_is_not_a_profit(self):
        self.take(1, None, 40)
        self.take(2, 5, 50)
        self.take(3, 6, 50)
        self.assertEqual((self.profit(3), self.profit()), (1, 1.5))

    def loose(self, at, *free, bag=(), chaos=40):
        """Relevé où les cases libres sont lues. Une Vermilion Gold vaut 10 chaos."""
        self.worth["Vermilion Gold"] = 10
        return currency.record(self.store, "Ligue", at, {"Divine Orb": 5, "Chaos Orb": chaos}, bag, [*free])

    def test_what_was_already_in_the_free_slots_is_not_a_profit(self):
        self.take(1, 5, 40)
        self.loose(2, ("Vermilion Gold", 2), ("Chaos Orb", 20))
        self.assertEqual(self.profit(), 0)
        self.assertEqual(currency.rows(currency.history(self.store, "Ligue"), 2)[2], ("Vermilion Gold", 2, 0, 0, True, 20))
        self.loose(3, ("Vermilion Gold", 4), ("Chaos Orb", 40))
        self.assertEqual(self.profit(), 2)

    def test_what_arrives_in_the_free_slots_is_a_profit_until_it_is_spent(self):
        self.loose(1)
        self.loose(2, ("Vermilion Gold", 2))
        self.assertEqual(self.profit(), 1)
        self.assertEqual([gaps for _, gaps in currency.moves(currency.history(self.store, "Ligue"), 0)], [{"Vermilion Gold": 2}])
        self.loose(3, bag=[("Vermilion Gold", 2)])  # repris pour le vendre
        self.assertEqual(self.profit(), 1)
        self.loose(4, chaos=70)
        self.assertEqual(self.profit(), 1.5)
        self.loose(5, bag=[("Vermilion Gold", 2)], chaos=70)  # plus dans les cases libres : le sac seul ne compte pas
        self.assertEqual(self.profit(), 1.5)

    def test_an_unknown_pile_may_be_the_one_that_is_missing(self):
        self.loose(1, ("Vermilion Gold", 2))
        self.loose(2, ("", None))
        stocks = currency.history(self.store, "Ligue")
        self.assertEqual((self.profit(), currency.rows(stocks, 0)[2]), (0, ("Vermilion Gold", 2, 0, 0, False, 20)))
        self.loose(3, ("Vermilion Gold", 2), ("Crimson Iron", 1))  # lui aussi était peut-être la pile inconnue
        self.assertEqual((self.profit(), currency.moves(currency.history(self.store, "Ligue"), 0)), (0, []))

    def test_chart_starts_from_the_reading_before_the_period(self):
        for at, chaos in ((1, 10), (2, 20), (3, 20), (4, 5)):
            self.take(at, 0, chaos)
        stocks = currency.history(self.store, "Ligue")
        self.assertEqual(currency.course(stocks, "Chaos Orb", 3), [(2, 20), (3, 20), (4, 5)])
        self.assertEqual(currency.course(stocks, "", 4), [(3, 1), (4, .25)])

    def test_leagues_stay_apart_and_a_reading_can_be_deleted(self):
        self.take(1, 5, 40)
        last = self.take(2, 9, 40)
        self.take(3, 1, 1, league="HC Ligue")
        currency.delete(self.store, last)
        stocks = currency.history(self.store, "Ligue")
        self.assertEqual(([stock.at for stock in stocks], currency.states(stocks)[-1]),
                         ([1], {"Divine Orb": (5, 0), "Chaos Orb": (40, 0)}))


class History(Case):
    def past(self):
        """Quatre connexions : Oni nommé, inconnue, Oni nommé, inconnue, puis Alt."""
        for day, signal in enumerate((": Oni (Monk) is now level 8", None, ": Oni (Invoker) is now level 9", None,
                                      ": Alt (Witch) is now level 3")):
            at = day * 5000
            self.log.open(at)
            self.log.login(at)
            self.log.zone(at, 100 + day, "MapA", level=5)
            if signal:
                self.log.line(at + 50, signal)
            self.log.home(at + 100)
            self.log.line(at + 160, "Closing game gracefully")
        self.log.open(26000)  # lancement en cours

    def test_logins_go_to_the_named_character_and_doubt_is_left_out(self):
        self.past()
        self.assertEqual(self.import_history(), 160)
        self.assertEqual([len(self.summary(90000, who).runs) for who in (1, 2)], [3, 1])
        self.assertEqual(self.summary(90000).seconds, 3 * 160)
        row = self.store.row("SELECT level,title FROM people WHERE id=1")
        self.assertEqual((row["level"], game.base_class(row["title"])), (9, "Monk"))
        self.assertEqual([(level, seconds) for level, _, seconds in stats.levels(self.store, 1, START + 90000)],
                         [(9, 110 + 160 + 50), (8, None)])

    def test_zone_levels_tell_who_was_playing(self):
        """Une map entre deux connexions d'un petit personnage revient au personnage de haut niveau."""
        for i, (level, zone, signal) in enumerate(((80, "MapA", ": Oni (Lich) is now level {}"),
                                                   (2, "G1_2", ": Alt (Witch) is now level {}"),
                                                   (81, "MapB", None),
                                                   (4, "G1_4", ": Alt (Witch) is now level 1{}"))):
            at = i * 5000
            self.log.open(at)
            self.log.login(at)
            self.log.zone(at + 60, 100 + i, zone, level=level)
            for step in range(3 if signal else 0):
                self.log.line(at + 70 + step, signal.format(90 + step if level == 80 else 2 + step))
            self.log.line(at + 100, "Closing game gracefully")
        self.log.open(26000)
        self.assertEqual(self.import_history(), 0)
        self.assertEqual([[run.name for run in self.summary(90000, who).runs] for who in (1, 2)], [["B", "A"], []])

    def test_importing_twice_or_after_live_tracking_adds_nothing(self):
        self.past()
        self.poll()
        self.log.home(26010)
        self.log.open(27000)
        self.poll()  # la connexion à 26000 est déjà suivie en direct
        self.import_history()
        before = [tuple(row) for row in self.store.rows("SELECT * FROM stays")]
        self.import_history()
        self.assertEqual([tuple(row) for row in self.store.rows("SELECT * FROM stays")], before)
        self.assertEqual(len(self.summary(90000, 2).runs), 1)
        self.assertEqual(len([row for row in before if row[5] >= START + 26000]), 1)

    def test_deleted_character_can_come_back_from_the_log(self):
        self.past()
        self.import_history()
        self.tracker.forget(2)
        self.assertEqual(len(self.store.rows("SELECT * FROM stays WHERE character=2")), 0)
        with self.store.db:
            self.store.db.execute("INSERT INTO characters(id,name,league) VALUES(2,'Alt','Test')")
        self.import_history()
        self.assertEqual([len(self.summary(90000, who).runs) for who in (1, 2)], [3, 1])

    def test_after_deleting_the_played_character_the_next_one_gets_the_current_login(self):
        self.log.open(0)
        self.log.zone(0, 100, "MapA")
        self.poll()
        self.tracker.forget(1)
        self.log.home(50)
        self.poll()
        self.assertEqual(self.store.rows("SELECT * FROM stays"), [])
        self.tracker.play(2)
        self.poll()
        data = self.summary(100, 2)
        self.assertEqual((data.kinds["map"], data.kinds["hideout"]), (50, 50))


class Proposing(Case):
    def test_names_seen_in_the_log_are_offered_until_added_or_dismissed(self):
        self.assertEqual(history.proposed(self.store), [])
        with self.store.db:
            self.store.set("found", [["Oni", "Lich", 90], ["Neuf", "Titan", 12], ["Copain", "Monk", 80]])
        self.assertEqual([name for name, *_ in history.proposed(self.store)], ["Neuf", "Copain"])
        history.dismiss(self.store, "Copain")
        self.assertEqual([name for name, *_ in history.proposed(self.store)], ["Neuf"])


class Noting(Case):
    """Un relevé rempli à la main, comme le ferait une autre source que l'écran : des noms et des quantités."""

    def setUp(self):
        super().setUp()
        self.log.open(0)
        self.log.zone(10, 1, "MapA")
        self.log.home(200)
        self.poll()

    def pile(self, slot, count, name=None, item=None):
        return inventory.Pile(slot, b"", count, name, item)

    def record(self, at, **values):
        return reading.record(self.store, 1, reading.Reading(START + at, **values))

    def kept(self):
        """Lignes de chaque table."""
        return {table: len(self.store.rows(f"SELECT * FROM {table}")) for table in
                ("readings", "hauls", "piles", "stocks", "holdings", "golds")}

    def test_names_and_counts_are_enough(self):
        before = self.kept()
        noted = self.record(210, total=5000, gold=7, stash={"Chaos Orb": 120, "Divine Orb": None},
                            piles=[self.pile(0, 3, "Divine Orb"), self.pile(1, 20, "Chaos Orb")])
        self.assertEqual((noted.read, noted.problems), (["XP 5 000", "loot : 2 piles", "currency"], []))
        self.assertEqual(self.level(1), 4)
        self.assertEqual([(pile.name, pile.count) for pile in self.summary(300).loot], [("Chaos Orb", 20), ("Divine Orb", 3)])
        self.assertEqual(currency.history(self.store, "Test")[0].changes, {"Chaos Orb": (120, 20), "Divine Orb": None})
        self.assertEqual(currency.gold(self.store, "Test"), [(START + 210, 7)])
        with self.store.db:
            for action in noted.undo:
                action()
        self.assertEqual(self.kept(), before)

    def test_the_player_is_told_what_is_loot(self):
        sold = "inventaire noté, sans compter de loot"
        self.assertEqual(self.record(5, piles=[self.pile(0, 3, "Chaos Orb")]).read, [sold])
        self.assertEqual(self.record(205, piles=ocr.ReadError("illisible")).read, [])
        noted = self.record(210, piles=[self.pile(0, 3, "Chaos Orb")])
        self.assertEqual(noted.read, ["loot : 1 pile"])
        self.assertEqual(self.record(220, piles=[self.pile(0, None, "Chaos Orb")]), ([sold], [], mock.ANY))
        with self.store.db:
            self.store.db.execute("DELETE FROM hauls")
        self.assertEqual(self.record(230, piles=[self.pile(0, 3, "Chaos Orb")]).read, ["loot : 1 pile"])

    def test_what_was_not_read_is_said_and_the_rest_is_kept(self):
        noted = self.record(210, total=ocr.NoTooltip("rien"), piles=[self.pile(0, None, item=-1), self.pile(4, 2, item=-1)],
                            stash=ocr.ReadError("illisible"))
        self.assertEqual((noted.read, noted.problems), (["loot : 2 piles"], ["Currency : illisible", "1 quantité à compléter"]))
        self.assertEqual(len(loot.unnamed(self.store)), 1)
        self.assertEqual(self.record(220, total=ocr.NoTooltip("rien")).problems, ["rien"])
        self.assertEqual(self.record(220, piles=[]).read, ["inventaire vide"])

    def test_ignored_slots_are_not_loot_but_belong_to_the_player(self):
        with self.store.db:
            self.store.set("ignored", [0])
        noted = self.record(210, piles=[self.pile(0, 5, "Chaos Orb")], stash={"Chaos Orb": 10})
        self.assertEqual(noted.read, ["inventaire vide", "currency"])
        self.assertEqual(currency.history(self.store, "Test")[0].changes, {"Chaos Orb": (10, 5)})


class ReadingText(unittest.TestCase):
    def test_total(self):
        text = "Current Exp: 2,457,519,023 / Next Level: 2,526,369,847"
        self.assertEqual(ocr.parse(text), 2457519023)

    def test_total_in_french(self):
        text = "Exp. actuelle : 1 044 716 248 / Prochain niveau dans : 1 096 169 525 exp."
        self.assertEqual(ocr.parse(text), 1044716248)

    def test_rate_and_bare_numbers_are_not_a_total(self):
        self.assertIsNone(ocr.parse("Exp Per Hour: 42 / Next Level: 50\n12 / 14"))

    def test_levels_follow_the_total(self):
        self.assertEqual((game.level_of(701229566), game.next_level(701229566)), (77, 723298169))
        self.assertEqual((game.level_of(0), game.level_of(4250334444), game.next_level(4250334444)), (1, 100, None))


def reader():
    try:
        return ocr.load()[:2]
    except ocr.ReadError:
        raise unittest.SkipTest("moteur de lecture absent") from None


def grid(image):
    """Tracer les traits de l'inventaire, comme dans le jeu."""
    high, wide = image.shape[:2]
    size, left, top = inventory.CELL * high, wide - inventory.RIGHT * high, inventory.TOP * high
    tone = [int(value) + 30 for value in image[0, 0]]
    for column in range(13):
        image[round(top):round(top + 5 * size), round(left + column * size)] = tone
    for row in range(6):
        image[round(top + row * size), round(left):round(left + 12 * size)] = tone


class ReadingImage(unittest.TestCase):
    def test_black_bands_are_left_out(self):
        _, np = reader()
        game_image = np.full((1440, 3440, 3), 90, np.uint8)
        self.assertEqual(inventory.frame(game_image), (0, 0, 3440, 1440))
        wide = np.zeros((1440, 5120, 3), np.uint8)
        wide[:, 840:4280] = game_image
        wide[5:30, 5:90] = 255  # compteur d'images par seconde
        self.assertEqual(inventory.frame(wide), (840, 0, 3440, 1440))

    def test_a_bag_full_of_unusable_gear_is_still_open(self):
        _, np = reader()
        random, height = np.random.default_rng(4), 1440
        size = inventory.CELL * height
        for background in ((23, 26, 79), (8, 8, 88)):  # mesurés sur une image normale et une image HDR
            image = np.full((height, 2560, 3), 90, np.uint8)
            for slot in range(60):
                row, column = divmod(slot, 12)
                x, y = round(2560 - inventory.RIGHT * height + column * size), round(inventory.TOP * height + row * size)
                cell = image[y:y + round(size), x:x + round(size)]
                cell[:] = (70, 25, 25) if column == 0 else (18, 18, 18)
                if row < 3 and 4 <= column < 11:  # armures : elles cachent tout sauf un bord de la case
                    cell[:] = background
                    cell[:, 12:] = random.integers(90, 200, (*cell[:, 12:].shape[:2], 1))
            grid(image)
            seen = inventory.cells(image)
            self.assertIsNotNone(seen, background)
            self.assertEqual([slot for slot, _, back in seen if back == inventory.BLUE], [0, 12, 24, 36, 48])
            # Une waystone non identifiée est aussi sur ce fond : ces cases sont à comparer aux icônes.
            self.assertEqual(sum(back == inventory.RED for _, _, back in seen), 21)
        scenery = random.integers(0, 256, (height, 2560, 1)) * np.array([.2, .2, .8])
        self.assertIsNone(inventory.cells(scenery.astype(np.uint8)))

    def test_without_a_quantity_only_single_items_are_kept(self):
        cv2, np = reader()
        random, art, library = np.random.default_rng(1), {}, Path(self.enterContext(tempfile.TemporaryDirectory())) / "icones.zip"
        with zipfile.ZipFile(library, "w") as archive:
            for name in ("Lavish Wombgift", "Chaos Orb", "Vaal Orb"):
                small = random.integers(0, 255, (8, 8, 3), np.uint8)
                art[name] = cv2.resize(small, (inventory.SIDE, inventory.SIDE), interpolation=cv2.INTER_CUBIC)
                archive.writestr(name, inventory.encode(cv2.cvtColor(art[name], cv2.COLOR_BGR2BGRA)))
        gift, orb = art["Lavish Wombgift"], art["Chaos Orb"]
        boot, new = (cv2.resize(random.integers(0, 255, (8, 8, 3), np.uint8), gift.shape[:2], interpolation=cv2.INTER_CUBIC) for _ in range(2))
        piles = [inventory.Pile(0, gift, 0), inventory.Pile(1, gift, None), inventory.Pile(2, orb, 0), inventory.Pile(3, orb, 7),
                 inventory.Pile(4, boot, None), inventory.Pile(5, new, 2), inventory.Pile(6, orb, None)]  # le reflet d'une botte n'est pas une quantité
        entries = [[name, name] + ["1x1"] * name.endswith("Wombgift") for name in art]
        with mock.patch.object(names, "entries", lambda: entries):
            found = names.identify(library, piles)
        self.assertEqual([(pile.slot, pile.name, pile.count) for pile in found],
                         [(0, "Lavish Wombgift", 1), (1, "Lavish Wombgift", 1), (3, "Chaos Orb", 7), (5, None, 2), (6, "Chaos Orb", None)])

    def test_the_blank_edge_of_a_downloaded_icon_does_not_shift_it(self):
        cv2, np = reader()
        drawing = cv2.resize(np.random.default_rng(3).integers(0, 255, (35, 35, 3), np.uint8), (105, 105), interpolation=cv2.INTER_CUBIC)
        raw = cv2.copyMakeBorder(cv2.cvtColor(drawing, cv2.COLOR_BGR2BGRA), 0, 3, 0, 3, cv2.BORDER_CONSTANT, value=(0, 0, 0, 0))
        seen = np.roll(cv2.resize(drawing, (inventory.SIDE, inventory.SIDE), interpolation=cv2.INTER_AREA), (1, 1), (0, 1))  # déjà la limite du décalage toléré
        path = Path(self.enterContext(tempfile.TemporaryDirectory())) / "icones.zip"
        with zipfile.ZipFile(path, "w") as archive:
            archive.writestr("Temple Tablet", cv2.imencode(".png", raw)[1].tobytes())
        with mock.patch.object(names, "entries", lambda: [["Temple Tablet", "Temple Tablet", "1x1"]]):
            self.assertEqual([pile.name for pile in names.identify(path, [inventory.Pile(0, seen, 0)])], ["Temple Tablet"])

    def test_large_items_count_once_and_keys_are_told_apart_by_their_symbol(self):
        cv2, np = reader()
        side, random = inventory.SIDE, np.random.default_rng(2)

        def drawing(columns, rows):
            small = random.integers(0, 255, (8 * rows, 8 * columns, 3), np.uint8)
            return cv2.resize(small, (columns * side, rows * side), interpolation=cv2.INTER_CUBIC)

        art = {"Core": drawing(2, 2), "Key A": drawing(1, 1)}
        for name in ("Key B", "Key C"):
            art[name] = art["Key A"].copy()
            art[name][40:, 36:] = drawing(1, 1)[40:, 36:]
        library = Path(self.enterContext(tempfile.TemporaryDirectory())) / "icones.zip"
        with zipfile.ZipFile(library, "w") as archive:
            for name, image in art.items():
                archive.writestr(name, inventory.encode(cv2.cvtColor(image, cv2.COLOR_BGR2BGRA)))
        entries = [[name, name, "2x2" if name == "Core" else "1x1"] for name in art] + [["Key D", "Key C", "1x1"]]
        core = art["Core"]
        piles = [inventory.Pile(10, core[:side, :side], 0), inventory.Pile(11, core[:side, side:], 0),
                 inventory.Pile(12, art["Key B"], 0), inventory.Pile(13, art["Key C"], 0),
                 inventory.Pile(22, core[side:, :side], 0), inventory.Pile(23, core[side:, side:], 0),
                 inventory.Pile(30, core[:side, :side], 0), inventory.Pile(40, drawing(1, 1), 0)]
        with mock.patch.object(names, "entries", lambda: entries):
            found = names.identify(library, piles)
        self.assertEqual([(pile.slot, pile.name, pile.count) for pile in found],
                         [(10, "Core", 1), (12, "Key B", 1), (13, None, 1)])

    def test_a_dark_scene_is_not_an_empty_bag(self):
        _, np = reader()
        for high, wide in ((1080, 1920), (1440, 2560), (2160, 3840)):
            image = np.full((high, wide, 3), 18, np.uint8)
            self.assertIsNone(inventory.cells(image))
            grid(image)
            self.assertEqual(len(inventory.cells(image)), 60)

    def test_a_glowing_item_is_not_missed(self):
        _, np = reader()
        image = np.full((1440, 2560, 3), 18, np.uint8)
        grid(image)
        size = inventory.CELL * 1440
        x, y = round(2560 - inventory.RIGHT * 1440 + 3 * size), round(inventory.TOP * 1440 + size)
        cell = image[y:y + round(size), x:x + round(size)]
        cell[:] = (70, 20, 20)
        cell[10:, 12:] = (60, 13, 57)  # la lueur d'une essence rouge couvre tout le bas de la case
        self.assertEqual([slot for slot, _, back in inventory.cells(image) if back], [15])

    def test_a_darker_interface_is_still_an_open_bag(self):
        _, np = reader()
        image = np.full((1080, 1920, 3), 4, np.uint8)
        size = inventory.CELL * 1080
        for slot in range(55):  # couleurs mesurées chez un joueur dont l'interface est plus sombre
            row, column = divmod(slot, 12)
            x, y = round(1920 - inventory.RIGHT * 1080 + column * size), round(inventory.TOP * 1080 + row * size)
            image[y:y + round(size), x:x + round(size)] = (29, 3, 3) if column < 8 else (3, 3, 42)
        grid(image)
        backs = [back for _, _, back in inventory.cells(image)]
        self.assertEqual((backs.count(inventory.BLUE), backs.count(inventory.RED)), (39, 16))

    def test_the_level_of_an_uncut_gem_is_read_on_its_icon(self):
        cv2, np = reader()
        side = inventory.SIDE
        art = cv2.resize(np.random.default_rng(8).integers(0, 200, (8, 8, 3), np.uint8), (side, side), interpolation=cv2.INTER_CUBIC)

        def seen(text):
            """L'icône telle que le jeu la montre, avec ce niveau en bas à droite."""
            large, right = cv2.resize(art, None, fx=numerals.ZOOM, fy=numerals.ZOOM).astype(np.float32), numerals.RIGHT
            for letter in reversed(text):
                stroke, place = (layer[..., None] for layer in numerals.letters()[letter])
                x, y = round((right - numerals.WIDTHS[letter] - numerals.OUTLINE) * numerals.ZOOM), (numerals.TOP - 1) * numerals.ZOOM
                spot = large[y:y + len(place), x:x + place.shape[1]]
                spot[:] = spot * (1 - place) + 240 * stroke
                right -= numerals.WIDTHS[letter] + numerals.GAP
            return cv2.resize(large, (side, side), interpolation=cv2.INTER_AREA).astype(np.uint8)

        self.assertEqual([numerals.level(seen(text)) for text in numerals.LEVELS], list(range(1, 21)))
        self.assertIsNone(numerals.level(art))
        library = Path(self.enterContext(tempfile.TemporaryDirectory())) / "icones.zip"
        with zipfile.ZipFile(library, "w") as archive:
            archive.writestr("gem", inventory.encode(cv2.cvtColor(art, cv2.COLOR_BGR2BGRA)))
        entries = [[f"Uncut Skill Gem (Level {level})", "gem", "1x1"] for level in range(1, 20)]
        with mock.patch.object(names, "entries", lambda: entries):
            found = names.identify(library, [inventory.Pile(slot, seen(text), 0) for slot, text in enumerate(("XIX", "IV", "", "XX"))])
        # Sans niveau lisible, ou connu, la gemme est comptée, mais sans prix.
        self.assertEqual([(pile.name, pile.count) for pile in found],
                         [("Uncut Skill Gem (Level 19)", 1), ("Uncut Skill Gem (Level 4)", 1), ("Uncut Skill Gem", 1), ("Uncut Skill Gem", 1)])
        self.assertEqual([names.numeral(name) for name in ("Uncut Skill Gem (Level 19)", "Uncut Skill Gem")], ["XIX", ""])

    def test_same_shapes_are_told_apart_by_their_color(self):
        cv2, np = reader()
        side = inventory.SIDE
        shape = cv2.resize(np.random.default_rng(5).integers(60, 256, (10, 10), np.uint8), (side, side), interpolation=cv2.INTER_CUBIC)
        random = np.random.default_rng(6)
        noise = random.normal(0, 30, (side, side, 1)) + random.normal(0, 8, (side, side, 3))
        def essence(blue, red):
            return np.dstack([shape * blue, shape * .85, shape * red]).astype(np.uint8)
        def seen(icon):  # en jeu, plus clair que l'icône, et la lumière diffère
            return np.clip((icon / 255) ** names.TONE * 255 + noise, 0, 255).astype(np.uint8)
        one, other = essence(1, .8), essence(.93, .87)
        gray = seen(one).mean(axis=2, keepdims=True).repeat(3, axis=2).astype(np.uint8)  # sans couleur, le doute reste
        library = Path(self.enterContext(tempfile.TemporaryDirectory())) / "icones.zip"
        with zipfile.ZipFile(library, "w") as archive:
            for name, image in (("Essence A", one), ("Essence B", other)):
                archive.writestr(name, inventory.encode(cv2.cvtColor(image, cv2.COLOR_BGR2BGRA)))
        with mock.patch.object(names, "entries", lambda: [["Essence A"] * 2, ["Essence B"] * 2]):
            found = names.identify(library, [inventory.Pile(slot, icon, 1) for slot, icon in
                                             enumerate((seen(one), seen(other), gray))])
        self.assertEqual([pile.name for pile in found], ["Essence A", "Essence B", None])

    def test_digits_are_found_at_every_size(self):
        cv2, np = reader()
        large = np.full((560, 560, 3), (60, 20, 15), np.uint8)
        for color, thickness in (((0, 0, 0), 36), ((255, 255, 255), 14)):
            for x, digit in ((75, "2"), (160, "0")):
                cv2.putText(large, digit, (x, 155), cv2.FONT_HERSHEY_SIMPLEX, 4, color, thickness, cv2.LINE_AA)
        for height in (900, 1080, 1440, 2160):
            size = round(inventory.CELL * height)
            cell = cv2.resize(large, (size, size), interpolation=cv2.INTER_AREA)
            self.assertEqual([bool(shapes) for shapes in inventory.digits(cell)], [True, True], height)

    def test_a_glint_does_not_widen_a_one(self):
        cv2, np = reader()
        for glint in (52, 46):  # plus ou moins large
            cell = np.full((560, 560, 3), (60, 20, 15), np.uint8)
            for color, edge in (((0, 0, 0), 12), ((215, 215, 215), 0), ((255, 255, 255), 0)):
                if color[0] != 255:  # reflet du cristal, un peu moins blanc que le chiffre qu'il touche
                    cv2.rectangle(cell, (glint - edge, 68 - edge), (80 + edge, 76 + edge), color, -1)
                cv2.rectangle(cell, (75 - edge, 65 - edge), (110 + edge, 80 + edge), color, -1)
                cv2.rectangle(cell, (92 - edge, 65 - edge), (110 + edge, 165 + edge), color, -1)
            for height in (1080, 1440, 2160):
                size = round(inventory.CELL * height)
                digit, = inventory.digits(cv2.resize(cell, (size, size), interpolation=cv2.INTER_AREA))
                widths = [cv2.boundingRect(shape)[2] for shape in digit]
                self.assertTrue(widths and max(widths) <= inventory.ONE * inventory.LARGE, (glint, height, widths))

    def test_the_right_side_of_a_nine_is_not_a_one(self):
        cv2, np = reader()
        def kept(hole):  # largeurs mesurées sur un « 9 », un seuil de blanc après l'autre
            shapes = []
            for width in (.136, .132, .129, .125, .121, .075):
                mask = np.zeros((112, 224), np.uint8)
                cv2.rectangle(mask, (round((.3 - width) * 280), 34), (84, 90), 255, -1)
                if hole and width > inventory.ONE:
                    cv2.rectangle(mask, (60, 44), (74, 60), 0, -1)
                shapes.append(inventory.Shape(.3 - width, .3, .12, .2, 220, 250, True, mask))
            return sum(map(len, inventory.alike(shapes)))
        self.assertEqual((kept(True), kept(False)), (6, 1))  # sans boucle, c'est un « 1 » et un reflet

    def test_a_glint_after_a_one_is_not_a_missed_digit(self):
        cv2, np = reader()
        def draw(top):
            cell = np.full((560, 560, 3), (60, 20, 15), np.uint8)
            for color, edge in (((0, 0, 0), 12), ((255, 255, 255), 0)):
                cv2.rectangle(cell, (75 - edge, 60 - edge), (110 + edge, 75 + edge), color, -1)
                cv2.rectangle(cell, (92 - edge, 60 - edge), (110 + edge, 160 + edge), color, -1)
            cv2.rectangle(cell, (124, top), (190, top + 100), (255, 255, 255), -1)  # sans contour noir
            return cell
        for height in (1080, 1440, 2160):
            size = round(inventory.CELL * height)
            low, level = (inventory.digits(cv2.resize(draw(top), (size, size), interpolation=cv2.INTER_AREA)) for top in (76, 60))
            self.assertEqual([bool(shapes) for shapes in low], [True], height)
            self.assertEqual(len(level), 2, height)  # à la hauteur du « 1 », c'est peut-être un chiffre

    def test_a_dull_shape_after_a_digit_is_the_icon(self):
        cv2, np = reader()
        def draw(tone):
            cell = np.full((560, 560, 3), (60, 20, 15), np.uint8)
            for digit, x, shade in (("2", 75, 255), ("4", 160, tone)):
                for color, thickness in ((0, 36), (shade, 14)):
                    cv2.putText(cell, digit, (x, 155), cv2.FONT_HERSHEY_SIMPLEX, 4, (color,) * 3, thickness, cv2.LINE_AA)
            return cv2.resize(cell, (70, 70), interpolation=cv2.INTER_AREA)
        self.assertEqual([bool(shapes) for shapes in inventory.digits(draw(190))], [True])
        self.assertEqual([bool(shapes) for shapes in inventory.digits(draw(255))], [True, True])

    def test_a_one_is_not_lost_before_a_digit_touched_by_a_glint(self):
        cv2, np = reader()
        cell = np.full((560, 560, 3), (60, 20, 15), np.uint8)
        for color, edge in ((0, 12), (255, 0)):
            cv2.rectangle(cell, (75 - edge, 65 - edge), (110 + edge, 80 + edge), (color,) * 3, -1)
            cv2.rectangle(cell, (92 - edge, 65 - edge), (110 + edge, 165 + edge), (color,) * 3, -1)
        cv2.putText(cell, "3", (126, 163), cv2.FONT_HERSHEY_SIMPLEX, 4.6, (0, 0, 0), 30, cv2.LINE_AA)
        cv2.putText(cell, "3", (126, 163), cv2.FONT_HERSHEY_SIMPLEX, 4.6, (255, 255, 255), 14, cv2.LINE_AA)
        cv2.rectangle(cell, (98, 180), (170, 188), (170, 170, 170), -1)  # reflet collé au bas du « 3 », jusque sous le « 1 »
        cv2.rectangle(cell, (150, 166), (170, 188), (170, 170, 170), -1)
        shapes = inventory.digits(cv2.resize(cell, (70, 70), interpolation=cv2.INTER_AREA))
        self.assertEqual([bool(views) for views in shapes], [True, True])

    def test_gold_is_whole_or_unknown(self):
        cv2, np = reader()
        def draw(text, x):
            image = np.full((1440, 2560, 3), 30, np.uint8)
            cv2.putText(image, text, (x, 1184), cv2.FONT_HERSHEY_SIMPLEX, .62, (120, 220, 250), 1, cv2.LINE_AA)
            return image
        with mock.patch.object(inventory, "engine") as engine:
            engine().__enter__().GetUTF8Text.return_value = "12 042 586\n"
            self.assertEqual(inventory.gold(draw("12042586", 1743)), 12042586)
            self.assertIsNone(inventory.gold(draw("112042586", 1725)))  # commence avant la place prévue
            engine().__enter__().GetUTF8Text.side_effect = ["12 042 586", "12 042 588"]
            self.assertIsNone(inventory.gold(draw("12042586", 1743)))

    def test_joined_digits_are_not_a_shorter_quantity(self):
        cv2, np = reader()
        large = np.full((560, 560, 3), (60, 20, 15), np.uint8)
        for color, thickness in (((0, 0, 0), 36), ((255, 255, 255), 14)):
            for x, digit in ((75, "2"), (160, "0"), (245, "2")):
                cv2.putText(large, digit, (x, 155), cv2.FONT_HERSHEY_SIMPLEX, 4, color, thickness, cv2.LINE_AA)
        cv2.line(large, (220, 115), (270, 115), (255, 255, 255), 14)  # le 0 et le dernier 2 se touchent
        cell = cv2.resize(large, (70, 70), interpolation=cv2.INTER_AREA)
        shapes = inventory.digits(cell)
        self.assertEqual([bool(shape) for shape in shapes], [True, False])


class Touching(unittest.TestCase):
    def test_a_one_touched_by_its_item_stays_a_one(self):
        cv2, np = reader()
        for reach, expected in ((130, 1), (60, None)):  # un os posé contre le bas du chiffre, puis une forme aussi haute que lui
            cell = np.zeros((280, 280, 3), np.uint8)
            cell[32:82, 34:52] = 255
            cell[62 if reach == 130 else 32:82, 50:80] = 255
            widths = [int(np.ptp(np.flatnonzero(mask.any(axis=0)))) for shapes in inventory.digits(cell) for mask in shapes]
            self.assertEqual(bool(widths) and max(widths) < .09 * inventory.LARGE, expected == 1)


class ReadingRewards(unittest.TestCase):
    """Récompenses d'une expedition : un bandeau clair par ligne, dans un livre plus sombre."""

    def draw(self, tops, height=1440):
        cv2, np = reader()
        image = np.full((1440, 2560, 3), 40, np.uint8)
        image[60:1000, 40:770] = 130
        for top in tops:
            image[top:top + rewards.BAND, 68:724] = 200
        return cv2.resize(image, None, fx=height / 1440, fy=height / 1440, interpolation=cv2.INTER_AREA)

    def test_every_band_is_found_and_nothing_else(self):
        reader()
        tops = [213, 276, 339, 402]
        for height in (1440, 1080, 2160):
            found = rewards.bands(stash.panel(self.draw(tops, height)))
            self.assertEqual(len(found), 4)
            self.assertLessEqual(max(abs(a - b) for a, b in zip(found, tops)), 4)
        self.assertEqual(len(rewards.bands(stash.panel(self.draw(tops) // 2))), 4)  # interface plus sombre
        self.assertIsNone(rewards.read(self.draw([])))
        self.assertIsNone(rewards.read(ReadingStash().draw("runes")))

    def test_two_readings_that_disagree_give_no_count(self):
        reader()
        lines = ["2x Chaos Orb", "2x Chaos Orb", "3x Exalted Orb", "8x Exalted Orb", "1x Regal Orb", "1x Unique Ring"]
        with mock.patch.object(rewards, "engine"), mock.patch.object(rewards, "text", side_effect=lines):
            title, cells = rewards.read(self.draw([213, 276, 339]))
        self.assertEqual((title, [(cell.place.name, cell.count) for cell in cells]),
                         ("rewards", [("Chaos Orb", 2), ("Exalted Orb", None)]))

    def test_a_line_gives_a_known_name_or_none(self):
        known = {"Chaos Orb", "Greater Chaos Orb", "Blacksmith's Whetstone", "Uncut Skill Gem (Level 19)", "Uncut Skill Gem (Level 18)"}
        for line, expected in (("6x Blacksmith’s Whetstone\n", ("Blacksmith's Whetstone", 6)),
                               ("Chaos Orb", ("Chaos Orb", 1)),
                               ("« Chaos Orb", ("Chaos Orb", None)),
                               ("6x Blacksmith’s Whetstane", ("Blacksmith's Whetstone", 6)),
                               ("x Chaos Orb", ("Chaos Orb", None)),
                               ("1x Uncut Skill Gem (Level 19)", ("Uncut Skill Gem (Level 19)", 1)),
                               ("1x Uncut Skill Gem (Level 17)", ("Uncut Skill Gem (Level 17)", 1))):
            self.assertEqual(rewards.parse(line, known), expected)

    def test_each_line_shows_its_worth_and_the_best_is_named(self):
        def cell(name, count):
            return stash.Cell(stash.Place(0, 0, 10, 10, name), count)

        found = prices.Prices(0, "", {"Chaos Orb": 1, "Exalted Orb": .05, "Divine Orb": 20})
        with mock.patch.object(prices, "current", return_value=found):
            title, tags = rewards.tags([cell("Chaos Orb", 2), cell("Exalted Orb", None), cell("Unknown", 1), cell("Divine Orb", 1)])
            self.assertEqual((title, [text for _, text in tags]), ("La plus chère : 1x Divine Orb, 1 div", ["2 c", "?", "1 div"]))
            self.assertEqual(rewards.tags([cell("Unknown", 1)]), ("Aucun prix connu pour ces récompenses", []))
            # Dans un Ritual, une pile pas reconnue porte un « ? » : elle vaut peut-être cher.
            self.assertEqual([text for _, text in ritual.tags([cell("", 1), cell("Unknown", 1), cell("Chaos Orb", 1)])[1]], ["1 c", "?"])


class ReadingRitual(unittest.TestCase):
    """Objets inventés, dans une grille dessinée comme celle d'un Ritual."""

    def setUp(self):
        cv2, np = reader()
        # Des images au hasard, mais pas du bruit : des taches de quelques points, sur un fond transparent.
        self.icons, random = {}, np.random.default_rng(3)
        for name, columns, rows in (("Boots", 2, 2), ("Cap", 2, 2), ("Robe", 2, 3), ("Coat", 2, 3), ("Twin", 2, 3), ("Ring", 1, 1), ("Band", 1, 1)):
            icon = random.integers(0, 256, (rows * 6, columns * 6, 4), np.uint8)
            icon[..., 3] = np.where(icon[..., 3] > 90, 255, 0)
            self.icons[name] = cv2.resize(icon, (columns * items.RAW, rows * items.RAW), interpolation=cv2.INTER_NEAREST)
        self.icons["Twin"] = self.icons["Robe"].copy()
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.library = Path(folder.name) / "icones.zip"
        with zipfile.ZipFile(self.library, "w") as archive:
            for name, icon in self.icons.items():
                archive.writestr(name, cv2.imencode(".png", icon)[1].tobytes())
        for patch in (mock.patch.object(names, "uniques", lambda: [(name, name) for name in self.icons]), mock.patch.object(ritual, "engine"),
                      mock.patch.object(names, "identify", lambda *_: [])):
            patch.start()
            self.addCleanup(patch.stop)
        self.addCleanup(items.drawings.cache_clear)

    def draw(self, shown, height=1440, left=409):
        """shown : {case: (nom, en gris)}"""
        cv2, np = reader()
        image, size = np.full((1440, 2560, 3), 5, np.uint8), ritual.STEP
        for slot, (name, gray) in shown.items():
            icon = self.icons[name]
            rows, columns = icon.shape[0] // items.RAW, icon.shape[1] // items.RAW
            y, x = round(ritual.TOP + slot // 12 * size), round(left + slot % 12 * size)
            icon = cv2.resize(icon, (round(columns * size), round(rows * size)), interpolation=cv2.INTER_AREA)
            color, clear = icon[..., :3], icon[..., 3:] / 255
            if gray:
                color = color.mean(axis=2, keepdims=True)
            image[y:y + len(icon), x:x + icon.shape[1]] = color * clear + np.array([40, 5, 5]) * (1 - clear)
        for line in range(13):
            x = round(left + line * size)
            image[ritual.TOP:round(ritual.TOP + 10 * size), x:x + 2] = (27, 46, 56)
        for line in range(11):
            y = round(ritual.TOP + line * size)
            image[y:y + 2, left:round(left + 12 * size)] = (27, 46, 56)
        return cv2.resize(image, None, fx=height / 1440, fy=height / 1440, interpolation=cv2.INTER_AREA)

    def test_the_grid_is_found_wherever_the_window_is(self):
        for height, left in ((1440, 409), (1080, 409), (2160, 700)):
            x, y = ritual.grid(self.draw({0: ("Boots", False)}, height, left))
            self.assertLessEqual(max(abs(x - left), abs(y - ritual.TOP)), 2)
        self.assertIsNone(ritual.read(self.draw({}, left=20), self.library))  # un onglet normal du stash
        self.assertIsNone(ritual.read(ReadingStash().draw("runes"), self.library))

    def test_uniques_are_named_even_in_gray_but_never_guessed(self):
        # Robe et Twin ont la même image : rien ne dit laquelle c'est.
        title, cells = ritual.read(self.draw({0: ("Boots", False), 2: ("Coat", True), 11: ("Ring", False), 40: ("Robe", False)}), self.library)
        self.assertEqual(title, "favours")
        found = {cell.place.name: cell.place for cell in cells}
        self.assertEqual(found.keys(), {"Boots", "Coat", "Ring"})
        self.assertEqual((found["Coat"].width, found["Coat"].height), (141, 211))

    def test_uniques_of_the_bag_are_loot_and_carry_their_price(self):
        cv2, np = reader()
        image = self.draw({})
        left, top, size = round(2560 - inventory.RIGHT * 1440), round(inventory.TOP * 1440), items.STEP
        boots = self.draw({0: ("Boots", False)})[ritual.TOP:ritual.TOP + 141, 409:409 + 141]
        image[top:top + 400, left:] = image[0, 0] = 25  # cases vides
        grid(image)
        image[round(top + size):round(top + size) + 141, left:left + 141] = boots
        with mock.patch.object(inventory, "engine"), mock.patch.object(inventory, "digits", return_value=[]):
            title, (cell,) = items.read(image, self.library)
        self.assertEqual((title, cell.place.name, cell.count), ("inventory", "Boots", 1))
        self.assertEqual(cell.place[2:4], (141, 141))
        self.assertLessEqual(max(abs(cell.place.x - left), abs(cell.place.y - top - size)), 1)

    def test_the_golden_frame_of_a_deferred_item_is_removed(self):
        _, np = reader()
        icon = np.full((inventory.SIDE, inventory.SIDE, 3), (40, 5, 5), np.uint8)
        icon[20:40, 20:40] = 120
        framed = icon.copy()
        framed[:5] = framed[-5:] = framed[:, :5] = framed[:, -5:] = (62, 157, 221)
        self.assertTrue((ritual.bare(framed) == icon).all())
        self.assertIs(ritual.bare(icon), icon)


class ReadingStash(unittest.TestCase):
    """Onglets dessinés : un cadre clair par case, un fond bleu si elle est occupée."""

    def draw(self, title, height=1440, shift=0, full=()):
        cv2, np = reader()
        image = np.full((1440, 2560, 3), 35, np.uint8)
        for rank, (x, y, w, h, _) in enumerate(stash.layouts()[title]):
            x += shift
            cv2.rectangle(image, (x - 5, y - 5), (x + w + 4, y + h + 4), (70, 90, 110), -1)
            cv2.rectangle(image, (x, y), (x + w - 1, y + h - 1), (70, 20, 20) if rank in full else (20, 20, 20), -1)
        return cv2.resize(image, None, fx=height / 1440, fy=height / 1440, interpolation=cv2.INTER_AREA)

    def test_every_tab_is_told_apart(self):
        reader()
        for title in stash.layouts():
            for height, shift in ((1440, 0), (1080, 0), (1440, 2)):
                found = stash.find(stash.panel(self.draw(title, height, shift)))
                self.assertEqual(found and found[0], title)

    def test_places_have_known_names_except_the_free_slots(self):
        known = {name for name, _ in names.catalog()}
        for places in stash.layouts().values():
            self.assertLessEqual({place.name for place in places}, known | {""})
        currency = [place.name for place in stash.layouts()["currency"]]
        self.assertEqual((len(currency), len(set(currency) - {""}), currency[-14:]), (51, 37, [""] * 14))

    def test_an_empty_cell_is_zero_and_an_unread_one_is_unknown(self):
        reader()
        with mock.patch.object(stash, "engine"):
            title, cells = stash.read(self.draw("currency", full={3}), None, "currency")
            self.assertEqual((title, [cell.count for cell in cells]), ("currency", [0, 0, 0, None] + [0] * 47))
            self.assertIsNone(stash.read(self.draw("runes"), None, "currency"))
            self.assertIsNone(stash.read(self.draw("currency")[:, 1200:], None))

    def test_whole_rows_of_gems_are_found_in_a_list(self):
        cv2, np = reader()
        image, left = np.full((1440, 2560, 3), 76, np.uint8), stash.GEMS_LEFT + 1
        first, last = stash.GEMS_LIST
        tops = [300, 364, 471, last - 30]  # la dernière rangée dépasse de la liste
        for top in tops:
            edges = stash.edges(left)
            image[top:top + stash.GEM + 1, edges[0]:edges[-1] + 1] = (30, 25, 25)
            for x in edges:
                image[top:top + stash.GEM + 1, x] = (60, 76, 91)
            for y in (top, top + stash.GEM):
                image[y, edges[0]:edges[-1] + 1] = (60, 76, 91)
        image[last:] = 20
        self.assertEqual(stash.shelves(stash.panel(image)), (left, tops[:3]))
        self.assertEqual(stash.shelves(stash.panel(self.draw("runes")))[1], [])
        self.assertIsNone(stash.gems(self.draw("runes"), None))

        def identify(library, piles, level):
            self.assertLess(len(piles), 5)  # les cases vides se ressemblent : elles ne sont pas toutes relues
            return [pile._replace(name="Uncut Skill Gem" + " (Level 20)" * bool(pile.icon.max() > 150)) for pile in piles]

        image[310:340, stash.edges(left)[2] + 10:stash.edges(left)[2] + 40] = 200
        with mock.patch.object(names, "identify", identify):
            title, cells = stash.gems(image, None)
        self.assertEqual((title, len(cells)), ("gems", 36))
        self.assertEqual([(cell.place.x, cell.place.y, cell.count) for cell in cells if cell.place.name.endswith("20)")],
                         [(int(stash.edges(left)[2]) + 2, 301, 1)])
        self.assertEqual({cell.count for cell in cells if cell.place.name == "Uncut Skill Gem"}, {None})  # sans niveau lu

    def test_free_slots_are_named_once_by_their_icon(self):
        reader()
        image, asked = self.draw("currency", full={37, 39, 50}), []
        for rank in (37, 39, 50):
            x, y, *_ = stash.layouts()["currency"][rank]
            image[y + 40, x + rank - 30] = 255  # des objets différents

        def identify(library, piles):
            asked.append([pile.slot // 24 for pile in piles])
            found = {37: "Crimson Iron", 50: "Thaumaturgic Flux"}  # 39 : inconnu ; 50 : niveau illisible
            return [pile._replace(name=found.get(pile.slot // 24)) for pile in piles]

        with mock.patch.object(stash, "engine"), mock.patch.object(stash, "labels", {}), \
                mock.patch.object(stash, "number", return_value=3), mock.patch.object(names, "identify", identify):
            for _ in range(2):
                cells = stash.read(image, None, "currency")[1]
                self.assertEqual([(rank, cell.place.name, cell.count) for rank, cell in enumerate(cells) if cell.count != 0],
                                 [(37, "Crimson Iron", 3), (39, "", None), (50, "", None)])
        self.assertEqual((asked, [cell.free for cell in cells].index(True)), ([[37, 39, 50], [39, 50]], 37))

    def test_an_unchanged_cell_is_not_read_again(self):
        reader()
        image, changed = self.draw("currency", full={3}), self.draw("currency", full={3})
        x, y, *_ = stash.layouts()["currency"][3]
        changed[y + 10, x + 10] = 255
        with mock.patch.object(stash, "engine"), mock.patch.object(stash, "counts", {}), \
                mock.patch.object(inventory, "digits", return_value=[]) as digits:
            seen = []
            for one in (image, image, changed):
                stash.read(one, None)
                seen.append(digits.call_count)
        self.assertEqual(seen, [2, 2, 4])


class Updates(unittest.TestCase):
    @staticmethod
    def release(version, name=updates.SETUP, digest="sha256:abc"):
        return {"tag_name": f"v{version}", "assets": [{"name": name, "digest": digest, "browser_download_url": version}]}

    def offered(self, current, *releases):
        update = updates.newest(releases, current)
        return update and update.version

    def test_the_newest_version_is_offered(self):
        found = [self.release(f"1.0.0-beta.{n}") for n in (9, 35, 34)]
        self.assertEqual(self.offered("1.0.0-beta.34", *found), "1.0.0-beta.35")
        self.assertIsNone(self.offered("1.0.0-beta.35", *found))
        self.assertEqual(self.offered("1.0.0-beta.34", *found, self.release("1.0.0")), "1.0.0")

    def test_a_final_version_ignores_betas(self):
        self.assertIsNone(self.offered("1.0.0", self.release("1.1.0-beta.1")))
        self.assertEqual(self.offered("1.0.0", self.release("1.1.0-beta.1"), self.release("1.0.1")), "1.0.1")

    def test_a_release_without_a_verifiable_installer_is_ignored(self):
        self.assertIsNone(self.offered("1.0.0", self.release("essai"), self.release("1.1.0", name="autre.exe"),
                                       self.release("1.1.0", digest=None)))

    def test_only_the_published_file_is_kept(self):
        class Answer(io.BytesIO):
            headers = {"Content-Length": "9"}
        with tempfile.TemporaryDirectory() as folder, mock.patch.object(updates, "DATA", Path(folder)), \
                mock.patch.object(updates, "ask", lambda _: Answer(b"installer")):
            shares = []
            good = updates.Update("1.0.1", "", hashlib.sha256(b"installer").hexdigest())
            self.assertEqual(updates.download(good, shares.append), Path(folder) / updates.SETUP)
            self.assertEqual(shares, [100])
            self.assertIsNone(updates.download(good._replace(sha256="autre"), shares.append))


class Window(unittest.TestCase):
    @unittest.skipUnless(sys.platform == "win32", "demande à Windows où sont les écrans")
    def test_a_window_left_on_a_missing_screen_is_noticed(self):
        from onitracker import capture
        self.assertEqual([capture.on_screen(place) for place in ("480x800+40+40", "480x800+-200+100", "480x800+30000+40",
                                                                 "480x800+40+-5000")], [True, True, False, False])


class Relay(unittest.TestCase):
    """Le fichier de prix refait toutes les heures sur GitHub, d'après des réponses inventées."""

    def test_a_league_without_a_chaos_rate_keeps_its_last_prices(self):
        def answer(url):
            if url.endswith("leagues"):
                return json.dumps([{"id": league} for league in ("Neuve", "Standard", "Hardcore")])
            rates = {"divine": .5} | ({} if "Standard" in url else {"chaos": 2})
            lines = [] if "Hardcore" in url or "stash/" in url else [{"id": "divine", "primaryValue": 40}]
            return json.dumps({"core": {"primary": "exalted", "rates": rates}, "lines": lines,
                               "items": [{"id": "divine", "name": "Divine Orb"}]})
        with tempfile.TemporaryDirectory() as folder, mock.patch.object(prix, "fetch", answer), \
                mock.patch.object(prix.time, "sleep"):
            one = prix.GAMES["poe2"]._replace(file=Path(folder) / "prix.txt")
            one.file.write_text("5\tNeuve\nDivine Orb\t70\n\n5\tStandard\nDivine Orb\t30\n\n5\tFinie\nDivine Orb\t9\n",
                                 encoding="utf-8")
            prix.main(one)
            new, standard = prices.parse(one.file.read_text(encoding="utf-8"))
        self.assertEqual((new.league, new.chaos), ("Neuve", {"Chaos Orb": 1, "Divine Orb": 80}))
        self.assertGreater(new.at, 5)
        self.assertEqual(standard, prices.Prices(5, "Standard", {"Divine Orb": 30}))

    def test_a_unique_is_worth_its_most_common_version(self):
        def answer(url):
            if "stash/" not in url:
                return json.dumps({"core": {"primary": "divine", "rates": {"chaos": 20}}, "lines": [{"id": "divine", "primaryValue": 1}],
                                   "items": [{"id": "divine", "name": "Divine Orb"}]})
            if "UniqueArmours" not in url:
                return json.dumps({"lines": []})  # comme dans une ligue permanente
            lines = [("Cap", 9, 4, False), ("Cap", .5, 300, False), ("Cap", .1, 900, True), ("Robe", None, 5, False)]
            return json.dumps({"core": {"primary": "divine", "rates": {"chaos": 20}}, "lines": [
                {"name": name, "primaryValue": value, "listingCount": count, "corrupted": corrupted} for name, value, count, corrupted in lines]})
        with mock.patch.object(prix, "fetch", answer), mock.patch.object(prix.time, "sleep"):
            self.assertEqual(prix.prices_in(prix.GAMES["poe2"], "Neuve"), {"Chaos Orb": 1, "Divine Orb": 20, "Cap": 10})


class Layout(Case):
    def test_the_order_of_the_player_stays_when_an_update_adds_cards(self):
        self.assertEqual(layout(self.store, "cards"), ([*CARDS, *game.played.COUNTED], set()))
        self.store.set("cards", {"order": ["Morts", "Ailleurs", "Maps"], "hidden": ["Maps"]})
        order, hidden = layout(self.store, "cards")
        self.assertEqual((order[:4], hidden), (["Morts", "Ailleurs", "Maps", "Temps de jeu"], {"Maps"}))
        self.assertEqual(len(order), len(known("cards")) + 1)


class Drawing(unittest.TestCase):
    def test_a_page_drawn_again_forgets_its_old_clicks(self):
        root, clicked = tk.Tk(), []
        self.addCleanup(root.destroy)
        page = Page(root, 1, 1)
        page.pack()

        def draw(name):
            page.clear()
            page.clickable(page.create_rectangle(0, 0, 50, 50, fill="red"), lambda: clicked.append(name))
        links = lambda: len(root.tk.splitlist(root.tk.call("info", "commands")))
        draw("avant")
        before = links()
        for _ in range(20):
            draw("après")
        self.assertEqual(links(), before)
        root.update()
        page.event_generate("<Button-1>", x=20, y=20)
        self.assertEqual(clicked, ["après"])

    def test_cells_are_dragged_to_a_place_and_clicked_to_be_hidden(self):
        root, saved = tk.Tk(), []
        self.addCleanup(root.destroy)
        root.geometry("312x200")
        cells = Arranger(root, 1, 3, [*"abcd"], {"b"}, lambda: saved.append(("".join(cells.names), sorted(cells.hidden))))
        cells.pack(fill="x")
        root.update()

        def mouse(*places):
            cells.event_generate("<Button-1>", x=places[0][0], y=places[0][1])
            for x, y in places[1:]:
                cells.event_generate("<B1-Motion>", x=x, y=y)
            cells.event_generate("<ButtonRelease-1>", x=places[-1][0], y=places[-1][1])
        first, second, last, free = (50, 15), (150, 15), (50, 55), (250, 55)
        mouse(first, (100, 40), last)
        mouse(last, (100, 30), second)
        mouse(first, (52, 16))  # la main tremble : c'est un clic
        mouse(second, (150, 50), (900, 900))
        mouse(free)
        self.assertEqual(saved, [("bcda", ["b"]), ("bacd", ["b"]), ("bacd", []), ("bcda", [])])


if __name__ == "__main__":
    unittest.main()
