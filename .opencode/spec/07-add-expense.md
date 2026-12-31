# Spec: Add Expense

## Overview
Add Expense lets a signed-in Spendly user record a new expense — an amount, a category from the fixed Step 1 list, a date, and an optional description — and stores it as a row in the existing `expenses` table owned by that user, so it immediately appears in their profile totals, category breakdown, and recent transactions. This is Step 7 of the Spendly roadmap: it replaces the plain-text `/expenses/add` placeholder in `app.py` with a real form, and it is the first feature that writes expenses (editing and deleting them remain Steps 8 and 9). Until now expenses have only existed as seeded sample data, so this step is what makes the profile page useful for real users.

## Depends on
- Step 1 — Database Setup: the `expenses` table (`id`, `user_id` foreign key to `users`, `amount` REAL, `category` TEXT, `date` TEXT in `YYYY-MM-DD` format, nullable `description`, `created_at` default) and `get_db()` in `database/db.py`, plus the fixed category list: Food, Transport, Bills, Health, Entertainment, Shopping, Other.
- Step 3 — Login and Logout: `session["user_id"]` identifying the logged-in user.
- Step 4 — Profile Page: the implemented `GET /profile` route and its guard pattern (redirect to login when logged out; `session.clear()` + redirect when the session user no longer exists), which is also the redirect target after a successful add.
- Step 6 — Date Filter for Profile Page (already merged on `main`): the profile totals/recent lists the new expense must show up in under the default "All Time" view.
- The existing `/expenses/add` placeholder route (`add_expense()` in `app.py`, currently GET-only returning plain text) and the `error`-variable form pattern from `templates/register.html` / `templates/login.html`.
- Seeded demo user (`demo@spendly.com` / `demo123`) and its 8 sample expenses for manual verification (demo total spent `₹226.75` before adding anything).
- Note: Step 5 (Profile Page Backend) is not required by this step; if it has been merged first, preserve its profile links and do not depend on or modify them.

## Routes
- `GET /expenses/add` — render `templates/add_expense.html` with an empty form, the date input pre-filled with today (`YYYY-MM-DD`), and no error — logged-in (unauthenticated visitors get a `302` redirect to `/login`)
- `POST /expenses/add` — validate the submitted `amount`, `category`, `date`, and `description`; on success insert one expense row owned by the session user and redirect (`302`) to `/profile`; on any validation failure re-render the form (`200`) with an `error` message and the submitted values preserved, inserting nothing — logged-in

Keep the route function name `add_expense` and the path `/expenses/add` unchanged so `url_for('add_expense')` works; extend the existing placeholder route in `app.py` to accept `methods=["GET", "POST"]` instead of adding a new endpoint. Handle GET and POST in the one `add_expense()` function, following the `register()`/`login()` pattern.

Validation and error messages (checked in this order, first failure wins, returned via the `error` template variable):
- `amount` missing, not a number, not finite, or `<= 0` → `"Please enter a valid amount."` for missing/non-numeric/non-finite, `"Amount must be greater than zero."` for zero or negative
- `category` missing or not exactly one of the fixed Step 1 categories → `"Please choose a category."`
- `date` missing or not a valid `YYYY-MM-DD` date → `"Please enter a valid date."`
- `description` is optional and never causes an error (see Rules for how it is stored)

## Database changes
No database changes. Verified against `database/db.py`: the `expenses` table already has every column needed (`id` autoincrement, `user_id` NOT NULL foreign key to `users(id)`, `amount` REAL NOT NULL, `category` TEXT NOT NULL, `date` TEXT NOT NULL storing `YYYY-MM-DD`, nullable `description`, `created_at` defaulting to `datetime('now')`). The only write is one parameterised insert:

```sql
INSERT INTO expenses (user_id, amount, category, date, description)
VALUES (?, ?, ?, ?, ?)
```

with the session user's id as `user_id`. No new tables, columns, constraints, indexes, or migrations.

