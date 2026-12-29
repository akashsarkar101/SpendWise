"""Tests for Step 06: date filter on the profile page.

Contract: .opencode/spec/06-date-filter-profile-page.md
  - GET /profile?date_from=YYYY-MM-DD&date_to=YYYY-MM-DD (inclusive, one-sided ok)
  - empty param = unbounded; no params = all-time
  - malformed / reversed range -> 200, all-time data,
    "Please choose a valid date range.", submitted values preserved, no pill active
  - preset pills All Time / This Month / Last 3 Months / Last 6 Months,
    matching pill gets class is-active (none for custom/invalid)
  - GET form with date inputs named date_from/date_to and an Apply button
  - identity only from session; forged user_id param ignored
"""
import html as html_lib
import re
import sys
from calendar import monthrange
from datetime import date, timedelta
from pathlib import Path
from urllib.parse import parse_qs, urlparse

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import database.db as db_module

ERROR_TEXT = "Please choose a valid date range."
PRESET_LABELS = ["All Time", "This Month", "Last 3 Months", "Last 6 Months"]


# ---------------------------------------------------------------------------
# Fixture / helpers
# ---------------------------------------------------------------------------

@pytest.fixture()
def client(tmp_path, monkeypatch):
    """Isolated per-test DB: monkeypatch database.db.DB_PATH, init + seed.

    get_db() in database.db looks DB_PATH up in its module globals at call
    time, and app.py's imported get_db goes through that module, so this
    redirects every route's DB access to the tmp file.
    """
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


def insert_expense(user_id, amount, category, on_date, description):
    if isinstance(on_date, date):
        on_date = on_date.isoformat()
    conn = db_module.get_db()
    try:
        conn.execute(
            "INSERT INTO expenses (user_id, amount, category, date, description) "
            "VALUES (?, ?, ?, ?, ?)",
            (user_id, amount, category, on_date, description),
        )
        conn.commit()
    finally:
        conn.close()


def insert_expenses(user_id, expenses):
    """expenses: iterable of (amount, category, date-or-iso-str, description)."""
    for amount, category, on_date, description in expenses:
        insert_expense(user_id, amount, category, on_date, description)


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


def get_profile(client, **params):
    resp = client.get("/profile", query_string=params)
    assert resp.status_code == 200, (
        f"GET /profile {params} should be 200, got {resp.status_code}"
    )
    return resp.get_data(as_text=True)


# --- date helpers (relative to today, so tests pass whenever they run) ---

def first_of_month(d=None):
    d = d or date.today()
    return date(d.year, d.month, 1)


def last_of_month(d=None):
    d = d or date.today()
    return date(d.year, d.month, monthrange(d.year, d.month)[1])


def months_ago_start(months_back):
    today = date.today()
    total = (today.year * 12 + (today.month - 1)) - months_back
    year, month0 = divmod(total, 12)
    return date(year, month0 + 1, 1)


def months_ahead_start(months_ahead):
    today = date.today()
    total = (today.year * 12 + (today.month - 1)) + months_ahead
    year, month0 = divmod(total, 12)
    return date(year, month0 + 1, 1)


def expected_inr(amount):
    return f"₹{float(amount):,.2f}"


# --- HTML parsing helpers ---

def stat_value(page_html, label):
    m = re.search(
        rf"{re.escape(label)}.*?<p class=\"profile-stat-value\">(.*?)</p>",
        page_html,
        re.S,
    )
    assert m, f"stat {label!r} not found on profile page"
    return html_lib.unescape(re.sub(r"<[^>]+>", "", m.group(1))).strip()


def assert_profile_stats(page_html, *, total, count, top_category):
    assert stat_value(page_html, "Total spent") == expected_inr(total), (
        f"total spent should be {expected_inr(total)}"
    )
    assert stat_value(page_html, "Transactions") == str(count), (
        f"transaction count should be {count}"
    )
    assert stat_value(page_html, "Top category") == top_category, (
        f"top category should be {top_category!r}"
    )


def parse_pills(page_html):
    """Return {label: {'href': unescaped href, 'is_active': bool, 'class': str}}."""
    pills = {}
    for m in re.finditer(r'<a\s+([^>]*)>\s*([^<]+?)\s*</a>', page_html, re.S | re.I):
        attrs, label = m.group(1), m.group(2).strip()
        if "profile-filter-pill" not in attrs:
            continue
        href_m = re.search(r'href="([^"]*)"', attrs)
        class_m = re.search(r'class="([^"]*)"', attrs)
        class_attr = class_m.group(1) if class_m else ""
        pills[label] = {
            "href": html_lib.unescape(href_m.group(1)) if href_m else "",
            "class": class_attr,
            "is_active": "is-active" in class_attr.split(),
        }
    return pills


