# Implementation Plan — 01 Database Setup

**Source spec:** `.opencode/spec/01-database-setup.md`
**Branch:** `feature/database-setup`
**Goal:** Replace the `database/db.py` stub with a working SQLite data layer and initialize/seed it on app startup.

---

## Scope

Files to modify:
- `database/db.py` — implement `get_db()`, `init_db()`, `seed_db()`
- `app.py` — import DB helpers and run initialization on startup

No new files, no new routes, no new dependencies, no ORM.

---

## Key Decisions

1. **Database filename:** Use `expense_tracker.db` at the repository root, matching `AGENTS.md` and `.gitignore`. The spec allows either `spendly.db` or `expense_tracker.db`.
2. **Path resolution:** Compute the DB path relative to `database/db.py` using `pathlib.Path(__file__).resolve().parent.parent / "expense_tracker.db"` so it works regardless of the current working directory.
3. **Password hashing:** Use `werkzeug.security.generate_password_hash` (Werkzeug is already installed).
4. **Startup hook:** Initialize and seed at module level in `app.py` inside `with app.app_context():`, so it runs both via `python app.py` and `flask --app app run`.
5. **No test files:** Spec lists "Files to Create: None". Verification will use temporary ad-hoc commands.

---

## Step 1 — Implement `database/db.py`

### 1.1 Imports and constants
- Import `sqlite3`, `datetime` (for seed dates), `Path` from `pathlib`.
- Import `generate_password_hash` from `werkzeug.security`.
- Define `DB_PATH = Path(__file__).resolve().parent.parent / "expense_tracker.db"`.
- Define the fixed category list exactly as specified: `Food`, `Transport`, `Bills`, `Health`, `Entertainment`, `Shopping`, `Other`.

### 1.2 `get_db()`
- Open `sqlite3.connect(DB_PATH)`.
- Set `conn.row_factory = sqlite3.Row`.
- Execute `PRAGMA foreign_keys = ON`.
- Return the connection.
- Do not close inside `get_db()`; callers are responsible for closing.

### 1.3 `init_db()`
- Call `get_db()`.
- Create both tables with `CREATE TABLE IF NOT EXISTS`:

```sql
CREATE TABLE IF NOT EXISTS users (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL,
    email TEXT UNIQUE NOT NULL,
    password_hash TEXT NOT NULL,
    created_at TEXT DEFAULT (datetime('now'))
);

CREATE TABLE IF NOT EXISTS expenses (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER NOT NULL,
    amount REAL NOT NULL,
    category TEXT NOT NULL,
    date TEXT NOT NULL,
    description TEXT,
    created_at TEXT DEFAULT (datetime('now')),
    FOREIGN KEY (user_id) REFERENCES users (id)
);
```

- Commit, then close the connection in a `finally` block.
- Must be idempotent (safe to run repeatedly).

### 1.4 `seed_db()`
- Open a connection via `get_db()`.
- Check whether any users exist (`SELECT 1 FROM users LIMIT 1`). If a row exists, close and return immediately.
- Insert the demo user using a parameterized `INSERT`:
  - `name = "Demo User"`
  - `email = "demo@spendly.com"`
  - `password_hash = generate_password_hash("demo123")`
- Capture `user_id = cursor.lastrowid`.
- Insert exactly 8 expenses linked to `user_id`, using parameterized `INSERT`s, with:
  - `amount` as floats (REAL)
  - Categories covering all 7 fixed categories (one category repeated, e.g. Food twice)
  - Dates in `YYYY-MM-DD` format spread across the current month (derive year/month from `datetime.date.today()`)
  - Short descriptions (description is nullable but useful for demo data)
- Perform inserts in a single transaction; rollback on error, commit on success.
- Close the connection in a `finally` block.
- Repeated calls must not duplicate data.

---

## Step 2 — Update `app.py`

- Add imports:
  ```python
  from database.db import get_db, init_db, seed_db
  ```
- After creating `app = Flask(__name__)`, add startup initialization at module level (outside the `if __name__ == "__main__"` guard):
  ```python
  with app.app_context():
      init_db()
      seed_db()
  ```
- Leave all existing routes and placeholders unchanged.
- Keep `get_db` imported per the spec even though routes do not use it yet.

---

## Step 3 — Verification

Run using the project venv (`venv/bin/python`):

1. **Fresh DB startup**
   - Remove any existing `expense_tracker.db` if present.
   - Import `app` (or start the server briefly).
   - Confirm `expense_tracker.db` is created at repo root.

2. **Schema checks**
   - Confirm `users` and `expenses` tables exist with expected columns via `PRAGMA table_info(...)`.
   - Confirm `sqlite_sequence`/AUTOINCREMENT behavior works.

3. **Function behavior**
   - `get_db()` returns a connection with `row_factory = sqlite3.Row` and `PRAGMA foreign_keys` returning `1`.
   - Rows support dict-like access (`row["email"]`).
   - `init_db()` can be called twice without error.
   - `seed_db()` creates 1 user and 8 expenses on first call; calling it again leaves counts unchanged.
   - Demo user's `password_hash` verifies against `demo123` with `werkzeug.security.check_password_hash`.
   - Seed expenses cover all 7 categories, have `YYYY-MM-DD` dates in the current month, and have REAL amounts.

4. **Constraint checks**
   - Inserting a user with a duplicate email raises `sqlite3.IntegrityError`.
   - Inserting an expense with a non-existent `user_id` raises `sqlite3.IntegrityError` (foreign keys enabled).
   - Verify no string-formatted SQL is used (all queries parameterized).

5. **App startup**
   - Run `venv/bin/python app.py` and confirm startup without errors (and DB exists/seeded).
   - Also sanity-check that existing routes still respond (e.g. `/`, `/login`).

---

## Definition of Done Checklist

- [ ] Database file created on app startup
- [ ] Both tables exist with correct schema and constraints
- [ ] Demo user exists with hashed password
- [ ] 8 sample expenses exist across all categories
- [ ] No duplicate seed data on repeated runs
- [ ] App starts without errors
- [ ] Foreign key enforcement works
- [ ] All queries use parameterized SQL