## Templates
- **Create:**
  - `templates/add_expense.html` — extends `base.html`, sets `{% block title %}` to `Add expense — Spendly`, and renders inside `{% block content %}`:
    - An error block shown when `error` is set (`{% if error %}<div class="auth-error">{{ error }}</div>{% endif %}` or an equivalent styled block), placed above the form.
    - `<form method="POST" action="{{ url_for('add_expense') }}">` with fields named exactly `amount`, `category`, `date`, and `description`: an amount input (`type="number"`, `step="0.01"`, `min="0"` as a hint only — server-side validation is authoritative) repopulated from the submitted value; a `<select name="category">` offering exactly the seven fixed categories (Food, Transport, Bills, Health, Entertainment, Shopping, Other), with the submitted category re-selected after an error; a `<input type="date" name="date">` whose value is today on a fresh GET and the submitted date after an error; and a description text input/textarea repopulated after an error.
    - A submit button and a way back to the profile (a link using `url_for('profile')`).
    - Reuse the existing auth/form classes (`auth-section`, `auth-card`, `form-group`, `form-input`, `btn-submit`, etc.) where practical so the page matches `login.html`/`register.html`; all user-supplied values rendered through normal Jinja escaping, never `|safe`.
- **Modify:**
  - `templates/profile.html` — add an "Add expense" link (`url_for('add_expense')`) in the profile header area (and, if natural, in the Recent Transactions card), so a logged-in user can reach the form from their profile. Do not change the stats, filter bar, breakdown, or table markup otherwise.
  - `templates/base.html` — no changes; the navbar keeps only Profile/Logout when logged in.

## Files to change
- `app.py` — replace the `/expenses/add` placeholder body with the authenticated handler: accept `GET` and `POST` in `add_expense()`; guard on `session.get("user_id")`; on POST read `amount`, `category`, `date`, `description` via `request.form.get(...)`, strip whitespace, validate in the order under Routes, insert the expense with a parameterised query through `get_db()` and commit on success, redirect to `url_for("profile")`; on validation failure re-render `add_expense.html` with `error` and the submitted values. Leave the `edit_expense`/`delete_expense` placeholders (Steps 8–9) untouched.
- `templates/profile.html` — add the "Add expense" link to `url_for('add_expense')` described above.
- `static/css/style.css` — only if the new template needs styles beyond the reused auth/form classes: add minimally scoped styles (e.g. `.expense-` prefix) using existing CSS variables (`--paper-card`, `--border`, `--accent`, `--radius-*`, `--auth-width`, etc.); no hardcoded hex values; keep the form usable at mobile widths.

## Files to create
- `templates/add_expense.html` — the add-expense form page described above.

## New dependencies
No new dependencies. Flask `request`/`session`/`redirect`/`url_for` (already imported in `app.py`), and the standard-library `datetime`/`date` and `math` modules are sufficient.

## Rules for implementation
- No SQLAlchemy or ORMs
- Parameterised queries only
- Passwords hashed with werkzeug
- Use CSS variables — never hardcode hex values
- All templates extend `base.html`
- No blueprints and no app factory — extend the existing `add_expense()` route directly in `app.py`; do not rename it or any other route function/endpoint
- Determine identity only from `session.get("user_id")`; ignore any `user_id` (or similar) sent in the form or query string, and always insert with the session user's id
- Guard exactly like `profile()`: no session user → redirect (`302`) to `url_for("login")` for both GET and POST, revealing nothing and inserting nothing; if the session user no longer exists in `users`, `session.clear()` before redirecting
- Read fields with `request.form.get("amount", "")`, `request.form.get("category", "")`, `request.form.get("date", "")`, `request.form.get("description", "")`, and strip surrounding whitespace from each; an amount like `" 12.50 "` is stored as `12.50`
- Validate amount server-side: parse with `float(...)` (catch `TypeError`/`ValueError`), reject non-finite values (`math.isfinite`) with `"Please enter a valid amount."`, and reject `<= 0` with `"Amount must be greater than zero."`; HTML `type="number"`/`min` attributes are hints only and never the sole check
- Category must match one of Food, Transport, Bills, Health, Entertainment, Shopping, Other exactly (case-sensitive); anything else — including a missing value, `food`, or an invented category — gets `"Please choose a category."` and inserts nothing
- Validate date with `datetime.strptime(value, "%Y-%m-%d")` (already imported); missing or malformed dates (e.g. `32-01-2026`, `2026-13-40`, free text) get `"Please enter a valid date."` and insert nothing; do not add extra restrictions such as rejecting future dates in this step
- Store `description` stripped, as `NULL` (`None`) when blank after stripping, otherwise the stripped text; store `date` as the submitted `YYYY-MM-DD` string; store `amount` as the parsed float
- On validation failure return `200` re-rendering `add_expense.html` with `error` and the submitted (stripped) `amount`, `category`, `date`, and `description` passed back so every field is repopulated (including re-selecting the submitted category if it was valid); never insert a partial row and never return a 500 for bad input
- On success use the single parameterised `INSERT INTO expenses (user_id, amount, category, date, description) VALUES (?, ?, ?, ?, ?)` through `get_db()`, `conn.commit()`, then redirect (`302`) to `url_for("profile")` — not back to the form
- Always close the connection in a `finally` block; on `sqlite3.IntegrityError` call `conn.rollback()`, close, and re-render the form with a generic error rather than a 500
- Pass a `date` default of `date.today().isoformat()` (already imported) to the template on a fresh GET; pass `error=None` when there is nothing to show
- Render all values with normal Jinja autoescaping; never use `|safe`; build every link and the form `action` with `url_for(...)`
- Do not implement edit expense (Step 8), delete expense (Step 9), schema changes, or changes to other routes/templates in this step; the profile date filter from Step 6 must keep working on the new expense under the default "All Time" view and within any range containing its date