def assert_active_pill(page_html, expected_label):
    pills = parse_pills(page_html)
    assert set(pills) == set(PRESET_LABELS), (
        f"preset pills should be {PRESET_LABELS}, got {sorted(pills)}"
    )
    for label, pill in pills.items():
        if label == expected_label:
            assert pill["is_active"], f"{label!r} pill should have is-active"
        else:
            assert not pill["is_active"], f"{label!r} pill should not be active"


def input_tag(page_html, name):
    m = re.search(rf'<input\b[^>]*\bname="{re.escape(name)}"[^>]*>', page_html, re.S)
    assert m, f"input named {name!r} not found"
    return m.group(0)


def input_value(page_html, name):
    tag = input_tag(page_html, name)
    m = re.search(r'value="([^"]*)"', tag)
    assert m, f"input {name!r} has no value attribute: {tag}"
    return html_lib.unescape(m.group(1))


def input_type(page_html, name):
    m = re.search(r'type="([^"]*)"', input_tag(page_html, name))
    assert m, f"input {name!r} has no type attribute"
    return m.group(1)


# ---------------------------------------------------------------------------
# 1. Regressions: other public pages still work
# ---------------------------------------------------------------------------

class TestPublicPageRegressions:
    @pytest.mark.parametrize("path", ["/", "/login", "/register", "/privacy", "/terms"])
    def test_public_pages_return_200(self, client, path):
        resp = client.get(path)
        assert resp.status_code == 200, f"{path} should return 200, got {resp.status_code}"


# ---------------------------------------------------------------------------
# 2. Anonymous access
# ---------------------------------------------------------------------------

class TestAnonymousProfileAccess:
    @pytest.mark.parametrize(
        "query_string",
        [
            {},
            {"date_from": "2026-01-01", "date_to": "2026-01-31"},
            {"date_from": "abc"},
        ],
    )
    def test_anon_profile_with_or_without_params_redirects_to_login(
        self, client, query_string
    ):
        resp = client.get("/profile", query_string=query_string)
        assert resp.status_code == 302, (
            f"anon GET /profile {query_string} should 302, got {resp.status_code}"
        )
        assert urlparse(resp.headers["Location"]).path == "/login", (
            f"anon redirect should target /login, got {resp.headers.get('Location')}"
        )
        body = resp.get_data(as_text=True)
        assert "₹226.75" not in body and "demo@spendly.com" not in body, (
            "anon redirect must not reveal profile data"
        )


# ---------------------------------------------------------------------------
# 3. Seeded demo user (tmp seeded DB)
# ---------------------------------------------------------------------------

class TestSeedDemoUser:
    def _login_demo(self, client):
        resp = client.post(
            "/login", data={"email": "demo@spendly.com", "password": "demo123"}
        )
        assert resp.status_code == 302, "demo login should succeed"

    def test_no_params_shows_all_time_seeded_totals(self, client):
        self._login_demo(client)
        page = get_profile(client)
        assert_profile_stats(page, total=226.75, count=8, top_category="Bills")
        assert_active_pill(page, "All Time")
        assert ERROR_TEXT not in page

    def test_seeded_range_on_1st_to_12th_shows_first_five_seeded_expenses(self, client):
        self._login_demo(client)
        page = get_profile(
            client,
            date_from=first_of_month().isoformat(),
            date_to=date(date.today().year, date.today().month, 12).isoformat(),
        )
        assert_profile_stats(page, total=162.50, count=5, top_category="Bills")
        assert "Movie ticket" in page, "5th seeded expense (12th) should be in range"
        assert "New shirt" not in page, "15th seeded expense should be out of range"
        assert "Shopping" not in page, "Shopping only occurs on the 15th, out of range"


# ---------------------------------------------------------------------------
# 4. Preset pills rendered with correct hrefs
# ---------------------------------------------------------------------------

