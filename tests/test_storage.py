from concurrent.futures import ThreadPoolExecutor

import pytest

from backend.main import create_app
from backend.middleware import local_identity_provider
from backend.sqlite_repository import SQLiteRepository


def test_sqlite_transactions(tmp_path):
    db = str(tmp_path / "test.sqlite3")
    repo = SQLiteRepository(db)
    try:
        with pytest.raises(RuntimeError), repo.transaction():
            repo.add_player("Rollback", "Batter")
            raise RuntimeError

        def add(n):
            with repo.transaction():
                return repo.add_player(f"New {n}", "Bowler").id

        with ThreadPoolExecutor(max_workers=4) as pool:
            assert sorted(pool.map(add, range(8))) == list(range(6, 14))
    finally:
        repo.close()


def test_match_and_roster(tmp_path):
    db = str(tmp_path / "test.sqlite3")
    repo = SQLiteRepository(db)
    auth = {"Authorization": "Bearer test"}
    client = create_app(repo, local_identity_provider("test")).test_client()
    try:
        assert client.post("/api/matches").status_code == 401
        assert (
            client.post(
                "/api/matches", headers=auth, json={"name": " ", "date": "2027-02-29"}
            ).status_code
            == 400
        )
        match = client.post(
            "/api/matches", headers=auth, json={"name": "Cup", "date": "2027-01-02"}
        )
        assert match.status_code == 201 and match.json["season"] == "2027"
        assert client.get(match.location).json == match.json
        player = client.post(
            "/api/players", headers=auth, json={"name": "Amir", "role": "Bowler"}
        )
        path = player.location + "/matches/4"
        score = {"runs": 0, "wickets": 3}
        assert client.put(path, headers=auth, json=score).status_code == 200
        assert (
            client.post(player.location + "/deactivate", headers=auth).status_code
            == 200
        )
        assert client.put(path, headers=auth, json=score).status_code == 409
    finally:
        repo.close()
    repo = SQLiteRepository(db)
    try:
        client = create_app(repo).test_client()
        assert client.get("/api/seasons").json["seasons"][0] == "2027"
        row = client.get("/api/leaderboards").json["rows"][0]
        assert row["wickets"] == 3 and not row["player"]["active"]
    finally:
        repo.close()
