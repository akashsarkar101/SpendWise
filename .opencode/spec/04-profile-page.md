# Spec: Profile Page

## Overview
The profile page gives a signed-in Spendly user a single place to view their account details and a snapshot of their spending. This is Step 4 of the Spendly roadmap, building on the database foundation (Step 1), registration (Step 2), and login/logout (Step 3). It replaces the plain-text `/profile` placeholder in `app.py` with a real, protected page that reads the logged-in user's row from `users` and sums their existing rows from `expenses`. No expenses are created, edited, or deleted here; that remains the job of Steps 7–9. The page establishes the session-based ownership check that those later steps will reuse.

## Depends on
- Step 1 — Database Setup: the `users` table (`id`, `name`, `email`, `created_at`), the `expenses` table (`user_id`, `amount`, `category`, `date`), and `get_db()` in `database/db.py`.
- Step 2 — Registration: real user accounts can be created with `name`, `email`, and a hashed password.
- Step 3 — Login and Logout: `session["user_id"]` is set on login, cleared on logout, and `templates/base.html` already shows Profile and Logout links when logged in.
- The existing `/profile` placeholder route in `app.py` and the `profile` endpoint name used by `base.html`.
- Seeded demo user (`demo@spendly.com` / `demo123`) and its 8 sample expenses for manual verification.

## Routes
- `GET /profile` — render `profile.html` for the user whose id is stored in `session["user_id"]`, including account details and that user's spending summary. If no user is logged in, redirect (`302`) to `/login`. If the session contains a `user_id` that no longer matches a row in `users`, clear that session and redirect (`302`) to `/login` — logged-in.

No new `POST` routes and no profile-editing actions are added in this step. Keep the existing route function name `profile` so `url_for('profile')` in `base.html` continues to work.

## Database changes
No database changes. The existing `users` and `expenses` tables already contain every column needed:
- User details come from `SELECT id, name, email, created_at FROM users WHERE id = ?`.
- Spending summary comes from read-only aggregate queries over `expenses` filtered by `user_id = ?` (total spent, expense count, current-month total, and per-category totals).
The profile feature performs no `INSERT`, `UPDATE`, `DELETE`, or schema migration.

## Templates
- **Create:**
  - `templates/profile.html` — extends `base.html`, sets `{% block title %}` to `Your profile — Spendly`, and renders inside `{% block content %}`:
    - A profile header card with a circular initials avatar (first letters of the first two words of the user's name, uppercase), the user's name, email, a "Member since <Month YYYY>" line derived from `created_at` (e.g. "Member since December 2026"), and a Logout link using `url_for('logout')`.
    - A responsive summary row of three stat cards: **Total spent** (rupee symbol and two decimal places, e.g. `₹226.75`), **Expenses logged** (count), and **This month** (sum of that user's expenses dated in the current calendar month).
    - A category breakdown card listing each category the user has spent in, ordered by amount descending (tie-break alphabetically by category), showing the category name, its total, and a horizontal bar proportional to that category's share of total spending.
    - An empty state when the user has no expenses: zero totals, count `0`, and a friendly message such as "No expenses yet." instead of an empty breakdown.
    - All user-supplied values rendered through normal Jinja escaping; never use `|safe`.
- **Modify:** None. `templates/base.html` already links to `url_for('profile')` and shows the correct navigation when logged in.

## Files to change
- `app.py` — replace the `/profile` placeholder body with the authenticated handler: check `session.get("user_id")`, redirect to `url_for("login")` when absent, fetch the user row and aggregate expense stats using parameterised queries through `get_db()`, close the connection in a `finally` block, clear the session and redirect if the user row is missing, otherwise render `profile.html` with the user, summary values, and category breakdown.
- `static/css/style.css` — add profile page styles prefixed with `.profile-` for the header card, initials avatar, stat grid, category breakdown bars, and empty state. Reuse existing CSS variables (`--ink`, `--ink-muted`, `--paper-card`, `--accent`, `--border`, `--radius-*`, etc.), never hardcode hex values, and stack the stats and cards cleanly on narrow screens.

## Files to create
- `templates/profile.html` — the protected profile page template described above.

## New dependencies
No new dependencies.

## Rules for implementation
- No SQLAlchemy or ORMs
- Parameterised queries only
- Passwords hashed with werkzeug
- Use CSS variables — never hardcode hex values
- All templates extend `base.html`
- No blueprints and no app factory — add/keep the route directly in `app.py`; do not rename the `profile` route function or endpoint
- Use `url_for(...)` for all links and assets
- Determine identity only from `session.get("user_id")`; never accept a user id from query strings or form data
- Scope every `expenses` query with `WHERE user_id = ?` using the session user's id; never aggregate or display another user's expenses
- Redirect unauthenticated visitors to `url_for("login")`; if the session user no longer exists, call `session.clear()` before redirecting
- Use read-only `SELECT` queries only, with `COALESCE(SUM(...), 0)` / `COALESCE(COUNT(*), 0)` so users with no expenses render cleanly
- Always close the `get_db()` connection in a `finally` block
- Render all data with Jinja autoescaping; never use `|safe`
- Format currency with the rupee symbol and two decimal places; do not display password hashes or internal ids to the user
- Keep existing styles, classes, navbar/footer markup, and landing modal hooks unchanged; scope new CSS under `.profile-`
- Make the layout responsive (stat cards and breakdown stack or wrap on small screens)

## Definition of done
- [ ] App starts with `venv/bin/python app.py` on port 5001 without errors, and `/`, `/login`, `/register`, `/privacy`, and `/terms` still work
- [ ] Visiting `GET /profile` while logged out returns a `302` redirect to `/login` and does not reveal any profile content
- [ ] Logging in as the seeded demo user (`demo@spendly.com` / `demo123`) and visiting `GET /profile` returns `200` showing "Demo User", "demo@spendly.com", and a "Member since" date
- [ ] The demo profile summary shows 8 expenses and a total spent of `₹226.75`, matching the sum of that user's seeded expense rows
- [ ] The "This month" stat matches the sum of the user's expenses dated in the current calendar month (including all 8 seeded demo expenses when seeded in the current month)
- [ ] The category breakdown shows the demo categories with amounts that sum to `₹226.75`, ordered descending by total
- [ ] A newly registered user with no expenses sees `₹0.00` totals, a count of `0`, and the empty-state message without any error
- [ ] Expenses belonging to a different user are excluded from the totals, count, current-month stat, and category breakdown
- [ ] A session containing a non-existent user id is cleared and redirected to `/login` instead of raising a `500`
- [ ] The profile page's Logout link uses `url_for('logout')` and successfully logs the user out
- [ ] The navbar shows Profile and Logout links while logged in, and Sign in / Get started while logged out
- [ ] All database access goes through `get_db()`, uses parameterised SQL only, performs no writes, and closes connections in `finally`
- [ ] New CSS uses existing CSS variables, contains no hardcoded hex colours, uses the `.profile-` prefix, and adapts to mobile widths
- [ ] No database schema changes, no new dependencies, and no changes to unrelated routes or templates
