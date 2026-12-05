"""Create the initial administrator from a terminal without echoing passwords."""
from __future__ import annotations

import getpass
import re
import secrets
import sqlite3
import sys

from werkzeug.security import generate_password_hash

from backend import create_app
from backend.database import get_db

USERNAME_PATTERN = re.compile(r"[A-Za-z0-9_.-]{3,40}")


def main() -> int:
    reset_existing = "--reset-main" in sys.argv[1:]
    app = create_app({"SECRET_KEY": secrets.token_hex(32)})
    with app.app_context():
        db = get_db()
        main_admin = db.execute("SELECT * FROM users WHERE is_main_admin=1").fetchone()
        if main_admin and not reset_existing:
            print("Un administrateur principal existe déjà. Pour réinitialiser ses identifiants, utilisez --reset-main.")
            return 1
        if not main_admin and reset_existing:
            print("Aucun administrateur principal n’existe encore ; créez-le sans l’option --reset-main.")
            return 1

        username = input("Nom d’utilisateur administrateur : ").strip()
        if not USERNAME_PATTERN.fullmatch(username):
            print("Nom invalide : 3 à 40 caractères (lettres, chiffres, point, tiret ou soulignement).")
            return 1
        password = getpass.getpass("Mot de passe (12 caractères minimum) : ")
        confirmation = getpass.getpass("Confirmer le mot de passe : ")
        if len(password) < 12:
            print("Le mot de passe doit contenir au moins 12 caractères.")
            return 1
        if password != confirmation:
            print("Les mots de passe ne correspondent pas.")
            return 1
        try:
            if main_admin:
                db.execute("UPDATE users SET username=?,password_hash=?,session_version=session_version+1 WHERE id=? AND is_main_admin=1",
                           (username, generate_password_hash(password), main_admin["id"]))
                print("Les identifiants de l’administrateur principal ont été réinitialisés.")
            else:
                db.execute("INSERT INTO users(username,password_hash,permission_level,is_main_admin,is_active) VALUES(?,?,'full',1,1)",
                           (username, generate_password_hash(password)))
                print("Compte administrateur principal créé.")
            db.commit()
            return 0
        except sqlite3.IntegrityError:
            db.rollback()
            print("Ce nom d’utilisateur est déjà utilisé.")
            return 1


if __name__ == "__main__":
    raise SystemExit(main())
