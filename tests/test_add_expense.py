"""Tests for Step 07: add expense.

Contract: .opencode/spec/07-add-expense.md
  - GET/POST /expenses/add requires login; stale session cleared + redirected
  - GET renders a POST form (amount/category/date/description), exactly the
    seven fixed categories, date pre-filled with today
  - valid POST inserts exactly one row owned by the session user, 302 /profile,
    and the profile totals/count/breakdown/recent reflect it
  - blank/whitespace description stored NULL, rendered as —
  - whitespace trimmed; forged user_id form field ignored
  - invalid submissions -> 200, exact error, inputs preserved, no insert
  - HTML in description escaped on profile and form
  - edit/delete placeholders unchanged
"""
import html as html_lib
import re
import sys
from calendar import monthrange
from datetime import date, timedelta
from pathlib import Path
from urllib.parse import urlparse

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import database.db as db_module

CATEGORIES = [
    "Food", "Transport", "Bills", "Health",
    "Entertainment", "Shopping", "Other",
]
VALID_AMOUNT_ERROR = "Please enter a valid amount."
GREATER_THAN_ZERO_ERROR = "Amount must be greater than zero."
CHOOSE_CATEGORY_ERROR = "Please choose a category."
VALID_DATE_ERROR = "Please enter a valid date."
ALL_ERRORS = [
    VALID_AMOUNT_ERROR, GREATER_THAN_ZERO_ERROR,
    CHOOSE_CATEGORY_ERROR, VALID_DATE_ERROR,
]

OMIT = object()  # sentinel: drop this key from the submitted form entirely


# ---------------------------------------------------------------------------
# Fixture / helpers (same isolated-DB pattern as tests/test_date_filter_profile.py)
# ---------------------------------------------------------------------------

@pytest.fixture()
def client(tmp_path, monkeypatch):
    """Isolated per-test DB: monkeypatch database.db.DB_PATH, init + seed."""
    monkeypatch.setattr(db_module, "DB_PATH", tmp_path / "test_spendly.db")
    db_module.init_db()
    db_module.seed_db()

    from app import app

    app.config.update(TESTING=True)
    with app.test_client() as test_client:
        yield test_client


def get_user_id(email):
    conn = db_module.get_db()
    try:
        row = conn.execute(
            "SELECT id FROM users WHERE email = ?", (email,)
        ).fetchone()
        assert row is not None, f"expected a user with email {email!r}"
        return row["id"]
    finally:
        conn.close()


def login_demo(client):
    resp = client.post(
        "/login", data={"email": "demo@spendly.com", "password": "demo123"}
    )
    assert resp.status_code == 302 and "/profile" in resp.headers.get("Location", ""), (
        f"demo login should redirect to /profile, got {resp.status_code} "
        f"{resp.headers.get('Location')}"
    )
    return get_user_id("demo@spendly.com")


def register_and_login(client, name="Test User", email="user@example.com",
                       password="password123"):
    resp = client.post(
        "/register", data={"name": name, "email": email, "password": password}
    )
    assert resp.status_code == 302 and "/login" in resp.headers.get("Location", ""), (
        f"registration should redirect to /login, got {resp.status_code} "
        f"{resp.headers.get('Location')}"
    )
    resp = client.post("/login", data={"email": email, "password": password})
    assert resp.status_code == 302 and "/profile" in resp.headers.get("Location", ""), (
        f"login should redirect to /profile, got {resp.status_code} "
        f"{resp.headers.get('Location')}"
    )
    return get_user_id(email)


def fetch_expenses(user_id=None):
    conn = db_module.get_db()
    try:
        if user_id is None:
            rows = conn.execute(
                "SELECT id, user_id, amount, category, date, description "
                "FROM expenses ORDER BY id"
            ).fetchall()
        else:
            rows = conn.execute(
                "SELECT id, user_id, amount, category, date, description "
                "FROM expenses WHERE user_id = ? ORDER BY id",
                (user_id,),
            ).fetchall()
        return [dict(row) for row in rows]
    finally:
        conn.close()


