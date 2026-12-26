# Implementation Plan — 03 Login and Logout

**Source spec:** `.opencode/spec/03-login-and-logout.md`
**Branch:** `feature/login-and-logout`
**Goal:** Implement session-based login and logout using the existing `users` table, werkzeug password verification, and auth-aware navigation.

---

## Scope

Files to modify:
- `app.py` — configure secret key, implement `POST /login`, replace `/logout` placeholder
- `templates/login.html` — preserve the email input after failed login
- `templates/base.html` — show Profile/Logout when authenticated

No new files, no new routes, no database schema changes, no new dependencies, no ORM.

---

## Key Decisions

1. **Session handling:** Use Flask's built-in signed-cookie `session`. Store only `session["user_id"]`; call `session.clear()` before setting it on login and again on logout.
2. **Secret key:** Set `app.secret_key = os.environ.get("SECRET_KEY", "dev-secret-key-change-me")` immediately after creating `app`, since the project has no `.env` loader.
3. **Login endpoint:** Keep the existing `login` endpoint and extend `/login` to accept `GET` and `POST`. `GET` keeps rendering `login.html`.
4. **Normalisation:** Reuse the existing `EMAIL_RE` and normalise email with `.strip().lower()`; never trim or alter the password.
5. **Uniform auth error:** Return `200` with `"Invalid email or password."` for missing/malformed email, empty password, unknown email, and wrong password. Do not reveal whether an email exists.
6. **Database access:** Use a single read-only parameterised query and close the connection in a `finally` block. No `commit()` needed.
7. **Template safety:** Preserve only the normalised email on error, rely on Jinja autoescaping, never use `|safe`, and never repopulate the password field.
8. **Navigation:** Use `session.get('user_id')` in `base.html` to switch between Profile/Logout and Sign in/Get started.

---

## Step 1 — Update `app.py`

### 1.1 Imports and secret key

- Add `import os`
- Update Flask import to include `session`:
  ```python
  from flask import Flask, redirect, render_template, request, session, url_for
  ```
- Update werkzeug import:
  ```python
  from werkzeug.security import check_password_hash, generate_password_hash
  ```
- After `app = Flask(__name__)`, add:
  ```python
  app.secret_key = os.environ.get("SECRET_KEY", "dev-secret-key-change-me")
  ```
- Keep existing database imports and startup initialization unchanged.

### 1.2 `/login` route

Change decorator to `@app.route("/login", methods=["GET", "POST"])` and keep the function name `login`.

For `POST`:
1. Read form values:
   ```python
   email = request.form.get("email", "").strip().lower()
   password = request.form.get("password", "")
   ```
2. Validate presence/format before querying:
   - If `not email`, `not EMAIL_RE.fullmatch(email)`, or `not password`:
     ```python
     return render_template(
         "login.html", error="Invalid email or password.", email=email
     )
     ```
3. Look up the user with a parameterised query:
   ```python
   conn = get_db()
   try:
       user = conn.execute(
           "SELECT id, password_hash FROM users WHERE email = ?", (email,)
       ).fetchone()
   finally:
       conn.close()
   ```
4. If `user is None` or `not check_password_hash(user["password_hash"], password)`:
   - Re-render `login.html` with `error="Invalid email or password."` and preserved `email`.
5. On success:
   ```python
   session.clear()
   session["user_id"] = user["id"]
   return redirect(url_for("landing"))
   ```
6. Store nothing else in the session (no email, name, password, or hash).

For `GET`: keep `return render_template("login.html")`.

### 1.3 `/logout` route

Replace the placeholder body while keeping the route path, `GET` method, and function name `logout`:

```python
@app.route("/logout")
def logout():
    session.clear()
    return redirect(url_for("landing"))
```

This must redirect cleanly to `/` even when no user is logged in.

Leave `/profile` and all expense placeholders untouched.

---

## Step 2 — Update templates

### 2.1 `templates/login.html`

