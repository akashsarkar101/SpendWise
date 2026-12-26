# Spec: Login and Logout

## Overview
Login and logout let returning Spendly users start and end an authenticated session. A visitor submits the email and password they registered with; the app looks up the user in the existing `users` table and verifies the password against the stored werkzeug hash before recording the user's id in Flask's signed session. Logout clears that session. This is Step 3 of the Spendly roadmap, building on the database foundation (Step 1) and registration (Step 2) so later features such as the profile (Step 4) and expenses (Steps 7–9) can identify the logged-in user.

## Depends on
- Step 1 — Database Setup: the `users` table (unique `email`, `password_hash`) and `get_db()` helper in `database/db.py` must already exist and work.
- Step 2 — Registration: accounts are created via `POST /register` with werkzeug-hashed passwords and redirected to `/login` on success.
- The existing `/login` page (`templates/login.html`) and placeholder `/logout` route in `app.py` from the initial scaffold.

## Routes
- `GET /login` — render the sign-in form (`login.html`) — public
- `POST /login` — normalise the email, look up the user, verify the password hash; on success store `user_id` in the session and redirect (`302`) to `/`; on failure re-render `login.html` with an error and the preserved email — public
- `GET /logout` — clear the session and redirect (`302`) to `/`; safe no-op redirect when already logged out — logged-in (anonymous requests simply redirect to `/`)

These URL paths already exist in `app.py`; implement them in place and keep the route function names `login` and `logout` (and their `url_for` endpoints) unchanged. No other routes are added. Use the single generic error `"Invalid email or password."` for missing/malformed email, missing password, unknown email, or wrong password so the app does not reveal whether an email is registered.

## Database changes
No database changes. The existing `users` table already has `id`, `email` (UNIQUE, NOT NULL), and `password_hash` (NOT NULL); login only reads from it with a parameterised `SELECT`.

## Templates
- **Create:** None.
- **Modify:**
  - `templates/login.html` — add `value="{{ email|default('') }}"` to the email input so the submitted email survives an error; keep the existing `error` block, form `method="POST"`, action, input names, and `required`/`autofocus` attributes; never repopulate the password field and never use `|safe`.
  - `templates/base.html` — make the navbar auth-aware using Flask's `session`: when `session.get('user_id')` is set show a Profile link (`url_for('profile')`) and a Logout link (`url_for('logout')`); otherwise keep the existing Sign in (`url_for('login')`) and Get started (`url_for('register')`) links. Preserve existing classes and markup, and do not touch the landing modal hooks (`#how-it-works-button`, `#how-it-works-modal`).

## Files to change
- `app.py` — import `os`, `check_password_hash` from `werkzeug.security`, and `session` from `flask`; configure `app.secret_key`; update the `/login` route to accept `GET` and `POST` and implement credential verification and session creation; replace the `/logout` placeholder with session clearing and a redirect to the landing page.
- `templates/login.html` — repopulate the email input after a login error.
- `templates/base.html` — show Profile/Logout when logged in and Sign in/Get started when logged out.

## Files to create
None.

## New dependencies
No new dependencies. `werkzeug.security.check_password_hash` and Flask's built-in signed-cookie `session` are already available. Do not add `python-dotenv`, SQLAlchemy, or any ORM.

## Rules for implementation
- No SQLAlchemy or ORMs
- Parameterised queries only (`?` placeholders; never string formatting or f-strings in SQL)
- Passwords hashed with werkzeug — verify with `check_password_hash`; never compare, store, or log plaintext passwords
- Use CSS variables — never hardcode hex values
- All templates extend `base.html`
- No blueprints and no app factory — add/keep routes directly in `app.py` and do not rename existing route functions or endpoints
- Configure `app.secret_key` so Flask sessions work: read `SECRET_KEY` from the environment with a development fallback, e.g. `app.secret_key = os.environ.get("SECRET_KEY", "dev-secret-key-change-me")` (the project has no `.env` loader)
- Read form values with `request.form.get("email", "")` and `request.form.get("password", "")`
- Strip and lowercase the email before validating and querying, consistent with registration; do **not** strip or modify the password
- Use the parameterised query `SELECT id, password_hash FROM users WHERE email = ?` and verify with `check_password_hash(row["password_hash"], password)`
- Use the same generic error `"Invalid email or password."` for missing/malformed email, missing password, unknown email, and wrong password — never reveal whether an email exists
- On successful login, call `session.clear()` before setting `session["user_id"] = row["id"]`, then redirect to `/` via `url_for("landing")`; store no password, hash, name, or email in the session
- On login failure, re-render `login.html` with `error=...` and `email=<normalised email>`; rely on Jinja autoescaping (never `|safe`) and never pass the password back to the template
- Close every `get_db()` connection in a `finally` block
- On logout, call `session.clear()` and redirect to `/` via `url_for("landing")`; visiting `/logout` while logged out must redirect cleanly without error
- Do not implement `/profile` or any expense routes in this step; leave all other placeholder routes unchanged

## Definition of done
- [ ] App starts without errors and `/`, `/register`, `/privacy`, and `/terms` still respond normally
- [ ] `GET /login` returns `200` and renders the sign-in form with an empty email field
- [ ] `POST /login` with the seeded demo credentials (`demo@spendly.com` / `demo123`) returns a `302` redirect to `/` and sets `session["user_id"]` to that user's id
- [ ] `POST /login` with a newly registered user succeeds, including when the email is submitted with different casing or surrounding whitespace (e.g. `  DEMO@Spendly.com  `)
- [ ] After login, the navbar shows Profile and Logout links instead of Sign in and Get started; after logout it shows Sign in and Get started again
- [ ] Wrong password, unknown email, malformed email, empty email, or empty password re-renders `login.html` with `"Invalid email or password."` and leaves the session unauthenticated
- [ ] After a login error, the normalised email is preserved and HTML-escaped (e.g. entering `<b>test</b>` does not render as HTML), while the password field stays empty
- [ ] Login verifies passwords with `check_password_hash` only; no plaintext password or password hash is stored in the session cookie
- [ ] Unknown email and wrong password produce the exact same error message and status, with no account enumeration
- [ ] `GET /logout` clears the session (subsequent requests have no `user_id`) and redirects to `/`; calling it while logged out also redirects to `/` without error
- [ ] `app.secret_key` comes from `SECRET_KEY` when set and falls back to a development key when absent
- [ ] All database access goes through `get_db()`, uses parameterised SQL only, and closes connections in `finally`
- [ ] No database schema changes, no new dependencies, no hardcoded hex colours, and all templates still extend `base.html`
