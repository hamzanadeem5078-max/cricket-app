import sqlite3
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import astuple, replace
from threading import RLock

from .models import Match, Player, Score
from .repository import demo_repository


class SQLiteRepository:
    """Serialize local requests and check locks in the same transaction as writes."""

    def __init__(self, path: str):
        self._lock = RLock()
        self.db = sqlite3.connect(path, check_same_thread=False, isolation_level=None)
        self.db.execute("PRAGMA foreign_keys=ON")
        with self.transaction():
            if self.db.execute("PRAGMA user_version").fetchone()[0] == 0:
                self._initialize()

    def close(self) -> None:
        self.db.close()

    @contextmanager
    def transaction(self) -> Iterator[None]:
        with self._lock, self.db:
            self.db.execute("BEGIN IMMEDIATE")
            yield

    def _initialize(self) -> None:
        self.db.execute("CREATE TABLE seasons(year TEXT PRIMARY KEY)")
        self.db.execute("""CREATE TABLE players(
            id INTEGER PRIMARY KEY, name TEXT NOT NULL, role TEXT NOT NULL,
            active INTEGER NOT NULL DEFAULT 1)""")
        self.db.execute("""CREATE TABLE matches(
            id INTEGER PRIMARY KEY, season TEXT NOT NULL REFERENCES seasons(year),
            name TEXT NOT NULL, date TEXT NOT NULL, locked INTEGER NOT NULL DEFAULT 0)""")
        self.db.execute("""CREATE TABLE scores(
            player_id INTEGER REFERENCES players(id), match_id INTEGER REFERENCES matches(id),
            runs INTEGER NOT NULL CHECK(runs BETWEEN 0 AND 9999),
            wickets INTEGER NOT NULL CHECK(wickets BETWEEN 0 AND 10),
            PRIMARY KEY(player_id,match_id))""")
        seed = demo_repository()
        self.db.executemany(
            "INSERT INTO seasons VALUES (?)", [(s,) for s in seed.seasons()]
        )
        self.db.executemany(
            "INSERT INTO players VALUES (?,?,?,?)", map(astuple, seed.players())
        )
        self.db.executemany(
            "INSERT INTO matches VALUES (?,?,?,?,?)", map(astuple, seed.matches())
        )
        for p in seed.players():
            for m in seed.matches():
                if score := seed.score(p.id, m.id):
                    self.put_score(p.id, m.id, score)
        self.db.execute("PRAGMA user_version=1")

    def seasons(self) -> tuple[str, ...]:
        with self._lock:
            return tuple(
                row[0]
                for row in self.db.execute(
                    "SELECT year FROM seasons ORDER BY year DESC"
                )
            )

    def players(self) -> list[Player]:
        return [
            Player(i, n, r, bool(a))
            for i, n, r, a in self.db.execute("SELECT * FROM players ORDER BY id")
        ]

    def player(self, player_id: int) -> Player | None:
        row = self.db.execute(
            "SELECT * FROM players WHERE id=?", (str(player_id),)
        ).fetchone()
        return Player(row[0], row[1], row[2], active=bool(row[3])) if row else None

    def add_player(self, name: str, role: str) -> Player:
        key = self.db.execute(
            "INSERT INTO players(name,role) VALUES (?,?)", (name, role)
        ).lastrowid
        assert key is not None
        return Player(key, name, role)

    def deactivate(self, player: Player) -> Player:
        self.db.execute("UPDATE players SET active=0 WHERE id=?", (player.id,))
        return replace(player, active=False)

    def matches(self, season: str | None = None) -> list[Match]:
        rows = self.db.execute(
            "SELECT * FROM matches WHERE ? IS NULL OR season=? ORDER BY date DESC,id DESC",
            (season, season),
        )
        return [Match(i, s, n, d, bool(locked)) for i, s, n, d, locked in rows]

    def match(self, match_id: int) -> Match | None:
        row = self.db.execute(
            "SELECT * FROM matches WHERE id=?", (str(match_id),)
        ).fetchone()
        return (
            Match(row[0], row[1], row[2], row[3], locked=bool(row[4])) if row else None
        )

    def add_match(self, name: str, date: str) -> Match:
        season = date[:4]
        self.db.execute("INSERT OR IGNORE INTO seasons VALUES (?)", (season,))
        key = self.db.execute(
            "INSERT INTO matches(season,name,date) VALUES (?,?,?)", (season, name, date)
        ).lastrowid
        assert key is not None
        return Match(key, season, name, date)

    def finalize(self, match: Match) -> Match:
        self.db.execute("UPDATE matches SET locked=1 WHERE id=?", (match.id,))
        return replace(match, locked=True)

    def score(self, player_id: int, match_id: int) -> Score | None:
        row = self.db.execute(
            "SELECT runs,wickets FROM scores WHERE player_id=? AND match_id=?",
            (player_id, match_id),
        ).fetchone()
        return Score(*row) if row else None

    def put_score(self, player_id: int, match_id: int, score: Score) -> None:
        self.db.execute(
            """INSERT INTO scores VALUES (?,?,?,?)
            ON CONFLICT(player_id,match_id) DO UPDATE SET runs=excluded.runs,wickets=excluded.wickets""",
            (player_id, match_id, score.runs, score.wickets),
        )

    def season_scores(self, season: str) -> list[tuple[int, Score]]:
        rows = self.db.execute(
            """SELECT player_id,runs,wickets FROM scores
            JOIN matches ON matches.id=scores.match_id WHERE season=?""",
            (season,),
        )
        return [(i, Score(r, w)) for i, r, w in rows]