def expense_count(user_id=None):
    return len(fetch_expenses(user_id))


def user_totals(user_id):
    rows = fetch_expenses(user_id)
    return len(rows), sum(row["amount"] for row in rows)


def valid_data(**overrides):
    """A fully valid submission; pass OMIT to drop a field entirely."""
    data = {
        "amount": "25.50",
        "category": "Food",
        "date": date.today().isoformat(),
        "description": "Team lunch",
    }
    for key, value in overrides.items():
        if value is OMIT:
            data.pop(key, None)
        else:
            data[key] = value
    return data


def last_of_month(d=None):
    d = d or date.today()
    return date(d.year, d.month, monthrange(d.year, d.month)[1])


def expected_inr(amount):
    return f"₹{float(amount):,.2f}"


def assert_redirect_to_login(resp, context):
    assert resp.status_code == 302, f"{context} should 302, got {resp.status_code}"
    assert urlparse(resp.headers["Location"]).path == "/login", (
        f"{context} should redirect to /login, got {resp.headers.get('Location')}"
    )


# --- HTML parsing helpers ---

def form_html_containing(page_html, field_name):
    for m in re.finditer(r"<form\b[^>]*>.*?</form>", page_html, re.S | re.I):
        if f'name="{field_name}"' in m.group(0):
            return m.group(0)
    raise AssertionError(f"form containing field {field_name!r} not found")


def input_tag(page_html, name):
    m = re.search(rf'<input\b[^>]*\bname="{re.escape(name)}"[^>]*>', page_html, re.S)
    assert m, f"input named {name!r} not found"
    return m.group(0)


def input_attr(page_html, name, attr):
    m = re.search(rf'{attr}="([^"]*)"', input_tag(page_html, name))
    assert m, f"input {name!r} has no {attr} attribute"
    return html_lib.unescape(m.group(1))


def input_value(page_html, name):
    m = re.search(r'value="([^"]*)"', input_tag(page_html, name))
    return html_lib.unescape(m.group(1)) if m else ""


def field_value(page_html, name):
    """Value of an <input name=...> or the text of a <textarea name=...>."""
    input_m = re.search(rf'<input\b[^>]*\bname="{re.escape(name)}"[^>]*>', page_html, re.S)
    if input_m:
        value_m = re.search(r'value="([^"]*)"', input_m.group(0))
        return html_lib.unescape(value_m.group(1)) if value_m else ""
    area_m = re.search(
        rf'<textarea\b[^>]*\bname="{re.escape(name)}"[^>]*>(.*?)</textarea>',
        page_html, re.S,
    )
    assert area_m, f"field named {name!r} not found (input or textarea)"
    return html_lib.unescape(area_m.group(1))


def select_options(page_html, name):
    m = re.search(
        rf'<select\b[^>]*\bname="{re.escape(name)}"[^>]*>(.*?)</select>',
        page_html, re.S,
    )
    assert m, f"select named {name!r} not found"
    options = []
    for opt in re.finditer(r"<option\b([^>]*)>(.*?)</option>", m.group(1), re.S):
        attrs, text = opt.group(1), html_lib.unescape(opt.group(2)).strip()
        value_m = re.search(r'value="([^"]*)"', attrs)
        options.append({
            "value": html_lib.unescape(value_m.group(1)) if value_m else text,
            "text": text,
            "selected": re.search(r"\bselected\b", attrs) is not None,
        })
    return options


def selected_option_value(page_html, name):
    for option in select_options(page_html, name):
        if option["selected"]:
            return option["value"]
    return None


def stat_value(page_html, label):
    m = re.search(
        rf"{re.escape(label)}.*?<p class=\"profile-stat-value\">(.*?)</p>",
        page_html,
        re.S,
    )
    assert m, f"stat {label!r} not found on profile page"
    return html_lib.unescape(re.sub(r"<[^>]+>", "", m.group(1))).strip()


