import tempfile
import unittest
from datetime import date
from pathlib import Path

from backend import create_app
from backend.database import get_db
from backend.services.caisse_report import build_caisse_pdf


class CaissePdfTests(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.year = date.today().year
        self.app = create_app({
            "TESTING": True,
            "DATABASE": str(Path(self.temp_dir.name) / "caisse-report.db"),
            "SECRET_KEY": "test-key",
        })
        with self.app.app_context():
            db = get_db()
            db.execute(
                "INSERT INTO subscriptions(apartment_id,month,year,amount_cents,paid_on) VALUES(1,1,?,150000,?)",
                (self.year, f"{self.year}-01-15"),
            )
            db.execute(
                "INSERT INTO expenses(description,amount_cents,spent_on) VALUES(?,?,?)",
                ("A&B <test>", 50_000, f"{self.year}-02-01"),
            )
            db.commit()

    def tearDown(self):
        self.temp_dir.cleanup()

    def test_public_caisse_screen_links_to_inline_pdf(self):
        client = self.app.test_client()
        hub = client.get("/membres/")
        pdf = client.get("/membres/rapport.pdf")

        self.assertEqual(hub.status_code, 200)
        self.assertIn("Générer le PDF".encode(), hub.data)
        self.assertIn(f"Report automatique · {self.year}".encode(), hub.data)
        self.assertIn(f"DÉPENSES · {self.year}".encode(), hub.data)
        self.assertIn(b"FONDS DISPONIBLES", hub.data)
        self.assertIn(b"SOLDE DISPONIBLE", hub.data)
        self.assertEqual(pdf.status_code, 200)
        self.assertEqual(pdf.mimetype, "application/pdf")
        self.assertTrue(pdf.data.startswith(b"%PDF-"))
        self.assertIn("inline", pdf.headers["Content-Disposition"])

    def test_public_caisse_does_not_grant_access_to_management_pages(self):
        client = self.app.test_client()
        public_pages = (
            "/membres",
            "/membres/",
            "/membres/depenses",
            "/membres/cotisations",
            "/membres/rapport.pdf",
        )
        protected_pages = ("/", "/appartements", "/depenses", "/utilisateurs")

        for path in public_pages:
            with self.subTest(path=path):
                response = client.get(path)
                self.assertEqual(response.status_code, 200)
                if path != "/membres/rapport.pdf":
                    self.assertIn("no-store", response.headers.get("Cache-Control", ""))

        for path in protected_pages:
            with self.subTest(path=path):
                response = client.get(path)
                self.assertEqual(response.status_code, 302)
                self.assertIn("no-store", response.headers.get("Cache-Control", ""))

        write_response = client.post("/abonnements", data={})
        self.assertEqual(write_response.status_code, 302)

    def test_pdf_builds_without_expenses(self):
        with self.app.app_context():
            db = get_db()
            db.execute("DELETE FROM expenses")
            db.commit()
            pdf = build_caisse_pdf(self.year)

        self.assertTrue(pdf.startswith(b"%PDF-"))


if __name__ == "__main__":
    unittest.main()
