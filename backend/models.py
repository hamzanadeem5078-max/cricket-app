from dataclasses import dataclass


@dataclass(frozen=True)
class Player:
    id: int
    name: str
    role: str
    active: bool = True


@dataclass(frozen=True)
class Match:
    id: int
    season: str
    name: str
    date: str
    locked: bool = False


@dataclass(frozen=True)
class Score:
    runs: int
    wickets: int


class ApiError(Exception):
    def __init__(
        self, status: int, code: str, message: str, fields: dict[str, str] | None = None
    ) -> None:
        super().__init__(message)
        self.status = status
        self.code = code
        self.fields = fields or {}