def assert_profile_stats(page_html, *, total, count):
    assert stat_value(page_html, "Total spent") == expected_inr(total), (
        f"total spent should be {expected_inr(total)}"
    )
    assert stat_value(page_html, "Transactions") == str(count), (
        f"transaction count should be {count}"
    )


def parse_inr(text):
    return float(text.replace("₹", "").replace(",", "").strip())


def category_breakdown_amount(page_html, category):
    m = re.search(
        rf'profile-category-name">\s*{re.escape(category)}\s*</span>'
        rf'.*?<span class="profile-category-amount">(.*?)</span>',
        page_html,
        re.S,
    )
    assert m, f"category {category!r} not found in profile breakdown"
    return parse_inr(html_lib.unescape(re.sub(r"<[^>]+>", "", m.group(1))))


def recent_description_cells(page_html):
    return [
        html_lib.unescape(re.sub(r"<[^>]+>", "", cell)).strip()
        for cell in re.findall(
            r'profile-tx-description">(.*?)</td>', page_html, re.S
        )
    ]


def get_profile(client, **params):
    resp = client.get("/profile", query_string=params)
    assert resp.status_code == 200, (
        f"GET /profile {params} should be 200, got {resp.status_code}"
    )
    return resp.get_data(as_text=True)


# ---------------------------------------------------------------------------
# 1. Logged-out access: GET and POST redirect, nothing revealed or inserted
# ---------------------------------------------------------------------------

class TestLoggedOutAccess:
    def test_logged_out_get_redirects_to_login_and_reveals_no_form(self, client):
        resp = client.get("/expenses/add")
        assert_redirect_to_login(resp, "logged-out GET /expenses/add")
        body = resp.get_data(as_text=True)
        assert 'name="amount"' not in body and 'name="category"' not in body, (
            "logged-out redirect must not reveal the form"
        )

    def test_logged_out_post_redirects_to_login_and_inserts_nothing(self, client):
        before = expense_count()
        resp = client.post("/expenses/add", data=valid_data())
        assert_redirect_to_login(resp, "logged-out POST /expenses/add")
        assert expense_count() == before, "logged-out POST must insert no row"


# ---------------------------------------------------------------------------
# 2. Stale session: nonexistent user cleared + redirected, no 500, no insert
# ---------------------------------------------------------------------------

class TestStaleSession:
    def test_stale_session_get_clears_session_and_redirects(self, client):
        with client.session_transaction() as sess:
            sess["user_id"] = 999999

        resp = client.get("/expenses/add")
        assert_redirect_to_login(resp, "stale-session GET /expenses/add")
        with client.session_transaction() as sess:
            assert "user_id" not in sess, "stale session must be cleared"

    def test_stale_session_post_clears_session_redirects_and_inserts_nothing(self, client):
        with client.session_transaction() as sess:
            sess["user_id"] = 999999
        before = expense_count()

        resp = client.post("/expenses/add", data=valid_data())
        assert_redirect_to_login(resp, "stale-session POST /expenses/add")
        assert expense_count() == before, "stale-session POST must insert no row"
        with client.session_transaction() as sess:
            assert "user_id" not in sess, "stale session must be cleared"


# ---------------------------------------------------------------------------
# 3. Logged-in GET form
# ---------------------------------------------------------------------------

