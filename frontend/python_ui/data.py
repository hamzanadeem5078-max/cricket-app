"""Replaceable, process-local demo data. No database or API calls."""

from dataclasses import dataclass, replace
from threading import RLock
from typing import Protocol


@dataclass(frozen=True)
class Player:
    id: int
    name: str
    role: str
    active: bool = True


@dataclass(frozen=True)
class Match:
    id: int
    season: str
    name: str
    date: str
    locked: bool = False


@dataclass(frozen=True)
class Score:
    runs: int
    wickets: int


class DataError(ValueError):
    pass


class Adapter(Protocol):
    def players(self) -> list[Player]: ...
    def seasons(self) -> tuple[str, ...]: ...
    def history(self, player: int, season: str) -> list[tuple[Match, Score | None]]: ...
    def save(
        self, player: int, match: int, score: Score, *, fail: bool = False
    ) -> None: ...
    def add(self, name: str, role: str) -> Player: ...
    def deactivate(self, player: int) -> None: ...


class DemoAdapter:
    def __init__(self) -> None:
        self._lock = RLock()
        self._players = {
            p.id: p
            for p in [
                Player(1, "Ayaan Malik", "All-rounder"),
                Player(2, "Hamza Ali", "Batter"),
                Player(3, "Zain Khan", "Bowler"),
                Player(4, "Bilal Ahmed", "All-rounder"),
                Player(5, "Saad Raza", "Batter", False),
            ]
        }
        self._matches = [
            Match(1, "2026", "Falcons vs Eagles", "2026-12-08"),
            Match(2, "2026", "Falcons vs Royals", "2026-12-01", True),
            Match(3, "2025", "Falcons vs Eagles", "2025-11-14", True),
        ]
        self._scores = {
            (1, 1): Score(24, 2),
            (1, 2): Score(30, 1),
            (2, 1): Score(40, 0),
            (2, 2): Score(25, 0),
            (3, 1): Score(10, 3),
            (3, 2): Score(8, 2),
            (4, 1): Score(22, 1),
            (4, 2): Score(32, 2),
            (1, 3): Score(46, 2),
            (2, 3): Score(31, 0),
        }

    def players(self) -> list[Player]:
        with self._lock:
            return list(self._players.values())

    def seasons(self) -> tuple[str, ...]:
        return ("2026", "2025", "2024")

    def history(self, player: int, season: str) -> list[tuple[Match, Score | None]]:
        with self._lock:
            return [
                (m, self._scores.get((player, m.id)))
                for m in self._matches
                if m.season == season
            ]

    def save(
        self, player: int, match: int, score: Score, *, fail: bool = False
    ) -> None:
        with self._lock:
            p = self._players.get(player)
            m = next((m for m in self._matches if m.id == match), None)
            if not p or not m or not p.active or m.locked:
                raise DataError("This demo record is read-only.")
            if any(type(n) is not int or n < 0 for n in (score.runs, score.wickets)):
                raise DataError("Scores must be non-negative whole numbers.")
            if score.runs > 9999 or score.wickets > 10:
                raise DataError("Score exceeds demo limits.")
            if fail:
                raise DataError(
                    "Simulated save failure. Nothing was changed; try again."
                )
            self._scores[player, match] = score

    def add(self, name: str, role: str) -> Player:
        name = name.strip()
        if not 1 <= len(name) <= 100 or role not in (
            "Batter",
            "Bowler",
            "All-rounder",
            "Wicketkeeper",
        ):
            raise DataError("Enter a name (1–100 characters) and a valid role.")
        with self._lock:
            p = Player(max(self._players, default=0) + 1, name, role)
            self._players[p.id] = p
            return p

    def deactivate(self, player: int) -> None:
        with self._lock:
            self._players[player] = replace(self._players[player], active=False)


def totals(data: Adapter, player: int, season: str) -> tuple[Score, int]:
    scores = [s for _, s in data.history(player, season) if s is not None]
    return Score(sum(s.runs for s in scores), sum(s.wickets for s in scores)), len(
        scores
    )


def leaderboard(
    data: Adapter, season: str, metric: str
) -> list[tuple[int, Player, Score, int]]:
    # Proposed competition ranking: equal scores share rank, then alphabetical display.
    rows = [(p, *totals(data, p.id, season)) for p in data.players()]
    rows = sorted(
        (row for row in rows if row[2]),
        key=lambda row: (-getattr(row[1], metric), row[0].name.casefold(), row[0].id),
    )
    result = []
    previous = None
    rank = 0
    for position, (player, score, count) in enumerate(rows, 1):
        value = getattr(score, metric)
        if value != previous:
            rank = position
        result.append((rank, player, score, count))
        previous = value
    return result
