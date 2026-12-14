from ..models import ApiError, Match, Player, Score
from ..repository import Repository


def get_player(repo: Repository, player_id: int) -> Player:
    player = repo.player(player_id)
    if player is None:
        raise ApiError(404, "player_not_found", "Player not found.")
    return player


def get_match(repo: Repository, match_id: int) -> Match:
    match = repo.match(match_id)
    if match is None:
        raise ApiError(404, "match_not_found", "Match not found.")
    return match


def get_season(repo: Repository, season: str) -> str:
    if season not in repo.seasons():
        raise ApiError(404, "season_not_found", "Season not found.")
    return season


def player_fields(body: dict) -> tuple[str, str]:
    name = body.get("name")
    role = body.get("role")
    errors = {}
    if not isinstance(name, str) or not 1 <= len(name.strip()) <= 100:
        errors["name"] = "Enter a name of 1 to 100 characters."
    if role not in ("Batter", "Bowler", "All-rounder", "Wicketkeeper"):
        errors["role"] = "Select a valid cricket role."
    if errors:
        raise ApiError(400, "validation_error", "Check the highlighted fields.", errors)
    return str(name).strip(), str(role)


def save_score(repo: Repository, player_id: int, match_id: int, body: dict) -> Score:
    with repo.transaction():
        player = get_player(repo, player_id)
        match = get_match(repo, match_id)
        if match.locked:
            raise ApiError(409, "match_finalized", "This match is finalized.")
        if not player.active:
            raise ApiError(409, "player_inactive", "This player is inactive.")

        errors = {}
        for field, maximum in (("runs", 9999), ("wickets", 10)):
            value = body.get(field)
            if type(value) is not int or not 0 <= value <= maximum:
                errors[field] = f"Enter a whole number from 0 to {maximum}."
        if errors:
            raise ApiError(
                400, "validation_error", "Check the highlighted fields.", errors
            )

        score = Score(body["runs"], body["wickets"])
        repo.put_score(player_id, match_id, score)
        return score
