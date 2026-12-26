# Implementation Plan — 02 Registration

**Source spec:** `.opencode/spec/02-registration.md`
**Branch:** `feature/registration`
**Goal:** Implement user registration so `POST /register` validates the form, stores new users with werkzeug-hashed passwords, and preserves submitted name/email on errors.

---

## Scope

Files to modify:
- `app.py` — add imports and implement the `POST /register` handler on the existing route
- `templates/register.html` — repopulate name and email inputs after errors

No new files, no database changes, no new routes beyond `POST /register`, no new dependencies, no ORM.

---

## Key Decisions

1. **Route handling:** Keep the existing `register` endpoint and allow `GET` and `POST` on the same route. `GET` continues to render the form.
2. **Validation order:** Validate `name`, then email format, then password length. Return the first matching error.
3. **Normalization:** Trim `name` and `email`; lowercase `email`; never trim or echo the password.
4. **Email validation:** Use a simple standard-library regex requiring a non-empty local part, `@`, and a domain containing a dot, with no whitespace.
5. **Password hashing:** Use `werkzeug.security.generate_password_hash`; store only the hash.
6. **Duplicate handling:** Rely on the existing `users.email UNIQUE` constraint and catch `sqlite3.IntegrityError`, rolling back and re-rendering with an error.
7. **Connection handling:** Always close the `get_db()` connection in a `finally` block on every outcome.
8. **Template safety:** Pass normalized `name` and `email` only on errors; rely on Jinja autoescaping and never use `|safe`.

---

## Step 1 — Update `app.py`

### 1.1 Imports

- Add `import sqlite3`
- Import `request`, `redirect`, and `url_for` alongside `Flask` and `render_template`
- Import `generate_password_hash` from `werkzeug.security`

Keep the existing database imports and startup initialization unchanged.

### 1.2 `/register` route

- Decorator: allow `GET` and `POST` while keeping the function name `register`
- For `GET`: render `register.html` unchanged
- For `POST`:
  1. Read `name`, `email`, and `password` with `request.form.get(..., "")`
  2. Trim `name` and `email`; lowercase `email`; leave `password` unchanged
  3. Validate in order:
     - Empty name → `"Name is required."`
     - Empty or malformed email → `"Please enter a valid email address."`
     - Missing or shorter-than-8-character password → `"Password must be at least 8 characters."`
  4. On validation failure: re-render `register.html` with `error`, `name`, and `email` (never the password)
  5. On valid input:
     - Hash the password with `generate_password_hash`
     - Open a connection via `get_db()`
     - Execute parameterized `INSERT INTO users (name, email, password_hash) VALUES (?, ?, ?)`
     - Commit on success
     - Return a redirect to `/login` via `url_for("login")`
  6. On `sqlite3.IntegrityError`:
     - Roll back the transaction
     - Re-render `register.html` with `error="An account with this email already exists."`, plus preserved `name` and `email`
     - Do not return a 500
  7. Always close the connection in a `finally` block

Leave all other routes and placeholders unchanged.

---

## Step 2 — Update `templates/register.html`

- Add `value="{{ name|default('') }}"` to the name input
- Add `value="{{ email|default('') }}"` to the email input
- Keep existing IDs, names, classes, placeholders, `required`, and `autofocus` attributes
- Keep the existing `error` block unchanged
- Do not add a `value` to the password input
- Do not use `|safe`

---

## Step 3 — Verification

Run with `venv/bin/python` / Flask test client, cleaning up temporary test users afterward.

1. **Startup and existing routes**
   - App starts without errors
   - `GET /register` returns 200 and renders the form with empty name/email
   - `/`, `/login`, `/privacy`, and `/terms` still respond normally

2. **Successful registration**
   - Valid unique submission returns 302 to `/login`
   - Exactly one new `users` row is inserted
   - Stored name is trimmed and email is lowercase
   - `password_hash` is not plaintext and verifies with `check_password_hash`
   - Password whitespace is preserved

3. **Validation failures**
   - Empty name, whitespace-only name, empty email, malformed email, empty password, and 7-character password
   - Each returns 200 with its matching error message and inserts no user
   - Submitted name/email are preserved; password remains empty

4. **Duplicate handling**
   - Existing email re-renders with `"An account with this email already exists."` and no 500
   - Duplicate with different casing/whitespace (e.g. `TEST@Example.com`) is treated as the same account

5. **Escaping and cleanup**
   - Special characters in preserved name/email are HTML-escaped
   - Remove temporary test users so seed data remains intact
   - Inspect `app.py` to confirm parameterized SQL and connection closing on all paths

---

## Definition of Done Checklist

- [ ] `GET /register` still displays the registration form
- [ ] `POST /register` creates one user and redirects to `/login` on valid input
- [ ] New user's password is stored as a werkzeug hash
- [ ] Duplicate email shows the error without a 500 or duplicate row
- [ ] Invalid inputs show the correct error and insert nothing
- [ ] Name/email are preserved and escaped after errors; password stays empty
- [ ] Duplicate detection is case-insensitive via lowercase normalization
- [ ] All SQL is parameterized and connections are closed in `finally`
- [ ] Existing routes continue to work
