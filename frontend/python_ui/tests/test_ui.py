import re

import pytest

from frontend.python_ui.app import create_app
from frontend.python_ui.data import DataError, DemoAdapter, Score, leaderboard, totals


@pytest.fixture
def client():
    return create_app().test_client()


def token(client, path):
    return re.search(rb'name="csrf" value="([^"]+)"', client.get(path).data)[1].decode()


def test_workflow(client):
    path = "/players/1/matches/1?season=2026"
    csrf = token(client, path)
    assert b"Ayaan Malik" in client.get("/players?q=ayaan", follow_redirects=True).data
    assert (
        b"Hamza Ali" not in client.get("/players?q=ayaan", follow_redirects=True).data
    )
    before = client.get("/leaderboards?season=2025").data
    for _ in range(2):
        response = client.post(
            path,
            data={"csrf": csrf, "runs": "42", "wickets": "4"},
            follow_redirects=True,
        )
        assert b"Score saved" in response.data
        assert b"<strong>72</strong>" in response.data
    assert client.get("/leaderboards?season=2025").data == before
    assert b">72</td>" in client.get("/leaderboards?season=2026").data
    assert b">5</td>" in client.get("/leaderboards?season=2026&metric=wickets").data


def test_invalid_failure_locked(client):
    path = "/players/1/matches/1"
    csrf = token(client, path)
    response = client.post(path, data={"csrf": csrf, "runs": "-1", "wickets": "11"})
    assert response.data.count(b"aria-invalid") == 2
    response = client.post(
        path,
        data={"csrf": csrf, "runs": "42", "wickets": "2", "simulate_failure": "on"},
    )
    assert b"Nothing was changed" in response.data
    assert b'value="42"' in response.data
    assert b'value="24"' in client.get(path).data
    assert b"Editing is locked" in client.get("/players/1/matches/2").data
    assert (
        client.post(
            "/players/1/matches/2", data={"csrf": csrf, "runs": "42", "wickets": "2"}
        ).status_code
        == 409
    )
    assert client.post(path, data={"runs": "42", "wickets": "2"}).status_code == 403


def test_empty_ties_and_isolation(client):
    assert b"No scores this season" in client.get("/leaderboards?season=2024").data
    assert b"No matching players" in client.get("/players?q=zzzz").data
    data = DemoAdapter()
    rows = leaderboard(data, "2026", "runs")
    assert [row[0] for row in rows] == [1, 2, 2, 4]
    with pytest.raises(DataError):
        data.save(1, 2, Score(99, 0))
    assert totals(data, 1, "2026")[0] == Score(54, 3)


def test_add_escape_and_deactivate(client):
    csrf = token(client, "/players/add")
    response = client.post(
        "/players/add",
        data={"csrf": csrf, "name": "<script>bad</script>", "role": "Batter"},
        follow_redirects=True,
    )
    assert b"&lt;script&gt;bad&lt;/script&gt;" in response.data
    assert b"<script>bad</script>" not in response.data
    assert (
        client.post(
            "/players/6/deactivate", data={"csrf": csrf}, follow_redirects=True
        ).status_code
        == 200
    )
    assert b"Inactive" in client.get("/players/6").data
    assert b"Editing is locked" in client.get("/players/6/matches/1").data


def test_new_player_score(client):
    csrf = token(client, "/players/add")
    client.post(
        "/players/add", data={"csrf": csrf, "name": "New player", "role": "Bowler"}
    )
    response = client.post(
        "/players/6/matches/1",
        data={"csrf": csrf, "runs": "0", "wickets": "0"},
        follow_redirects=True,
    )
    assert b"Score saved" in response.data
    assert b"New player" in client.get("/leaderboards").data


def test_home_and_metric_columns(client):
    home = client.get("/").data
    for route in (b"/leaderboards", b"/players", b"/seasons"):
        assert b'href="' + route + b'"' in home
    assert b"Ayaan Malik" not in home
    for metric, excluded in (("runs", "Wickets"), ("wickets", "Runs")):
        response = client.get(f"/leaderboards?season=2026&metric={metric}")
        table = response.data.split(b"<table", 1)[1].split(b"</table>", 1)[0]
        assert metric.capitalize().encode() in table
        assert excluded.encode() not in table


def test_season_search(client):
    response = client.get("/seasons?season=2025")
    assert b"Ayaan Malik" in response.data
    assert b"Zain Khan" not in response.data
    response = client.get("/seasons?season=2025&q=ayaan", follow_redirects=True)
    assert b"<strong>46</strong>" in response.data
    assert b"<strong>2</strong>" in response.data
    assert b"No matching players" in client.get("/seasons?season=2025&q=zzzz").data
