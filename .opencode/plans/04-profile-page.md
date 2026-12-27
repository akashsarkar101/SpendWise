# Implementation Plan — 04 Profile Page

**Source spec:** `.opencode/spec/04-profile-page.md`
**Branch:** `feature/profile-page`
**Goal:** Replace the `/profile` placeholder with an authenticated profile page showing the logged-in user's account details and a spending summary scoped to that user.

---

## Scope

Files to modify:
- `app.py` — implement the protected `GET /profile` route and its read-only queries
- `static/css/style.css` — add `.profile-*` styles using existing CSS variables

Files to create:
- `templates/profile.html` — profile page extending `base.html`

No new routes beyond implementing `/profile`, no schema changes, no new dependencies, no ORM, no blueprints/app factory.

---

## Key Decisions

1. **Authentication guard first:** Check `session.get("user_id")` before touching the database; redirect to `url_for("login")` if absent.
2. **Stale session handling:** If the session `user_id` no longer matches a `users` row, call `session.clear()` and redirect to `/login` rather than raising or rendering broken data.
3. **Single connection, read-only:** Open one `get_db()` connection per request, run parameterised `SELECT`s, and close it in `finally`; never commit or write.
4. **Ownership scoping:** Every `expenses` query includes `WHERE user_id = ?` bound to the session user's id. Never accept an id from query params or forms.
5. **Aggregates in SQL:** Use `COUNT(*)`, `COALESCE(SUM(amount), 0)`, and `GROUP BY category` so zero-expense users render cleanly without Python-side loops over rows.
6. **Current month determined in Python:** Compute `date.today().strftime("%Y-%m")` and match with `substr(date, 1, 7) = ?` so it aligns with the seed script's `date.today()`.
7. **Display formatting in Python/template:** Compute initials, "Member since" month/year, and category percentages in `app.py`; format rupee amounts with `"%.2f"|format(...)` in the template.
8. **Safety:** Rely on Jinja autoescaping throughout; never use `|safe`. The only inline style is a server-calculated numeric percentage width.
9. **Styling:** Scope all new CSS under `.profile-`, reuse existing variables and typography, and match the existing 900px / 600px responsive breakpoints.

---

## Step 1 — Implement `/profile` in `app.py`

### 1.1 Imports

Add to the existing standard-library imports:

```python
from datetime import date, datetime
```

Keep existing imports (`os`, `re`, `sqlite3`, Flask helpers, werkzeug helpers, `database.db`) unchanged.

### 1.2 Replace the `/profile` placeholder

Keep `@app.route("/profile")` and the function name `profile` so `url_for('profile')` in `base.html` keeps working.

Implement this flow:

1. Read `user_id = session.get("user_id")`.
   - If falsy, return `redirect(url_for("login"))`.
2. Open `conn = get_db()` and wrap all access in `try ... finally: conn.close()`.
3. Fetch the user:
   ```python
   user = conn.execute(
       "SELECT id, name, email, created_at FROM users WHERE id = ?",
       (user_id,),
   ).fetchone()
   ```
   - If `user is None`: `session.clear()` and return `redirect(url_for("login"))`.
4. Fetch total count and total spent:
   ```sql
   SELECT COUNT(*) AS expense_count,
          COALESCE(SUM(amount), 0) AS total_spent
   FROM expenses
   WHERE user_id = ?
   ```
   Bind `(user_id,)`.
5. Fetch current-month spend:
   ```sql
   SELECT COALESCE(SUM(amount), 0) AS month_spent
   FROM expenses
   WHERE user_id = ?
     AND substr(date, 1, 7) = ?
   ```
   Bind `(user_id, date.today().strftime("%Y-%m"))`.
6. Fetch category breakdown:
   ```sql
   SELECT category, SUM(amount) AS total
   FROM expenses
   WHERE user_id = ?
   GROUP BY category
   ORDER BY total DESC, category ASC
   ```
   Bind `(user_id,)`.

   Convert rows to plain dicts with a percentage share:
   ```python
   total_spent = float(summary["total_spent"] or 0)
   categories = [
       {
           "category": row["category"],
           "total": float(row["total"]),
           "percent": round((row["total"] / total_spent) * 100, 1)
           if total_spent
           else 0,
       }
       for row in category_rows
   ]
   ```