class TestPresetPillsRendered:
    def test_pill_labels_and_hrefs_match_spec_ranges(self, client):
        register_and_login(client)
        page = get_profile(client)
        pills = parse_pills(page)
        assert list(pills) == PRESET_LABELS or set(pills) == set(PRESET_LABELS), (
            f"pills should be labelled {PRESET_LABELS}, got {sorted(pills)}"
        )

        last_day = last_of_month().isoformat()

        def query_of(href):
            parsed = urlparse(href)
            assert parsed.path == "/profile", f"pill href path should be /profile: {href!r}"
            return parse_qs(parsed.query)

        # All Time: no query parameters at all.
        assert query_of(pills["All Time"]["href"]) == {}, (
            f"All Time href should carry no params, got {pills['All Time']['href']!r}"
        )
        assert pills["All Time"]["href"] == "/profile"

        this_month_q = query_of(pills["This Month"]["href"])
        assert this_month_q == {
            "date_from": [first_of_month().isoformat()],
            "date_to": [last_day],
        }, f"This Month href wrong: {pills['This Month']['href']!r}"

        last3_q = query_of(pills["Last 3 Months"]["href"])
        assert last3_q == {
            "date_from": [months_ago_start(2).isoformat()],
            "date_to": [last_day],
        }, f"Last 3 Months href wrong: {pills['Last 3 Months']['href']!r}"

        last6_q = query_of(pills["Last 6 Months"]["href"])
        assert last6_q == {
            "date_from": [months_ago_start(5).isoformat()],
            "date_to": [last_day],
        }, f"Last 6 Months href wrong: {pills['Last 6 Months']['href']!r}"


# ---------------------------------------------------------------------------
# 5. Each preset filters correctly
# ---------------------------------------------------------------------------

class TestPresetFiltering:
    def test_all_time_preset_shows_all_expenses_and_marks_all_time_active(self, client):
        user_id = register_and_login(client)
        insert_expenses(user_id, [
            (100.00, "Transport", date.today(), "all-today-expense"),
            (60.00, "Other", months_ago_start(5), "all-month5-expense"),
            (50.00, "Entertainment", months_ago_start(7), "all-old-expense"),
        ])
        page = get_profile(client)  # All Time pill is just /profile, no params
        assert_profile_stats(page, total=210.00, count=3, top_category="Transport")
        assert_active_pill(page, "All Time")
        for desc in ("all-today-expense", "all-month5-expense", "all-old-expense"):
            assert desc in page, f"{desc!r} should appear in all-time view"

    def test_this_month_preset_filters_to_current_month_only(self, client):
        user_id = register_and_login(client)
        insert_expenses(user_id, [
            (10.00, "Food", first_of_month(), "tm-first-expense"),
            (100.00, "Transport", date.today(), "tm-today-expense"),
            (20.00, "Bills", last_of_month(), "tm-last-expense"),
            (30.00, "Health", months_ago_start(2), "outside-tm-month2-expense"),
            (40.00, "Shopping", months_ago_start(4), "outside-tm-month4-expense"),
        ])
        page = get_profile(
            client,
            date_from=first_of_month().isoformat(),
            date_to=last_of_month().isoformat(),
        )
        assert_profile_stats(page, total=130.00, count=3, top_category="Transport")
        assert_active_pill(page, "This Month")
        for desc in ("tm-first-expense", "tm-today-expense", "tm-last-expense"):
            assert desc in page, f"{desc!r} should be in This Month range"
        for desc in ("outside-tm-month2-expense", "outside-tm-month4-expense"):
            assert desc not in page, f"{desc!r} should be outside This Month range"
        assert input_value(page, "date_from") == first_of_month().isoformat()
        assert input_value(page, "date_to") == last_of_month().isoformat()

    def test_last_3_months_preset_filters_from_month_minus_2(self, client):
        user_id = register_and_login(client)
        insert_expenses(user_id, [
            (30.00, "Health", months_ago_start(2), "l3-month2-start-expense"),
            (10.00, "Food", first_of_month(), "l3-first-expense"),
            (100.00, "Transport", date.today(), "l3-today-expense"),
            (20.00, "Bills", last_of_month(), "l3-last-expense"),
            (40.00, "Shopping", months_ago_start(4) + timedelta(days=10),
             "outside-l3-month4-expense"),
        ])
        page = get_profile(
            client,
            date_from=months_ago_start(2).isoformat(),
            date_to=last_of_month().isoformat(),
        )
        assert_profile_stats(page, total=160.00, count=4, top_category="Transport")
        assert_active_pill(page, "Last 3 Months")
        for desc in ("l3-month2-start-expense", "l3-first-expense",
                     "l3-today-expense", "l3-last-expense"):
            assert desc in page, f"{desc!r} should be in Last 3 Months range"
        assert "outside-l3-month4-expense" not in page, (
            "expense 4 months ago should be outside Last 3 Months"
        )

    def test_last_6_months_preset_filters_from_month_minus_5(self, client):
        user_id = register_and_login(client)
        insert_expenses(user_id, [
            (60.00, "Other", months_ago_start(5), "l6-month5-start-expense"),
            (30.00, "Health", months_ago_start(2), "l6-month2-expense"),
            (10.00, "Food", first_of_month(), "l6-first-expense"),
            (100.00, "Transport", date.today(), "l6-today-expense"),
            (70.00, "Entertainment", months_ago_start(6), "outside-l6-month6-expense"),
        ])
        page = get_profile(
            client,
            date_from=months_ago_start(5).isoformat(),
            date_to=last_of_month().isoformat(),
        )
        assert_profile_stats(page, total=200.00, count=4, top_category="Transport")
        assert_active_pill(page, "Last 6 Months")
        for desc in ("l6-month5-start-expense", "l6-month2-expense",
                     "l6-first-expense", "l6-today-expense"):
            assert desc in page, f"{desc!r} should be in Last 6 Months range"
        assert "outside-l6-month6-expense" not in page, (
            "expense at month-6 start should be outside Last 6 Months"
        )

    def test_top_category_is_recomputed_from_filtered_set_only(self, client):
        user_id = register_and_login(client)
        insert_expenses(user_id, [
            (200.00, "Bills", months_ago_start(7), "old-big-bills-expense"),
            (30.00, "Food", date.today(), "tm-food-expense"),
            (10.00, "Transport", date.today(), "tm-transport-expense"),
        ])
        all_time = get_profile(client)
        assert_profile_stats(all_time, total=240.00, count=3, top_category="Bills")

        this_month = get_profile(
            client,
            date_from=first_of_month().isoformat(),
            date_to=last_of_month().isoformat(),
        )
        assert_profile_stats(this_month, total=40.00, count=2, top_category="Food")
        assert "old-big-bills-expense" not in this_month