class TestAddExpenseForm:
    def test_get_form_has_post_method_action_and_expected_fields(self, client):
        login_demo(client)
        resp = client.get("/expenses/add")
        assert resp.status_code == 200, f"GET /expenses/add should be 200, got {resp.status_code}"
        page = resp.get_data(as_text=True)

        assert "Add expense — Spendly" in page, "page title should be 'Add expense — Spendly'"

        form = form_html_containing(page, "amount")
        form_tag = re.match(r"<form\b[^>]*>", form, re.S).group(0)
        method_m = re.search(r'method="([^"]*)"', form_tag, re.I)
        assert method_m and method_m.group(1).upper() == "POST", (
            f"form method should be POST: {form_tag}"
        )
        action_m = re.search(r'action="([^"]*)"', form_tag)
        assert action_m, f"form needs an action: {form_tag}"
        assert urlparse(html_lib.unescape(action_m.group(1))).path == "/expenses/add", (
            f"form action should be /expenses/add: {form_tag}"
        )

        assert input_attr(page, "amount", "type") == "number", "amount input should be type=number"
        assert input_attr(page, "amount", "step") == "0.01", "amount input should have step=0.01"
        assert input_attr(page, "date", "type") == "date", "date input should be type=date"
        assert '<select' in page and 'name="category"' in page, "category select missing"
        field_value(page, "description")  # input or textarea named description must exist
        assert 'name="description"' in form, "description field should be inside the form"

        assert "/profile" in page, "form page should offer a way back to the profile"

    def test_get_form_category_select_offers_exactly_the_seven_fixed_categories(self, client):
        login_demo(client)
        page = client.get("/expenses/add").get_data(as_text=True)

        options = [o for o in select_options(page, "category") if o["value"]]
        assert [o["value"] for o in options] == CATEGORIES, (
            f"category options should be exactly {CATEGORIES}, "
            f"got {[o['value'] for o in options]}"
        )
        assert [o["text"] for o in options] == CATEGORIES, (
            "each category option's label should match its value"
        )
        assert selected_option_value(page, "category") not in CATEGORIES, (
            "fresh GET should not preselect a real category"
        )

    def test_get_form_prefills_today_and_no_error(self, client):
        login_demo(client)
        page = client.get("/expenses/add").get_data(as_text=True)

        assert input_value(page, "date") == date.today().isoformat(), (
            "date input should be pre-filled with today (YYYY-MM-DD)"
        )
        assert input_value(page, "amount") == "", "fresh GET amount should be empty"
        assert field_value(page, "description") == "", "fresh GET description should be empty"
        for error in ALL_ERRORS:
            assert error not in page, f"fresh GET should show no error, found {error!r}"


# ---------------------------------------------------------------------------
# 4. Valid submissions
# ---------------------------------------------------------------------------

