# Spec: Registration

## Overview
Registration lets a new visitor create a Spendly account by submitting their name, email address, and password on the existing registration page. This is Step 2 of the Spendly roadmap, building on the database foundation from Step 1; it persists new users with hashed passwords so that the upcoming login and logout feature (Step 3) can authenticate them.

## Depends on
- Step 1 — Database Setup: the `users` table and `get_db()` helper in `database/db.py` must already exist and work.
- Existing `/register` page and `templates/register.html` form from the initial scaffold.

## Routes
- `POST /register` — validate the submitted name, email, and password; create a new user account; on success redirect (`302`) to `/login`, and on failure re-render `register.html` with an `error` message — public

The existing `GET /register` route remains unchanged and continues to render the form.

Validation and error messages to return via `error`:
- Missing name → `"Name is required."`
- Missing or malformed email → `"Please enter a valid email address."`
- Missing password or fewer than 8 characters → `"Password must be at least 8 characters."`
- Email already registered → `"An account with this email already exists."`

## Database changes
No database changes. The existing `users` table already has `name`, `email` (UNIQUE, NOT NULL), `password_hash` (NOT NULL), and `created_at`.

## Templates
- **Create:** None.
- **Modify:** `templates/register.html` — repopulate the `name` and `email` inputs from Jinja variables (e.g. `value="{{ name|default('') }}"` and `value="{{ email|default('') }}"`) so submitted values survive a validation or duplicate-email error. Keep the existing `error` block, input names, and form `action`/`method`; never repopulate the password field.

## Files to change
- `app.py` — import `request`, `redirect`, `url_for` from `flask`, `sqlite3`, and `generate_password_hash` from `werkzeug.security`; update the `/register` route to acce pt `GET` and `POST`, validate the form, insert the new user with `INSERT INTO users (name, email, password_hash) VALUES (?, ?, ?)`, commit on success, and handle validation and duplicate-email errors.
- `templates/register.html` — add `value` attributes to the name and email inputs so errors preserve what the user typed (password stays empty).

## Files to create
None.

## New dependencies
No new dependencies. `werkzeug` is already installed and used for password hashing.

## Rules for implementation
- No SQLAlchemy or ORMs
- Parameterised queries only
- Passwords hashed with werkzeug (`generate_password_hash`) — never store plaintext passwords
- Use CSS variables — never hardcode hex values
- All templates extend `base.html`
- No blueprints and no app factory — keep the route directly in `app.py`
- Keep the existing `GET /register` behavior and handle `POST` in the same route function (or a separate function that does not rename the existing `register` endpoint)
- Read form values with `request.form.get("name", "")`, `request.form.get("email", "")`, and `request.form.get("password", "")`
- Strip leading/trailing whitespace from `name` and `email`; do **not** strip the password
- Normalise email to lowercase before validating, checking, and inserting
- Validate email format server-side (non-empty local part, `@`, and a domain containing `.`) — the HTML `type="email"` check alone is not enough
- Check that `name` is non-empty and the password is at least 8 characters
- Use a parameterised `INSERT INTO users (name, email, password_hash) VALUES (?, ?, ?)` and call `conn.commit()` on success
- On duplicate email, catch `sqlite3.IntegrityError`, call `conn.rollback()`, and re-render `register.html` with the error message rather than returning a 500
- On any validation or duplicate-email error, pass the trimmed `name` and normalised `email` back to `render_template("register.html", error=..., name=..., email=...)` so the form preserves them
- Render repopulated values with normal Jinja escaping (`{{ name }}`, `{{ email }}`) — never use `|safe`; never repopulate or pass the password back to the template
- Always close the database connection in a `finally` block
- Do not implement login, sessions, or logout in this step

## Definition of done
- [ ] Running the app starts without errors and `GET /register` still displays the registration form
- [ ] Submitting the form with a new name, email, and password containing at least 8 characters creates exactly one row in `users` and responds with a `302` redirect to `/login`
- [ ] The new user's `password_hash` is a werkzeug hash and is not the plaintext password (`check_password_hash` verifies the original password)
- [ ] Submitting an email that already exists re-renders the form with `"An account with this email already exists."` and does not create a duplicate user or a 500 error
- [ ] Submitting a duplicate email with different casing (e.g. `TEST@Example.com`) is treated as the same account
- [ ] Submitting an empty name, empty email, malformed email, empty password, or a password shorter than 8 characters re-renders the form with the matching error message and inserts no user
- [ ] Whitespace around name/email is trimmed, email is stored lowercase, and passwords are hashed without trimming
- [ ] After any validation or duplicate-email error, the form still shows the submitted name and email, while the password field is empty
- [ ] Special characters in the name/email are safely escaped when repopulated (e.g. entering `<b>test</b>` does not render as HTML)
- [ ] All database access uses the existing `get_db()` helper and parameterised SQL only; connections are closed after each request
- [ ] Existing pages and routes such as `/`, `/login`, `/privacy`, and `/terms` continue to work
