# Implementation Plan — 06 Date Filter for Profile Page

**Source spec:** `.opencode/spec/06-date-filter-profile-page.md` (repo, `feature/date-filter-profile-page` branch)
**Branch:** `feature/date-filter-profile-page`
**Goal:** Extend `GET /profile` with optional inclusive `date_from`/`date_to` query params so the stats cards, category breakdown (incl. top category + bars), and recent-5 table all describe only the selected range — with no-params behaviour byte-for-byte the Step 4 status quo.

**Scope:** Modify `app.py` (`profile()` only), `templates/profile.html`, `static/css/style.css`. Create nothing. No new routes, no POST, no schema changes, no new dependencies, no session storage of the filter.

---

## Key decisions

1. **One shared clause, three queries:** Build `where_clause`/`params` once from static fragments only (`"WHERE user_id = ?"`, optionally `" AND date >= ?"`, `" AND date <= ?"`) and reuse for summary, categories, and recent queries. This guarantees every section describes the same filtered set. Values are only ever bound via `?` — the f-string (if used to splice the clause) contains only the static-fragment variable, never dates/user input.
2. **Validate before SQL, fall back to all-time + error:** Parse non-empty bounds with `datetime.strptime(v, "%Y-%m-%d")`; malformed input or `date_from > date_to` → `error = "Please choose a valid date range."`, clauses discarded (all-time data), submitted strings preserved in the inputs. Never a 500, never silently-empty wrong totals.
3. **Empty bound = unbounded:** One-sided ranges are first-class (only the present fragment is appended). `filter_applied = error is None and bool(date_from or date_to)` drives the notice/Clear UI.
4. **ISO text comparison:** `expenses.date` is `YYYY-MM-DD` TEXT (verified `database/db.py:23`), so `>=`/`<=` string comparison is chronologically correct and inclusive on both ends — no date functions in SQL needed.
5. **Percentages/top-category/min-recent unchanged:** They recompute naturally because category rows come from the filtered query (`percent` = share of largest filtered category total; recent = `ORDER BY date DESC, id DESC LIMIT 5` *within* range).
6. **Existing guard/connection untouched:** Same session check, stale-user `session.clear()` + redirect, single `get_db()` conn closed in `finally`. Identity only from `session["user_id"]`; all other query params ignored.

---

## Step 1 — `app.py`: parse, validate, build clause (inside `profile()`, after the user fetch/guard, before the expense queries)

```python
date_from = request.args.get("date_from", "").strip()
date_to = request.args.get("date_to", "").strip()

error = None
from_dt = to_dt = None
try:
    if date_from:
        from_dt = datetime.strptime(date_from, "%Y-%m-%d")
    if date_to:
        to_dt = datetime.strptime(date_to, "%Y-%m-%d")
except ValueError:
    error = "Please choose a valid date range."
else:
    if from_dt and to_dt and from_dt > to_dt:
        error = "Please choose a valid date range."

where_clause = "WHERE user_id = ?"
params = [user_id]
filter_applied = False
if error is None:
    if date_from:
        where_clause += " AND date >= ?"
        params.append(date_from)
        filter_applied = True
    if date_to:
        where_clause += " AND date <= ?"
        params.append(date_to)
        filter_applied = True
```

Then change the three existing queries to use the shared clause (removing their hard-coded `WHERE user_id = ?`), e.g.:

```sql
SELECT COUNT(*) AS expense_count, COALESCE(SUM(amount), 0) AS total_spent
FROM expenses {where_clause}
```
```sql
SELECT category, SUM(amount) AS total
FROM expenses {where_clause}
GROUP BY category ORDER BY total DESC, category ASC
```
```sql
SELECT amount, category, date, description
FROM expenses {where_clause}
ORDER BY date DESC, id DESC LIMIT 5
```

All executed as `conn.execute(sql, params)`. Add `date_from=date_from, date_to=date_to, error=error, filter_applied=filter_applied` to the existing `render_template("profile.html", ...)` call. No imports needed (`request`, `datetime` already present); no other route touched.

## Step 2 — `templates/profile.html`: filter form (between `</header>` and `.profile-stats`, line ~18)