class TestValidSubmission:
    def test_valid_post_creates_one_owned_row_redirects_and_updates_profile(self, client):
        demo_id = login_demo(client)
        page_before = get_profile(client)
        assert_profile_stats(page_before, total=226.75, count=8)
        food_before = category_breakdown_amount(page_before, "Food")
        count_before = expense_count(demo_id)

        resp = client.post("/expenses/add", data=valid_data())
        assert resp.status_code == 302, f"valid POST should 302, got {resp.status_code}"
        assert urlparse(resp.headers["Location"]).path == "/profile", (
            f"valid POST should redirect to /profile, got {resp.headers.get('Location')}"
        )

        rows = fetch_expenses(demo_id)
        assert len(rows) == count_before + 1, "valid POST must create exactly one new row"
        assert expense_count() == count_before + 1, "valid POST must create exactly one row overall"
        new_row = rows[-1]
        assert new_row["user_id"] == demo_id, "new row must be owned by the session user"
        assert new_row["amount"] == pytest.approx(25.50), "amount should be stored as 25.5"
        assert new_row["category"] == "Food"
        assert new_row["date"] == date.today().isoformat()
        assert new_row["description"] == "Team lunch"

        page = get_profile(client)
        assert_profile_stats(page, total=252.25, count=9)
        food_after = category_breakdown_amount(page, "Food")
        assert food_after == pytest.approx(food_before + 25.50), (
            f"Food breakdown should rise by 25.50, went {food_before} -> {food_after}"
        )

    def test_valid_post_appears_in_recent_transactions(self, client):
        login_demo(client)
        # Last-of-month date guarantees the row is the newest on the profile.
        resp = client.post(
            "/expenses/add",
            data=valid_data(date=last_of_month().isoformat(),
                            description="recent-marker-lunch"),
        )
        assert resp.status_code == 302, f"valid POST should 302, got {resp.status_code}"

        page = get_profile(client)
        assert "recent-marker-lunch" in recent_description_cells(page), (
            "new expense should appear in Recent Transactions"
        )
        assert_profile_stats(page, total=252.25, count=9)

    @pytest.mark.parametrize(
        "description,case_id",
        [
            ("", "empty"),
            ("   ", "whitespace-only"),
            (OMIT, "missing"),
        ],
        ids=["empty", "whitespace-only", "missing"],
    )
    def test_blank_description_stored_null_and_rendered_as_dash(self, client, description, case_id):
        user_id = register_and_login(client)
        resp = client.post(
            "/expenses/add",
            data=valid_data(date=last_of_month().isoformat(), description=description),
        )
        assert resp.status_code == 302, (
            f"blank description ({case_id}) should still succeed, got {resp.status_code}"
        )

        rows = fetch_expenses(user_id)
        assert len(rows) == 1 and rows[0]["description"] is None, (
            "blank/whitespace description must be stored as NULL"
        )

        page = get_profile(client)
        cells = recent_description_cells(page)
        assert "—" in cells, f"profile should render blank description as —, got {cells}"
        assert "None" not in cells, "profile must not render the text 'None'"

    def test_whitespace_padded_input_is_trimmed_before_storing(self, client):
        demo_id = login_demo(client)
        resp = client.post(
            "/expenses/add",
            data={
                "amount": " 25.50 ",
                "category": " Food ",
                "date": f"  {date.today().isoformat()} ",
                "description": " Lunch ",
            },
        )
        assert resp.status_code == 302, f"padded valid POST should 302, got {resp.status_code}"

        new_row = fetch_expenses(demo_id)[-1]
        assert new_row["amount"] == pytest.approx(25.50), "amount should be stored trimmed/parsed"
        assert new_row["category"] == "Food", "category should be stored trimmed"
        assert new_row["date"] == date.today().isoformat(), "date should be stored trimmed"
        assert new_row["description"] == "Lunch", "description should be stored stripped"

    def test_forged_user_id_field_and_param_are_ignored(self, client):
        other_id = register_and_login(
            client, name="Other User", email="other@example.com"
        )
        conn = db_module.get_db()
        try:
            conn.execute(
                "INSERT INTO expenses (user_id, amount, category, date, description) "
                "VALUES (?, ?, ?, ?, ?)",
                (other_id, 777.00, "Bills", date.today().isoformat(), "other-user-expense"),
            )
            conn.commit()
        finally:
            conn.close()
        other_before = user_totals(other_id)

        client.get("/logout")
        demo_id = login_demo(client)
        demo_before = expense_count(demo_id)

        resp = client.post(
            f"/expenses/add?user_id={other_id}",
            data=valid_data(user_id=str(other_id)),
        )
        assert resp.status_code == 302, f"forged-user_id POST should 302, got {resp.status_code}"

        rows = fetch_expenses(demo_id)
        assert len(rows) == demo_before + 1, "the expense should be added once, to the session user"
        assert rows[-1]["user_id"] == demo_id, (
            "forged user_id must be ignored; row belongs to the session user"
        )
        assert user_totals(other_id) == other_before, (
            "other user's expense count/total must be unchanged by a forged user_id"
        )

    def test_added_expense_respects_profile_date_filter(self, client):
        register_and_login(client)
        today = date.today()
        resp = client.post(
            "/expenses/add",
            data=valid_data(amount="10.00", date=today.isoformat(),
                            description="filter-marker-expense"),
        )
        assert resp.status_code == 302, f"valid POST should 302, got {resp.status_code}"

        inside = get_profile(
            client, date_from=today.isoformat(), date_to=today.isoformat()
        )
        assert_profile_stats(inside, total=10.00, count=1)
        assert "filter-marker-expense" in inside, (
            "expense should be included when the filter range contains its date"
        )

        tomorrow = (today + timedelta(days=1)).isoformat()
        outside = get_profile(client, date_from=tomorrow, date_to=tomorrow)
        assert_profile_stats(outside, total=0.00, count=0)
        assert "filter-marker-expense" not in outside, (
            "expense should be excluded when the filter range omits its date"
        )