# ---------------------------------------------------------------------------
# 6. Custom range: inclusive bounds and one-sided ranges
# ---------------------------------------------------------------------------

class TestCustomRange:
    def _insert_custom_expenses(self, client):
        """Returns (user_id, date_from, date_to) straddling the range bounds."""
        user_id = register_and_login(client)
        date_from = date.today() - timedelta(days=10)
        date_to = date.today() + timedelta(days=10)
        insert_expenses(user_id, [
            (111.00, "Bills", date_from - timedelta(days=1), "custom-before-expense"),
            (10.00, "Food", date_from, "custom-on-from-expense"),
            (20.00, "Transport", date.today(), "custom-middle-expense"),
            (30.00, "Health", date_to, "custom-on-to-expense"),
            (222.00, "Shopping", date_to + timedelta(days=1), "custom-after-expense"),
        ])
        return user_id, date_from, date_to

    def test_custom_range_includes_both_boundaries_and_excludes_outside(self, client):
        _, date_from, date_to = self._insert_custom_expenses(client)
        page = get_profile(
            client, date_from=date_from.isoformat(), date_to=date_to.isoformat()
        )
        assert_profile_stats(page, total=60.00, count=3, top_category="Health")
        assert_active_pill(page, None)  # custom range: no pill active
        assert ERROR_TEXT not in page
        for desc in ("custom-on-from-expense", "custom-middle-expense",
                     "custom-on-to-expense"):
            assert desc in page, f"{desc!r} should be inside the inclusive range"
        for desc in ("custom-before-expense", "custom-after-expense"):
            assert desc not in page, f"{desc!r} should be outside the range"
        assert input_value(page, "date_from") == date_from.isoformat()
        assert input_value(page, "date_to") == date_to.isoformat()

    def test_from_only_range_applies_lower_bound_only(self, client):
        _, date_from, date_to = self._insert_custom_expenses(client)
        page = get_profile(client, date_from=date_from.isoformat())
        # on-from + middle + on-to + after = 10 + 20 + 30 + 222
        assert_profile_stats(page, total=282.00, count=4, top_category="Shopping")
        assert_active_pill(page, None)
        assert "custom-before-expense" not in page
        assert "custom-after-expense" in page
        assert input_value(page, "date_from") == date_from.isoformat()
        assert input_value(page, "date_to") == ""

    def test_to_only_range_applies_upper_bound_only(self, client):
        _, date_from, date_to = self._insert_custom_expenses(client)
        page = get_profile(client, date_to=date_to.isoformat())
        # before + on-from + middle + on-to = 111 + 10 + 20 + 30
        assert_profile_stats(page, total=171.00, count=4, top_category="Bills")
        assert_active_pill(page, None)
        assert "custom-before-expense" in page
        assert "custom-after-expense" not in page
        assert input_value(page, "date_from") == ""
        assert input_value(page, "date_to") == date_to.isoformat()


