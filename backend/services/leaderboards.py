from collections import defaultdict
from typing import Literal

from ..models import Player, Score
from ..repository import Repository

Metric = Literal["runs", "wickets"]


def rankings(
    repo: Repository, season: str, metric: Metric
) -> list[tuple[int, Player, Score, int]]:
    with repo.transaction():
        players = {player.id: player for player in repo.players()}
        scores = repo.season_scores(season)

    grouped: dict[int, list[Score]] = defaultdict(list)
    for player_id, score in scores:
        grouped[player_id].append(score)
    rows = [
        (
            players[player_id],
            Score(sum(s.runs for s in entries), sum(s.wickets for s in entries)),
            len(entries),
        )
        for player_id, entries in grouped.items()
    ]
    rows.sort(
        key=lambda row: (-getattr(row[1], metric), row[0].name.casefold(), row[0].id)
    )

    ranked = []
    previous = None
    rank = 0
    for position, (player, score, count) in enumerate(rows, 1):
        value = getattr(score, metric)
        if value != previous:
            rank = position
        ranked.append((rank, player, score, count))
        previous = value
    return ranked
