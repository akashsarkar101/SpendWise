# Spec: Date Filter for Profile Page

## Overview
The date filter lets a signed-in user narrow the spending summary on their profile page to an inclusive date range, instead of always seeing all-time totals. This is Step 6 of the Spendly roadmap, building on the profile page from Step 4: the same stats cards (total spent, transaction count, top category), category breakdown, and recent-transactions table are recomputed over only the expenses whose `expenses.date` falls inside the chosen range. It is a read-only view change on the existing `GET /profile` page — expenses are still created, edited, and deleted in Steps 7–9, and no filtering state is stored in the session or database.

## Depends on
- Step 1 — Database Setup: the `expenses` table (`user_id`, `amount`, `category`, `date` as TEXT in `YYYY-MM-DD` format, `description`) and `get_db()` in `database/db.py`.
- Step 3 — Login and Logout: `session["user_id"]` identifying the logged-in user.
- Step 4 — Profile Page: the implemented `GET /profile` route (`profile()` in `app.py`), its three user-scoped expense queries (summary aggregates, per-category totals, recent 5 transactions), `templates/profile.html`, and the guard pattern (redirect to login when logged out; `session.clear()` + redirect when the session user no longer exists).
- Seeded demo user (`demo@spendly.com` / `demo123`) and its 8 sample expenses (all dated in the current month) for manual verification.
- Note: Step 5 (Profile Page Backend, edit/change-password) is not required by this step. If it has been merged first, preserve its Edit profile / Change password links in the profile header; this step does not otherwise depend on or modify them.

## Routes
No new routes. The existing route is extended:

- `GET /profile` — as in Step 4, plus optional query parameters `date_from` and `date_to` (`YYYY-MM-DD`) that bound the expense queries inclusively. With neither parameter (or both empty) the page behaves exactly as before (all-time). With one parameter, only that bound is applied. On a malformed date or a reversed range (`date_from` after `date_to`), the page still renders the unfiltered (all-time) data with an `error` message (see Rules) — logged-in.

Keep the route function name `profile` and the path `/profile` unchanged so `url_for('profile')` throughout `base.html` keeps working. The filter is submitted by a GET form, so the chosen range lives in the URL (refresh/back/share preserve it); never store it in the session. The template also renders preset pill links — All Time (no parameters), This Month (`date_from` = first day of the current month, `date_to` = last day of the current month), Last 3 Months (first day of the month two months ago through the end of the current month), and Last 6 Months (first day of the month five months ago through the end of the current month) — with the matching pill marked active (no pill active for a custom range).

## Database changes
No database changes. Verified against `database/db.py`: `expenses.date` is already `TEXT NOT NULL` storing `YYYY-MM-DD` (Step 1 seed data writes `date(...).isoformat()`), so ranges are filtered with parameterised `AND date >= ?` / `AND date <= ?` clauses — lexicographic comparison is correct for ISO dates. No new tables, columns, constraints, indexes, or migrations, and the queries remain read-only `SELECT`s.

## Templates
- **Create:** None.
- **Modify:**
  - `templates/profile.html` — add a filter bar between the profile header and the stats row, inside `{% block content %}` and extending `base.html` as before:
    - Preset pill links — "All Time" (`url_for('profile')`), "This Month", "Last 3 Months", "Last 6 Months" (each `url_for('profile', date_from=..., date_to=...)` with the bounds defined under Routes) — with `is-active` styling on the pill matching the current range ("All Time" when unfiltered, none for a custom or invalid range); "All Time" doubles as the clear-filter action.
    - `<form method="GET" action="{{ url_for('profile') }}">` containing two `<input type="date">` fields named `date_from` and `date_to` (with a literal "to" separator and `aria-label`s, no visible From/To labels), with `value="{{ date_from|default('') }}"` / `value="{{ date_to|default('') }}"`, and an "Apply" submit button.
    - An error block (`{% if error %}<div class="auth-error">{{ error }}</div>{% endif %}` or an equivalent `.profile-` styled block) shown above the filter row.
    - When the active range matches no expenses, keep the existing empty states ("No expenses yet." / "No category data yet.") and zero totals — no new empty-state markup required.
    - Do not change the stats cards, recent-transactions table, or category breakdown markup beyond what the filter bar additions need.

## Files to change
- `app.py` — in `profile()`: read `request.args.get("date_from", "")` / `request.args.get("date_to", "")`, strip whitespace, validate each non-empty value with `datetime.strptime(value, "%Y-%m-%d")` (already imported) and check ordering; build one shared `WHERE user_id = ?` clause with optional static `AND date >= ?` / `AND date <= ?` fragments bound through a params list; apply that same clause to all three expense queries (summary, categories, recent); pass `date_from`, `date_to`, and `error` to the template. No other route changes.
- `templates/profile.html` — add the preset pills, GET filter form, and error block described above.
- `static/css/style.css` — add `.profile-filter*` styles (filter row, preset pills with active state, divider, date inputs, Apply button) reusing existing CSS variables and the existing `.form-input` class where practical; no hardcoded hex values; wrap/stack the filter row on narrow screens using the existing responsive breakpoints.

## Files to create
None.

## New dependencies
No new dependencies. Flask `request.args` and the standard-library `datetime` (already imported in `app.py`) are sufficient.

