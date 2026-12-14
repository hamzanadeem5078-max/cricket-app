import pytest

from backend.models import ApiError, Score
from backend.services.leaderboards import rankings
from backend.services.scoring import save_score


def test_replacement_and_repeat(repo):
    assert rankings(repo, "2026", "runs")[0][2].runs == 34
    for _ in range(2):
        save_score(repo, 1, 1, {"runs": 42, "wickets": 1})
        assert rankings(repo, "2026", "runs")[0][2].runs == 52
        scores = [score for player, score in repo.season_scores("2026") if player == 1]
        assert scores == [Score(42, 1), Score(10, 0)]


def test_ranking_ties_metrics_and_seasons(repo):
    runs = rankings(repo, "2026", "runs")
    wickets = rankings(repo, "2026", "wickets")
    assert [(rank, player.id) for rank, player, _, _ in runs] == [
        (1, 1),
        (1, 3),
        (3, 2),
    ]
    assert [(rank, player.id) for rank, player, _, _ in wickets] == [
        (1, 2),
        (2, 1),
        (2, 3),
    ]
    assert rankings(repo, "2024", "runs") == []
    older = rankings(repo, "2025", "runs")
    save_score(repo, 1, 1, {"runs": 42, "wickets": 1})
    assert rankings(repo, "2025", "runs") == older
    assert older[0][2] == Score(8, 2)


def test_match_state_is_checked_at_write_time(repo):
    match = repo.match(1)
    assert match is not None and not match.locked
    repo.finalize(match)
    with pytest.raises(ApiError, match="finalized"):
        save_score(repo, 1, 1, {"runs": 42, "wickets": 1})
    assert repo.score(1, 1) == Score(24, 1)
