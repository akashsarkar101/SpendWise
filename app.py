import os
import re
import sqlite3
from datetime import datetime

from flask import Flask, redirect, render_template, request, session, url_for
from werkzeug.security import check_password_hash, generate_password_hash

from database.db import get_db, init_db, seed_db

app = Flask(__name__)
app.secret_key = os.environ.get("SECRET_KEY", "dev-secret-key-change-me")

EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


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
    user_id = session.get("user_id")
    if not user_id:
        return redirect(url_for("login"))

    conn = get_db()
    try:
        user = conn.execute(
            "SELECT id, name, email, created_at FROM users WHERE id = ?",
            (user_id,),
        ).fetchone()
        if user is None:
            session.clear()
            return redirect(url_for("login"))

        summary = conn.execute(
            """
            SELECT COUNT(*) AS expense_count,
                   COALESCE(SUM(amount), 0) AS total_spent
            FROM expenses
            WHERE user_id = ?
            """,
            (user_id,),
        ).fetchone()
        category_rows = conn.execute(
            """
            SELECT category, SUM(amount) AS total
            FROM expenses
            WHERE user_id = ?
            GROUP BY category
            ORDER BY total DESC, category ASC
            """,
            (user_id,),
        ).fetchall()
        recent_rows = conn.execute(
            """
            SELECT amount, category, date, description
            FROM expenses
            WHERE user_id = ?
            ORDER BY date DESC, id DESC
            LIMIT 5
            """,
            (user_id,),
        ).fetchall()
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
    )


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


@app.route("/expenses/add")
def add_expense():
    return "Add expense — coming in Step 7"


@app.route("/expenses/<int:id>/edit")
def edit_expense(id):
    return "Edit expense — coming in Step 8"


@app.route("/expenses/<int:id>/delete")
def delete_expense(id):
    return "Delete expense — coming in Step 9"


if __name__ == "__main__":
    app.run(debug=True, port=5001)
