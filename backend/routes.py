"""HTML routes: HTTP handling and template composition only."""
import os
import sqlite3
import tempfile
from datetime import date
from pathlib import Path
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP

from flask import Blueprint, current_app, flash, redirect, render_template, request, send_file, url_for

from backend.database import get_db
from backend.models import Apartment, Expense, Subscription
from backend.services.database_management import (
    DatabaseRestoreError,
    InvalidDatabaseArchive,
    backup_database,
    restore_database,
    validate_database_archive,
)
from backend.services.finance import MONTHS, dashboard_data, period_from_query, year_from_query, yearly_expense_data

web_bp = Blueprint("web", __name__)


def _temporary_file_path(prefix: str, suffix: str, directory: Path | None = None) -> Path:
    descriptor, name = tempfile.mkstemp(prefix=prefix, suffix=suffix, dir=directory)
    os.close(descriptor)
    return Path(name)


@web_bp.get("/")
def dashboard():
    month, year = period_from_query(request.args)
    reported_2025_cents = get_db().execute(
        "SELECT opening_balance_cents FROM finance_baseline WHERE id=1"
    ).fetchone()["opening_balance_cents"]
    return render_template(
        "dashboard.html",
        **dashboard_data(month, year),
        month=month,
        year=year,
        months=MONTHS,
        reported_2025_cents=reported_2025_cents,
    )


@web_bp.get("/admin/database/download")
def download_database():
    export_path = _temporary_file_path("residence-512-", ".sqlite3")
    try:
        backup_database(get_db(), export_path)
    except (OSError, sqlite3.Error):
        export_path.unlink(missing_ok=True)
        raise
    response = send_file(
        export_path,
        mimetype="application/vnd.sqlite3",
        as_attachment=True,
        download_name=f"residence-512-{date.today().isoformat()}.sqlite3",
    )
    logger = current_app.logger

    def cleanup_export() -> None:
        try:
            export_path.unlink()
        except FileNotFoundError:
            pass
        except OSError:
            logger.exception("Unable to remove temporary database export.")

    response.call_on_close(cleanup_export)
    return response


@web_bp.post("/admin/database/upload")
def upload_database():
    upload = request.files.get("database")
    if upload is None or not upload.filename:
        flash("Sélectionnez un fichier de base de données SQLite.", "error")
        return redirect(url_for("web.dashboard"))

    database_path = Path(current_app.config["DATABASE"]).resolve()
    database_path.parent.mkdir(parents=True, exist_ok=True)
    staging_path = _temporary_file_path(".residence-512-upload-", ".sqlite", database_path.parent)
    try:
        with staging_path.open("wb") as stream:
            upload.save(stream)
        validate_database_archive(staging_path)

        backup_path = _temporary_file_path(
            f"{database_path.stem}-backup-", database_path.suffix or ".sqlite", database_path.parent
        )
        restore_database(staging_path, get_db(), backup_path)
        flash(
            f"La base de données a été remplacée. L’ancienne base est sauvegardée dans « {backup_path.name} ».",
            "success",
        )
    except InvalidDatabaseArchive as error:
        flash(str(error), "error")
    except DatabaseRestoreError as error:
        current_app.logger.exception("Database upload could not be completed.")
        flash(str(error), "error")
    except sqlite3.Error:
        current_app.logger.exception("Database upload failed while creating or applying its backup.")
        flash("L’import a échoué. Vérifiez le fichier et réessayez ; la sauvegarde est conservée si elle a été créée.", "error")
    finally:
        staging_path.unlink(missing_ok=True)

    return redirect(url_for("web.dashboard"))


@web_bp.post("/admin/database/report-2025")
def update_reported_2025_balance():
    raw_amount = request.form.get("amount", "").strip()
    normalized_amount = raw_amount.replace("\u202f", "").replace("\xa0", "").replace(" ", "").replace(",", ".")
    try:
        amount = Decimal(normalized_amount)
        if not amount.is_finite() or amount < 0:
            raise ValueError
        amount_cents = int((amount * 100).quantize(Decimal("1"), rounding=ROUND_HALF_UP))
        if amount_cents > 2**63 - 1:
            raise ValueError
    except (InvalidOperation, TypeError, ValueError):
        flash("Saisissez un montant valide supérieur ou égal à 0 DA.", "error")
        return redirect(url_for("web.dashboard"))

    db = get_db()
    result = db.execute(
        "UPDATE finance_baseline SET opening_balance_cents=? WHERE id=1",
        (amount_cents,),
    )
    if result.rowcount != 1:
        db.rollback()
        current_app.logger.error("The 2025 reported balance baseline is missing.")
        flash("Le montant reporté 2025 n’a pas pu être mis à jour.", "error")
        return redirect(url_for("web.dashboard"))
    db.commit()
    flash("Le montant reporté 2025 a été mis à jour.", "success")
    return redirect(url_for("web.dashboard"))