# ---------------------------------------------------------------------------
# 5. Invalid submissions: exact error, preserved inputs, no insert
# ---------------------------------------------------------------------------

INVALID_CASES = [
    pytest.param({"amount": ""}, VALID_AMOUNT_ERROR, id="amount-empty"),
    pytest.param({"amount": OMIT}, VALID_AMOUNT_ERROR, id="amount-missing"),
    pytest.param({"amount": "abc"}, VALID_AMOUNT_ERROR, id="amount-non-numeric"),
    pytest.param({"amount": "nan"}, VALID_AMOUNT_ERROR, id="amount-nan"),
    pytest.param({"amount": "inf"}, VALID_AMOUNT_ERROR, id="amount-inf"),
    pytest.param({"amount": "0"}, GREATER_THAN_ZERO_ERROR, id="amount-zero"),
    pytest.param({"amount": "-5"}, GREATER_THAN_ZERO_ERROR, id="amount-negative"),
    pytest.param({"amount": "-0.01"}, GREATER_THAN_ZERO_ERROR, id="amount-negative-small"),
    pytest.param({"category": OMIT}, CHOOSE_CATEGORY_ERROR, id="category-missing"),
    pytest.param({"category": ""}, CHOOSE_CATEGORY_ERROR, id="category-empty"),
    pytest.param({"category": "food"}, CHOOSE_CATEGORY_ERROR, id="category-lowercase"),
    pytest.param({"category": "Travel"}, CHOOSE_CATEGORY_ERROR, id="category-unknown"),
    pytest.param({"date": OMIT}, VALID_DATE_ERROR, id="date-missing"),
    pytest.param({"date": ""}, VALID_DATE_ERROR, id="date-empty"),
    pytest.param({"date": "2026-13-40"}, VALID_DATE_ERROR, id="date-malformed-2026-13-40"),
    pytest.param({"date": "12/01/2026"}, VALID_DATE_ERROR, id="date-malformed-slash"),
]


class TestInvalidSubmissions:
    @pytest.mark.parametrize("overrides,expected_error", INVALID_CASES)
    def test_invalid_submission_rerenders_with_exact_error_preserved_inputs_and_no_insert(
        self, client, overrides, expected_error
    ):
        demo_id = login_demo(client)
        count_before = expense_count()
        data = valid_data(**overrides)

        resp = client.post("/expenses/add", data=data)
        assert resp.status_code == 200, (
            f"invalid submission {overrides} should re-render with 200, "
            f"got {resp.status_code}"
        )
        page = resp.get_data(as_text=True)
        assert expected_error in page, (
            f"expected exact error {expected_error!r} for {overrides}"
        )
        assert expense_count() == count_before, "invalid submission must insert nothing"
        assert expense_count(demo_id) == 8, "demo user must still have only the seeded rows"

        # Submitted values preserved (stripped), per field.
        expected_amount = (data.get("amount") or "").strip()
        assert input_value(page, "amount") == expected_amount, (
            "submitted amount must be preserved in the amount input"
        )
        expected_date = (data.get("date") or "").strip()
        assert input_value(page, "date") == expected_date, (
            "submitted date must be preserved in the date input"
        )
        assert field_value(page, "description") == (data.get("description") or "").strip(), (
            "submitted description must be preserved"
        )

        submitted_category = (data.get("category") or "").strip()
        if submitted_category in CATEGORIES:
            assert selected_option_value(page, "category") == submitted_category, (
                "valid submitted category must be re-selected after an error"
            )
        elif submitted_category:
            option_values = [o["value"] for o in select_options(page, "category")]
            assert submitted_category not in option_values, (
                "an invented/lowercase category must not become a form option"
            )
            assert selected_option_value(page, "category") != submitted_category

    def test_first_validation_failure_wins_amount_before_category_and_date(self, client):
        login_demo(client)
        resp = client.post(
            "/expenses/add",
            data=valid_data(amount="", category="Travel", date="not-a-date"),
        )
        assert resp.status_code == 200
        page = resp.get_data(as_text=True)
        assert VALID_AMOUNT_ERROR in page
        assert CHOOSE_CATEGORY_ERROR not in page and VALID_DATE_ERROR not in page, (
            "amount is validated first, so its error wins"
        )

    def test_first_validation_failure_wins_category_before_date(self, client):
        login_demo(client)
        resp = client.post(
            "/expenses/add",
            data=valid_data(category="food", date="2026-13-40"),
        )
        assert resp.status_code == 200
        page = resp.get_data(as_text=True)
        assert CHOOSE_CATEGORY_ERROR in page
        assert VALID_DATE_ERROR not in page, "category is validated before date"