- Add `value="{{ email|default('') }}"` to the existing email `<input>` (lines 23–25).
- Keep the existing `error` block, form `method="POST"`, `action="/login"`, input names, placeholders, `required`, and `autofocus`.
- Do not add any value attribute to the password input.
- Do not use `|safe`.

### 2.2 `templates/base.html`

Replace the `.nav-links` contents with an auth-aware branch:

```html
<div class="nav-links">
    {% if session.get('user_id') %}
    <a href="{{ url_for('profile') }}">Profile</a>
    <a href="{{ url_for('logout') }}">Logout</a>
    {% else %}
    <a href="{{ url_for('login') }}">Sign in</a>
    <a href="{{ url_for('register') }}" class="nav-cta">Get started</a>
    {% endif %}
</div>
```

- Keep all existing classes, footer, brand markup, and landing modal JS hooks unchanged.
- `session` is available in templates automatically via Flask; no route change is needed to pass it.

---

## Step 3 — Verification

Use `venv/bin/python` with an inline Flask test client script (no persistent test files). Clean up any temporary test user afterward.

1. **Startup and existing routes**
   - Import `app` without errors.
   - `GET /`, `/login`, `/register`, `/privacy`, and `/terms` return `200`.

2. **Login form**
   - `GET /login` renders the form with an empty email value and `action="/login"`.

3. **Successful login with seeded demo user**
   - `POST /login` with `demo@spendly.com` / `demo123` returns `302` with `Location: /`.
   - Session contains `user_id` matching the demo user's id from `users`.
   - Session contains no password, hash, email, or name keys.

4. **Email normalisation**
   - `POST /login` with `  DEMO@Spendly.com  ` / `demo123` succeeds with `302` to `/`.
   - Test a newly registered temporary account, then delete that user from the DB afterward.

5. **Failed login cases**
   - Wrong password, unknown email, malformed email, empty email, and empty password each return `200` containing `"Invalid email or password."`.
   - Session remains without `user_id`.
   - Unknown email and wrong password produce the same error message and response status.
   - Submitted email is preserved in the email input; password input has no value.

6. **Escaping**
   - Submitting `<b>test</b>` as email re-renders with escaped output (`&lt;b&gt;test&lt;/b&gt;`) and does not render raw HTML.

7. **Authenticated navigation**
   - While logged in, the `<nav>` block contains `/profile` and `/logout` links and not Sign in/Get started.
   - After logout, the `<nav>` block contains `/login` and `/register` links again.

8. **Logout**
   - `GET /logout` returns `302` to `/` and clears `user_id` from the session.
   - Calling `GET /logout` while logged out also returns `302` to `/` with no error.

9. **Secret key**
   - With `SECRET_KEY` unset, `app.secret_key` equals the development fallback.
   - With `SECRET_KEY=test-secret` set before import, `app.secret_key == "test-secret"`.

10. **Static checks**
    - `app.py` contains only parameterised SQL in login, and `get_db()` connections close in `finally`.
    - No changes to `database/db.py`, `requirements.txt`, or other routes/templates.
    - No hardcoded hex colours added; all templates still extend `base.html`.

---

## Definition of Done Checklist

- [ ] App starts and existing routes (`/`, `/register`, `/privacy`, `/terms`) still work
- [ ] `GET /login` renders the sign-in form with an empty email field
- [ ] Seeded demo user login returns `302` to `/` and sets `session["user_id"]`
- [ ] Newly registered users can log in, including with mixed-case/whitespace emails
- [ ] Navbar switches between Profile/Logout and Sign in/Get started based on session
- [ ] All invalid credential cases render `"Invalid email or password."` with no session and no account enumeration
- [ ] Error responses preserve escaped email and keep password empty
- [ ] Password verification uses `check_password_hash`; no sensitive values stored in session
- [ ] `GET /logout` clears session and redirects to `/`, including when already logged out
- [ ] `app.secret_key` uses `SECRET_KEY` env var with development fallback
- [ ] All SQL is parameterised and connections close in `finally`
- [ ] No schema changes, new dependencies, or hardcoded hex colours
