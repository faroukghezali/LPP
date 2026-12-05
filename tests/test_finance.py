import tempfile
import unittest
from pathlib import Path

from backend import create_app
from backend.database import get_db
from backend.services.finance import dashboard_data, yearly_expense_data


class AnnualBalanceTests(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.app = create_app({
            "TESTING": True,
            "DATABASE": str(Path(self.temp_dir.name) / "finance.db"),
            "SECRET_KEY": "test-key",
        })

    def tearDown(self):
        self.temp_dir.cleanup()

    def add_records(self, year, subscription_cents, expense_cents):
        with self.app.app_context():
            db = get_db()
            if subscription_cents:
                db.execute(
                    "INSERT INTO subscriptions(apartment_id,month,year,amount_cents,paid_on) VALUES(1,1,?,?,?)",
                    (year, subscription_cents, f"{year}-01-10"),
                )
            if expense_cents:
                db.execute(
                    "INSERT INTO expenses(description,amount_cents,spent_on) VALUES(?,?,?)",
                    (f"Expenses {year}", expense_cents, f"{year}-01-15"),
                )
            db.commit()

    def test_spreadsheet_opening_balance_and_2026_closing_balance(self):
        self.add_records(2026, 41_250_000, 29_592_200)

        with self.app.app_context():
            data = dashboard_data(0, 2026)

        self.assertEqual(data["opening_balance_cents"], 19_288_300)
        self.assertEqual(data["year_total"], 41_250_000)
        self.assertEqual(data["year_expenses"], 29_592_200)
        self.assertEqual(data["available_balance_cents"], 60_538_300)
        self.assertEqual(data["closing_balance_cents"], 30_946_100)

    def test_next_year_opens_with_previous_year_closing_balance(self):
        self.add_records(2026, 41_250_000, 29_592_200)
        self.add_records(2027, 1_200_000, 250_000)

        with self.app.app_context():
            data = yearly_expense_data(2027)

        self.assertEqual(data["opening_balance_cents"], 30_946_100)
        self.assertEqual(data["subscriptions"], 1_200_000)
        self.assertEqual(data["total"], 250_000)
        self.assertEqual(data["available_balance_cents"], 32_146_100)
        self.assertEqual(data["closing_balance_cents"], 31_896_100)

    def test_dashboard_expenses_and_api_expose_carried_balance(self):
        self.add_records(2026, 41_250_000, 29_592_200)
        with self.app.app_context():
            cursor = get_db().execute(
                "INSERT INTO users(username,password_hash,permission_level) VALUES('viewer','unused','read')"
            )
            user_id = cursor.lastrowid
            get_db().commit()

        client = self.app.test_client()
        with client.session_transaction() as session:
            session["user_id"] = user_id
            session["auth_version"] = 0

        dashboard = client.get("/?month=0&year=2026")
        month_dashboard = client.get("/?month=1&year=2026")
        expenses = client.get("/depenses?year=2026")
        summary = client.get("/api/tableau-de-bord?month=0&year=2026")

        self.assertEqual(dashboard.status_code, 200)
        self.assertEqual(month_dashboard.status_code, 200)
        self.assertIn(b"FONDS DISPONIBLES", dashboard.data)
        self.assertIn("512 Block N⁰10".encode(), month_dashboard.data)
        self.assertIn(b'class="apt-chip paid"', month_dashboard.data)
        self.assertIn("apt-payment-amount".encode(), month_dashboard.data)
        self.assertIn(
            (self.app.jinja_env.filters["money"](41_250_000) + " DA").encode(),
            month_dashboard.data,
        )
        self.assertNotIn("apt-payment-amount".encode(), dashboard.data)
        self.assertEqual(expenses.status_code, 200)
        self.assertIn(b"REPORT", expenses.data)
        self.assertEqual(summary.status_code, 200)
        self.assertEqual(summary.json["solde_ouverture_centimes"], 19_288_300)
        self.assertEqual(summary.json["fonds_disponibles_centimes"], 60_538_300)
        self.assertEqual(summary.json["solde_annuel_centimes"], 30_946_100)


if __name__ == "__main__":
    unittest.main()
