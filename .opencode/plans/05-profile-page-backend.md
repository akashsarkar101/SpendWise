# Implementation Plan — 05 Profile Page Backend

**Source spec:** `.opencode/spec/05-profile-page-backend.md`
**Branch:** `feature/profile-page-backend`
**Goal:** Add the write-side profile routes — edit name/email and change password — behind the Step 4 `GET /profile`, without changing its display behaviour, schema, or any existing route.

---

## Scope

Files to modify:
- `app.py` — add `edit_profile` (`GET`/`POST /profile/edit`) and `change_password` (`GET`/`POST /profile/change-password`)
- `templates/profile.html` — add Edit profile / Change password links in the profile header
- `static/css/style.css` — small `.profile-actions` rule (flex row, wraps; reset `margin-left` in the 600px block)

Files to create:
- `templates/profile_edit.html`
- `templates/change_password.html`

No schema changes, no new dependencies, no blueprints/app factory, no ORM.

---

## Key Decisions

1. **Guard first, once per route function:** At the top of each new route, require `session.get("user_id")` (else redirect to `url_for("login")`), then fetch the user row with a parameterised `SELECT ... WHERE id = ?` via `get_db()` (closed in `finally`). If the row is missing, `session.clear()` and redirect to login — matching Step 4 and covering stale sessions on both GET and POST. Leaving the existing `profile()` untouched; the guard is duplicated in the two new functions rather than refactored.
2. **Identity only from the session:** Every `UPDATE` is scoped `WHERE id = ?` bound to the session user id. Nothing is read from form data or query strings.
3. **Edit profile validation mirrors registration:** Strip `name`/`email`, lowercase email, reuse `EMAIL_RE`; error strings `"Name is required."`, `"Please enter a valid email address."`. Duplicate email of another account surfaces via `sqlite3.IntegrityError` on the `UNIQUE(email)` constraint → rollback + re-render with `"An account with this email already exists."` (keeping your own email, in any casing, never conflicts on your own row).
4. **Change password order:** verify `current_password` with `check_password_hash` → new password ≥ 8 chars → new == confirm → new != current. Store only `generate_password_hash(new_password)`. Passwords are never stripped.
5. **POST-redirect-GET:** On success commit and `redirect(url_for("profile"))` (navbar/profile pick up new name/email via the existing `inject_nav_user` processor and `GET /profile`). On failure re-render the same template with `error`; edit also passes back trimmed `name`/normalised `email`. Password fields are never repopulated and `password_hash` is never passed to a template.
6. **Session kept after password change:** Do not clear/modify the session on success — the user stays logged in; old password simply stops working at next login.
7. **Templates reuse auth styling:** Copy the `register.html` structure (`auth-section`/`auth-card`/`auth-error`/`form-group`/`form-input`/`btn-submit`) with `url_for(...)` form actions and a "Back to profile" link; Jinja autoescaping only, never `|safe`.

---

## Step 1 — Add routes to `app.py`

Insert after `profile()` and before the expense placeholders. No new imports needed (`sqlite3`, `check_password_hash`, `generate_password_hash`, `request`, `session`, `redirect`, `render_template`, `url_for` already imported).

### 1.1 `edit_profile`

```python
@app.route("/profile/edit", methods=["GET", "POST"])
def edit_profile():
    user_id = session.get("user_id")
    if not user_id:
        return redirect(url_for("login"))

    conn = get_db()
    try:
        user = conn.execute(
            "SELECT id, name, email FROM users WHERE id = ?", (user_id,)
        ).fetchone()
    finally:
        conn.close()

    if user is None:
        session.clear()
        return redirect(url_for("login"))

    if request.method == "POST":
        name = request.form.get("name", "").strip()
        email = request.form.get("email", "").strip().lower()

        error = None
        if not name:
            error = "Name is required."
        elif not email or not EMAIL_RE.fullmatch(email):
            error = "Please enter a valid email address."

        if error:
            return render_template(
                "profile_edit.html", error=error, name=name, email=email
            )

        conn = get_db()
        try:
            conn.execute(
                "UPDATE users SET name = ?, email = ? WHERE id = ?",
                (name, email, user_id),
            )
            conn.commit()
        except sqlite3.IntegrityError:
            conn.rollback()
            return render_template(
                "profile_edit.html",
                error="An account with this email already exists.",
                name=name,
                email=email,
            )
        finally:
            conn.close()

        return redirect(url_for("profile"))

    return render_template(
        "profile_edit.html", name=user["name"], email=user["email"]
    )
```

### 1.2 `change_password`

