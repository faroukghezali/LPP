"""Administrator-controlled user and permission management."""
import re
import sqlite3

from flask import Blueprint, flash, g, redirect, render_template, request, url_for
from werkzeug.security import generate_password_hash

from backend.database import get_db

users_bp = Blueprint("users", __name__)
VALID_LEVELS = {"read", "write", "full"}
USERNAME_PATTERN = re.compile(r"[A-Za-z0-9_.-]{3,40}")


@users_bp.get("/utilisateurs")
def manage_users():
    users = get_db().execute("SELECT * FROM users ORDER BY is_main_admin DESC,username COLLATE NOCASE").fetchall()
    return render_template("users.html", users=users, levels=VALID_LEVELS)


@users_bp.post("/utilisateurs/ajouter")
def create_user():
    username = request.form.get("username", "").strip()
    password = request.form.get("password", "")
    level = request.form.get("permission_level", "")
    if not USERNAME_PATTERN.fullmatch(username):
        flash("Le nom d’utilisateur doit contenir de 3 à 40 caractères autorisés.", "error")
    elif len(password) < 12:
        flash("Le mot de passe doit contenir au moins 12 caractères.", "error")
    elif level not in VALID_LEVELS:
        flash("Sélectionnez un niveau d’accès valide.", "error")
    else:
        db = get_db()
        try:
            db.execute("INSERT INTO users(username,password_hash,permission_level) VALUES(?,?,?)",
                       (username, generate_password_hash(password), level))
            db.commit()
            flash(f"Le compte « {username} » a été créé.", "success")
        except sqlite3.IntegrityError:
            db.rollback()
            flash("Ce nom d’utilisateur existe déjà.", "error")
    return redirect(url_for("users.manage_users"))


@users_bp.post("/utilisateurs/<int:user_id>/modifier")
def update_user(user_id: int):
    target = get_db().execute("SELECT * FROM users WHERE id=?", (user_id,)).fetchone()
    if target is None:
        flash("Compte introuvable.", "error")
        return redirect(url_for("users.manage_users"))
    if target["is_main_admin"] or target["id"] == g.current_user["id"]:
        flash("Le compte principal et votre propre compte ne peuvent pas être modifiés ici.", "error")
        return redirect(url_for("users.manage_users"))
    username = request.form.get("username", "").strip()
    level = request.form.get("permission_level", "")
    password = request.form.get("new_password", "")
    active = 1 if request.form.get("is_active") == "1" else 0
    if not USERNAME_PATTERN.fullmatch(username):
        flash("Le nom d’utilisateur doit contenir de 3 à 40 caractères autorisés.", "error")
    elif level not in VALID_LEVELS:
        flash("Sélectionnez un niveau d’accès valide.", "error")
    elif password and len(password) < 12:
        flash("Le nouveau mot de passe doit contenir au moins 12 caractères.", "error")
    else:
        db = get_db()
        try:
            if password:
                db.execute("""UPDATE users SET username=?,permission_level=?,is_active=?,password_hash=?,
                    session_version=session_version+1
                    WHERE id=? AND is_main_admin=0""", (username, level, active, generate_password_hash(password), user_id))
            else:
                db.execute("""UPDATE users SET username=?,permission_level=?,is_active=?
                    WHERE id=? AND is_main_admin=0""", (username, level, active, user_id))
            db.commit()
            flash(f"Le compte « {username} » a été mis à jour.", "success")
        except sqlite3.IntegrityError:
            db.rollback()
            flash("Ce nom d’utilisateur est déjà utilisé.", "error")
    return redirect(url_for("users.manage_users"))


@users_bp.post("/utilisateurs/<int:user_id>/supprimer")
def delete_user(user_id: int):
    target = get_db().execute("SELECT * FROM users WHERE id=?", (user_id,)).fetchone()
    if target is None:
        flash("Compte introuvable.", "error")
    elif target["is_main_admin"] or target["id"] == g.current_user["id"]:
        flash("Le compte principal et votre propre compte ne peuvent pas être supprimés.", "error")
    else:
        db = get_db()
        db.execute("DELETE FROM users WHERE id=? AND is_main_admin=0", (user_id,))
        db.commit()
        flash(f"Le compte « {target['username']} » a été supprimé.", "success")
    return redirect(url_for("users.manage_users"))
