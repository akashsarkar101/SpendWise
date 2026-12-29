# Spec: Profile Page Backend

## Overview
The profile page backend adds the write-side routes behind the already-implemented profile page: a logged-in user can update their name and email, and change their password after confirming their current one. This is Step 5 of the Spendly roadmap. Step 4 already implemented `GET /profile` (account details plus spending summary in `app.py`); this step builds on it without changing its display behaviour, so later expense steps (7–9) and any future account settings operate on accurate, user-maintained account data. No expense creation, editing, or deletion is added here.

## Depends on
- Step 1 — Database Setup: the `users` table (`id`, `name`, `email` UNIQUE, `password_hash`, `created_at`), the `expenses` table, and `get_db()` in `database/db.py`.
- Step 2 — Registration: accounts created with trimmed name, lowercased email, and werkzeug-hashed passwords; its validation messages and `EMAIL_RE` pattern in `app.py`.
- Step 3 — Login and Logout: `session["user_id"]` set on login and cleared on logout, and `app.secret_key` session configuration.
- Step 4 — Profile Page: the implemented `GET /profile` route (`profile()` in `app.py`), `templates/profile.html`, the `inject_nav_user` context processor, and the existing auth guard pattern (redirect to login when logged out; `session.clear()` + redirect when the session user no longer exists).
- Seeded demo user (`demo@spendly.com` / `demo123`) for manual verification.

## Routes
- `GET /profile/edit` — render `profile_edit.html` prefilled with the logged-in user's current `name` and `email` — logged-in
- `POST /profile/edit` — validate the submitted `name`/`email` and run `UPDATE users SET name = ?, email = ? WHERE id = ?` for the session user; on success redirect (`302`) to `/profile`, on failure re-render `profile_edit.html` (`200`) with `error` and the submitted `name`/`email` preserved — logged-in
- `GET /profile/change-password` — render `change_password.html` with empty password fields — logged-in
- `POST /profile/change-password` — verify `current_password` against the stored hash, validate `new_password`/`confirm_password`, then store `generate_password_hash(new_password)`; on success redirect (`302`) to `/profile` (session kept intact), on failure re-render `change_password.html` (`200`) with `error` — logged-in

Keep the existing `GET /profile` route and function name `profile` unchanged so `url_for('profile')` in `base.html` keeps working. Name the new route functions `edit_profile` and `change_password`. All four routes follow the Step 4 guard: no `session["user_id"]` → redirect (`302`) to `url_for("login")`; session user row missing → `session.clear()` then redirect to login. Never take a user id from form data or query strings.

Edit-profile validation errors (reusing registration wording):
- Missing name → `"Name is required."`
- Missing or malformed email → `"Please enter a valid email address."`
- Email belonging to a different account → `"An account with this email already exists."`

Change-password validation errors:
- Current password does not verify → `"Current password is incorrect."`
- New password missing or under 8 characters → `"Password must be at least 8 characters."`
- Confirmation differs from new password → `"Passwords do not match."`
- New password equals the current password → `"New password must be different from your current password."`

## Database changes
No database changes. The existing `users` table already has every column needed (`database/db.py` SCHEMA: `name`, `email` UNIQUE NOT NULL, `password_hash` NOT NULL). This step only adds parameterised writes against that table:
- `UPDATE users SET name = ?, email = ? WHERE id = ?`
- `UPDATE users SET password_hash = ? WHERE id = ?`

No new tables, columns, constraints, or migrations.

## Templates
- **Create:**
  - `templates/profile_edit.html` — extends `base.html`, title `Edit profile — Spendly`, reuses the existing auth/form classes (`auth-section`, `auth-container`, `auth-header`, `auth-card`, `auth-error`, `form-group`, `form-input`, `btn-submit`) as in `register.html`/`login.html`. Form `method="POST"` with `action="{{ url_for('edit_profile') }}"`, fields `name` (text) and `email` (email) repopulated from Jinja variables (prefilled with the current values on GET), an `{% if error %}` block, and a "Back to profile" link using `url_for('profile')`. No password field.
  - `templates/change_password.html` — extends `base.html`, title `Change password — Spendly`, same reused auth/form classes and `error` block. Form `method="POST"` with `action="{{ url_for('change_password') }}"`, password fields `current_password`, `new_password`, and `confirm_password` (all `type="password"`, never repopulated), and a "Back to profile" link using `url_for('profile')`.
- **Modify:**
  - `templates/profile.html` — add "Edit profile" and "Change password" links (using `url_for('edit_profile')` and `url_for('change_password')`, styled with the existing `btn-ghost` class) in the profile header area next to the existing Logout link. Do not change the stats, recent-transactions, or category sections.
  - `static/css/style.css` — only if needed, a small `.profile-actions` rule to lay out the header action links; reuse existing CSS variables and classes, no new page layout.

