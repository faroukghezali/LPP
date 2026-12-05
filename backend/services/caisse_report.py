"""Annual PDF statement for residence subscriptions and expenses."""
from __future__ import annotations

from datetime import date
from io import BytesIO
from xml.sax.saxutils import escape

from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER, TA_LEFT, TA_RIGHT
from reportlab.lib.pagesizes import A3, landscape
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import mm
from reportlab.platypus import PageBreak, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

from backend.database import get_db
from backend.services.finance import MONTHS, annual_balance_data


def _format_amount(amount_cents: int) -> str:
    whole, fraction = divmod(abs(amount_cents), 100)
    amount = f"{whole:,}".replace(",", " ")
    if fraction:
        amount = f"{amount},{fraction:02d}"
    return f"-{amount}" if amount_cents < 0 else amount


def _paragraph(text: object, style: ParagraphStyle) -> Paragraph:
    return Paragraph(escape(str(text)), style)


def build_caisse_pdf(year: int) -> bytes:
    db = get_db()
    subscription_rows = db.execute(
        """SELECT a.id apartment_id,a.number,f.id floor_id,f.label floor_label,
                  s.month,s.amount_cents
           FROM apartments a
           JOIN floors f ON f.id=a.floor_id
           LEFT JOIN subscriptions s ON s.apartment_id=a.id AND s.year=?
           ORDER BY f.sort_order,a.number,s.month""",
        (year,),
    ).fetchall()

    floors: dict[int, dict[str, object]] = {}
    for row in subscription_rows:
        floor_id = row["floor_id"]
        if floor_id not in floors:
            floors[floor_id] = {"label": row["floor_label"], "apartments": []}
        apartments = floors[floor_id]["apartments"]
        apartment_id = row["apartment_id"]
        apartment = next(
            (item for item in apartments if item["id"] == apartment_id),
            None,
        )
        if apartment is None:
            apartment = {
                "id": apartment_id,
                "number": row["number"],
                "monthly": [0] * 12,
            }
            apartments.append(apartment)
        if row["month"] is not None:
            apartment["monthly"][row["month"] - 1] = row["amount_cents"]

    monthly_subscriptions = [0] * 12
    for floor in floors.values():
        for apartment in floor["apartments"]:
            for month_index, amount in enumerate(apartment["monthly"]):
                monthly_subscriptions[month_index] += amount
    subscriptions_total = sum(monthly_subscriptions)

    year_start = f"{year:04d}-01-01"
    next_year_start = f"{year + 1:04d}-01-01"
    expenses = db.execute(
        """SELECT description,amount_cents,spent_on FROM expenses
           WHERE spent_on>=? AND spent_on<? ORDER BY spent_on,id""",
        (year_start, next_year_start),
    ).fetchall()
    monthly_expenses = [0] * 12
    for expense in expenses:
        monthly_expenses[date.fromisoformat(expense["spent_on"]).month - 1] += expense["amount_cents"]
    expenses_total = sum(monthly_expenses)
    balance = annual_balance_data(year, subscriptions_total, expenses_total)

    page_width, _ = landscape(A3)
    styles = {
        "title": ParagraphStyle(
            "CaisseTitle", fontName="Helvetica-Bold", fontSize=15, leading=18,
            alignment=TA_CENTER, textColor=colors.HexColor("#18354d"),
        ),
        "subtitle": ParagraphStyle(
            "CaisseSubtitle", fontName="Helvetica", fontSize=8, leading=10,
            alignment=TA_CENTER, textColor=colors.HexColor("#687989"),
        ),
        "section": ParagraphStyle(
            "CaisseSection", fontName="Helvetica-Bold", fontSize=10, leading=13,
            alignment=TA_LEFT, textColor=colors.HexColor("#234862"),
        ),
        "header": ParagraphStyle(
            "CaisseHeader", fontName="Helvetica-Bold", fontSize=6.5, leading=7.5,
            alignment=TA_CENTER, textColor=colors.HexColor("#18354d"),
        ),
        "cell": ParagraphStyle(
            "CaisseCell", fontName="Helvetica", fontSize=6.5, leading=8,
            alignment=TA_CENTER, textColor=colors.HexColor("#233648"),
        ),
        "floor": ParagraphStyle(
            "CaisseFloor", fontName="Helvetica-Bold", fontSize=6.5, leading=8,
            alignment=TA_CENTER, textColor=colors.HexColor("#18354d"),
        ),
        "description": ParagraphStyle(
            "CaisseDescription", fontName="Helvetica", fontSize=7, leading=9,
            alignment=TA_LEFT, textColor=colors.HexColor("#233648"),
        ),
        "summary": ParagraphStyle(
            "CaisseSummary", fontName="Helvetica-Bold", fontSize=9, leading=12,
            alignment=TA_RIGHT, textColor=colors.HexColor("#18354d"),
        ),
    }

    header = ["ÉTAGES", "APPARTEMENTS", *MONTHS, "TOTAL (DA)", "OBS."]
    table_rows: list[list[object]] = [[_paragraph(value, styles["header"]) for value in header]]
    opening_label = f"Solde fin année {year - 1} (début {year})"
    table_rows.append(
        [_paragraph(opening_label, styles["floor"]), ""]
        + [""] * 12
        + [_format_amount(balance["opening_balance_cents"]), ""]
    )

    floor_spans: list[tuple[int, int]] = []
    for floor in floors.values():
        first_row = len(table_rows)
        for apartment in floor["apartments"]:
            monthly = apartment["monthly"]
            table_rows.append(
                [
                    _paragraph(floor["label"], styles["floor"]),
                    _paragraph(f"APP {apartment['number'][-2:]}", styles["cell"]),
                    *[_format_amount(amount) if amount else "" for amount in monthly],
                    _format_amount(sum(monthly)),
                    "",
                ]
            )
        last_row = len(table_rows) - 1
        if last_row > first_row:
            floor_spans.append((first_row, last_row))

    subscription_total_row = len(table_rows)
    table_rows.append(
        [
            "TOTAL",
            "",
            *[_format_amount(amount) for amount in monthly_subscriptions],
            _format_amount(balance["available_balance_cents"]),
            "",
        ]
    )
    subscription_widths = [66, 60, *([60] * 12), 76, 48]
    subscription_table = Table(
        table_rows, colWidths=subscription_widths, repeatRows=1, hAlign="CENTER"
    )
    subscription_styles = [
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#cfe1f0")),
        ("BACKGROUND", (0, 1), (-1, 1), colors.HexColor("#eaf3fa")),
        ("SPAN", (0, 1), (13, 1)),
        ("BACKGROUND", (0, subscription_total_row), (-1, subscription_total_row), colors.HexColor("#dce8f1")),
        ("SPAN", (0, subscription_total_row), (1, subscription_total_row)),
        ("FONTNAME", (0, subscription_total_row), (-1, subscription_total_row), "Helvetica-Bold"),
        ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#678bad")),
        ("ALIGN", (0, 0), (-1, -1), "CENTER"),
        ("ALIGN", (2, 1), (14, -1), "RIGHT"),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("LEFTPADDING", (0, 0), (-1, -1), 2),
        ("RIGHTPADDING", (0, 0), (-1, -1), 2),
        ("TOPPADDING", (0, 0), (-1, -1), 3),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 3),
    ]
    subscription_styles.extend(("SPAN", (0, first), (0, last)) for first, last in floor_spans)
    subscription_table.setStyle(TableStyle(subscription_styles))

    expense_header = ["DÉPENSES", "DATE", *MONTHS, "TOTAL (DA)", "OBS."]
    expense_rows: list[list[object]] = [[_paragraph(value, styles["header"]) for value in expense_header]]
    for expense in expenses:
        month_index = date.fromisoformat(expense["spent_on"]).month - 1
        monthly = [""] * 12
        monthly[month_index] = _format_amount(expense["amount_cents"])
        expense_rows.append(
            [
                _paragraph(expense["description"], styles["description"]),
                date.fromisoformat(expense["spent_on"]).strftime("%d/%m/%Y"),
                *monthly,
                _format_amount(expense["amount_cents"]),
                "",
            ]
        )
    if not expenses:
        expense_rows.append([_paragraph("Aucune dépense enregistrée", styles["description"]), *[""] * 15])
    expense_total_row = len(expense_rows)
    expense_rows.append(
        [
            "TOTAL",
            "",
            *[_format_amount(amount) for amount in monthly_expenses],
            _format_amount(expenses_total),
            "",
        ]
    )
    expense_widths = [235, 65, *([47] * 12), 76, 48]
    expense_table = Table(expense_rows, colWidths=expense_widths, repeatRows=1, hAlign="CENTER")
    expense_table.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#cfe1f0")),
        ("BACKGROUND", (0, expense_total_row), (-1, expense_total_row), colors.HexColor("#dce8f1")),
        ("SPAN", (0, expense_total_row), (1, expense_total_row)),
        ("FONTNAME", (0, expense_total_row), (-1, expense_total_row), "Helvetica-Bold"),
        ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#678bad")),
        ("ALIGN", (0, 0), (-1, -1), "CENTER"),
        ("ALIGN", (2, 1), (14, -1), "RIGHT"),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("LEFTPADDING", (0, 0), (-1, -1), 3),
        ("RIGHTPADDING", (0, 0), (-1, -1), 3),
        ("TOPPADDING", (0, 0), (-1, -1), 4),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
    ]))

    output = BytesIO()
    document = SimpleDocTemplate(
        output,
        pagesize=landscape(A3),
        leftMargin=10 * mm,
        rightMargin=10 * mm,
        topMargin=12 * mm,
        bottomMargin=14 * mm,
        title=f"Caisse de cotisation Bloc N°10 — {year}",
        author="Résidence 512",
    )

    def draw_footer(canvas, doc) -> None:
        canvas.saveState()
        canvas.setFont("Helvetica", 7)
        canvas.setFillColor(colors.HexColor("#718293"))
        canvas.drawString(doc.leftMargin, 7 * mm, f"Résidence 512 · Caisse annuelle {year}")
        canvas.drawRightString(page_width - doc.rightMargin, 7 * mm, f"Page {doc.page}")
        canvas.restoreState()

    story = [
        _paragraph(f"Caisse de cotisation Bloc N°10 · Année {year}", styles["title"]),
        Spacer(1, 2 * mm),
        _paragraph("État annuel des cotisations, dépenses et solde reporté · Montants en DA", styles["subtitle"]),
        Spacer(1, 4 * mm),
        _paragraph("Cotisations par appartement", styles["section"]),
        Spacer(1, 2 * mm),
        subscription_table,
        Spacer(1, 3 * mm),
        _paragraph(
            f"Cotisation annuelle totale (report inclus) : {_format_amount(balance['available_balance_cents'])} DA",
            styles["summary"],
        ),
        PageBreak(),
        _paragraph(f"Dépenses de l’année {year}", styles["section"]),
        Spacer(1, 2 * mm),
        expense_table,
        Spacer(1, 5 * mm),
        _paragraph(f"Les dépenses : {_format_amount(expenses_total)} DA", styles["summary"]),
        Spacer(1, 2 * mm),
        _paragraph(f"Le reste total : {_format_amount(balance['closing_balance_cents'])} DA", styles["summary"]),
    ]
    document.build(story, onFirstPage=draw_footer, onLaterPages=draw_footer)
    return output.getvalue()