@web_bp.get("/appartements")
def apartments_page():
    month, year = period_from_query(request.args)
    db = get_db()
    floors = []
    for floor in db.execute("SELECT * FROM floors ORDER BY sort_order"):
        homes = db.execute("""SELECT a.id,a.number,EXISTS(
            SELECT 1 FROM subscriptions s WHERE s.apartment_id=a.id AND s.year=? AND (?=0 OR s.month=?)
            ) paid FROM apartments a WHERE a.floor_id=? ORDER BY a.number""",
            (year, month, month, floor["id"])).fetchall()
        floors.append({**dict(floor), "apartments": homes, "apartment_count": len(homes),
                       "paid_count": sum(bool(home["paid"]) for home in homes)})
    return render_template("apartments.html", floors=floors, month=month, year=year, months=MONTHS)


@web_bp.get("/appartements/<int:apartment_id>")
def apartment_detail(apartment_id: int):
    month, year = period_from_query(request.args)
    db = get_db()
    apartment_row = db.execute("SELECT a.*,f.label floor FROM apartments a JOIN floors f ON f.id=a.floor_id WHERE a.id=?", (apartment_id,)).fetchone()
    if apartment_row is None:
        flash("Appartement introuvable.", "error")
        return redirect(url_for("web.apartments_page"))
    apartment = Apartment.from_row(apartment_row)
    payments = [Subscription.from_row(row) for row in db.execute(
        "SELECT * FROM subscriptions WHERE apartment_id=? ORDER BY year DESC,month DESC", (apartment_id,)
    ).fetchall()]
    form_month = month or date.today().month
    return render_template("apartment.html", apartment=apartment, payments=payments, months=MONTHS,
                           month=month, form_month=form_month, year=year)


@web_bp.post("/abonnements")
def add_subscription():
    return_to = url_for("web.dashboard")
    try:
        apartment_id = int(request.form["apartment_id"])
        month = int(request.form["month"])
        year = int(request.form["year"])
        amount = Decimal(request.form["amount"].replace(",", "."))
        paid_on = date.fromisoformat(request.form.get("paid_on") or date.today().isoformat()).isoformat()
        cents = int((amount * 100).quantize(Decimal("1"), rounding=ROUND_HALF_UP))
        if not 1 <= month <= 12 or not 2000 <= year <= 2200 or cents <= 0:
            raise ValueError
        db = get_db()
        db.execute("INSERT INTO subscriptions(apartment_id,month,year,amount_cents,paid_on) VALUES(?,?,?,?,?)",
                   (apartment_id, month, year, cents, paid_on))
        db.commit()
        return_to = url_for("web.apartment_detail", apartment_id=apartment_id, month=month, year=year)
        flash("Le paiement de l’abonnement a été enregistré.", "success")
    except sqlite3.IntegrityError as error:
        if "UNIQUE" in str(error):
            flash("Un paiement est déjà enregistré pour cet appartement et ce mois.", "error")
        else:
            flash("L’appartement indiqué est introuvable.", "error")
    except (ValueError, KeyError, TypeError, AttributeError, InvalidOperation):
        flash("Saisissez un mois, une année, une date et un montant valides.", "error")
    return redirect(return_to)