## Files to change
- `app.py` — add `GET`/`POST /profile/edit` (`edit_profile`) and `GET`/`POST /profile/change-password` (`change_password`) directly in `app.py` (no blueprints): apply the Step 4 session guard, normalise/validate input reusing `EMAIL_RE`, perform the parameterised `UPDATE`s via `get_db()` with commit/rollback and connection close in `finally`, redirect to `url_for("profile")` on success, and re-render the relevant template with `error` (plus preserved `name`/`email` for edit) on failure. Leave `GET /profile`, login, register, logout, and the expense placeholder routes unchanged.
- `templates/profile.html` — add Edit profile / Change password links in the header.
- `static/css/style.css` — minimal `.profile-actions` layout rule if needed for the new header links.

## Files to create
- `templates/profile_edit.html`
- `templates/change_password.html`

## New dependencies
No new dependencies. Flask, `sqlite3`, and `werkzeug.security` (`generate_password_hash`, `check_password_hash`) are already in use.

## Rules for implementation
- No SQLAlchemy or ORMs
- Parameterised queries only
- Passwords hashed with werkzeug
- Use CSS variables — never hardcode hex values
- All templates extend `base.html`
- No blueprints and no app factory — add the routes directly in `app.py`; do not rename `profile` or any existing route function/endpoint
- Determine identity only from `session.get("user_id")`; never accept a user id from form data or query strings, and scope every `UPDATE` with `WHERE id = ?` bound to the session user
- Apply the Step 4 guard on all four routes: redirect unauthenticated visitors to `url_for("login")`; if the session user no longer exists, call `session.clear()` before redirecting
- Edit profile: read `request.form.get("name", "")` / `request.form.get("email", "")`, strip whitespace from both, lowercase the email, and validate server-side (non-empty name; `EMAIL_RE.fullmatch(email)`) — do not rely on HTML `required`/`type="email"` alone
- Edit profile: keeping your own email (including submitted with different casing) is allowed; an email owned by another account must fail cleanly — catch `sqlite3.IntegrityError` from the `UNIQUE(email)` constraint, `conn.rollback()`, and re-render with `"An account with this email already exists."` instead of a 500
- Change password: do not strip or modify any password field; verify the current password with `check_password_hash(row["password_hash"], current_password)`, require the new password to be at least 8 characters, match `confirm_password`, and differ from the current password; store only `generate_password_hash(new_password)`
- On success use POST-redirect-GET: commit, then `redirect(url_for("profile"))`. On any validation failure re-render the same template with `error=...`; for edit also pass the trimmed `name` and normalised `email` back so the form preserves them
- Keep the session intact after a successful password change (the user stays logged in); store no password or hash in the session, the templates, or the `error` variable
- Never repopulate password fields; render all values with normal Jinja autoescaping (never `|safe`), and never pass `password_hash` to a template
- Always close the `get_db()` connection in a `finally` block; roll back on integrity errors
- Use `url_for(...)` for every link and form action; reuse existing auth/form CSS classes and CSS variables
- Do not change the `GET /profile` display, expense routes, schema, or seeded data in this step

## Definition of done
- [ ] App starts with `venv/bin/python app.py` on port 5001 without errors, and `/`, `/login`, `/register`, `/privacy`, `/terms`, and the existing `GET /profile` display still work
- [ ] `GET` and `POST` to `/profile/edit` and `/profile/change-password` while logged out return `302` to `/login` and change nothing in the database
- [ ] A session containing a non-existent user id hitting any new route is cleared and redirected to `/login` instead of raising a `500`
- [ ] `GET /profile` shows "Edit profile" and "Change password" links pointing to `url_for('edit_profile')` / `url_for('change_password')`
- [ ] `GET /profile/edit` while logged in as the demo user returns `200` with the form prefilled with "Demo User" and "demo@spendly.com"
- [ ] `POST /profile/edit` with a new valid name/email returns `302` to `/profile`, updates exactly that user's row (whitespace trimmed, email stored lowercase), and the profile page and navbar show the new values
- [ ] Keeping the same email — including submitted with different casing or surrounding whitespace — succeeds and is stored lowercase
- [ ] `POST /profile/edit` with another account's email re-renders the form with `"An account with this email already exists."`, preserves the submitted name/email, changes no row, and does not return a `500`
- [ ] `POST /profile/edit` with an empty name or a missing/malformed email re-renders the form with the matching registration-style error and changes no row
- [ ] `GET /profile/change-password` returns `200` with empty `current_password`, `new_password`, and `confirm_password` fields
- [ ] `POST /profile/change-password` with a wrong current password re-renders with `"Current password is incorrect."` and leaves `password_hash` unchanged
- [ ] A new password under 8 characters, a mismatched confirmation, or a new password equal to the current one each re-render with their specified error and leave `password_hash` unchanged
- [ ] A valid password change returns `302` to `/profile`, stores a werkzeug hash (not plaintext) that verifies the new password, keeps the user logged in, and afterwards the old password fails login while the new password succeeds
- [ ] Submitting either form can only ever modify the session user's own row; another user's name, email, and password are untouched
- [ ] Password fields are never repopulated after an error, and special characters in name/email are HTML-escaped when repopulated (e.g. `<b>test</b>` does not render as HTML)
- [ ] All database access goes through `get_db()`, uses parameterised SQL only, commits on success, rolls back on integrity errors, and closes connections in `finally`
- [ ] No database schema changes, no new dependencies, no hardcoded hex colours, both new templates extend `base.html` and use `url_for(...)`
