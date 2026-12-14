import json
import os
import socket
import subprocess
import sys
from pathlib import Path
from secrets import token_urlsafe
from time import monotonic, sleep
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen


def test_module_entry_point_over_http(tmp_path):
    with socket.socket() as port_socket:
        port_socket.bind(("127.0.0.1", 0))
        port = port_socket.getsockname()[1]

    token = token_urlsafe()
    log = tmp_path / "server.log"
    with log.open("wb") as stream:
        process = subprocess.Popen(
            [sys.executable, "-m", "backend.main"],
            cwd=Path(__file__).resolve().parents[2],
            env={
                **os.environ,
                "CRICKET_DB": str(tmp_path / "test.sqlite3"),
                "CRICKET_API_PORT": str(port),
                "CRICKET_SCORER_TOKEN": token,
            },
            stdout=stream,
            stderr=subprocess.STDOUT,
        )

    def call(path, *, method="GET", body=None, authorized=False):
        headers = {"Content-Type": "application/json"}
        if authorized:
            headers["Authorization"] = f"Bearer {token}"
        req = Request(
            f"http://127.0.0.1:{port}/api{path}",
            data=json.dumps(body).encode() if body is not None else None,
            headers=headers,
            method=method,
        )
        try:
            response = urlopen(req, timeout=2)
        except HTTPError as error:
            response = error
        with response:
            assert response.headers.get_content_type() == "application/json"
            return response.status, json.load(response)

    try:
        deadline = monotonic() + 10
        while True:
            try:
                status, match = call("/matches/1")
                break
            except URLError:
                if process.poll() is not None or monotonic() > deadline:
                    raise AssertionError(log.read_text(errors="replace")) from None
                sleep(0.1)

        assert status == 200
        assert match == {
            "id": 1,
            "season": "2026",
            "name": "Falcons vs Eagles",
            "date": "2026-12-08",
            "locked": False,
        }
        path = "/players/1/matches/1"
        assert call(path)[1]["score"] == {"runs": 24, "wickets": 2}
        correction = {"runs": 42, "wickets": 4}
        status, rejection = call(path, method="PUT", body=correction)
        assert (status, rejection["error"]["code"]) == (401, "authentication_required")
        assert call(path)[1]["score"] == {"runs": 24, "wickets": 2}
        assert call(path, method="PUT", body=correction, authorized=True) == (
            200,
            {"player_id": 1, "match_id": 1, "score": correction},
        )
        status, record = call(path)
        assert (
            status == 200 and record["score"] == correction and record["match"] == match
        )
        assert record["player"] == {
            "id": 1,
            "name": "Ayaan Malik",
            "role": "All-rounder",
            "active": True,
        }
        status, board = call("/leaderboards?season=2026&metric=runs")
        assert status == 200
        assert (board["season"], board["metric"]) == ("2026", "runs")
        assert board["rows"][0] == {
            "rank": 1,
            "player": record["player"],
            "runs": 72,
            "wickets": 5,
            "count": 2,
        }
        assert call("/matches/1/finalize", method="POST", authorized=True)[1]["locked"]
        status, locked = call(
            path, method="PUT", body={"runs": 99, "wickets": 4}, authorized=True
        )
        assert (status, locked["error"]["code"]) == (409, "match_finalized")
        assert call(path)[1]["score"] == correction
        print(
            "HTTP startup: read 24/2, saved and read 42/4, ranked 72/5, rejected stale edit."
        )
    finally:
        if process.poll() is None:
            process.terminate()
        process.wait(timeout=10)
