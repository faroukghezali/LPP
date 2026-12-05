"""SQLite connections, schema and initial building structure."""
from __future__ import annotations

import sqlite3
from pathlib import Path

from flask import current_app, g


def get_db() -> sqlite3.Connection:
    if "db" not in g:
        db_path = Path(current_app.config["DATABASE"])
        db_path.parent.mkdir(parents=True, exist_ok=True)
        g.db = sqlite3.connect(db_path)
        g.db.row_factory = sqlite3.Row
        g.db.execute("PRAGMA foreign_keys = ON")
        g.db.execute("PRAGMA busy_timeout = 5000")
    return g.db


def close_db(_error=None) -> None:
    db = g.pop("db", None)
    if db is not None:
        db.close()


def init_db(app) -> None:
    """Create the schema and idempotently seed the PDF's 40 apartments."""
    path = Path(app.config["DATABASE"])
    path.parent.mkdir(parents=True, exist_ok=True)
    db = sqlite3.connect(path)
    db.execute("PRAGMA foreign_keys = ON")
    db.executescript("""
        CREATE TABLE IF NOT EXISTS administrators (
            id INTEGER PRIMARY KEY,
            username TEXT NOT NULL UNIQUE COLLATE NOCASE,
            password_hash TEXT NOT NULL,
            created_at TEXT NOT NULL DEFAULT (datetime('now'))
        );
        CREATE TABLE IF NOT EXISTS users (
            id INTEGER PRIMARY KEY,
            username TEXT NOT NULL UNIQUE COLLATE NOCASE,
            password_hash TEXT NOT NULL,
            permission_level TEXT NOT NULL CHECK(permission_level IN ('read','write','full')),
            is_main_admin INTEGER NOT NULL DEFAULT 0 CHECK(is_main_admin IN (0,1)),
            is_active INTEGER NOT NULL DEFAULT 1 CHECK(is_active IN (0,1)),
            session_version INTEGER NOT NULL DEFAULT 0,
            created_at TEXT NOT NULL DEFAULT (datetime('now'))
        );
        CREATE TABLE IF NOT EXISTS floors (
            id INTEGER PRIMARY KEY, name TEXT NOT NULL, label TEXT NOT NULL UNIQUE,
            sort_order INTEGER NOT NULL UNIQUE
        );
        CREATE TABLE IF NOT EXISTS apartments (
            id INTEGER PRIMARY KEY, number TEXT NOT NULL UNIQUE,
            floor_id INTEGER NOT NULL REFERENCES floors(id)
        );
        CREATE TABLE IF NOT EXISTS subscriptions (
            id INTEGER PRIMARY KEY,
            apartment_id INTEGER NOT NULL REFERENCES apartments(id),
            month INTEGER NOT NULL CHECK(month BETWEEN 1 AND 12),
            year INTEGER NOT NULL CHECK(year BETWEEN 2000 AND 2200),
            amount_cents INTEGER NOT NULL CHECK(amount_cents > 0),
            paid_on TEXT NOT NULL,
            UNIQUE(apartment_id, year, month)
        );
        CREATE TABLE IF NOT EXISTS expenses (
            id INTEGER PRIMARY KEY,
            description TEXT NOT NULL CHECK(length(description) BETWEEN 1 AND 180),
            amount_cents INTEGER NOT NULL CHECK(amount_cents > 0),
            spent_on TEXT NOT NULL,
            created_at TEXT NOT NULL DEFAULT (datetime('now'))
        );
        CREATE TABLE IF NOT EXISTS finance_baseline (
            id INTEGER PRIMARY KEY CHECK(id=1),
            effective_year INTEGER NOT NULL CHECK(effective_year BETWEEN 2000 AND 2200),
            opening_balance_cents INTEGER NOT NULL
        );
        INSERT OR IGNORE INTO finance_baseline(id,effective_year,opening_balance_cents)
            VALUES (1,2026,19288300);
        CREATE INDEX IF NOT EXISTS subscription_period ON subscriptions(year, month);
        CREATE INDEX IF NOT EXISTS expense_date ON expenses(spent_on);
        CREATE UNIQUE INDEX IF NOT EXISTS one_main_administrator ON users(is_main_admin) WHERE is_main_admin=1;
    """)
    user_columns = {row[1] for row in db.execute("PRAGMA table_info(users)")}
    if "session_version" not in user_columns:
        db.execute("ALTER TABLE users ADD COLUMN session_version INTEGER NOT NULL DEFAULT 0")
    # Preserve the administrator created by the earlier web setup during upgrade.
    db.execute("""INSERT INTO users(username,password_hash,permission_level,is_main_admin,is_active)
        SELECT a.username,a.password_hash,'full',1,1 FROM administrators a
        WHERE NOT EXISTS (SELECT 1 FROM users WHERE is_main_admin=1)
        ORDER BY a.id LIMIT 1""")
    floors = [(0, "Rez-de-chaussée", "RDC")] + [
        (n, f"Étage {n}", f"{n}{'er' if n == 1 else 'e'} étage") for n in range(1, 10)
    ]
    for order, name, label in floors:
        db.execute("""INSERT INTO floors(name,label,sort_order) VALUES(?,?,?)
            ON CONFLICT(sort_order) DO UPDATE SET name=excluded.name,label=excluded.label""", (name, label, order))
    for number in range(1, 41):
        floor_order = (number - 1) // 4
        db.execute(
            "INSERT OR IGNORE INTO apartments(number,floor_id) VALUES(?,(SELECT id FROM floors WHERE sort_order=?))",
            (f"APP{number:02d}", floor_order),
        )
    db.commit()
    db.close()
