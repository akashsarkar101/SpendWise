import math
import os
import re
import sqlite3
from calendar import monthrange
from datetime import date, datetime

from flask import Flask, redirect, render_template, request, session, url_for
from werkzeug.security import check_password_hash, generate_password_hash

from database.db import get_db, init_db, seed_db

app = Flask(__name__)
app.secret_key = os.environ.get("SECRET_KEY", "dev-secret-key-change-me")

EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")

INVALID_DATE_RANGE_ERROR = "Please choose a valid date range."

EXPENSE_CATEGORIES = [
    "Food",
    "Transport",
    "Bills",
    "Health",
    "Entertainment",
    "Shopping",
    "Other",
]


def first_day_of_month(today, months_back=0):
    total = today.year * 12 + (today.month - 1) - months_back
    year, month_index = divmod(total, 12)
    return date(year, month_index + 1, 1)


def last_day_of_month(today):
    return date(today.year, today.month, monthrange(today.year, today.month)[1])


def session_user_id(conn):
    """Return the logged-in user's id, or None (clearing a stale session)."""
    user_id = session.get("user_id")
    if not user_id:
        return None
    user = conn.execute(
        "SELECT id FROM users WHERE id = ?", (user_id,)
    ).fetchone()
    if user is None:
        session.clear()
        return None
    return user_id


def render_add_expense_form(
    error=None, amount="", category="", date_text="", description=""
):
    return render_template(
        "add_expense.html",
        error=error,
        categories=EXPENSE_CATEGORIES,
        amount=amount,
        category=category,
        date=date_text,
        description=description,
    )


@app.template_filter("inr")
def format_inr(amount):
    return f"₹{float(amount):,.2f}"


@app.context_processor
def inject_nav_user():
    user_id = session.get("user_id")
    if not user_id:
        return {"nav_user_name": ""}

    conn = get_db()
    try:
        row = conn.execute(
            "SELECT name FROM users WHERE id = ?", (user_id,)
        ).fetchone()
    finally:
        conn.close()

    if row is None:
        return {"nav_user_name": ""}
    words = row["name"].split()
    return {"nav_user_name": words[0] if words else row["name"]}


with app.app_context():
    init_db()
    seed_db()


# ------------------------------------------------------------------ #
# Routes                                                              #
# ------------------------------------------------------------------ #

@app.route("/")
def landing():
    return render_template("landing.html")


@app.route("/register", methods=["GET", "POST"])
def register():
    if request.method == "POST":
        name = request.form.get("name", "").strip()
        email = request.form.get("email", "").strip().lower()
        password = request.form.get("password", "")

        error = None
        if not name:
            error = "Name is required."
        elif not email or not EMAIL_RE.fullmatch(email):
            error = "Please enter a valid email address."
        elif len(password) < 8:
            error = "Password must be at least 8 characters."

        if error:
            return render_template(
                "register.html", error=error, name=name, email=email
            )

        conn = get_db()
        try:
            conn.execute(
                "INSERT INTO users (name, email, password_hash) VALUES (?, ?, ?)",
                (name, email, generate_password_hash(password)),
            )
            conn.commit()
        except sqlite3.IntegrityError:
            conn.rollback()
            return render_template(
                "register.html",
                error="An account with this email already exists.",
                name=name,
                email=email,
            )
        finally:
            conn.close()

        return redirect(url_for("login"))

    return render_template("register.html")


@app.route("/login", methods=["GET", "POST"])
def login():
    if session.get("user_id"):
        return redirect(url_for("profile"))

    if request.method == "POST":
        email = request.form.get("email", "").strip().lower()
        password = request.form.get("password", "")

        error = "Invalid email or password."
        if not email or not EMAIL_RE.fullmatch(email) or not password:
            return render_template("login.html", error=error, email=email)

        conn = get_db()
        try:
            user = conn.execute(
                "SELECT id, password_hash FROM users WHERE email = ?", (email,)
            ).fetchone()
        finally:
            conn.close()

        if user is None or not check_password_hash(user["password_hash"], password):
            return render_template("login.html", error=error, email=email)

        session.clear()
        session["user_id"] = user["id"]
        return redirect(url_for("profile"))

    return render_template("login.html")


@app.route("/privacy")
def privacy():
    return render_template("privacy.html")


@app.route("/terms")
def terms():
    return render_template("terms.html")


# ------------------------------------------------------------------ #
# Placeholder routes — students will implement these                  #
# ------------------------------------------------------------------ #

@app.route("/logout")
def logout():
    session.clear()
    return redirect(url_for("landing"))


