import tempfile
import unittest
from pathlib import Path

from backend import create_app
from backend.database import get_db


class BulkSubscriptionDeleteTests(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.app = create_app({
            "TESTING": True,
            "DATABASE": str(Path(self.temp_dir.name) / "bulk-delete.db"),
            "SECRET_KEY": "test-key",
        })
        with self.app.app_context():
            db = get_db()
            self.full_user_id = db.execute(
                "INSERT INTO users(username,password_hash,permission_level) VALUES('full-user','unused','full')"
            ).lastrowid
            self.write_user_id = db.execute(
                "INSERT INTO users(username,password_hash,permission_level) VALUES('write-user','unused','write')"
            ).lastrowid
            db.executemany(
                "INSERT INTO subscriptions(apartment_id,month,year,amount_cents,paid_on) VALUES(?,?,?,?,?)",
                [
                    (1, 6, 2026, 150_000, "2026-06-05"),
                    (2, 6, 2026, 150_000, "2026-06-05"),
                    (3, 6, 2026, 150_000, "2026-06-05"),
                    (1, 5, 2026, 150_000, "2026-05-05"),
                ],
            )
            db.commit()

    def tearDown(self):
        self.temp_dir.cleanup()

    def client_as(self, user_id):
        client = self.app.test_client()
        with client.session_transaction() as session:
            session["user_id"] = user_id
            session["auth_version"] = 0
            session["csrf_token"] = "test-csrf"
        return client

    def test_deletes_only_selected_apartments_for_selected_month(self):
        response = self.client_as(self.full_user_id).post(
            "/abonnements/groupe/supprimer",
            data={
                "csrf_token": "test-csrf",
                "month": "6",
                "year": "2026",
                "delete_apartment_ids": ["1", "2"],
            },
        )

        self.assertEqual(response.status_code, 302)
        with self.app.app_context():
            remaining = get_db().execute(
                "SELECT apartment_id,month FROM subscriptions WHERE year=2026 ORDER BY apartment_id,month"
            ).fetchall()
        self.assertEqual([(row["apartment_id"], row["month"]) for row in remaining], [(1, 5), (3, 6)])

    def test_stale_selection_is_rejected_without_partial_deletion(self):
        response = self.client_as(self.full_user_id).post(
            "/abonnements/groupe/supprimer",
            data={
                "csrf_token": "test-csrf",
                "month": "6",
                "year": "2026",
                "delete_apartment_ids": ["1", "4"],
            },
        )

        self.assertEqual(response.status_code, 302)
        with self.app.app_context():
            count = get_db().execute(
                "SELECT COUNT(*) FROM subscriptions WHERE year=2026 AND month=6"
            ).fetchone()[0]
        self.assertEqual(count, 3)

    def test_requires_specific_month_and_full_permission(self):
        client = self.client_as(self.full_user_id)
        all_months_response = client.post(
            "/abonnements/groupe/supprimer",
            data={
                "csrf_token": "test-csrf",
                "month": "0",
                "year": "2026",
                "delete_apartment_ids": ["1"],
            },
        )
        write_response = self.client_as(self.write_user_id).post(
            "/abonnements/groupe/supprimer",
            data={
                "csrf_token": "test-csrf",
                "month": "6",
                "year": "2026",
                "delete_apartment_ids": ["1"],
            },
        )

        self.assertEqual(all_months_response.status_code, 302)
        self.assertEqual(write_response.status_code, 403)
        with self.app.app_context():
            count = get_db().execute("SELECT COUNT(*) FROM subscriptions").fetchone()[0]
        self.assertEqual(count, 4)


if __name__ == "__main__":
    unittest.main()
