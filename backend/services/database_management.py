"""Validation and safe snapshot/restore helpers for SQLite database files."""
from __future__ import annotations

import sqlite3
from pathlib import Path


class InvalidDatabaseArchive(ValueError):
    """Raised when an uploaded file is not a supported application database."""


class DatabaseRestoreError(RuntimeError):
    """Raised when a restore fails."""


REQUIRED_COLUMNS = {
    "users": {"id", "username", "password_hash", "permission_level", "is_main_admin", "is_active", "session_version"},
    "floors": {"id", "name", "label", "sort_order"},
    "apartments": {"id", "number", "floor_id"},
    "subscriptions": {"id", "apartment_id", "month", "year", "amount_cents", "paid_on"},
    "expenses": {"id", "description", "amount_cents", "spent_on", "created_at"},
    "finance_baseline": {"id", "effective_year", "opening_balance_cents"},
}


def validate_database_archive(path: Path) -> None:
    """Reject corrupt or incompatible SQLite files before they can replace live data."""
    uri = f"{path.resolve().as_uri()}?mode=ro"
    try:
        db = sqlite3.connect(uri, uri=True, timeout=5)
        try:
            integrity = db.execute("PRAGMA integrity_check").fetchone()
            if integrity is None or integrity[0] != "ok":
                raise InvalidDatabaseArchive("Le contrôle d’intégrité SQLite a échoué.")

            tables = {
                row[0] for row in db.execute(
                    "SELECT name FROM sqlite_master WHERE type='table'"
                )
            }
            missing_tables = REQUIRED_COLUMNS.keys() - tables
            if missing_tables:
                raise InvalidDatabaseArchive("Le fichier ne contient pas le schéma Résidence 512 attendu.")

            for table, required_columns in REQUIRED_COLUMNS.items():
                columns = {row[1] for row in db.execute(f"PRAGMA table_info({table})")}
                if not required_columns <= columns:
                    raise InvalidDatabaseArchive("Le fichier ne contient pas le schéma Résidence 512 attendu.")

            baseline = db.execute(
                "SELECT effective_year,opening_balance_cents FROM finance_baseline WHERE id=1"
            ).fetchone()
            if (
                baseline is None
                or not isinstance(baseline[0], int)
                or baseline[0] != 2026
                or not isinstance(baseline[1], int)
                or baseline[1] < 0
            ):
                raise InvalidDatabaseArchive("Le montant reporté 2025 est absent ou invalide.")

            admin = db.execute(
                "SELECT 1 FROM users WHERE is_main_admin=1 AND is_active=1 LIMIT 1"
            ).fetchone()
            if admin is None:
                raise InvalidDatabaseArchive("Le fichier doit contenir un administrateur principal actif.")

            if db.execute("PRAGMA foreign_key_check").fetchone() is not None:
                raise InvalidDatabaseArchive("Le fichier contient des références de données invalides.")
        finally:
            db.close()
    except sqlite3.Error as error:
        raise InvalidDatabaseArchive("Le fichier sélectionné n’est pas une base SQLite valide.") from error


def backup_database(source: sqlite3.Connection, destination_path: Path) -> None:
    """Write a consistent SQLite snapshot to destination_path."""
    destination = sqlite3.connect(destination_path, timeout=5)
    try:
        source.backup(destination)
    except sqlite3.Error:
        destination.close()
        destination_path.unlink(missing_ok=True)
        raise
    else:
        destination.close()


def restore_database(
    source_path: Path,
    destination: sqlite3.Connection,
    backup_path: Path,
) -> None:
    """Back up the active database, then restore the supplied archive in place."""
    backup_database(destination, backup_path)
    source = sqlite3.connect(f"{source_path.resolve().as_uri()}?mode=ro", uri=True, timeout=5)
    try:
        try:
            source.backup(destination)
            destination.commit()
        except sqlite3.Error as error:
            destination.rollback()
            backup = sqlite3.connect(backup_path, timeout=5)
            try:
                backup.backup(destination)
                destination.commit()
            except sqlite3.Error as rollback_error:
                destination.rollback()
                raise DatabaseRestoreError(
                    "L’import a échoué et la restauration automatique de la sauvegarde a échoué."
                ) from rollback_error
            finally:
                backup.close()
            raise DatabaseRestoreError(
                "L’import a échoué. La base précédente a été restaurée automatiquement."
            ) from error
    finally:
        source.close()