@web_bp.post("/abonnements/groupe")
def add_bulk_subscriptions():
    month, year = period_from_query(request.form)
    return_to = url_for("web.apartments_page", month=month, year=year)
    try:
        month = int(request.form["month"])
        year = int(request.form["year"])
        apartment_ids = [int(value) for value in request.form.getlist("apartment_ids")]
        amount = Decimal(request.form.get("amount", "").replace(",", "."))
        paid_on = date.fromisoformat(request.form.get("paid_on") or date.today().isoformat()).isoformat()
        cents = int((amount * 100).quantize(Decimal("1"), rounding=ROUND_HALF_UP))
        if (not 1 <= month <= 12 or not 2000 <= year <= 2200 or cents <= 0
                or not apartment_ids or len(set(apartment_ids)) != len(apartment_ids)):
            raise ValueError
        return_to = url_for("web.apartments_page", month=month, year=year)

        db = get_db()
        placeholders = ",".join("?" for _ in apartment_ids)
        known_apartments = db.execute(
            f"SELECT id FROM apartments WHERE id IN ({placeholders})", apartment_ids
        ).fetchall()
        if len(known_apartments) != len(apartment_ids):
            flash("La sélection contient un appartement inconnu. Aucun paiement n’a été ajouté.", "error")
            return redirect(return_to)

        existing_payments = db.execute(
            f"""SELECT a.number FROM subscriptions s
                JOIN apartments a ON a.id=s.apartment_id
                WHERE s.apartment_id IN ({placeholders}) AND s.year=? AND s.month=?""",
            [*apartment_ids, year, month],
        ).fetchall()
        if existing_payments:
            numbers = ", ".join(row["number"] for row in existing_payments)
            flash(f"Aucun paiement ajouté : un paiement existe déjà pour {numbers}.", "error")
            return redirect(return_to)

        db.executemany(
            "INSERT INTO subscriptions(apartment_id,month,year,amount_cents,paid_on) VALUES(?,?,?,?,?)",
            [(apartment_id, month, year, cents, paid_on) for apartment_id in apartment_ids],
        )
        db.commit()
        flash(f"Paiement groupé enregistré pour {len(apartment_ids)} appartement(s).", "success")
    except sqlite3.IntegrityError:
        get_db().rollback()
        flash("Aucun paiement ajouté : un paiement existe déjà pour un lot sélectionné.", "error")
    except (ValueError, KeyError, TypeError, InvalidOperation):
        flash("Sélectionnez des appartements et saisissez un mois, une année, un montant et une date valides.", "error")
    return redirect(return_to)


@web_bp.post("/abonnements/groupe/supprimer")
def delete_bulk_subscriptions():
    month, year = period_from_query(request.form)
    return_to = url_for("web.apartments_page", month=month, year=year)
    try:
        month = int(request.form["month"])
        year = int(request.form["year"])
        apartment_ids = [int(value) for value in request.form.getlist("delete_apartment_ids")]
        if (not 1 <= month <= 12 or not 2000 <= year <= 2200
                or not apartment_ids or len(set(apartment_ids)) != len(apartment_ids)):
            raise ValueError
        return_to = url_for("web.apartments_page", month=month, year=year)

        db = get_db()
        placeholders = ",".join("?" for _ in apartment_ids)
        existing = db.execute(
            f"""SELECT apartment_id FROM subscriptions
                WHERE apartment_id IN ({placeholders}) AND year=? AND month=?""",
            [*apartment_ids, year, month],
        ).fetchall()
        if len(existing) != len(apartment_ids):
            flash("Aucune cotisation supprimée : la sélection ne correspond plus à cette période.", "error")
            return redirect(return_to)

        result = db.execute(
            f"""DELETE FROM subscriptions
                WHERE apartment_id IN ({placeholders}) AND year=? AND month=?""",
            [*apartment_ids, year, month],
        )
        if result.rowcount != len(apartment_ids):
            db.rollback()
            flash("Aucune cotisation supprimée : actualisez la page et réessayez.", "error")
            return redirect(return_to)

        db.commit()
        flash(f"{result.rowcount} cotisation(s) supprimée(s) pour la période sélectionnée.", "success")
    except (ValueError, KeyError, TypeError):
        flash("Sélectionnez des appartements réglés pour un mois précis.", "error")
    return redirect(return_to)


