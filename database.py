"""
database.py - SQLite data layer for the Personal Expense Tracker.

All SQL lives here. main.py only calls the functions below.
Every query is parameterized (no user input is ever put into SQL text).

Tables:
    expenses(id, title, amount, category, date, note, created_at)
    budgets(month, amount)

Formats:
    date  -> "YYYY-MM-DD"
    month -> "YYYY-MM"
"""

import os
import sqlite3
from contextlib import contextmanager

# Database file is stored next to this file, regardless of where the app is run from
DATABASE_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "expenses.db")


# ---------------------------------------------------------------------------
# Connection helper
# ---------------------------------------------------------------------------
@contextmanager
def get_connection():
    """
    Open a connection, commit on success, roll back on error, always close.
    Usage:  with get_connection() as conn: conn.execute(...)
    """
    conn = sqlite3.connect(DATABASE_PATH)
    conn.row_factory = sqlite3.Row  # access columns by name
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def _row_to_dict(row):
    """Convert a sqlite3.Row into a JSON-serializable expense dict (or None)."""
    if row is None:
        return None
    return {
        "id": row["id"],
        "title": row["title"],
        "amount": float(row["amount"]),
        "category": row["category"],
        "date": row["date"],
        "note": row["note"],
    }


# ---------------------------------------------------------------------------
# Setup
# ---------------------------------------------------------------------------
def init_db():
    """Create the tables (and indexes) if they don't exist yet."""
    with get_connection() as conn:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS expenses (
                id         INTEGER PRIMARY KEY AUTOINCREMENT,
                title      TEXT    NOT NULL,
                amount     REAL    NOT NULL,
                category   TEXT    NOT NULL,
                date       TEXT    NOT NULL,
                note       TEXT    NOT NULL DEFAULT '',
                created_at TEXT    NOT NULL DEFAULT CURRENT_TIMESTAMP
            )
            """
        )
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS budgets (
                month  TEXT PRIMARY KEY,
                amount REAL NOT NULL
            )
            """
        )
        # Speed up filtering by date/month and category
        conn.execute("CREATE INDEX IF NOT EXISTS idx_expenses_date ON expenses(date)")
        conn.execute("CREATE INDEX IF NOT EXISTS idx_expenses_category ON expenses(category)")


# ---------------------------------------------------------------------------
# Expenses
# ---------------------------------------------------------------------------
def add_expense(title, amount, category, date, note=""):
    """Insert an expense. Returns the new expense id (int)."""
    with get_connection() as conn:
        cursor = conn.execute(
            "INSERT INTO expenses (title, amount, category, date, note) "
            "VALUES (?, ?, ?, ?, ?)",
            (title, amount, category, date, note or ""),
        )
        return cursor.lastrowid


def get_expense(expense_id):
    """Return one expense as a dict, or None if it doesn't exist."""
    with get_connection() as conn:
        row = conn.execute(
            "SELECT id, title, amount, category, date, note FROM expenses WHERE id = ?",
            (expense_id,),
        ).fetchone()
    return _row_to_dict(row)


def get_expenses(category=None, month=None):
    """
    Return a list of expense dicts, newest first.
    Optional filters: category (exact match) and month ("YYYY-MM").
    """
    query = "SELECT id, title, amount, category, date, note FROM expenses"
    conditions = []
    params = []

    # Only fixed SQL fragments are added here; values go through params
    if category:
        conditions.append("category = ?")
        params.append(category)
    if month:
        conditions.append("substr(date, 1, 7) = ?")
        params.append(month)

    if conditions:
        query += " WHERE " + " AND ".join(conditions)
    query += " ORDER BY date DESC, id DESC"

    with get_connection() as conn:
        rows = conn.execute(query, params).fetchall()
    return [_row_to_dict(row) for row in rows]


def update_expense(expense_id, title, amount, category, date, note=""):
    """Update an expense. Returns True if updated, False if it doesn't exist."""
    with get_connection() as conn:
        cursor = conn.execute(
            "UPDATE expenses "
            "SET title = ?, amount = ?, category = ?, date = ?, note = ? "
            "WHERE id = ?",
            (title, amount, category, date, note or "", expense_id),
        )
        return cursor.rowcount > 0


def delete_expense(expense_id):
    """Delete an expense. Returns True if deleted, False if it doesn't exist."""
    with get_connection() as conn:
        cursor = conn.execute("DELETE FROM expenses WHERE id = ?", (expense_id,))
        return cursor.rowcount > 0


# ---------------------------------------------------------------------------
# Totals
# ---------------------------------------------------------------------------
def get_total_expenses(month=None):
    """Return the total amount spent (float). Optionally limited to a month."""
    query = "SELECT COALESCE(SUM(amount), 0) AS total FROM expenses"
    params = []
    if month:
        query += " WHERE substr(date, 1, 7) = ?"
        params.append(month)

    with get_connection() as conn:
        row = conn.execute(query, params).fetchone()
    return round(float(row["total"]), 2)


def get_category_totals(month=None):
    """
    Return {category: total_amount} for categories that have expenses.
    Optionally limited to a month.
    """
    query = "SELECT category, SUM(amount) AS total FROM expenses"
    params = []
    if month:
        query += " WHERE substr(date, 1, 7) = ?"
        params.append(month)
    query += " GROUP BY category"

    with get_connection() as conn:
        rows = conn.execute(query, params).fetchall()
    return {row["category"]: round(float(row["total"]), 2) for row in rows}


# ---------------------------------------------------------------------------
# Budgets
# ---------------------------------------------------------------------------
def get_budget(month):
    """Return the budget for a month as a float, or None if none is set."""
    with get_connection() as conn:
        row = conn.execute(
            "SELECT amount FROM budgets WHERE month = ?", (month,)
        ).fetchone()
    return float(row["amount"]) if row else None


def set_budget(month, amount):
    """Create or overwrite the budget for a month."""
    with get_connection() as conn:
        conn.execute(
            "INSERT INTO budgets (month, amount) VALUES (?, ?) "
            "ON CONFLICT(month) DO UPDATE SET amount = excluded.amount",
            (month, amount),
        )


# Running this file directly just creates the database
if __name__ == "__main__":
    init_db()
    print(f"Database ready at {DATABASE_PATH}")