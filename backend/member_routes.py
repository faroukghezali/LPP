"""Public, read-only pages for residence members."""
from __future__ import annotations

from datetime import date
from io import BytesIO

from flask import Blueprint, render_template, request, send_file

from backend.database import get_db
from backend.services.finance import MONTHS, dashboard_data
from backend.services.caisse_report import build_caisse_pdf

members_bp = Blueprint("members", __name__, url_prefix="/membres")


def _period() -> tuple[int, int]:
    today = date.today()
    try:
        month = int(request.args.get("month", 0))
        if not 0 <= month <= 12:
            raise ValueError
        return month, today.year
    except (TypeError, ValueError):
        return 0, today.year


@members_bp.get("")
@members_bp.get("/")
def hub():
    db = get_db()
    expense_count = db.execute("SELECT COUNT(*) FROM expenses").fetchone()[0]
    subscription_count = db.execute("SELECT COUNT(*) FROM subscriptions").fetchone()[0]
    year = date.today().year
    finance = dashboard_data(0, year)
    return render_template("members/hub.html", expense_count=expense_count,
                           subscription_count=subscription_count, finance=finance, year=year)


@members_bp.get("/rapport.pdf")
def annual_report():
    year = date.today().year
    pdf = build_caisse_pdf(year)
    return send_file(
        BytesIO(pdf),
        mimetype="application/pdf",
        as_attachment=False,
        download_name=f"caisse_residence_512_{year}.pdf",
    )


@members_bp.get("/depenses")
def expenses():
    month, year = _period()
    db = get_db()
    where = "substr(spent_on,1,4)=?"
    params: list[object] = [str(year)]
    if month:
        where += " AND CAST(substr(spent_on,6,2) AS INTEGER)=?"
        params.append(month)
    rows = db.execute(
        f"SELECT id,description,amount_cents,spent_on FROM expenses WHERE {where} ORDER BY spent_on DESC,id DESC",
        params,
    ).fetchall()
    total = sum(row["amount_cents"] for row in rows)
    return render_template("members/expenses.html", expenses=rows, total=total,
                           month=month, year=year, months=MONTHS)


@members_bp.get("/cotisations")
def subscriptions():
    month, year = _period()
    db = get_db()
    where = "s.year=?"
    params: list[object] = [year]
    if month:
        where += " AND s.month=?"
        params.append(month)
    rows = db.execute(f"""SELECT s.id,s.month,s.year,s.amount_cents,s.paid_on,a.number apartment_number
        FROM subscriptions s JOIN apartments a ON a.id=s.apartment_id
        WHERE {where} ORDER BY s.year DESC,s.month DESC,a.number""", params).fetchall()
    total = sum(row["amount_cents"] for row in rows)
    return render_template("members/subscriptions.html", subscriptions=rows, total=total,
                           month=month, year=year, months=MONTHS)