@web_bp.post("/abonnements/<int:subscription_id>/modifier")
def edit_subscription(subscription_id: int):
    entry = get_db().execute("SELECT apartment_id FROM subscriptions WHERE id=?", (subscription_id,)).fetchone()
    if entry is None:
        flash("Abonnement introuvable.", "error")
        return redirect(url_for("web.apartments_page"))
    try:
        month, year = int(request.form["month"]), int(request.form["year"])
        amount = Decimal(request.form["amount"].replace(",", "."))
        cents = int((amount * 100).quantize(Decimal("1"), rounding=ROUND_HALF_UP))
        paid_on = date.fromisoformat(request.form["paid_on"]).isoformat()
        if not 1 <= month <= 12 or not 2000 <= year <= 2200 or cents <= 0:
            raise ValueError
        db = get_db()
        db.execute("UPDATE subscriptions SET month=?,year=?,amount_cents=?,paid_on=? WHERE id=?",
                   (month, year, cents, paid_on, subscription_id))
        db.commit()
        flash("L’abonnement a été modifié.", "success")
    except sqlite3.IntegrityError:
        flash("Un abonnement existe déjà pour cet appartement et ce mois.", "error")
    except (ValueError, TypeError, KeyError, InvalidOperation):
        flash("Vérifiez le mois, l’année, la date et le montant saisis.", "error")
    return redirect(url_for("web.apartment_detail", apartment_id=entry["apartment_id"]))


@web_bp.post("/abonnements/<int:subscription_id>/supprimer")
def delete_subscription(subscription_id: int):
    db = get_db()
    entry = db.execute("SELECT apartment_id FROM subscriptions WHERE id=?", (subscription_id,)).fetchone()
    if entry is None:
        flash("Abonnement introuvable.", "error")
        return redirect(url_for("web.apartments_page"))
    db.execute("DELETE FROM subscriptions WHERE id=?", (subscription_id,))
    db.commit()
    flash("L’abonnement a été supprimé.", "success")
    return redirect(url_for("web.apartment_detail", apartment_id=entry["apartment_id"]))


@web_bp.route("/depenses", methods=["GET", "POST"])
def expenses_page():
    if request.method == "POST":
        description = request.form.get("description", "").strip()
        spent_on = request.form.get("spent_on", "")
        try:
            amount = Decimal(request.form.get("amount", "").replace(",", "."))
            cents = int((amount * 100).quantize(Decimal("1"), rounding=ROUND_HALF_UP))
            spent_on = date.fromisoformat(spent_on).isoformat()
            if not description or len(description) > 180 or cents <= 0:
                raise ValueError
            db = get_db()
            db.execute("INSERT INTO expenses(description,amount_cents,spent_on) VALUES(?,?,?)", (description, cents, spent_on))
            db.commit()
            flash("La dépense a été ajoutée au registre.", "success")
            return redirect(url_for("web.expenses_page", year=spent_on[:4]))
        except (ValueError, TypeError, AttributeError, InvalidOperation):
            flash("Saisissez une description, une date et un montant valides.", "error")
    year = year_from_query(request.args)
    return render_template("expenses.html", year=year, **yearly_expense_data(year))


@web_bp.post("/depenses/<int:expense_id>/modifier")
def edit_expense(expense_id: int):
    year = year_from_query(request.args)
    description = request.form.get("description", "").strip()
    spent_on = request.form.get("spent_on", "")
    try:
        amount = Decimal(request.form.get("amount", "").replace(",", "."))
        cents = int((amount * 100).quantize(Decimal("1"), rounding=ROUND_HALF_UP))
        spent_on = date.fromisoformat(spent_on).isoformat()
        if not description or len(description) > 180 or cents <= 0:
            raise ValueError
        db = get_db()
        db.execute("UPDATE expenses SET description=?,amount_cents=?,spent_on=? WHERE id=?",
                   (description, cents, spent_on, expense_id))
        db.commit()
        flash("La dépense a été modifiée.", "success")
        year = int(spent_on[:4])
    except (ValueError, TypeError, KeyError, InvalidOperation):
        flash("Vérifiez la description, la date et le montant.", "error")
    return redirect(url_for("web.expenses_page", year=year))


@web_bp.post("/depenses/<int:expense_id>/supprimer")
def delete_expense(expense_id: int):
    db = get_db()
    expense = db.execute("SELECT spent_on FROM expenses WHERE id=?", (expense_id,)).fetchone()
    if expense is None:
        flash("Dépense introuvable.", "error")
        return redirect(url_for("web.expenses_page"))
    db.execute("DELETE FROM expenses WHERE id=?", (expense_id,))
    db.commit()
    flash("La dépense a été supprimée.", "success")
    return redirect(url_for("web.expenses_page", year=expense["spent_on"][:4]))