# ---------------------------------------------------------------------------
# 6. HTML in description is stored as text and escaped everywhere
# ---------------------------------------------------------------------------

class TestHtmlEscaping:
    def test_html_description_escaped_on_profile(self, client):
        login_demo(client)
        resp = client.post(
            "/expenses/add",
            data=valid_data(date=last_of_month().isoformat(),
                            description="<b>test</b>"),
        )
        assert resp.status_code == 302, f"valid POST should 302, got {resp.status_code}"

        new_row = fetch_expenses()[-1]
        assert new_row["description"] == "<b>test</b>", (
            "HTML description should be stored as plain text"
        )

        page = get_profile(client)
        assert "<b>test</b>" not in page, "raw HTML must not render on the profile"
        assert "&lt;b&gt;test&lt;/b&gt;" in page, (
            "HTML description should be escaped on the profile"
        )

    def test_html_description_escaped_on_form_repopulation(self, client):
        login_demo(client)
        resp = client.post(
            "/expenses/add",
            data=valid_data(amount="abc", description="<b>test</b>"),
        )
        assert resp.status_code == 200, f"invalid POST should re-render 200, got {resp.status_code}"
        page = resp.get_data(as_text=True)

        assert "<b>test</b>" not in page, "raw HTML must not render in the form"
        assert "&lt;b&gt;test&lt;/b&gt;" in page, (
            "HTML description should be escaped when repopulating the form"
        )
        assert field_value(page, "description") == "<b>test</b>", (
            "the (escaped) submitted description should be preserved in the field"
        )


# ---------------------------------------------------------------------------
# 7. Profile link and Step 8/9 placeholders unchanged
# ---------------------------------------------------------------------------

class TestProfileLinkAndPlaceholders:
    def test_profile_shows_add_expense_link_reaching_the_form(self, client):
        login_demo(client)
        page = get_profile(client)

        hrefs = [
            html_lib.unescape(m.group(1))
            for m in re.finditer(r'<a\b[^>]*href="([^"]*)"[^>]*>(.*?)</a>', page, re.S)
            if "Add expense" in html_lib.unescape(re.sub(r"<[^>]+>", "", m.group(2)))
        ]
        assert any(urlparse(h).path == "/expenses/add" for h in hrefs), (
            "profile should show an 'Add expense' link to /expenses/add"
        )

        resp = client.get("/expenses/add")
        assert resp.status_code == 200 and 'name="amount"' in resp.get_data(as_text=True), (
            "following the Add expense link should reach the form"
        )

    @pytest.mark.parametrize(
        "path,expected",
        [
            ("/expenses/1/edit", "Edit expense — coming in Step 8"),
            ("/expenses/1/delete", "Delete expense — coming in Step 9"),
        ],
        ids=["edit-placeholder", "delete-placeholder"],
    )
    def test_edit_delete_placeholders_unchanged(self, client, path, expected):
        login_demo(client)
        resp = client.get(path)
        assert resp.status_code == 200, f"{path} should return 200, got {resp.status_code}"
        assert resp.get_data(as_text=True).strip() == expected, (
            f"{path} should still return its Step 8/9 placeholder message unchanged"
        )
