"""Transformer les événements du journal en moments de jeu et en maps."""

from . import currency, game, gamelog

REOPEN = 12 * 3600  # au-delà, un même numéro d'instance désigne une autre map
IDLE = dict(offset=0, path="", head="", since=0, seen=0, login=0, instance="", zone=None, run=None, stay=None,
            afk=False, paused=False, dnd=False, character=None)


class Tracker:
    """L'état et l'avancement dans le journal sont enregistrés ensemble, avec les données."""

    def __init__(self, store, state=None):
        self.store = store
        self.db = store.db
        self.state = IDLE | (state or store.get("tracker", {}))

    # -- Journal --------------------------------------------------------------

    def poll(self, path):
        """Lire la suite du journal. Renvoie True s'il en reste."""
        state = self.state
        if not state["character"]:
            return False
        head = gamelog.head(path)
        if head and (path, head) != (state["path"], state["head"]):
            if path != state["path"]:
                if head != state["head"]:
                    state["offset"] = gamelog.last_launch(path)
            elif state["head"]:  # journal raccourci, ou effacé puis recommencé. Sinon, état d'avant la beta.59
                state.update(offset=0, since=max(state["since"], state["seen"] + 1))
            state.update(path=path, head=head)
            with self.db:
                self.save()
        events, offset = gamelog.read(path, state["offset"])
        if offset == state["offset"]:
            return False
        with self.db:
            for event in events:
                if event.at >= state["since"]:
                    self.handle(event)
            state["offset"] = offset
            self.save()
        return True

    def handle(self, event):
        state, at = self.state, event.at
        match event.kind:
            case "open":  # jeu relancé après un plantage : s'arrêter à la dernière ligne connue
                self.leave(state["seen"] or at)
            case "close":
                self.leave(at)
                self.db.execute("INSERT OR IGNORE INTO closes VALUES(?)", (at,))
            case "login":
                self.leave(at)
                state["login"] = at
            case "instance":
                state["instance"] = event.values[0]
            case "zone":
                self.enter(at, int(event.values[0]), event.values[1])
            case "name":
                self.rename(event.values[0])
            case "afk_on" | "afk_off":
                self.interrupt(at, afk=event.kind == "afk_on")
            case "dnd_on" | "dnd_off":  # Ne pas déranger : le jeu n'écrit plus ni les niveaux ni les morts
                state["dnd"] = event.kind == "dnd_on"
            case "level" | "death":
                self.signal(event)
        state["seen"] = max(state["seen"], at)

    def enter(self, at, level, area):
        state = self.state
        self.end_stay(at)
        kind = game.played.kind_of(area)
        state["zone"] = dict(kind=kind, name=game.played.title_of(area), level=level)
        state["run"] = self.find_run(at, area) if kind == "map" else None
        state["afk"] = state["dnd"] = False
        self.begin_stay(at)

    def find_run(self, at, area):
        state = self.state
        run = self.store.row(
            "SELECT runs.id, runs.name FROM runs JOIN stays ON run=runs.id "
            "WHERE runs.character=? AND instance=? AND area=? AND started BETWEEN ? AND ? "
            "ORDER BY started DESC LIMIT 1", state["character"], state["instance"], area, at - REOPEN, at)
        if run:
            state["zone"]["name"] = run["name"]
            self.include_side_zones(run["id"], at)
            return run["id"]
        return self.db.execute(
            "INSERT INTO runs(character,instance,area,name,level) VALUES(?,?,?,?,?)",
            (state["character"], state["instance"], area, state["zone"]["name"], state["zone"]["level"])).lastrowid

    def include_side_zones(self, run, at):
        """Une zone annexe entre deux passages dans la même map fait partie de cette map."""
        side = []
        for stay in self.store.rows("SELECT id,kind,run FROM stays WHERE character=? AND started BETWEEN ? AND ? "
                                    "ORDER BY started DESC, id DESC", self.state["character"], at - REOPEN, at):
            if stay["run"] == run:
                self.db.executemany("UPDATE stays SET run=? WHERE id=?", [(run, i) for i in side])
                return
            if stay["kind"] not in ("other", "afk") or stay["run"]:
                return
            side.append(stay["id"])

    def rename(self, name):
        state = self.state
        if state["zone"]:
            state["zone"]["name"] = name
            self.db.execute("UPDATE stays SET name=? WHERE id=?", (name, state["stay"]))
            self.db.execute("UPDATE runs SET name=? WHERE id=?", (name, state["run"]))

    def signal(self, event):
        """Mort ou niveau. Ignorer les coéquipiers ; suivre un autre personnage déjà créé ici."""
        ids = [row["id"] for row in self.store.rows("SELECT id FROM characters WHERE name=? COLLATE NOCASE",
                                                    event.values[0])]
        if self.state["character"] not in ids:
            if len(ids) != 1:
                return
            self.assign(ids[0])
        character, level = self.state["character"], None
        if event.kind == "level":
            title, level = event.values[1], int(event.values[2])
            self.db.execute("UPDATE characters SET title=? WHERE id=? AND NOT EXISTS (SELECT 1 FROM marks WHERE character=? "
                            "AND level IS NOT NULL AND at>?)", (title, character, character, event.at))  # sauf passé repris
        self.db.execute("INSERT INTO marks(character,run,at,level) VALUES(?,?,?,?)",
                        (character, self.state["run"], event.at, level))

    # -- Moments de jeu -------------------------------------------------------

    def begin_stay(self, at):
        state, zone = self.state, self.state["zone"]
        if zone and state["character"] and not state["paused"]:
            state["stay"] = self.db.execute(
                "INSERT INTO stays(character,run,kind,name,started) VALUES(?,?,?,?,?)",
                (state["character"], state["run"], "afk" if state["afk"] else zone["kind"], zone["name"], at)).lastrowid

    def end_stay(self, at):
        self.db.execute("UPDATE stays SET ended=max(started,?) WHERE id=?", (at, self.state["stay"]))
        self.state["stay"] = None

    def leave(self, at):
        self.end_stay(at)
        self.state.update(zone=None, run=None, afk=False, paused=False, dnd=False)

    def interrupt(self, at, **change):
        self.end_stay(at)
        self.state.update(change)
        self.begin_stay(at)

    # -- Actions du joueur ----------------------------------------------------

    def pause(self, at):
        with self.db:
            self.interrupt(at, paused=not self.state["paused"], afk=False)  # cliquer, c'est être là
            self.save()

    def play(self, character):
        with self.db:
            self.assign(character)
            self.save()

    def assign(self, character):
        """Changer de personnage. En jeu, corrige aussi tout ce qui suit la dernière connexion."""
        state = self.state
        if state["zone"]:
            change = character, state["character"], state["login"]
            self.db.execute("UPDATE runs SET character=? WHERE character=? AND id IN "
                            "(SELECT run FROM stays WHERE started>=? UNION SELECT ?)", (*change, state["run"]))  # commencée en pause
            self.db.execute("UPDATE stays SET character=? WHERE character=? AND started>=?", change)
            self.db.execute("UPDATE marks SET character=? WHERE character=? AND at>=?", change)
            for table in ("readings", "hauls"):
                self.db.execute(f"UPDATE {table} SET character=? WHERE character=? AND at>=?", change)
            league, wrong = (self.store.row("SELECT league FROM characters WHERE id=?", who)["league"] for who in change[:2])
            if league != wrong:
                currency.move(self.store, wrong, league, state["login"])
        state["character"] = character

    def forget(self, character):
        """Supprimer un personnage et tout ce qui lui appartient."""
        with self.db:
            self.db.execute("DELETE FROM piles WHERE haul IN (SELECT id FROM hauls WHERE character=?)", (character,))
            for table in ("hauls", "readings", "marks", "stays", "runs"):
                self.db.execute(f"DELETE FROM {table} WHERE character=?", (character,))
            self.db.execute("DELETE FROM characters WHERE id=?", (character,))
            if self.state["character"] == character:
                self.state = IDLE | dict(since=self.state["login"])  # connexion en cours à relire pour le suivant
            self.save()

    def save(self):
        self.store.set("tracker", self.state)
