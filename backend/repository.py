from collections.abc import Iterable, Iterator
from contextlib import AbstractContextManager, contextmanager
from dataclasses import replace
from threading import RLock
from typing import Protocol

from .models import Match, Player, Score


class Repository(Protocol):
    def transaction(self) -> AbstractContextManager[None]: ...
    def players(self) -> list[Player]: ...
    def player(self, player_id: int) -> Player | None: ...
    def add_player(self, name: str, role: str) -> Player: ...
    def deactivate(self, player: Player) -> Player: ...
    def seasons(self) -> tuple[str, ...]: ...
    def matches(self, season: str | None = None) -> list[Match]: ...
    def match(self, match_id: int) -> Match | None: ...
    def add_match(self, name: str, date: str) -> Match: ...
    def finalize(self, match: Match) -> Match: ...
    def score(self, player_id: int, match_id: int) -> Score | None: ...
    def put_score(self, player_id: int, match_id: int, score: Score) -> None: ...
    def season_scores(self, season: str) -> list[tuple[int, Score]]: ...


class MemoryRepository:
    """Use transaction() around each group of related reads and writes."""

    def __init__(
        self,
        seasons: tuple[str, ...],
        players: Iterable[Player] = (),
        matches: Iterable[Match] = (),
        scores: dict[tuple[int, int], Score] | None = None,
    ) -> None:
        self._lock = RLock()
        self._seasons = seasons
        self._players = {player.id: player for player in players}
        self._matches = {match.id: match for match in matches}
        self._scores = dict(scores or {})
        self._next_player = max(self._players, default=0) + 1

    @contextmanager
    def transaction(self) -> Iterator[None]:
        with self._lock:
            yield

    def players(self) -> list[Player]:
        return list(self._players.values())

    def player(self, player_id: int) -> Player | None:
        return self._players.get(player_id)

    def add_player(self, name: str, role: str) -> Player:
        player = Player(self._next_player, name, role)
        self._players[player.id] = player
        self._next_player += 1
        return player

    def deactivate(self, player: Player) -> Player:
        updated = replace(player, active=False)
        self._players[player.id] = updated
        return updated

    def seasons(self) -> tuple[str, ...]:
        return self._seasons

    def matches(self, season: str | None = None) -> list[Match]:
        return [
            m for m in self._matches.values() if season is None or m.season == season
        ]

    def match(self, match_id: int) -> Match | None:
        return self._matches.get(match_id)

    def add_match(self, name: str, date: str) -> Match:
        record = Match(max(self._matches, default=0) + 1, date[:4], name, date)
        self._matches[record.id] = record
        self._seasons = tuple(
            sorted(set(self._seasons) | {record.season}, reverse=True)
        )
        return record

    def finalize(self, match: Match) -> Match:
        updated = replace(match, locked=True)
        self._matches[match.id] = updated
        return updated

    def score(self, player_id: int, match_id: int) -> Score | None:
        return self._scores.get((player_id, match_id))

    def put_score(self, player_id: int, match_id: int, score: Score) -> None:
        self._scores[player_id, match_id] = score

    def season_scores(self, season: str) -> list[tuple[int, Score]]:
        match_ids = {match.id for match in self.matches(season)}
        return [
            (player_id, score)
            for (player_id, match_id), score in self._scores.items()
            if match_id in match_ids
        ]


def demo_repository() -> MemoryRepository:
    return MemoryRepository(
        ("2026", "2025", "2024"),
        [
            Player(1, "Ayaan Malik", "All-rounder"),
            Player(2, "Hamza Ali", "Batter"),
            Player(3, "Zain Khan", "Bowler"),
            Player(4, "Bilal Ahmed", "All-rounder"),
            Player(5, "Saad Raza", "Batter", False),
        ],
        [
            Match(1, "2026", "Falcons vs Eagles", "2026-12-08"),
            Match(2, "2026", "Falcons vs Royals", "2026-12-01", True),
            Match(3, "2025", "Falcons vs Eagles", "2025-11-14", True),
        ],
        {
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
        },
    )
