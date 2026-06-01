from fastmcp import FastMCP
import sqlite3
import json
import os

DB_PATH = os.path.join(os.path.dirname(__file__), "expenses.db")
CATEGORIES_PATH = os.path.join(os.path.dirname(__file__), "categories.json")

mcp = FastMCP("ExpenseTracker")

with open(CATEGORIES_PATH, "r", encoding="utf-8") as f:
    CATEGORY_MAP = json.load(f)


def init_db():
    with sqlite3.connect(DB_PATH) as c:

        c.execute("""
        CREATE TABLE IF NOT EXISTS expenses(
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            date TEXT NOT NULL,
            amount REAL NOT NULL,
            category TEXT NOT NULL,
            subcategory TEXT NOT NULL,
            note TEXT DEFAULT ''
        )
        """)

        c.execute("""
        CREATE TABLE IF NOT EXISTS budgets(
            category TEXT PRIMARY KEY,
            monthly_limit REAL NOT NULL
        )
        """)


init_db()


def validate_category(category, subcategory):

    if category not in CATEGORY_MAP:
        raise ValueError(
            f"Invalid category. Allowed: {list(CATEGORY_MAP.keys())}"
        )

    if subcategory not in CATEGORY_MAP[category]:
        raise ValueError(
            f"Invalid subcategory '{subcategory}' for '{category}'"
        )


@mcp.tool()
def get_categories():
    """Get all available categories."""
    return CATEGORY_MAP


@mcp.tool()
def add_expense(
    date: str,
    amount: float,
    note: str,
    category: str = "misc",
    subcategory: str = "uncategorized"
):
    """
    Add expense.

    If category/subcategory are not supplied,
    the AI assistant can infer them.
    """

    validate_category(category, subcategory)

    with sqlite3.connect(DB_PATH) as c:

        cur = c.execute(
            """
            INSERT INTO expenses(
                date,
                amount,
                category,
                subcategory,
                note
            )
            VALUES(?,?,?,?,?)
            """,
            (
                date,
                amount,
                category,
                subcategory,
                note
            )
        )

        return {
            "status": "success",
            "expense_id": cur.lastrowid
        }


@mcp.tool()
def list_expenses(
    start_date: str,
    end_date: str
):
    """List expenses."""

    with sqlite3.connect(DB_PATH) as c:

        cur = c.execute(
            """
            SELECT *
            FROM expenses
            WHERE date BETWEEN ? AND ?
            ORDER BY date DESC
            """,
            (start_date, end_date)
        )

        cols = [x[0] for x in cur.description]

        return [
            dict(zip(cols, row))
            for row in cur.fetchall()
        ]


@mcp.tool()
def update_expense(
    expense_id: int,
    amount: float = None,
    category: str = None,
    subcategory: str = None,
    note: str = None
):
    """Update expense."""

    fields = []
    values = []

    if amount is not None:
        fields.append("amount=?")
        values.append(amount)

    if category is not None:
        fields.append("category=?")
        values.append(category)

    if subcategory is not None:
        fields.append("subcategory=?")
        values.append(subcategory)

    if note is not None:
        fields.append("note=?")
        values.append(note)

    if not fields:
        return {"error": "Nothing to update"}

    values.append(expense_id)

    with sqlite3.connect(DB_PATH) as c:

        c.execute(
            f"""
            UPDATE expenses
            SET {', '.join(fields)}
            WHERE id=?
            """,
            values
        )

    return {"status": "updated"}


@mcp.tool()
def delete_expense(expense_id: int):
    """Delete expense."""

    with sqlite3.connect(DB_PATH) as c:

        c.execute(
            "DELETE FROM expenses WHERE id=?",
            (expense_id,)
        )

    return {"status": "deleted"}


@mcp.tool()
def search_expenses(keyword: str):
    """Search expenses by note."""

    with sqlite3.connect(DB_PATH) as c:

        cur = c.execute(
            """
            SELECT *
            FROM expenses
            WHERE note LIKE ?
            """,
            (f"%{keyword}%",)
        )

        cols = [x[0] for x in cur.description]

        return [
            dict(zip(cols, row))
            for row in cur.fetchall()
        ]


@mcp.tool()
def summarize(
    start_date: str,
    end_date: str
):
    """Summarize category-wise spending."""

    with sqlite3.connect(DB_PATH) as c:

        cur = c.execute(
            """
            SELECT category,
                   SUM(amount)
            FROM expenses
            WHERE date BETWEEN ? AND ?
            GROUP BY category
            ORDER BY SUM(amount) DESC
            """,
            (start_date, end_date)
        )

        return [
            {
                "category": row[0],
                "total": row[1]
            }
            for row in cur.fetchall()
        ]


@mcp.tool()
def set_budget(
    category: str,
    monthly_limit: float
):
    """Set monthly category budget."""

    with sqlite3.connect(DB_PATH) as c:

        c.execute(
            """
            INSERT OR REPLACE INTO budgets
            VALUES (?,?)
            """,
            (category, monthly_limit)
        )

    return {"status": "budget_set"}


@mcp.tool()
def budget_status(
    category: str,
    month: str
):
    """
    Example month:
    2026-05
    """

    with sqlite3.connect(DB_PATH) as c:

        budget = c.execute(
            """
            SELECT monthly_limit
            FROM budgets
            WHERE category=?
            """,
            (category,)
        ).fetchone()

        if not budget:
            return {"error": "No budget found"}

        spent = c.execute(
            """
            SELECT COALESCE(SUM(amount),0)
            FROM expenses
            WHERE category=?
            AND substr(date,1,7)=?
            """,
            (category, month)
        ).fetchone()[0]

        return {
            "budget": budget[0],
            "spent": spent,
            "remaining": budget[0] - spent
        }


@mcp.tool()
def spending_insights(
    start_date: str,
    end_date: str
):
    """Generate spending statistics."""

    with sqlite3.connect(DB_PATH) as c:

        total = c.execute(
            """
            SELECT COALESCE(SUM(amount),0)
            FROM expenses
            WHERE date BETWEEN ? AND ?
            """,
            (start_date, end_date)
        ).fetchone()[0]

        count = c.execute(
            """
            SELECT COUNT(*)
            FROM expenses
            WHERE date BETWEEN ? AND ?
            """,
            (start_date, end_date)
        ).fetchone()[0]

    avg = total / count if count else 0

    return {
        "total_spending": total,
        "transaction_count": count,
        "average_transaction": round(avg, 2)
    }


@mcp.resource(
    "expense://categories",
    mime_type="application/json"
)
def categories():
    with open(
        CATEGORIES_PATH,
        "r",
        encoding="utf-8"
    ) as f:
        return f.read()


if __name__ == "__main__":
    mcp.run()