# ---------------------------------------------------------------------------
# 7. Empty range (future dates)
# ---------------------------------------------------------------------------

class TestEmptyRange:
    def test_future_range_shows_zero_totals_and_existing_empty_states(self, client):
        user_id = register_and_login(client)
        insert_expenses(user_id, [
            (100.00, "Food", date.today(), "present-expense"),
        ])
        future_from = months_ahead_start(1)
        future_to = last_of_month(future_from)
        page = get_profile(
            client, date_from=future_from.isoformat(), date_to=future_to.isoformat()
        )
        assert_profile_stats(page, total=0.00, count=0, top_category="—")
        assert "No expenses yet." in page, "existing empty recent-transactions state expected"
        assert "No category data yet." in page, "existing empty category state expected"
        assert ERROR_TEXT not in page
        assert "present-expense" not in page


# ---------------------------------------------------------------------------
# 8. Invalid input: malformed dates and reversed ranges
# ---------------------------------------------------------------------------

class TestInvalidRange:
    @pytest.mark.parametrize(
        "params",
        [
            {"date_from": "abc", "date_to": ""},
            {"date_from": "2026-13-40", "date_to": ""},
            {"date_from": "", "date_to": "not-a-date"},
            # reversed: filled in below relative to today via ids marker
            {"date_from": "__REVERSED_FROM__", "date_to": "__REVERSED_TO__"},
        ],
        ids=["malformed-from-abc", "malformed-from-2026-13-40",
             "malformed-to", "reversed-range"],
    )
    def test_invalid_range_shows_all_time_totals_error_and_preserved_values(
        self, client, params
    ):
        user_id = register_and_login(client)
        insert_expenses(user_id, [
            (100.00, "Food", date.today(), "valid-today-expense"),
            (50.00, "Transport", months_ago_start(7), "valid-old-expense"),
        ])
        if params["date_from"] == "__REVERSED_FROM__":
            params = {
                "date_from": date.today().isoformat(),
                "date_to": (date.today() - timedelta(days=1)).isoformat(),
            }

        page = get_profile(client, **params)
        assert ERROR_TEXT in page, "invalid range must show the spec error message"
        # All-time (unfiltered) data, not the invalid filtered set.
        assert_profile_stats(page, total=150.00, count=2, top_category="Food")
        assert "valid-today-expense" in page and "valid-old-expense" in page
        assert_active_pill(page, None)
        assert input_value(page, "date_from") == params["date_from"], (
            "submitted date_from must be preserved in the input"
        )
        assert input_value(page, "date_to") == params["date_to"], (
            "submitted date_to must be preserved in the input"
        )


# ---------------------------------------------------------------------------
# 9. Whitespace-padded params
# ---------------------------------------------------------------------------

class TestWhitespaceParams:
    def test_whitespace_padded_valid_range_is_treated_as_stripped_dates(self, client):
        user_id = register_and_login(client)
        insert_expenses(user_id, [
            (10.00, "Food", first_of_month(), "ws-first-expense"),
            (999.00, "Bills", months_ago_start(7), "ws-old-expense"),
        ])
        page = get_profile(
            client,
            date_from=f"  {first_of_month().isoformat()} ",
            date_to=f" {last_of_month().isoformat()}  ",
        )
        assert ERROR_TEXT not in page
        assert_profile_stats(page, total=10.00, count=1, top_category="Food")
        assert "ws-first-expense" in page
        assert "ws-old-expense" not in page
        assert_active_pill(page, "This Month")
        assert input_value(page, "date_from") == first_of_month().isoformat()
        assert input_value(page, "date_to") == last_of_month().isoformat()

    def test_whitespace_only_params_are_treated_as_unfiltered(self, client):
        user_id = register_and_login(client)
        insert_expenses(user_id, [
            (25.00, "Food", date.today(), "ws-only-expense"),
        ])
        page = get_profile(client, date_from="   ", date_to=" ")
        assert ERROR_TEXT not in page
        assert_profile_stats(page, total=25.00, count=1, top_category="Food")
        assert_active_pill(page, "All Time")
        assert input_value(page, "date_from") == ""
        assert input_value(page, "date_to") == ""