## Definition of done
- [ ] App starts with `venv/bin/python app.py` on port 5001 without errors, and `/`, `/login`, `/register`, `/privacy`, `/terms`, and `/profile` still work
- [ ] `GET /expenses/add` and `POST /expenses/add` while logged out return `302` to `/login`, reveal no form data, and insert no row; a session whose user no longer exists is cleared and redirected the same way, without a 500
- [ ] `GET /expenses/add` while logged in returns `200` with a POST form (action `url_for('add_expense')`) containing `amount`, `category` (exactly the seven fixed categories), `date` (pre-filled with today in `YYYY-MM-DD`), and `description` fields, extending `base.html`
- [ ] Submitting valid data (e.g. amount `25.50`, category `Food`, today's date, description `Team lunch`) as the demo user creates exactly one new `expenses` row with `user_id` = the demo user's id, `amount` `25.5`, `category` `Food`, the submitted date, and the stripped description, and responds `302` to `/profile`
- [ ] After a successful add, the demo profile under "All Time" shows the counts moving from 8 expenses / `₹226.75` by exactly the new expense (e.g. 9 / `₹252.25` for the example above), the new row appears in Recent Transactions, and its category total increases in the breakdown; the expense is included/excluded correctly when the Step 6 date filter is applied
- [ ] A blank or whitespace-only description still succeeds, storing `NULL`/empty, and the profile renders it as `—` as existing rows do
- [ ] Each invalid submission re-renders the form with `200`, the exact error message, all submitted values preserved, and no row inserted: amount empty/non-numeric/`nan`/`inf` → `"Please enter a valid amount."`; amount `0` or negative → `"Amount must be greater than zero."`; category missing, lowercase (`food`), or not in the fixed list → `"Please choose a category."`; date missing or malformed (e.g. `2026-13-40`, `12/01/2026`) → `"Please enter a valid date."`
- [ ] Whitespace-padded valid input (`" 25.50 "`, `" Lunch "`) is trimmed before storing; a forged `user_id` form field has no effect — the row belongs to the session user and another user's profile totals/counts are unchanged
- [ ] HTML in the description (e.g. `<b>test</b>`) is stored as text and escaped everywhere it renders (form repopulation and profile); no `|safe` is used
- [ ] The profile page shows an "Add expense" link to `url_for('add_expense')` that reaches the form; the existing `/expenses/<id>/edit` and `/expenses/<id>/delete` placeholders still return their Step 8/9 messages unchanged
- [ ] All database access goes through `get_db()`, uses parameterised SQL only, commits on success, rolls back on integrity errors instead of returning a 500, and closes connections in `finally`
- [ ] No database schema changes, no new dependencies, no blueprints/app factory, no renamed routes; new CSS (if any) uses existing CSS variables with no hardcoded hex colours
- [ ] Existing test suite still passes with `venv/bin/pytest`
