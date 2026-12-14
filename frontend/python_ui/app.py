"""Local Python UI entry point. This is not the production scoring API."""

from secrets import compare_digest, token_urlsafe

from flask import Flask, abort, g, redirect, render_template, request, url_for

from .api import ApiAdapter
from .data import Adapter, DataError, DemoAdapter, Score, leaderboard, totals


def create_app(adapter: Adapter | None = None) -> Flask:
    app = Flask(__name__)
    app.config["MAX_CONTENT_LENGTH"] = 8192
    app.config["TEMPLATES_AUTO_RELOAD"] = True
    data = adapter if adapter is not None else DemoAdapter()
    csrf = token_urlsafe(32)

    @app.before_request
    def guard() -> None:
        if request.method == "POST" and not compare_digest(
            request.form.get("csrf", "").encode(), csrf.encode()
        ):
            abort(403)

    @app.after_request
    def headers(response):
        response.headers["Cache-Control"] = "no-store"
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["Content-Security-Policy"] = (
            "default-src 'self'; frame-ancestors 'none'; form-action 'self'; base-uri 'none'"
        )
        return response

    @app.errorhandler(DataError)
    def api_failure(error):
        return render_template("unavailable.html", message=str(error)), 503

    def available_seasons():

        if "seasons" not in g:
            g.seasons = data.seasons()
        return g.seasons

    def page(template: str, **context):
        return render_template(
            template,
            csrf=csrf,
            seasons=available_seasons(),
            connected=isinstance(data, ApiAdapter),
            **context,
        )

    def season() -> str:
        value = request.args.get("season", available_seasons()[0])
        if value not in available_seasons():
            abort(404)
        return value

    def player_by_id(player_id: int):
        player = next((p for p in data.players() if p.id == player_id), None)
        if player is None:
            abort(404)
        return player

    @app.get("/")
    def home():
        if "q" in request.args:
            return redirect(url_for("players", q=request.args["q"]))
        return page("home.html", nav="home")

    @app.get("/players")
    def players():
        query = request.args.get("q", "").strip()[:100]
        roster = data.players()
        rows = [p for p in roster if query.casefold() in p.name.casefold()]
        if query and len(rows) == 1:
            return redirect(url_for("profile", player_id=rows[0].id))
        return page(
            "players.html", rows=rows, roster=roster, query=query, nav="players"
        )

    @app.route("/players/add", methods=["GET", "POST"])
    def add_player():
        name = request.form.get("name", "")
        role = request.form.get("role", "Batter")
        error = ""
        if request.method == "POST":
            try:
                player = data.add(name, role)
                return redirect(url_for("profile", player_id=player.id), code=303)
            except DataError as exc:
                error = str(exc)
        return page("add.html", name=name, role=role, error=error, nav="players")

    @app.post("/players/<int:player_id>/deactivate")
    def deactivate(player_id):
        player_by_id(player_id)
        data.deactivate(player_id)
        return redirect(url_for("profile", player_id=player_id), code=303)

    @app.get("/players/<int:player_id>")
    def profile(player_id):
        player = player_by_id(player_id)
        selected = season()
        history = data.history(player_id, selected)
        recorded = [s for _, s in history if s is not None]
        score = Score(sum(s.runs for s in recorded), sum(s.wickets for s in recorded))
        count = len(recorded)
        return page(
            "profile.html",
            player=player,
            selected=selected,
            score=score,
            count=count,
            history=history,
            nav="players",
            saved=request.args.get("saved") == "1",
        )

    @app.route(
        "/players/<int:player_id>/matches/<int:match_id>", methods=["GET", "POST"]
    )
    def edit_score(player_id, match_id):
        player = player_by_id(player_id)
        selected = season()
        record = next(
            (row for row in data.history(player_id, selected) if row[0].id == match_id),
            None,
        )
        if record is None:
            abort(404)
        match, score = record
        locked = match.locked or not player.active
        values = {
            "runs": str(score.runs) if score else "",
            "wickets": str(score.wickets) if score else "",
        }
        errors = {}
        failure = ""
        if request.method == "POST":
            if locked:
                abort(409)
            parsed = {}
            for field, maximum in (("runs", 9999), ("wickets", 10)):
                value = request.form.get(field, "")
                values[field] = value
                if (
                    not value.isascii()
                    or not value.isdecimal()
                    or len(value) > 4
                    or int(value) > maximum
                ):
                    errors[field] = f"Enter a whole number from 0 to {maximum}."
                else:
                    parsed[field] = int(value)
            if not errors:
                try:
                    data.save(
                        player_id,
                        match_id,
                        Score(parsed["runs"], parsed["wickets"]),
                        fail=request.form.get("simulate_failure") == "on",
                    )
                    return redirect(
                        url_for(
                            "profile", player_id=player_id, season=selected, saved=1
                        ),
                        code=303,
                    )
                except DataError as exc:
                    failure = str(exc)
        return page(
            "editor.html",
            player=player,
            match=match,
            selected=selected,
            locked=locked,
            values=values,
            errors=errors,
            failure=failure,
            nav="players",
        )

    @app.route("/matches/add", methods=["GET", "POST"])
    def add_match():
        if not isinstance(data, ApiAdapter):
            abort(404)
        error = ""
        if request.method == "POST":
            try:
                match = data.call(
                    "matches",
                    "POST",
                    {
                        "name": request.form.get("name"),
                        "date": request.form.get("date"),
                    },
                )
                return redirect(
                    url_for("season_search", season=match["season"]), code=303
                )
            except DataError as exc:
                error = str(exc)
        return page("match.html", nav="seasons", error=error)

    @app.get("/seasons")
    def season_search():
        selected = season()
        query = request.args.get("q", "").strip()[:100]
        rows = []
        if isinstance(data, ApiAdapter):
            rows = [
                (p, score, count)
                for _, p, score, count in data.rankings(selected, "runs")
                if query.casefold() in p.name.casefold()
            ]
        else:
            rows = demo_season_rows(selected, query)
        rows.sort(key=lambda row: row[0].name.casefold())
        if query and len(rows) == 1:
            return redirect(
                url_for("profile", player_id=rows[0][0].id, season=selected)
            )
        return page(
            "seasons.html",
            matches=data.call(f"matches?season={selected}")["matches"]
            if isinstance(data, ApiAdapter)
            else [],
            selected=selected,
            query=query,
            rows=rows,
            nav="seasons",
        )

    def demo_season_rows(selected, query):
        rows = []
        for player in data.players():
            if query.casefold() in player.name.casefold():
                score, count = totals(data, player.id, selected)
                if count:
                    rows.append((player, score, count))
        return rows

    @app.post("/matches/<int:match_id>/finalize")
    def finalize(match_id):
        if not isinstance(data, ApiAdapter):
            abort(404)
        if request.form.get("confirm") != "yes":
            abort(400)
        match = data.call(f"matches/{match_id}/finalize", "POST")
        return redirect(url_for("rankings", season=match["season"]), code=303)

    @app.get("/leaderboards")
    def rankings():
        selected = season()
        metric = request.args.get("metric", "runs")
        if metric not in ("runs", "wickets"):
            abort(404)
        return page(
            "leaderboard.html",
            selected=selected,
            metric=metric,
            rows=data.rankings(selected, metric)
            if isinstance(data, ApiAdapter)
            else leaderboard(data, selected, metric),
            nav="leaderboards",
        )

    return app


if __name__ == "__main__":
    create_app().run(host="127.0.0.1", port=8000, debug=False)