7. Compute display helpers:
   - Initials from the first letters of up to the first two whitespace-separated name words, uppercased (e.g. `"Demo User"` → `"DU"`), with a safe fallback.
   - `member_since` from `created_at`:
     ```python
     try:
         member_since = datetime.strptime(
             user["created_at"], "%Y-%m-%d %H:%M:%S"
         ).strftime("%B %Y")
     except (TypeError, ValueError):
         member_since = user["created_at"]
     ```
8. Render `profile.html` with:
   - `user=user`
   - `initials=initials`
   - `member_since=member_since`
   - `expense_count=summary["expense_count"]`
   - `total_spent=total_spent`
   - `month_spent=float(month["month_spent"] or 0)`
   - `categories=categories`

Leave `/logout` and all other routes untouched.

---

## Step 2 — Create `templates/profile.html`

Extend `base.html` with `{% block title %}Your profile — Spendly{% endblock %}` and place the page inside `{% block content %}`.

Structure:

1. **Wrapper:** `<section class="profile-section"><div class="profile-container">…</div></section>`.
2. **Profile header card (`.profile-header`):**
   - `.profile-avatar` showing `{{ initials }}` (`aria-hidden="true"`).
   - `.profile-identity` containing:
     - `.profile-eyebrow` — "Your account"
     - `<h1 class="profile-name">{{ user["name"] }}</h1>`
     - `<p class="profile-email">{{ user["email"] }}</p>`
     - `<p class="profile-meta">Member since {{ member_since }}</p>`
   - Logout link: `<a href="{{ url_for('logout') }}" class="btn-ghost profile-logout">Log out</a>`.
3. **Summary cards (`.profile-stats`) — three cards:**
   - Total spent → `₹{{ "%.2f"|format(total_spent) }}`
   - Expenses logged → `{{ expense_count }}`
   - This month → `₹{{ "%.2f"|format(month_spent) }}`
4. **Category breakdown (`.profile-breakdown`):**
   - Heading: "Spending by category".
   - `{% if categories %}` render `<ul class="profile-category-list">` with one `.profile-category-row` per item:
     - `.profile-category-head` with `.profile-category-name` (`{{ item.category }}`) and `.profile-category-amount` (`₹{{ "%.2f"|format(item.total) }}`)
     - `.profile-category-track` containing `.profile-category-fill` with `style="width: {{ item.percent }}%;"`
   - `{% else %}` render `.profile-empty` with "No expenses yet." and a short helper line such as "Your spending summary will appear here once you log your first expense."
5. Ensure all variables use normal Jinja output (autoescaped); no `|safe`.

---

## Step 3 — Style the profile page in `static/css/style.css`

Add a `/* Profile page */` section before the Responsive section, using only existing CSS variables (no hex literals).

Suggested rules:

- `.profile-section` — page padding consistent with `.policy-section` (`4rem 2rem 5rem`).
- `.profile-container` — `max-width: 880px; margin: 0 auto;`.
- `.profile-header` — card surface (`--paper-card`, `1px solid --border`, `--radius-md`), flex row with avatar, identity, and logout button; `flex-wrap: wrap` for narrow screens.
- `.profile-avatar` — 64px circle, `--accent-light` background, `--accent` text, centered bold initials.
- `.profile-identity` — `flex: 1 1 auto; min-width: 0;`.
- `.profile-eyebrow` — small uppercase accent label matching `.policy-eyebrow` styling.
- `.profile-name` — display font (`--font-display`), around `2rem`.
- `.profile-email` — muted color with `overflow-wrap: anywhere` to prevent long emails overflowing; `.profile-meta` smaller and faint.
- `.profile-logout` — reuse `.btn-ghost`; keep it aligned to the right via `margin-left: auto`.
- `.profile-stats` — `display: grid; grid-template-columns: repeat(3, minmax(0, 1fr)); gap: 1rem; margin-bottom: 1.5rem;`.
- `.profile-stat` — card surface with padding; `.profile-stat-label` muted small text; `.profile-stat-value` bold ~`1.5rem` with `font-variant-numeric: tabular-nums`.
- `.profile-breakdown` — card surface with padding; `.profile-section-title` compact heading.
- `.profile-category-list` — unstyled list with vertical gaps.
- `.profile-category-row` / `.profile-category-head` — label and amount on one line, amount right-aligned and tabular.
- `.profile-category-track` — `height: 10px`, `--border-soft` background, pill radius, overflow hidden.
- `.profile-category-fill` — `height: 100%`, `--accent` background, pill radius; width comes from the inline percentage.
- `.profile-empty` — centered/dashed or subtly bordered empty-state box with title and muted body text.

