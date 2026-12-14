# Cricket desk

Run the connected desktop workflow from PowerShell in the project root.

```powershell
python -m pip install -r backend/requirements.txt
python run.py
```

Open http://127.0.0.1:8000 and stop both services with Ctrl+C. The launcher
starts the local UI and API, generating a server-side scorer token unless
CRICKET_SCORER_TOKEN is set. Anyone with access to the local UI can score.
Use on a trusted computer only. Keep both services on loopback.

SQLite creates cricket.sqlite3 in the working directory with sample records
on first use. Stop both services before copying the file for backup.
Set CRICKET_DB to use a different file. CRICKET_UI_PORT and CRICKET_API_PORT
default to 8000 and 8001.

- Under Seasons, select Add match. The calendar year determines the season.
- Open Players, select a player and season, then enter or edit their score.
- To permanently lock all players' scores, expand Finalize match in the editor,
  check the confirmation and submit. Add a new match to continue scoring.
- Leaderboards retain historical scores after a player is deactivated.

## Connected QA

The browser test requires Microsoft Edge. Tests use temporary databases.

```powershell
python -m pip install pytest playwright mypy ruff pip-audit
python -m pytest -q -p no:cacheprovider
python tests/e2e/connected.py
python -m ruff check backend frontend/python_ui tests run.py
python -m ruff format --check backend frontend/python_ui tests run.py
python -m mypy --explicit-package-bases backend frontend/python_ui/app.py frontend/python_ui/api.py run.py
python -m pip_audit -r backend/requirements.txt
```

## Phase 1 standalone demo

A local Python/Flask UI with synthetic cricket statistics. No backend API or
database is connected. Changes are shared within the running demo process and
reset on restart. Do not expose the development server to other computers.

## Run (Windows PowerShell, project root)

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r frontend/python_ui/requirements.txt
.\.venv\Scripts\python.exe -m frontend.python_ui.app
```

Open http://127.0.0.1:8000. Stop with Ctrl+C.

## Tests

```powershell
.\.venv\Scripts\python.exe -m pip install pytest ruff mypy pip-audit
.\.venv\Scripts\python.exe -m pytest frontend/python_ui/tests -q
.\.venv\Scripts\python.exe -m ruff check frontend/python_ui
.\.venv\Scripts\python.exe -m ruff format --check frontend/python_ui
.\.venv\Scripts\python.exe -m mypy frontend/python_ui/app.py frontend/python_ui/data.py
.\.venv\Scripts\python.exe -m pip_audit -r frontend/python_ui/requirements.txt
```

## Responsibilities

- app.py: Python page routing, form validation, responses.
- data.py: adapter contract, synthetic records, corrections and derived totals.
- templates/: individual screens, base navigation and shared components.
- static/theme.css: visual tokens, responsive layouts and interaction states.
- static/interaction.js: pending save button and repeat-submit protection.
- tests/test_ui.py: demo workflow, seasons, failure and safe rendering.

The demo assumes one score per player/match, replacing rather than appending
on correction. Runs 0–9999 and wickets 0–10 are provisional demo input limits.
Historical scores remain in rankings after player deactivation. Proposed ties:
equal metric totals receive competition rank (1, 1, 3); alphabetical ordering
within ties is display-only. Confirm before treating as product requirements.

The old TypeScript files are empty scaffolding and have
been retained. The demo is not an authorization boundary.

## Verify

1. Open Players, search Ayaan; season 2026 shows 54 runs and 3 wickets.
2. Edit Falcons vs Eagles, change 24 to 42 and 2 to 4. Save; totals 72/5.
3. Open Leaderboard, choose a season and metric; Ayaan leads runs and shares first for wickets.
4. Select 2025; Ayaan remains at 46 runs, 2 wickets. 2024 is empty.
5. Edit with negative runs or 11 wickets; inline errors appear. Check simulate
   failure and save valid values; failure appears, typed numbers remain.
6. View the finalized Royals match; score cannot be edited.
7. Add a player and enter a score; deactivate and verify editor is locked.
8. Open Seasons, choose 2025 and optionally search Ayaan to view his season totals.
9. Resize to mobile; navigation stacks on the home page, tables scroll inside their panels.

## Phase 2 API

Run from the project root in PowerShell. Use a local verification token and
keep the API on loopback.

```powershell
python -m pip install -r backend/requirements.txt
$env:CRICKET_SCORER_TOKEN = [guid]::NewGuid().ToString('N')
python -m backend.main
```

The API listens on `127.0.0.1:8001`. Set `CRICKET_API_PORT` to override
the port. Standalone API runs use the same persistent SQLite file by default. The Phase 1 browser UI continues to use its own local adapter.

Reads are public. Every mutation requires `Authorization: Bearer <token>`
and scoring permission, including roster changes and match finalization. If
the local token is unset, writes are closed. The application factory accepts
an identity provider for tests or a future identity integration.

| Method and path under /api | Contract |
| --- | --- |
| GET /players | Returns `players`; default includes both active and inactive players. Filter with `active=true` or `active=false`, and use `q` to search names. |
| POST /players | Send `name` and cricket `role`. Returns the player, a Location header, and 201. |
| GET /players/{id} | Returns `player`, `season`, `runs`, `wickets`, `count`, and `history` containing match/score pairs. Accepts `season`. |
| POST /players/{id}/deactivate | Returns the updated player. History and rankings retain prior scores. |
| GET /seasons | Returns `seasons` as year strings. |
| POST /matches | Send a name and ISO date (YYYY-MM-DD). Creates the season if needed and returns the match with 201. |
| GET /matches | Returns `matches`. Accepts `season`. |
| GET /matches/{id} | Returns the match with `id`, `season`, `name`, `date`, and `locked` (true means finalized). |
| POST /matches/{id}/finalize | Returns the match with `locked: true`. |
| GET /players/{id}/matches/{match_id} | Returns `player`, `match`, and `score`. An unscored match has `score: null`. |
| PUT /players/{id}/matches/{match_id} | Send JSON integer `runs` and `wickets`. Returns IDs and the saved `score`. Repeating a correction replaces the same record. |
| GET /leaderboards | Accepts `season` and `metric` (runs or wickets). Returns `season`, `metric`, and `rows` containing rank, player, runs, wickets, and count. |

The latest season is the default for player details and rankings. Rankings
default to runs. The API follows the demo form's score ranges (runs 0 to
9999, wickets 0 to 10). Players with recorded zero scores appear in the
rankings. Equal totals use competition ranking (1, 1, 3) with alphabetical
display within ties, matching the current leaderboard screen.

Errors use `{"error":{"code":"...","message":"...","fields":{}}}`. Field
validation returns 400 with messages keyed by field. Missing credentials
return 401, insufficient permission 403, unknown records 404, and attempts
to score a finalized match or inactive player 409.

Run the backend suite, including the real loopback HTTP startup test, with
`python -m pytest backend/tests -q -s -p no:cacheprovider`.
