"""Phase 2 API entry point."""

import os

from flask import Flask

from .middleware import IdentityProvider, install_handlers, local_identity_provider
from .repository import Repository, demo_repository
from .routes.cricket import cricket_routes
from .routes.leaderboard import leaderboard_routes
from .sqlite_repository import SQLiteRepository


def create_app(
    repository: Repository | None = None,
    identity_provider: IdentityProvider | None = None,
) -> Flask:
    app = Flask(__name__)
    app.config["MAX_CONTENT_LENGTH"] = 8192
    repo = repository if repository is not None else demo_repository()
    provider = (
        identity_provider
        if identity_provider is not None
        else local_identity_provider(os.environ.get("CRICKET_SCORER_TOKEN"))
    )
    install_handlers(app)
    app.register_blueprint(cricket_routes(repo, provider))
    app.register_blueprint(leaderboard_routes(repo))
    return app


if __name__ == "__main__":
    create_app(SQLiteRepository(os.getenv("CRICKET_DB", "cricket.sqlite3"))).run(
        host="127.0.0.1",
        port=int(os.environ.get("CRICKET_API_PORT", "8001")),
        debug=False,
        use_reloader=False,
    )
