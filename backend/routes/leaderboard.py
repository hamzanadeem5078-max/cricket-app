from flask import Blueprint

from ..controllers.leaderboard import leaderboard_response
from ..repository import Repository


def leaderboard_routes(repo: Repository) -> Blueprint:
    routes = Blueprint("leaderboards", __name__, url_prefix="/api")

    @routes.get("/leaderboards")
    def leaderboard() -> dict:
        return leaderboard_response(repo)

    return routes
