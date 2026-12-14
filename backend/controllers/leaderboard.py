from dataclasses import asdict
from typing import cast

from flask import request

from ..models import ApiError
from ..repository import Repository
from ..services.leaderboards import Metric, rankings
from ..services.scoring import get_season


def leaderboard_response(repo: Repository) -> dict:
    season = get_season(repo, request.args.get("season", repo.seasons()[0]))
    metric = request.args.get("metric", "runs")
    if metric not in ("runs", "wickets"):
        raise ApiError(
            400,
            "validation_error",
            "Unknown leaderboard metric.",
            {"metric": "Choose runs or wickets."},
        )
    return {
        "season": season,
        "metric": metric,
        "rows": [
            {"rank": rank, "player": asdict(player), **asdict(score), "count": count}
            for rank, player, score, count in rankings(
                repo, season, cast(Metric, metric)
            )
        ],
    }
