"""
main.py - Flask entry point for the Personal Expense Tracker.

Responsibilities:
  * Create and configure the Flask app
  * Define routes (dashboard page + JSON API)
  * Validate incoming data
  * Delegate ALL database work to database.py

Expected project layout:
    expense-tracker/
    ├── main.py
    ├── database.py
    ├── templates/index.html
    └── static/ (css, js)
"""

from datetime import date, datetime
from decimal import Decimal, InvalidOperation

from flask import Flask, jsonify, render_template, request

import database as db  # all SQLite logic lives in database.py

# ---------------------------------------------------------------------------
# App setup
# ---------------------------------------------------------------------------
app = Flask(__name__)
app.json.sort_keys = False  # keep JSON keys in the order we write them

# Allowed expense categories (frontend can fetch these from /api/categories)
CATEGORIES = ["Food", "Shopping", "Transport", "Education", "Entertainment", "Other"]

MAX_AMOUNT = Decimal("1000000000")  # sanity cap for any single amount
MAX_TITLE_LENGTH = 100
MAX_NOTE_LENGTH = 255

# Make sure tables exist before the first request is handled
db.init_db()


# ---------------------------------------------------------------------------
# Response helpers
# ---------------------------------------------------------------------------
def success(status=200, **payload):
    """Return a consistent success JSON response."""
    return jsonify({"success": True, **payload}), status


def error(message, status=400):
    """Return a consistent error JSON response."""
    return jsonify({"success": False, "error": message}), status


# ---------------------------------------------------------------------------
# Validation helpers (each raises ValueError with a user-friendly message)
# ---------------------------------------------------------------------------
def get_request_data():
    """Read data from a JSON body, falling back to form data."""
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        data = request.form.to_dict()
    return data


def parse_amount(value, field_name="Amount"):
    """Convert a value to a positive float rounded to 2 decimals."""
    try:
        amount = Decimal(str(value).strip())
    except (InvalidOperation, ValueError):
        raise ValueError(f"{field_name} must be a valid number.")

    if not amount.is_finite():
        raise ValueError(f"{field_name} must be a valid number.")
    if amount <= 0:
        raise ValueError(f"{field_name} must be greater than 0.")
    if amount > MAX_AMOUNT:
        raise ValueError(f"{field_name} is too large.")

    return float(amount.quantize(Decimal("0.01")))


def parse_category(value):
    """Match a category case-insensitively and return its canonical name."""
    lookup = {c.lower(): c for c in CATEGORIES}
    category = lookup.get(str(value or "").strip().lower())
    if category is None:
        raise ValueError(f"Category must be one of: {', '.join(CATEGORIES)}.")
    return category


def parse_date(value):
    """Validate a YYYY-MM-DD date string. Defaults to today if empty."""
    if value is None or str(value).strip() == "":
        return date.today().isoformat()
    try:
        return datetime.strptime(str(value).strip(), "%Y-%m-%d").date().isoformat()
    except ValueError:
        raise ValueError("Date must be in YYYY-MM-DD format.")


def parse_month(value):
    """Validate a YYYY-MM month string. Defaults to the current month."""
    if value is None or str(value).strip() == "":
        return date.today().strftime("%Y-%m")
    try:
        return datetime.strptime(str(value).strip(), "%Y-%m").strftime("%Y-%m")
    except ValueError:
        raise ValueError("Month must be in YYYY-MM format.")


def validate_expense(data):
    """Validate and clean expense fields. Returns a dict ready for the database."""
    title = str(data.get("title") or "").strip()
    if not title:
        raise ValueError("Title is required.")
    if len(title) > MAX_TITLE_LENGTH:
        raise ValueError(f"Title must be at most {MAX_TITLE_LENGTH} characters.")

    note = str(data.get("note") or "").strip()
    if len(note) > MAX_NOTE_LENGTH:
        raise ValueError(f"Note must be at most {MAX_NOTE_LENGTH} characters.")

    return {
        "title": title,
        "amount": parse_amount(data.get("amount")),
        "category": parse_category(data.get("category")),
        "date": parse_date(data.get("date")),
        "note": note,
    }


# ---------------------------------------------------------------------------
# Routes: dashboard page
# ---------------------------------------------------------------------------
@app.route("/")
def index():
    """Serve the main dashboard page (templates/index.html)."""
    return render_template("index.html", categories=CATEGORIES)


# ---------------------------------------------------------------------------
# Routes: expenses API
# ---------------------------------------------------------------------------
@app.route("/api/categories", methods=["GET"])
def list_categories():
    """Return the supported categories."""
    return success(categories=CATEGORIES)


