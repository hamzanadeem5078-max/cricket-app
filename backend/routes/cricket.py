from dataclasses import asdict
from datetime import date

from flask import Blueprint, request

from ..middleware import IdentityProvider, require_scorer
from ..models import ApiError
from ..repository import Repository
from ..services.scoring import (
    get_match,
    get_player,
    get_season,
    player_fields,
    save_score,
)


def json_object() -> dict:
    body = request.get_json()
    if not isinstance(body, dict):
        raise ApiError(400, "validation_error", "Send a JSON object.")
    return body


def cricket_routes(repo: Repository, provider: IdentityProvider) -> Blueprint:
    routes = Blueprint("cricket", __name__, url_prefix="/api")

    @routes.get("/players")
    def players() -> dict:
        active = request.args.get("active")
        if active not in (None, "true", "false"):
            raise ApiError(
                400,
                "validation_error",
                "Unknown active filter.",
                {"active": "Choose true or false."},
            )
        query = request.args.get("q", "").strip().casefold()
        with repo.transaction():
            roster = repo.players()
        return {
            "players": [
                asdict(player)
                for player in roster
                if (active is None or player.active == (active == "true"))
                and query in player.name.casefold()
            ]
        }

    @routes.post("/players")
    def add_player() -> tuple[dict, int, dict[str, str]]:
        require_scorer(provider)
        name, role = player_fields(json_object())
        with repo.transaction():
            player = repo.add_player(name, role)
        return asdict(player), 201, {"Location": f"/api/players/{player.id}"}

    @routes.get("/players/<int:player_id>")
    def player_profile(player_id: int) -> dict:
        with repo.transaction():
            player = get_player(repo, player_id)
            season = get_season(repo, request.args.get("season", repo.seasons()[0]))
            history = [
                (match, repo.score(player_id, match.id))
                for match in repo.matches(season)
            ]
        scores = [score for _, score in history if score is not None]
        return {
            "player": asdict(player),
            "season": season,
            "runs": sum(score.runs for score in scores),
            "wickets": sum(score.wickets for score in scores),
            "count": len(scores),
            "history": [
                {"match": asdict(match), "score": asdict(score) if score else None}
                for match, score in history
            ],
        }

    @routes.post("/players/<int:player_id>/deactivate")
    def deactivate(player_id: int) -> dict:
        require_scorer(provider)
        with repo.transaction():
            return asdict(repo.deactivate(get_player(repo, player_id)))

    @routes.get("/seasons")
    def seasons() -> dict:
        return {"seasons": repo.seasons()}

    @routes.post("/matches")
    def add_match():
        require_scorer(provider)
        body = json_object()
        name, day = body.get("name"), body.get("date")
        errors = {}
        if not isinstance(name, str) or not 1 <= len(name.strip()) <= 100:
            errors["name"] = "Enter a match name of 1 to 100 characters."
        try:
            if not isinstance(day, str) or date.fromisoformat(day).isoformat() != day:
                raise ValueError
        except ValueError:
            errors["date"] = "Enter a valid date in YYYY-MM-DD format."
        if errors:
            raise ApiError(400, "validation_error", "Check match details.", errors)
        with repo.transaction():
            match = repo.add_match(str(name).strip(), str(day))
        return asdict(match), 201, {"Location": f"/api/matches/{match.id}"}

    @routes.get("/matches")
    def matches() -> dict:
        season = request.args.get("season")
        with repo.transaction():
            if season is not None:
                get_season(repo, season)
            return {"matches": [asdict(match) for match in repo.matches(season)]}

    @routes.get("/matches/<int:match_id>")
    def match_detail(match_id: int) -> dict:
        with repo.transaction():
            return asdict(get_match(repo, match_id))

    @routes.post("/matches/<int:match_id>/finalize")
    def finalize(match_id: int) -> dict:
        require_scorer(provider)
        with repo.transaction():
            return asdict(repo.finalize(get_match(repo, match_id)))

    @routes.get("/players/<int:player_id>/matches/<int:match_id>")
    def score_detail(player_id: int, match_id: int) -> dict:
        with repo.transaction():
            player = get_player(repo, player_id)
            match = get_match(repo, match_id)
            score = repo.score(player_id, match_id)
        return {
            "player": asdict(player),
            "match": asdict(match),
            "score": asdict(score) if score else None,
        }

    @routes.put("/players/<int:player_id>/matches/<int:match_id>")
    def edit_score(player_id: int, match_id: int) -> dict:
        require_scorer(provider)
        score = save_score(repo, player_id, match_id, json_object())
        return {"player_id": player_id, "match_id": match_id, "score": asdict(score)}

    return routes
