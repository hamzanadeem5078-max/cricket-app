"""Server-side client for the local scoring API."""

import json
from http.client import HTTPConnection, HTTPException

from .data import DataError, Match, Player, Score


class ApiAdapter:
    def __init__(self, port: int, token: str):
        self.port = port
        self._token = token

    def call(self, path: str, method: str = "GET", body: dict | None = None) -> dict:
        connection = HTTPConnection("127.0.0.1", self.port, timeout=5)
        headers = {"Content-Type": "application/json"}
        if method != "GET":
            headers["Authorization"] = f"Bearer {self._token}"
        try:
            connection.request(
                method,
                "/api/" + path,
                json.dumps(body) if body is not None else None,
                headers,
            )
            response = connection.getresponse()
            result = json.load(response)
            if response.status >= 400:
                error = result["error"]
                raise DataError(" ".join(error["fields"].values()) or error["message"])
            return result
        except (OSError, HTTPException, json.JSONDecodeError) as exc:
            raise DataError(
                "Scoring API unavailable. Check the connection and reload to verify saved changes."
            ) from exc
        finally:
            connection.close()

    def players(self) -> list[Player]:
        return [Player(**p) for p in self.call("players")["players"]]

    def seasons(self) -> tuple[str, ...]:
        return tuple(self.call("seasons")["seasons"])

    def history(self, player: int, season: str) -> list[tuple[Match, Score | None]]:
        rows = self.call(f"players/{player}?season={season}")["history"]
        return [
            (Match(**r["match"]), Score(**r["score"]) if r["score"] else None)
            for r in rows
        ]

    def rankings(
        self, season: str, metric: str
    ) -> list[tuple[int, Player, Score, int]]:
        rows = self.call(f"leaderboards?season={season}&metric={metric}")["rows"]
        return [
            (
                r["rank"],
                Player(**r["player"]),
                Score(r["runs"], r["wickets"]),
                r["count"],
            )
            for r in rows
        ]

    def save(
        self, player: int, match: int, score: Score, *, fail: bool = False
    ) -> None:
        self.call(
            f"players/{player}/matches/{match}",
            "PUT",
            {"runs": score.runs, "wickets": score.wickets},
        )

    def add(self, name: str, role: str) -> Player:
        return Player(**self.call("players", "POST", {"name": name, "role": role}))

    def deactivate(self, player: int) -> None:
        self.call(f"players/{player}/deactivate", "POST")