@app.route("/api/expenses", methods=["GET"])
def list_expenses():
    """
    List expenses, newest first.
    Optional query params:
      ?category=Food   -> filter by category ("all" or empty = no filter)
      ?month=2026-12   -> filter by month
    """
    try:
        category = request.args.get("category", "").strip()
        category = None if category.lower() in ("", "all") else parse_category(category)

        month = request.args.get("month", "").strip()
        month = parse_month(month) if month else None
    except ValueError as e:
        return error(str(e), 400)

    expenses = db.get_expenses(category=category, month=month)
    return success(expenses=expenses, count=len(expenses))


@app.route("/api/expenses", methods=["POST"])
def add_expense():
    """Add a new expense."""
    try:
        cleaned = validate_expense(get_request_data())
    except ValueError as e:
        return error(str(e), 400)

    new_id = db.add_expense(**cleaned)
    return success(201, message="Expense added.", expense=db.get_expense(new_id))


@app.route("/api/expenses/<int:expense_id>", methods=["GET"])
def get_expense(expense_id):
    """Fetch one expense (useful for pre-filling the edit form)."""
    expense = db.get_expense(expense_id)
    if expense is None:
        return error("Expense not found.", 404)
    return success(expense=expense)


@app.route("/api/expenses/<int:expense_id>", methods=["PUT"])
def edit_expense(expense_id):
    """Edit an existing expense (all fields are re-validated)."""
    if db.get_expense(expense_id) is None:
        return error("Expense not found.", 404)

    try:
        cleaned = validate_expense(get_request_data())
    except ValueError as e:
        return error(str(e), 400)

    if not db.update_expense(expense_id, **cleaned):
        return error("Expense not found.", 404)
    return success(message="Expense updated.", expense=db.get_expense(expense_id))


@app.route("/api/expenses/<int:expense_id>", methods=["DELETE"])
def delete_expense(expense_id):
    """Delete an expense."""
    if not db.delete_expense(expense_id):
        return error("Expense not found.", 404)
    return success(message="Expense deleted.", id=expense_id)


# ---------------------------------------------------------------------------
# Routes: budget + summary
# ---------------------------------------------------------------------------
@app.route("/api/budget", methods=["GET"])
def get_budget():
    """Get the budget for a month (?month=YYYY-MM, default current month)."""
    try:
        month = parse_month(request.args.get("month"))
    except ValueError as e:
        return error(str(e), 400)

    budget = db.get_budget(month)
    return success(month=month, budget=budget, budget_set=budget is not None)


@app.route("/api/budget", methods=["POST", "PUT"])
def set_budget():
    """Set or update the monthly budget. Body: {"amount": 500, "month": "2026-12"}"""
    data = get_request_data()
    try:
        month = parse_month(data.get("month"))
        amount = parse_amount(data.get("amount"), "Budget")
    except ValueError as e:
        return error(str(e), 400)

    db.set_budget(month, amount)
    return success(message="Budget saved.", month=month, budget=amount)


@app.route("/api/summary", methods=["GET"])
def get_summary():
    """
    Dashboard summary for a month (?month=YYYY-MM, default current month):
    total spent, budget, remaining budget, percent used, per-category totals.
    """
    try:
        month = parse_month(request.args.get("month"))
    except ValueError as e:
        return error(str(e), 400)

    total = round(db.get_total_expenses(month), 2)
    budget = db.get_budget(month)  # None if not set
    raw_totals = db.get_category_totals(month)

    # Include every category (even with 0) so charts always have all labels
    category_totals = {c: round(raw_totals.get(c, 0.0), 2) for c in CATEGORIES}

    if budget is None:
        remaining, percent_used, over_budget = None, None, False
    else:
        remaining = round(budget - total, 2)
        percent_used = round(total / budget * 100, 1) if budget > 0 else 0.0
        over_budget = total > budget

    return success(
        month=month,
        total_expenses=total,
        budget=budget,
        budget_set=budget is not None,
        remaining_budget=remaining,
        percent_used=percent_used,
        over_budget=over_budget,
        category_totals=category_totals,
    )


# ---------------------------------------------------------------------------
# Error handlers (always answer with JSON, never HTML)
# ---------------------------------------------------------------------------
@app.errorhandler(404)
def handle_404(_):
    return error("Resource not found.", 404)


@app.errorhandler(405)
def handle_405(_):
    return error("Method not allowed.", 405)


@app.errorhandler(500)
def handle_500(_):
    return error("Internal server error.", 500)


# ---------------------------------------------------------------------------
# Run the development server
# ---------------------------------------------------------------------------
if __name__ == "__main__":
    app.run(debug=True)