```html
<section class="profile-card profile-filter">
    {% if error %}
    <div class="auth-error">{{ error }}</div>
    {% endif %}
    <form class="profile-filter-form" method="GET" action="{{ url_for('profile') }}">
        <div class="form-group profile-filter-field">
            <label for="date_from">From</label>
            <input type="date" id="date_from" name="date_from" class="form-input"
                   value="{{ date_from|default('') }}">
        </div>
        <div class="form-group profile-filter-field">
            <label for="date_to">To</label>
            <input type="date" id="date_to" name="date_to" class="form-input"
                   value="{{ date_to|default('') }}">
        </div>
        <button type="submit" class="btn-ghost">Filter</button>
    </form>
    {% if filter_applied %}
    <p class="profile-filter-notice">
        Showing expenses{% if date_from %} from {{ date_from }}{% endif %}{% if date_to %} to {{ date_to }}{% endif %}
        · <a href="{{ url_for('profile') }}">Clear filter</a>
    </p>
    {% endif %}
</section>
```

(reusing `form-group`/`form-input`/`btn-ghost`/`auth-error` classes; stats/grid/empty-state markup unchanged; if Step 5's header links are present from a prior merge, leave them alone.)

## Step 3 — `static/css/style.css`: `.profile-filter*` styles (Profile section, CSS variables only)

```css
.profile-filter { margin-bottom: 1.25rem; }
.profile-filter-form { display: flex; gap: 1rem; align-items: flex-end; flex-wrap: wrap; }
.profile-filter-form .form-group { margin-bottom: 0; }
.profile-filter-field { flex: 1 1 180px; }
.profile-filter-notice { margin-top: 1rem; font-size: 0.9rem; color: var(--ink-muted); }
.profile-filter-notice a { color: var(--accent); }
```

Plus in the existing `@media (max-width: 600px)` block: `.profile-filter-form { flex-direction: column; align-items: stretch; }` (fields/buttons full width).

## Step 4 — Verification (inline test-client script in `/tmp/opencode/`, temp users/expenses, cleaned up afterwards; demo user read-only)

Derive seeded-month dates from `date.today()` in the script (seed writes current-month days 1,3,6,9,12,15,18,21) and cross-check expected sums with direct parameterised SQL.

1. **Regressions:** `GET /`, `/login`, `/register`, `/privacy`, `/terms` → 200; logged-out `GET /profile?date_from=...&date_to=...` → 302 `/login`.
2. **No params unchanged:** demo → 8 expenses, `₹226.75`, top category `Bills`, same breakdown/recent-5 as pre-change; whitespace-padded params (`%202026-12-01%20`) behave as stripped.
3. **Both bounds (inclusive):** `from=<YYYY-MM-01>&to=<YYYY-MM-12>` → 5 expenses, `₹162.50`; rows dated exactly on each bound present, later rows (15th/18th/21st) absent from stats, categories, top category, and recent table. Boundary spot-check `from=<…-06>&to=<…-15>` → 4 expenses, `₹165.50`.
4. **One-sided:** `from=<…-16>` only → 2 expenses, `₹18.75`; `to=<…-03>` only → 2 expenses, `₹42.50`.
5. **Empty range:** future range (e.g. `2099-01-01`–`2099-01-31`) → 200, `₹0.00`, count `0`, top `—`, both existing empty states, no 500.
6. **Invalid input:** `date_from=abc`, `date_from=2026-13-40`, and reversed `from=…-12&to=…-01` → each 200 with `"Please choose a valid date range."`, all-time totals shown, bad values preserved (escaped) in inputs, no notice/Clear shown.
7. **UI/state:** valid filter → notice text with the set bounds + Clear link (`/profile`, no query string) restoring all-time view; forged `?user_id=<other>` param changes nothing; another user's in-range expense (insert temp, then clean up) never appears in totals/categories/recent.
8. **Static checks:** `git diff database/db.py` empty; only static `AND date >= ?`/`<= ?` fragments are dynamic in SQL (no values interpolated); conn closed in `finally`; template extends `base.html`, no `|safe`, form/Clear use `url_for('profile')`; new CSS is variables-only with no hex literals; `venv/bin/pytest` (no tests exist — expect "no tests ran").

---

## Definition of Done Checklist

- [ ] No-params `/profile` identical to Step 4 behaviour (demo: 8, `₹226.75`, `Bills`)
- [ ] Inclusive two-sided and one-sided filtering applied consistently to summary, top category, breakdown/bars, and recent-5
- [ ] Malformed/reversed ranges → 200 + `"Please choose a valid date range."` + all-time data + preserved inputs, never 500
- [ ] Empty-match range → zeros + `—` + existing empty states
- [ ] Notice + Clear filter shown only when a valid filter is active; Clear restores all-time
- [ ] Other users' expenses and forged query params excluded/ignored; logged-out still redirected
- [ ] Parameterised SQL only (static fragments + bound params), single conn closed in `finally`, read-only
- [ ] No schema/dependency changes; CSS variables only; responsive form stacking
