"""Base SQLite locale."""

import json
import sqlite3

SCHEMA = """
CREATE TABLE IF NOT EXISTS settings(key TEXT PRIMARY KEY, value TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS characters(
    id INTEGER PRIMARY KEY, name TEXT NOT NULL, league TEXT NOT NULL, level INTEGER, title TEXT,
    UNIQUE(name, league));
-- Une map jouée, retours par portail compris.
CREATE TABLE IF NOT EXISTS runs(
    id INTEGER PRIMARY KEY, character INTEGER NOT NULL REFERENCES characters,
    instance TEXT NOT NULL, area TEXT NOT NULL, name TEXT NOT NULL, level INTEGER NOT NULL);
CREATE INDEX IF NOT EXISTS runs_instance ON runs(character, instance);
-- Un moment continu dans une zone, ou d'AFK (kind 'afk'). Une pause l'interrompt. ended NULL : en cours.
CREATE TABLE IF NOT EXISTS stays(
    id INTEGER PRIMARY KEY, character INTEGER NOT NULL REFERENCES characters,
    run INTEGER REFERENCES runs, kind TEXT NOT NULL, name TEXT NOT NULL,
    started REAL NOT NULL, ended REAL);
CREATE INDEX IF NOT EXISTS stays_time ON stays(character, started);
CREATE INDEX IF NOT EXISTS stays_run ON stays(run);
-- Fermetures du jeu par le joueur. Un plantage n'en laisse pas.
CREATE TABLE IF NOT EXISTS closes(at REAL PRIMARY KEY);
-- Niveau atteint, ou mort si level est NULL.
CREATE TABLE IF NOT EXISTS marks(
    id INTEGER PRIMARY KEY, character INTEGER NOT NULL REFERENCES characters,
    run INTEGER REFERENCES runs, at REAL NOT NULL, level INTEGER);
CREATE INDEX IF NOT EXISTS marks_time ON marks(character, at);
CREATE TABLE IF NOT EXISTS readings(
    id INTEGER PRIMARY KEY, character INTEGER NOT NULL REFERENCES characters,
    at REAL NOT NULL, total INTEGER NOT NULL);
CREATE INDEX IF NOT EXISTS readings_time ON readings(character, at);
-- Objet. found : nom trouvé d'après son icône. name : nom affiché, que le joueur peut corriger, NULL s'il est inconnu.
CREATE TABLE IF NOT EXISTS items(id INTEGER PRIMARY KEY, name TEXT, found TEXT, icon BLOB NOT NULL);
-- Un relevé de loot, et ses piles. count NULL : quantité illisible, à compléter. slot NULL : relevé avant la beta.20.
CREATE TABLE IF NOT EXISTS hauls(
    id INTEGER PRIMARY KEY, character INTEGER NOT NULL REFERENCES characters,
    at REAL NOT NULL);
CREATE INDEX IF NOT EXISTS hauls_time ON hauls(character, at);
CREATE TABLE IF NOT EXISTS piles(
    id INTEGER PRIMARY KEY, haul INTEGER NOT NULL REFERENCES hauls,
    item INTEGER NOT NULL REFERENCES items, count INTEGER, slot INTEGER);
CREATE INDEX IF NOT EXISTS piles_haul ON piles(haul);
PRAGMA user_version=6;
"""

# Première bêta : garder personnages et relevés d'XP.
FROM_1 = """
BEGIN;
DROP TABLE stays;
DROP TABLE runs;
ALTER TABLE characters ADD COLUMN title TEXT;
ALTER TABLE readings DROP COLUMN target;
PRAGMA user_version=2;
COMMIT;
"""
# Tout ce qui vient de Client.txt sera relu : la beta.3 attribuait mal certaines connexions.
FROM_2 = """
BEGIN;
DELETE FROM marks;
DELETE FROM stays;
DELETE FROM runs;
DELETE FROM settings WHERE key='history';
UPDATE settings SET value=json_object('character', json_extract(value, '$.character')) WHERE key='tracker';
PRAGMA user_version=6;
COMMIT;
"""
# Séparer le nom trouvé de celui choisi par le joueur.
FROM_3 = """
BEGIN;
ALTER TABLE items ADD COLUMN found TEXT;
PRAGMA user_version=4;
COMMIT;
"""
# Garder la case de chaque pile, pour voir celles qui restent dans le sac.
FROM_4 = """
BEGIN;
ALTER TABLE piles ADD COLUMN slot INTEGER;
PRAGMA user_version=5;
COMMIT;
"""


class Store:
    def __init__(self, path):
        self.db = sqlite3.connect(path)
        self.db.row_factory = sqlite3.Row
        version = self.db.execute("PRAGMA user_version").fetchone()[0]
        beta = self.row("SELECT 1 FROM sqlite_master WHERE name='stays'")
        if beta and version < 2:
            self.db.executescript(FROM_1)
        if version == 3 and self.row("SELECT 1 FROM sqlite_master WHERE name='items'"):
            self.db.executescript(FROM_3)
        if version in (3, 4) and self.row("SELECT 1 FROM sqlite_master WHERE name='piles'"):
            self.db.executescript(FROM_4)
        if beta and version < 6:  # relire le passé, pour y trouver les fermetures du jeu
            self.db.execute("DELETE FROM settings WHERE key='history'")
        self.db.executescript(SCHEMA)
        if beta and version < 3:
            self.db.executescript(FROM_2)

    def rows(self, sql, *args):
        return self.db.execute(sql, args).fetchall()

    def row(self, sql, *args):
        return self.db.execute(sql, args).fetchone()

    def get(self, key, default=None):
        row = self.row("SELECT value FROM settings WHERE key=?", key)
        return json.loads(row["value"]) if row else default

    def set(self, key, value):
        self.db.execute("REPLACE INTO settings VALUES(?,?)", (key, json.dumps(value)))
