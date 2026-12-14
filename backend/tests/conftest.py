import pytest

from backend.main import create_app
from backend.middleware import Identity
from backend.models import Match, Player, Score
from backend.repository import MemoryRepository

SCORER = {"Authorization": "Bearer test-scorer"}
VIEWER = {"Authorization": "Bearer test-viewer"}


@pytest.fixture
def repo():
    return MemoryRepository(
        ("2026", "2025", "2024"),
        [
            Player(1, "Ayaan", "Batter"),
            Player(2, "Zain", "Bowler"),
            Player(3, "Bilal", "Batter"),
        ],
        [
            Match(1, "2026", "Match A", "2026-01-01"),
            Match(2, "2026", "Match B", "2026-01-02"),
            Match(3, "2025", "Match C", "2025-01-01"),
        ],
        {
            (1, 1): Score(24, 1),
            (1, 2): Score(10, 0),
            (2, 1): Score(5, 4),
            (3, 2): Score(34, 1),
            (1, 3): Score(8, 2),
        },
    )


@pytest.fixture
def client(repo):
    identities = {"test-scorer": Identity(can_score=True), "test-viewer": Identity()}
    return create_app(repo, identities.get).test_client()