# ---------------------------------------------------------------------------
# 10. Forged user_id ignored / cross-user isolation
# ---------------------------------------------------------------------------

def _make_other_user_then_owner(client):
    """Other user created first (expense 777 today), then owner (100 today).

    Session ends logged in as the owner.
    """
    other_id = register_and_login(
        client, name="Other User", email="other@example.com"
    )
    insert_expenses(other_id, [
        (777.00, "Bills", date.today(), "other-user-today-expense"),
    ])
    # login() redirects immediately when a session already exists, so log
    # out first or the second register/login would keep the other user.
    client.get("/logout")
    owner_id = register_and_login(
        client, name="Owner User", email="owner@example.com"
    )
    insert_expenses(owner_id, [
        (100.00, "Food", date.today(), "owner-today-expense"),
    ])
    return owner_id, other_id


class TestUserIsolation:
    def test_forged_user_id_query_param_is_ignored(self, client):
        owner_id, other_id = _make_other_user_then_owner(client)
        page = get_profile(
            client,
            user_id=str(other_id),
            date_from=first_of_month().isoformat(),
            date_to=last_of_month().isoformat(),
        )
        assert_profile_stats(page, total=100.00, count=1, top_category="Food")
        assert "owner-today-expense" in page
        assert "other-user-today-expense" not in page, (
            "forged user_id must not leak another user's expenses"
        )

    def test_other_users_in_range_expense_never_appears_in_filtered_totals(self, client):
        _make_other_user_then_owner(client)
        page = get_profile(
            client,
            date_from=first_of_month().isoformat(),
            date_to=last_of_month().isoformat(),
        )
        assert_profile_stats(page, total=100.00, count=1, top_category="Food")
        assert "other-user-today-expense" not in page
        assert "777" not in page and "₹777.00" not in stat_value(page, "Total spent")


# ---------------------------------------------------------------------------
# 11. Form landmarks
# ---------------------------------------------------------------------------

class TestFilterFormLandmarks:
    def test_form_uses_get_to_profile_with_date_inputs_and_apply_button(self, client):
        register_and_login(client)
        page = get_profile(client)

        form_m = re.search(r"<form\b[^>]*>.*?</form>", page, re.S | re.I)
        assert form_m, "filter form not found on profile page"
        form_html = form_m.group(0)
        form_tag = re.match(r"<form\b[^>]*>", form_html, re.S).group(0)

        method_m = re.search(r'method="([^"]*)"', form_tag, re.I)
        assert method_m and method_m.group(1).upper() == "GET", (
            f"filter form method should be GET: {form_tag}"
        )
        action_m = re.search(r'action="([^"]*)"', form_tag)
        assert action_m, f"filter form needs an action: {form_tag}"
        assert urlparse(html_lib.unescape(action_m.group(1))).path == "/profile", (
            f"filter form action should be /profile: {form_tag}"
        )

        for field in ("date_from", "date_to"):
            assert input_type(page, field) == "date", (
                f"input {field!r} should be type=date"
            )
            assert field in form_html, f"input {field!r} should be inside the form"

        assert re.search(r"<button\b[^>]*>\s*Apply\s*</button>", form_html), (
            "form should contain an Apply submit button"
        )

    def test_custom_range_response_preserves_submitted_input_values(self, client):
        user_id = register_and_login(client)
        insert_expenses(user_id, [
            (10.00, "Food", date.today(), "form-values-expense"),
        ])
        date_from = (date.today() - timedelta(days=5)).isoformat()
        date_to = (date.today() + timedelta(days=5)).isoformat()
        page = get_profile(client, date_from=date_from, date_to=date_to)
        assert input_value(page, "date_from") == date_from
        assert input_value(page, "date_to") == date_to


# ---------------------------------------------------------------------------
# 12. Stale session
# ---------------------------------------------------------------------------

class TestStaleSession:
    def test_stale_session_on_filtered_profile_redirects_and_clears_session(self, client):
        with client.session_transaction() as sess:
            sess["user_id"] = 999999

        resp = client.get(
            "/profile",
            query_string={
                "date_from": first_of_month().isoformat(),
                "date_to": last_of_month().isoformat(),
            },
        )
        assert resp.status_code == 302, (
            f"stale session should 302 to login, got {resp.status_code}"
        )
        assert urlparse(resp.headers["Location"]).path == "/login", (
            f"stale session redirect should target /login, "
            f"got {resp.headers.get('Location')}"
        )
        with client.session_transaction() as sess:
            assert "user_id" not in sess, "stale session must be cleared"
