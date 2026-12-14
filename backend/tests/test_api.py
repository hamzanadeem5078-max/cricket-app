import pytest

from backend.main import create_app

from .conftest import SCORER, VIEWER

SCORE = "/api/players/1/matches/1"
ORIGINAL = {"runs": 24, "wickets": 1}
CORRECTION = {"runs": 42, "wickets": 1}


def test_correction_and_seasons(client):
    def board(season="2026", metric="runs"):
        response = client.get(f"/api/leaderboards?season={season}&metric={metric}")
        assert response.status_code == 200
        assert (response.json["season"], response.json["metric"]) == (season, metric)
        return response.json["rows"]

    assert client.get("/api/seasons").json == {"seasons": ["2026", "2025", "2024"]}
    assert [
        m["id"] for m in client.get("/api/matches?season=2026").json["matches"]
    ] == [1, 2]
    assert [r["rank"] for r in board()] == [1, 1, 3]
    assert [r["player"]["id"] for r in board(metric="wickets")] == [2, 1, 3]
    older = board("2025")
    totals = [board()[0]["runs"]]
    for _ in range(2):
        response = client.put(SCORE, json=CORRECTION, headers=SCORER)
        assert response.status_code == 200
        assert response.json == {"player_id": 1, "match_id": 1, "score": CORRECTION}
        assert client.get(SCORE).json["score"] == CORRECTION
        totals.append(board()[0]["runs"])
    print(f"Observed correction totals: {totals}")
    assert totals == [34, 52, 52]
    history = client.get("/api/players/1?season=2026").json["history"]
    assert [row["match"]["id"] for row in history if row["score"] is not None] == [1, 2]
    assert board("2025") == older
    assert board("2024") == []


@pytest.mark.parametrize(
    ("headers", "status", "code"),
    [({}, 401, "authentication_required"), (VIEWER, 403, "scorer_required")],
)
def test_all_mutations_require_scorer(client, headers, status, code):
    attempts = [
        ("PUT", SCORE, {**CORRECTION, "can_score": True}),
        ("POST", "/api/players", {"name": "New", "role": "Batter"}),
        ("POST", "/api/players/1/deactivate", None),
        ("POST", "/api/matches/1/finalize", None),
    ]
    for method, url, body in attempts:
        reply = client.open(url, method=method, json=body, headers=headers)
        assert reply.status_code == status
        assert reply.json["error"]["code"] == code
        assert client.get(SCORE).json["score"] == ORIGINAL
        assert client.get("/api/matches/1").json["locked"] is False
        assert client.get("/api/players/1").json["player"]["active"] is True
        assert len(client.get("/api/players").json["players"]) == 3


def test_finalization_rejects_stale_edit(client):
    assert client.get("/api/matches/1").json["locked"] is False
    assert client.get(SCORE).json["score"] == ORIGINAL
    response = client.post("/api/matches/1/finalize", headers=SCORER)
    assert response.status_code == 200 and response.json["locked"] is True
    reply = client.put(SCORE, json={**CORRECTION, "locked": False}, headers=SCORER)
    assert reply.status_code == 409
    assert reply.json["error"]["code"] == "match_finalized"
    assert client.get(SCORE).json["score"] == ORIGINAL


@pytest.mark.parametrize(
    ("body", "field"),
    [
        ({"runs": -1, "wickets": 0}, "runs"),
        ({"runs": 42, "wickets": 1.5}, "wickets"),
        ({"runs": 42}, "wickets"),
        ({"wickets": 11}, "runs"),
        ({"runs": True, "wickets": 0}, "runs"),
        ({"runs": "42", "wickets": 0}, "runs"),
        ({"runs": 42, "wickets": -1}, "wickets"),
    ],
)
def test_invalid_score_preserves_both_fields(client, body, field):
    reply = client.put(SCORE, json=body, headers=SCORER)
    assert reply.status_code == 400
    assert reply.json["error"]["code"] == "validation_error"
    assert field in reply.json["error"]["fields"]
    assert client.get(SCORE).json["score"] == ORIGINAL


@pytest.mark.parametrize(
    ("path", "code"),
    [
        ("/api/players/99/matches/1", "player_not_found"),
        ("/api/players/1/matches/99", "match_not_found"),
    ],
)
def test_missing_records(client, repo, path, code):
    before = repo.season_scores("2026")
    for reply in (client.get(path), client.put(path, json=CORRECTION, headers=SCORER)):
        assert reply.status_code == 404
        assert reply.json["error"]["code"] == code
        assert client.get(SCORE).json["score"] == ORIGINAL
    assert repo.season_scores("2026") == before


def test_player_history_and_zero_score(client):
    response = client.post(
        "/api/players", json={"name": " New Player ", "role": "Batter"}, headers=SCORER
    )
    assert response.status_code == 201
    profile = response.headers["Location"]
    score_path = f"{profile}/matches/1"
    assert client.get(score_path).json["score"] is None
    invalid = client.put(score_path, json={"runs": 42}, headers=SCORER)
    assert invalid.status_code == 400
    assert invalid.json["error"]["code"] == "validation_error"
    assert client.get(score_path).json["score"] is None
    zero = {"runs": 0, "wickets": 0}
    assert client.put(score_path, json=zero, headers=SCORER).status_code == 200
    assert client.post(f"{profile}/deactivate", headers=SCORER).json["active"] is False
    assert client.get(profile).json["history"][0]["score"] == zero
    assert client.get(score_path).json["score"] == zero
    rejected = client.put(score_path, json=CORRECTION, headers=SCORER)
    assert rejected.status_code == 409
    assert rejected.json["error"]["code"] == "player_inactive"
    assert client.get(score_path).json["score"] == zero
    assert len(client.get("/api/players?q=new").json["players"]) == 1
    assert client.get("/api/players?active=true&q=new").json["players"] == []
    assert len(client.get("/api/players?active=false&q=new").json["players"]) == 1
    assert (
        client.get("/api/leaderboards").json["rows"][-1]["player"]["name"]
        == "New Player"
    )


def test_default_identity_is_closed_without_token(monkeypatch, repo):
    monkeypatch.delenv("CRICKET_SCORER_TOKEN", raising=False)
    client = create_app(repo).test_client()
    reply = client.put(SCORE, json=CORRECTION, headers=SCORER)
    assert reply.status_code == 401
    assert reply.json["error"]["code"] == "authentication_required"
    assert client.get(SCORE).json["score"] == ORIGINAL


def test_http_errors_are_json(client):
    response = client.put(
        SCORE, data="{", content_type="application/json", headers=SCORER
    )
    assert (
        response.status_code == 400 and response.json["error"]["code"] == "bad_request"
    )
    assert client.get(SCORE).json["score"] == ORIGINAL
    response = client.get("/api/no-such-route")
    assert response.status_code == 404 and response.json["error"]["code"] == "not_found"
    response = client.delete(SCORE)
    assert response.status_code == 405 and "PUT" in response.headers["Allow"]
    assert response.json["error"]["code"] == "method_not_allowed"
    assert client.get(SCORE).json["score"] == ORIGINAL
