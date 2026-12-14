from collections.abc import Callable
from dataclasses import dataclass
from secrets import compare_digest

from flask import Flask, Response, request
from werkzeug.exceptions import HTTPException
from werkzeug.wrappers import Response as WerkzeugResponse

from .models import ApiError


@dataclass(frozen=True)
class Identity:
    can_score: bool = False


IdentityProvider = Callable[[str], Identity | None]


def local_identity_provider(token: str | None) -> IdentityProvider:
    def resolve(credential: str) -> Identity | None:
        if token and compare_digest(credential.encode(), token.encode()):
            return Identity(can_score=True)
        return None

    return resolve


def require_scorer(provider: IdentityProvider) -> None:
    scheme, _, credential = request.headers.get("Authorization", "").partition(" ")
    identity = (
        provider(credential) if scheme.lower() == "bearer" and credential else None
    )
    if identity is None:
        raise ApiError(401, "authentication_required", "Supply a valid bearer token.")
    if not identity.can_score:
        raise ApiError(403, "scorer_required", "Scoring permission is required.")


def install_handlers(app: Flask) -> None:
    @app.errorhandler(ApiError)
    def api_error(error: ApiError) -> tuple[dict, int, dict[str, str]]:
        headers = {"WWW-Authenticate": "Bearer"} if error.status == 401 else {}
        return (
            {
                "error": {
                    "code": error.code,
                    "message": str(error),
                    "fields": error.fields,
                }
            },
            error.status,
            headers,
        )

    @app.errorhandler(HTTPException)
    def http_error(error: HTTPException) -> WerkzeugResponse:
        response = error.get_response()
        response.set_data(
            app.json.dumps(
                {
                    "error": {
                        "code": error.name.lower().replace(" ", "_"),
                        "message": error.description,
                        "fields": {},
                    }
                }
            )
        )
        response.content_type = "application/json"
        return response

    @app.after_request
    def response_headers(response: Response) -> Response:
        response.headers["Cache-Control"] = "no-store"
        response.headers["X-Content-Type-Options"] = "nosniff"
        return response