```python
@app.route("/profile/change-password", methods=["GET", "POST"])
def change_password():
    user_id = session.get("user_id")
    if not user_id:
        return redirect(url_for("login"))

    conn = get_db()
    try:
        user = conn.execute(
            "SELECT id, password_hash FROM users WHERE id = ?", (user_id,)
        ).fetchone()
    finally:
        conn.close()

    if user is None:
        session.clear()
        return redirect(url_for("login"))

    if request.method == "POST":
        current_password = request.form.get("current_password", "")
        new_password = request.form.get("new_password", "")
        confirm_password = request.form.get("confirm_password", "")

        error = None
        if not check_password_hash(user["password_hash"], current_password):
            error = "Current password is incorrect."
        elif len(new_password) < 8:
            error = "Password must be at least 8 characters."
        elif new_password != confirm_password:
            error = "Passwords do not match."
        elif new_password == current_password:
            error = "New password must be different from your current password."

        if error:
            return render_template("change_password.html", error=error)

        conn = get_db()
        try:
            conn.execute(
                "UPDATE users SET password_hash = ? WHERE id = ?",
                (generate_password_hash(new_password), user_id),
            )
            conn.commit()
        finally:
            conn.close()

        return redirect(url_for("profile"))

    return render_template("change_password.html")
```

---

## Step 2 — Create templates

Copy the `register.html` skeleton for both; `name`/`email` inputs carry `value="{{ name|default('') }}"` / `value="{{ email|default('') }}"`, keep `required`, add sensible `autocomplete` (`name`, `email`, `current-password`, `new-password` ×2). Password inputs have no `value`.

- `templates/profile_edit.html` — title block `Edit profile — Spendly`; heading "Edit your profile"; form `method="POST" action="{{ url_for('edit_profile') }}"` with `name` (text, autofocus) and `email` (email) fields, submit "Save changes"; below the card, `.auth-switch` paragraph with "Back to profile" → `url_for('profile')`.
- `templates/change_password.html` — title block `Change password — Spendly`; heading "Change your password"; form `method="POST" action="{{ url_for('change_password') }}"` with `current_password`, `new_password` (placeholder "Min. 8 characters"), `confirm_password` fields, submit "Change password"; same back link.

---

## Step 3 — Profile header links + CSS

In `templates/profile.html`, inside `.profile-header` after `.profile-identity`, add:

```html
<div class="profile-actions">
    <a href="{{ url_for('edit_profile') }}" class="btn-ghost">Edit profile</a>
    <a href="{{ url_for('change_password') }}" class="btn-ghost">Change password</a>
</div>
```

In `static/css/style.css` (Profile page section, variables only — no hex):

```css
.profile-actions {
    display: flex;
    gap: 0.75rem;
    flex-wrap: wrap;
    margin-left: auto;
}
```

And in the existing `@media (max-width: 600px)` block (header already stacks to a column): `.profile-actions { margin-left: 0; }`.

---

## Step 4 — Verification

Use `venv/bin/python` with an inline Flask test-client script against a **copy/temporary DB** or restore state afterwards; do not add persistent test files and do not leave the seeded demo user modified. Cover:

1. **Regressions:** `GET /`, `/login`, `/register`, `/privacy`, `/terms`, `/profile` (logged in) still `200`; app imports and starts on 5001.
2. **Logged out:** `GET`+`POST` × both new routes → `302` to `/login`, DB unchanged.
3. **Stale session:** `session_transaction` with a non-existent `user_id` → any new route `302` to `/login`, session cleared, no 500.
4. **Edit GET:** prefilled with demo name/email; profile page contains both new links.
5. **Edit POST valid:** updates only that row (trimmed name, lowercased email), `302` to `/profile`, profile + navbar show new values; keeping own email with different casing/whitespace succeeds.
6. **Edit POST failures:** empty name / bad email / another user's email → `200` with the specified errors, values preserved (HTML-escaped), DB unchanged.
7. **Change-password failures:** wrong current / short new / mismatched confirm / new == current → `200` with the specified errors, `password_hash` unchanged, password fields empty in the response.
8. **Change-password success:** `302` to `/profile`, still logged in, stored hash verifies the new password (and not the old); logout + login with old password fails, with new password succeeds.
9. **Isolation:** a second user's row is untouched by both forms.
10. **Static checks:** parameterised SQL only, connections closed in `finally`, no `|safe`, templates extend `base.html` and use `url_for`, no hex literals added, no schema/dependency changes (`git diff database/db.py` empty).

---

## Definition of Done Checklist

- [ ] App runs on port 5001; all pre-existing pages/routes unchanged in behaviour
- [ ] All four new route handlers redirect logged-out users to `/login` and clear stale sessions
- [ ] Edit profile works (incl. own-email casing), validates, and handles duplicate email without a 500
- [ ] Change password verifies current password, validates new/confirm, hashes with werkzeug, keeps session
- [ ] Both forms only ever modify the session user's row
- [ ] Profile header shows Edit profile / Change password links; new templates extend `base.html`, use `url_for`, never repopulate passwords
- [ ] Parameterised SQL only; connections closed in `finally`; rollback on integrity error
- [ ] No schema changes, no new dependencies, no hardcoded hex colours
