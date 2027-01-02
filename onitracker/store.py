"""Base SQLite locale : une par jeu, et les réglages communs dans celle nommée shared."""

import json
import sqlite3

from .game import level_of

# Réglages propres à chaque jeu. Les autres (touches, sons, rappels, fenêtre...) valent pour les deux.
OWN = {"dismissed", "found", "history", "ignored", "league", "log", "reduced", "tracker", "unknown"}
SETTINGS = "settings(key TEXT PRIMARY KEY, value TEXT NOT NULL)"
SCHEMA = f"""
CREATE TABLE IF NOT EXISTS {SETTINGS};
CREATE TABLE IF NOT EXISTS characters(
    id INTEGER PRIMARY KEY, name TEXT NOT NULL, league TEXT NOT NULL, title TEXT,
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
-- Un relevé de loot, et ses piles. dropped : 1 si le joueur a supprimé ce loot, qui dit encore ce qui était dans le sac. count NULL : quantité illisible, à compléter. slot NULL : relevé d'avant la beta.20.
CREATE TABLE IF NOT EXISTS hauls(
    id INTEGER PRIMARY KEY, character INTEGER NOT NULL REFERENCES characters,
    at REAL NOT NULL, dropped INTEGER);
CREATE INDEX IF NOT EXISTS hauls_time ON hauls(character, at);
CREATE TABLE IF NOT EXISTS piles(
    id INTEGER PRIMARY KEY, haul INTEGER NOT NULL REFERENCES hauls,
    item INTEGER NOT NULL REFERENCES items, count INTEGER, slot INTEGER);
CREATE INDEX IF NOT EXISTS piles_haul ON piles(haul);
-- Un relevé des currency de la ligue, stash et sac. value : leur valeur en divines ; gain : son écart avec le précédent ;
-- prices : ligue des prix utilisés, NULL avant la beta.45 ; free : 1 si tous les objets des cases libres du stash ont été
-- reconnus, 0 sinon, NULL si elles n'ont pas été lues, comme avant la beta.58.
CREATE TABLE IF NOT EXISTS stocks(
    id INTEGER PRIMARY KEY, league TEXT NOT NULL, at REAL NOT NULL, value REAL NOT NULL, gain REAL, prices TEXT, free INTEGER);
CREATE INDEX IF NOT EXISTS stocks_time ON stocks(league, at);
-- Quantités qui ont changé à ce relevé. NULL : quantité illisible.
CREATE TABLE IF NOT EXISTS holdings(
    stock INTEGER NOT NULL REFERENCES stocks, name TEXT NOT NULL, stash INTEGER, bag INTEGER, PRIMARY KEY(stock, name));
-- Or du joueur, commun aux personnages d'une ligue.
CREATE TABLE IF NOT EXISTS golds(id INTEGER PRIMARY KEY, league TEXT NOT NULL, at REAL NOT NULL, count INTEGER NOT NULL);
CREATE INDEX IF NOT EXISTS golds_time ON golds(league, at);
-- Personnages avec leur niveau : celui de la dernière montée ou du dernier relevé d'XP, NULL s'il n'y en a pas.
CREATE TEMP VIEW people AS SELECT id, name, league, title, (SELECT level FROM (
    SELECT at, level FROM marks WHERE character=characters.id AND level IS NOT NULL
    UNION ALL SELECT at, level_of(total) FROM readings WHERE character=characters.id
    ORDER BY at DESC LIMIT 1)) AS level FROM characters;
PRAGMA user_version=8;
"""


SHARED = "onitracker.db"  # base qui garde aussi les réglages communs aux deux jeux


class Store:
    def __init__(self, path, shared=None):
        self.db, self.shared = sqlite3.connect(path), "main"
        self.db.row_factory = sqlite3.Row
        self.db.create_function("level_of", 1, level_of)
        self.db.executescript(SCHEMA)
        # Base d'avant la beta.45, 58 ou 59.
        for table, column, kind in (("stocks", "prices", "TEXT"), ("stocks", "free", "INTEGER"), ("hauls", "dropped", "INTEGER")):
            if not self.row("SELECT 1 FROM pragma_table_info(?) WHERE name=?", table, column):
                self.db.execute(f"ALTER TABLE {table} ADD {column} {kind}")
        if shared and shared != path:
            self.shared = "shared"
            self.db.execute("ATTACH ? AS shared", (str(shared),))
            self.db.execute(f"CREATE TABLE IF NOT EXISTS shared.{SETTINGS}")

    def table(self, key):
        return f"{'main' if key in OWN else self.shared}.settings"

    def rows(self, sql, *args):
        return self.db.execute(sql, args).fetchall()

    def row(self, sql, *args):
        return self.db.execute(sql, args).fetchone()

    def get(self, key, default=None):
        row = self.row(f"SELECT value FROM {self.table(key)} WHERE key=?", key)
        return json.loads(row["value"]) if row else default

    def set(self, key, value):
        self.db.execute(f"REPLACE INTO {self.table(key)} VALUES(?,?)", (key, json.dumps(value)))