Responsive additions inside the existing breakpoint blocks:
- `@media (max-width: 900px)`: stack `.profile-stats` to one column, and allow `.profile-header` to wrap.
- `@media (max-width: 600px)`: reduce `.profile-section` padding (match the policy pattern), reduce card padding, stack header content, keep the logout button full-width or below the identity block.

Do not alter existing styles, landing modal hooks, or other page classes.

---

## Step 4 — Verification

Use `venv/bin/python` with an inline Flask test client script; clean up any temporary users/expenses afterwards. Do not add persistent test files.

1. **Startup and regressions**
   - Import `app` with no errors.
   - `GET /`, `/login`, `/register`, `/privacy`, `/terms` still return `200`.
2. **Unauthenticated access**
   - `GET /profile` with no session returns `302` with `Location` ending `/login`.
   - Follow redirect → login page, no profile content shown.
3. **Seeded demo user**
   - `POST /login` with `demo@spendly.com` / `demo123` returns `302` to `/`.
   - `GET /profile` returns `200` and contains `Demo User`, `demo@spendly.com`, `Member since`, `8`, and `₹226.75`.
   - All seeded categories appear with totals summing to `226.75` in descending order.
   - Query the DB using the same month expression (`substr(date, 1, 7) = date.today's %Y-%m`) and confirm the rendered "This month" value matches.
4. **Empty state**
   - Register a temporary user, log in, `GET /profile` → `200`, contains `₹0.00`, `0`, and `No expenses yet.`; no 500.
5. **Ownership isolation**
   - Insert one expense for the temporary user (parameterised insert, then clean up).
   - Confirm their profile shows only their count/total/category and excludes demo user data.
6. **Stale session**
   - Set `session["user_id"]` to a non-existent id via `client.session_transaction()`; `GET /profile` returns `302` to `/login` and the session no longer contains `user_id`.
7. **Navigation/logout**
   - Logged-in page contains `/profile` and `/logout` links; logout link works and subsequent `/profile` redirects to `/login`.
   - Landing nav shows Sign in / Get started when logged out.
8. **Static checks**
   - `app.py` profile queries are parameterised and connection closes in `finally`.
   - `templates/profile.html` extends `base.html` and contains no `|safe`.
   - New CSS uses only variables for colors, `.profile-` prefixes, and has no hex literals.
   - No changes to `database/db.py`, `requirements.txt`, or unrelated templates/routes.

---

## Definition of Done Checklist

- [ ] App starts on port 5001 without errors; existing pages still work
- [ ] Logged-out `GET /profile` redirects `302` to `/login`
- [ ] Demo user profile shows name, email, "Member since" date, 8 expenses, and `₹226.75` total
- [ ] "This month" stat matches the logged-in user's current-month expense sum
- [ ] Category breakdown is ordered descending and sums to the total spent
- [ ] New/empty users see zeros and "No expenses yet." without errors
- [ ] Other users' expenses never appear in totals, counts, or categories
- [ ] Non-existent session user clears the session and redirects to `/login`
- [ ] Profile logout link works via `url_for('logout')`
- [ ] Navbar Profile/Logout behavior remains intact
- [ ] All SQL is parameterised, read-only, and connections close in `finally`
- [ ] New CSS uses CSS variables, no hex literals, `.profile-` prefix, responsive layout
- [ ] No schema changes, no new dependencies, and no changes to unrelated routes/templates