@app.route("/profile")
def profile():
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
        error = INVALID_DATE_RANGE_ERROR
    else:
        if from_dt and to_dt and from_dt > to_dt:
            error = INVALID_DATE_RANGE_ERROR

    today = date.today()
    this_month_from = first_day_of_month(today).isoformat()
    this_month_to = last_day_of_month(today).isoformat()
    preset_ranges = [
        ("this_month", "This Month", this_month_from, this_month_to),
        (
            "last_3_months",
            "Last 3 Months",
            first_day_of_month(today, months_back=2).isoformat(),
            this_month_to,
        ),
        (
            "last_6_months",
            "Last 6 Months",
            first_day_of_month(today, months_back=5).isoformat(),
            this_month_to,
        ),
    ]
    active_preset = next(
        (
            name
            for name, _label, start, end in preset_ranges
            if (date_from, date_to) == (start, end)
        ),
        "custom" if (date_from or date_to) else "all",
    )

    conn = get_db()
    try:
        user_id = session_user_id(conn)
        if user_id is None:
            return redirect(url_for("login"))

        # Only the fixed literals below may enter where_clause;
        # user input goes in params and is bound via ? placeholders.
        where_clause = "WHERE user_id = ?"
        params = [user_id]
        if error is None:
            if date_from:
                where_clause += " AND date >= ?"
                params.append(from_dt.date().isoformat())
            if date_to:
                where_clause += " AND date <= ?"
                params.append(to_dt.date().isoformat())

        user = conn.execute(
            "SELECT id, name, email, created_at FROM users WHERE id = ?",
            (user_id,),
        ).fetchone()

        summary_sql = (
            "SELECT COUNT(*) AS expense_count, "
            "COALESCE(SUM(amount), 0) AS total_spent "
            "FROM expenses " + where_clause
        )
        summary = conn.execute(summary_sql, params).fetchone()

        category_sql = (
            "SELECT category, SUM(amount) AS total "
            "FROM expenses " + where_clause + " "
            "GROUP BY category "
            "ORDER BY total DESC, category ASC"
        )
        category_rows = conn.execute(category_sql, params).fetchall()

        recent_sql = (
            "SELECT amount, category, date, description "
            "FROM expenses " + where_clause + " "
            "ORDER BY date DESC, id DESC "
            "LIMIT 5"
        )
        recent_rows = conn.execute(recent_sql, params).fetchall()
    finally:
        conn.close()

    total_spent = float(summary["total_spent"] or 0)
    max_category_total = (
        float(category_rows[0]["total"]) if category_rows else 0
    )
    categories = [
        {
            "category": row["category"],
            "total": float(row["total"]),
            "percent": round(
                (row["total"] / max_category_total) * 100, 1
            )
            if max_category_total
            else 0,
        }
        for row in category_rows
    ]
    top_category = categories[0]["category"] if categories else "—"

    recent_transactions = []
    for row in recent_rows:
        try:
            date_display = datetime.strptime(
                row["date"], "%Y-%m-%d"
            ).strftime("%d %b %Y")
        except (TypeError, ValueError):
            date_display = row["date"]
        recent_transactions.append(
            {
                "date": date_display,
                "description": row["description"] or "—",
                "category": row["category"],
                "amount": float(row["amount"]),
            }
        )

    words = user["name"].split()
    initials = "".join(word[0] for word in words[:2]).upper() or "U"
    try:
        member_since = datetime.strptime(
            user["created_at"], "%Y-%m-%d %H:%M:%S"
        ).strftime("%d %b %Y")
    except (TypeError, ValueError):
        member_since = user["created_at"]

    return render_template(
        "profile.html",
        user=user,
        initials=initials,
        member_since=member_since,
        expense_count=summary["expense_count"],
        total_spent=total_spent,
        top_category=top_category,
        categories=categories,
        recent_transactions=recent_transactions,
        date_from=date_from,
        date_to=date_to,
        error=error,
        active_preset=active_preset,
        preset_ranges=preset_ranges,
    )


@app.route("/expenses/add", methods=["GET", "POST"])
def add_expense():
    conn = get_db()
    try:
        user_id = session_user_id(conn)
        if user_id is None:
            return redirect(url_for("login"))

        if request.method == "GET":
            return render_add_expense_form(
                date_text=date.today().isoformat()
            )

        amount_text = request.form.get("amount", "").strip()
        category = request.form.get("category", "").strip()
        date_text = request.form.get("date", "").strip()
        description = request.form.get("description", "").strip()

        def render_error(message):
            return render_add_expense_form(
                error=message,
                amount=amount_text,
                category=category,
                date_text=date_text,
                description=description,
            )

        try:
            amount = float(amount_text)
            if not math.isfinite(amount):
                raise ValueError
        except (TypeError, ValueError):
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
                "INSERT INTO expenses "
                "(user_id, amount, category, date, description) "
                "VALUES (?, ?, ?, ?, ?)",
                (
                    user_id,
                    amount,
                    category,
                    date_text,
                    description if description else None,
                ),
            )
            conn.commit()
        except sqlite3.IntegrityError:
            conn.rollback()
            return render_error("Could not save expense. Please try again.")

        return redirect(url_for("profile"))
    finally:
        conn.close()


@app.route("/expenses/<int:id>/edit")
def edit_expense(id):
    return "Edit expense — coming in Step 8"


@app.route("/expenses/<int:id>/delete")
def delete_expense(id):
    return "Delete expense — coming in Step 9"


if __name__ == "__main__":
    app.run(debug=True, port=5001)