## Rules for implementation
- No SQLAlchemy or ORMs
- Parameterised queries only
- Passwords hashed with werkzeug
- Use CSS variables — never hardcode hex values
- All templates extend `base.html`
- No blueprints and no app factory — extend the existing `profile()` route directly in `app.py`; do not rename it or any other route function/endpoint
- Determine identity only from `session.get("user_id")`; ignore any other query parameters (e.g. a forged `user_id` must have no effect) and keep every expense query scoped with `WHERE user_id = ?`
- Keep the Step 4 guard unchanged: redirect unauthenticated visitors to `url_for("login")`; if the session user no longer exists, `session.clear()` before redirecting
- Read the range only from `request.args.get("date_from", "")` and `request.args.get("date_to", "")`; strip surrounding whitespace from both; an empty value means "unbounded on that side" (support one-sided ranges)
- Validate each non-empty bound with `datetime.strptime(value, "%Y-%m-%d")`; a malformed date, or `date_from` later than `date_to`, must not reach SQL — render the page with the unfiltered data, the submitted values preserved in the inputs, and `error="Please choose a valid date range."` (never a 500)
- Build the filter as a single shared clause: start from the static fragment `"WHERE user_id = ?"` with params `[user_id]`, append only the static fragments `" AND date >= ?"` and/or `" AND date <= ?"` (each with its bound appended to the params list). Never interpolate values into the SQL string (no f-strings/format/% on SQL); the variable part is only which static fragments are present
- Apply the identical clause and params to all three queries — summary (`COUNT(*)`/`COALESCE(SUM(amount), 0)`), category breakdown (`GROUP BY category ORDER BY total DESC, category ASC`), and recent transactions (`ORDER BY date DESC, id DESC LIMIT 5` within the range) — so stats, top category, bars, and the recent table always describe the same filtered set. Category percentages keep the existing calculation (share of the largest category total within the filtered set)
- Bounds are inclusive on both ends: an expense dated exactly `date_from` or exactly `date_to` is included
- Pass `date_from`/`date_to` (the stripped submitted strings) and `error` (`None` when valid/unfiltered) to `render_template("profile.html", ...)` on every render, including the error case; render them back into the `<input type="date">` values with normal Jinja autoescaping (never `|safe`)
- Keep queries read-only, use the single existing `get_db()` connection, and close it in a `finally` block; users with no expenses in range must render cleanly with `₹0.00`/`0` via the existing `COALESCE` handling
- Use `url_for('profile')` for the form action and every preset pill link (passing `date_from`/`date_to` keyword arguments for the ranged presets); scope new CSS under `.profile-filter` and make the filter row wrap on small screens
- Do not add POST handling, session storage, pagination, category filters, sorting options, or changes to other routes, templates, or the schema in this step

## Definition of done
- [ ] App starts with `venv/bin/python app.py` on port 5001 without errors, and `/`, `/login`, `/register`, `/privacy`, `/terms` still work
- [ ] `GET /profile` while logged out (with or without filter parameters) returns `302` to `/login` and reveals no data
- [ ] `GET /profile` with no parameters is unchanged: demo user shows 8 expenses, `₹226.75` total, same top category, category breakdown, and recent transactions as before this step
- [ ] The profile page shows the filter bar with preset pills and a GET form with `date_from`/`date_to` date inputs and an Apply button submitting to `url_for('profile')`, with submitted values preserved in the inputs after filtering
- [ ] `GET /profile?date_from=<first day of seeded month>&date_to=<5th seeded expense day>` (e.g. in Dec 2026: `date_from=2026-12-01&date_to=2026-12-12`) shows only in-range expenses in every section — e.g. 5 expenses and `₹162.50` for the seeded demo data in that example — with amounts/categories outside the range absent from the recent table and breakdown
- [ ] Bounds are inclusive: expenses dated exactly on `date_from` and exactly on `date_to` are included, and one-sided ranges (`date_from` only, `date_to` only) work
- [ ] The "Top category" stat, category order/totals, and bar percentages are all recomputed from the filtered set only
- [ ] A range matching no expenses (e.g. a future month) returns `200` with `₹0.00`, count `0`, top category `—`, and the existing empty-state messages, without a 500
- [ ] A malformed date (`date_from=abc`, `date_from=2026-13-40`) or a reversed range (`date_from` after `date_to`) returns `200` showing all-time data plus `"Please choose a valid date range."`, with the submitted values preserved in the inputs
- [ ] The filter bar shows All Time / This Month / Last 3 Months / Last 6 Months preset pills linking to the correct `date_from`/`date_to` ranges (This Month = first→last day of the current month, as in `?date_from=2026-04-01&date_to=2026-04-30`), with the active pill highlighted (none for a custom range) and "All Time" restoring the unfiltered view
- [ ] Expenses belonging to another user inside the range are excluded from all filtered totals, counts, categories, and recent transactions
- [ ] Whitespace-padded parameter values (`?date_from=%202026-12-01%20`) are treated as their stripped dates
- [ ] All queries remain parameterised `SELECT`s through `get_db()` with the connection closed in `finally`; the only dynamic SQL is the presence of static `AND date >= ?` / `AND date <= ?` fragments, and no writes occur
- [ ] No database schema changes, no new dependencies, no hardcoded hex colours in new CSS, the template still extends `base.html` and contains no `|safe`
