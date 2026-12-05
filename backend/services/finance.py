"""Financial queries and calendar-period validation, kept out of web views."""
from __future__ import annotations

from datetime import date

from backend.database import get_db
from backend.models import Expense

MONTHS = ["Janvier", "Février", "Mars", "Avril", "Mai", "Juin", "Juillet", "Août", "Septembre", "Octobre", "Novembre", "Décembre"]


def period_from_query(args) -> tuple[int, int]:
    today = date.today()
    try:
        year = int(args.get("year", today.year))
        month = int(args.get("month", today.month))
        if not 2000 <= year <= 2200 or not 0 <= month <= 12:
            raise ValueError
        return month, year
    except (TypeError, ValueError):
        return today.month, today.year


def year_from_query(args) -> int:
    try:
        year = int(args.get("year", date.today().year))
        return year if 2000 <= year <= 2200 else date.today().year
    except (TypeError, ValueError):
        return date.today().year


def annual_balance_data(
    year: int, annual_subscriptions_cents: int, annual_expenses_cents: int
) -> dict[str, int]:
    db = get_db()
    baseline = db.execute(
        "SELECT effective_year,opening_balance_cents FROM finance_baseline WHERE id=1"
    ).fetchone()
    if baseline is None:
        raise RuntimeError("The financial opening balance has not been initialized.")

    effective_year = int(baseline["effective_year"])
    opening_balance_cents = 0
    if year >= effective_year:
        previous_subscriptions_cents = db.execute(
            "SELECT COALESCE(SUM(amount_cents),0) FROM subscriptions WHERE year>=? AND year<?",
            (effective_year, year),
        ).fetchone()[0]
        previous_expenses_cents = db.execute(
            "SELECT COALESCE(SUM(amount_cents),0) FROM expenses WHERE spent_on>=? AND spent_on<?",
            (f"{effective_year:04d}-01-01", f"{year:04d}-01-01"),
        ).fetchone()[0]
        opening_balance_cents = (
            int(baseline["opening_balance_cents"])
            + previous_subscriptions_cents
            - previous_expenses_cents
        )

    available_balance_cents = opening_balance_cents + annual_subscriptions_cents
    return {
        "opening_balance_cents": opening_balance_cents,
        "available_balance_cents": available_balance_cents,
        "closing_balance_cents": available_balance_cents - annual_expenses_cents,
    }


def dashboard_data(month: int, year: int) -> dict:
    db = get_db()
    if month == 0:
        month_totals = db.execute("""SELECT COALESCE(SUM(amount_cents),0) total,
            COUNT(DISTINCT apartment_id) paid FROM subscriptions WHERE year=?""", (year,)).fetchone()
    else:
        month_totals = db.execute(
            "SELECT COALESCE(SUM(amount_cents),0) total, COUNT(*) paid FROM subscriptions WHERE year=? AND month=?",
            (year, month),
        ).fetchone()
    apartment_count = db.execute("SELECT COUNT(*) FROM apartments").fetchone()[0]
    year_total = db.execute("SELECT COALESCE(SUM(amount_cents),0) FROM subscriptions WHERE year=?", (year,)).fetchone()[0]
    if month == 0:
        month_expenses = db.execute(
            "SELECT COALESCE(SUM(amount_cents),0) FROM expenses WHERE substr(spent_on,1,4)=?", (str(year),)
        ).fetchone()[0]
    else:
        month_expenses = db.execute(
            "SELECT COALESCE(SUM(amount_cents),0) FROM expenses WHERE substr(spent_on,1,7)=?", (f"{year}-{month:02d}",)
        ).fetchone()[0]
    year_expenses = db.execute(
        "SELECT COALESCE(SUM(amount_cents),0) FROM expenses WHERE substr(spent_on,1,4)=?", (str(year),)
    ).fetchone()[0]
    balance = annual_balance_data(year, year_total, year_expenses)
    if month == 0:
        apartments = db.execute("""SELECT a.id,a.number,f.label floor,
            CASE WHEN EXISTS(SELECT 1 FROM subscriptions s WHERE s.apartment_id=a.id AND s.year=?) THEN 1 END amount_cents,
            NULL paid_on FROM apartments a JOIN floors f ON f.id=a.floor_id ORDER BY a.id""", (year,)).fetchall()
    else:
        apartments = db.execute("""SELECT a.id,a.number,f.label floor,s.amount_cents,s.paid_on FROM apartments a
            JOIN floors f ON f.id=a.floor_id LEFT JOIN subscriptions s
            ON s.apartment_id=a.id AND s.year=? AND s.month=? ORDER BY a.id""", (year, month)).fetchall()
    recent = db.execute("""SELECT s.amount_cents,s.paid_on,s.month,s.year,a.number,a.id apartment_id
        FROM subscriptions s JOIN apartments a ON a.id=s.apartment_id
        ORDER BY s.paid_on DESC,s.id DESC LIMIT 6""").fetchall()
    chart = db.execute("SELECT month,SUM(amount_cents) total FROM subscriptions WHERE year=? GROUP BY month", (year,)).fetchall()
    chart_values = [0] * 12
    for point in chart:
        chart_values[point["month"] - 1] = point["total"]
    return {"month_total": month_totals["total"], "paid": month_totals["paid"],
            "apartment_count": apartment_count, "unpaid": apartment_count-month_totals["paid"],
            "year_total": year_total, "month_expenses": month_expenses,
            "year_expenses": year_expenses, **balance,
            "apartments": apartments, "recent": recent, "chart_values": chart_values}


def yearly_expense_data(year: int) -> dict:
    db = get_db()
    expenses = [Expense.from_row(row) for row in db.execute(
        "SELECT * FROM expenses WHERE substr(spent_on,1,4)=? ORDER BY spent_on DESC,id DESC", (str(year),)
    ).fetchall()]
    total = db.execute("SELECT COALESCE(SUM(amount_cents),0) FROM expenses WHERE substr(spent_on,1,4)=?", (str(year),)).fetchone()[0]
    subscriptions = db.execute("SELECT COALESCE(SUM(amount_cents),0) FROM subscriptions WHERE year=?", (year,)).fetchone()[0]
    balance = annual_balance_data(year, subscriptions, total)
    return {"expenses": expenses, "total": total, "subscriptions": subscriptions, **balance}
