# AGENTS.md

## What is this?
**Spendly** — a simple expense tracker made with **Flask + SQLite**.
It is a student project built in steps, so some pages work and some are still placeholders.

## Quick Start

| Task | Command |
|---|---|
| Run the app | `venv/bin/python app.py` |
| Run app (alternative) | `venv/bin/flask --app app run --debug --port 5001` |
| Run all tests | `venv/bin/pytest` |
| Run one test (later) | `venv/bin/pytest tests/test_file.py::test_name` |

> App runs on **port 5001**, not 5000.

## Project Map

| Path | What it does |
|---|---|
| `app.py` | Main app file. Creates Flask app and defines all routes. |
| `database/db.py` | Database functions (currently empty stub — see below). |
| `templates/` | HTML pages using Jinja. All pages extend `base.html`. |
| `static/css/style.css` | All CSS styles. |
| `static/js/main.js` | Only JS file — "See how it works" modal on landing page. |
| `expense_tracker.db` | SQLite database file (gitignored, lives at repo root). |

## Current State

**Done:**
- `/` landing page
- `/register`, `/login` pages (HTML only, no POST handler yet)
- `/privacy`, `/terms` pages

**Not done (placeholder routes in `app.py`):**
- `/logout` → Step 3
- `/profile` → Step 4
- `/expenses/add` → Step 7
- `/expenses/<int:id>/edit` → Step 8
- `/expenses/<int:id>/delete` → Step 9

## Database Contract (`database/db.py`)

Implement these 3 functions using SQLite (no ORM):

1. `get_db()` — returns connection with `row_factory` set and foreign keys enabled.
2. `init_db()` — creates tables using `CREATE TABLE IF NOT EXISTS`.
3. `seed_db()` — inserts sample data for development.

## Spec Workflow

- Feature specs live in `.opencode/spec/` as `NN-<feature-slug>.md`.
- Implementation plans live in `.opencode/plans/` as `NN-<feature-slug>.md`.
- Step numbers are zero-padded to 2 digits and increment from the
  highest existing `NN-` prefix in those folders.
- Project commands live in `.opencode/commands/`.

## Rules / Gotchas

- No blueprints, no app factory. Add routes directly in `app.py`.
- `login.html` and `register.html` already POST to `/login` and `/register`, but routes don't accept POST yet. Templates expect an `error` variable when something fails.
- `base.html` defines blocks: `title`, `head`, `content`, `scripts`.
- Always use `url_for('route_function')` for links/assets. Don't rename route functions casually.
- Landing modal JS depends on `#how-it-works-button` and `#how-it-works-modal`.
- `.env` is gitignored; no env loading setup exists yet.
- No linter, formatter, build, or CI config in this repo.
