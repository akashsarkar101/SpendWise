# Implementation Plan — 07 Add Expense

**Source spec:** `.opencode/spec/07-add-expense.md` (repo, `feature/add-expense` branch)
**Branch:** `feature/add-expense` (already created from freshly pulled `main`; spec is the only change so far)
**Goal:** Replace the `GET /expenses/add` plain-text placeholder (`app.py` lines 321–323, "coming in Step 7") with a logged-in GET form + POST handler that validates `amount`/`category`/`date`/optional `description`, inserts one row into the existing `expenses` table for the session user, and redirects to `/profile` — so the new expense immediately appears in the profile totals, category breakdown, and recent transactions (including under Step 6's default "All Time" filter).

**Scope:** Modify `app.py` (imports, category constant, `add_expense()` only), `templates/profile.html` (add-expense link), `static/css/style.css` (profile link pill, only if needed). Create `templates/add_expense.html`. No changes to `database/db.py`, no schema changes, no new dependencies, no edit/delete (Steps 8–9), no route renames, no blueprints/app factory.

---

## Key decisions

1. **Extend the placeholder in place:** Change `@app.route("/expenses/add")` to `methods=["GET", "POST"]` in the existing `add_expense()` function. Keeping the endpoint name preserves `url_for('add_expense')`. GET and POST share one handler and one guard, mirroring `register()`/`login()`.
2. **Guard exactly like `profile()`:** No `session["user_id"]` → `302` to `url_for("login")` for both methods. The session user is then verified with one parameterised `SELECT id FROM users WHERE id = ?`; missing row → `session.clear()` + redirect to login. This also guarantees the insert's foreign key can never fail on a stale session, so no 500 path is reachable from a deleted user.
3. **Identity only from the session:** `user_id` in the INSERT is always `session["user_id"]`. Any `user_id` sent in form data is ignored by construction (it is never read).
4. **Validate in form order, first error wins, never 500:** amount (parse → finite → `> 0`) → category (exact match against the fixed Step 1 list) → date (`datetime.strptime(..., "%Y-%m-%d")`, already imported). Description never errors. On failure: re-render `add_expense.html` with `200`, the exact spec error string, and all four submitted (stripped) values passed back for repopulation; nothing is inserted.
5. **Fixed categories as one constant:** Define `EXPENSE_CATEGORIES = ["Food", "Transport", "Bills", "Health", "Entertainment", "Shopping", "Other"]` in `app.py` near `INVALID_DATE_RANGE_ERROR` (line 17) and pass it to the template — the `<select>` options and the server-side membership check then cannot drift apart. Match is case-sensitive (`food` is invalid).
6. **Amount parsing details:** `float(amount_text)` inside `try/except (TypeError, ValueError)`; then `math.isfinite()` (new `import math`) rejects `nan`/`inf`/`-inf` which `float()` otherwise accepts; then `<= 0` is a separate error (`"Amount must be greater than zero."`). Store the parsed float in the REAL column.
7. **Don't shadow the `date` class:** `app.py` imports `date` from `datetime` (line 5). Use a local name like `date_text` for the submitted value and pass `date=date_text` (or `date=date.today().isoformat()`) to the template — never assign to a variable named `date` before calling `date.today()`.
8. **Description storage:** Store the stripped text, or `None` (SQL `NULL`) when blank after stripping. The profile already renders `NULL` descriptions as `—`, so blank descriptions need no template work.
9. **Dates are permissive beyond format:** Any well-formed `YYYY-MM-DD` date is accepted (including future dates) — the spec deliberately adds no "not in the future" rule. On GET the date input defaults to `date.today().isoformat()`.
10. **No `required` attributes on the form:** HTML5 validation would block browser submissions before the server errors can be seen (spec DoD exercises each error message). `type="number" step="0.01" min="0"` stay as hints only; the server checks are authoritative.
11. **Reuse auth styling instead of inventing new classes:** `auth-section`/`auth-container`/`auth-header`/`auth-card`/`auth-error`/`form-group`/`form-input`/`btn-submit` already cover the whole page (verified in `static/css/style.css` lines 470–530 and `templates/register.html`). Only the profile "Add expense" pill needs new CSS, modelled on `.profile-filter-apply` (lines 907–918).

---

## Step 1 — `app.py`: imports, category constant, and the `add_expense()` handler

Add `import math` to the stdlib imports (lines 1–5), and after line 17:

```python
EXPENSE_CATEGORIES = [
    "Food", "Transport", "Bills", "Health",
    "Entertainment", "Shopping", "Other",
]
```

Replace the placeholder (lines 321–323) with:

```python
@app.route("/expenses/add", methods=["GET", "POST"])
def add_expense():
    user_id = session.get("user_id")
    if not user_id:
        return redirect(url_for("login"))

    conn = get_db()
    try:
        user = conn.execute(
            "SELECT id FROM users WHERE id = ?", (user_id,)
        ).fetchone()
        if user is None:
            session.clear()
            return redirect(url_for("login"))

        if request.method == "GET":
            return render_template(
                "add_expense.html",
                error=None,
                categories=EXPENSE_CATEGORIES,
                amount="",
                category="",
                date=date.today().isoformat(),
                description="",
            )

        amount_text = request.form.get("amount", "").strip()
        category = request.form.get("category", "").strip()
        date_text = request.form.get("date", "").strip()
        description = request.form.get("description", "").strip()

        def render_error(message):
            return render_template(
                "add_expense.html",
                error=message,
                categories=EXPENSE_CATEGORIES,
                amount=amount_text,
                category=category,
                date=date_text,
                description=description,
            )

        try:
            amount = float(amount_text)
        except (TypeError, ValueError):
            return render_error("Please enter a valid amount.")
        if not math.isfinite(amount):
            return render_error("Please enter a valid amount.")
        if amount <= 0:
            return render_error("Amount must be greater than zero.")
        if category not in EXPENSE_CATEGORIES:
            return render_error("Please choose a category.")
        try:
            datetime.strptime(date_text, "%Y-%m-%d")
        except ValueError:
            return render_error("Please enter a valid date.")

        try:
            conn.execute(
                "INSERT INTO expenses (user_id, amount, category, date, description) "
                "VALUES (?, ?, ?, ?, ?)",
                (user_id, amount, category, date_text,
                 description if description else None),
            )
            conn.commit()
        except sqlite3.IntegrityError:
            conn.rollback()
            return render_error("Could not save expense. Please try again.")

        return redirect(url_for("profile"))
    finally:
        conn.close()
```

Notes: `sqlite3` is already imported (line 3). Returning `render_template(...)` from inside `try` is safe — the `finally` still closes the connection. The nested `render_error` helper is optional; inline `render_template` calls with the same kwargs are equally fine. Do not touch `edit_expense`/`delete_expense` placeholders below this route.

## Step 2 — Create `templates/add_expense.html`

Model it on `templates/register.html` (extends `base.html`, `{% block title %}`, `{% block content %}`, error block above the form). Skeleton:

```html
{% extends "base.html" %}

{% block title %}Add expense — Spendly{% endblock %}

{% block content %}

<section class="auth-section">
    <div class="auth-container">

        <div class="auth-header">
            <h1 class="auth-title">Add expense</h1>
            <p class="auth-subtitle">Log a new expense</p>
        </div>

        <div class="auth-card">
            {% if error %}
            <div class="auth-error">{{ error }}</div>
            {% endif %}

            <form method="POST" action="{{ url_for('add_expense') }}">
                <div class="form-group">
                    <label for="amount">Amount</label>
                    <input type="number" id="amount" name="amount"
                           class="form-input" placeholder="0.00" step="0.01" min="0"
                           value="{{ amount|default('') }}">
                </div>
                <div class="form-group">
                    <label for="category">Category</label>
                    <select id="category" name="category" class="form-input">
                        <option value="" {% if not category %}selected{% endif %}>Choose a category</option>
                        {% for cat in categories %}
                        <option value="{{ cat }}" {% if cat == category %}selected{% endif %}>{{ cat }}</option>
                        {% endfor %}
                    </select>
                </div>
                <div class="form-group">
                    <label for="date">Date</label>
                    <input type="date" id="date" name="date" class="form-input"
                           value="{{ date|default('') }}">
                </div>
                <div class="form-group">
                    <label for="description">Description (optional)</label>
                    <input type="text" id="description" name="description"
                           class="form-input" placeholder="What was this for?"
                           value="{{ description|default('') }}">
                </div>
                <button type="submit" class="btn-submit">Add expense</button>
            </form>
        </div>

        <p class="auth-switch">
            <a href="{{ url_for('profile') }}">Back to profile</a>
        </p>

    </div>
</section>

{% endblock %}
```

Key points: field `name`s are exactly `amount`, `category`, `date`, `description`; the empty placeholder option is needed because without it the browser defaults the `<select>` to Food while the server receives `category=""` on a no-touch submit; the submitted category is re-selected after an error; the existing `.form-input` class styles the `<select>` adequately (verify visually — no new CSS expected for this file). Everything goes through normal Jinja autoescaping; no `|safe`.

## Step 3 — `templates/profile.html`: "Add expense" link + `static/css/style.css` pill

In the profile header (`templates/profile.html` lines 10–17), add the link as a third flex child after `.profile-identity` (which is `flex: 1 1 auto`, so the link lands at the right edge):

```html
<a class="profile-add-expense" href="{{ url_for('add_expense') }}">+ Add expense</a>
```

Add to the Profile section of `static/css/style.css`, modelled on `.profile-filter-apply` (lines 907–918), CSS variables only, no hex:

```css
.profile-add-expense {
    background: var(--accent);
    color: var(--paper-card);
    border-radius: 999px;
    padding: 0.45rem 1.1rem;
    font-size: 0.9rem;
    font-weight: 500;
    text-decoration: none;
    white-space: nowrap;
    transition: background 0.2s;
}
.profile-add-expense:hover { background: var(--ink); }
```

Check the existing `@media` blocks around `.profile-header` (lines 1159, 1183) and let the header wrap/stack as it already does on small screens — add a `flex-wrap: wrap` tweak only if the pill overflows at mobile widths in manual testing.

## Step 4 — Verification (scratch test-client script in `/tmp/opencode/`, never committed; demo DB untouched)

Use the same isolation pattern as `tests/test_date_filter_profile.py` (lines 35–51): `monkeypatch`-style assignment of `database.db.DB_PATH` to a temp file, then `init_db()` + `seed_db()`, drive `app.test_client()`. Do not hand-test against the real `expense_tracker.db` — a successful manual add would permanently change the demo user's 8 expenses / `₹226.75` baseline that other checks rely on. Cross-check stored rows with direct parameterised SQL.

1. **Regressions:** `GET /`, `/login`, `/register`, `/privacy`, `/terms`, `/profile` (logged in) → 200; `venv/bin/pytest` passes (existing date-filter suite).
2. **Logged-out guards:** `GET /expenses/add` and valid-form `POST /expenses/add` with no session → `302` to `/login`, zero rows inserted. Session with a deleted/nonexistent user id → session cleared, `302` to `/login`, no 500 (both GET and POST).
3. **GET form (logged in as demo):** `200`; form posts to `url_for('add_expense')`; fields named `amount`/`category`/`date`/`description`; category select has exactly the 7 fixed options plus the empty placeholder; date value = today (`date.today().isoformat()`); no error block.
4. **Valid POST:** amount `25.50`, category `Food`, today's date, description `Team lunch` → `302` to `/profile`; exactly one new row: `user_id` = demo id, `amount` `25.5`, `category` `Food`, submitted date string, description `Team lunch`; profile now shows 9 / `₹252.25`, the row in Recent Transactions, Food total up by `25.50`; the expense respects Step 6 filtering (visible under All Time, absent from a range excluding its date).
5. **Blank/whitespace handling:** description `""` and `"   "` → succeeds, stored `NULL`, profile shows `—`; amount `" 12.50 "` and description `" Lunch "` → stored trimmed (`12.5`, `Lunch`).
6. **Invalid matrix (each → `200`, exact error, values preserved, row count unchanged, no 500):** amount `""`/`abc`/`nan`/`inf` → `"Please enter a valid amount."`; amount `0`/`-5` → `"Amount must be greater than zero."`; category `""`/`food`/`Crypto` → `"Please choose a category."`; date `""`/`2026-13-40`/`12/01/2026`/`not-a-date` → `"Please enter a valid date."`. After an amount error with valid category/date entered, those fields still show the submitted values and the category stays selected.
7. **Ownership:** POST with forged `user_id` field set to another user's id → row owned by the session user; the other user's profile totals/counts unchanged; a second logged-in user's expenses never appear in demo's profile.
8. **Escaping:** description `<b>test</b>` valid POST → stored verbatim as text; profile and re-rendered form show `&lt;b&gt;test&lt;/b&gt;`, never raw HTML.
9. **Manual browser pass:** `venv/bin/python app.py` (port 5001) — click "+ Add expense" on the profile, submit empty (server error visible, not a browser `required` popup, since the form has no `required` attrs), submit valid → lands on profile with updated totals; check mobile width for the header pill and form.
10. **Static checks:** `git diff database/db.py` empty; `git diff` shows only `app.py`, `templates/add_expense.html` (new), `templates/profile.html`, `static/css/style.css`; no `|safe` in new template; template extends `base.html`; all SQL parameterised with `?`; connection closed in `finally`; no hex literals in new CSS (variables only); `edit_expense`/`delete_expense` placeholders unchanged; route function names `add_expense`, `edit_expense`, `delete_expense`, `profile` unchanged.

---

## Definition of Done Checklist

- [ ] `GET /expenses/add` renders the form logged-in (`date` = today, 7 fixed categories, no error) and `302`s to `/login` logged-out (stale session cleared, no 500)
- [ ] Valid `POST /expenses/add` inserts exactly one session-owned row with trimmed values (blank description → `NULL`) and `302`s to `/profile`, where totals/count/breakdown/recent all reflect it (demo baseline moves 8 / `₹226.75` by exactly the new amount)
- [ ] Every invalid case (bad/non-finite/zero/negative amount, missing/lowercase/unknown category, missing/malformed date) → `200` + exact spec error + preserved inputs + no insert
- [ ] Forged `user_id` ignored; other users' data untouched; HTML in description escaped everywhere
- [ ] Profile header has a working "+ Add expense" link via `url_for('add_expense')`; Steps 8–9 placeholders untouched
- [ ] Parameterised SQL only, commit on success, rollback on integrity error, conn closed in `finally`; `database/db.py` unchanged; no new dependencies; CSS variables only
- [ ] `venv/bin/pytest` passes; verification done against a temp DB, leaving the real demo seed (8 / `₹226.75`) pristine
