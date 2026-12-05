import io
import sqlite3
import tempfile
import unittest
from pathlib import Path

from backend import create_app
from backend.database import get_db
from backend.services.database_management import validate_database_archive


class DatabaseAdminTests(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.database_path = Path(self.temp_dir.name) / "admin.db"
        self.app = create_app({
            "TESTING": True,
            "DATABASE": str(self.database_path),
            "SECRET_KEY": "test-key",
        })
        with self.app.app_context():
            db = get_db()
            self.main_admin_id = db.execute(
                """INSERT INTO users(username,password_hash,permission_level,is_main_admin,is_active)
                   VALUES('main-admin','unused','full',1,1)"""
            ).lastrowid
            self.full_user_id = db.execute(
                "INSERT INTO users(username,password_hash,permission_level) VALUES('full-user','unused','full')"
            ).lastrowid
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

    def test_admin_menu_and_endpoints_are_main_admin_only(self):
        admin_client = self.client_as(self.main_admin_id)
        dashboard = admin_client.get("/")
        self.assertIn(b"admin-tools-menu", dashboard.data)
        self.assertIn(b"T\xc3\xa9l\xc3\xa9charger la base de donn\xc3\xa9es", dashboard.data)
        dashboard.close()

        regular_client = self.client_as(self.full_user_id)
        regular_dashboard = regular_client.get("/")
        self.assertNotIn(b"admin-tools-menu", regular_dashboard.data)
        regular_dashboard.close()
        forbidden_download = regular_client.get("/admin/database/download")
        self.assertEqual(forbidden_download.status_code, 403)
        forbidden_download.close()
        forbidden_update = regular_client.post(
            "/admin/database/report-2025",
            data={"csrf_token": "test-csrf", "amount": "0"},
        )
        self.assertEqual(forbidden_update.status_code, 403)
        forbidden_update.close()

    def test_download_is_a_valid_sqlite_snapshot(self):
        response = self.client_as(self.main_admin_id).get("/admin/database/download")
        self.assertEqual(response.status_code, 200)
        self.assertIn("attachment", response.headers["Content-Disposition"])

        archive_path = Path(self.temp_dir.name) / "downloaded.sqlite3"
        archive_path.write_bytes(response.data)
        validate_database_archive(archive_path)
        response.close()

    def test_reported_2025_balance_accepts_zero_and_custom_amounts(self):
        client = self.client_as(self.main_admin_id)
        for amount, expected_cents in (("192883", 19288300), ("0", 0), ("1234,56", 123456)):
            response = client.post(
                "/admin/database/report-2025",
                data={"csrf_token": "test-csrf", "amount": amount},
            )
            self.assertEqual(response.status_code, 302)
            with self.app.app_context():
                saved = get_db().execute(
                    "SELECT opening_balance_cents FROM finance_baseline WHERE id=1"
                ).fetchone()[0]
            self.assertEqual(saved, expected_cents)
            response.close()

        response = client.post(
            "/admin/database/report-2025",
            data={"csrf_token": "test-csrf", "amount": "-1"},
        )
        response.close()
        with self.app.app_context():
            saved = get_db().execute(
                "SELECT opening_balance_cents FROM finance_baseline WHERE id=1"
            ).fetchone()[0]
        self.assertEqual(saved, 123456)

    def test_upload_replaces_database_after_creating_a_backup(self):
        archive_path = Path(self.temp_dir.name) / "incoming.sqlite3"
        source = sqlite3.connect(self.database_path)
        archive = sqlite3.connect(archive_path)
        try:
            source.backup(archive)
            archive.execute(
                "UPDATE finance_baseline SET opening_balance_cents=0 WHERE id=1"
            )
            archive.commit()
        finally:
            archive.close()
            source.close()

        response = self.client_as(self.main_admin_id).post(
            "/admin/database/upload",
            data={
                "csrf_token": "test-csrf",
                "database": (io.BytesIO(archive_path.read_bytes()), "incoming.sqlite3"),
            },
            content_type="multipart/form-data",
        )
        self.assertEqual(response.status_code, 302)
        response.close()
        with self.app.app_context():
            saved = get_db().execute(
                "SELECT opening_balance_cents FROM finance_baseline WHERE id=1"
            ).fetchone()[0]
        self.assertEqual(saved, 0)

        backups = list(Path(self.temp_dir.name).glob("admin-backup-*.db"))
        self.assertEqual(len(backups), 1)
        validate_database_archive(backups[0])
        backup = sqlite3.connect(backups[0])
        try:
            previous_amount = backup.execute(
                "SELECT opening_balance_cents FROM finance_baseline WHERE id=1"
            ).fetchone()[0]
        finally:
            backup.close()
        self.assertEqual(previous_amount, 19288300)

    def test_invalid_upload_does_not_change_live_database(self):
        response = self.client_as(self.main_admin_id).post(
            "/admin/database/upload",
            data={
                "csrf_token": "test-csrf",
                "database": (io.BytesIO(b"not a SQLite database"), "invalid.sqlite"),
            },
            content_type="multipart/form-data",
        )
        self.assertEqual(response.status_code, 302)
        response.close()
        with self.app.app_context():
            saved = get_db().execute(
                "SELECT opening_balance_cents FROM finance_baseline WHERE id=1"
            ).fetchone()[0]
        self.assertEqual(saved, 19288300)
        self.assertEqual(list(Path(self.temp_dir.name).glob("admin-backup-*.db")), [])

    def test_database_upload_has_its_own_larger_request_limit(self):
        self.app.config.update(MAX_CONTENT_LENGTH=128, DATABASE_UPLOAD_MAX_BYTES=2048)
        response = self.client_as(self.main_admin_id).post(
            "/admin/database/upload",
            data={
                "csrf_token": "test-csrf",
                "database": (io.BytesIO(b"x" * 500), "large-invalid.sqlite"),
            },
            content_type="multipart/form-data",
        )
        self.assertEqual(response.status_code, 302)
        response.close()


if __name__ == "__main__":
    unittest.main()
