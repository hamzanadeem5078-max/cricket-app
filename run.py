"""Run both local services with a shared, server-side scorer token."""

import os
from secrets import token_urlsafe
from threading import Thread

from werkzeug.serving import make_server

from backend.main import create_app as api_app
from backend.middleware import local_identity_provider
from backend.sqlite_repository import SQLiteRepository
from frontend.python_ui.api import ApiAdapter
from frontend.python_ui.app import create_app as ui_app


def main():
    token = os.getenv("CRICKET_SCORER_TOKEN") or token_urlsafe()
    repo = SQLiteRepository(os.getenv("CRICKET_DB", "cricket.sqlite3"))
    api = api_app(repo, local_identity_provider(token))
    server = make_server("127.0.0.1", int(os.getenv("CRICKET_API_PORT", "8001")), api)
    thread = Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        ui = ui_app(ApiAdapter(server.server_port, token))
        ui.config["TRUSTED_HOSTS"] = ["127.0.0.1", "localhost"]
        ui.run(
            host="127.0.0.1",
            port=int(os.getenv("CRICKET_UI_PORT", "8000")),
            debug=False,
            use_reloader=False,
        )
    finally:
        server.shutdown()
        thread.join()
        server.server_close()
        repo.close()


if __name__ == "__main__":
    main()
